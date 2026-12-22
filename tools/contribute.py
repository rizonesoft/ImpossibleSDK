#!/usr/bin/env python3
"""Add to Impossible SDK from a program's run, while other runs work on it too.

    python3 ../SDK/tools/contribute.py start            prints a folder
    python3 ../SDK/tools/contribute.py finish <folder>  from the program's folder

`start` gives a folder of your own with the SDK's newest main: make, commit and
have Codex review the change there, and never in the SDK's own folder, where its
run may be working. `finish` brings it onto the newest main and pushes that very
commit to a branch of its own, `contribute/...`, where GitHub's Build runs the
whole suite, split over its machines. Any number wait for theirs side by side. The
first job that fails ends the wait and is told here. When all is green, one at a time
goes to main; if other code reached main meanwhile, both are built together first and
the quick test modules that either touches run (main's own Build runs all of them
again). Then the program in this folder is pinned to the commit and the folder is
removed. What does not pass or does not fit is not pushed to main. A finish that was
stopped goes on where it was when it is run again.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SDK = Path(os.environ.get("IMPOSSIBLE_SDK_REPO", Path(__file__).resolve().parents[1]))
WORK = Path(os.environ.get("IMPOSSIBLE_TOOLS", Path.home() / ".cache/impossible-sdk")) / "work"


STARTED = "refs/worktree/started"  # git keeps it for this one folder
PROOF_LIMIT = 6 * 60 * 60  # seconds: a Build takes about an hour and a half, after its wait for machines
CHECK_LIMIT = 30 * 60  # seconds, with everybody else waiting
QUICK = 60  # seconds of a test module on a GitHub machine: a longer one is left to main's Build


def git(folder, *arguments):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    done = subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True, timeout=600, env=clean)
    if done.returncode:
        raise SystemExit(f"contribute: git {arguments[0]}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


def common(folder):
    return Path(folder, git(folder, "rev-parse", "--git-common-dir")).resolve()


def start():
    git(SDK, "fetch", "-q", "origin", "main")
    WORK.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=WORK, prefix="sdk-"))
    git(SDK, "worktree", "add", "-q", "--detach", str(folder), "origin/main")
    git(folder, "update-ref", STARTED, "HEAD")
    print(folder)


def github(path, *options):
    done = subprocess.run(["gh", "api", *options, "repos/{owner}/{repo}/actions/" + path], cwd=SDK, capture_output=True, check=True, timeout=120)
    return done.stdout.decode("utf-8", "replace")


def told(job):
    """The lines of a failed job's log that say what failed."""
    try:
        log = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", github(f"jobs/{job['id']}/logs", "--allow-escape-sequences"))
    except (OSError, subprocess.SubprocessError):
        return []
    lines = [line.split("Z ", 1)[-1].rstrip() for line in log.splitlines()]
    return [line for line in lines if line.startswith(("FAIL: ", "ERROR: ", "##[error]"))][:20]


def proven(commit, branch, every=60):
    """Wait until every GitHub run of this commit is green. The first job that fails ends it."""
    deadline, shown = time.monotonic() + PROOF_LIMIT, False
    while True:
        try:
            runs = json.loads(github(f"runs?event=push&branch={branch}&head_sha={commit}"))["workflow_runs"]
            jobs = {run["id"]: json.loads(github(f"runs/{run['id']}/jobs?per_page=100"))["jobs"] for run in runs}
        except (OSError, subprocess.SubprocessError, ValueError):
            runs, jobs = [], {}  # GitHub did not answer: look again
        for run in runs:
            failed = [job for job in jobs[run["id"]] if job["status"] == "completed" and job["conclusion"] not in ("success", "skipped")]
            if failed or run["status"] == "completed" and run["conclusion"] != "success":
                said = [f"  {job['name']}: {job['conclusion']}" + "".join(f"\n    {line}" for line in told(job)) for job in failed]
                raise SystemExit("\n".join([f"contribute: {run['name']} failed, and nothing was pushed to main: {run['html_url']}", *said,
                                            "A fix is a new commit in the folder. If GitHub itself was at fault: gh run rerun "
                                            f"{run['id']} --failed, once the run is over. Then run finish again."]))
        build = next((run for run in runs if run["name"] == "Build"), None)
        if build and not shown:
            print(f"contribute: GitHub proves {commit[:12]}: {build['html_url']}", flush=True)
            shown = True
        if build and all(run["status"] == "completed" for run in runs):
            return
        if time.monotonic() > deadline:
            raise SystemExit(f"contribute: GitHub has no result for {commit[:12]} yet: run finish again to go on waiting")
        time.sleep(every)


def checked(folder, modules):
    """Build a commit and run some of its test modules."""
    import prove
    prove._run_tree([sys.executable, "tools/build.py", *(["--modules", *modules] if modules else ["--no-test"])], cwd=folder, check=True, timeout=CHECK_LIMIT)


