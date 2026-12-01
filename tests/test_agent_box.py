"""Tests for agent-box.sh isolation, gwt .worktreeinclude confinement, and vm_test.sh logs."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENT_BOX = REPO_ROOT / "scripts" / "agent-box.sh"
DOCKERFILE = REPO_ROOT / "scripts" / "agent-box" / "Dockerfile"
VM_TEST = REPO_ROOT / "scripts" / "vm_test.sh"
GIT_NU = (
    REPO_ROOT / "nushell" / "Library" / "Application Support" / "nushell" / "autoload" / "git.nu"
)


def _make_stub_docker(bin_dir: Path) -> Path:
    """Create a stub docker binary that succeeds for info/inspect and records run argv."""
    stub = bin_dir / "docker"
    stub.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'case "${1:-}" in\n'
        "  info) exit 0 ;;\n"
        "  image)\n"
        '    if [[ "${2:-}" == "inspect" ]]; then exit 0; fi\n'
        "    ;;\n"
        "esac\n"
        'printf "%s\\0" "$@" > "$STUB_DOCKER_ARGS_FILE"\n'
        "exit 0\n",
        encoding="utf-8",
    )
    stub.chmod(0o755)
    return stub


def _run_agent_box(
    args: list[str],
    *,
    home_dir: Path,
    bin_dir: Path,
    args_file: Path,
    cwd: Path | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[str] | None]:
    env = {
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        "HOME": str(home_dir),
        "STUB_DOCKER_ARGS_FILE": str(args_file),
    }
    proc = subprocess.run(
        [str(AGENT_BOX), *args],
        cwd=str(cwd or home_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if args_file.exists():
        raw = args_file.read_text(encoding="utf-8")
        recorded = raw.split("\0")[:-1] if raw else []
    else:
        recorded = None
    return proc, recorded


def _flag_value(argv: list[str], flag: str) -> str:
    idx = argv.index(flag)
    return argv[idx + 1]


def _flag_values(argv: list[str], flag: str) -> list[str]:
    return [argv[i + 1] for i, token in enumerate(argv) if token == flag and i + 1 < len(argv)]


def _setup_fake_home(tmp_path: Path) -> tuple[Path, Path, Path]:
    home = tmp_path / "home"
    for rel in (
        ".ssh/keys",
        ".aws/sso",
        ".gnupg/private-keys-v1.d",
        ".config/groundhog/nested",
        ".config/gh/hosts",
        ".config/safe-app",
        "projects/app",
    ):
        (home / rel).mkdir(parents=True, exist_ok=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _make_stub_docker(bin_dir)
    args_file = tmp_path / "docker-args.bin"
    return home, bin_dir, args_file


def test_help_documents_hardening_flags(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    proc, recorded = _run_agent_box(
        ["--help"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0
    assert recorded is None
    for flag in ("--rw-git", "--allow-sensitive-dir", "--memory", "--cpus"):
        assert flag in proc.stdout


@pytest.mark.parametrize(
    "rel_target",
    [
        "",
        ".ssh",
        ".ssh/keys",
        ".aws",
        ".aws/sso",
        ".gnupg",
        ".gnupg/private-keys-v1.d",
        ".config",
        ".config/groundhog",
        ".config/groundhog/nested",
        ".config/gh",
        ".config/gh/hosts",
    ],
)
def test_refuses_sensitive_home_dirs_by_default(tmp_path: Path, rel_target: str) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    target = home / rel_target if rel_target else home
    proc, recorded = _run_agent_box(
        ["--dir", str(target), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode != 0
    assert "refusing to mount sensitive host directory" in proc.stderr
    assert "--allow-sensitive-dir" in proc.stderr
    assert recorded is None


def test_refuses_root_and_users_dirs_by_default(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    targets = ["/"]
    if Path("/Users").is_dir():
        targets.append("/Users")

    for target in targets:
        proc, recorded = _run_agent_box(
            ["--dir", target, "--", "true"],
            home_dir=home,
            bin_dir=bin_dir,
            args_file=args_file,
        )
        assert proc.returncode != 0
        assert "refusing to mount sensitive host directory" in proc.stderr
        assert recorded is None


def test_refuses_symlink_pointing_to_sensitive_dir(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    sneaky = tmp_path / "workspace-link"
    sneaky.symlink_to(home / ".ssh" / "keys")

    proc, recorded = _run_agent_box(
        ["--dir", str(sneaky), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode != 0
    assert "refusing to mount sensitive host directory" in proc.stderr
    assert recorded is None


def test_allow_sensitive_dir_flag_overrides_guard(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    target = home / ".ssh"

    proc, recorded = _run_agent_box(
        ["--allow-sensitive-dir", "--dir", str(target), "--", "echo", "ok"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    assert f"{target.resolve()}:/workspace" in _flag_values(recorded, "-v")


def test_allows_non_sensitive_config_and_project_subdirs(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    for target in (home / ".config" / "safe-app", home / "projects" / "app"):
        args_file.unlink(missing_ok=True)
        proc, recorded = _run_agent_box(
            ["--dir", str(target), "--", "true"],
            home_dir=home,
            bin_dir=bin_dir,
            args_file=args_file,
        )
        assert proc.returncode == 0, proc.stderr
        assert recorded is not None
        assert f"{target.resolve()}:/workspace" in _flag_values(recorded, "-v")


def test_enforces_non_root_user_even_with_custom_image(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    workspace = home / "projects" / "app"

    proc, recorded = _run_agent_box(
        ["--image", "python:3.13-slim", "--dir", str(workspace), "--", "id"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    assert _flag_value(recorded, "--user") == "1000:1000"
    assert "python:3.13-slim" in recorded


def test_resource_limits_defaults_and_overrides(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    workspace = home / "projects" / "app"

    proc, recorded = _run_agent_box(
        ["--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    assert _flag_value(recorded, "--memory") == "4g"
    assert _flag_value(recorded, "--cpus") == "4"
    assert _flag_value(recorded, "--network") == "none"

    args_file.unlink()
    proc, recorded = _run_agent_box(
        ["--memory", "8g", "--cpus", "2", "--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    assert _flag_value(recorded, "--memory") == "8g"
    assert _flag_value(recorded, "--cpus") == "2"


def test_git_dir_mounted_read_only_by_default_and_rw_git_overrides(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    workspace = home / "projects" / "app"
    git_dir = workspace / ".git"
    git_dir.mkdir()

    proc, recorded = _run_agent_box(
        ["--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    volumes = _flag_values(recorded, "-v")
    assert f"{workspace.resolve()}:/workspace" in volumes
    assert f"{git_dir.resolve()}:/workspace/.git:ro" in volumes

    args_file.unlink()
    proc, recorded = _run_agent_box(
        ["--rw-git", "--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    volumes = _flag_values(recorded, "-v")
    assert f"{workspace.resolve()}:/workspace" in volumes
    assert f"{git_dir.resolve()}:/workspace/.git:ro" not in volumes


def test_git_file_worktree_does_not_add_ro_git_mount(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    workspace = home / "projects" / "app"
    (workspace / ".git").write_text("gitdir: /somewhere/else\n", encoding="utf-8")

    proc, recorded = _run_agent_box(
        ["--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    volumes = _flag_values(recorded, "-v")
    assert volumes == [f"{workspace.resolve()}:/workspace"]


def test_symlinked_git_dir_is_refused_and_never_bind_mounted(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    workspace = home / "projects" / "app"
    (workspace / ".git").symlink_to(home / ".ssh")

    proc, recorded = _run_agent_box(
        ["--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode != 0
    assert "refusing to bind-mount symlinked .git" in proc.stderr
    assert recorded is None

    proc, recorded = _run_agent_box(
        ["--rw-git", "--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    volumes = _flag_values(recorded, "-v")
    assert volumes == [f"{workspace.resolve()}:/workspace"]


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS case-insensitive APFS check")
@pytest.mark.parametrize(
    "target_kind",
    [
        "users_lower",
        ".SSH",
        ".AWS/SSO",
        ".Config",
        ".Config/Groundhog/Nested",
    ],
)
def test_refuses_case_variant_sensitive_dirs_on_macos(tmp_path: Path, target_kind: str) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    target = Path("/users") if target_kind == "users_lower" else home / target_kind
    if not target.is_dir():
        pytest.skip("filesystem is case-sensitive")

    proc, recorded = _run_agent_box(
        ["--dir", str(target), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode != 0
    assert "refusing to mount sensitive host directory" in proc.stderr
    assert recorded is None


def test_git_file_worktree_mounts_existing_commondir_read_only(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    repo_git = home / "projects" / "main-repo" / ".git"
    wt_gitdir = repo_git / "worktrees" / "t-1"
    wt_gitdir.mkdir(parents=True)
    (wt_gitdir / "commondir").write_text("../..\n", encoding="utf-8")

    workspace = home / "projects" / "wt-1"
    workspace.mkdir(parents=True)
    (workspace / ".git").write_text(f"gitdir: {wt_gitdir}\n", encoding="utf-8")

    proc, recorded = _run_agent_box(
        ["--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    volumes = _flag_values(recorded, "-v")
    assert f"{workspace.resolve()}:/workspace" in volumes
    assert f"{repo_git.resolve()}:{repo_git.resolve()}:ro" in volumes


def test_tmpfs_mounts_allow_non_root_home_and_tmp_exec(tmp_path: Path) -> None:
    home, bin_dir, args_file = _setup_fake_home(tmp_path)
    workspace = home / "projects" / "app"

    proc, recorded = _run_agent_box(
        ["--dir", str(workspace), "--", "true"],
        home_dir=home,
        bin_dir=bin_dir,
        args_file=args_file,
    )
    assert proc.returncode == 0, proc.stderr
    assert recorded is not None
    tmpfs_mounts = _flag_values(recorded, "--tmpfs")
    assert any(m.startswith("/tmp:") and "exec" in m for m in tmpfs_mounts)
    assert any(
        m.startswith("/home/agent:") and "uid=1000" in m and "gid=1000" in m for m in tmpfs_mounts
    )
    env_vars = _flag_values(recorded, "-e")
    assert "UV_PROJECT_ENVIRONMENT=/tmp/uv-venv" in env_vars
    assert "VIRTUAL_ENV=/tmp/uv-venv" in env_vars


def test_dockerfile_pins_tools_and_keeps_cooldown() -> None:
    content = DOCKERFILE.read_text(encoding="utf-8")
    assert 'exclude-newer = "7 days"' in content
    for var in (
        "RUFF_VERSION=",
        "PYTEST_VERSION=",
        "TY_VERSION=",
        "PRE_COMMIT_VERSION=",
        "YAMLLINT_VERSION=",
        "ANSIBLE_CORE_VERSION=",
        "ANSIBLE_LINT_VERSION=",
        "GITLEAKS_VERSION=",
        "NUSHELL_VERSION=",
        "ANSIBLE_COMMUNITY_GENERAL_VERSION=",
    ):
        assert var in content
    assert "ruff==${RUFF_VERSION}" in content
    assert "pytest==${PYTEST_VERSION}" in content
    assert "USER 1000:1000" in content


def test_vm_test_uses_private_mktemp_dir_for_logs() -> None:
    content = VM_TEST.read_text(encoding="utf-8")
    assert '/tmp/"${VM_NAME}".log' not in content
    assert "mktemp -d" in content
    assert 'chmod 700 "$LOG_DIR"' in content


@pytest.mark.skipif(not shutil.which("nu"), reason="nu not installed")
def test_gwt_add_confines_worktreeinclude_entries(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside_secret = tmp_path / "outside.secret"
    outside_secret.write_text("top-secret\n", encoding="utf-8")

    git_env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }

    subprocess.run(["git", "init", "-b", "main"], cwd=repo, env=git_env, check=True)
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    (repo / ".env.local").write_text("SAFE=1\n", encoding="utf-8")
    (repo / "nested").mkdir()
    (repo / "nested" / "cfg.txt").write_text("NESTED=1\n", encoding="utf-8")
    (repo / "link-to-secret").symlink_to(outside_secret)
    (repo / "link-dir").symlink_to(tmp_path)
    (repo / ".worktreeinclude").write_text(
        "\n".join(
            [
                "# comment line",
                ".env.local",
                "nested/cfg.txt",
                "/etc/hosts",
                "../outside.secret",
                "nested/../../outside.secret",
                "link-to-secret",
                "link-dir/outside.secret",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "README.md"], cwd=repo, env=git_env, check=True)
    subprocess.run(
        ["git", "commit", "--no-gpg-sign", "-m", "init"], cwd=repo, env=git_env, check=True
    )

    nu_script = f'source "{GIT_NU}"; cd "{repo}"; gwt add feat/safe'
    proc = subprocess.run(
        ["nu", "-c", nu_script],
        cwd=repo,
        env=git_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    worktree = tmp_path / "repo-feat-safe"
    assert (worktree / ".env.local").read_text(encoding="utf-8") == "SAFE=1\n"
    assert (worktree / "nested" / "cfg.txt").read_text(encoding="utf-8") == "NESTED=1\n"
    assert not (worktree / "link-to-secret").exists()
    assert not (worktree / "link-to-secret").is_symlink()
    assert not (worktree / "link-dir").exists()
    assert not (worktree / "etc" / "hosts").exists()
    assert "skipping unsafe .worktreeinclude entry: /etc/hosts" in proc.stderr
    assert "skipping unsafe .worktreeinclude entry: ../outside.secret" in proc.stderr
    assert "skipping symlink in .worktreeinclude: link-to-secret" in proc.stderr
    assert "skipping symlink in .worktreeinclude: link-dir/outside.secret" in proc.stderr


@pytest.mark.skipif(not shutil.which("nu"), reason="nu not installed")
def test_gwt_add_blocks_committed_intermediate_symlink_escape(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    git_env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }

    subprocess.run(["git", "init", "-b", "main"], cwd=repo, env=git_env, check=True)
    # Commit a symlink `sym -> outside_dir` so the new worktree checks it out as a symlink.
    (repo / "sym").symlink_to(outside_dir)
    subprocess.run(["git", "add", "sym"], cwd=repo, env=git_env, check=True)
    subprocess.run(
        ["git", "commit", "--no-gpg-sign", "-m", "commit symlink"],
        cwd=repo,
        env=git_env,
        check=True,
    )

    # Replace `sym` locally in the source repo with a real directory containing a nested file.
    (repo / "sym").unlink()
    (repo / "sym" / "sub").mkdir(parents=True)
    (repo / "sym" / "sub" / "pwn.txt").write_text("pwned\n", encoding="utf-8")
    (repo / ".worktreeinclude").write_text("sym/sub/pwn.txt\n", encoding="utf-8")

    nu_script = f'source "{GIT_NU}"; cd "{repo}"; gwt add feat/escape'
    proc = subprocess.run(
        ["nu", "-c", nu_script],
        cwd=repo,
        env=git_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert not (outside_dir / "sub" / "pwn.txt").exists()
    assert not (outside_dir / "sub").exists()
    assert "skipping symlink in .worktreeinclude: sym/sub/pwn.txt" in proc.stderr
