"""Unit tests for Groundhog's repo-scoped agent-git GitHub App broker."""

from __future__ import annotations

import base64
import io
import json
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from groundhog.agent_git import (
    AgentGitConfig,
    _extract_repo_flag,
    build_agent_git_command,
    cmd_agent_git,
    cmd_credential,
    create_app_jwt,
    parse_git_global_args,
    parse_github_path,
    parse_github_repo,
    store_app_key,
    validate_gh_args,
    validate_push_args,
)
from groundhog.config import GroundhogPaths


def _sample_config(tmp_path: Path) -> AgentGitConfig:
    return AgentGitConfig(
        app_id="123456",
        installation_id="987654",
        bot_name="example-bot",
        bot_email="12345+example-bot@users.noreply.github.com",
        signing_key=tmp_path / ".ssh" / "id_agent_sign.pub",
        default_agent_name="Groundhog Agent",
        allowed_branch_prefix="agent/",
        repo_policies={"acme/protected-repo": "human-review"},
    )


def _write_config_json(
    dest: Path,
    *,
    app_id: str = "12345",
    repo_policies: dict[str, str] | None = None,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        json.dumps(
            {
                "app_id": app_id,
                "installation_id": "67890",
                "bot_name": "example-bot",
                "bot_email": "123+example-bot@users.noreply.github.com",
                "signing_key": "~/.ssh/id_agent_sign.pub",
                "repo_policies": (
                    repo_policies if repo_policies is not None else {"acme/gated": "human-review"}
                ),
            }
        ),
        encoding="utf-8",
    )
    return dest


def test_parse_github_repo_and_path() -> None:
    assert parse_github_repo("git@github.com:acme/widget.git") == "acme/widget"
    assert parse_github_repo("https://github.com/acme/widget.git") == "acme/widget"
    assert parse_github_repo("https://x-access-token@github.com/acme/widget") == "acme/widget"
    assert parse_github_repo("ssh://git@github.com/acme/widget.git") == "acme/widget"
    assert parse_github_repo("https://gitlab.com/acme/widget.git") is None

    assert parse_github_path("acme/widget.git") == "acme/widget"
    assert parse_github_path("/acme/widget") == "acme/widget"
    assert parse_github_path("just-owner") is None


def test_parse_git_global_args_allows_c_dir_and_read_only_flags(tmp_path: Path) -> None:
    sub = tmp_path / "repo" / "nested"
    sub.mkdir(parents=True)

    parsed, err = parse_git_global_args(["-C", "repo", "-C", "nested", "push"], cwd=tmp_path)
    assert err is None
    assert parsed is not None
    assert parsed.subcommand == "push"
    assert parsed.subcommand_args == []
    assert parsed.effective_cwd == sub.resolve()

    parsed_attached, err_attached = parse_git_global_args(
        [f"-C{sub}", "--no-pager", "push", "origin", "agent/a/b"],
        cwd=tmp_path,
    )
    assert err_attached is None
    assert parsed_attached is not None
    assert parsed_attached.subcommand == "push"
    assert parsed_attached.subcommand_args == ["origin", "agent/a/b"]
    assert parsed_attached.effective_cwd == sub.resolve()

    parsed_missing, err_missing = parse_git_global_args(["-C"], cwd=tmp_path)
    assert parsed_missing is None
    assert err_missing is not None


@pytest.mark.parametrize(
    "git_args",
    [
        ["-c", "commit.gpgsign=false", "commit", "-m", "unsigned"],
        ["-ccommit.gpgsign=false", "commit", "-m", "unsigned"],
        ["-c", "user.signingkey=/tmp/evil.pub", "commit", "-m", "hijack"],
        ["-c", "core.sshCommand=evil", "push", "origin", "agent/a/b"],
        ["-c", "core.hooksPath=/tmp/hooks", "commit", "-m", "hooks"],
        ["-c", "credential.helper=evil", "push", "origin", "agent/a/b"],
        ["--config-env=core.hooksPath=EVIL", "commit", "-m", "env"],
        ["--config-env", "core.hooksPath=EVIL", "commit", "-m", "env"],
        ["--exec-path=/tmp/evil", "status"],
        ["--exec-path", "/tmp/evil", "status"],
        ["--exec-path", "status"],
        ["--git-dir=/tmp/evil/.git", "push", "origin", "agent/a/b"],
        ["--git-dir", "/tmp/evil/.git", "push", "origin", "agent/a/b"],
        ["--work-tree=/tmp/evil", "status"],
        ["--work-tree", "/tmp/evil", "status"],
        ["--bare", "push", "origin", "agent/a/b"],
    ],
)
def test_parse_git_global_args_rejects_dangerous_options(git_args: list[str]) -> None:
    parsed, err = parse_git_global_args(git_args)
    assert parsed is None
    assert err is not None
    assert validate_push_args(git_args, current_branch="agent/a/b") is not None


