# Getting Started with Groundhog for Agentic Development

Coding agents are genuinely fun to work with when they have room to run, and genuinely nerve-racking when they share your raw host environment with your SSH keys, cloud tokens, and production repos.

Groundhog gives you a calm, practical baseline for running agents like Claude Code, Google Antigravity, Codex, or OpenCode on macOS without either living in fear or crippling your daily flow.

## 1. Enable the opt-in agent baselines

In your `custom/config.yml` (or per-machine `ansible/vars/config.yml`), flip on the agents you actually use:

```yaml
claude_code_enabled: true
antigravity_enabled: true
codex_enabled: true
agent_git_enabled: true
agency_enabled: true
agency_repo_dir: "{{ home_dir }}/Code/projects/groundhog-agency"

# Optional: block extra private directories in Claude Code
claude_code_extra_deny:
  - "Read(~/.work-secrets/**)"

# Optional: customise Antigravity CLI trusted workspaces
antigravity_trusted_workspaces:
  - "{{ home_dir }}/Code"
```

Add the matching casks to `custom/Brewfile` (for example `cask "claude-code@latest"`, `cask "antigravity"`, `cask "antigravity-cli"`), then apply:

```nu
cd ~/groundhog
./groundhog ansible --tags "homebrew,agents,dev-tools"
```

