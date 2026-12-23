"""The computer's shared queue (bosun): heavy work takes a place in it, and starts two workers there. Where there is no
queue, on a hosted runner or another person's computer, work starts at once with every processor."""
import os
import shutil
import signal
import subprocess
import sys


def _queue():
    return None if os.environ.get("GITHUB_ACTIONS") == "true" else shutil.which("bosun")


def count(most=61):
    """How many workers to start. At most 61, which is what Windows can wait on at once."""
    processors = os.cpu_count() or 1
    shared = os.environ.get("BOSUN_SLOT") or _queue()
    return max(1, min(most, 2 if shared else processors, processors))


def take_a_place():
    """Start this command again through the queue, unless it runs in a place already or there is no queue."""
    bosun = None if os.environ.get("BOSUN_SLOT") else _queue()
    if not bosun:
        return
    command = [bosun, "run", "--", sys.executable, *sys.orig_argv[1:]]
    sys.stdout.flush()
    if os.name == "nt":  # exec there returns to the caller before the work is done
        raise SystemExit(subprocess.run(command).returncode)
    os.execv(bosun, command)


def end(process, patience=10):
    """Stop a command that leads a process group of its own, and everything it started. Asked first, because a command that waits in
    the queue has its request in another session, which only the command itself takes back."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        for how in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(process.pid, how)
            except ProcessLookupError:
                break
            if how == signal.SIGTERM:
                try:
                    process.wait(timeout=patience)
                except subprocess.TimeoutExpired:
                    pass
    process.wait(timeout=patience)
