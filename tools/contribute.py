#!/usr/bin/env python3
"""Add to Impossible SDK from a program's run, while other runs work on it too.

    python3 ../SDK/tools/contribute.py start            prints a folder
    python3 ../SDK/tools/contribute.py finish <folder>  from the program's folder
    python3 tools/contribute.py waiting                 who is in line. It ends with 1 when your unpushed commits have to do with
                                                        one, and with 2 when it cannot tell

`start` gives a folder of your own with the SDK's newest main: make, commit and
have Codex review the change there, and never in the SDK's own folder, where its
run may be working. `finish` merges it into the newest main, so that each commit stays
the one that its review saw, builds it, makes the generated plan and the generated parts
of README.md again and runs the checks that take a moment, so that nothing waits an hour
on GitHub to be told of those. It pushes that very
commit to a branch of its own, `contribute/...`, where GitHub's Build runs the
whole suite, split over its machines. Any number wait for theirs side by side. The
first job that fails ends the wait and is told here. No test runs on this machine,
which other runs share. A contribution that has to do with one in line before it stands on
top of that one, so each needs one proof: it goes to main after the other, and is proven
again without it only when the other failed or is gone. When all is green it goes to main. If other code reached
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
import contextlib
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
# what git says of a worktree that another command is just making or removing
HALF_MADE = r"(could not open '|failed to read )\S*worktrees/[^/']+/\w+(' for writing)?: No such file"
PROOF_LIMIT = 6 * 60 * 60  # seconds: a Build takes about an hour and a half, after its wait for machines
PLACE = "contribute-place"  # beside them too: what a finish is proving, on what it stands and since when. The line is all of these
GONE = 10 * 60  # seconds: a finish that was stopped may be started again so long before those on top of it go on without it
STEP_LIMIT = 6 * 60 * 60  # seconds: it ends a step that hangs. A build takes 20 minutes here on a busy day, and nobody waits for it


def clean():
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(folder, *arguments, config=()):
    done = subprocess.run(["git", "-C", str(folder), *(f for value in config for f in ("-c", value)), *arguments], capture_output=True, text=True, timeout=600, env=clean())
    if done.returncode:
        raise SystemExit(f"contribute: git {arguments[0]}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip("\n")


def newest():
    """Bring what this SDK knows of main up to date. Of two finishes that do so in the same moment git refuses one: it looks again."""
    for left in (4, 3, 2, 1, 0):
        try:
            return git(SDK, "fetch", "-q", "origin", "main")
        except SystemExit as error:
            if not left or not re.search(f"incorrect old value|cannot lock ref|{HALF_MADE}", str(error)):
                raise
        time.sleep(0.1)


def common(folder):
    return Path(folder, git(folder, "rev-parse", "--git-common-dir")).resolve()


def inside(folder, name):
    """A path that git keeps for this one folder."""
    return Path(folder, git(folder, "rev-parse", "--git-path", name))


@contextlib.contextmanager
def alone():
    """One at a time for this SDK, whoever asks, and only for what takes a moment."""
    import fcntl  # only where this runs, so that --help answers on Windows too
    with open(common(SDK) / "contribute.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


@contextlib.contextmanager
def running(folder):
    """Held while a finish of this folder runs. The system lets go of it however the finish ends."""
    import fcntl
    with open(inside(folder, PLACE + ".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(f"contribute: another finish of {folder} is running") from None
        yield


def runs_now(place):
    """Whether the finish of this place runs. Its lock says so; one that is there and cannot be opened says nothing."""
    import fcntl
    try:
        with open(f"{place}.lock") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except FileNotFoundError:
        pass
    except OSError as error:
        raise SystemExit(f"contribute: it cannot be told whether the finish of {place} runs: {error}") from None
    return False


def line(whole=False):
    """Every place that a finish has taken, the oldest first: {file, head, commit, on, below, since}. A folder that is removed takes its place
    with it. A place that cannot be read is left out: a finish then has its own proof, and waits for nobody. With whole that is an error."""
    found = []
    for file in common(SDK).glob(f"worktrees/*/{PLACE}"):
        try:
            found.append({**json.loads(file.read_text(encoding="utf-8")), "file": str(file)})
        except FileNotFoundError:
            pass  # it is being removed
        except (OSError, ValueError) as error:
            if whole and runs_now(file):
                raise SystemExit(f"contribute: {file} cannot be read: {error}")
    return sorted(found, key=lambda place: place["since"])


def place_of(folder, commit):
    """The place that this folder took for this commit, or None."""
    try:
        kept = json.loads(inside(folder, PLACE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return kept if kept["commit"] == commit else None


def last_before(folder, head):
    """The last one in line that this head has to do with, or None, as far as this SDK knows main. One that holds this head stands on it."""
    main, own = git(SDK, "rev-parse", "origin/main"), str(inside(folder, PLACE).resolve())
    mine = changed(git(SDK, "merge-base", head, main), head)
    for other in reversed(line()):
        if str(Path(other["file"]).resolve()) != own and runs_now(other["file"]) and not on_main(other["head"]) \
                and git(SDK, "merge-base", head, other["commit"]) != head and touching(head, mine, other["commit"], changed(other["on"], other["commit"])):
            return other
    return None


def on_main(commit):
    return git(SDK, "merge-base", commit, "origin/main") == commit


class Failed(SystemExit):
    """GitHub ran it and it did not pass."""


class Gone(Exception):
    """The contribution below this one failed, stands on something else now, or was stopped."""


def stopped_for(place):
    """Seconds since the finish of this place was last there. Its file says so, so the answer outlives whoever asks."""
    try:
        return time.time() - os.stat(f"{place['file']}.lock").st_mtime
    except OSError:
        return GONE


def below(place):
    """Whether the contribution on which this one stands is on main. Gone says that it does not come. Main holds the author's commits
    then, perhaps put there from another base: what main has besides is compared in land(), as for any code that arrives meanwhile."""
    if place and "file" in place:
        os.utime(f"{place['file']}.lock")  # this finish is there
    under = place and place["below"]
    if not under:
        return True
    same = next((other for other in line() if other["file"] == under["file"] and other["commit"] == under["commit"]), None)
    newest()  # after the look at the line: it leaves the line once it is on main
    if on_main(under["head"]):
        return True
    if not same or same.get("failed"):
        raise Gone
    if not runs_now(under["file"]) and stopped_for(under) >= GONE:
        raise Gone
    return False


def worktree(*arguments):
    """Add or remove a worktree of the SDK. WORKAROUND: git (2.53, 2.55 and 2.56 seen) lists a new worktree a moment before it writes what
    keeps the worktree from being pruned, and one that goes a moment longer than its files. A prune at that moment, which git may start by
    itself after any command of another session, takes the new one away again, and a command that reads the list then ends with nothing done."""
    for turn in range(5):
        try:
            return git(SDK, "worktree", *arguments)
        except SystemExit as error:
            if turn == 4 or not re.search(HALF_MADE, str(error)):
                raise
        time.sleep(0.1)


def checkout(folder, revision):
    return worktree("add", "-q", "--detach", str(folder), revision)


def start():
    newest()
    WORK.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=WORK, prefix="sdk-"))
    checkout(folder, "origin/main")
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


def proven(commit, branch, every=60, place=None):
    """Wait until GitHub has proven this commit: every run of it green, the whole Build among them. The first job that fails ends it, and
    so does the loss of the contribution on which this one stands. The runs of before this commit took its place are none of its proof."""
    import build_scope
    before = set((place or {}).get("before", ()))
    deadline, shown = time.monotonic() + PROOF_LIMIT, False
    while True:
        below(place)
        try:
            runs = json.loads(github(f"runs?event=push&branch={branch}&head_sha={commit}&per_page=100"))["workflow_runs"]
            runs = [run for run in runs if run["id"] not in before]
            jobs = {run["id"]: json.loads(github(f"runs/{run['id']}/jobs?per_page=100"))["jobs"] for run in runs}
        except (OSError, subprocess.SubprocessError, ValueError):
            runs, jobs = [], {}  # GitHub did not answer: look again
        for run in runs:
            failed = [job for job in jobs[run["id"]] if job["status"] == "completed" and job["conclusion"] not in ("success", "skipped")]
            if failed or run["status"] == "completed" and run["conclusion"] != "success":
                said = [f"  {job['name']}: {job['conclusion']}" + "".join(f"\n    {line}" for line in told(job)) for job in failed]
                raise Failed("\n".join([f"contribute: {run['name']} failed, and nothing was pushed to main: {run['html_url']}", *said,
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


def stage(folder, *command, cwd=None, told=True):
    """One step of a check of this folder and its own build, whatever build the caller works with. It is stopped with all that it
    started when it takes too long. What it says is shown, unless it may be about another contribution."""
    import bootstrap
    import prove
    env = clean()
    env.update(IMPOSSIBLE_BUILD=str(Path(folder, "build", bootstrap.host())), IMPOSSIBLE_SDK_DIR=str(folder))
    prove._run_tree([*(() if told else ("sh", "-c", 'exec "$@" > /dev/null 2>&1', "sh")), *command], cwd=cwd or folder, env=env, check=True, timeout=STEP_LIMIT)


def keep(folder, name, message, merged):
    """Commit a file that was made again, if it changed: as a part of the merge that made it old, or in a commit of its own."""
    if git(folder, "status", "--porcelain", "--", name):
        git(folder, "add", "--", name)
        git(folder, "commit", "-q", *(("--amend", "--no-edit") if merged else ("-m", message)))


def refreshed(folder, main, merged, told=True):
    """Build the commit in folder, make the generated parts of README.md again, and run the checks that take a moment.

    The samples' size stands in README.md, so nearly every change of the library changes it: whoever adds one need not know."""
    stage(folder, sys.executable, "tools/build.py", "--no-test", told=told)
    stage(folder, sys.executable, "tools/site/build.py", "--sync", told=told)
    keep(folder, "README.md", "site: the generated parts of README.md", merged)
    stage(folder, sys.executable, "tools/site/build.py", "--check", "--no-run", "--no-examples", told=told)
    stage(folder, "sh", "scripts/hooks/pre-commit", "--commit-range", main, "HEAD", told=told)


