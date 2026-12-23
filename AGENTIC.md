# Getting started with Groundhog for agentic development

Coding agents work best when they can run freely, but sharing your raw host environment exposes your SSH keys, cloud tokens, and production repos. Groundhog provides a practical baseline for running Google Antigravity on macOS with sensible boundaries.

## 1. Enable the opt-in agent baselines

In your `custom/config.yml` (or per-machine `ansible/vars/config.yml`), turn on the agent roles you use:

```yaml
antigravity_enabled: true

# Optional: customise Antigravity CLI trusted workspaces
antigravity_trusted_workspaces:
  - "{{ home_dir }}/Code"
```

Add the matching casks to `custom/Brewfile` (for example `cask "antigravity"`, `cask "antigravity-cli"`), then apply:

```nu
cd ~/groundhog
./groundhog ansible --tags "homebrew,agents,dev-tools"
```

What that role configures:
- Antigravity CLI (`roles/antigravity`): writes `~/.gemini/antigravity-cli/settings.json` with templated `trustedWorkspaces` (no hardcoded home-directory paths), links `skills/groundhog` into `~/.gemini/config/skills`, and removes any legacy Groundhog symlink in `~/.gemini/antigravity/skills` so Antigravity does not load skills twice.

## 2. Defence in depth (why host-level rules alone are not enough)

Software deny lists catch mistakes, but they are not OS boundaries — an unsandboxed host process running under your UID can read whatever your user account can read. Groundhog layers four hard boundaries underneath the agent:

| Layer | What Groundhog enforces | Why it matters |
|-------|-------------------------|----------------|
| Hardware-bound SSH | [Secretive](https://github.com/maxgoedjen/secretive) Secure Enclave keys + `ForwardAgent no` | There is no `~/.ssh/id_ed25519` file on disk for an agent to exfiltrate. |
| Supply-chain cooldowns | 7-day release delays in `uv` (`exclude-newer = "7 days"`), `mise` (`minimum_release_age = "7d"`), `npm` (`min-release-age=7` + `ignore-scripts=true`), and `bun` (`~/.bunfig.toml`: `minimumReleaseAge = 604800`) + venv-only `pip` | Blocks freshly published supply-chain malware (TeamPCP-style attacks) and malicious `postinstall` hooks when agents install dependencies. |
| Git and secret hygiene | Global Git `init.templateDir` Gitleaks hook, `pre-commit` + `pre-push` Gitleaks range scanning, `git` `fsckObjects=true`, `trufflehog`, `osv-scanner` | Every brand-new repo gets staged-secret protection automatically, and `--no-verify` commits are caught before push. |
| Host walls | Root-owned PAM staging (`/usr/local/lib/pam/`), OrbStack LAN/SSH exposure off, macOS Firewall + Stealth Mode, 60s `sudo` cache (no `NOPASSWD`) | Keeps local services off the LAN and stops user-writable PAM escalation. |

## 3. Run parallel agents cleanly with `gwt`

Running two agents in the same checkout corrupts lockfiles and creates conflicts over uncommitted edits. Groundhog ships a `gwt` helper in Nushell (`autoload/git.nu`) for fast sibling worktrees:

```nu
# Spin up a sibling worktree on a new branch and cd straight into it
gwt add feat/auth-refresh

# List active worktrees as a structured Nushell table
gwt

# Jump back into an existing worktree
gwt open feat/auth-refresh

# Clean up once the PR is merged
gwt rm feat/auth-refresh
```

If a repo has a `.worktreeinclude` file (one relative path per line, such as local non-secret config files), `gwt add` copies those into the fresh worktree automatically (while blocking absolute paths, `..` traversal, and symlinks).

## 4. Secrets and MCP hygiene

- Organise secrets outside Groundhog. Groundhog does not keep a plaintext secrets file on disk. Use your preferred secrets manager (such as 1Password CLI `op run`, macOS Keychain, or `sops`/`age`) to inject credentials per command instead of exporting them globally or dropping live `.env` files inside agent workspaces.
- Prefer local CLIs over stacking MCP servers. Tools like `gh`, `uv`, `ruff`, `ast-grep`, `jq`, `yq`, and `difftastic` burn far fewer context tokens than large MCP schemas and avoid running unpinned `npx -y` servers.
- Keep `AGENTS.md` and `skills/groundhog/SKILL.md` wired up. Both `groundhog` and `custom.example/` include `AGENTS.md`, and `skills/groundhog/SKILL.md` teaches any coding agent how to install apps, edit dotfiles, and verify changes declaratively. When the corresponding agent flags are on, Groundhog installs skills into `~/.gemini/config/skills`.
