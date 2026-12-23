#!/usr/bin/env python3
"""Add to Impossible SDK from a program's run, while other runs work on it too.

    python3 ../SDK/tools/contribute.py start            prints a folder
    python3 ../SDK/tools/contribute.py finish <folder>  from the program's folder

`start` gives a folder of your own with the SDK's newest main: make, commit and
have Codex review the change there, and never in the SDK's own folder, where its
run may be working. `finish` merges it into the newest main, so that each commit stays
the one that its review saw, builds it, makes the generated plan and the generated parts
of README.md again and runs the checks that take a moment, so that nothing waits an hour
on GitHub to be told of those. It pushes that very
commit to a branch of its own, `contribute/...`, where GitHub's Build runs the
whole suite, split over its machines. Any number wait for theirs side by side. The
first job that fails ends the wait and is told here. No test runs on this machine,
which other runs share. When all is green it goes to main. If other code reached
main meanwhile that has to do with it (a file that both changed, or one that names
a file the other changed), GitHub proves the two together first. Other code only
means that both are built together here and README.md's parts are made again. Only
the push itself is one at a time, so a slow machine holds nobody up. Then the
program in this folder is pinned to the commit and the folder is
removed. What does not pass or does not fit is not pushed to main. A finish that was
stopped goes on where it was when it is run again.

Run finish without `bosun run`: it waits an hour or more for GitHub, and in the queue it would hold a
place all that time. The one build it does here takes a place by itself.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SDK = Path(os.environ.get("IMPOSSIBLE_SDK_REPO", Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parents[1] / "scripts"))
WORK = Path(os.environ.get("IMPOSSIBLE_TOOLS", Path.home() / ".cache/impossible-sdk")) / "work"


# Git keeps these for each folder of its own. The last two end in the head they belong to: that head with a newer main,
# which GitHub proves, and what went to main for it.
STARTED, PROVED, LANDED = (f"refs/worktree/{name}" for name in ("started", "proved", "landed"))
PROGRAM = "contribute-program"  # beside them: the folder that start was run from
RUNS = {"Build", "pre-commit commits"}  # GitHub runs both for every commit
PROOF_LIMIT = 6 * 60 * 60  # seconds: a Build takes about an hour and a half, after its wait for machines
STEP_LIMIT = 6 * 60 * 60  # seconds: it ends a step that hangs. A build takes 20 minutes here on a busy day, and nobody waits for it


def clean():
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(folder, *arguments, config=()):
    done = subprocess.run(["git", "-C", str(folder), *(f for value in config for f in ("-c", value)), *arguments], capture_output=True, text=True, timeout=600, env=clean())
    if done.returncode:
        raise SystemExit(f"contribute: git {arguments[0]}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip("\n")


def common(folder):
    return Path(folder, git(folder, "rev-parse", "--git-common-dir")).resolve()


def inside(folder, name):
    """A path that git keeps for this one folder."""
    return Path(folder, git(folder, "rev-parse", "--git-path", name))


def start():
    git(SDK, "fetch", "-q", "origin", "main")
    WORK.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=WORK, prefix="sdk-"))
    git(SDK, "worktree", "add", "-q", "--detach", str(folder), "origin/main")
    git(folder, "update-ref", STARTED, "HEAD")
    if Path("sdk.json").is_file():
        inside(folder, PROGRAM).write_text(str(Path.cwd()), encoding="utf-8")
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
    """Wait until GitHub has proven this commit: every run of it green, the whole Build among them. The first job that fails ends it."""
    import build_scope
    deadline, shown = time.monotonic() + PROOF_LIMIT, False
    while True:
        try:
            runs = json.loads(github(f"runs?event=push&branch={branch}&head_sha={commit}&per_page=100"))["workflow_runs"]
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
        named = {run["name"]: run for run in runs}
        if "Build" in named and not shown:
            print(f"contribute: GitHub proves {commit[:12]}: {named['Build']['html_url']}", flush=True)
            shown = True
        if RUNS <= set(named) and all(run["status"] == "completed" for run in runs):
            lacks = build_scope.missing(jobs[named["Build"]["id"]])
            lacks += [name for name in sorted(RUNS) if not any(job["conclusion"] == "success" for job in jobs[named[name]["id"]])]
            if lacks:
                raise SystemExit(f"contribute: GitHub did not run {', '.join(lacks)} for {commit[:12]}, and nothing was pushed to main: {named['Build']['html_url']}")
            return
        if time.monotonic() > deadline:
            raise SystemExit(f"contribute: GitHub has no result for {commit[:12]} yet: run finish again to go on waiting")
        time.sleep(every)


def stage(folder, *command, cwd=None):
    """One step of a check of this folder and its own build, whatever build the caller works with. It is stopped with all that it
    started when it takes too long."""
    import bootstrap
    import prove
    env = clean()
    env.update(IMPOSSIBLE_BUILD=str(Path(folder, "build", bootstrap.host())), IMPOSSIBLE_SDK_DIR=str(folder))
    prove._run_tree(list(command), cwd=cwd or folder, env=env, check=True, timeout=STEP_LIMIT)


def keep(folder, name, message, merged):
    """Commit a file that was made again, if it changed: as a part of the merge that made it old, or in a commit of its own."""
    if git(folder, "status", "--porcelain", "--", name):
        git(folder, "add", "--", name)
        git(folder, "commit", "-q", *(("--amend", "--no-edit") if merged else ("-m", message)))


def refreshed(folder, main, merged):
    """Build the commit in folder, make the generated parts of README.md again, and run the checks that take a moment.

    The samples' size stands in README.md, so nearly every change of the library changes it: whoever adds one need not know."""
    stage(folder, sys.executable, "tools/build.py", "--no-test")
    stage(folder, sys.executable, "tools/site/build.py", "--sync")
    keep(folder, "README.md", "site: the generated parts of README.md", merged)
    stage(folder, sys.executable, "tools/site/build.py", "--check", "--no-run", "--no-examples")
    stage(folder, "sh", "scripts/hooks/pre-commit", "--commit-range", main, "HEAD")