def test_validate_push_args_blocks_protected_and_non_agent_branches() -> None:
    assert validate_push_args(["push"], current_branch="main") is not None
    assert validate_push_args(["push", "origin", "master"], current_branch="agent/a/b") is not None
    assert (
        validate_push_args(["push", "origin", "HEAD:main"], current_branch="agent/a/b") is not None
    )
    assert validate_push_args(["push", "-u", "origin", "feat/foo"], current_branch="feat/foo")
    assert (
        validate_push_args(["-C", ".", "push", "origin", "main"], current_branch="agent/a/b")
        is not None
    )
    assert (
        validate_push_args(["--no-pager", "push", "origin", "main"], current_branch="agent/a/b")
        is not None
    )
    assert (
        validate_push_args(["-P", "push", "origin", "main"], current_branch="agent/a/b") is not None
    )

    assert (
        validate_push_args(["push", "-u", "origin", "agent/codex/fix-1"], current_branch="main")
        is None
    )
    assert (
        validate_push_args(
            ["-C", ".", "--no-pager", "push", "-u", "origin", "agent/codex/fix-1"],
            current_branch="main",
        )
        is None
    )
    assert validate_push_args(["push"], current_branch="agent/codex/fix-1") is None
    assert validate_push_args(["status"], current_branch="main") is None


@pytest.mark.parametrize(
    "push_args",
    [
        ["push", "--all"],
        ["push", "--mirror"],
        ["push", "--branches"],
        ["push", "--tags"],
        ["push", "--delete", "origin", "agent/a/b"],
        ["push", "-d", "origin", "agent/a/b"],
        ["push", "-ud", "origin", "agent/a/b"],
        ["push", "--force", "origin", "agent/a/b"],
        ["push", "-f", "origin", "agent/a/b"],
        ["push", "-uf", "origin", "agent/a/b"],
        ["push", "--force-with-lease", "origin", "agent/a/b"],
        ["push", "--force-with-lease=agent/a/b:deadbeef", "origin", "agent/a/b"],
        ["push", "--force-if-includes", "origin", "agent/a/b"],
        ["push", "--no-verify", "origin", "agent/a/b"],
        ["push", "--receive-pack", "/tmp/evil", "origin", "agent/a/b"],
        ["push", "--receive-pack=/tmp/evil", "origin", "agent/a/b"],
        ["push", "--exec", "/tmp/evil", "origin", "agent/a/b"],
        ["push", "--exec=/tmp/evil", "origin", "agent/a/b"],
        ["push", "--repo", "origin", "main"],
        ["push", "--repo=origin", "main"],
        ["push", "origin", "+agent/a/b"],
        ["push", "origin", "+HEAD:agent/a/b"],
        ["push", "origin", "+refs/heads/agent/a/b:refs/heads/agent/a/b"],
        ["push", "origin", ":agent/a/b"],
        ["push", "origin", ":main"],
        ["push", "origin", ":refs/heads/agent/a/b"],
        ["push", "origin", ":"],
        ["push", "origin", "agent/a/b:"],
        ["push", "--", "origin", "main"],
        ["push", "--", "origin", "+agent/a/b"],
        ["push", "--", "origin", ":agent/a/b"],
        # Abbreviated long options (Git parse_options prefix matching) & unallowlisted flags.
        ["push", "--al"],
        ["push", "--mir"],
        ["push", "--del", "origin", "agent/a/b"],
        ["push", "--bra"],
        ["push", "--ta"],
        ["push", "--no-veri", "origin", "agent/a/b"],
        ["push", "--force-w", "origin", "agent/a/b"],
        ["push", "--force-i", "origin", "agent/a/b"],
        ["push", "--rec=/tmp/evil", "origin", "agent/a/b"],
        ["push", "--ex=/tmp/evil", "origin", "agent/a/b"],
        ["push", "--rep=origin", "main"],
        ["push", "--prune", "origin", "agent/a/b"],
        ["push", "--follow-tags", "origin", "agent/a/b"],
        ["push", "--unknown-flag", "origin", "agent/a/b"],
        ["push", "-x", "origin", "agent/a/b"],
        ["push", "-ux", "origin", "agent/a/b"],
        ["push", "-o"],
        ["push", "--push-option"],
    ],
)
def test_validate_push_args_blocks_bypass_flags_and_refspecs(push_args: list[str]) -> None:
    assert validate_push_args(push_args, current_branch="agent/a/b") is not None