def changed(base, side):
    return [name for name in git(SDK, "diff", "--name-only", "--no-renames", "-z", base, side).split("\0") if name]


def parted(ours, theirs, on=None):
    """The files that each of the two commits changed since they parted, or since the commit on which ours was placed."""
    base = on or git(SDK, "merge-base", ours, theirs)
    return [changed(base, side) for side in (ours, theirs)]


def only_records(ours, theirs, on=None):
    """Whether theirs has nothing but new records that ours does not depend on. One that changes the plan or the site itself does:
    README.md's table of what works is made from both."""
    mine, new = parted(ours, theirs, on)
    return not any(name.startswith(("todo/", "site/")) for name in mine) and all(name.startswith(("todo/", "docs/reviews/")) for name in new)


def related(ours, theirs, on=None):
    """Whether what the two commits changed since they parted has to do with each other."""
    mine, new = parted(ours, theirs, on)
    return touching(ours, mine, theirs, new)


def touching(ours, mine, theirs, new):
    """Whether two changes have to do with each other: a file that both changed, or a changed file that names one the other changed, by
    its path, or by its bare name where no other file has that name.
    README.md does not count: every change of the library makes its generated parts again, and the site's check reads all of it with
    the two together. Neither do records."""
    sides = [{name for name in names if name != "README.md" and not name.startswith(("todo/", "docs/reviews/", "docs/phase-runs/"))} for names in (mine, new)]
    if sides[0] & sides[1]:
        return True
    if not all(sides):
        return False
    bare = {}
    for commit in (ours, theirs):
        for name in git(SDK, "ls-tree", "-rz", "--name-only", commit).split("\0"):
            bare.setdefault(Path(name).name, set()).add(name)
    for side, own, others in ((ours, *sides), (theirs, *reversed(sides))):
        names = {name if len(bare.get(Path(name).name, ())) > 1 else Path(name).name for name in others}
        found = subprocess.run(["git", "--literal-pathspecs", "-C", str(SDK), "grep", "-a", "-h", "-F", "-f", "-", side, "--", *sorted(own)],
                               input="".join(f"{name}\n" for name in sorted(names)), capture_output=True, text=True, errors="replace", timeout=600, env=clean())
        if found.returncode not in (0, 1):  # stopped by a signal too: that is no answer
            raise SystemExit(f"contribute: git grep: {found.stderr.strip() or found.returncode}")
        if found.returncode == 0 and mentions(found.stdout, names, bare):
            return True
    return False