What those roles configure for you:
- **Claude Code** (`roles/claude_code`): merges OS-level Seatbelt sandboxing (`sandbox.enabled: true`, `allowUnsandboxedCommands: false`), Seatbelt `sandbox.filesystem.denyRead` blocks (`~/.ssh`, `~/.aws`, `~/.config/gh`, `~/.config/groundhog`, `~/.config/private`, `~/.gnupg`, `~/.kube`, `~/.netrc`, `~/.secrets`, `~/.supabase`, `~/.terraform.d`, `.env*`, `*.pem`, `*.key`), matching `Read`/`Edit`/`Write` deny rules (including `~/.config/groundhog/**`), destructive push blocks (`git push --force`, `--force-with-lease`, `+*`, `--delete`), and an automatic `ruff` formatter hook into `~/.claude/settings.json` without overwriting your existing plugins, theme, or model settings.
- **Antigravity CLI** (`roles/antigravity`): writes `~/.gemini/antigravity-cli/settings.json` with templated `trustedWorkspaces` (no hardcoded home-directory paths), links `skills/groundhog` into `~/.gemini/config/skills`, and removes any legacy Groundhog symlink in `~/.gemini/antigravity/skills` (so Antigravity does not load skills twice).
- **Codex CLI** (`roles/codex`): scaffolds `~/.codex/config.toml` (`force: false`) with `approval_policy = "on-request"`, `sandbox_mode = "workspace-write"`, `network_access = false`, and `shell_environment_policy` (`inherit = "core"`), links `skills/groundhog` into `~/.agents/skills` (Codex's user skill directory), and removes any legacy Groundhog symlink in `~/.codex/skills`.
- **Agent GitHub broker** (`roles/agent_git`): templates `~/.config/groundhog/agent-git.json`, installs `~/.local/bin/agent-git` and `~/.local/bin/agent-gh` (1-hour single-repo GitHub App tokens + dedicated signing-only SSH key at `~/.config/groundhog/agent_sign_ed25519.pub`, keeping your Secretive master keys untouched), links `skills/agent-git` into the 3 canonical directories (`~/.claude/skills`, `~/.gemini/config/skills`, `~/.agents/skills`), and removes legacy symlinks in `~/.gemini/antigravity/skills` and `~/.codex/skills`.

## 2. Defence in depth (why deny lists alone are not enough)

Agent deny lists are helpful guardrails, not hard OS boundaries. Even with Claude Code's Seatbelt `sandbox.filesystem.denyRead`, an unsandboxed host process running under your UID can still read whatever your user account can read. Groundhog layers four real boundaries underneath the agent:

| Layer | What Groundhog enforces | Why it matters |
|-------|-------------------------|----------------|
| **Hardware-bound SSH** | [Secretive](https://github.com/maxgoedjen/secretive) Secure Enclave keys + `ForwardAgent no` | There is no `~/.ssh/id_ed25519` file on disk for an agent to exfiltrate. |
| **Supply-chain cooldowns** | 7-day release delays in `uv` (`exclude-newer = "7 days"`), `mise` (`minimum_release_age = "7d"`), `npm` (`min-release-age=7` + `ignore-scripts=true`), and `bun` (`~/.bunfig.toml`: `minimumReleaseAge = 604800`) + venv-only `pip` | Blocks freshly published supply-chain malware (TeamPCP-style attacks) and malicious `postinstall` hooks when agents install dependencies. |
| **Git & secret hygiene** | Global Git `init.templateDir` Gitleaks hook, `pre-commit` + `pre-push` Gitleaks range scanning, `git` `fsckObjects=true`, `trufflehog`, `osv-scanner` | Every brand-new repo gets staged-secret protection automatically, and `--no-verify` commits are caught before push. |
| **Container & host walls** | Root-owned PAM staging (`/usr/local/lib/pam/`), OrbStack LAN/SSH exposure off, macOS Firewall + Stealth Mode, 60s `sudo` cache (no `NOPASSWD`), offline `agent-box` | Keeps local services off the LAN, stops user-writable PAM escalation, and gives you a zero-credential container sandbox on demand. |

## 3. Run parallel agents cleanly with `gwt` + `sesh`

Running two agents in the same checkout is the fastest way to corrupt lockfiles and fight over uncommitted edits. Groundhog ships a `gwt` helper in Nushell (`autoload/git.nu`) wired to `sesh` and `tmux`:

```nu
# Spin up a sibling worktree on a new branch and jump straight into its tmux session
gwt add feat/auth-refresh --sesh

# List active worktrees as a structured Nushell table
gwt

# Jump back into an existing worktree session
gwt open feat/auth-refresh

# Clean up once the PR is merged
gwt rm feat/auth-refresh
```

If a repo has a `.worktreeinclude` file (one relative path per line, such as local non-secret config files), `gwt add` copies those into the fresh worktree automatically.

## 4. Isolate untrusted repos and test runs with `agent-box`

When you want to poke at an unfamiliar repository, test an autonomous loop, or run untrusted install/test scripts, use `agent-box` (`~/.local/bin/agent-box` / `autoload/orb.nu`). It auto-starts OrbStack if stopped, auto-builds Groundhog's lightweight non-root `groundhog-agent-box:latest` image (Python 3.13, `uv` with 7-day cooldown, `ruff`, `pytest`, `git`, `ripgrep`, `make`), and launches a disposable container (`--rm --init`) with:
- **Non-root & resource caps**: `--user 1000:1000`, `--read-only` root filesystem, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--pids-limit 256`, `--memory 4g`, and `--cpus 4` (tunable via `--memory` / `--cpus`)
- **Only your target directory at `/workspace` + sensitive-dir mount guards**: refuses to mount `/`, `/Users`, `$HOME`, `~/.config`, or `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.config/groundhog`, `~/.config/gh` (and their subtrees) unless you explicitly pass `--allow-sensitive-dir`
- **Read-only `.git` by default**: overlays `${MOUNT_DIR}/.git` at `/workspace/.git:ro` and refuses symlinked `.git` paths so untrusted code cannot tamper with Git hooks or `.git/config` (pass `--rw-git` only when read-write `.git` access is intentionally needed)
- **Network disabled by default** (`--network=none`; pass `--net` only when outbound access is actually required)

```nu
# Offline interactive sandbox on the current directory
agent-box

# Run tests/verify offline in a worktree (default in groundhog-agency)
agent-box -- make verify
agent-box --dir ../wt -- uv run pytest -q

# Rebuild the local groundhog-agent-box image
agent-box --build

# Custom image with outbound network and higher memory cap
agent-box --net --memory 8g --image python:3.13-slim
```

## 5. Single-runtime autonomous agency (`groundhog-agency`)

Enable `agency_enabled: true` and `agent_git_enabled: true` to run `groundhog-agency/install.py --link-skills` (installing `agency-*` prefixed skill copies with `.groundhog-agency` markers into `~/.gemini/config/skills` and `~/.agents/skills`, plus removing legacy links in `~/.codex/skills` and `~/.gemini/antigravity/skills`), install the 5 Groundhog CLI wrappers (`agency-install`, `agency-ops`, `agency-board`, `agency-gtq`, `agency-kb`) pointing at `install.py` and `harness/tools/`, and back your cross-project BM25 knowledge base (`~/.agency-kb`) in `custom/agency-kb/` for cross-Mac sync:

```nu
# One-command repo onboarding (files, readiness pre-flight, CODEOWNERS, labels, signed ruleset, setup PR)
agency-install /path/to/repo --required-check verify --ship

# Search your cross-project second brain & check first-pass reviewer metrics
agency-kb search "ffmpeg audio" --top 5
agency-gtq metrics

# Deterministic orchestration (sync, pick, claim, ws, ship, watch, digest, handoff) & local board UI
agency-ops ws status
agency-ops watch
agency-ops digest --days 7 --format markdown
agency-board up
```

### The 9-skill workflow

| Skill | Purpose |
|---|---|
| `/agency-research <question>` | Budgeted parallel primary-source research (`researcher` read-only web + `scout` codebase) via `.agents/workflows/research_batch.py` with straggler cancellation before `/agency-spec` |
| `/agency-architect [path]` | Surveys git-churn hotspots via `.agents/workflows/architect_audit.py` to find shallow modules and deepening refactor candidates (read-only; user-invoked only) |
| `/agency-spec <idea>` | Consults `~/.agency-kb`, grills requirements (`ask_question` / `/grill-me`), creates a `spec` issue + small vertical-slice tickets, and links them via comment (user-invoked only) |
| `/agency-next [N]` | Syncs `main` (updating `~/.agency/board.db`), runs `.agents/workflows/next_batch.py` (default 2, max 3), claims disjoint tickets → provisions git-free `.ws/t-<N>` CoW workspaces (`agency-ops ws create`) → packs context (`repomap.py pack`) → VCS-blind `implementer` → zero-token `precheck.py --ws` gate → fresh-context VCS-blind `reviewer` → `agency-ops ship --ws` |
| `/agency-next-all [max]` | Drains the `ready-for-agent` backlog via `.agents/workflows/next_batch.py` (`run_all: true`, streaming DAG pool with concurrency 4–6) until empty, blocked, human-review capped, or context/usage limits trigger |
| `/agency-full-auto <idea>` | Opt-in, user-invoked one-shot pipeline: KB + `scout` → spec + tickets → `/agency-next-all` → `/agency-retro` |
| `agency-frontend-design` | Anti-slop UI, typography, layout, and desktop + mobile `/browser` screenshot verification rules (**mandatory and auto-applied** on UI, styling, and rendered-media tickets) |
| `/agency-retro [scope]` | Distils recent PRs and `.agency/verdicts.csv` into `~/.agency-kb/` BM25 notes via `agency-kb add`, checks `agency-gtq metrics`, and suggests `AGENTS.md` updates |
| `/agency-handoff` | Rewrites `STATUS.md` (≤40 lines) and triggers invisible continuation handoff via `agency-ops handoff` |

### Single-runtime harness layout & model tiering

`groundhog-agency` installs one clean `.agents/` layout from three source layers (`harness/core/` → `.agents/{orchestrator.md,roles/,skills/}`, `harness/tools/` → `.agents/{guards,kb,gtq,board,board_ui,ops,workspace,precheck,repomap,trim}.py`, and `harness/runtime/` → `.agents/{env,hooks,plugins}.py`, `.agents/hooks.json`, and `.agents/workflows/`) with 4 shared roles (`implementer` & `reviewer` VCS-blind inside `.ws/t-<N>`, `scout`, and read-only web `researcher`):

- **Interactive primitives**: `/agency-spec` uses `ask_question` / `/grill-me`; `agency-frontend-design` verifies desktop + mobile screenshots via `/browser`; parallel fan-out uses `run_workflow` scripts in `.agents/workflows/` (reserve `/swarm` for tightly coupled single-PR work); outer-loop scheduling uses `/goal`, `/schedule`, and `/automation`.
- **3-tier model cascading** (`medium` / `inherit` is the default for orchestrator sessions, M-ticket `implementer`s, and `reviewer`s; never switch models mid-thread past 50k context — use `/agency-handoff` or spawn a fresh subagent instead):

| Tier | Roles | Setting |
|---|---|---|
| **Tier 1 (`high`/`pro`)** | Reserved strictly for `/agency-spec`, `/agency-architect`, and retry `#2` escalations | `pro` (never interactive sessions, M-ticket `implementer`, or `reviewer`) |
| **Tier 2 (`medium` default)** | Orchestrator, M-ticket `implementer`, `reviewer`, `/agency-retro`, `researcher` | `medium` / `inherit` |
| **Tier 3 (`flash`)** | S-ticket `implementer`, `scout` (`file:line` lookups) | `flash` / `flash_lite` |

### Deterministic tools & runtime guards

All tools in `harness/tools/` and `harness/runtime/` are Python 3.9+ stdlib-only (`python3 -I` safe):

- **Orchestration & CoW workspaces (`ops.py`, `workspace.py`)**: `agency-ops` (`sync`, `pick`, `claim`, `ws`, `ship`, `board`, `watch`, `digest`, `handoff`) provisions git-free `.ws/t-<N>` CoW workspaces (`cp -c -R` on macOS APFS, `cp --reflink=auto -R` on Linux, or stdlib copy fallback), and `ship --ws` publishes via server-signed GitHub GraphQL `createCommitOnBranch` (`agent-gh`) or HTTPS `git-fallback` (`--shared --no-checkout` + `agent-git push`) before cleaning `.ws/t-<N>`.
- **Multi-project Kanban board (`board.py`, `board_ui.py`)**: `agency-board` (`cli`, `up`, `down`, `restart`, `status`, `sync`) and `agency-ops board` maintain `~/.agency/board.db` (WAL mode) and serve a strict `127.0.0.1` loopback web UI.
- **Zero-token pre-review gate (`precheck.py`)**: diffs `.ws/t-<N>` against its recorded `base_commit` via `workspace.py` (or checks out `--branch` in a detached worktree), verifies `guards.diff_problems` protected paths, `## Expected files` scope, and skipped/deleted test regressions, and runs verification inside offline `agent-box`, handing `reviewer` a JSON receipt + filtered diff for a 1–2 turn fast-path audit.
- **AST symbol mapping (`repomap.py`) & CLI output compression (`trim.py`)**: `outline`, `map`, and `pack <N>` emit token-budgeted `symbol:start-end` maps so agents read only the lines they need; `trim.py` transparently caps noisy `pytest`, `make verify`, `ruff`, `pyright`, and `git diff`/`status` output (auto-detecting `rtk` with stdlib fallback) while preserving exit codes and failure lines.
- **Runtime hooks, guards & plugin hygiene (`hooks.py`, `guards.py`, `env.py`, `plugins.py`)**: `.agents/hooks.json` invokes `python3 -I ./hooks.py` to enforce fail-closed `PreToolUse` credential, VCS-blind `.ws/t-<N>`, `origin`-pinned push, and 250-line read/dedup guards (`guards.py`), `PostToolUse` `ruff` auto-formatting, and `PreInvocation` turn (`25`/`40`) and context (`120k`/`180k`) circuit breakers with invisible auto-handoff via `agency-ops handoff`; `plugins.py` audits and stashes heavy global plugins (`~/.gemini/config/plugins/` → `~/.gemini/plugins-stash/`) with per-workspace opt-in via `.agents/plugins.json`.
- **`run_workflow` scripts (`.agents/workflows/`)**: `next_batch.py` (streaming DAG pool), `research_batch.py`, and `architect_audit.py` fan out deterministic parallel work with structured JSON outputs.
- **Gated autonomous merges**: pass `--required-check <NAME>` on `autonomous` broker repos to enable GitHub `allow_auto_merge`, require passing CI status checks in the branch ruleset, grant narrow trailing-wildcard `agent-gh pr merge --squash --auto --delete-branch` permissions (while keeping `--admin` and unscoped `agent-gh api` denied), and confine `agent-gh issue edit` checks in `guards.py` to labels only (`agency-gtq` logs reviewer verdicts and factory metrics). (`groundhog-agency` also works standalone without Groundhog — see its [USAGE.md](https://github.com/gofastercloud/groundhog-agency/blob/main/USAGE.md).)

## 6. Autonomous GitHub workflow (`agent-git` & `agent-gh`)

When `agent_git_enabled` is on, agents sign commits with a dedicated, revocable signing-only SSH key (`~/.config/groundhog/agent_sign_ed25519.pub`) and push/PR via **1-hour, single-repository** GitHub App tokens — leaving your Secretive master keys untouched:

```nu
agent-git switch -c agent/codex/fix-parser
agent-git add src/parser.py
with-env { AGENT_NAME: "Codex Agent" } { agent-git commit -m "Fix edge case in parser" }
agent-git push -u origin agent/codex/fix-parser
agent-gh pr create --fill --label agent-authored
```

- `agent-git` blocks global `-c`, `--config-env`, `--exec-path`, `--git-dir`, and `--work-tree` overrides, restricts `git push` to an explicit allowlist of safe flags, and rejects direct pushes to `main`/`master` or non-`agent/*` branches.
- Unlisted repos default to `autonomous`. Repos listed as `human-review` in `agent_git_repo_policies` block `agent-gh pr merge` as well as `agent-gh api` merge mutations (HTTP `PUT`, REST merge endpoints, GraphQL merge mutations, and unverified `--input`/`@file` GraphQL payloads) locally — backing up server-side GitHub Branch Rulesets, which remain the authoritative security boundary (see [SECURITY.md](SECURITY.md)).
- Run `./groundhog agent-git status` to inspect App ID, signing key, Keychain status, and repo policies.

## 7. Secrets & MCP hygiene

- **Organise secrets outside Groundhog.** Groundhog deliberately avoids keeping a plaintext secrets file on disk. Use your preferred secrets manager (such as 1Password CLI `op run`, macOS Keychain, or `sops`/`age`) to inject credentials per command rather than exporting them globally or dropping live `.env` files inside agent workspaces.
- **Prefer local CLIs over stacking MCP servers.** Tools like `gh`, `uv`, `ruff`, `ast-grep`, `jq`, `yq`, and `difftastic` burn far fewer context tokens than bloated MCP schemas and avoid running unpinned `npx -y` servers.
- **Keep `AGENTS.md` and `skills/groundhog/SKILL.md` wired up.** Both `groundhog` and `custom.example/` include `AGENTS.md` (with a `CLAUDE.md` `@AGENTS.md` pointer), and `skills/groundhog/SKILL.md` teaches any coding agent how to install apps, edit dotfiles, and verify changes declaratively. When the corresponding agent flags are on, Groundhog installs skills into the 3 canonical directories: `~/.claude/skills`, `~/.gemini/config/skills`, and `~/.agents/skills`.
