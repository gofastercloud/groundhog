# Security policy

Groundhog manages shell startup files, SSH/SSHD configuration, `sudo` PAM rules, package manager policy, agent sandboxes, and macOS firewall settings, so security bugs here matter.

## What we care about

- Insecure defaults in `ssh/.ssh/config`, `sshd-hardening.conf.j2`, `roles/sudo`, `roles/antigravity`, `scripts/agent-box.sh`, or `orbstack.yml`
- Anything that could break `sudo` / PAM lock-in, reintroduce user-writable PAM binaries, or accidentally widen `NOPASSWD` access
- Unsafe shell quoting, unpinned remote checkouts, or symlink-following issues in `src/groundhog/`, `ansible/bootstrap.sh`, or Ansible tasks
- Hardcoded paths, personal identifiers, or missing `.gitignore` patterns that could cause someone to commit secrets

## Reporting an issue

- For normal hardening suggestions or non-sensitive bugs, open a public GitHub issue with the affected file(s) and what you expected to happen.
- If you spot a live secret, credential, or sensitive vulnerability, use GitHub's private vulnerability reporting (enabled on this repository) so it can be rotated straight away.

## Security design notes

- No secrets in Git (and no bundled plaintext secrets file): private keys, `.env` files, and `gh` auth tokens (`hosts.yml`) are git-ignored. [Gitleaks](https://github.com/gitleaks/gitleaks) runs locally on staged changes (`pre-commit`), across pushed commit ranges (`pre-push`), and automatically on every new `git init` repo via `~/.config/git/template/hooks/pre-commit`. Groundhog does not manage runtime API keys; use your own secrets manager (1Password CLI `op run`, macOS Keychain, `sops`, etc.) outside Git.
- Hardware-bound SSH: SSH defaults prefer [Secretive](https://github.com/maxgoedjen/secretive) Secure Enclave keys (non-exportable) with optional FIDO2 break-glass, PQC-first key exchange (`mlkem768x25519-sha256`), AEAD-only ciphers, ETM-only MACs, and `ForwardAgent no`.
- Supply-chain guardrails: 7-day release cooldowns across `uv` (`~/.config/uv/uv.toml`: `exclude-newer = "7 days"`), `mise` (`~/.config/mise/config.toml`: `minimum_release_age = "7d"`), `npm` (`~/.npmrc`: `min-release-age=7` + `ignore-scripts=true`), and `bun` (`~/.bunfig.toml`: `[install] minimumReleaseAge = 604800`), venv-only `pip`, `git` `fsckObjects=true`, pinned tmux plugins, pinned Ansible Galaxy collection (`13.2.0`), pinned Homebrew installer commit, and SRI-pinned Three.js on the docs site.
- Root-owned, fail-safe 4-tier `sudo` and PAM staging: `/etc/pam.d/sudo_local` is rendered atomically from a single template (`roles/sudo/templates/sudo_local.j2`) in fixed 4-tier order (`pam_reattach`, `pam_immurok`, `pam_u2f`, `pam_tid`) and never edits `/etc/pam.d/sudo` directly. Deleting `/etc/pam.d/sudo_local` from a root shell restores stock macOS `sudo`. Instead of loading user-writable Homebrew paths directly into `sudo`, `roles/sudo` stages third-party PAM modules under root-owned `/usr/local/lib/pam/` (`root:wheel`, `0755`):
  - `/usr/local/lib/pam/pam_reattach.so` is copied as `root:wheel` (`0444`).
  - When `yubikey_enabled` is active, `/usr/local/lib/pam/pam_u2f.so` and all of its transitive non-system Homebrew dylibs are copied into `/usr/local/lib/pam/`, rewritten with `install_name_tool` so no dylib references `/opt/homebrew` or `/usr/local/opt`, ad-hoc signed and verified with `codesign`, and installed atomically as `root:wheel` (`0444`). The user's `~/.config/Yubico/u2f_keys` is copied to root-owned `/etc/Yubico/u2f_keys` (`0400`) and referenced via `authfile=/etc/Yubico/u2f_keys`.
  - `roles/sudo/tasks/check_pam_modules.yml` verifies module existence before rendering and, after rendering, enforces that every `.so` referenced by `/etc/pam.d/sudo`, `/etc/pam.d/sudo_local`, and `/etc/pam.d/authorization` (along with every symlink target and every ancestor directory up to `/`) is owned by root (UID `0`) and neither group- nor world-writable (`mode & 022 == 0`). When `immurok_enabled` is active, `roles/sudo` keeps `pam_immurok.so` in `/etc/pam.d/authorization` only when both the root-checked module and its strong-auth key (`/etc/immurok/pam/<uid>.key`) exist, and drops dangling or unkeyed entries so admin dialogs cannot fall back to bare socket confirmations or broken references.
  - `./groundhog ansible` never uses `NOPASSWD`; its temporary `timestamp_type=global` drop-in is staged inside root-owned `/etc/sudoers.d/` (`umask 0377`), validated with `visudo`, and removed on exit along with `sudo -k`.
- Private post-run cache (`~/.cache/groundhog/`): Ansible writes the post-playbook manual steps script (`finalise.sh`) inside `~/.cache/groundhog/` with mode `0700` on both the directory and the script, avoiding shared world-writable `/tmp`.
- Hardened offline container sandbox (`agent-box`): `scripts/agent-box.sh` runs disposable OrbStack/Docker containers as non-root `--user 1000:1000` with `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--pids-limit 256`, `--memory 4g` / `--cpus 4` resource caps (configurable via `--memory` and `--cpus`), and `--network=none` by default (`--net` opt-in). It enforces sensitive host-directory mount guards (refusing `/`, `/Users`, `$HOME`, `~/.config`, and `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.config/groundhog`, `~/.config/gh` plus their subtrees unless `--allow-sensitive-dir` is passed) and overlays `${MOUNT_DIR}/.git` read-only at `/workspace/.git:ro` by default (refusing symlinked `.git` paths; pass `--rw-git` when read-write `.git` access is needed).
- Clean separation of private data: personal configs live in a separate git-ignored `custom/` repository, never mixed into public commit history.

## Threat model and explicit trade-offs

| Control / Choice | What it protects against | Explicit trade-off / residual risk |
|---|---|---|
| Root-owned PAM staging (`/usr/local/lib/pam/`, `/etc/Yubico/u2f_keys`) | Unprivileged local privilege escalation via user-writable Homebrew PAM binaries, dylibs, or `u2f_keys` files loaded by `sudo`. | After `brew upgrade` updates `pam-reattach` or `pam-u2f`, or after adding a new YubiKey to `~/.config/Yubico/u2f_keys`, re-run `./groundhog ansible --tags sudo` to refresh the staged root-owned copies. |
| Secretive Notify-only keys *(optional ergonomics)* | Exfiltration of private key material (keys never leave the Secure Enclave). | Any process launched inside a terminal holding TCC/socket access can silently request a signature or SSH auth; you see a macOS notification *after* use. Choose Require Authentication in Secretive if you do not need clamshell or remote SSH convenience. |
| `./groundhog ansible` global `sudo` window | Touch ID prompt spam during Ansible runs without resorting to `NOPASSWD: ALL`. | For the 1 to 5 minutes the playbook runs, `Defaults timestamp_type=global` lets any process running as your user invoke `sudo` without re-authenticating. Close untrusted agents before running Ansible. |
| Container sandbox (`agent-box`) | Accidental reads/writes of `~/.ssh`, `~/.aws`, `~/.config/groundhog`, `.env`, and `.git` hook tampering by untrusted code or test suites. | Host-run agents execute under your macOS UID. Run untrusted repos and test suites inside offline `agent-box` (`--user 1000:1000`, `.git:ro`, sensitive-dir mount guards, `--memory`/`--cpus` caps). |
| No bundled secrets manager | Eliminates plaintext `~/.config/private/secrets.env` files readable by any local process. | You supply your own secrets workflow (`op run`, Keychain, `sops`/`age`, etc.) outside Groundhog. |
| 7-day package cooldowns (`uv`, `mise`, `npm`, `bun`) | Freshly published supply-chain malware (TeamPCP-style attacks) and malicious lifecycle scripts. | Legitimate brand-new releases need an explicit ad-hoc override (`uv ... --exclude-newer false`, `MISE_MINIMUM_RELEASE_AGE=0s`, `npm --min-release-age=0`, `bun install --minimum-release-age=0`). |