def touched(folder, tip, main):
    """The quick test modules that name a file which either side changed since they parted, or None if main has only new records."""
    import build
    base = git(folder, "merge-base", tip, main)
    ours, theirs = (git(folder, "diff", "--name-only", "--no-renames", base, side).splitlines() for side in (tip, main))
    if all(name.startswith(("todo/", "docs/reviews/")) for name in theirs):
        return None
    names = {Path(name).name for name in ours + theirs}
    quick = [p for p in sorted(Path(folder, "tests").glob("test_*.py")) if build._MODULE_WEIGHTS.get(p.stem, build._DEFAULT_MODULE_WEIGHT) <= QUICK]
    return [p.stem for p in quick if p.name in names or any(name in p.read_text(encoding="utf-8") for name in names)]


def land(folder, commit, check):
    """Put a proven commit on main, together with what reached main meanwhile, and return what main then holds."""
    proved = commit
    for _ in range(5):
        git(SDK, "fetch", "-q", "origin", "main")
        main = git(SDK, "rev-parse", "origin/main")
        if git(folder, "merge-base", commit, main) != main:
            modules = touched(folder, proved, main)
            git(folder, "rebase", "-q", main)
            commit = git(folder, "rev-parse", "HEAD")
            if modules is not None:
                with tempfile.TemporaryDirectory(dir=WORK, prefix="test-") as temp:
                    tested = Path(temp, "sdk")
                    git(SDK, "worktree", "add", "-q", "--detach", str(tested), commit)  # the commit, and nothing that lies beside it
                    try:
                        check(tested, modules)
                    finally:
                        git(SDK, "worktree", "remove", "--force", str(tested))
        try:
            git(folder, "push", "-q", "origin", f"{commit}:refs/heads/main")
            return commit
        except SystemExit:
            git(SDK, "fetch", "-q", "origin", "main")
            if git(SDK, "rev-parse", "origin/main") == main:
                raise  # it was not a newer main that refused it
    raise SystemExit("contribute: main moves faster than the check: run finish again")


def branches(folder):
    return [line.split("refs/heads/", 1)[1] for line in git(folder, "ls-remote", "origin", f"refs/heads/contribute/{folder.name}/*").splitlines()]


def finish(folder, program, prove=proven, check=checked):
    import fcntl  # only where this runs, so that --help answers on Windows too
    pin = program / "sdk.json"
    if not pin.is_file():
        raise SystemExit(f"contribute: {program} is not a program's folder (it has no sdk.json)")
    own = folder.parent == WORK.resolve() and (folder / ".git").is_file()
    if not own or common(folder) != common(SDK):
        raise SystemExit(f"contribute: {folder} is not a folder that start made")
    if git(folder, "status", "--porcelain"):
        raise SystemExit(f"contribute: {folder} has changes that are not committed")
    git(SDK, "fetch", "-q", "origin", "main")
    begun, commit = git(folder, "rev-parse", STARTED), git(folder, "rev-parse", "HEAD")
    if commit == begun:
        raise SystemExit("contribute: there is nothing to add")
    if git(folder, "rev-list", "origin/main..HEAD"):  # otherwise an earlier finish pushed it and stopped before the pin
        if git(folder, "rev-list", "--merges", "origin/main..HEAD"):
            raise SystemExit("contribute: a merge can hold changes of its own that a rebase loses: make it plain commits")
        branch = f"contribute/{folder.name}/{commit[:12]}"
        if branch not in branches(folder):  # otherwise an earlier finish waited for this one
            git(folder, "rebase", "-q", "origin/main")
            commit = git(folder, "rev-parse", "HEAD")
            branch = f"contribute/{folder.name}/{commit[:12]}"
            git(folder, "push", "-q", "origin", f"{commit}:refs/heads/{branch}")
        prove(commit, branch)
        if git(folder, "rev-parse", "HEAD") != commit or git(folder, "status", "--porcelain"):
            raise SystemExit(f"contribute: {folder} has a newer commit or change than {commit[:12]}, which was proven: nothing was pushed to main")
        with open(common(SDK) / "contribute.lock", "w") as lock:  # one for this SDK, whoever asks
            fcntl.flock(lock, fcntl.LOCK_EX)
            commit = land(folder, commit, check)
    git(SDK, "fetch", "-q", "origin", "main")
    wanted = json.loads(pin.read_text(encoding="utf-8"))
    wanted["commit"] = commit
    pin.write_text(json.dumps(wanted, indent=2) + "\n", encoding="utf-8")
    if git(folder, "rev-parse", "HEAD") != commit:
        raise SystemExit(f"contribute: {commit[:12]} is pushed and pinned, and {folder} has a newer commit: run finish again")
    for branch in branches(folder):
        git(SDK, "push", "-q", "origin", "--delete", f"refs/heads/{branch}")
    git(SDK, "worktree", "remove", str(folder))
    print(f"Impossible SDK {commit[:12]} is pushed and {program.name} is pinned to it")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("start", "finish"))
    parser.add_argument("folder", nargs="?", type=Path)
    args = parser.parse_args()
    if (args.step == "finish") != (args.folder is not None):
        parser.error("finish takes the folder, start takes none")
    if args.step == "start":
        start()
    else:
        finish(args.folder.resolve(), Path.cwd())


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"contribute: together with the newest main the build or a test failed ({error.returncode}); nothing was pushed to main")
    except subprocess.TimeoutExpired as error:
        raise SystemExit(f"contribute: the check with the newest main took over {error.timeout:.0f} s and was stopped; nothing was pushed to main")
