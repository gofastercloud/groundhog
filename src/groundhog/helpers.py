"""Unit-tested helper utilities extracted from inline tmux/Ansible Python scripts."""

from __future__ import annotations

import re
import subprocess

# Matches oh-my-posh's U+F105 prompt closer or a standard POSIX user@host prompt.
PROMPT_RE = re.compile(chr(0xF105) + r"([ \t]|$)|^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+:.*[%#$]([ \t]|$)")


def extract_last_command_output(lines: list[str]) -> str:
    """Return the output block between the second-to-last and last shell prompt."""
    idxs = [idx for idx, line in enumerate(lines) if PROMPT_RE.search(line)]
    if len(idxs) < 2:
        return ""
    start = idxs[-2] + 1
    end = idxs[-1]
    if start >= end:
        return ""
    return "\n".join(lines[start:end]).rstrip()


def tmux_copy_last(pane_id: str) -> int:
    """Capture the active tmux pane's last command output and copy it to pbcopy."""
    captured = subprocess.check_output(
        ["tmux", "capture-pane", "-t", pane_id, "-p", "-J", "-S", "-"],
        text=True,
    )
    output = extract_last_command_output(captured.splitlines())
    subprocess.run(["pbcopy"], input=output, text=True, check=True)
    line_count = len(output.splitlines()) if output else 0
    subprocess.run(
        ["tmux", "display-message", f"Copied {line_count} line(s) from last command"],
        check=False,
    )
    return 0