def mentions(text, names, bare):
    """Whether text names one of these files. Where a longer name of the repository stands that holds this one, that file is meant:
    other/ui/index.json is not ui/index.json, and data.c is not a.c. There is no other rule, so what stands around it does not matter."""
    every = {name for last, paths in bare.items() for name in (last, *paths)}
    for name in names:
        rest = text
        if name in rest:  # few are, and only these are looked at
            for longer in sorted((other for other in every if name in other and other != name and other.rsplit("/", 1)[-1] != name), key=len, reverse=True):
                rest = rest.replace(longer, "\n")
            if name in rest:
                return True
    return False


KEPT = "contribute: the commits as their review saw them, on the newest main"


def plan_of(folder):
    """The generated plan, where todo/plan.json has it."""
    said = Path(folder, "todo/plan.json")
    layout = json.loads(said.read_text(encoding="utf-8")).get("layout", {}) if said.is_file() else {}
    return layout.get("plan", "todo/implementation-plan.md")


def placed(head, main, proven=None, told=True):
    """The author's head together with main, in a folder of its own: the program's folder stays as it is. Where main has moved it
    is a merge, never a rebase: a stamp and a review name commits by their hash, and each commit was checked as it is. What is
    generated is no conflict, main's stays and is made again. With proven, which GitHub proved with an older main, main has only
    new records since: README.md is that one's, and the plan is main's."""
    if git(SDK, "merge-base", head, main) == head:
        return main
    with tempfile.TemporaryDirectory(dir=WORK, prefix="test-") as temp:
        tested = Path(temp, "sdk")
        checkout(tested, main)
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
                    stage(tested, sys.executable, "scripts/todo-graph.py", "plan", "--sync", told=told)
                    keep(tested, plan, "todo: the plan, made again", merged)
                refreshed(tested, main, merged, told)
            return git(tested, "rev-parse", "HEAD")
        finally:
            worktree("remove", "--force", str(tested))


