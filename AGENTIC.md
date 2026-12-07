# Getting started with Groundhog for agentic development

Coding agents work best when they can run freely, but sharing your raw host environment exposes your SSH keys, cloud tokens, and production repos. Groundhog provides a practical baseline for running Google Antigravity on macOS with sensible boundaries.

## 1. Enable the opt-in agent baselines

In your `custom/config.yml` (or per-machine `ansible/vars/config.yml`), turn on the agent roles you use:

```yaml
antigravity_enabled: true
agent_git_enabled: true

# Optional: customise Antigravity CLI trusted workspaces
antigravity_trusted_workspaces:
  - "{{ home_dir }}/Code"
```

Add the matching casks to `custom/Brewfile` (for example `cask "antigravity"`, `cask "antigravity-cli"`), then apply:

```nu
cd ~/groundhog
./groundhog ansible --tags "homebrew,agents,dev-tools"
```

What those roles configure:
- Antigravity CLI (`roles/antigravity`): writes `~/.gemini/antigravity-cli/settings.json` with templated `trustedWorkspaces` (no hardcoded home-directory paths), links `skills/groundhog` into `~/.gemini/config/skills`, and removes any legacy Groundhog symlink in `~/.gemini/antigravity/skills` so Antigravity does not load skills twice.
- Agent GitHub broker (`roles/agent_git`): templates `~/.config/groundhog/agent-git.json`, installs `~/.local/bin/agent-git` and `~/.local/bin/agent-gh` (1-hour single-repo GitHub App tokens plus a dedicated signing-only SSH key at `~/.config/groundhog/agent_sign_ed25519.pub`, leaving your Secretive master keys untouched), links `skills/agent-git` into `~/.gemini/config/skills`, and removes legacy symlinks from retired skill directories.

## 2. Defence in depth (why host-level rules alone are not enough)

Software deny lists catch mistakes, but they are not OS boundaries — an unsandboxed host process running under your UID can read whatever your user account can read. Groundhog layers four hard boundaries underneath the agent:

