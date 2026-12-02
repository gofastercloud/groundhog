"""Behavioural and unit tests for the Groundhog Python CLI, helpers, and TUI."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

from groundhog.cli import main
from groundhog.config import STOW_PACKAGES, GroundhogPaths, expand_home, parse_manifest_lines
from groundhog.helpers import (
    extract_last_command_output,
    merge_claude_settings,
    merge_claude_settings_file,
)
from groundhog.ops import (
    STATIC_TARGETS,
    cmd_ansible,
    cmd_capture,
    cmd_diff,
    cmd_init_custom,
    cmd_link,
    cmd_status,
    cmd_unlink,
    cmd_verify_custom,
    get_targets,
    is_managed_link,
)
from groundhog.tui import MenuState, build_menu_items

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_expand_home_tilde_and_env_var(tmp_path: Path) -> None:
    assert expand_home("~/.ssh/config", tmp_path) == tmp_path / ".ssh/config"
    assert expand_home("$HOME/.aws/config", tmp_path) == tmp_path / ".aws/config"
    assert expand_home("~", tmp_path) == tmp_path


def test_parse_manifest_lines_valid_and_invalid(tmp_path: Path) -> None:
    custom = tmp_path / "custom"
    home = tmp_path / "home"
    text = """
    # comment line
    gitconfig:~/.gitconfig.custom
    aws/.aws/config:$HOME/.aws/config
    """
    entries = parse_manifest_lines(text, custom, home)
    assert entries == [
        (custom / "gitconfig", home / ".gitconfig.custom"),
        (custom / "aws/.aws/config", home / ".aws/config"),
    ]

    with pytest.raises(ValueError, match="expected 'src:target'"):
        parse_manifest_lines("not-a-valid-line", custom, home)

    with pytest.raises(ValueError, match="absolute source path"):
        parse_manifest_lines("/etc/passwd:~/.foo", custom, home)

    with pytest.raises(ValueError, match="traversal"):
        parse_manifest_lines("../secret:~/.foo", custom, home)

    with pytest.raises(ValueError, match="traversal"):
        parse_manifest_lines("sub/../../secret:~/.foo", custom, home)

    with pytest.raises(ValueError, match="traversal"):
        parse_manifest_lines(".:~/.foo", custom, home)

    # Symlink inside custom_dir pointing outside must also be rejected
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "leak.txt").write_text("secret\n", encoding="utf-8")
    custom.mkdir()
    (custom / "escape").symlink_to(outside)
    with pytest.raises(ValueError, match="escapes"):
        parse_manifest_lines("escape/leak.txt:~/.foo", custom, home)


def test_is_managed_link_rejects_sibling_prefix_and_traversal(tmp_path: Path) -> None:
    repo = tmp_path / "groundhog"
    sibling = tmp_path / "groundhog-other"
    home = tmp_path / "home"
    (repo / "zsh").mkdir(parents=True)
    (repo / "zsh" / ".zshrc").write_text("# repo\n", encoding="utf-8")
    sibling.mkdir()
    (sibling / ".zshrc").write_text("# sibling\n", encoding="utf-8")
    home.mkdir()

    paths = GroundhogPaths(repo_dir=repo, home_dir=home)

    sibling_link = home / ".zshrc-sibling"
    sibling_link.symlink_to(sibling / ".zshrc")
    assert is_managed_link(paths, sibling_link) is False

    traversal_link = home / ".zshrc-traversal"
    traversal_link.symlink_to(repo / ".." / "groundhog-other" / ".zshrc")
    assert is_managed_link(paths, traversal_link) is False

    managed_abs = home / ".zshrc-abs"
    managed_abs.symlink_to(repo / "zsh" / ".zshrc")
    assert is_managed_link(paths, managed_abs) is True

    managed_rel = home / ".zshrc-rel"
    managed_rel.symlink_to(Path("..") / "groundhog" / "zsh" / ".zshrc")
    assert is_managed_link(paths, managed_rel) is True


def test_every_stow_package_has_targets() -> None:
    paths = GroundhogPaths(repo_dir=REPO_ROOT, home_dir=Path.home())
    for pkg in STOW_PACKAGES:
        targets = get_targets(paths, pkg)
        assert targets, f"STOW_PACKAGES entry {pkg!r} returned no targets"


def test_extract_last_command_output_oh_my_posh_and_plain() -> None:
    omp_lines = [
        "mac dev ~/code \uf105 echo hello",
        "hello",
        "world",
        "mac dev ~/code \uf105 ",
    ]
    assert extract_last_command_output(omp_lines) == "hello\nworld"

    plain_lines = [
        "dev@mac:~/code$ ls",
        "file1.txt",
        "file2.txt",
        "dev@mac:~/code$ ",
    ]
    assert extract_last_command_output(plain_lines) == "file1.txt\nfile2.txt"

    assert extract_last_command_output(["only one prompt \uf105 "]) == ""


def test_merge_claude_settings_preserves_user_prefs_and_is_idempotent(tmp_path: Path) -> None:
    baseline = {
        "sandbox": {"enabled": True, "allowUnsandboxedCommands": False},
        "permissions": {
            "deny": [
                "Read(~/.ssh/**)",
                "Edit(~/.ssh/**)",
                "Bash(git push --force:*)",
            ]
        },
        "hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [{"type": "command"}]}]},
    }
    current = {
        "theme": "dark",
        "permissions": {"deny": ["Read(~/.custom-secret/**)", "Read(~/.ssh/**)"]},
        "sandbox": {"enabled": False, "allowUnsandboxedCommands": True},
    }

    merged, changed = merge_claude_settings(current, baseline)
    assert changed is True
    assert merged["theme"] == "dark"
    assert merged["sandbox"] == {"enabled": True, "allowUnsandboxedCommands": False}
    assert merged["permissions"]["deny"] == sorted(
        [
            "Bash(git push --force:*)",
            "Edit(~/.ssh/**)",
            "Read(~/.custom-secret/**)",
            "Read(~/.ssh/**)",
        ]
    )
    assert merged["hooks"]["PostToolUse"] == baseline["hooks"]["PostToolUse"]

    # Second merge is a no-op
    merged2, changed2 = merge_claude_settings(merged, baseline)
    assert changed2 is False
    assert merged2 == merged

    # File-level helper writes mode 0600 and preserves existing PostToolUse hooks
    baseline_path = tmp_path / "baseline.json"
    target_path = tmp_path / "settings.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
    target_path.write_text(
        json.dumps({"hooks": {"PostToolUse": [{"matcher": "Custom"}]}}),
        encoding="utf-8",
    )
    assert merge_claude_settings_file(target_path, baseline_path) is True
    assert (target_path.stat().st_mode & 0o777) == 0o600
    saved = json.loads(target_path.read_text(encoding="utf-8"))
    assert saved["hooks"]["PostToolUse"] == [{"matcher": "Custom"}]
    assert merge_claude_settings_file(target_path, baseline_path) is False

    # Merging sandbox.filesystem.denyRead preserves user entries and is idempotent
    fs_baseline = {
        **baseline,
        "sandbox": {
            "enabled": True,
            "allowUnsandboxedCommands": False,
            "filesystem": {"denyRead": ["~/.config/groundhog", "~/.ssh"]},
        },
    }
    fs_current = {
        "sandbox": {"filesystem": {"denyRead": ["~/.custom-vault", "~/.ssh"]}},
    }
    fs_merged, fs_changed = merge_claude_settings(fs_current, fs_baseline)
    assert fs_changed is True
    assert fs_merged["sandbox"]["filesystem"]["denyRead"] == [
        "~/.config/groundhog",
        "~/.custom-vault",
        "~/.ssh",
    ]
    fs_merged2, fs_changed2 = merge_claude_settings(fs_merged, fs_baseline)
    assert fs_changed2 is False
    assert fs_merged2 == fs_merged


def test_init_custom_and_verify_custom_end_to_end(tmp_path: Path) -> None:
    repo = tmp_path / "groundhog"
    home = tmp_path / "home"
    repo.mkdir()
    home.mkdir()
    shutil.copytree(REPO_ROOT / "custom.example", repo / "custom.example")
    if (REPO_ROOT / ".yamllint").is_file():
        shutil.copy2(REPO_ROOT / ".yamllint", repo / ".yamllint")

    paths = GroundhogPaths(repo_dir=repo, home_dir=home)
    out = io.StringIO()
    err = io.StringIO()

    rc = cmd_init_custom(paths, out=out, err=err)
    assert rc == 0, err.getvalue()
    assert (repo / "custom" / ".git").is_dir()
    assert (repo / "custom" / "config.yml").is_file()

    # Refuses to overwrite existing custom/
    assert cmd_init_custom(paths, out=out, err=err) == 1

    # Fresh scaffold passes verification
    out2 = io.StringIO()
    err2 = io.StringIO()
    assert cmd_verify_custom(paths, out=out2, err=err2) == 0, err2.getvalue()

    # Missing source in links.conf fails verification
    (repo / "custom" / "links.conf").write_text("does-not-exist:~/.foo\n", encoding="utf-8")
    err3 = io.StringIO()
    assert cmd_verify_custom(paths, out=io.StringIO(), err=err3) == 1
    assert "missing source does-not-exist" in err3.getvalue()

    # Malformed allowed_signers fails verification
    (repo / "custom" / "links.conf").write_text("", encoding="utf-8")
    (repo / "custom" / "allowed_signers").write_text("bad-line-only\n", encoding="utf-8")
    err4 = io.StringIO()
    assert cmd_verify_custom(paths, out=io.StringIO(), err=err4) == 1
    assert "Malformed allowed_signers" in err4.getvalue()


@pytest.mark.skipif(not shutil.which("stow"), reason="GNU stow not installed")
def test_link_status_diff_capture_unlink_in_isolated_home(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    home = tmp_path / "home"
    repo.mkdir()
    home.mkdir()

    # Create a minimal realistic repo layout with stow packages, manual link, and custom overlay
    (repo / "zsh").mkdir()
    (repo / "zsh" / ".zshenv").write_text("# zshenv\n", encoding="utf-8")
    (repo / "zsh" / ".zshrc").write_text("# zshrc\n", encoding="utf-8")
    (repo / "zsh" / ".zprofile").write_text("# zprofile\n", encoding="utf-8")
    (repo / "git" / ".config" / "git" / "template" / "hooks").mkdir(parents=True)
    (repo / "git" / ".gitconfig").write_text("[init]\n\tdefaultBranch = main\n", encoding="utf-8")
    (repo / "git" / ".config" / "git" / "template" / "hooks" / "pre-commit").write_text(
        "#!/usr/bin/env bash\n",
        encoding="utf-8",
    )
    (repo / "ssh" / ".ssh").mkdir(parents=True)
    (repo / "ssh" / ".ssh" / "config").write_text("Host *\n", encoding="utf-8")
    (repo / "ghostty" / ".config" / "ghostty").mkdir(parents=True)
    (repo / "ghostty" / ".config" / "ghostty" / "config").write_text(
        "window-save-state = never\n",
        encoding="utf-8",
    )
    (repo / "atuin" / ".config" / "atuin").mkdir(parents=True)
    (repo / "atuin" / ".config" / "atuin" / "config.toml").write_text(
        "auto_sync = false\n",
        encoding="utf-8",
    )
    (repo / "groundhog").write_text("#!/usr/bin/env bash\n", encoding="utf-8")

    # Custom overlay with one link and one app-managed copy
    custom = repo / "custom"
    custom.mkdir()
    (custom / "gitconfig").write_text("[user]\n\tname = Test\n", encoding="utf-8")
    (custom / "links.conf").write_text("gitconfig:~/.gitconfig.custom\n", encoding="utf-8")
    (custom / "app.json").write_text('{"v": 1}\n', encoding="utf-8")
    (custom / "copies.conf").write_text("app.json:~/.config/app/app.json\n", encoding="utf-8")

    # Pre-existing ~/.zprofile (stowed) and ~/.ssh/config (manual) should both be backed up
    (home / ".zprofile").write_text("# pre-existing zprofile\n", encoding="utf-8")
    (home / ".ssh").mkdir()
    (home / ".ssh" / "config").write_text("# old config\n", encoding="utf-8")

    paths = GroundhogPaths(repo_dir=repo, home_dir=home)

    rc = cmd_link(
        paths,
        skip_hooks=True,
        skip_tmux=True,
        skip_bat=True,
        out=io.StringIO(),
        err=io.StringIO(),
    )
    assert rc == 0
    assert (home / ".backups").stat().st_mode & 0o777 == 0o700
    assert (home / ".zshenv").is_symlink()
    assert (home / ".zshrc").is_symlink()
    assert (home / ".zprofile").is_symlink()
    assert list((home / ".backups").glob(".zprofile.backup.*"))
    assert (home / ".gitconfig").is_symlink()
    assert not (home / ".config" / "git").is_symlink()  # --no-folding verified!
    assert (home / ".ssh" / "config").is_symlink()
    assert list((home / ".backups").glob("config.backup.*"))
    assert (home / ".local" / "bin" / "groundhog").is_symlink()
    assert (home / ".gitconfig.custom").is_symlink()
    assert (home / ".config" / "ghostty").is_symlink()
    assert (home / ".config" / "app" / "app.json").read_text(encoding="utf-8") == '{"v": 1}\n'

    # Re-running cmd_link must be idempotent and never move files through folded dir symlinks
    rc2 = cmd_link(
        paths,
        skip_hooks=True,
        skip_tmux=True,
        skip_bat=True,
        out=io.StringIO(),
        err=io.StringIO(),
    )
    assert rc2 == 0
    assert (repo / "ghostty" / ".config" / "ghostty" / "config").is_file()
    assert (home / ".config" / "ghostty" / "config").is_file()

    # Simulate app modifying copy, then capture back into custom/
    (home / ".config" / "app" / "app.json").write_text('{"v": 2}\n', encoding="utf-8")
    assert cmd_capture(paths, out=io.StringIO()) == 0
    assert (custom / "app.json").read_text(encoding="utf-8") == '{"v": 2}\n'

    # Status and diff run cleanly (including folded packages like atuin)
    status_out = io.StringIO()
    assert cmd_status(paths, out=status_out) == 0
    assert ".zshrc" in status_out.getvalue()
    assert "✓ .config/atuin/config.toml" in status_out.getvalue()

    diff_out = io.StringIO()
    assert cmd_diff(paths, out=diff_out) == 0

    # Unlink cleans up stowed symlinks
    assert cmd_unlink(paths, out=io.StringIO(), err=io.StringIO()) == 0
    assert not (home / ".zshrc").exists()


def test_tui_menu_navigation_and_cli_merge_command(tmp_path: Path) -> None:
    items = build_menu_items()
    state = MenuState(items)
    assert state.current.key == "ansible"
    state.move(1)
    assert state.current.key == "check"
    state.move(-2)
    assert state.current.key == "quit"

    baseline = tmp_path / "base.json"
    target = tmp_path / "target.json"
    baseline.write_text(
        json.dumps({"permissions": {"deny": ["Read(~/.ssh/**)"]}}), encoding="utf-8"
    )
    rc = main(["merge-claude-settings", str(target), str(baseline)])
    assert rc == 0
    assert target.is_file()


def test_cli_forwards_ansible_and_check_flags(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    recorded: list[tuple[list[str], bool]] = []

    def fake_ansible(
        _paths: GroundhogPaths,
        extra_args: list[str],
        *,
        check: bool = False,
    ) -> int:
        recorded.append((extra_args, check))
        return 0

    monkeypatch.setattr("groundhog.cli.cmd_ansible", fake_ansible)
    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)

    assert main(["ansible", "--tags", "dev-tools,agents,dotfiles", "-vv"], paths=paths) == 0
    assert main(["check", "--tags", "defaults"], paths=paths) == 0
    assert recorded == [
        (["--tags", "dev-tools,agents,dotfiles", "-vv"], False),
        (["--tags", "defaults"], True),
    ]


def test_cmd_ansible_skips_sudoers_staging_when_detached_sudo_works(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    calls: list[list[str]] = []

    class FakeProc:
        def __init__(self, returncode: int = 0) -> None:
            self.returncode = returncode

    def fake_run(cmd: list[str], **_kwargs: object) -> FakeProc:
        calls.append(cmd)
        return FakeProc(0)

    monkeypatch.setattr(
        "groundhog.ops.shutil.which",
        lambda _name: "/opt/homebrew/bin/ansible-playbook",
    )
    monkeypatch.setattr("groundhog.ops.subprocess.run", fake_run)

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    out = io.StringIO()
    rc = cmd_ansible(paths, ["--tags", "sudo"], check=True, out=out, err=io.StringIO())

    assert rc == 0
    assert calls == [
        ["/usr/bin/sudo", "-n", "true"],
        ["ansible-playbook", str(paths.ansible_playbook), "--tags", "sudo", "--check", "--diff"],
    ]
    assert "non-interactive sudo" in out.getvalue()


def test_cmd_ansible_hardens_sudo_cleanup_warns_and_joins_keepalive(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_sudoers = tmp_path / "99-groundhog-ansible"
    calls: list[list[str]] = []
    join_timeouts: list[float | None] = []

    class FakeProc:
        def __init__(self, returncode: int = 0) -> None:
            self.returncode = returncode

    class TrackingThread:
        def __init__(self, *, target: object, daemon: bool = False) -> None:
            self._target = target
            self.daemon = daemon
            self.started = False

        def start(self) -> None:
            self.started = True

        def join(self, timeout: float | None = None) -> None:
            join_timeouts.append(timeout)
            # Keepalive thread must be joined BEFORE sudo -k is invoked.
            assert ["/usr/bin/sudo", "-k"] not in calls

    def fake_run(cmd: list[str], **_kwargs: object) -> FakeProc:
        calls.append(cmd)
        if cmd == ["/usr/bin/sudo", "-n", "true"]:
            return FakeProc(1)
        if cmd[:3] == ["/usr/bin/sudo", "sh", "-c"]:
            fake_sudoers.write_text("Defaults timestamp_type=global\n", encoding="utf-8")
            return FakeProc(0)
        if cmd == ["/usr/bin/sudo", "-n", "rm", "-f", str(fake_sudoers)]:
            # Simulate expired sudo ticket: rm fails and drop-in stays on disk.
            return FakeProc(1)
        return FakeProc(0)

    monkeypatch.setattr("groundhog.ops.ANSIBLE_SUDOERS_TMP", fake_sudoers)
    monkeypatch.setattr(
        "groundhog.ops.shutil.which",
        lambda _name: "/opt/homebrew/bin/ansible-playbook",
    )
    monkeypatch.setattr("groundhog.ops.subprocess.run", fake_run)
    monkeypatch.setattr("groundhog.ops.threading.Thread", TrackingThread)
    monkeypatch.setattr("groundhog.ops.sys.stdin", io.StringIO())

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    out = io.StringIO()
    err = io.StringIO()
    rc = cmd_ansible(paths, ["--tags", "sudo"], out=out, err=err)

    assert rc == 0
    assert join_timeouts == [2]
    assert ["/usr/bin/sudo", "-n", "rm", "-f", str(fake_sudoers)] in calls
    assert ["/usr/bin/sudo", "rm", "-f", str(fake_sudoers)] not in calls
    assert calls[-1] == ["/usr/bin/sudo", "-k"]
    assert "WARNING" in err.getvalue()
    assert str(fake_sudoers) in err.getvalue()
    assert "Defaults timestamp_type=global" in err.getvalue()


def test_cmd_ansible_tty_fallback_removes_sudoers_dropin(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_sudoers = tmp_path / "99-groundhog-ansible"
    calls: list[list[str]] = []

    class FakeProc:
        def __init__(self, returncode: int = 0) -> None:
            self.returncode = returncode

    class FakeTTY(io.StringIO):
        def isatty(self) -> bool:
            return True

    def fake_run(cmd: list[str], **_kwargs: object) -> FakeProc:
        calls.append(cmd)
        if cmd == ["/usr/bin/sudo", "-n", "true"]:
            return FakeProc(1)
        if cmd[:3] == ["/usr/bin/sudo", "sh", "-c"]:
            fake_sudoers.write_text("Defaults timestamp_type=global\n", encoding="utf-8")
            return FakeProc(0)
        if cmd == ["/usr/bin/sudo", "-n", "rm", "-f", str(fake_sudoers)]:
            return FakeProc(1)
        if cmd == ["/usr/bin/sudo", "rm", "-f", str(fake_sudoers)]:
            fake_sudoers.unlink(missing_ok=True)
            return FakeProc(0)
        return FakeProc(0)

    monkeypatch.setattr("groundhog.ops.ANSIBLE_SUDOERS_TMP", fake_sudoers)
    monkeypatch.setattr(
        "groundhog.ops.shutil.which",
        lambda _name: "/opt/homebrew/bin/ansible-playbook",
    )
    monkeypatch.setattr("groundhog.ops.subprocess.run", fake_run)
    monkeypatch.setattr("groundhog.ops.sys.stdin", FakeTTY())

    paths = GroundhogPaths(repo_dir=tmp_path, home_dir=tmp_path)
    out = io.StringIO()
    err = io.StringIO()
    rc = cmd_ansible(paths, [], out=out, err=err)

    assert rc == 0
    assert ["/usr/bin/sudo", "rm", "-f", str(fake_sudoers)] in calls
    assert not fake_sudoers.exists()
    assert "retrying interactively" in err.getvalue()
    assert "remains active" not in err.getvalue()


def test_cmd_link_prechecks_pinned_tmux_plugins_variants_and_missing_conf(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    home = tmp_path / "home"
    repo.mkdir()
    home.mkdir()
    (repo / "groundhog").write_text("#!/usr/bin/env bash\n", encoding="utf-8")

    events: list[tuple[str, str, Path, str]] = []

    def fake_ensure_git_checkout(repo_url: str, target_dir: Path, commit: str) -> None:
        events.append(("checkout", repo_url, target_dir, commit))

    class FakeProc:
        def __init__(self) -> None:
            self.returncode = 0
            self.stdout = 'Already installed "tmux"\n'
            self.stderr = ""

    def fake_run(cmd: list[str], **_kwargs: object) -> FakeProc:
        events.append(("run", cmd[0], Path(cmd[0]), ""))
        return FakeProc()

    monkeypatch.setattr("groundhog.ops.STOW_PACKAGES", ())
    monkeypatch.setattr("groundhog.ops.manual_links", lambda _paths: [])
    monkeypatch.setattr("groundhog.ops.app_copies", lambda _paths: [])
    monkeypatch.setattr("groundhog.ops.shutil.which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr("groundhog.ops.ensure_git_checkout", fake_ensure_git_checkout)
    monkeypatch.setattr("groundhog.ops.subprocess.run", fake_run)

    paths = GroundhogPaths(repo_dir=repo, home_dir=home)
    plugins_dir = home / ".tmux" / "plugins"
    tpm_install = plugins_dir / "tpm" / "bin" / "install_plugins"

    # Missing tmux.conf: only TPM itself is checked out before install_plugins runs.
    rc_missing = cmd_link(
        paths, skip_hooks=True, skip_tmux=False, skip_bat=True, out=io.StringIO(), err=io.StringIO()
    )
    assert rc_missing == 0
    assert events == [
        (
            "checkout",
            "https://github.com/tmux-plugins/tpm",
            plugins_dir / "tpm",
            "99469c4a9b1ccf77fade25842dc7bafbc8ce9946",
        ),
        ("run", str(tpm_install), tpm_install, ""),
    ]

    # XDG tmux.conf takes precedence over ~/.tmux.conf and handles quote/URL/comment variants.
    events.clear()
    sha_a = "b2f219c00609ea1772bcfbdae0697807184743e4"
    sha_b = "43832651ede43f54dcf0588727c1957fe648d57d"
    sha_c = "ACFD36E4FCBA99F8310A7DFB432111C242FE7392"
    (home / ".tmux.conf").write_text(
        f"set -g @plugin 'tmux-plugins/ignored-fallback#{sha_a}'\n",
        encoding="utf-8",
    )
    xdg_conf = home / ".config" / "tmux" / "tmux.conf"
    xdg_conf.parent.mkdir(parents=True)
    xdg_conf.write_text(
        "\n".join(
            [
                "# set -g @plugin 'commented/out#b2f219c00609ea1772bcfbdae0697807184743e4'",
                "set -g @plugin 'tmux-plugins/tpm#99469c4a9b1ccf77fade25842dc7bafbc8ce9946'",
                f"set -g @plugin 'catppuccin/tmux#{sha_a}' # v2.1.3",
                f'set-option -g @plugin "https://example.com/org/custom-plugin.git#{sha_b}"',
                f"set -g @plugin tmux-plugins/tmux-yank#{sha_c}",
                "set -g @plugin 'tmux-plugins/unpinned'",
                "set -g @plugin 'tmux-plugins/branch-pinned#main'",
                "set -g @plugin 'tmux-plugins/short-sha#deadbeef'",
            ]
        ),
        encoding="utf-8",
    )

    rc_xdg = cmd_link(
        paths, skip_hooks=True, skip_tmux=False, skip_bat=True, out=io.StringIO(), err=io.StringIO()
    )
    assert rc_xdg == 0
    assert events == [
        (
            "checkout",
            "https://github.com/tmux-plugins/tpm",
            plugins_dir / "tpm",
            "99469c4a9b1ccf77fade25842dc7bafbc8ce9946",
        ),
        ("checkout", "https://github.com/catppuccin/tmux", plugins_dir / "tmux", sha_a),
        (
            "checkout",
            "https://example.com/org/custom-plugin.git",
            plugins_dir / "custom-plugin",
            sha_b,
        ),
        (
            "checkout",
            "https://github.com/tmux-plugins/tmux-yank",
            plugins_dir / "tmux-yank",
            sha_c.lower(),
        ),
        ("run", str(tpm_install), tpm_install, ""),
    ]

    # Also verify the real repo tmux/.tmux.conf pins all non-TPM plugins cleanly.
    events.clear()
    xdg_conf.unlink()
    (home / ".tmux.conf").write_text(
        (REPO_ROOT / "tmux" / ".tmux.conf").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    rc_repo = cmd_link(
        paths, skip_hooks=True, skip_tmux=False, skip_bat=True, out=io.StringIO(), err=io.StringIO()
    )
    assert rc_repo == 0
    checked_out = [(url, path.name) for kind, url, path, _sha in events if kind == "checkout"]
    assert ("https://github.com/catppuccin/tmux", "tmux") in checked_out
    assert ("https://github.com/tmux-plugins/tmux-battery", "tmux-battery") in checked_out
    assert ("https://github.com/tmux-plugins/tmux-resurrect", "tmux-resurrect") in checked_out
    assert ("https://github.com/tmux-plugins/tmux-continuum", "tmux-continuum") in checked_out
    assert ("https://github.com/tmux-plugins/tmux-yank", "tmux-yank") in checked_out
    assert events[-1] == ("run", str(tpm_install), tpm_install, "")


class _DocsHtmlInspector(HTMLParser):
    """Collect element IDs and href/src targets from docs/index.html."""

    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if value is None:
                continue
            if name == "id":
                self.ids.add(value)
            elif name in {"href", "src"}:
                self.links.append((name, value))


def test_docs_index_mounts_roots_and_has_no_broken_local_links() -> None:
    docs_dir = REPO_ROOT / "docs"
    index_html = (docs_dir / "index.html").read_text(encoding="utf-8")

    inspector = _DocsHtmlInspector()
    inspector.feed(index_html)

    assert "demo-root" in inspector.ids
    assert "agency-companion" in inspector.ids
    assert "https://groundhog-agency.davebarton.cc/" in index_html

    local_targets: list[str] = []
    for _attr, raw in inspector.links:
        if raw.startswith(("http://", "https://", "mailto:", "data:", "//", "#")):
            continue
        rel = raw.split("#", 1)[0].split("?", 1)[0]
        if not rel:
            continue
        local_targets.append(rel)
        resolved = (docs_dir / rel).resolve()
        assert resolved.is_relative_to(docs_dir.resolve()), f"Link escapes docs/: {raw}"
        assert resolved.is_file(), f"Broken local asset link in docs/index.html: {raw}"

    for expected in (
        "style.css",
        "demos.css",
        "app.js",
        "images/groundhog-logo.jpg",
        "assets/demos/groundhog-showcase.mp4",
        "assets/demos/groundhog-showcase.webm",
        "assets/demos/groundhog-showcase.vtt",
    ):
        assert expected in local_targets

    app_js = (docs_dir / "app.js").read_text(encoding="utf-8")
    imports = re.findall(r"""from\s+['"](\./[^'"]+)['"]""", app_js)
    assert "./demos.js" in imports
    for rel_import in imports:
        resolved = (docs_dir / rel_import).resolve()
        assert resolved.is_relative_to(docs_dir.resolve()), f"Import escapes docs/: {rel_import}"
        assert resolved.is_file(), f"Broken local ES module import in docs/app.js: {rel_import}"


def test_docs_demos_defines_six_scenes_and_reduced_motion() -> None:
    docs_dir = REPO_ROOT / "docs"
    demos_js = (docs_dir / "demos.js").read_text(encoding="utf-8")
    demos_css = (docs_dir / "demos.css").read_text(encoding="utf-8")

    scenes_match = re.search(
        r"const SCENES = \{(?P<body>.*?)\n\};",
        demos_js,
        flags=re.DOTALL,
    )
    assert scenes_match is not None, "SCENES object not found in docs/demos.js"
    scenes_body = scenes_match.group("body")

    scene_keys = re.findall(r"^  (?:'([^']+)'|([a-z0-9-]+)):\s*\{", scenes_body, flags=re.MULTILINE)
    parsed_keys = [quoted or bare for quoted, bare in scene_keys]
    expected_scenes = ["bootstrap", "agency", "agentic", "pqc", "install-app", "adopt"]
    assert parsed_keys == expected_scenes

    # Each scene defines label, caption, copy, and steps.
    assert len(re.findall(r"^    label:\s*'", scenes_body, flags=re.MULTILINE)) == 6
    assert len(re.findall(r"^    caption:\s*'", scenes_body, flags=re.MULTILINE)) == 6
    assert len(re.findall(r"^    copy:\s*", scenes_body, flags=re.MULTILINE)) == 6
    assert len(re.findall(r"^    steps:\s*\[", scenes_body, flags=re.MULTILINE)) == 6

    # Reduced-motion handling in JS runtime and CSS.
    assert "export function mountDemos" in demos_js
    assert "prefersReducedMotion" in demos_js
    assert "return prefersReducedMotion ||" in demos_js
    assert "@media (prefers-reduced-motion: reduce)" in demos_css


def test_docs_narrated_showcase_assets_are_valid() -> None:
    demos_dir = REPO_ROOT / "docs" / "assets" / "demos"
    mp4 = demos_dir / "groundhog-showcase.mp4"
    webm = demos_dir / "groundhog-showcase.webm"
    poster = demos_dir / "groundhog-showcase.png"
    vtt = demos_dir / "groundhog-showcase.vtt"

    assert b"ftyp" in mp4.read_bytes()[:16]
    assert webm.read_bytes()[:4] == b"\x1a\x45\xdf\xa3"
    assert poster.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert vtt.read_text(encoding="utf-8").startswith("WEBVTT")


def test_docs_contains_no_personal_user_paths() -> None:
    docs_dir = REPO_ROOT / "docs"
    forbidden = b"/" + b"Users/"
    for path in sorted(docs_dir.rglob("*")):
        if not path.is_file():
            continue
        assert forbidden not in path.read_bytes(), (
            f"Personal user path leaked in {path.relative_to(REPO_ROOT)}"
        )


def test_zshenv_is_tracked_in_zsh_stow_targets() -> None:
    assert ".zshenv" in STATIC_TARGETS["zsh"]
    assert ".zshrc" in STATIC_TARGETS["zsh"]
    assert ".zprofile" in STATIC_TARGETS["zsh"]

    paths = GroundhogPaths(repo_dir=REPO_ROOT, home_dir=Path.home())
    targets = get_targets(paths, "zsh")
    assert ".zshenv" in targets
    assert ".zshrc" in targets
    assert ".zprofile" in targets

    zshenv = REPO_ROOT / "zsh" / ".zshenv"
    assert zshenv.is_file()
    forbidden = "/" + "Users/"
    assert forbidden not in zshenv.read_text(encoding="utf-8")


def test_zshenv_noninteractive_bootstrap_path_locale_and_quiet(tmp_path: Path) -> None:
    zsh_bin = shutil.which("zsh")
    assert zsh_bin is not None, "zsh executable is required"
    zdotdir = tmp_path / "zsh"
    shutil.copytree(
        REPO_ROOT / "zsh",
        zdotdir,
        ignore=shutil.ignore_patterns(".zcompdump*", ".DS_Store"),
    )
    assert (zdotdir / ".zshenv").is_file()

    # Zero stdout/stderr on non-interactive zsh -c 'true'
    base_env = {"HOME": str(tmp_path), "ZDOTDIR": str(zdotdir), "PATH": "", "LANG": "C"}
    quiet = subprocess.run(
        [zsh_bin, "-c", "true"],
        env=base_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert quiet.returncode == 0
    assert quiet.stdout == ""
    assert quiet.stderr == ""

    # Empty PATH and LANG=C resolves Homebrew bin and sets UTF-8 LANG
    bootstrap = subprocess.run(
        [zsh_bin, "-c", 'printf "%s\\n%s\\n" "$PATH" "$LANG"'],
        env=base_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bootstrap.returncode == 0
    assert bootstrap.stderr == ""
    path_out, lang_out = bootstrap.stdout.splitlines()
    path_parts = path_out.split(":")
    assert path_parts[0] == "/opt/homebrew/bin"
    if os.path.isdir("/usr/local/bin"):
        assert "/usr/local/bin" in path_parts
    assert lang_out == "en_US.UTF-8"

    # Existing PATH entries are deduplicated with /opt/homebrew/bin prepended first
    dedup_res = subprocess.run(
        [zsh_bin, "-c", 'printf "%s" "$PATH"'],
        env={
            "HOME": str(tmp_path),
            "ZDOTDIR": str(zdotdir),
            "PATH": "/usr/bin:/opt/homebrew/bin:/bin",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert dedup_res.returncode == 0
    dedup_parts = dedup_res.stdout.split(":")
    assert dedup_parts[0] == "/opt/homebrew/bin"
    assert dedup_parts.count("/opt/homebrew/bin") == 1
    assert "/usr/bin" in dedup_parts
    assert "/bin" in dedup_parts

    # Unset LANG and bare POSIX locale both fall back to en_US.UTF-8; existing UTF-8 is preserved
    for extra_env, expected in (
        ({}, "en_US.UTF-8::"),
        ({"LANG": "POSIX"}, "en_US.UTF-8::"),
        ({"LANG": "en_AU.UTF-8"}, "en_AU.UTF-8::"),
        ({"LC_ALL": "en_AU.UTF-8"}, ":en_AU.UTF-8:"),
        ({"LC_CTYPE": "UTF-8"}, "::UTF-8"),
    ):
        locale_res = subprocess.run(
            [zsh_bin, "-c", 'printf "%s" "${LANG:-}:${LC_ALL:-}:${LC_CTYPE:-}"'],
            env={"HOME": str(tmp_path), "ZDOTDIR": str(zdotdir), "PATH": "", **extra_env},
            capture_output=True,
            text=True,
            check=False,
        )
        assert locale_res.returncode == 0
        assert locale_res.stdout == expected


def test_sshd_hardening_template_includes_keepalives_and_acceptenv() -> None:
    template = (
        REPO_ROOT / "ansible" / "roles" / "macos_defaults" / "templates" / "sshd-hardening.conf.j2"
    ).read_text(encoding="utf-8")
    assert "AcceptEnv LANG LC_* MOBILE" in template
    assert "ClientAliveInterval 30" in template
    assert "ClientAliveCountMax 3" in template


def test_dev_tools_installs_mobile_tmux_with_0755() -> None:
    tasks = (REPO_ROOT / "ansible" / "roles" / "dev_tools" / "tasks" / "main.yml").read_text(
        encoding="utf-8"
    )
    match = re.search(
        r"-\s+name:[^\n]*mobile[^\n]*\n"
        r"\s+ansible\.builtin\.template:\n"
        r"(?:\s+(?:dest|mode|src):[^\n]+\n){3}",
        tasks,
        flags=re.IGNORECASE,
    )
    assert match is not None, "dev_tools/tasks/main.yml must install mobile-tmux via template"
    block = match.group(0)
    assert 'dest: "{{ home_dir }}/.local/bin/mobile-tmux"' in block
    assert 'mode: "0755"' in block
    assert "src: mobile-tmux.j2" in block


def test_mobile_tmux_launcher_grouped_session_and_fallback(tmp_path: Path) -> None:
    template = REPO_ROOT / "ansible" / "roles" / "dev_tools" / "templates" / "mobile-tmux.j2"
    assert template.is_file()

    launcher = tmp_path / "mobile-tmux"
    launcher.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
    launcher.chmod(0o755)

    # 1) When main does not exist, creates main detached then attaches grouped mobile-<pid>
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    log_file = tmp_path / "tmux.log"
    fake_tmux = fake_bin / "tmux"
    fake_tmux.write_text(
        "#!/bin/sh\n"
        'printf "ENV:%s:%s:%s ARGS:%s\\n" '
        '"${MOBILE:-}" "${CLAUDE_CODE_NO_FLICKER:-}" "${CLAUDE_CODE_TMUX_TRUECOLOR:-}" '
        f'"$*" >> "{log_file}"\n'
        'if [ "$1" = "has-session" ]; then\n'
        '  exit "${FAKE_HAS_SESSION_RC:-1}"\n'
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    fake_tmux.chmod(0o755)

    base_path = f"{fake_bin}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
    res = subprocess.run(
        [str(launcher)],
        env={"HOME": str(tmp_path), "PATH": base_path, "FAKE_HAS_SESSION_RC": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    lines = log_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert lines[0] == "ENV:1:1:1 ARGS:has-session -t main"
    assert lines[1] == "ENV:1:1:1 ARGS:new-session -d -s main"
    assert re.fullmatch(
        r"ENV:1:1:1 ARGS:new-session -t main -s mobile-\d+ ; set-option destroy-unattached on",
        lines[2],
    )

    # 2) When main already exists, skips detached creation and attaches grouped session
    log_file.unlink()
    res_existing = subprocess.run(
        [str(launcher)],
        env={"HOME": str(tmp_path), "PATH": base_path, "FAKE_HAS_SESSION_RC": "0"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_existing.returncode == 0, res_existing.stderr
    existing_lines = log_file.read_text(encoding="utf-8").splitlines()
    assert len(existing_lines) == 2
    assert existing_lines[0] == "ENV:1:1:1 ARGS:has-session -t main"
    assert re.fullmatch(
        r"ENV:1:1:1 ARGS:new-session -t main -s mobile-\d+ ; set-option destroy-unattached on",
        existing_lines[1],
    )

    # 3) When tmux is unavailable, falls back to ~/.local/bin/interactive-shell
    local_bin = tmp_path / ".local" / "bin"
    local_bin.mkdir(parents=True)
    fake_shell = local_bin / "interactive-shell"
    fake_shell.write_text(
        "#!/bin/sh\n"
        'printf "FALLBACK:%s:%s:%s\\n" '
        '"${MOBILE:-}" "${CLAUDE_CODE_NO_FLICKER:-}" "${CLAUDE_CODE_TMUX_TRUECOLOR:-}"\n',
        encoding="utf-8",
    )
    fake_shell.chmod(0o755)

    zsh_bin = shutil.which("zsh")
    assert zsh_bin is not None
    fallback = subprocess.run(
        [
            zsh_bin,
            "-c",
            'command() { if [ "$1" = "-v" ] && [ "$2" = "tmux" ]; then return 1; fi; '
            'builtin command "$@"; }; . "$1"',
            "_",
            str(launcher),
        ],
        env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert fallback.returncode == 0, fallback.stderr
    assert fallback.stdout.strip() == "FALLBACK:1:1:1"


def test_zshrc_remote_auto_attach_guards(tmp_path: Path) -> None:
    import pty

    zsh_bin = shutil.which("zsh")
    assert zsh_bin is not None, "zsh executable is required"
    zdotdir = tmp_path / "zsh"
    shutil.copytree(
        REPO_ROOT / "zsh",
        zdotdir,
        ignore=shutil.ignore_patterns(".zcompdump*", ".DS_Store"),
    )

    local_bin = tmp_path / ".local" / "bin"
    local_bin.mkdir(parents=True)
    marker = local_bin / "mobile-tmux"
    marker.write_text(
        "#!/bin/sh\n"
        'printf "MOBILE_TMUX_EXEC:%s:%s:%s\\n" '
        '"${MOBILE:-}" "${CLAUDE_CODE_NO_FLICKER:-}" "${CLAUDE_CODE_TMUX_TRUECOLOR:-}"\n',
        encoding="utf-8",
    )
    marker.chmod(0o755)

    def _run_interactive_pty(extra_env: dict[str, str]) -> str:
        master_fd, slave_fd = pty.openpty()
        env = {
            "HOME": str(tmp_path),
            "ZDOTDIR": str(zdotdir),
            "PATH": "/usr/bin:/bin",
            "TERM": "xterm-256color",
            **extra_env,
        }
        try:
            proc = subprocess.Popen(
                [
                    zsh_bin,
                    "-i",
                    "-c",
                    'printf "ZSH_STAYED:%s:%s:%s\\n" '
                    '"${MOBILE:-}" "${CLAUDE_CODE_NO_FLICKER:-}" "${CLAUDE_CODE_TMUX_TRUECOLOR:-}"',
                ],
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                env=env,
                close_fds=True,
            )
            os.close(slave_fd)
            chunks: list[bytes] = []
            while True:
                try:
                    data = os.read(master_fd, 4096)
                except OSError:
                    break
                if not data:
                    break
                chunks.append(data)
            proc.wait(timeout=10)
            assert proc.returncode == 0
            return b"".join(chunks).decode("utf-8", errors="replace")
        finally:
            os.close(master_fd)

    # Interactive SSH TTY with no TMUX and no NO_TMUX -> execs mobile-tmux
    ssh_out = _run_interactive_pty({"SSH_CONNECTION": "100.64.0.1 54321 100.64.0.2 22"})
    assert "MOBILE_TMUX_EXEC:" in ssh_out
    assert "ZSH_STAYED:" not in ssh_out

    # NO_TMUX=1 bypasses mobile-tmux
    no_tmux_out = _run_interactive_pty(
        {"SSH_CONNECTION": "100.64.0.1 54321 100.64.0.2 22", "NO_TMUX": "1"}
    )
    assert "ZSH_STAYED:" in no_tmux_out
    assert "MOBILE_TMUX_EXEC:" not in no_tmux_out

    # Existing $TMUX bypasses mobile-tmux
    in_tmux_out = _run_interactive_pty(
        {"SSH_CONNECTION": "100.64.0.1 54321 100.64.0.2 22", "TMUX": "/tmp/tmux-501/default,1,0"}
    )
    assert "ZSH_STAYED:" in in_tmux_out
    assert "MOBILE_TMUX_EXEC:" not in in_tmux_out

    # MOBILE=1 with NO_TMUX=1 exports Claude Code tmux/no-flicker flags without execing
    mobile_env_out = _run_interactive_pty({"MOBILE": "1", "NO_TMUX": "1"})
    assert "ZSH_STAYED:1:1:1" in mobile_env_out
    assert "MOBILE_TMUX_EXEC:" not in mobile_env_out

    # Non-interactive shell with SSH_CONNECTION does not exec mobile-tmux
    non_interactive = subprocess.run(
        [zsh_bin, "-c", 'printf "NON_INTERACTIVE_OK\\n"'],
        env={
            "HOME": str(tmp_path),
            "ZDOTDIR": str(zdotdir),
            "PATH": "/usr/bin:/bin",
            "SSH_CONNECTION": "100.64.0.1 54321 100.64.0.2 22",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert non_interactive.returncode == 0
    assert non_interactive.stdout.strip() == "NON_INTERACTIVE_OK"
    assert "MOBILE_TMUX_EXEC:" not in non_interactive.stdout


def test_single_runtime_agency_docs_are_current() -> None:
    stale_tokens = (
        "agency-dash",
        "agency-report",
        "agy_hooks.py",
        "agy_plugins.py",
        "harness/.claude/hooks/",
    )
    for name in ("AGENTIC.md", "README.md", "SECURITY.md"):
        content = (REPO_ROOT / name).read_text(encoding="utf-8")
        for token in stale_tokens:
            assert token not in content, f"{name} still references stale token {token!r}"

    agentic = (REPO_ROOT / "AGENTIC.md").read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    security = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")

    for shim in ("agency-install", "agency-ops", "agency-board", "agency-gtq", "agency-kb"):
        assert shim in agentic, f"AGENTIC.md missing wrapper {shim!r}"
    assert "agency-{install,ops,board,gtq,kb}" in readme

    for skill in (
        "/agency-research",
        "/agency-architect",
        "/agency-spec",
        "/agency-next",
        "/agency-next-all",
        "/agency-full-auto",
        "agency-frontend-design",
        "/agency-retro",
        "/agency-handoff",
    ):
        assert skill in agentic, f"AGENTIC.md missing skill {skill!r}"
        assert skill in readme, f"README.md missing skill {skill!r}"

    for required in (
        "harness/tools/",
        "harness/runtime/",
        "hooks.py",
        "plugins.py",
        ".ws/t-<N>",
    ):
        assert required in agentic, f"AGENTIC.md missing {required!r}"

    for required in ("guards.py", "hooks.py", "precheck.py", "workspace.py", ".ws/t-<N>"):
        assert required in security, f"SECURITY.md missing {required!r}"