def land(folder, head, commit, on=None):
    """Put a proven commit on main, together with what reached main meanwhile, and return what main then holds; or None if GitHub
    has to prove the two together first."""
    result, under = commit, on
    refused = None
    for builds in range(6):
        newest()  # GitHub may be slow: of all that asks it, only the push holds the others up
        if refused and git(SDK, "rev-parse", "origin/main") == main:
            raise refused  # it was not a newer main that refused it
        refused = None
        with alone():
            main = git(SDK, "rev-parse", "origin/main")
            on_it = git(SDK, "merge-base", result, main) == main
            if on_it or only_records(result, main, under):
                if not on_it:
                    result = placed(head, main, proven=result)
                if result == main:
                    raise SystemExit("contribute: main holds all of it already")
                git(folder, "update-ref", f"{LANDED}/{head}", result)  # a receipt first: it counts once main holds it
                try:
                    git(SDK, "push", "-q", "origin", f"{result}:refs/heads/main")
                    return result
                except SystemExit as error:
                    refused = error
                    continue
        if related(commit, main, on):
            return None
        if builds < 5:
            result, under = placed(head, main), main
    raise SystemExit("contribute: main moves faster than this machine builds: run finish again")


def take(folder, head, commit, on, below=None):
    return write(folder, {"head": head, "commit": commit, "on": on, "below": below, "since": time.time_ns()})


def write(folder, place):
    file = inside(folder, PLACE).resolve()
    place = {**place, "file": str(file)}
    Path(f"{file}.new").write_text(json.dumps(place), encoding="utf-8")
    os.replace(f"{file}.new", file)
    return place


def in_line(folder, head):
    """Build this head on the last one in line that it has to do with, or on main, and take the next place."""
    apart = None  # one that it did not fit on
    for _ in range(6):
        newest()
        other = last_before(folder, head)
        if other and apart == other["commit"]:
            wait_for({"below": other})
            continue
        on = other["commit"] if other else git(SDK, "rev-parse", "origin/main")
        try:
            tested = placed(head, on, told=not other)
        except (SystemExit, subprocess.SubprocessError):
            if not other:
                raise
            print(f"contribute: it does not go together with {on[:12]}, which is in line before it. Whose fault that is shows when that one is on main or gone: waiting", flush=True)
            apart = on
            continue
        if tested == on:
            raise SystemExit("contribute: main holds all of it already" if not other else f"contribute: {on[:12]}, which is in line before it, holds all of it already")
        newest()
        with alone():
            now = last_before(folder, head)
            if (now and now["commit"]) == (other and other["commit"]):
                return take(folder, head, tested, on, other and {name: other[name] for name in ("file", "head", "commit")})
    raise SystemExit("contribute: others take the place before this one faster than this machine builds: run finish again")