def parted(ours, theirs):
    """The files that each of the two commits changed since they parted."""
    base = git(SDK, "merge-base", ours, theirs)
    return [[name for name in git(SDK, "diff", "--name-only", "--no-renames", "-z", base, side).split("\0") if name] for side in (ours, theirs)]


def only_records(ours, theirs):
    """Whether theirs has nothing but new records that ours does not depend on. One that changes the plan or the site itself does:
    README.md's table of what works is made from both."""
    mine, new = parted(ours, theirs)
    return not any(name.startswith(("todo/", "site/")) for name in mine) and all(name.startswith(("todo/", "docs/reviews/")) for name in new)


def related(ours, theirs):
    """Whether the two changes have to do with each other: a file that both changed, or a changed file that names one the other changed.
    README.md does not count: every change of the library makes its generated parts again, and the site's check reads all of it with
    the two together. Neither do records."""
    sides = [{name for name in names if name != "README.md" and not name.startswith(("todo/", "docs/reviews/", "docs/phase-runs/"))} for names in parted(ours, theirs)]
    if sides[0] & sides[1]:
        return True
    for side, own, others in ((ours, *sides), (theirs, *reversed(sides))):
        if own and others:
            names = "".join(f"{name}\n" for name in sorted({Path(name).name for name in others}))
            found = subprocess.run(["git", "--literal-pathspecs", "-C", str(SDK), "grep", "-q", "-F", "-f", "-", side, "--", *sorted(own)],
                                   input=names, capture_output=True, text=True, timeout=600, env=clean())
            if found.returncode not in (0, 1):  # stopped by a signal too: that is no answer
                raise SystemExit(f"contribute: git grep: {found.stderr.strip() or found.returncode}")
            if found.returncode == 0:
                return True
    return False


KEPT = "contribute: the commits as their review saw them, on the newest main"


