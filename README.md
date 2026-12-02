# Groundhog

<p align="center">
  <img src="docs/images/groundhog-logo.jpg" alt="Groundhog: automated macOS workstation setup" width="320">
</p>

> Wake up on a brand-new Mac, run one script, and get the exact same desk back.

**Interactive site:** [groundhog.davebarton.cc](https://groundhog.davebarton.cc/) · **Agentic coding guide:** [AGENTIC.md](AGENTIC.md) · **Security policy:** [SECURITY.md](SECURITY.md) · **Agent skill:** [skills/groundhog/SKILL.md](skills/groundhog/SKILL.md) · **Changelog:** [CHANGELOG.md](CHANGELOG.md)

Groundhog is a macOS workstation setup built on [Ansible](https://docs.ansible.com/), [Homebrew](https://brew.sh/), [GNU Stow](https://www.gnu.org/software/stow/), and a zero-dependency Python CLI + `curses` TUI (`./groundhog`). It sets up a Nushell-first terminal (Ghostty, tmux, Neovim, Catppuccin Mocha), `uv`, `mise`, `npm`, and `bun` with 7-day supply-chain cooldowns, post-quantum-first SSH with [Secretive](https://github.com/maxgoedjen/secretive), root-owned `sudo` PAM staging, sensible macOS defaults, VS Code settings and extensions, and hardened OrbStack settings.

The twist is the **`custom/` overlay**. Everything personal (paid apps, Mac App Store installs, homelab SSH hosts, cloud profiles, YubiKey or fingerprint-key plumbing, and your Dock) lives in your own separate private Git repo cloned into `custom/`. Groundhog ignores `custom/`, so you can pull updates from upstream forever without fighting merge conflicts in your Brewfile or worrying about accidentally pushing private config to a public repo.

## How it works

Groundhog layers configuration from generic to specific:

1. **This repo** (`ansible/vars/default.config.yml` and `homebrew/.Brewfile`) gives you a clean, hardware-agnostic base. No Mac App Store sign-in needed, no inbound SSH opened by default, and no niche hardware assumed.
2. **`custom/`** (optional, git-ignored) is your own private repo (for example, `groundhog-private`). Drop a `config.yml`, `Brewfile`, `gitconfig`, `links.conf`, `copies.conf`, or `tasks.yml` in there and both Ansible and `./groundhog` pick them up automatically.
3. **Local files** (`ansible/vars/config.yml`, `homebrew/.Brewfile.local`, `~/.gitconfig.local`, `~/.ssh/config.local`, `~/.zshrc.local`) handle one-off overrides for a single Mac without touching either repo.

## Getting started on a fresh Mac

### 1. Clone Groundhog

```bash
git clone https://github.com/YOUR_USERNAME/groundhog.git ~/groundhog
cd ~/groundhog
```

### 2. Set up your private overlay (optional, recommended)

If you want to try the defaults straight away, skip this step. You can add `custom/` at any time.

- **First time?** Generate a ready-to-push starter repo from `custom.example/`:
  ```bash
  ./groundhog init-custom
  ```
  Edit the files inside `custom/`, validate with `./groundhog verify-custom`, then commit and push to a private repo on GitHub:
  ```bash
  cd custom
  git add -A && git commit -m "Initial private overlay"
  gh repo create groundhog-private --private --source=. --push
  ```
- **Restoring a fresh Mac?** Pass `--custom-repo` straight to `bootstrap.sh` (or clone manually into `~/groundhog/custom`).

### 3. Two quick checks before running `bootstrap.sh`

1. **Give `Terminal.app` Full Disk Access** (*System Settings > Privacy & Security > Full Disk Access*). macOS quietly drops or rejects a handful of settings (Remote Login, Reduce Transparency/Motion, and sandboxed apps like Shottr) unless the terminal running Ansible has it.
2. **Sign in to the Mac App Store** only if you put `mas` entries in your `custom/Brewfile`. The public default Brewfile has none.

### 4. Run the bootstrap

```bash
bash ansible/bootstrap.sh
# Or clone your private overlay automatically during bootstrap:
bash ansible/bootstrap.sh --custom-repo git@github.com:YOUR_USERNAME/groundhog-private.git
```

`bootstrap.sh` installs Xcode Command Line Tools, Homebrew (from a pinned installer commit), GNU Stow, Ansible, and pinned Galaxy collections, then hands off to `./groundhog ansible`. Once linked, `groundhog` is also on your `PATH` at `~/.local/bin/groundhog`, and Ansible writes a guided post-run script at `~/.cache/groundhog/finalise.sh` (mode `0700`) for the remaining manual steps.

To launch the interactive `curses` TUI at any time:

```bash
./groundhog
```

Or run non-interactive subcommands directly:

```bash
./groundhog check --tags "defaults"              # Dry-run Ansible (--check --diff)
./groundhog ansible --tags "homebrew,defaults"   # Apply selected tags (single sudo auth)
make apply TAGS="homebrew,defaults,dotfiles"     # Makefile shortcut
```

Just want the dotfiles without Ansible?

```bash
brew install stow
./groundhog link --skip-hooks --skip-tmux --skip-bat
```

### Why `./groundhog ansible` instead of plain `ansible-playbook`?

If you have Touch ID enabled for `sudo`, running `ansible-playbook --ask-become-pass` on macOS pops a Touch ID prompt on every single privileged task (Ansible isolates workers with `os.setsid()`, which breaks macOS's per-TTY `sudo` cache).

`./groundhog ansible` sidesteps that without weakening `sudo` with `NOPASSWD`: it enables `pipelining = True`, stages a `visudo`-checked temporary drop-in (`Defaults timestamp_type=global`) inside root-owned `/etc/sudoers.d/`, refreshes your ticket while the playbook runs, and deletes the drop-in plus runs `sudo -k` the moment the playbook exits or is interrupted.

## Adopting Groundhog on an existing Mac

Already have a working Mac with Homebrew packages, a custom Dock, SSH hosts, and shell tweaks? **Don't run `bootstrap.sh` blind** — use `./groundhog adopt` (ideally driven by your AI coding agent with `skills/groundhog/SKILL.md`):

```nu
./groundhog adopt               # Safe read-only audit (conflicts, Brewfile diff, Dock, secrets check)
./groundhog adopt --apply       # Snapshots backups to ~/.backups/groundhog-adopt-<ts>/ + populates custom/ & *.local
./groundhog check --tags "dotfiles,dev-tools"   # Preview incremental changes before applying
./groundhog clean --restore     # Full rollback of Groundhog links + restored original dotfiles
```

- Portable items (extra Homebrew/VS Code packages, Dock layout, Git name/email) go into **`custom/`**.
- Machine-local items (`signingkey`, existing `~/.ssh/config`, clean `~/.zshrc`) go into **`*.local`** (`~/.gitconfig.local`, `~/.ssh/config.local`, `~/.zshrc.local`).
- Files containing potential secrets/tokens are **never copied** — they stay in your backup and are flagged for review.

## Local verification & Git hooks

Verification is **local-first** (no paid GitHub Actions CI required; GitHub Actions only publishes the static Docs/Pages site). Local `pre-commit` and `pre-push` hooks act as the gate:

```bash
make doctor   # Check required lint/test tools and print any missing brew install line
make hooks    # Install pre-commit + pre-push hooks in groundhog (and custom/ when present)
make verify   # Run pre-commit, ruff, ty, 185+ pytest cases, 246+ test_setup.sh checks, nu check, ansible-lint & verify-custom
```

Missing tools **fail** `make verify` by default so you never get a false green (pass `ALLOW_SKIP=1` to opt out explicitly). On `git push`, `pre-push` runs Gitleaks across the full pushed commit range (`origin/main..HEAD`) plus `make verify`.

## What still needs a human afterwards

macOS deliberately stops scripts from granting privacy permissions, creating Secure Enclave keys, or signing you into accounts. Once `bootstrap.sh` finishes, run `bash ~/.cache/groundhog/finalise.sh` for the guided checklist and expect about 10 to 15 minutes of clicking through these:

1. **Log out and back in** (or reboot) so key repeat, menu bar, Finder, and Dock defaults settle in.
2. **Privacy & Security permissions**:
   - *Full Disk Access*: add **Ghostty** so future Ansible runs work from your real terminal.
   - *Screen & System Audio Recording*: allow **Shottr**.
   - *Accessibility*: allow **Raycast** and **BetterDisplay**.
   - *Network Extensions* (*General > Login Items & Extensions*): approve **Tailscale** (and any egress firewall you added to `custom/Brewfile`).
   - Double-check **FileVault**, **Lock Screen** timing, and **Focus** modes.
3. **Secretive (hardware-bound SSH and Git signing)**:
   - Open Secretive and turn on the background SecretAgent.
   - Create an authentication key and a commit-signing key. *(Tip: if you use your Mac in clamshell mode or work over remote SSH, choose **Notify** rather than **Require Authentication** — see [SECURITY.md](SECURITY.md) for the trade-off.)*
   - Symlink both public keys:
     ```nu
     ln -sf ~/Library/Containers/com.maxgoedjen.Secretive.SecretAgent/Data/PublicKeys/<auth>.pub ~/.ssh/id_secretive.pub
     ln -sf ~/Library/Containers/com.maxgoedjen.Secretive.SecretAgent/Data/PublicKeys/<sign>.pub ~/.ssh/id_secretive_sign.pub
     ```
   - Set your Git name and email in `custom/gitconfig` (or `~/.gitconfig.local`), then register both keys on GitHub:
     ```nu
     gh ssh-key add ~/.ssh/id_secretive.pub --type authentication --title "mac-auth (Secretive)"
     gh ssh-key add ~/.ssh/id_secretive_sign.pub --type signing --title "mac-sign (Secretive)"
     ```
4. **OrbStack**: Open `OrbStack.app` once so it finishes initialising its CLI, then run `./groundhog ansible --tags defaults` to lock down LAN/SSH port exposure and backups.
5. **BetterDisplay**: Open it, activate your licence if you use Pro, and bind your monitor's DDC input to Slot 1 (the shortcut and privacy settings are already applied).
6. **Optional hardware auth** (only if you enabled `yubikey_enabled` or `immurok_enabled` in `custom/config.yml`):
   - **YubiKey**: run `pamu2fcfg | save ~/.config/Yubico/u2f_keys`, run `ssh-keygen -K` to load a resident break-glass key, then `./groundhog ansible --tags yubikey` (stages root-owned `/usr/local/lib/pam/pam_u2f.so` + relocated Homebrew dylibs and `/etc/Yubico/u2f_keys` `0400`).
   - **immurok**: pair and enrol in the app, turn on strong sudo auth in Settings, then `./groundhog ansible --tags sudo`.
7. **Account sign-ins**: `gh auth login`, Raycast (Cloud Sync or `.rayconfig`), Tailscale, Chrome, and your chosen secrets manager (1Password, Keychain, etc.) for any personal API keys.

## What is included

- **Terminal & shell**: [Nushell](https://www.nushell.sh/) as the default interactive shell, launched from a lean `zsh` login shell (`~/.local/bin/interactive-shell`) so `PATH`, `mise` shims, `JAVA_HOME`, and `SSH_AUTH_SOCK` work consistently in Ghostty, tmux, and VS Code. `zsh` stays available as a minimal fallback (`DOTFILES_SHELL=zsh`). Includes Ghostty, pinned tmux plugins + `sesh` (`Ctrl-a T` session picker, `Ctrl-a y` or `cplast` to copy the last command's output), `oh-my-posh`, `atuin`, `fzf`, `carapace`, `zoxide`, and `yazi`.
- **Editors & runtimes**: Neovim (`lazy.nvim`), VS Code (`settings.json`, `keybindings.json`, 24 extensions, and `duti` code/text file associations), `uv` for Python (7-day `exclude-newer` cooldown, `pip` blocked outside virtualenvs), `mise` for Node (7-day `minimum_release_age` cooldown), `npm` (`ignore-scripts=true` + 7-day `min-release-age`), `bun` (`~/.bunfig.toml`: 7-day `minimumReleaseAge = 604800`), `ruff`, `ty`, `pyright`, and `go`.
- **Desktop app defaults**: OrbStack (`docker.expose_ports_to_lan=false`, `machines.expose_ports_to_lan=false`, `ssh.expose_port=false`), Shottr (`Cmd+Shift+3/4/5` + OCR, telemetry off), and BetterDisplay (portable DDC shortcut, Sparkle profile info off).
- **Security**: PQC-first SSH (`mlkem768x25519-sha256`), AEAD-only ciphers, ETM-only MACs, Secretive agent integration, root-owned PAM staging under `/usr/local/lib/pam/` (with UID 0 & non-writable checks in `check_pam_modules.yml`), macOS Application Firewall + Stealth Mode, AirPlay Receiver and AirDrop discoverability off, 60-second `sudo` cache, private `~/.cache/groundhog/finalise.sh` (`0700`), global Git `init.templateDir` Gitleaks hook, and local pre-commit/pre-push secret scanning.
- **Autonomous agent stack**: hardened baselines for Claude Code, Antigravity, and Codex (canonical skill directories `~/.claude/skills`, `~/.gemini/config/skills`, and `~/.agents/skills`); repo-scoped 1-hour GitHub App broker (`agent-git` / `agent-gh`) with dedicated signing-only SSH key (`~/.config/groundhog/agent_sign_ed25519.pub`); pre-baked offline `groundhog-agent-box` containers (`agent-box -- make verify`, `--user 1000:1000`, `.git:ro`, sensitive-dir mount guards, auto-starting OrbStack); and opt-in single-runtime [`groundhog-agency`](https://github.com/gofastercloud/groundhog-agency) integration (all 9 skills `/agency-research`, `/agency-architect`, `/agency-spec`, `/agency-next`, `/agency-next-all`, `/agency-full-auto`, `agency-frontend-design`, `/agency-retro`, `/agency-handoff`; `harness/tools/` and `harness/runtime/` deterministic tools `ops.py`, `workspace.py` (`.ws/t-<N>` CoW workspaces), `precheck.py`, `repomap.py`, `trim.py`, `guards.py`, `hooks.py`, `plugins.py`, and `.agents/workflows/`; the 5 Groundhog-installed wrappers `agency-{install,ops,board,gtq,kb}`; gated `--required-check` auto-merge rulesets; and a cross-project BM25 knowledge base synced via `custom/agency-kb/`). See [AGENTIC.md](AGENTIC.md).

### Optional feature flags

Off by default in `ansible/vars/default.config.yml`; turn on what you use in `custom/config.yml`:

| Flag | Default | What it does |
|------|---------|--------------|
| `remote_login_enabled` | `false` | Enables macOS Remote Login with `/etc/ssh/sshd_config.d/050-hardening.conf` (loads ahead of Apple's `100-macos.conf` so PQC KEX wins) |
| `mosh_enabled` | `true` | Allows Homebrew `mosh-server` through the firewall when `remote_login_enabled` is on |
| `claude_code_enabled` | `false` | Merges Seatbelt sandboxing (`sandbox.filesystem.denyRead`), widened secret-path (including `~/.config/groundhog/**`) & force-push deny rules, and a `ruff` hook into `~/.claude/settings.json`, and links `skills/groundhog` into `~/.claude/skills` |
| `antigravity_enabled` | `false` | Templates `~/.gemini/antigravity-cli/settings.json` with `trustedWorkspaces`, links `skills/groundhog` into `~/.gemini/config/skills`, and cleans legacy `~/.gemini/antigravity/skills/groundhog` links |
| `codex_enabled` | `false` | Scaffolds hardened `~/.codex/config.toml` (`workspace-write` sandbox, `network_access = false`, `core` env filtering), links `skills/groundhog` into `~/.agents/skills`, and cleans legacy `~/.codex/skills/groundhog` links |
| `agent_git_enabled` | `false` | Configures `~/.config/groundhog/agent-git.json`, installs `agent-git`/`agent-gh` 1-hour single-repo GitHub App wrappers, links `skills/agent-git` into `~/.claude/skills`, `~/.gemini/config/skills`, and `~/.agents/skills`, and cleans legacy skill links |
| `agency_enabled` | `false` | Delegates to `groundhog-agency/install.py --link-skills` to install `agency-*` copies across `~/.gemini/config/skills` and `~/.agents/skills`, installs `agency-{install,ops,board,gtq,kb}` wrappers, and symlinks `~/.agency-kb` into `custom/agency-kb/` |
| `yubikey_enabled` | `false` | Enables the `yubikey` role and stages root-owned `/usr/local/lib/pam/pam_u2f.so` (+ relocated dylibs) and `/etc/Yubico/u2f_keys` (`0400`) once `~/.config/Yubico/u2f_keys` exists |
| `immurok_enabled` | `false` | Pins `immurok` defaults (SSH agent/Quick Fill off, password fill/authorisation on) and gates `pam_immurok` in `sudo_local` and `/etc/pam.d/authorization` on strong-key auth |

## Mobile Access (Prompt 3 + Mosh + Tailscale)

Groundhog is set up for roaming iPhone and iPad terminal sessions using [Panic Prompt 3](https://panic.com/prompt/), **Mosh**, and **Tailscale**, attaching straight into your shared desktop `tmux` + Nushell workspace.

### Server prerequisites

- Set `remote_login_enabled: true` and `mosh_enabled: true` in `custom/config.yml` (or `ansible/vars/config.yml`) and apply with `./groundhog ansible --tags defaults,dev-tools`. This enables macOS Remote Login with hardened `sshd` (`050-hardening.conf`), stages `~/.local/bin/mobile-tmux`, and allows `sshd` and Homebrew `mosh-server` through the macOS Application Firewall.
- Install and sign in to **Tailscale** on both your Mac and iOS device (and approve its Network Extension under *System Settings > General > Login Items & Extensions*). Mosh's UDP traffic (`60000–61000`) stays inside your Tailscale tailnet, so no router port-forwarding is needed.

### Prompt 3 server settings

Create a server entry in Prompt 3 pointing at your Mac's Tailscale hostname (or MagicDNS name) with:

- **Protocol**: **Mosh**
- **Mosh Server Path**: `/opt/homebrew/bin/mosh-server` (`zsh/.zshenv` also prepends `/opt/homebrew/bin` and ensures a UTF-8 locale for non-interactive Mosh/SSH bootstrap)
- **Text Encoding**: `Unicode (UTF-8)`
- **`TERM` (Terminal Type)**: `xterm-256color`
- **GPU Acceleration**: Leave on by default; toggle **GPU Acceleration** off in Prompt 3 if iOS rendering artefacts (such as garbled lines, blank panes, or TUI redraw glitches) appear.

### How auto-attach works

- Interactive Mosh and SSH logins (when `$TMUX` and `$NO_TMUX` are unset) automatically `exec ~/.local/bin/mobile-tmux`.
- `mobile-tmux` exports `MOBILE=1`, `CLAUDE_CODE_NO_FLICKER=1`, and `CLAUDE_CODE_TMUX_TRUECOLOR=1`, creates a detached `main` session if none exists, and attaches a grouped session (`mobile-<pid>` with `destroy-unattached on`) linked to `main`. Because `tmux` uses `window-size latest` and `aggressive-resize on`, your phone or iPad resizes cleanly without shrinking desktop windows.
- `tmux` `client-attached` and `client-detached` hooks switch dynamically to the compact plain-ASCII status bar (`~/.tmux.mobile.conf`, no Nerd Font glyphs required) while a mobile client is attached, and restore the full Catppuccin Mocha desktop bar once all mobile clients detach.
- Panes launch **Nushell** (`~/.local/bin/interactive-shell`) with a plain `user@host:path` mobile prompt (`MOBILE=1`), while `CLAUDE_CODE_NO_FLICKER=1` and `CLAUDE_CODE_TMUX_TRUECOLOR=1` prevent screen flicker and preserve 24-bit colour when running Claude Code inside `tmux`.

### Recommended Prompt 3 Clips

Add these quick-tap **Clips** to Prompt 3's accessory bar for one-handed `tmux` control (`Ctrl-a` is Groundhog's `tmux` prefix):

| Clip | Sequence | Action |
|------|----------|--------|
| **Detach** | `Ctrl-a d` | Detach from the grouped `mobile-<pid>` session (auto-cleaned, `main` keeps running) |
| **Next window** | `Ctrl-a n` | Switch to the next `tmux` window |
| **Prev window** | `Ctrl-a p` | Switch to the previous `tmux` window |
| **Scrollback** | `Ctrl-a [` | Enter `tmux` copy/scrollback mode (`q` to exit; OSC 52 copies back to your device) |
| **Sessions** | `Ctrl-a T` | Open the `sesh` session picker |
| **Redraw** | `Ctrl-l` | Redraw the active terminal / TUI screen |

### Recovery escape hatch

If `tmux` or Nushell ever fails to start cleanly over mobile, bypass auto-attach with `NO_TMUX=1` to drop straight into a bare recovery `zsh` login shell:

```bash
ssh -t host 'NO_TMUX=1 zsh -l'
```

## Everyday commands

```bash
./groundhog                 # Launch interactive curses TUI (when attached to a terminal; also `./groundhog tui`)
./groundhog --version       # Print the installed Groundhog CLI version
./groundhog ansible         # Run Ansible with single-auth sudo keepalive (forwards args)
./groundhog check           # Dry-run Ansible (--check --diff) without modifying the system
./groundhog apply           # Install Brewfiles, stow configs, link custom overlay, and hooks
./groundhog brew            # Install Homebrew packages from core, custom, and local Brewfiles
./groundhog agent-git       # Inspect or invoke the repo-scoped GitHub App broker (`status`, `git`, `gh`)
./groundhog init-custom     # Scaffold a private overlay repo in custom/
./groundhog verify-custom   # Validate custom/ YAML, manifests, SSH keys, and hooks
./groundhog adopt           # Dry-run audit of an existing Mac (--apply to snapshot + adopt, --json for agents)
./groundhog clean           # Unstow Groundhog links/wrappers (--restore to roll back a pre-adopt backup)
./groundhog link            # Reconcile stow links, custom links, app copies, and hooks
./groundhog unlink          # Unstow all Stow-managed dotfile packages
./groundhog status          # Show what is linked and whether custom/ is active
./groundhog diff            # Diff repo configs against your live home directory
./groundhog capture         # Pull app-managed files (copies.conf) back into custom/
./groundhog tmux-copy-last  # Capture the active tmux pane's last command output to pbcopy
./groundhog merge-claude-settings  # Merge hardened baseline JSON into ~/.claude/settings.json
make doctor                 # Check required verification tools
make hooks                  # Install pre-commit and pre-push hooks
make verify                 # Run full verification suite (185+ pytest cases + 246+ shell checks; strict)
make vm-test                # Headless end-to-end repeatability test in a disposable Tart macOS VM
```

*(A thin `./dotfiles.sh` shim forwards all commands to `./groundhog` for backwards compatibility.)*

## Troubleshooting

- **GNU Stow reports an existing file conflict:** Move or remove the conflicting file in `$HOME` (or inspect it with `./groundhog diff`), then re-run `./groundhog link`.
- **Nushell init scripts feel stale after a `brew upgrade`:** Run `nu-refresh` inside Nushell and open a fresh pane.
- **tmux changes not showing up:** Press `Ctrl-a r` or run `tmux source ~/.tmux.conf`. To re-fetch pinned plugins, press `Ctrl-a I` or re-run `./groundhog link`.
- **Neovim plugins broken after an update:** Run `rm -rfp ~/.local/share/nvim ~/.local/state/nvim` and launch `nvim` to reinstall cleanly from `lazy-lock.json`.
- **Need a package uploaded within the last 7 days:** Override the cooldown for one command:
  - `uv`: `uv sync --exclude-newer false`
  - `mise`: `MISE_MINIMUM_RELEASE_AGE=0s mise install`
  - `npm`: `npm install --min-release-age=0`
  - `bun`: `bun install --minimum-release-age=0`

## Standing on good shoulders

Groundhog is mostly glue around projects that do the actual work: [Ansible](https://docs.ansible.com/), [Homebrew](https://brew.sh/), [GNU Stow](https://www.gnu.org/software/stow/), [Nushell](https://www.nushell.sh/), [Ghostty](https://ghostty.org/), [Neovim](https://neovim.io/), [Secretive](https://github.com/maxgoedjen/secretive), [OrbStack](https://orbstack.dev/), [Catppuccin](https://catppuccin.com/), [mise](https://mise.jdx.dev/), and [uv](https://docs.astral.sh/uv/). Thanks to all of them.

## Licence

[MIT](LICENSE). Fork it, strip it down, make it yours.