def wait_for(place, every=60):
    """Wait until the contribution below is on main (True) or does not come (False)."""
    try:
        while not below(place):
            time.sleep(every)
        return True
    except Gone:
        return False


def waiting():
    """Print the line. 1 when the commits here that main lacks have to do with one in it: their push would send that one back."""
    newest()
    head = git(SDK, "rev-parse", "HEAD")
    mine, back = changed(git(SDK, "merge-base", head, "origin/main"), head), 0
    for place in line(whole=True):
        if on_main(place["head"]):
            continue
        near, runs = touching(head, mine, place["commit"], changed(place["on"], place["commit"])), runs_now(place["file"])
        back |= near and runs
        print(f"{Path(place['file']).parent.name} {place['commit'][:12]} for {(time.time_ns() - place['since']) / 6e10:.0f} minutes"
              f"{' on top of ' + place['below']['commit'][:12] if place['below'] else ''}{'' if runs else ', stopped'}{', has to do with your commits' if near else ''}")
    return int(back)


def ref(folder, name):
    return git(folder, "for-each-ref", "--format=%(objectname)", name)


def branches(folder):
    return [line.split("refs/heads/", 1)[1] for line in git(folder, "ls-remote", "origin", f"refs/heads/contribute/{folder.name}/*").splitlines()]


def replaced(folder, branch):
    """End what GitHub still runs for the older commits of this folder, and take their branches away: nobody waits for that answer
    now, and every run holds a machine for each of its jobs. An older head that is finished again is built anew. GitHub lists each run some seconds after
    the push: a branch for which one is missing is asked again. It stays for a later call where that does not help, or where a run could not
    be ended. Gives {branch that stays: [the runs that were not ended]}."""
    stay = {}
    for old in branches(folder):
        if old == branch:
            continue
        stay[old] = []
        try:
            for wait in (5, 10, 15, 0):
                runs = json.loads(github(f"runs?branch={old}&per_page=100"))["workflow_runs"]
                listed = RUNS <= {run["name"] for run in runs}
                if listed or not wait:
                    break
                time.sleep(wait)
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        for run in runs:
            try:
                if run["status"] != "completed":
                    github(f"runs/{run['id']}/cancel", "--method", "POST")
            except (OSError, subprocess.SubprocessError):
                stay[old].append(run["id"])  # mostly one that came to its end just now, which the next call then sees
        if listed and not stay[old] and subprocess.run(["git", "push", "-q", "origin", "--delete", f"refs/heads/{old}"], cwd=SDK, capture_output=True, timeout=300).returncode == 0:
            del stay[old]
    return stay


def landed(folder, head):
    """What an earlier finish of this very head put on main, if it stopped after that."""
    result = ref(folder, f"{LANDED}/{head}")
    if result and git(SDK, "merge-base", result, "origin/main") == result:
        return result
    return None