def plan_of(folder):
    """The generated plan, where todo/plan.json has it."""
    said = Path(folder, "todo/plan.json")
    layout = json.loads(said.read_text(encoding="utf-8")).get("layout", {}) if said.is_file() else {}
    return layout.get("plan", "todo/implementation-plan.md")


def placed(head, main, proven=None):
    """The author's head together with main, in a folder of its own: the program's folder stays as it is. Where main has moved it
    is a merge, never a rebase: a stamp and a review name commits by their hash, and each commit was checked as it is. What is
    generated is no conflict, main's stays and is made again. With proven, which GitHub proved with an older main, main has only
    new records since: README.md is that one's, and the plan is main's."""
    if git(SDK, "merge-base", head, main) == head:
        return main
    with tempfile.TemporaryDirectory(dir=WORK, prefix="test-") as temp:
        tested = Path(temp, "sdk")
        git(SDK, "worktree", "add", "-q", "--detach", str(tested), main)
        try:
            plan = plan_of(tested)
            Path(temp, "attributes").write_text(f"/README.md merge=parts\n/{plan} merge=made\n", encoding="utf-8")
            parts = shlex.join([sys.executable, str(Path(__file__).resolve().parent / "readme_merge.py")])
            try:
                git(tested, "merge", "-q", "--ff", "-m", KEPT, head, config=(f"core.attributesFile={temp}/attributes", f"merge.parts.driver={parts} %O %A %B", "merge.made.driver=true"))
            except SystemExit as error:
                raise SystemExit(f"{error}\ncontribute: it does not fit on the newest main. In your folder: git fetch origin, git merge origin/main, solve it, commit it, and run finish again")
            merged = git(tested, "rev-parse", "HEAD") != head
            if git(tested, "rev-parse", "HEAD^{tree}") == git(tested, "rev-parse", f"{main}^{{tree}}"):
                return main  # it is there already, in other commits
            if proven:
                if (tested / "README.md").is_file():
                    git(tested, "checkout", proven, "--", "README.md")
                    keep(tested, "README.md", "site: the generated parts of README.md", merged)
            else:
                if (tested / plan).is_file():
                    stage(tested, sys.executable, "scripts/todo-graph.py", "plan", "--sync")
                    keep(tested, plan, "todo: the plan, made again", merged)
                refreshed(tested, main, merged)
            return git(tested, "rev-parse", "HEAD")
        finally:
            git(SDK, "worktree", "remove", "--force", str(tested))


def land(folder, head, commit):
    """Put a proven commit on main, together with what reached main meanwhile, and return what main then holds; or None if GitHub
    has to prove the two together first."""
    import fcntl  # only where this runs, so that --help answers on Windows too
    result = commit
    for builds in range(6):
        with open(common(SDK) / "contribute.lock", "w") as lock:  # one for this SDK, whoever asks, and only for what takes a moment
            fcntl.flock(lock, fcntl.LOCK_EX)
            git(SDK, "fetch", "-q", "origin", "main")
            main = git(SDK, "rev-parse", "origin/main")
            on_it = git(SDK, "merge-base", result, main) == main
            if on_it or only_records(result, main):
                if not on_it:
                    result = placed(head, main, proven=result)
                if result == main:
                    raise SystemExit("contribute: main holds all of it already")
                git(folder, "update-ref", f"{LANDED}/{head}", result)  # a receipt first: it counts once main holds it
                try:
                    git(SDK, "push", "-q", "origin", f"{result}:refs/heads/main")
                    return result
                except SystemExit:
                    git(SDK, "fetch", "-q", "origin", "main")
                    if git(SDK, "rev-parse", "origin/main") == main:
                        raise  # it was not a newer main that refused it
                    continue
        if related(commit, main):
            return None
        if builds < 5:
            result = placed(head, main)
    raise SystemExit("contribute: main moves faster than this machine builds: run finish again")


def ref(folder, name):
    return git(folder, "for-each-ref", "--format=%(objectname)", name)