def test_validate_push_args_allows_explicit_safe_flag_allowlist() -> None:
    assert (
        validate_push_args(
            [
                "push",
                "--set-upstream",
                "--verbose",
                "--quiet",
                "--dry-run",
                "--porcelain",
                "--progress",
                "--atomic",
                "--thin",
                "--no-thin",
                "--verify",
                "--ipv4",
                "--ipv6",
                "--signed",
                "--signed=if-asked",
                "--no-signed",
                "--recurse-submodules=check",
                "--push-option=ci.skip",
                "--push-option",
                "merge_request.create",
                "-uvqn46",
                "origin",
                "agent/a/b",
            ],
            current_branch="main",
        )
        is None
    )


def test_validate_push_args_handles_at_shorthand_push_options_and_double_dash() -> None:
    # `@` is treated identically to `HEAD`.
    assert validate_push_args(["push", "origin", "@"], current_branch="main") is not None
    assert validate_push_args(["push", "origin", "@"], current_branch="feat/x") is not None
    assert validate_push_args(["push", "origin", "@"], current_branch="agent/a/b") is None
    assert validate_push_args(["push", "origin", "@:main"], current_branch="agent/a/b") is not None
    assert validate_push_args(["push", "origin", "@:agent/a/b"], current_branch="main") is None
    assert validate_push_args(["push", "origin", "agent/a/b:@"], current_branch="main") is not None
    assert validate_push_args(["push", "origin", "agent/a/b:@"], current_branch="agent/a/b") is None
    assert validate_push_args(["push", "--", "origin", "@"], current_branch="main") is not None
    assert validate_push_args(["push", "--", "origin", "@"], current_branch="agent/a/b") is None

    # `--` end-of-options and `-o` push options remain supported for valid agent branches.
    assert (
        validate_push_args(["push", "-u", "--", "origin", "agent/a/b"], current_branch="main")
        is None
    )
    assert (
        validate_push_args(
            ["push", "-o", "ci.skip", "origin", "agent/a/b"],
            current_branch="main",
        )
        is None
    )
    assert (
        validate_push_args(
            ["push", "-oforce=1", "origin", "agent/a/b"],
            current_branch="main",
        )
        is None
    )


def test_cmd_agent_git_uses_dash_c_directory_for_branch_detection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _write_config_json(tmp_path / ".config" / "groundhog" / "agent-git.json")
    sub_repo = tmp_path / "other-repo"
    sub_repo.mkdir()

    detected_cwds: list[Path] = []
    ran_subprocess = False

    def fake_detect_branch(cwd: Path) -> str:
        detected_cwds.append(cwd)
        return "main"

    def fake_run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        nonlocal ran_subprocess
        ran_subprocess = True
        return subprocess.CompletedProcess(args=[], returncode=0)

    monkeypatch.setattr("groundhog.agent_git.detect_current_branch", fake_detect_branch)
    monkeypatch.setattr("groundhog.agent_git.subprocess.run", fake_run)

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    err = io.StringIO()
    rc = cmd_agent_git(paths, ["git", "-C", str(sub_repo), "push"], out=io.StringIO(), err=err)

    assert rc == 1
    assert detected_cwds == [sub_repo.resolve()]
    assert not ran_subprocess
    assert "protected branch 'main'" in err.getvalue()


