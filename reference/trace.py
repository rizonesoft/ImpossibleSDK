#!/usr/bin/env python3
"""Runs the packed Reference.exe in the test machine and keeps what a real control did after each input: trace.py <folder> <kind> <part>
(tools/winvm/live.py --scroll-trace, --bar-trace, --calendar-trace, --text-trace, --edit-trace, --number-trace, --nav-trace and --reader-trace)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 240  # s: the guest turns itself off some seconds later


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    job = subprocess.Popen([ROOT.parent / "exe/Reference.exe", out, f"--{sys.argv[2]}-trace", sys.argv[3]], env={**os.environ, "IMPOSSIBLE_DISPLAY": "vm"})
    try:
        code = job.wait(LIMIT)
    except subprocess.TimeoutExpired:
        subprocess.run([shutil.which("taskkill"), "/T", "/F", "/PID", str(job.pid)], capture_output=True)
        print(f"the trace took longer than {LIMIT} s")
        return 1
    error = out / "error.txt"
    if error.is_file():
        print(error.read_text(encoding="utf-8")[-4000:])
    return code


if __name__ == "__main__":
    sys.exit(main())