def branches(folder):
    return [line.split("refs/heads/", 1)[1] for line in git(folder, "ls-remote", "origin", f"refs/heads/contribute/{folder.name}/*").splitlines()]


def landed(folder, head):
    """What an earlier finish of this very head put on main, if it stopped after that."""
    result = ref(folder, f"{LANDED}/{head}")
    if result and git(SDK, "merge-base", result, "origin/main") == result:
        return result
    return None


def finish(folder, program, prove=proven):
    pin = program / "sdk.json"
    if not pin.is_file():
        raise SystemExit(f"contribute: {program} is not a program's folder (it has no sdk.json)")
    if json.loads(pin.read_text(encoding="utf-8")).get("sdk") != "ImpossibleSDK":
        raise SystemExit(f"contribute: {pin} pins another SDK")
    own = folder.parent == WORK.resolve() and (folder / ".git").is_file()
    if not own or common(folder) != common(SDK) or not ref(folder, STARTED):
        raise SystemExit(f"contribute: {folder} is not a folder that start made")
    of = inside(folder, PROGRAM)
    if of.is_file() and Path(of.read_text(encoding="utf-8")) != program:
        raise SystemExit(f"contribute: {folder} belongs to {of.read_text(encoding='utf-8')}: run finish there")
    if any(inside(folder, name).exists() for name in ("rebase-merge", "rebase-apply", "MERGE_HEAD")):
        raise SystemExit(f"contribute: a rebase or merge in {folder} is not over: end it with --continue or --abort")
    if git(folder, "status", "--porcelain"):
        raise SystemExit(f"contribute: {folder} has changes that are not committed")
    git(SDK, "fetch", "-q", "origin", "main")
    head = git(folder, "rev-parse", "HEAD")
    if head == ref(folder, STARTED):
        raise SystemExit("contribute: there is nothing to add")
    commit = landed(folder, head)
    if not commit:
        tested = ref(folder, f"{PROVED}/{head}")
        branch = tested and f"contribute/{folder.name}/{tested[:12]}"
        again = branch in branches(folder)  # an earlier finish waited for this one
        while not commit:
            if not again:
                main = git(SDK, "rev-parse", "origin/main")
                tested = placed(head, main)
                if tested == main:
                    raise SystemExit("contribute: main holds all of it already")
                branch = f"contribute/{folder.name}/{tested[:12]}"
                git(folder, "update-ref", f"{PROVED}/{head}", tested)
                git(SDK, "push", "-q", "origin", f"{tested}:refs/heads/{branch}")
            prove(tested, branch)
            commit, again = land(folder, head, tested), False
            if not commit:
                print("contribute: code that has to do with this reached main meanwhile: GitHub proves both together", flush=True)
    git(SDK, "fetch", "-q", "origin", "main")
    wanted = json.loads(pin.read_text(encoding="utf-8"))
    wanted["commit"] = commit
    with tempfile.TemporaryDirectory(dir=program, prefix=".pin-") as temp:
        new = Path(temp, "sdk.json")
        new.write_text(json.dumps(wanted, indent=2) + "\n", encoding="utf-8")
        os.replace(new, pin)
    for branch in branches(folder):
        git(SDK, "push", "-q", "origin", "--delete", f"refs/heads/{branch}")
    # last, after all that takes time: git removes a clean folder with whatever was committed in it
    if git(folder, "rev-parse", "HEAD") != head or git(folder, "status", "--porcelain"):
        raise SystemExit(f"contribute: {commit[:12]} is pushed and pinned, and {folder} has newer work: commit it and run finish again")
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
        raise SystemExit(f"contribute: on the newest main this failed ({error.returncode}), and nothing was pushed to main: {' '.join(map(str, error.cmd))}")
    except subprocess.TimeoutExpired as error:
        raise SystemExit(f"contribute: this did not end in {error.timeout / 60:.0f} minutes and was stopped, and nothing was pushed to main: {' '.join(map(str, error.cmd))}")