def through(folder, head, prove):
    """Have GitHub prove this head in its place in the line, put it on main, and return what main then holds."""
    tested = ref(folder, f"{PROVED}/{head}")
    again = tested and f"contribute/{folder.name}/{tested[:12]}" in branches(folder)  # an earlier finish waited for this one
    if again:  # one of before there was a line stands on the main that it was built with
        place = place_of(folder, tested)
        if place:
            place = write(folder, {name: value for name, value in place.items() if name != "failed"})
        elif tested == head or all(parent == head or on_main(parent) for parent in git(SDK, "rev-parse", f"{tested}^@").split()):
            place = take(folder, head, tested, git(SDK, "merge-base", tested, "origin/main"))  # from before there was a line
        else:
            again = False  # its place is lost, and it holds what is not on main: it may have stood on another one
    while True:
        if not again:
            inside(folder, PLACE).unlink(missing_ok=True)  # nobody stands on what is built again
            place = in_line(folder, head)
            tested = place["commit"]
            if prove is proven:  # a head that comes back can be the very commit that a newer one took the place of
                try:
                    old = json.loads(github(f"runs?head_sha={tested}&branch=contribute/{folder.name}/{tested[:12]}&per_page=100"))["workflow_runs"]
                except (OSError, subprocess.SubprocessError, ValueError):
                    raise SystemExit("contribute: GitHub does not say which runs this commit had before; nothing is pushed, so run finish again") from None
                place = write(folder, {**place, "before": [run["id"] for run in old]})
            git(folder, "update-ref", f"{PROVED}/{head}", tested)
            git(SDK, "push", "-q", "origin", f"{tested}:refs/heads/contribute/{folder.name}/{tested[:12]}")
            if place["below"]:
                print(f"contribute: {tested[:12]} stands on {place['on'][:12]}, which is in line before it", flush=True)
        again = False
        replaced(folder, f"contribute/{folder.name}/{tested[:12]}")  # also where an earlier finish was stopped before it came to this
        try:
            prove(tested, f"contribute/{folder.name}/{tested[:12]}", **({"place": place} if prove is proven else {}))
        except Gone:
            pass
        except SystemExit as error:
            if place["below"] and not on_main(place["below"]["head"]):
                print(f"contribute: GitHub is done with {tested[:12]}, which stands on {place['on'][:12]}. What it says about yours shows when that one is on main or gone: waiting", flush=True)
            if wait_for(place):
                if not on_main(place["on"]):  # its author's commits are there, but not what failed together with these
                    print("contribute: the one before it is on main, but not as this one stood on it: GitHub proves the two together", flush=True)
                    continue
                if isinstance(error, Failed):
                    write(folder, {**place, "failed": True})  # those on top of it need not wait; a run started again on GitHub still counts
                raise
        else:
            replaced(folder, f"contribute/{folder.name}/{tested[:12]}")  # what GitHub did not list or end the first time
            if wait_for(place):
                commit = land(folder, head, tested, place["on"])
                if commit:
                    return commit
                print("contribute: code that has to do with this reached main meanwhile: GitHub proves both together", flush=True)
                continue
        print("contribute: the one before it does not come: GitHub proves this one without it", flush=True)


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
    newest()
    head = git(folder, "rev-parse", "HEAD")
    if head == ref(folder, STARTED):
        raise SystemExit("contribute: there is nothing to add")
    with running(folder):
        commit = landed(folder, head) or through(folder, head, prove)
        inside(folder, PLACE).unlink(missing_ok=True)
        pinned(folder, program, pin, head, commit)  # held to the end: a second finish of this folder would take its branches and the folder away


def pinned(folder, program, pin, head, commit):
    """Pin the program to what landed, and clear away what the finish needed."""
    newest()
    wanted = json.loads(pin.read_text(encoding="utf-8"))
    wanted["commit"] = commit
    with tempfile.TemporaryDirectory(dir=program, prefix=".pin-") as temp:
        new = Path(temp, "sdk.json")
        new.write_text(json.dumps(wanted, indent=2) + "\n", encoding="utf-8")
        os.replace(new, pin)
    for branch, runs in replaced(folder, f"contribute/{folder.name}/{ref(folder, f'{PROVED}/{head}')[:12]}").items():  # the last call: say what it leaves
        print(f"contribute: GitHub may still run something for {branch.rsplit('/', 1)[1]}, which is replaced: "
              + ("; ".join(f"gh run cancel {run}" for run in runs) or f"gh run list --branch {branch}"), flush=True)
    for branch in branches(folder):
        git(SDK, "push", "-q", "origin", "--delete", f"refs/heads/{branch}")
    # last, after all that takes time: git removes a clean folder with whatever was committed in it
    if git(folder, "rev-parse", "HEAD") != head or git(folder, "status", "--porcelain"):
        raise SystemExit(f"contribute: {commit[:12]} is pushed and pinned, and {folder} has newer work: commit it and run finish again")
    worktree("remove", str(folder))
    print(f"Impossible SDK {commit[:12]} is pushed and {program.name} is pinned to it")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("start", "finish", "waiting"))
    parser.add_argument("folder", nargs="?", type=Path)
    args = parser.parse_args()
    if (args.step == "finish") != (args.folder is not None):
        parser.error("finish takes the folder, and nothing else does")
    if args.step == "start":
        start()
    elif args.step == "waiting":
        try:
            code = waiting()
        except (SystemExit, OSError, subprocess.SubprocessError) as error:
            print(f"{error}\ncontribute: it cannot be told whether a push would send one back", file=sys.stderr)
            code = 2
        raise SystemExit(code)
    else:
        finish(args.folder.resolve(), Path.cwd())


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"contribute: on the newest main this failed ({error.returncode}), and nothing was pushed to main: {' '.join(map(str, error.cmd))}")
    except subprocess.TimeoutExpired as error:
        raise SystemExit(f"contribute: this did not end in {error.timeout / 60:.0f} minutes and was stopped, and nothing was pushed to main: {' '.join(map(str, error.cmd))}")
