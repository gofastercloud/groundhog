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

## 5. Vendor-agnostic autonomous agency (`groundhog-agency`)

Enable `agency_enabled: true` and `agent_git_enabled: true` to run `groundhog-agency/install.py --link-skills` (installing `agency-*` prefixed copies across the 3 canonical directories `~/.claude/skills`, `~/.gemini/config/skills`, and `~/.agents/skills`, plus cleaning legacy links), install the 5 CLI wrappers (`agency-install`, `agency-dash`, `agency-report`, `agency-kb`, `agency-gtq`), and back your cross-project BM25 knowledge base (`~/.agency-kb`) in `custom/agency-kb/` for cross-Mac sync:

```nu
# One-command repo onboarding (files, readiness pre-flight, CODEOWNERS, labels, signed ruleset, setup PR)
agency-install /path/to/repo --required-check verify --ship

# Launch orchestrator + live tmux dashboard
agency-dash up --vendor claude   # or --vendor codex

# Search your cross-project second brain & check first-pass reviewer metrics
agency-kb search "ffmpeg audio" --top 5
agency-report
```

Harness highlights in `groundhog-agency`:
- **Vendor-neutral roles**: `implementer`, `reviewer`, `scout`, and read-only web `researcher` (`WebSearch`/`WebFetch`, no `Bash`), plus `@AGENTS.md` import in `CLAUDE.md` and Codex `agents/openai.yaml` policies keeping `/spec`, `/full-auto`, and `/architect` strictly user-invoked.
- **Gated autonomous merges**: pass `--required-check <NAME>` on `autonomous` broker repos to enable GitHub `allow_auto_merge`, require passing CI status checks in the branch ruleset, grant narrow trailing-wildcard `agent-gh pr merge --squash --auto --delete-branch` permissions (while keeping `--admin` and unscoped `agent-gh api` denied), and confine `gtq.py` `agent-gh issue edit` checks to labels only.
- **Offline verification & cross-project KB**: implementers and reviewers run verify commands inside offline `agent-box` by default (plus visual screenshot checks on UI work alongside `/frontend-design`), sign commits via `agent-git` (origin-pinned pushes only), and distil build learnings into `custom/agency-kb/` via `/retro`. (`groundhog-agency` also works standalone without Groundhog — see its [USAGE.md](https://github.com/gofastercloud/groundhog-agency/blob/main/USAGE.md).)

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
