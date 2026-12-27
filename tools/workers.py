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


def has_a_queue():
    return bool(_queue())


def is_in_a_place():
    return bool(os.environ.get("BOSUN_SLOT"))


def in_a_place(command):
    """The command that runs this one in a place of its own, or the command itself where there is no queue or this is a place already."""
    return list(command) if is_in_a_place() or not has_a_queue() else [_queue(), "run", "--", *command]


def take_a_place():
    """Start this command again through the queue, unless it runs in a place already or there is no queue."""
    bosun = None if is_in_a_place() else _queue()
    if not bosun:
        return
    command = [bosun, "run", "--", sys.executable, *sys.orig_argv[1:]]
    sys.stdout.flush()
    if os.name == "nt":  # exec there returns to the caller before the work is done
        raise SystemExit(subprocess.run(command).returncode)
    os.execv(bosun, command)


def limited(command, seconds):
    """A command that takes a place for itself, and its limit in seconds, as (command, timeout) for whoever starts it. The limit
    is against a hang, so it counts from the moment the place is there: a wait of an hour in a full queue is no hang."""
    waits = any(os.path.basename(str(part)) == "app_build.py" for part in command[1:2]) and "--only-limits" not in command
    if not waits or os.environ.get("BOSUN_SLOT") or not _queue():
        return command, seconds
    return [sys.executable, os.path.abspath(__file__), str(seconds), *map(str, command)], None


def _within(seconds, command):
    """Take a place, run the command there, and end it with everything it started when its time is over (124) or this is ended."""
    take_a_place()

    def stop(*_):
        raise SystemExit(143)
    signal.signal(signal.SIGTERM, stop)
    process = subprocess.Popen(command, start_new_session=os.name != "nt")
    try:
        return process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        print(f"ended after {seconds:g} seconds in its place of the queue: {' '.join(command)}", file=sys.stderr)
        return 124
    finally:
        if process.poll() is None:
            end(process, patience=5)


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


if __name__ == "__main__":  # what limited() starts
    raise SystemExit(_within(float(sys.argv[1]), sys.argv[2:]))
