"""Tests for gwt .worktreeinclude confinement and vm_test.sh logs."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
VM_TEST = REPO_ROOT / "scripts" / "vm_test.sh"
GIT_NU = (
    REPO_ROOT / "nushell" / "Library" / "Application Support" / "nushell" / "autoload" / "git.nu"
)


def test_vm_test_uses_private_mktemp_dir_for_logs() -> None:
    content = VM_TEST.read_text(encoding="utf-8")
    assert '/tmp/"${VM_NAME}".log' not in content
    assert "mktemp -d" in content
    assert 'chmod 700 "$LOG_DIR"' in content


@pytest.mark.skipif(not shutil.which("nu"), reason="nu not installed")
def test_gwt_add_confines_worktreeinclude_entries(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside_secret = tmp_path / "outside.secret"
    outside_secret.write_text("top-secret\n", encoding="utf-8")

    git_env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }

    subprocess.run(["git", "init", "-b", "main"], cwd=repo, env=git_env, check=True)
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    (repo / ".env.local").write_text("SAFE=1\n", encoding="utf-8")
    (repo / "nested").mkdir()
    (repo / "nested" / "cfg.txt").write_text("NESTED=1\n", encoding="utf-8")
    (repo / "link-to-secret").symlink_to(outside_secret)
    (repo / "link-dir").symlink_to(tmp_path)
    (repo / ".worktreeinclude").write_text(
        "\n".join(
            [
                "# comment line",
                ".env.local",
                "nested/cfg.txt",
                "/etc/hosts",
                "../outside.secret",
                "nested/../../outside.secret",
                "link-to-secret",
                "link-dir/outside.secret",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "README.md"], cwd=repo, env=git_env, check=True)
    subprocess.run(
        ["git", "commit", "--no-gpg-sign", "-m", "init"], cwd=repo, env=git_env, check=True
    )

    nu_script = f'source "{GIT_NU}"; cd "{repo}"; gwt add feat/safe'
    proc = subprocess.run(
        ["nu", "-c", nu_script],
        cwd=repo,
        env=git_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    worktree = tmp_path / "repo-feat-safe"
    assert (worktree / ".env.local").read_text(encoding="utf-8") == "SAFE=1\n"
    assert (worktree / "nested" / "cfg.txt").read_text(encoding="utf-8") == "NESTED=1\n"
    assert not (worktree / "link-to-secret").exists()
    assert not (worktree / "link-to-secret").is_symlink()
    assert not (worktree / "link-dir").exists()
    assert not (worktree / "etc" / "hosts").exists()
    assert "skipping unsafe .worktreeinclude entry: /etc/hosts" in proc.stderr
    assert "skipping unsafe .worktreeinclude entry: ../outside.secret" in proc.stderr
    assert "skipping symlink in .worktreeinclude: link-to-secret" in proc.stderr
    assert "skipping symlink in .worktreeinclude: link-dir/outside.secret" in proc.stderr


@pytest.mark.skipif(not shutil.which("nu"), reason="nu not installed")
def test_gwt_add_blocks_committed_intermediate_symlink_escape(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    git_env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }

    subprocess.run(["git", "init", "-b", "main"], cwd=repo, env=git_env, check=True)
    # Commit a symlink `sym -> outside_dir` so the new worktree checks it out as a symlink.
    (repo / "sym").symlink_to(outside_dir)
    subprocess.run(["git", "add", "sym"], cwd=repo, env=git_env, check=True)
    subprocess.run(
        ["git", "commit", "--no-gpg-sign", "-m", "commit symlink"],
        cwd=repo,
        env=git_env,
        check=True,
    )

    # Replace `sym` locally in the source repo with a real directory containing a nested file.
    (repo / "sym").unlink()
    (repo / "sym" / "sub").mkdir(parents=True)
    (repo / "sym" / "sub" / "pwn.txt").write_text("pwned\n", encoding="utf-8")
    (repo / ".worktreeinclude").write_text("sym/sub/pwn.txt\n", encoding="utf-8")

    nu_script = f'source "{GIT_NU}"; cd "{repo}"; gwt add feat/escape'
    proc = subprocess.run(
        ["nu", "-c", nu_script],
        cwd=repo,
        env=git_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert not (outside_dir / "sub" / "pwn.txt").exists()
    assert not (outside_dir / "sub").exists()
    assert "skipping symlink in .worktreeinclude: sym/sub/pwn.txt" in proc.stderr
