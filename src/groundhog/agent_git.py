"""Repo-scoped GitHub App broker and signing wrappers for autonomous agents.

Keeps the user's hardware-bound Secretive keys untouched while allowing agents to:
  1. Sign every commit locally with a dedicated, revocable signing-only SSH key
     (producing Verified commits via a zero-privilege GitHub machine user).
  2. Push feature branches (`agent/*`) and call the GitHub API (`gh`) using
     short-lived (1-hour), single-repository GitHub App installation tokens.
  3. Enforce local guardrails (no direct pushes to main/master, branch prefix
     enforcement, and human-review merge blocks) alongside GitHub Rulesets.

Stdlib-only (uses macOS `/usr/bin/openssl` for RS256 JWT signing and
`/usr/bin/security` for Keychain storage, with an env-var PEM override for
future Linux/cloud portability).
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from groundhog.config import GroundhogPaths, expand_home

DEFAULT_CONFIG_REL = Path(".config") / "groundhog" / "agent-git.json"
DEFAULT_KEYCHAIN_SERVICE = "groundhog-agent-git-app-key"
KEYCHAIN_ACCOUNT = "groundhog"
PROTECTED_BRANCHES = frozenset({"main", "master"})

_GITHUB_REMOTE_PATTERNS = (
    re.compile(r"^git@github\.com:([^/]+/[^/]+?)(?:\.git)?$"),
    re.compile(r"^https?://(?:[^@]+@)?github\.com/([^/]+/[^/]+?)(?:\.git)?/?$"),
    re.compile(r"^ssh://git@github\.com/([^/]+/[^/]+?)(?:\.git)?/?$"),
)

# Safe read-only Git global flags permitted before the subcommand.
# `-C <dir>` is handled separately because it takes a path argument and updates
# the effective working directory used for branch detection.
_ALLOWED_GIT_GLOBAL_FLAGS: frozenset[str] = frozenset(
    {
        "-P",
        "--no-pager",
        "-p",
        "--paginate",
        "--no-replace-objects",
        "--no-optional-locks",
        "--no-lazy-fetch",
        "--no-advice",
        "--literal-pathspecs",
        "--glob-pathspecs",
        "--noglob-pathspecs",
        "--icase-pathspecs",
        "-v",
        "--version",
        "-h",
        "--help",
        "--html-path",
        "--man-path",
        "--info-path",
    }
)

# Dangerous Git global options that can override signing, hooks, SSH, or repo paths.
_BLOCKED_GIT_GLOBAL_PREFIXES: tuple[str, ...] = (
    "--config-env",
    "--exec-path",
    "--git-dir",
    "--work-tree",
)

# Explicit allowlist of safe `git push` options permitted before `--`.
# Any unrecognised or abbreviated flag (e.g. `--al`, `--mir`, `--del`, `--no-veri`,
# `--rep=origin`, `--prune`, `--follow-tags`) is rejected so Git's `parse_options`
# prefix matching cannot bypass push guardrails.
_ALLOWED_PUSH_LONG_FLAGS: frozenset[str] = frozenset(
    {
        "--set-upstream",
        "--verbose",
        "--quiet",
        "--dry-run",
        "--porcelain",
        "--progress",
        "--no-progress",
        "--atomic",
        "--no-atomic",
        "--thin",
        "--no-thin",
        "--verify",
        "--ipv4",
        "--ipv6",
        "--signed",
        "--no-signed",
    }
)
_ALLOWED_PUSH_LONG_PREFIXES: tuple[str, ...] = (
    "--push-option=",
    "--signed=",
    "--recurse-submodules=",
)
_ALLOWED_PUSH_SHORT_FLAGS: frozenset[str] = frozenset({"u", "v", "q", "n", "4", "6", "o"})

# Value-taking `gh` CLI flags by command context so flag values are never mistaken
# for subcommands or extra `-R`/`--repo` arguments.
_GH_PRE_CMD_VALUE_SHORT: frozenset[str] = frozenset({"R", "H"})
_GH_PRE_CMD_VALUE_LONG: frozenset[str] = frozenset({"--repo", "--hostname"})

_GH_API_VALUE_SHORT: frozenset[str] = frozenset({"R", "X", "f", "F", "H", "q", "t", "p"})
_GH_API_VALUE_LONG: frozenset[str] = frozenset(
    {
        "--repo",
        "--method",
        "--raw-field",
        "--field",
        "--header",
        "--hostname",
        "--input",
        "--jq",
        "--template",
        "--preview",
        "--cache",
    }
)

# Short flags that are unambiguously value-taking across non-`api` `gh` commands.
# Deliberately excludes flags that are boolean on common subcommands such as
# `-a` (`pr review --approve`, `workflow list --all`), `-p` (`release create --prerelease`),
# `-f` (`pr create --fill`), `-d`/`-m`/`-r`/`-s` (`pr merge`).
_GH_DEFAULT_VALUE_SHORT: frozenset[str] = frozenset(
    {"R", "H", "A", "b", "F", "t", "q", "B", "l", "L", "S"}
)
_GH_DEFAULT_VALUE_LONG: frozenset[str] = frozenset(
    {
        "--repo",
        "--hostname",
        "--author-email",
        "--body",
        "--body-file",
        "--match-head-commit",
        "--subject",
        "--title",
        "--jq",
        "--json",
        "--template",
        "--base",
        "--head",
        "--label",
        "--assignee",
        "--reviewer",
        "--milestone",
        "--project",
        "--limit",
        "--state",
        "--search",
        "--app",
    }
)

_REST_MERGE_SEGMENT_RE = re.compile(r"(?:^|/)(?:merges?|merge-upstream)(?:$|/)", re.IGNORECASE)
_GRAPHQL_MERGE_MUTATION_RE = re.compile(
    r"\b(?:mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch)\b",
    re.IGNORECASE,
)
_GH_API_REPO_RE = re.compile(r"^repos/([^/]+/[^/]+)(?:/|$)", re.IGNORECASE)
_GH_PR_URL_REPO_RE = re.compile(r"^https?://github\.com/([^/]+/[^/]+)/pull/", re.IGNORECASE)


@dataclass(frozen=True)
class AgentGitConfig:
    """Loaded configuration for Groundhog's agent-git broker."""

    app_id: str
    installation_id: str
    bot_name: str
    bot_email: str
    signing_key: Path
    default_agent_name: str = "Groundhog Agent"
    keychain_service: str = DEFAULT_KEYCHAIN_SERVICE
    allowed_branch_prefix: str = "agent/"
    repo_policies: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, paths: GroundhogPaths, config_path: Path | None = None) -> AgentGitConfig:
        cfg_path = (
            config_path.expanduser()
            if config_path is not None
            else (paths.home_dir / DEFAULT_CONFIG_REL)
        )
        if not cfg_path.is_file():
            raise FileNotFoundError(
                f"Agent Git config not found at {cfg_path}. "
                "Enable agent_git_enabled in custom/config.yml and run "
                "`./groundhog ansible --tags agent-git`."
            )
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        required = ("app_id", "installation_id", "bot_name", "bot_email", "signing_key")
        missing = [k for k in required if not str(raw.get(k, "")).strip()]
        if missing:
            raise ValueError(f"{cfg_path} is missing required fields: {', '.join(missing)}")
        policies_raw = raw.get("repo_policies") or {}
        policies = {str(k).lower(): str(v) for k, v in policies_raw.items()}
        return cls(
            app_id=str(raw["app_id"]).strip(),
            installation_id=str(raw["installation_id"]).strip(),
            bot_name=str(raw["bot_name"]).strip(),
            bot_email=str(raw["bot_email"]).strip(),
            signing_key=expand_home(str(raw["signing_key"]).strip(), paths.home_dir),
            default_agent_name=str(raw.get("default_agent_name") or "Groundhog Agent").strip(),
            keychain_service=str(raw.get("keychain_service") or DEFAULT_KEYCHAIN_SERVICE).strip(),
            allowed_branch_prefix=str(raw.get("allowed_branch_prefix") or "agent/").strip(),
            repo_policies=policies,
        )


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def parse_github_repo(remote_url: str) -> str | None:
    """Extract `owner/repo` from a GitHub SSH or HTTPS remote URL."""
    cleaned = remote_url.strip()
    for pat in _GITHUB_REMOTE_PATTERNS:
        m = pat.match(cleaned)
        if m:
            return m.group(1)
    return None