def test_cmd_agent_git_blocks_dangerous_global_option_before_subprocess(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _write_config_json(tmp_path / ".config" / "groundhog" / "agent-git.json")
    ran_subprocess = False

    def fake_run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        nonlocal ran_subprocess
        ran_subprocess = True
        return subprocess.CompletedProcess(args=[], returncode=0)

    monkeypatch.setattr("groundhog.agent_git.subprocess.run", fake_run)

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    err = io.StringIO()
    rc = cmd_agent_git(
        paths,
        ["git", "-c", "commit.gpgsign=false", "commit", "-m", "bypass"],
        out=io.StringIO(),
        err=err,
    )

    assert rc == 1
    assert not ran_subprocess
    assert "refuses global '-c'" in err.getvalue()


def test_validate_gh_args_enforces_human_review_policy_and_default_autonomous() -> None:
    policies = {"acme/gated": "human-review", "acme/auto": "autonomous"}
    blocked = validate_gh_args(
        ["pr", "merge", "--squash"], repo_slug="acme/gated", repo_policies=policies
    )
    assert blocked is not None
    assert "for a human maintainer to approve and merge" in blocked
    assert "Dave" not in blocked

    assert (
        validate_gh_args(["pr", "create", "--fill"], repo_slug="acme/gated", repo_policies=policies)
        is None
    )
    assert (
        validate_gh_args(["pr", "create", "-f"], repo_slug="acme/gated", repo_policies=policies)
        is None
    )
    assert (
        validate_gh_args(["pr", "merge", "--squash"], repo_slug="acme/auto", repo_policies=policies)
        is None
    )
    # Unlisted repos keep `autonomous` as the default policy.
    assert (
        validate_gh_args(
            ["pr", "merge", "--squash"], repo_slug="acme/unlisted", repo_policies=policies
        )
        is None
    )


@pytest.mark.parametrize(
    "gh_args",
    [
        ["-R", "acme/gated", "pr", "merge", "1"],
        ["--repo", "acme/gated", "pr", "merge", "1"],
        ["--repo=acme/gated", "pr", "merge", "1"],
        ["-Racme/gated", "pr", "merge", "1"],
        ["pr", "-R", "acme/gated", "merge", "1"],
        ["pr", "--repo", "acme/gated", "merge", "1"],
        ["pr", "--repo=acme/gated", "merge", "1"],
        ["pr", "-Racme/gated", "merge", "1"],
        ["-H", "github.com", "pr", "merge", "1"],
        ["--hostname", "github.com", "pr", "merge", "1"],
        ["pr", "merge", "1", "-R", "github.com/acme/gated"],
        ["pr", "merge", "https://github.com/acme/gated/pull/42"],
    ],
)
def test_validate_gh_args_parses_value_taking_flags_before_pr_merge(gh_args: list[str]) -> None:
    policies = {"acme/gated": "human-review", "acme/auto": "autonomous"}
    err = validate_gh_args(gh_args, repo_slug="acme/gated", repo_policies=policies)
    assert err is not None
    assert "human maintainer" in err


@pytest.mark.parametrize(
    "gh_args",
    [
        ["pr", "merge", "1", "-R", "acme/auto", "-R", "acme/gated"],
        ["pr", "view", "1", "--repo=acme/auto", "--repo", "acme/auto"],
        ["pr", "view", "1", "-Racme/auto", "--repo=acme/gated"],
        ["-R", "acme/auto", "pr", "merge", "1", "-Racme/gated"],
    ],
)
def test_validate_gh_args_and_extract_repo_reject_duplicate_repo_flags(
    gh_args: list[str],
) -> None:
    policies = {"acme/gated": "human-review", "acme/auto": "autonomous"}
    err = validate_gh_args(gh_args, repo_slug="acme/auto", repo_policies=policies)
    assert err is not None
    assert "duplicate -R/--repo" in err
    with pytest.raises(ValueError, match="duplicate -R/--repo"):
        _extract_repo_flag(gh_args)


def test_extract_repo_flag_supports_attached_and_ignores_flag_values() -> None:
    assert _extract_repo_flag(["pr", "list", "-Racme/widget"]) == "acme/widget"
    assert _extract_repo_flag(["pr", "list", "--repo=acme/widget"]) == "acme/widget"
    assert _extract_repo_flag(["pr", "list", "-R", "github.com/acme/widget"]) == "acme/widget"
    assert _extract_repo_flag(["pr", "comment", "1", "--body", "-R acme/other"]) is None
    assert _extract_repo_flag(["pr", "view", "1", "--", "-R", "acme/other"]) is None


def test_gh_boolean_short_flags_do_not_swallow_repo_or_fail_at_end() -> None:
    policies = {"acme/gated": "human-review"}

    # `pr review -a` (`--approve`) at end of argv and before `-R` must work cleanly.
    assert _extract_repo_flag(["pr", "review", "12", "--repo", "acme/gated", "-a"]) == "acme/gated"
    assert (
        validate_gh_args(
            ["pr", "review", "12", "--repo", "acme/gated", "-a"],
            repo_slug="acme/gated",
            repo_policies=policies,
        )
        is None
    )
    assert _extract_repo_flag(["pr", "review", "-a", "-R", "acme/gated", "12"]) == "acme/gated"
    assert (
        validate_gh_args(
            ["pr", "review", "-a", "-R", "acme/gated", "12"],
            repo_slug="acme/gated",
            repo_policies=policies,
        )
        is None
    )
    with pytest.raises(ValueError, match="duplicate -R/--repo"):
        _extract_repo_flag(["pr", "review", "-a", "-R", "acme/gated", "-R", "acme/other", "12"])

    # `release create -p` (`--prerelease`) at end of argv and before `-R` must work cleanly.
    assert _extract_repo_flag(["release", "create", "v1.0", "-p"]) is None
    assert (
        validate_gh_args(
            ["release", "create", "v1.0", "-p"],
            repo_slug="acme/gated",
            repo_policies=policies,
        )
        is None
    )
    assert (
        _extract_repo_flag(["release", "create", "-p", "-R", "acme/gated", "v1.0"]) == "acme/gated"
    )
    # Inside `gh api`, `-p` (`--preview`) still consumes its value without shifting the endpoint.
    assert (
        validate_gh_args(
            ["api", "-p", "corsair", "repos/acme/gated/pulls/1/merge"],
            repo_slug="acme/gated",
            repo_policies=policies,
        )
        is not None
    )


@pytest.mark.parametrize(
    "gh_args",
    [
        ["api", "-X", "PUT", "repos/acme/gated/pulls/1/merge"],
        ["api", "-XPUT", "repos/acme/gated/pulls/1/merge"],
        ["api", "--method", "PUT", "repos/acme/gated/pulls/1/merge"],
        ["api", "--method=put", "repos/acme/gated/contents/README.md"],
        ["api", "repos/acme/gated/pulls/1/merge"],
        ["api", "repos/acme/gated/merges", "-f", "base=main", "-f", "head=agent/a"],
        ["api", "repos/acme/gated/merge-upstream", "-f", "branch=main"],
        ["api", "https://api.github.com/repos/acme/gated/pulls/1/merge"],
        [
            "api",
            "graphql",
            "-f",
            (
                'query=mutation { mergePullRequest(input: {pullRequestId: "PR_1"}) '
                "{ pullRequest { merged } } }"
            ),
        ],
        [
            "api",
            "graphql",
            (
                '-fquery=mutation { enablePullRequestAutoMerge(input: {pullRequestId: "PR_1"}) '
                "{ pullRequest { id } } }"
            ),
        ],
        [
            "api",
            "graphql",
            "--raw-field",
            (
                'query=mutation { enqueuePullRequest(input: {pullRequestId: "PR_1"}) '
                "{ mergeQueueEntry { id } } }"
            ),
        ],
        [
            "api",
            "graphql",
            "-F",
            'query=mutation { mergeBranch(input: {repositoryId: "R_1"}) { mergeCommit { oid } } }',
        ],
        ["api", "graphql", "-F", "query=@merge.graphql"],
        ["api", "graphql", "--input", "merge.json"],
        ["api", "graphql", "--input", "-"],
    ],
)
def test_validate_gh_args_blocks_api_merge_put_and_graphql_on_human_review(
    gh_args: list[str],
) -> None:
    policies = {"acme/gated": "human-review", "acme/auto": "autonomous"}
    assert validate_gh_args(gh_args, repo_slug="acme/gated", repo_policies=policies) is not None
    # Same calls remain permitted on unlisted (default autonomous) repos.
    if "acme/gated" not in " ".join(gh_args):
        assert validate_gh_args(gh_args, repo_slug="acme/unlisted", repo_policies=policies) is None


def test_validate_gh_args_allows_non_merge_api_and_unlisted_put() -> None:
    policies = {"acme/gated": "human-review"}
    assert (
        validate_gh_args(
            ["api", "repos/acme/gated/pulls/1"],
            repo_slug="acme/gated",
            repo_policies=policies,
        )
        is None
    )
    assert (
        validate_gh_args(
            ["api", "repos/acme/gated/issues/1/labels", "-f", "labels[]=needs-human-review"],
            repo_slug="acme/gated",
            repo_policies=policies,
        )
        is None
    )
    assert (
        validate_gh_args(
            ["api", "graphql", "-f", "query=query { viewer { login } }"],
            repo_slug="acme/gated",
            repo_policies=policies,
        )
        is None
    )
    assert (
        validate_gh_args(
            ["api", "-X", "PUT", "repos/acme/unlisted/pulls/1/merge"],
            repo_slug="acme/unlisted",
            repo_policies=policies,
        )
        is None
    )
    # Cross-repo merge endpoint targeting a gated repo is still blocked.
    assert (
        validate_gh_args(
            ["api", "-X", "PUT", "repos/acme/gated/pulls/1/merge"],
            repo_slug="acme/unlisted",
            repo_policies=policies,
        )
        is not None
    )


def test_cmd_agent_git_gh_rejects_duplicate_repo_before_minting_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _write_config_json(tmp_path / ".config" / "groundhog" / "agent-git.json")
    minted = False

    def fake_mint(_cfg: AgentGitConfig, _slug: str) -> str:
        nonlocal minted
        minted = True
        return "ghs_should_not_mint"

    monkeypatch.setattr("groundhog.agent_git.mint_repo_token", fake_mint)

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    err = io.StringIO()
    rc = cmd_agent_git(
        paths,
        ["gh", "pr", "merge", "1", "-R", "acme/auto", "-R", "acme/gated"],
        out=io.StringIO(),
        err=err,
    )
    assert rc == 1
    assert not minted
    assert "duplicate -R/--repo" in err.getvalue()


@pytest.mark.parametrize(
    ("gh_args", "expected_repo"),
    [
        (["api", "repos/acme/other/pulls"], "acme/other"),
        (["api", "/repos/acme/other/issues/1"], "acme/other"),
        (["api", "https://api.github.com/repos/acme/other/pulls/5/comments"], "acme/other"),
        (
            ["api", "-X", "POST", "repos/acme/other/issues/1/comments", "-f", "body=hi"],
            "acme/other",
        ),
        (["api", "repos/acme/other/pulls?state=open"], "acme/other"),
        (["pr", "view", "https://github.com/acme/other/pull/123"], "acme/other"),
        (["pr", "merge", "--squash", "https://github.com/acme/other/pull/123"], "acme/other"),
        (
            ["pr", "comment", "https://github.com/acme/other/pull/123", "--body", "LGTM"],
            "acme/other",
        ),
        (["pr", "checks", "https://github.com/acme/other/pull/123", "--watch"], "acme/other"),
    ],
)
def test_cmd_agent_git_gh_infers_target_repo_without_repo_flag(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    gh_args: list[str],
    expected_repo: str,
) -> None:
    _write_config_json(tmp_path / ".config" / "groundhog" / "agent-git.json")
    minted_repos: list[str] = []
    ran_cmds: list[list[str]] = []

    def fake_detect(_cwd: Path) -> str:
        raise RuntimeError("not a git repository")

    def fake_mint(_cfg: AgentGitConfig, slug: str) -> str:
        minted_repos.append(slug)
        return "ghs_inferred_token"

    def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        ran_cmds.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr("groundhog.agent_git.detect_current_repo", fake_detect)
    monkeypatch.setattr("groundhog.agent_git.mint_repo_token", fake_mint)
    monkeypatch.setattr("groundhog.agent_git.subprocess.run", fake_run)

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    rc = cmd_agent_git(paths, ["gh", *gh_args], out=io.StringIO(), err=io.StringIO())
    assert rc == 0
    assert minted_repos == [expected_repo]
    assert ran_cmds == [["gh", *gh_args]]


@pytest.mark.parametrize(
    ("gh_args", "expected_repo"),
    [
        (["api", "-R", "acme/explicit", "repos/acme/other/pulls"], "acme/explicit"),
        (
            ["pr", "view", "https://github.com/acme/other/pull/123", "--repo=acme/explicit"],
            "acme/explicit",
        ),
        (["api", "repos/{owner}/{repo}/pulls"], "acme/cwd-repo"),
        (["api", "repos/{owner}/other/pulls"], "acme/cwd-repo"),
        (["api", "repos/acme/{repo}/pulls"], "acme/cwd-repo"),
        (["api", "repos/%7Bowner%7D/%7Brepo%7D/pulls"], "acme/cwd-repo"),
        (["api", "graphql", "-f", "query=query { viewer { login } }"], "acme/cwd-repo"),
        (["pr", "view", "123"], "acme/cwd-repo"),
        (
            ["pr", "comment", "123", "--body", "See https://github.com/acme/other/pull/999"],
            "acme/cwd-repo",
        ),
        (["api", "repos/acme/other/pulls"], "acme/other"),
        (["pr", "view", "https://github.com/acme/other/pull/123"], "acme/other"),
    ],
)
def test_cmd_agent_git_gh_respects_explicit_repo_and_placeholder_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    gh_args: list[str],
    expected_repo: str,
) -> None:
    _write_config_json(tmp_path / ".config" / "groundhog" / "agent-git.json")
    minted_repos: list[str] = []

    def fake_detect(_cwd: Path) -> str:
        return "acme/cwd-repo"

    def fake_mint(_cfg: AgentGitConfig, slug: str) -> str:
        minted_repos.append(slug)
        return "ghs_fallback_token"

    def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr("groundhog.agent_git.detect_current_repo", fake_detect)
    monkeypatch.setattr("groundhog.agent_git.mint_repo_token", fake_mint)
    monkeypatch.setattr("groundhog.agent_git.subprocess.run", fake_run)

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    rc = cmd_agent_git(paths, ["gh", *gh_args], out=io.StringIO(), err=io.StringIO())
    assert rc == 0
    assert minted_repos == [expected_repo]


