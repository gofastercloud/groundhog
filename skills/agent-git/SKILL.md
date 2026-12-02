---
name: agent-git
description: >-
  Commit, push, open pull requests, and manage GitHub interactions as an
  autonomous agent using Groundhog's repo-scoped GitHub App broker
  (`agent-git` and `agent-gh`). Use whenever an agent needs to commit, push a
  branch, create or merge a pull request, or interact with GitHub without
  touching the user's hardware-bound Secretive master keys.
---

# Agent GitHub Workflow (`agent-git` & `agent-gh`)

Use `agent-git` and `agent-gh` for **all** autonomous Git commits, pushes, and GitHub API interactions. Never use raw `git push` or `gh` with the user's personal Secretive/OAuth credentials when acting autonomously.

## How It Works
- **Commit signing**: `agent-git` signs every commit with the dedicated, revocable signing-only SSH key (`~/.config/groundhog/agent_sign_ed25519.pub`) under the zero-privilege bot committer identity, producing `Verified` commits on every branch without touching Secretive.
- **Repo-scoped auth**: `agent-git` and `agent-gh` mint a **1-hour, single-repository** GitHub App installation token on demand from a GitHub App private key stored in macOS Keychain.
- **Human workflow untouched**: The repo's `.git/config` and global `~/.gitconfig` are never modified.
- **Trust boundary**: Local `agent-git` / `agent-gh` checks are defence-in-depth guardrails running under the same UID as the agent; **server-side GitHub Branch Rulesets** (signed commits, protected `main`/`master`, required human reviews) remain the authoritative enforcement boundary.

## Standard Workflow

Invoke every allowlisted wrapper (`agent-git`, `agent-gh`, `agency-ops`, `agency-board`, `agency-kb`, `agency-gtq`, `agency-install`) as a bare, **standalone command** — never wrap or chain it with pipes (`|`), `&&`, `;`, command substitutions (`$(...)`), inline `VAR=...` prefixes, or full binary paths (`~/.local/bin/...` or `/Users/<name>/...`). Keeping each invocation bare and standalone preserves agent prefix-approval matching and clean audit logs.

1. **Create an `agent/*` branch** (never commit or push directly to `main` or `master`):
   ```nu
   agent-git switch -c agent/<persona>/<short-slug>
   ```
   To attribute `GIT_AUTHOR_NAME` to a specific agent persona, export `AGENT_NAME` in the session environment (or in Nushell wrap the single command with `with-env { AGENT_NAME: "Codex Agent" } { agent-git commit -m "..." }` — never use bash-style inline `AGENT_NAME=...` prefixes).

2. **Commit cleanly** (signed automatically):
   ```nu
   agent-git add <files>
   agent-git commit -m "Clear imperative summary"
   ```

3. **Push the feature branch** (automatically uses the 1-hour single-repo App token over HTTPS):
   ```nu
   agent-git push -u origin agent/<persona>/<short-slug>
   ```

4. **Open a Pull Request with attribution labels**:
   Check `groundhog agent-git status` (or `~/.config/groundhog/agent-git.json` → `repo_policies`) to see whether the repo is `autonomous` (the default for unlisted repos) or `human-review`:
   - **Autonomous repos** (default):
     ```nu
     agent-gh pr create --fill --label agent-authored
     ```
     Wait for checks to pass, then squash-merge and delete the branch:
     ```nu
     agent-gh pr merge --squash --delete-branch
     ```
   - **Human-gated repos (`human-review`)**:
     ```nu
     agent-gh pr create --fill --label agent-authored --label needs-human-review
     ```
     **Stop here.** Do not attempt to merge — both `agent-gh` locally and GitHub's Branch Ruleset server-side block merges until the user reviews and approves.

## Enforced Guardrails

- **Blocked Git global overrides**: `agent-git` refuses global `-c`, `--config-env`, `--exec-path`, `--git-dir`, `--work-tree`, and any unrecognised global flag before the subcommand so signing, hooks, and credential isolation cannot be weakened. Only `-C <dir>` and safe read-only global flags (such as `--no-pager`) are permitted.
- **Allowlisted `git push` flags**: `agent-git push` only permits an explicit allowlist of safe flags (`-u`/`--set-upstream`, `-v`/`--verbose`, `-q`/`--quiet`, `-n`/`--dry-run`, `--porcelain`, `--progress`/`--no-progress`, `--atomic`/`--no-atomic`, `--thin`/`--no-thin`, `--verify`, `-4`/`--ipv4`, `-6`/`--ipv6`, `-o`/`--push-option`, `--signed`/`--no-signed`, `--recurse-submodules=`). Force flags (`-f`, `--force`, `--force-with-lease`, `+refspec`), deletion flags (`--delete`, `:refspec`), `--all`, `--mirror`, `--prune`, `--follow-tags`, `--no-verify`, and abbreviated/unrecognised options are rejected.
- **Protected branches & prefix enforcement**: Direct pushes to `main`/`master` and any branch not prefixed with `agent/` (configured via `allowed_branch_prefix`) are blocked locally and server-side.
- **Human-review merge & `api` guards**: Unlisted repos default to `autonomous`. For repos marked `human-review` in `repo_policies`, `agent-gh` rejects duplicate `-R`/`--repo` flags and blocks:
  - `agent-gh pr merge` (whether targeted via cwd, `-R`/`--repo`, or a GitHub PR URL)
  - `agent-gh api` HTTP `PUT` requests
  - `agent-gh api` REST merge endpoints (`merges`, `merge`, `merge-upstream`)
  - `agent-gh api graphql` merge mutations (`mergePullRequest`, `enablePullRequestAutoMerge`, `enqueuePullRequest`, `mergeBranch`) and unverified query payloads (`--input` or `-F`/`--field query=@...`)
- **No hook bypasses or Secretive prompts**: Never pass `--no-verify` and never ask the user to unlock Secretive for routine agent pushes.
- **Diagnostics**: Run `groundhog agent-git status` to verify the signing key (`~/.config/groundhog/agent_sign_ed25519.pub`), Keychain App key, branch prefix, and repo policies before troubleshooting auth errors.
