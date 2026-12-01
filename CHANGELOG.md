# Changelog

All notable changes to Groundhog are documented here. Tag releases (`git tag -s vX.Y.Z`) to create rollback points before major workstation upgrades.

## [Unreleased]

### Added
- **Opt-in Codex CLI baseline (`codex_enabled`)**: Scaffolds a hardened `~/.codex/config.toml` (`approval_policy = "on-request"`, `sandbox_mode = "workspace-write"`, `network_access = false`, `inherit = "core"`), links `skills/groundhog` into `~/.agents/skills`, and cleans legacy `~/.codex/skills` links.
- **Opt-in Immurok hardening (`immurok_enabled`)**: Pins `immurok` defaults (SSH agent and Quick Fill off, password fill and authorisation on) and gates `pam_immurok.so` in `/etc/pam.d/sudo_local` and `/etc/pam.d/authorization` on strong-key authentication (`/etc/immurok/pam/<uid>.key`), dropping dangling or unkeyed entries.
- **Repo-scoped GitHub App broker (`agent_git_enabled`)**: Adds `./groundhog agent-git`, `~/.local/bin/agent-git` and `~/.local/bin/agent-gh` (1-hour single-repository GitHub App tokens from macOS Keychain + dedicated signing-only SSH key), push/merge guardrails, per-repo `autonomous`/`human-review` policies, and canonical `skills/agent-git` links across Claude Code, Antigravity, and Codex.
- **Vendor-agnostic agency integration (`agency_enabled`)**: Delegates to `groundhog-agency/install.py --link-skills` for prefixed `agency-*` copies across `~/.claude/skills`, `~/.gemini/config/skills`, and `~/.agents/skills`, installs the 5 bare CLI wrappers (`agency-install`, `agency-dash`, `agency-gtq`, `agency-report`, `agency-kb`), and symlinks `~/.agency-kb` into `custom/agency-kb/` for cross-Mac BM25 knowledge-base sync.
- **Pre-baked offline `agent-box` container**: Adds `scripts/agent-box.sh` and `scripts/agent-box/Dockerfile` with OrbStack auto-start, non-root `--user 1000:1000`, `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--pids-limit 256`, CPU/memory caps, read-only `.git:ro` overlay (refusing symlinked `.git`), and sensitive host-directory mount guards.
- **Existing-Mac onboarding (`./groundhog adopt` & `./groundhog clean`)**: Safe dry-run audit (`--json` for agents), `--apply` timestamped backup & adoption into `custom/` and `*.local` (skipping files with potential secrets), and `--restore` full rollback.
- **Headless Tart VM repeatability harness (`make vm-test`)**: Runs end-to-end fresh-Mac bootstrap and verification inside a disposable Tart macOS VM (`scripts/vm_test.sh`).
- **4th supply-chain cooldown (`bun`)**: Adds `~/.bunfig.toml` (`minimumReleaseAge = 604800`, 7 days) alongside `uv`, `mise`, and `npm`.
- **GitHub Pages editorial rebuild**: Rebuilt `docs/` with interactive animated demos and a `groundhog-agency` architecture infographic.

### Changed
- **Root-owned 4-tier PAM staging**: `roles/sudo` now stages `pam_reattach.so` and `pam_u2f.so` (+ relocated, ad-hoc signed Homebrew dylibs) under root-owned `/usr/local/lib/pam/` (`root:wheel`, `0444`) and `/etc/Yubico/u2f_keys` (`0400`), validated by `check_pam_modules.yml` across `/etc/pam.d/{sudo,sudo_local,authorization}`.
- **Hardened host & script hygiene**: Moved `finalise.sh` out of `/tmp` into `~/.cache/groundhog/finalise.sh` (`0700`), tightened `claude_code` Seatbelt `sandbox.filesystem.denyRead` (including `~/.config/groundhog`), switched `oh-my-posh` to the official `homebrew/core` formula, pre-checked out SHA-pinned TPM plugins, and fixed Bash 3.2 empty-array handling, Ghostty launcher quoting, OrbStack readiness probing, and Remote Login FDA warnings.

## [0.2.0] - 2026-11-26

### Added
- **Python CLI & `curses` TUI (`./groundhog`)**: Replaced the 567-line `dotfiles.sh` with a zero-runtime-dependency Python 3.11+ CLI and interactive `curses` TUI (`./groundhog`), keeping `./dotfiles.sh` as a thin compatibility shim and linking `~/.local/bin/groundhog`.
- **Supply-chain cooldowns**: Added 7-day release cooldowns to `uv` (`exclude-newer = "7 days"`), `mise` (`minimum_release_age = "7d"`), and `npm` (`min-release-age=7`, alongside `ignore-scripts=true`).
- **Global Git Gitleaks template**: Added `git/.config/git/template/hooks/pre-commit` wired via `[init] templateDir` so every newly initialised Git repo inherits staged-secret scanning automatically.
- **Bootstrap `--custom-repo` flag**: `ansible/bootstrap.sh --custom-repo <git-url>` clones a private overlay into `custom/` automatically on a fresh Mac.
- **Local-first verification gates**: Added `make doctor`, `make hooks`, `make check` (`--check --diff` dry-run), `make verify-custom`, strict missing-tool failures in `make verify` (with `ALLOW_SKIP=1` opt-out), and `pre-push` Gitleaks range scanning + full verification.
- **Behavioural `pytest` suite (`tests/test_groundhog.py`)**: Tests isolated `$HOME` stowing/linking/capture/unlink, `init-custom`/`verify-custom`, Claude settings merging, tmux scrollback parsing, and TUI state navigation.

### Changed
- **Modular `macos_defaults` & `roles/sudo`**: Split the 758-line `macos_defaults/tasks/main.yml` into focused topic files (`animations.yml`, `dock_prefs.yml`, `performance.yml`, `keyboard.yml`, `privacy.yml`), and deduplicated the pre/post PAM module check into `roles/sudo/tasks/check_pam_modules.yml`.
- **Pinned dependencies**: Pinned all tmux plugins to exact commits/tags, pinned Homebrew's installer to a verified commit SHA, dropped `--upgrade` from `ansible-galaxy collection install`, and added an SRI `sha384` import map for Three.js in `docs/index.html`.
- **Tightened security**: Widened Claude Code baseline deny rules (`--force-with-lease`, `git push +*`, `git push --delete`, and `Edit`/`Write` denies on `~/.ssh`, `~/.aws`, `~/.config/gh`, `~/.gnupg`, `~/.config/private`), and moved temporary `sudoers` staging out of `/tmp` into root-owned `/etc/sudoers.d/`.

### Removed
- Removed the bundled `with-secrets` / `~/.config/private/secrets.env` helper and `age` from core defaults — secrets management is deliberately left to each user's preferred secrets manager.
- Removed the GitHub Actions CI workflow (`.github/workflows/ci.yml`); verification now runs locally via `pre-commit` and `pre-push` hooks, while GitHub Pages (`pages.yml`) remains active.

## [0.1.0] - 2026-11-26

### Added
- Initial public release of Groundhog: public core + git-ignored `custom/` private overlay architecture, PQC-first SSH/SSHD (`mlkem768x25519-sha256`), Secretive integration, Nushell-first terminal stack, opt-in `claude_code` and `antigravity` roles, `gwt` + `agent-box`, `AGENTIC.md`, and interactive Catppuccin Mocha GitHub Pages site.
