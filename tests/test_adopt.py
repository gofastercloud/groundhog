"""Tests for groundhog adopt and groundhog clean."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from groundhog import adopt as adopt_mod
from groundhog.adopt import (
    MANAGED_BIN_NAMES,
    AdoptPlan,
    _apply_adopt_files,
    _backup_conflicts,
    cmd_adopt,
    cmd_clean,
    scan_adopt,
)
from groundhog.cli import main as cli_main
from groundhog.config import GroundhogPaths


def _make_fake_repo(tmp_path: Path) -> GroundhogPaths:
    repo = tmp_path / "repo"
    home = tmp_path / "home"
    home.mkdir()
    (repo / "zsh").mkdir(parents=True)
    (repo / "zsh" / ".zshrc").write_text("# groundhog zshrc\n", encoding="utf-8")
    (repo / "git").mkdir(parents=True)
    (repo / "git" / ".gitconfig").write_text(
        "[include]\n    path = ~/.gitconfig.custom\n", encoding="utf-8"
    )
    (repo / "ssh" / ".ssh").mkdir(parents=True)
    (repo / "ssh" / ".ssh" / "config").write_text("Host *\n  ForwardAgent no\n", encoding="utf-8")
    (repo / "homebrew").mkdir(parents=True)
    (repo / "homebrew" / ".Brewfile").write_text('brew "git"\n', encoding="utf-8")
    (repo / "custom.example").mkdir(parents=True)
    (repo / "custom.example" / "config.yml").write_text("---\n", encoding="utf-8")
    (repo / "custom.example" / "Brewfile").write_text("# custom brewfile\n", encoding="utf-8")
    (repo / "custom.example" / "gitconfig").write_text("# custom gitconfig\n", encoding="utf-8")
    (repo / "custom.example" / ".gitignore").write_text(".DS_Store\n", encoding="utf-8")
    return GroundhogPaths(repo_dir=repo, home_dir=home)


def test_scan_adopt_detects_conflicts_identity_and_secrets(tmp_path: Path) -> None:
    paths = _make_fake_repo(tmp_path)
    (paths.home_dir / ".zshrc").write_text(
        'export PATH="$HOME/bin:$PATH"\nexport MY_CUSTOM_API_KEY="placeholder-value"\n',
        encoding="utf-8",
    )
    (paths.home_dir / ".gitconfig").write_text(
        "[user]\n"
        "    name = Jane Dev\n"
        "    email = jane@example.invalid\n"
        "    signingkey = ~/.ssh/id_ed25519.pub\n",
        encoding="utf-8",
    )
    (paths.home_dir / ".ssh").mkdir()
    (paths.home_dir / ".ssh" / "config").write_text(
        "Host lab\n  HostName 10.0.0.5\n", encoding="utf-8"
    )

    plan = scan_adopt(paths, include_system=False)
    assert ".zshrc" in plan.conflicts
    assert ".gitconfig" in plan.conflicts
    assert ".ssh/config" in plan.conflicts
    assert plan.git_identity["user.name"] == "Jane Dev"
    assert plan.git_identity["user.signingkey"] == "~/.ssh/id_ed25519.pub"
    assert plan.ssh_config_present is True
    assert plan.zshrc_present is True
    assert len(plan.secret_warnings) == 1
    assert ".zshrc:2" in plan.secret_warnings[0]


def test_adopt_apply_snapshots_and_skips_secret_zshrc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _make_fake_repo(tmp_path)
    (paths.home_dir / ".zshrc").write_text('export API_TOKEN="secret"\n', encoding="utf-8")
    (paths.home_dir / ".gitconfig").write_text(
        "[user]\n"
        "    name = Jane Dev\n"
        "    email = jane@example.invalid\n"
        "    signingkey = ~/.ssh/id_sign.pub\n",
        encoding="utf-8",
    )
    (paths.home_dir / ".ssh").mkdir()
    (paths.home_dir / ".ssh" / "config").write_text(
        "Host lab\n  HostName 10.0.0.5\n", encoding="utf-8"
    )

    fake_plan = AdoptPlan(
        conflicts=[".gitconfig", ".ssh/config", ".zshrc"],
        extra_brew_lines=['brew "ripgrep"', 'cask "linear-linear"'],
        dock_apps=["/Applications/Ghostty.app", "/Applications/Safari.app"],
        git_identity={
            "user.name": "Jane Dev",
            "user.email": "jane@example.invalid",
            "user.signingkey": "~/.ssh/id_sign.pub",
        },
        ssh_config_present=True,
        zshrc_present=True,
        secret_warnings=["~/.zshrc:1 looks like a secret/token assignment"],
    )
    monkeypatch.setattr("groundhog.adopt.scan_adopt", lambda *a, **kw: fake_plan)

    rc = cmd_adopt(paths, apply=True, as_json=True)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    backup_dir = Path(payload["backup_dir"])
    assert (backup_dir / "manifest.json").is_file()
    assert (backup_dir / "files" / ".zshrc").is_file()
    assert 'brew "ripgrep"' in paths.custom_brewfile.read_text(encoding="utf-8")
    assert "/Applications/Ghostty.app" in (paths.custom_dir / "config.yml").read_text(
        encoding="utf-8"
    )
    assert "Jane Dev" in (paths.custom_dir / "gitconfig").read_text(encoding="utf-8")
    assert "id_sign.pub" in (paths.home_dir / ".gitconfig.local").read_text(encoding="utf-8")
    assert "Host lab" in (paths.home_dir / ".ssh" / "config.local").read_text(encoding="utf-8")
    assert not (paths.home_dir / ".zshrc.local").exists(), (
        "must not copy zshrc with secret warnings"
    )


def test_clean_removes_managed_links_and_restores_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _make_fake_repo(tmp_path)
    (paths.home_dir / ".zshrc").write_text("# my original zshrc\n", encoding="utf-8")
    (paths.home_dir / ".ssh").mkdir()
    (paths.home_dir / ".ssh" / "config").write_text("Host mybox\n", encoding="utf-8")

    # Apply adopt to create a real backup manifest.
    assert cmd_adopt(paths, apply=True, include_system=False) == 0

    # Simulate Groundhog replacing files with managed links + wrappers.
    (paths.home_dir / ".zshrc").unlink()
    (paths.home_dir / ".zshrc").symlink_to(paths.repo_dir / "zsh" / ".zshrc")
    (paths.home_dir / ".ssh" / "config").unlink()
    (paths.home_dir / ".ssh" / "config").symlink_to(paths.repo_dir / "ssh" / ".ssh" / "config")
    paths.local_bin_dir.mkdir(parents=True, exist_ok=True)
    wrapper = paths.local_bin_dir / "agent-git"
    wrapper.write_text("#!/usr/bin/env bash\n# Managed by Groundhog\n", encoding="utf-8")

    # Stub cmd_unlink so stow isn't required in unit tests.
    monkeypatch.setattr("groundhog.adopt.cmd_unlink", lambda _: 0)

    assert cmd_clean(paths, restore_latest=True, dry_run=True) == 0
    assert wrapper.exists()

    assert cmd_clean(paths, restore_latest=True, dry_run=False) == 0
    assert not wrapper.exists()
    assert not (paths.home_dir / ".zshrc").is_symlink()
    assert (paths.home_dir / ".zshrc").read_text(encoding="utf-8") == "# my original zshrc\n"
    assert not (paths.home_dir / ".ssh" / "config").is_symlink()
    assert (paths.home_dir / ".ssh" / "config").read_text(encoding="utf-8") == "Host mybox\n"


def test_cli_adopt_json_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Stub system discovery so the test never shells out to real Homebrew or
    # the Dock (slow, network-bound, and blocked in sandboxed runs).
    monkeypatch.setattr(adopt_mod, "_discover_extra_brew", lambda _paths: ['brew "ripgrep"'])
    monkeypatch.setattr(adopt_mod, "_discover_dock_apps", lambda: ["/Applications/Example.app"])
    paths = _make_fake_repo(tmp_path)
    assert cli_main(["adopt", "--json"], paths=paths) == 0
    data = json.loads(capsys.readouterr().out)
    assert "conflicts" in data and "secret_warnings" in data
    assert data["dock_apps"] == ["/Applications/Example.app"]
    assert isinstance(subprocess.CompletedProcess([], 0), subprocess.CompletedProcess)


@pytest.mark.parametrize(
    "bad_rel",
    ["", "   ", ".", "./", "..", "../escape", "sub/../../escape", "/etc/passwd"],
)
def test_backup_conflicts_rejects_invalid_and_traversal_paths(tmp_path: Path, bad_rel: str) -> None:
    paths = _make_fake_repo(tmp_path)
    plan = AdoptPlan(conflicts=[bad_rel])
    with pytest.raises(ValueError):
        _backup_conflicts(paths, plan)


def test_backup_conflicts_rejects_symlinked_parent_escaping_home(tmp_path: Path) -> None:
    paths = _make_fake_repo(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("do-not-read\n", encoding="utf-8")
    (paths.home_dir / "escape").symlink_to(outside)

    plan = AdoptPlan(conflicts=["escape/secret.txt"])
    with pytest.raises(ValueError, match="escapes"):
        _backup_conflicts(paths, plan)


@pytest.mark.parametrize(
    "bad_rel",
    ["", ".", "..", "../outside.txt", "a/../../outside.txt", "/tmp/evil.txt"],
)
def test_clean_restore_rejects_traversal_manifest_entries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    bad_rel: str,
) -> None:
    paths = _make_fake_repo(tmp_path)
    outside_victim = tmp_path / "outside.txt"
    outside_victim.write_text("original\n", encoding="utf-8")

    backup_dir = paths.backup_dir / "groundhog-adopt-20260101-000000"
    (backup_dir / "files").mkdir(parents=True)
    (backup_dir / "manifest.json").write_text(
        json.dumps({"files": [{"rel": bad_rel, "kind": "file"}]}),
        encoding="utf-8",
    )

    unlink_called = False

    def fake_unlink(_paths: GroundhogPaths) -> int:
        nonlocal unlink_called
        unlink_called = True
        return 0

    monkeypatch.setattr("groundhog.adopt.cmd_unlink", fake_unlink)

    assert cmd_clean(paths, restore=str(backup_dir), dry_run=True) == 1
    assert cmd_clean(paths, restore=str(backup_dir), dry_run=False) == 1
    assert "Invalid backup manifest" in capsys.readouterr().err
    assert unlink_called is False
    assert outside_victim.read_text(encoding="utf-8") == "original\n"


def test_clean_restore_rejects_symlink_escape_in_home_and_backup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    paths = _make_fake_repo(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    outside_file = outside / "target.txt"
    outside_file.write_text("keep-me\n", encoding="utf-8")

    # 1. Symlinked parent in home_dir escaping home_dir
    (paths.home_dir / "linkdir").symlink_to(outside)
    backup_dir = paths.backup_dir / "groundhog-adopt-20260101-000001"
    (backup_dir / "files" / "linkdir").mkdir(parents=True)
    (backup_dir / "files" / "linkdir" / "target.txt").write_text("overwrite\n", encoding="utf-8")
    (backup_dir / "manifest.json").write_text(
        json.dumps({"files": [{"rel": "linkdir/target.txt", "kind": "file"}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr("groundhog.adopt.cmd_unlink", lambda _: 0)

    assert cmd_clean(paths, restore=str(backup_dir), dry_run=False) == 1
    assert "escapes" in capsys.readouterr().err
    assert outside_file.read_text(encoding="utf-8") == "keep-me\n"

    # 2. Symlinked parent in backup_dir/files escaping backup_dir/files
    backup_dir2 = paths.backup_dir / "groundhog-adopt-20260101-000002"
    (backup_dir2 / "files").mkdir(parents=True)
    (backup_dir2 / "files" / "bklink").symlink_to(outside)
    (backup_dir2 / "manifest.json").write_text(
        json.dumps({"files": [{"rel": "bklink/target.txt", "kind": "file"}]}),
        encoding="utf-8",
    )
    assert cmd_clean(paths, restore=str(backup_dir2), dry_run=False) == 1
    assert "escapes" in capsys.readouterr().err
    assert not (paths.home_dir / "bklink" / "target.txt").exists()


def test_apply_adopt_files_skips_dangling_symlinks_and_quotes_dock_apps(tmp_path: Path) -> None:
    paths = _make_fake_repo(tmp_path)
    (paths.home_dir / ".ssh").mkdir()
    (paths.home_dir / ".ssh" / "config").write_text("Host box\n", encoding="utf-8")
    (paths.home_dir / ".zshrc").write_text("# clean zshrc\n", encoding="utf-8")

    # Plant dangling symlinks at all three *.local destinations
    dangling_targets = [
        tmp_path / "dangling-gitconfig",
        tmp_path / "dangling-ssh",
        tmp_path / "dangling-zshrc",
    ]
    (paths.home_dir / ".gitconfig.local").symlink_to(dangling_targets[0])
    (paths.home_dir / ".ssh" / "config.local").symlink_to(dangling_targets[1])
    (paths.home_dir / ".zshrc.local").symlink_to(dangling_targets[2])

    tricky_app = '/Applications/Weird: "App" #1\nInjected.app'
    plan = AdoptPlan(
        dock_apps=["/Applications/Ghostty.app", tricky_app],
        git_identity={"user.signingkey": "~/.ssh/id_sign.pub"},
        ssh_config_present=True,
        zshrc_present=True,
    )

    written = _apply_adopt_files(paths, plan, quiet=True)
    for target in dangling_targets:
        assert not target.exists(), f"must not write through dangling symlink to {target}"
    assert not any(".local" in item for item in written)

    cfg_text = (paths.custom_dir / "config.yml").read_text(encoding="utf-8")
    assert '  - "/Applications/Ghostty.app"\n' in cfg_text
    assert f"  - {json.dumps(tricky_app)}\n" in cfg_text


def test_managed_bin_names_includes_agency_kb_and_clean_removes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "agency-kb" in MANAGED_BIN_NAMES
    paths = _make_fake_repo(tmp_path)
    paths.local_bin_dir.mkdir(parents=True)
    kb_bin = paths.local_bin_dir / "agency-kb"
    kb_bin.write_text("#!/usr/bin/env bash\n# Managed by Groundhog\n", encoding="utf-8")
    monkeypatch.setattr("groundhog.adopt.cmd_unlink", lambda _: 0)

    assert cmd_clean(paths, dry_run=False) == 0
    assert not kb_bin.exists()


def test_managed_bin_names_includes_agency_gtq_and_clean_removes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "agency-gtq" in MANAGED_BIN_NAMES
    paths = _make_fake_repo(tmp_path)
    paths.local_bin_dir.mkdir(parents=True)
    gtq_bin = paths.local_bin_dir / "agency-gtq"
    gtq_bin.write_text("#!/usr/bin/env bash\n# Managed by Groundhog\n", encoding="utf-8")
    monkeypatch.setattr("groundhog.adopt.cmd_unlink", lambda _: 0)

    assert cmd_clean(paths, dry_run=False) == 0
    assert not gtq_bin.exists()


@pytest.mark.parametrize("bin_name", ["agency-ops", "agency-board"])
def test_managed_bin_names_includes_agency_ops_and_board_and_clean_removes_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bin_name: str
) -> None:
    assert bin_name in MANAGED_BIN_NAMES
    paths = _make_fake_repo(tmp_path)
    paths.local_bin_dir.mkdir(parents=True)
    shim_bin = paths.local_bin_dir / bin_name
    shim_bin.write_text("#!/usr/bin/env bash\n# Managed by Groundhog\n", encoding="utf-8")
    monkeypatch.setattr("groundhog.adopt.cmd_unlink", lambda _: 0)

    assert cmd_clean(paths, dry_run=False) == 0
    assert not shim_bin.exists()


def test_managed_bin_names_includes_mobile_tmux_and_clean_removes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "mobile-tmux" in MANAGED_BIN_NAMES
    paths = _make_fake_repo(tmp_path)
    paths.local_bin_dir.mkdir(parents=True)
    mobile_bin = paths.local_bin_dir / "mobile-tmux"
    mobile_bin.write_text("#!/bin/zsh\n# Managed by Groundhog\n", encoding="utf-8")
    monkeypatch.setattr("groundhog.adopt.cmd_unlink", lambda _: 0)

    assert cmd_clean(paths, dry_run=False) == 0
    assert not mobile_bin.exists()
