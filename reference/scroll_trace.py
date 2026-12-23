#!/usr/bin/env python3
"""Runs the packed Reference.exe in the test machine and keeps where a ScrollView stood after each input (tools/winvm/live.py --scroll-trace)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    job = subprocess.Popen([ROOT.parent / "exe/Reference.exe", out, "--scroll-trace"], env={**os.environ, "IMPOSSIBLE_DISPLAY": "vm"})
    try:
        code = job.wait(300)
    except subprocess.TimeoutExpired:
        subprocess.run([shutil.which("taskkill"), "/T", "/F", "/PID", str(job.pid)], capture_output=True)
        print("the trace took longer than 300 s")
        return 1
    error = out / "error.txt"
    if error.is_file():
        print(error.read_text(encoding="utf-8")[-4000:])
    return code


if __name__ == "__main__":
    sys.exit(main())