| Layer | What Groundhog enforces | Why it matters |
|-------|-------------------------|----------------|
| Hardware-bound SSH | [Secretive](https://github.com/maxgoedjen/secretive) Secure Enclave keys + `ForwardAgent no` | There is no `~/.ssh/id_ed25519` file on disk for an agent to exfiltrate. |
| Supply-chain cooldowns | 7-day release delays in `uv` (`exclude-newer = "7 days"`), `mise` (`minimum_release_age = "7d"`), `npm` (`min-release-age=7` + `ignore-scripts=true`), and `bun` (`~/.bunfig.toml`: `minimumReleaseAge = 604800`) + venv-only `pip` | Blocks freshly published supply-chain malware (TeamPCP-style attacks) and malicious `postinstall` hooks when agents install dependencies. |
| Git and secret hygiene | Global Git `init.templateDir` Gitleaks hook, `pre-commit` + `pre-push` Gitleaks range scanning, `git` `fsckObjects=true`, `trufflehog`, `osv-scanner` | Every brand-new repo gets staged-secret protection automatically, and `--no-verify` commits are caught before push. |
| Container and host walls | Root-owned PAM staging (`/usr/local/lib/pam/`), OrbStack LAN/SSH exposure off, macOS Firewall + Stealth Mode, 60s `sudo` cache (no `NOPASSWD`), offline `agent-box` | Keeps local services off the LAN, stops user-writable PAM escalation, and gives you a zero-credential container sandbox on demand. |

## 3. Run parallel agents cleanly with `gwt` and `sesh`

Running two agents in the same checkout corrupts lockfiles and creates conflicts over uncommitted edits. Groundhog ships a `gwt` helper in Nushell (`autoload/git.nu`) wired to `sesh` and `tmux`:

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

When you want to inspect an unfamiliar repository, test an autonomous loop, or run untrusted install or test scripts, use `agent-box` (`~/.local/bin/agent-box` / `autoload/orb.nu`). It auto-starts OrbStack if stopped, auto-builds Groundhog's lightweight non-root `groundhog-agent-box:latest` image (Python 3.13, `uv` with 7-day cooldown, `ruff`, `pytest`, `git`, `ripgrep`, `make`), and launches a disposable container (`--rm --init`) with:

- Non-root execution and resource caps: `--user 1000:1000`, `--read-only` root filesystem, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--pids-limit 256`, `--memory 4g`, and `--cpus 4` (tunable via `--memory` / `--cpus`).
- Only your target directory mounted at `/workspace`, with sensitive-dir mount guards: refuses to mount `/`, `/Users`, `$HOME`, `~/.config`, or `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.config/groundhog`, `~/.config/gh` (and their subtrees) unless you explicitly pass `--allow-sensitive-dir`.
- Read-only `.git` by default: overlays `${MOUNT_DIR}/.git` at `/workspace/.git:ro` and refuses symlinked `.git` paths so untrusted code cannot tamper with Git hooks or `.git/config` (pass `--rw-git` only when read-write `.git` access is needed).
- Network disabled by default (`--network=none`; pass `--net` only when outbound access is required).

```nu
# Offline interactive sandbox on the current directory
agent-box

# Run tests/verify offline in a worktree
agent-box -- make verify
agent-box --dir ../wt -- uv run pytest -q

# Rebuild the local groundhog-agent-box image
agent-box --build

# Custom image with outbound network and higher memory cap
agent-box --net --memory 8g --image python:3.13-slim
```

## 5. Autonomous GitHub workflow (`agent-git` and `agent-gh`)

When `agent_git_enabled` is on, agents sign commits with a dedicated, revocable signing-only SSH key (`~/.config/groundhog/agent_sign_ed25519.pub`) and push or open PRs via 1-hour, single-repository GitHub App tokens, leaving your Secretive master keys untouched:

```nu
agent-git switch -c agent/antigravity/fix-parser
agent-git add src/parser.py
with-env { AGENT_NAME: "Antigravity Agent" } { agent-git commit -m "Fix edge case in parser" }
agent-git push -u origin agent/antigravity/fix-parser
agent-gh pr create --fill --label agent-authored
```

- `agent-git` blocks global `-c`, `--config-env`, `--exec-path`, `--git-dir`, and `--work-tree` overrides, restricts `git push` to an explicit allowlist of safe flags, and rejects direct pushes to `main`/`master` or non-`agent/*` branches.
- Unlisted repos default to `autonomous`. Repos listed as `human-review` in `agent_git_repo_policies` block `agent-gh pr merge` as well as `agent-gh api` merge mutations (HTTP `PUT`, REST merge endpoints, GraphQL merge mutations, and unverified `--input`/`@file` GraphQL payloads) locally. Server-side GitHub Branch Rulesets remain the authoritative security boundary (see [SECURITY.md](SECURITY.md)).
- Run `./groundhog agent-git status` to inspect App ID, signing key, Keychain status, and repo policies.

## 6. Secrets and MCP hygiene

- Organise secrets outside Groundhog. Groundhog does not keep a plaintext secrets file on disk. Use your preferred secrets manager (such as 1Password CLI `op run`, macOS Keychain, or `sops`/`age`) to inject credentials per command instead of exporting them globally or dropping live `.env` files inside agent workspaces.
- Prefer local CLIs over stacking MCP servers. Tools like `gh`, `uv`, `ruff`, `ast-grep`, `jq`, `yq`, and `difftastic` burn far fewer context tokens than large MCP schemas and avoid running unpinned `npx -y` servers.
- Keep `AGENTS.md` and `skills/groundhog/SKILL.md` wired up. Both `groundhog` and `custom.example/` include `AGENTS.md`, and `skills/groundhog/SKILL.md` teaches any coding agent how to install apps, edit dotfiles, and verify changes declaratively. When the corresponding agent flags are on, Groundhog installs skills into `~/.gemini/config/skills`.