def test_cmd_agent_git_gh_blocks_inferred_human_review_repo_before_minting_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _write_config_json(
        tmp_path / ".config" / "groundhog" / "agent-git.json",
        repo_policies={"acme/gated": "human-review"},
    )
    minted = False

    def fake_detect(_cwd: Path) -> str:
        return "acme/auto"

    def fake_mint(_cfg: AgentGitConfig, _slug: str) -> str:
        nonlocal minted
        minted = True
        return "ghs_should_not_mint"

    monkeypatch.setattr("groundhog.agent_git.detect_current_repo", fake_detect)
    monkeypatch.setattr("groundhog.agent_git.mint_repo_token", fake_mint)

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    err = io.StringIO()
    rc = cmd_agent_git(
        paths,
        ["gh", "pr", "merge", "https://github.com/acme/gated/pull/42"],
        out=io.StringIO(),
        err=err,
    )
    assert rc == 1
    assert not minted
    assert "human maintainer" in err.getvalue()


def test_store_app_key_uses_security_interactive_stdin_not_argv(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    pem_path = tmp_path / "app.pem"
    pem_body = "-----BEGIN RSA PRIVATE KEY-----\nMIIE_TEST_KEY\n-----END RSA PRIVATE KEY-----"
    pem_path.write_text(pem_body + "\n", encoding="utf-8")

    captured: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("groundhog.agent_git.subprocess.run", fake_run)

    store_app_key(pem_path, service="groundhog test service")

    assert captured["cmd"] == ["/usr/bin/security", "-i"]
    assert "-w" not in captured["cmd"]
    encoded = base64.b64encode(pem_body.encode("utf-8")).decode("ascii")
    assert encoded not in " ".join(captured["cmd"])
    stdin_text = captured["kwargs"]["input"]
    assert stdin_text == (
        f"add-generic-password -U -s {shlex.quote('groundhog test service')} "
        f"-a groundhog -w {encoded}\n"
    )

    with pytest.raises(ValueError, match="Invalid Keychain service name"):
        store_app_key(pem_path, service="bad\nservice")


@pytest.mark.skipif(not shutil.which("openssl"), reason="openssl not installed")
def test_create_app_jwt_produces_verifiable_rs256_signature(tmp_path: Path) -> None:
    key_path = tmp_path / "app.pem"
    pub_path = tmp_path / "app.pub.pem"
    subprocess.run(
        ["openssl", "genrsa", "-out", str(key_path), "2048"],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["openssl", "rsa", "-in", str(key_path), "-pubout", "-out", str(pub_path)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    token = create_app_jwt("424242", key_path.read_bytes(), now=1_700_000_000)
    header_b64, payload_b64, sig_b64 = token.split(".")

    def _decode_json(seg: str) -> dict[str, object]:
        padded = seg + "=" * (-len(seg) % 4)
        return json.loads(base64.urlsafe_b64decode(padded))

    assert _decode_json(header_b64) == {"alg": "RS256", "typ": "JWT"}
    assert _decode_json(payload_b64) == {
        "iat": 1_699_999_940,
        "exp": 1_700_000_540,
        "iss": "424242",
    }

    sig_path = tmp_path / "sig.bin"
    sig_path.write_bytes(base64.urlsafe_b64decode(sig_b64 + "=" * (-len(sig_b64) % 4)))
    verify = subprocess.run(
        ["openssl", "dgst", "-sha256", "-verify", str(pub_path), "-signature", str(sig_path)],
        input=f"{header_b64}.{payload_b64}".encode("ascii"),
        capture_output=True,
        check=False,
    )
    assert verify.returncode == 0, verify.stderr.decode()


def test_create_app_jwt_prefers_system_openssl_over_path(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_openssl = fake_bin / "openssl"
    fake_openssl.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
    fake_openssl.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake_bin}:/usr/bin:/bin")

    seen_cmd: list[str] = []

    def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        seen_cmd.extend(cmd)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"sig", stderr=b"")

    monkeypatch.setattr("groundhog.agent_git.subprocess.run", fake_run)
    monkeypatch.setattr("groundhog.agent_git.os.access", lambda p, _m: str(p) == "/usr/bin/openssl")
    monkeypatch.setattr(Path, "is_file", lambda self: str(self) == "/usr/bin/openssl")

    create_app_jwt("424242", b"dummy-pem", now=1_700_000_000)
    assert seen_cmd[0] == "/usr/bin/openssl"


def test_create_app_jwt_falls_back_to_path_when_system_openssl_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_cmd: list[str] = []

    def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        seen_cmd.extend(cmd)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"sig", stderr=b"")

    monkeypatch.setattr("groundhog.agent_git.subprocess.run", fake_run)
    monkeypatch.setattr("groundhog.agent_git.os.access", lambda _p, _m: False)
    monkeypatch.setattr("groundhog.agent_git.shutil.which", lambda _name: "/opt/bin/openssl")

    create_app_jwt("424242", b"dummy-pem", now=1_700_000_000)
    assert seen_cmd[0] == "/opt/bin/openssl"


def test_credential_helper_emits_single_repo_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cfg = _sample_config(tmp_path)
    requested: list[str] = []

    def fake_mint(_cfg: AgentGitConfig, slug: str) -> str:
        requested.append(slug)
        return "ghs_test_token_123"

    monkeypatch.setattr("groundhog.agent_git.mint_repo_token", fake_mint)

    out = io.StringIO()
    rc = cmd_credential(
        cfg,
        "get",
        stdin=io.StringIO("protocol=https\nhost=github.com\npath=acme/widget.git\n\n"),
        out=out,
    )
    assert rc == 0
    assert requested == ["acme/widget"]
    assert "username=x-access-token\n" in out.getvalue()
    assert "password=ghs_test_token_123\n" in out.getvalue()


def test_build_agent_git_command_isolates_signing_and_credentials(tmp_path: Path) -> None:
    paths = GroundhogPaths(repo_dir=tmp_path / "groundhog", home_dir=tmp_path)
    cfg = _sample_config(tmp_path)
    cmd, env = build_agent_git_command(paths, cfg, ["commit", "-m", "test"], agent_name="Codex")

    assert "gpg.format=ssh" in cmd
    assert f"user.signingkey={cfg.signing_key}" in cmd
    assert "commit.gpgsign=true" in cmd
    assert "url.https://github.com/.insteadOf=git@github.com:" in cmd
    assert "url.https://github.com/.insteadOf=ssh://git@github.com/" in cmd
    assert "credential.useHttpPath=true" in cmd
    assert "credential.helper=" in cmd
    assert (
        f"credential.helper=!{shlex.quote(str(paths.launcher_script))} agent-git credential" in cmd
    )
    assert env["GIT_COMMITTER_NAME"] == "example-bot"
    assert env["GIT_COMMITTER_EMAIL"] == cfg.bot_email
    assert env["GIT_AUTHOR_NAME"] == "Codex"
    assert env["GIT_AUTHOR_EMAIL"] == cfg.bot_email


def test_build_agent_git_command_quotes_launcher_with_spaces(tmp_path: Path) -> None:
    paths = GroundhogPaths(repo_dir=tmp_path / "my groundhog dir", home_dir=tmp_path)
    cfg = _sample_config(tmp_path)
    cmd, _env = build_agent_git_command(paths, cfg, ["status"])

    expected_helper = (
        f"credential.helper=!{shlex.quote(str(paths.launcher_script))} agent-git credential"
    )
    assert expected_helper in cmd
    assert f"'{paths.launcher_script}'" in expected_helper


def test_agent_git_config_load_ignores_env_override_and_accepts_explicit_path(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    default_cfg = _write_config_json(
        tmp_path / ".config" / "groundhog" / "agent-git.json",
        app_id="11111",
        repo_policies={"acme/gated": "human-review"},
    )
    evil_cfg = _write_config_json(
        tmp_path / "evil-agent-git.json",
        app_id="99999",
        repo_policies={},
    )
    monkeypatch.setenv("GROUNDHOG_AGENT_GIT_CONFIG", str(evil_cfg))

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    loaded_default = AgentGitConfig.load(paths)
    assert loaded_default.app_id == "11111"
    assert loaded_default.repo_policies == {"acme/gated": "human-review"}

    # Explicit config_path parameter works for test injection.
    loaded_explicit = AgentGitConfig.load(paths, config_path=evil_cfg)
    assert loaded_explicit.app_id == "99999"
    assert loaded_explicit.repo_policies == {}
    assert default_cfg.is_file()


def test_cmd_agent_git_status_reads_config(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    key_file = tmp_path / ".ssh" / "id_agent_sign.pub"
    key_file.parent.mkdir(parents=True)
    key_file.write_text("ssh-ed25519 AAAA test\n", encoding="utf-8")
    _write_config_json(tmp_path / ".config" / "groundhog" / "agent-git.json")
    evil_cfg = _write_config_json(tmp_path / "override.json", app_id="99999", repo_policies={})
    monkeypatch.setenv("GROUNDHOG_AGENT_GIT_CONFIG", str(evil_cfg))

    pem_file = tmp_path / "dummy.pem"
    pem_file.write_text("-----BEGIN RSA PRIVATE KEY-----\ndummy\n-----END RSA PRIVATE KEY-----\n")
    monkeypatch.setenv("GROUNDHOG_AGENT_GIT_PEM_FILE", str(pem_file))

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    out = io.StringIO()
    rc = cmd_agent_git(paths, ["status"], out=out, err=io.StringIO())
    assert rc == 0
    text = out.getvalue()
    assert "App ID:          12345" in text
    assert "Signing key:" in text and "(present)" in text
    assert "Keychain key:    present" in text
    assert "acme/gated: human-review" in text
