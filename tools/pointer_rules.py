#!/usr/bin/env python3
"""Refuse tests that make Windows move the real pointer of the person at the computer.

    python tools/pointer_rules.py <repository>

A private desktop hides windows, but a window there that starts Windows' own move or size loop (WM_SYSCOMMAND with SC_MOVE
or SC_SIZE) still takes the one real pointer of the computer to itself. Such a line in tests/ is refused, unless it only
runs where nobody works and says so on its line or the line above:

    # real pointer: hosted      a hosted runner
    # real pointer: guest       the test machine

The mark is a promise to the reader. A marked line that runs on a private desktop is still ended there, as is Move chosen
with the keyboard in the system menu, which no text shows: tools/private_desktop.py sees the loop itself.
"""
import re
import sys
from pathlib import Path

NAMES = re.compile(r"\bSC_(?:MOVE|SIZE)\b")
NUMBERS = re.compile(r"\b(?:0x[fF]0[01][0-9a-fA-F]|614(?:4\d|5\d))\b")  # SC_SIZE and SC_MOVE with their low four bits
SYSCOMMAND = re.compile(r"\bWM_SYSCOMMAND\b|\b0x0*112\b|GetSystemMenu|GetMenuString")  # else 0xF000 is any number
MARK = re.compile(r"real pointer: (?:hosted|guest)\b")
KINDS = {".py", ".c", ".h", ".cc", ".cpp", ".cxx", ".ps1", ".cs"}


def faults(text):
    """Line numbers of a test file that start the move or size loop without a mark."""
    lines = text.splitlines()
    commands = SYSCOMMAND.search(text)
    return [n for n, line in enumerate(lines, 1)
            if (NAMES.search(line) or (commands and NUMBERS.search(line)))
            and not MARK.search(line) and not (n > 1 and MARK.search(lines[n - 2]))]


def check(folder):
    """One line for each fault in the tests of a repository."""
    folder = Path(folder)
    found = []
    for path in sorted((folder / "tests").rglob("*")):
        if path.suffix in KINDS and path.is_file():
            for line in faults(path.read_text(encoding="utf-8", errors="replace")):
                found.append(f"{path.relative_to(folder).as_posix()}:{line}: starts Windows' move or size loop, which moves the real pointer "
                             "of this computer; run it on a hosted runner or in the test machine and mark the line (tools/pointer_rules.py)")
    return found


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    found = check(sys.argv[1])
    print("\n".join(found) or "pointer rules: OK")
    return bool(found)


if __name__ == "__main__":
    raise SystemExit(main())