def parse_github_path(path_value: str) -> str | None:
    """Extract `owner/repo` from a git-credential `path` field."""
    cleaned = path_value.strip().lstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    parts = [p for p in cleaned.split("/") if p]
    if len(parts) >= 2:
        return f"{parts[0]}/{parts[1]}"
    return None


def _resolve_openssl() -> str:
    """Prefer macOS system `/usr/bin/openssl` before falling back to `PATH`."""
    system_openssl = Path("/usr/bin/openssl")
    if system_openssl.is_file() and os.access(system_openssl, os.X_OK):
        return str(system_openssl)
    return shutil.which("openssl") or "/usr/bin/openssl"


def create_app_jwt(app_id: str, pem_bytes: bytes, *, now: int | None = None) -> str:
    """Create an RS256 GitHub App JWT using stdlib + system `openssl`."""
    ts = int(time.time()) if now is None else now
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64url(
        json.dumps(
            {"iat": ts - 60, "exp": ts + 540, "iss": str(app_id)},
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode("ascii")

    openssl = _resolve_openssl()
    with tempfile.TemporaryDirectory(prefix="groundhog-jwt-") as tmp_dir:
        key_path = Path(tmp_dir) / "app.pem"
        fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, pem_bytes)
        finally:
            os.close(fd)
        proc = subprocess.run(
            [openssl, "dgst", "-sha256", "-sign", str(key_path)],
            input=signing_input,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"openssl JWT signing failed: {detail}")
        signature = _b64url(proc.stdout)
    return f"{header}.{payload}.{signature}"


def store_app_key(pem_path: Path, service: str = DEFAULT_KEYCHAIN_SERVICE) -> None:
    """Import a GitHub App PEM private key into macOS Keychain via `security -i` stdin."""
    if not pem_path.is_file():
        raise FileNotFoundError(f"PEM file not found: {pem_path}")
    if any(ch in service for ch in ("\n", "\r")):
        raise ValueError(f"Invalid Keychain service name: {service!r}")
    pem_text = pem_path.read_text(encoding="utf-8").strip()
    if "PRIVATE KEY-----" not in pem_text:
        raise ValueError(f"{pem_path} does not look like a PEM private key")
    # Store base64-encoded PEM so multiline newlines survive macOS `security` CLI cleanly,
    # and pass the command via `security -i` stdin so the secret never appears in process argv.
    encoded = base64.b64encode(pem_text.encode("utf-8")).decode("ascii")
    stdin_cmd = (
        f"add-generic-password -U -s {shlex.quote(service)} "
        f"-a {shlex.quote(KEYCHAIN_ACCOUNT)} -w {shlex.quote(encoded)}\n"
    )
    proc = subprocess.run(
        ["/usr/bin/security", "-i"],
        input=stdin_cmd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to store key in macOS Keychain: {proc.stderr.strip()}")


def load_app_key(config: AgentGitConfig) -> bytes:
    """Load the GitHub App PEM private key from env override or macOS Keychain."""
    pem_override = os.environ.get("GROUNDHOG_AGENT_GIT_PEM_FILE")
    if pem_override:
        return Path(pem_override).expanduser().read_bytes()

    proc = subprocess.run(
        [
            "/usr/bin/security",
            "find-generic-password",
            "-s",
            config.keychain_service,
            "-a",
            KEYCHAIN_ACCOUNT,
            "-w",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Could not read GitHub App key from Keychain service '{config.keychain_service}'. "
            "Import it with: groundhog agent-git store-key /path/to/private-key.pem"
        )
    raw = proc.stdout.strip()
    if "PRIVATE KEY-----" in raw:
        return raw.encode("utf-8")
    return base64.b64decode(raw)


def mint_repo_token(config: AgentGitConfig, repo_slug: str) -> str:
    """Mint a 1-hour GitHub App installation token scoped strictly to `repo_slug`."""
    if "/" not in repo_slug:
        raise ValueError(f"Expected 'owner/repo', got {repo_slug!r}")
    repo_name = repo_slug.split("/", 1)[1]
    jwt_token = create_app_jwt(config.app_id, load_app_key(config))
    url = f"https://api.github.com/app/installations/{config.installation_id}/access_tokens"
    body = json.dumps({"repositories": [repo_name]}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {jwt_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "groundhog-agent-git",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"GitHub token mint failed for {repo_slug} (HTTP {exc.code}): {detail}"
        ) from exc
    token = data.get("token")
    if not isinstance(token, str) or not token:
        raise RuntimeError(f"GitHub API response missing token for {repo_slug}")
    return token


def _git_output(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git {' '.join(args)} failed")
    return proc.stdout.strip()


def detect_current_repo(cwd: Path) -> str:
    remote = _git_output(["remote", "get-url", "origin"], cwd)
    slug = parse_github_repo(remote)
    if not slug:
        raise RuntimeError(f"Origin remote is not a GitHub repo: {remote!r}")
    return slug


def detect_current_branch(cwd: Path) -> str:
    return _git_output(["rev-parse", "--abbrev-ref", "HEAD"], cwd)


@dataclass(frozen=True)
class ParsedGitCommand:
    """Result of parsing leading Git global options before the subcommand."""

    subcommand: str | None
    subcommand_args: list[str]
    effective_cwd: Path


def parse_git_global_args(
    git_args: list[str],
    *,
    cwd: Path | None = None,
) -> tuple[ParsedGitCommand | None, str | None]:
    """Parse leading Git global options, rejecting unsafe overrides.

    Allows legitimate `-C <dir>` (updating `effective_cwd` in order) and safe
    read-only flags such as `--no-pager`. Rejects config, exec-path, git-dir,
    work-tree, and other unrecognised global options that could weaken signing,
    hooks, or push guardrails.
    """
    effective_cwd = (cwd or Path.cwd()).resolve()
    i = 0
    while i < len(git_args):
        tok = git_args[i]
        if not tok.startswith("-") or tok == "-":
            return (
                ParsedGitCommand(
                    subcommand=tok,
                    subcommand_args=git_args[i + 1 :],
                    effective_cwd=effective_cwd,
                ),
                None,
            )

        if tok == "-c" or tok.startswith("-c"):
            return (
                None,
                "Blocked: agent-git refuses global '-c' config overrides "
                "(could weaken signing, hooks, or credential isolation).",
            )
        for prefix in _BLOCKED_GIT_GLOBAL_PREFIXES:
            if tok == prefix or tok.startswith(f"{prefix}="):
                return (
                    None,
                    f"Blocked: agent-git refuses global option '{prefix}' "
                    "(could weaken signing, hooks, or repository isolation).",
                )

        if tok == "-C":
            if i + 1 >= len(git_args):
                return (None, "Blocked: Git global option '-C' requires a directory argument.")
            effective_cwd = (effective_cwd / git_args[i + 1]).resolve()
            i += 2
            continue
        if tok.startswith("-C") and len(tok) > 2:
            effective_cwd = (effective_cwd / tok[2:]).resolve()
            i += 1
            continue

        if tok in _ALLOWED_GIT_GLOBAL_FLAGS:
            i += 1
            continue

        return (
            None,
            f"Blocked: agent-git does not permit global Git option '{tok}' before the subcommand.",
        )

    return (
        ParsedGitCommand(subcommand=None, subcommand_args=[], effective_cwd=effective_cwd),
        None,
    )


def validate_push_args(
    git_args: list[str],
    *,
    current_branch: str,
    allowed_prefix: str = "agent/",
) -> str | None:
    """Return an error message if a `git` command violates global or push guardrails."""
    if not git_args:
        return None

    parsed, global_err = parse_git_global_args(git_args)
    if global_err:
        return global_err
    if parsed is None or parsed.subcommand != "push":
        return None

    push_tokens = parsed.subcommand_args
    positional: list[str] = []
    skip_next = False
    end_of_options = False
    for tok in push_tokens:
        if skip_next:
            skip_next = False
            continue
        if end_of_options:
            positional.append(tok)
            continue
        if tok == "--":
            end_of_options = True
            continue
        if tok == "--push-option":
            skip_next = True
            continue
        if tok in _ALLOWED_PUSH_LONG_FLAGS or any(
            tok.startswith(p) for p in _ALLOWED_PUSH_LONG_PREFIXES
        ):
            continue
        if tok.startswith("-") and not tok.startswith("--") and len(tok) > 1:
            # Only allow safe bundled short options (`{u,v,q,n,4,6,o}`) while respecting `-o<val>`.
            for idx, ch in enumerate(tok[1:]):
                if ch == "o":
                    if idx == len(tok) - 2:
                        skip_next = True
                    break
                if ch not in _ALLOWED_PUSH_SHORT_FLAGS:
                    return f"Blocked: agent-git refuses '-{ch}' in '{tok}' on git push."
            continue
        if tok.startswith("-"):
            return f"Blocked: agent-git refuses '{tok}' on git push."
        positional.append(tok)

    if skip_next:
        return "Blocked: git push option requires a value."

    # First positional is remote (if present); remaining are refspecs.
    refspecs = positional[1:] if len(positional) >= 2 else []
    target_branches: list[str] = []
    if not refspecs:
        target_branches.append(current_branch)
    else:
        for spec in refspecs:
            if spec.startswith("+"):
                return (
                    f"Blocked: agent-git refuses force refspec '{spec}' on git push. "
                    "Use a fast-forward push to an agent branch instead."
                )
            if ":" in spec:
                src, dest = spec.split(":", 1)
                if not src:
                    return f"Blocked: agent-git refuses deletion refspec '{spec}' on git push."
                if not dest:
                    return f"Blocked: invalid empty destination in refspec '{spec}'."
            else:
                dest = spec

            if dest.startswith("refs/heads/"):
                dest = dest[len("refs/heads/") :]
            if dest in {"HEAD", "@"}:
                target_branches.append(current_branch)
            else:
                target_branches.append(dest)

    for branch in target_branches:
        if branch in PROTECTED_BRANCHES:
            return (
                f"Blocked: agent-git refuses direct pushes to protected branch '{branch}'. "
                f"Create a '{allowed_prefix}<persona>/<task>' branch and open a PR instead."
            )
        if allowed_prefix and not branch.startswith(allowed_prefix):
            return (
                f"Blocked: agent-git only pushes branches prefixed with '{allowed_prefix}' "
                f"(got '{branch}')."
            )
    return None


@dataclass(frozen=True)
class ParsedGhCommand:
    """Parsed `gh` CLI tokens with repo flags, HTTP method, and API fields extracted."""

    positional: list[str]
    repos: list[str]
    method: str | None
    fields: list[tuple[str, str]]
    input_file: str | None


def _normalise_repo_slug(raw: str) -> str:
    """Normalise `[HOST/]OWNER/REPO` or GitHub URL inputs to `owner/repo`."""
    cleaned = raw.strip()
    parsed = parse_github_repo(cleaned)
    if parsed:
        return parsed
    if cleaned.lower().startswith("github.com/"):
        cleaned = cleaned[len("github.com/") :]
    cleaned = cleaned.strip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    return cleaned


def _parse_gh_args(gh_args: list[str]) -> tuple[ParsedGhCommand | None, str | None]:
    """Parse `gh` CLI arguments, handling value-taking flags and attached short flags."""
    positional: list[str] = []
    repos: list[str] = []
    method: str | None = None
    fields: list[tuple[str, str]] = []
    input_file: str | None = None

    def _record(flag: str, value: str) -> None:
        nonlocal method, input_file
        if flag in {"-R", "--repo"}:
            repos.append(_normalise_repo_slug(value))
        elif flag in {"-X", "--method"}:
            method = value.strip().upper()
        elif flag in {"-f", "--raw-field", "-F", "--field"}:
            fields.append((flag, value))
        elif flag == "--input":
            input_file = value

    end_of_options = False
    i = 0
    while i < len(gh_args):
        tok = gh_args[i]
        if end_of_options:
            positional.append(tok)
            i += 1
            continue
        if tok == "--":
            end_of_options = True
            i += 1
            continue
        if not tok.startswith("-") or tok == "-":
            positional.append(tok)
            i += 1
            continue

        if not positional:
            value_short = _GH_PRE_CMD_VALUE_SHORT
            value_long = _GH_PRE_CMD_VALUE_LONG
        elif positional[0] == "api":
            value_short = _GH_API_VALUE_SHORT
            value_long = _GH_API_VALUE_LONG
        else:
            value_short = _GH_DEFAULT_VALUE_SHORT
            value_long = _GH_DEFAULT_VALUE_LONG

        if tok.startswith("--"):
            if "=" in tok:
                flag_name, flag_val = tok.split("=", 1)
                _record(flag_name, flag_val)
                i += 1
                continue
            if tok in value_long:
                if i + 1 >= len(gh_args):
                    return (None, f"Blocked: gh option '{tok}' requires a value.")
                _record(tok, gh_args[i + 1])
                i += 2
                continue
            i += 1
            continue

        consumed_next = False
        for idx, ch in enumerate(tok[1:]):
            if ch in value_short:
                remainder = tok[idx + 2 :]
                if remainder:
                    val = remainder[1:] if remainder.startswith("=") else remainder
                    _record(f"-{ch}", val)
                else:
                    if i + 1 >= len(gh_args):
                        return (None, f"Blocked: gh option '-{ch}' requires a value.")
                    _record(f"-{ch}", gh_args[i + 1])
                    consumed_next = True
                break
        i += 2 if consumed_next else 1

    if len(repos) > 1:
        return (
            None,
            f"Blocked: agent-gh refuses duplicate -R/--repo flags ({', '.join(repos)}).",
        )

    return (
        ParsedGhCommand(
            positional=positional,
            repos=repos,
            method=method,
            fields=fields,
            input_file=input_file,
        ),
        None,
    )


def _human_review_block_message(repo_slug: str) -> str:
    return (
        f"Blocked: '{repo_slug}' requires human approval before merging "
        "(repo_policies = 'human-review'). Leave the PR open with label "
        "'needs-human-review' for a human maintainer to approve and merge."
    )


def _normalise_api_endpoint(endpoint: str) -> str:
    """Strip scheme/host, query string, fragment, and leading slashes from a `gh api` path."""
    cleaned = endpoint.strip()
    if cleaned.startswith(("http://", "https://")):
        cleaned = urllib.parse.urlsplit(cleaned).path
    else:
        cleaned = cleaned.split("?", 1)[0].split("#", 1)[0]
    cleaned = urllib.parse.unquote(cleaned)
    return cleaned.strip("/")


def _extract_api_repo(endpoint: str) -> tuple[str | None, re.Match[str] | None]:
    """Return `(owner/repo, match)` for a `gh api` endpoint, ignoring `{owner}`/`{repo}`."""
    repo_match = _GH_API_REPO_RE.match(endpoint)
    if not repo_match:
        return (None, None)
    ep_repo = repo_match.group(1)
    if "{" in ep_repo or "}" in ep_repo:
        return (None, repo_match)
    return (_normalise_repo_slug(ep_repo), repo_match)


def _extract_pr_url_repos(pos: list[str]) -> list[str]:
    """Extract unique `owner/repo` slugs from GitHub PR URL arguments in `gh pr ...` commands."""
    if len(pos) < 3 or pos[0] != "pr":
        return []
    repos: list[str] = []
    for arg in pos[2:]:
        m = _GH_PR_URL_REPO_RE.match(arg)
        if m:
            url_repo = _normalise_repo_slug(m.group(1))
            if url_repo not in repos:
                repos.append(url_repo)
    return repos


def validate_gh_args(
    gh_args: list[str],
    *,
    repo_slug: str,
    repo_policies: dict[str, str],
) -> str | None:
    """Return an error message if a `gh` command violates local repo merge policy."""
    parsed, parse_err = _parse_gh_args(gh_args)
    if parse_err:
        return parse_err
    assert parsed is not None

    normalised_policies = {k.lower(): v for k, v in repo_policies.items()}
    candidate_repos: list[str] = [_normalise_repo_slug(repo_slug)]
    if parsed.repos and parsed.repos[0] not in candidate_repos:
        candidate_repos.append(parsed.repos[0])

    pos = parsed.positional
    if len(pos) >= 2 and pos[0] == "pr" and pos[1] == "merge":
        for url_repo in _extract_pr_url_repos(pos):
            if url_repo not in candidate_repos:
                candidate_repos.append(url_repo)
        for slug in candidate_repos:
            if normalised_policies.get(slug.lower(), "autonomous") == "human-review":
                return _human_review_block_message(slug)
        return None

    if pos and pos[0] == "api":
        endpoint = _normalise_api_endpoint(pos[1]) if len(pos) >= 2 else ""
        ep_repo, repo_match = _extract_api_repo(endpoint)
        if ep_repo and ep_repo not in candidate_repos:
            candidate_repos.append(ep_repo)

        gated_repo = next(
            (
                slug
                for slug in candidate_repos
                if normalised_policies.get(slug.lower(), "autonomous") == "human-review"
            ),
            None,
        )
        if gated_repo is None:
            return None

        if parsed.method == "PUT":
            return (
                f"Blocked: HTTP PUT via `gh api` is disallowed on human-review repo "
                f"'{gated_repo}'. Leave the PR open with label 'needs-human-review' "
                "for a human maintainer to approve and merge."
            )

        resource_path = endpoint[repo_match.end() :] if repo_match else endpoint
        if _REST_MERGE_SEGMENT_RE.search(resource_path):
            return _human_review_block_message(gated_repo)

        is_graphql = endpoint.lower() == "graphql" or endpoint.lower().endswith("/graphql")
        if is_graphql:
            if parsed.input_file is not None:
                return (
                    f"Blocked: `gh api graphql --input` is disallowed on human-review repo "
                    f"'{gated_repo}' because the query payload cannot be verified."
                )
            for flag, field_expr in parsed.fields:
                key, _, val = field_expr.partition("=")
                if (
                    flag in {"-F", "--field"}
                    and key.strip().lower() == "query"
                    and val.lstrip().startswith("@")
                ):
                    return (
                        f"Blocked: `gh api graphql` query from file/stdin is disallowed on "
                        f"human-review repo '{gated_repo}' because the payload cannot be verified."
                    )
                if _GRAPHQL_MERGE_MUTATION_RE.search(field_expr):
                    return _human_review_block_message(gated_repo)

    return None


def build_agent_git_command(
    paths: GroundhogPaths,
    config: AgentGitConfig,
    git_args: list[str],
    *,
    agent_name: str | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build the `git` argv and environment for an agent-signed, broker-authenticated run."""
    groundhog_bin = shlex.quote(str(paths.launcher_script))
    cred_helper = f"!{groundhog_bin} agent-git credential"
    cmd = [
        "git",
        "-c",
        "gpg.format=ssh",
        "-c",
        f"user.signingkey={config.signing_key}",
        "-c",
        "commit.gpgsign=true",
        "-c",
        "url.https://github.com/.insteadOf=git@github.com:",
        "-c",
        "url.https://github.com/.insteadOf=ssh://git@github.com/",
        "-c",
        "credential.useHttpPath=true",
        "-c",
        "credential.helper=",
        "-c",
        f"credential.helper={cred_helper}",
        *git_args,
    ]
    resolved_author = agent_name or os.environ.get("AGENT_NAME") or config.default_agent_name
    env = os.environ.copy()
    env["GIT_COMMITTER_NAME"] = config.bot_name
    env["GIT_COMMITTER_EMAIL"] = config.bot_email
    env["GIT_AUTHOR_NAME"] = resolved_author
    env["GIT_AUTHOR_EMAIL"] = config.bot_email
    env["GIT_TERMINAL_PROMPT"] = "0"
    return cmd, env


def _extract_repo_flag(args: list[str]) -> str | None:
    parsed, err = _parse_gh_args(args)
    if err:
        raise ValueError(err)
    if parsed and parsed.repos:
        return parsed.repos[0]
    return None


def _infer_gh_repo(args: list[str]) -> str | None:
    """Infer target `owner/repo` from `-R`/`--repo`, `gh api` endpoint, or PR URL."""
    parsed, err = _parse_gh_args(args)
    if err:
        raise ValueError(err)
    assert parsed is not None
    if parsed.repos:
        return parsed.repos[0]
    pos = parsed.positional
    if pos and pos[0] == "api" and len(pos) >= 2:
        ep_repo, _ = _extract_api_repo(_normalise_api_endpoint(pos[1]))
        if ep_repo:
            return ep_repo
    pr_repos = _extract_pr_url_repos(pos)
    if pr_repos:
        return pr_repos[0]
    return None


def cmd_credential(
    config: AgentGitConfig,
    action: str,
    *,
    stdin: TextIO | None = None,
    out: TextIO | None = None,
) -> int:
    """Handle the Git credential helper protocol (`get`, `store`, `erase`)."""
    if action != "get":
        return 0
    stream_in = stdin or sys.stdin
    stream_out = out or sys.stdout

    attrs: dict[str, str] = {}
    for line in stream_in.read().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            attrs[k.strip()] = v.strip()

    if attrs.get("host") != "github.com":
        return 0
    slug = parse_github_path(attrs.get("path", ""))
    if not slug:
        return 0
    token = mint_repo_token(config, slug)
    print("protocol=https", file=stream_out)
    print("host=github.com", file=stream_out)
    print("username=x-access-token", file=stream_out)
    print(f"password={token}", file=stream_out)
    return 0


def cmd_agent_git(
    paths: GroundhogPaths,
    argv: list[str],
    *,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    """Entry point for `groundhog agent-git <subcommand>`."""
    out = out or sys.stdout
    err = err or sys.stderr

    if not argv or argv[0] in {"-h", "--help"}:
        print(
            "Usage: groundhog agent-git <subcommand> [args...]\n\n"
            "Subcommands:\n"
            "  store-key <pem-file>       Import GitHub App private key into macOS Keychain\n"
            "  token --repo <owner/repo>  Mint a 1-hour single-repo installation token\n"
            "  credential <action>        Git credential helper (get/store/erase)\n"
            "  git <git-args...>          Run git with agent signing key & 1-hour App token\n"
            "  gh <gh-args...>            Run gh with 1-hour single-repo App token\n"
            "  status                     Show agent-git configuration and readiness",
            file=out,
        )
        return 0

    sub = argv[0]
    rest = argv[1:]

    try:
        if sub == "store-key":
            if len(rest) != 1:
                print("Usage: groundhog agent-git store-key <path-to-private-key.pem>", file=err)
                return 2
            service = DEFAULT_KEYCHAIN_SERVICE
            with contextlib.suppress(FileNotFoundError, ValueError):
                service = AgentGitConfig.load(paths).keychain_service
            pem_path = Path(rest[0]).expanduser()
            store_app_key(pem_path, service=service)
            print(f"Stored GitHub App private key in Keychain service '{service}'.", file=out)
            print(f"You can now securely delete {pem_path}.", file=out)
            return 0

        config = AgentGitConfig.load(paths)

        if sub == "status":
            print(f"App ID:          {config.app_id}", file=out)
            print(f"Installation ID: {config.installation_id}", file=out)
            print(f"Bot committer:   {config.bot_name} <{config.bot_email}>", file=out)
            print(f"Default author:  {config.default_agent_name}", file=out)
            print(
                f"Signing key:     {config.signing_key} "
                f"({'present' if config.signing_key.is_file() else 'MISSING'})",
                file=out,
            )
            print(f"Branch prefix:   {config.allowed_branch_prefix}", file=out)
            try:
                load_app_key(config)
                print(f"Keychain key:    present ({config.keychain_service})", file=out)
            except RuntimeError:
                print(f"Keychain key:    MISSING ({config.keychain_service})", file=out)
            if config.repo_policies:
                print("Repo policies:", file=out)
                for repo, policy in sorted(config.repo_policies.items()):
                    print(f"  {repo}: {policy}", file=out)
            return 0

        if sub == "token":
            repo = _extract_repo_flag(rest)
            if not repo:
                repo = detect_current_repo(Path.cwd())
            print(mint_repo_token(config, repo), file=out)
            return 0

        if sub == "credential":
            action = rest[0] if rest else "get"
            return cmd_credential(config, action, out=out)

        if sub == "git":
            if not rest:
                print("Usage: groundhog agent-git git <git-args...>", file=err)
                return 2
            cwd = Path.cwd()
            parsed, global_err = parse_git_global_args(rest, cwd=cwd)
            if global_err:
                print(global_err, file=err)
                return 1
            if parsed is not None and parsed.subcommand == "push":
                branch = detect_current_branch(parsed.effective_cwd)
                blocked = validate_push_args(
                    rest,
                    current_branch=branch,
                    allowed_prefix=config.allowed_branch_prefix,
                )
                if blocked:
                    print(blocked, file=err)
                    return 1
            cmd, env = build_agent_git_command(paths, config, rest)
            proc = subprocess.run(cmd, cwd=cwd, env=env, check=False)
            return proc.returncode

        if sub == "gh":
            if not rest:
                print("Usage: groundhog agent-git gh <gh-args...>", file=err)
                return 2
            cwd = Path.cwd()
            repo = _infer_gh_repo(rest) or detect_current_repo(cwd)
            blocked = validate_gh_args(rest, repo_slug=repo, repo_policies=config.repo_policies)
            if blocked:
                print(blocked, file=err)
                return 1
            token = mint_repo_token(config, repo)
            env = os.environ.copy()
            env["GH_TOKEN"] = token
            env.pop("GITHUB_TOKEN", None)
            proc = subprocess.run(["gh", *rest], cwd=cwd, env=env, check=False)
            return proc.returncode

        print(f"Unknown agent-git subcommand: {sub}", file=err)
        return 2
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=err)
        return 1
