#!/usr/bin/env python3
"""Prove a repository on Windows, from WSL: python3 tools/prove.py <repository folder>

Builds the committed work in WSL, then Windows' own Python runs the tests against
those same programs where they are, on WSL's disk, as one call from WSL. A test
that needs Windows' file system makes its folder with tempfile, which on Windows
is a Windows disk.
"""
import argparse
import errno
import os
import signal
import subprocess
import sys
from pathlib import Path

SDK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SDK / "tools"))
import app_build


def git(folder, *arguments):
    done = subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True, timeout=300)
    if done.returncode:
        raise SystemExit(f"error: git {arguments[0]} in {folder}: {done.stderr.strip()}")
    return done.stdout.strip()


def committed(folder):
    if git(folder, "status", "--porcelain"):
        raise SystemExit(f"error: {folder} has uncommitted changes, and a proof is of a commit")
    return git(folder, "rev-parse", "--short", "HEAD")


def there(path):
    """The Windows spelling of a path."""
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, text=True, check=True, timeout=30).stdout.strip()


def _descendants_linux(root_pid):
    """Return all descendant PIDs of root_pid (across setsid/process-group boundaries) via /proc."""
    children = {}
    try:
        entries = os.listdir("/proc")
    except OSError:
        return []
    for name in entries:
        if not name.isdigit():
            continue
        pid = int(name)
        try:
            stat_text = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="ignore")
            rparen = stat_text.rfind(")")
            if rparen == -1:
                continue
            ppid = int(stat_text[rparen + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(ppid, []).append(pid)
    found = []
    stack = list(children.get(root_pid, ()))
    seen = set()
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        found.append(pid)
        stack.extend(children.get(pid, ()))
    return found


def _kill_tree_linux(root_pid):
    """Stop and kill root_pid and every descendant, including grandchildren in separate sessions."""
    pids = set()
    pgids = set()
    # Freeze the tree before killing so children are not reparented to init mid-walk.
    for _ in range(3):
        current = {root_pid, *_descendants_linux(root_pid)}
        for pid in current:
            try:
                pgids.add(os.getpgid(pid))
            except OSError as exc:
                if exc.errno != errno.ESRCH:
                    raise
            try:
                os.kill(pid, signal.SIGSTOP)
            except OSError as exc:
                if exc.errno != errno.ESRCH:
                    raise
        if current <= pids:
            break
        pids |= current
    for pgid in pgids:
        try:
            os.killpg(pgid, signal.SIGKILL)
        except OSError as exc:
            if exc.errno != errno.ESRCH:
                raise
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError as exc:
            if exc.errno != errno.ESRCH:
                raise


def _run_tree(cmd, *, timeout, cwd=None, env=None, stdin=None, check=False):
    """Run cmd in its own process group and kill the whole descendant tree on timeout or interruption."""
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=stdin, start_new_session=True)
    try:
        rc = proc.wait(timeout=timeout)
    except BaseException:
        # First send SIGTERM so nested helpers (such as _run_kill_tree) can tear down
        # their own child process groups without needing /proc or extra file descriptors.
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError as exc:
            if exc.errno != errno.ESRCH:
                raise
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        _kill_tree_linux(proc.pid)
        proc.wait(timeout=10)
        raise
    if check and rc != 0:
        raise subprocess.CalledProcessError(rc, cmd)
    return rc


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder.resolve()
    commit = committed(folder)
    builder = [str(SDK / "tools/build.py")] if folder == SDK else [str(SDK / "tools/app_build.py"), str(folder)]
    _run_tree([sys.executable, *builder, "--no-test"], check=True, timeout=1800)
    if folder == SDK:  # what needs the pinned compiler or Linux TSan runs where it is
        _run_tree([sys.executable, "-m", "unittest",
                   "tests.test_ui.Portable", "tests.test_parts.PortableParts",
                   "tests.test_parts.CxxThreading.test_cxx_threading_tsan",
                   "tests.test_seed.TestBuildPathToolchain"],
                  cwd=SDK, check=True, timeout=600)
    sdk = SDK if folder == SDK else app_build.sdk_at(app_build.pinned(folder))  # what the program was built with
    env = {**os.environ, "IMPOSSIBLE_BUILD": there(folder / "build/linux"), "IMPOSSIBLE_SDK_DIR": there(sdk),
           "PYTHONDONTWRITEBYTECODE": "1", "WSLENV": "IMPOSSIBLE_BUILD:IMPOSSIBLE_SDK_DIR:PYTHONDONTWRITEBYTECODE"}
    rc = _run_tree(["python.exe", "-B", "-m", "unittest", "discover", "-s", there(folder / "tests"), "-v"],
                   cwd="/mnt/c/Windows/Temp", env=env, timeout=3600, stdin=subprocess.DEVNULL)
    if committed(folder) != commit:
        raise SystemExit("error: the repository moved on during the proof")
    print(f"{'proved' if rc == 0 else 'NOT proved'} on Windows: {folder.name} {commit}")
    return rc


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
