#!/usr/bin/env python3
"""Run test modules side by side, each part in a process of its own, and say how long each took.

A part is one class of tests, or the small ones of a module together. Two marks in a class keep it from others:
    alone = "measures time"      nothing else of this run goes on meanwhile; those come last, one after the other
    apart = "the build folder"   it never runs with another class that has the same words

    python tools/run_tests.py test_text test_ui
    python tools/run_tests.py --shard 2/4 test_text test_ui     the second of four computers that share these modules
"""
import argparse
import datetime
import itertools
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
TOOLS = str(ROOT / "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import bootstrap  # noqa: E402
import private_desktop  # noqa: E402
import workers  # noqa: E402

TIMES = ROOT / "tests/times.json"
SMALL = 20  # seconds: the classes of a module below this share a process, since each new one imports the module again
NEW = 10  # seconds: a part that tests/times.json does not know yet
HOSTED = 4  # how many parts go side by side on a hosted runner
LIMIT = 45 * 60  # seconds for one part, against a hang


def times(host=None):
    """{module.Class: seconds} of the run that tests/times.json names."""
    return json.loads(TIMES.read_text(encoding="utf-8"))[host or bootstrap.host()] if TIMES.is_file() else {}


# ---- inside the process of a part ----
def _cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _cases(test)
        else:
            yield test


def _load(names):
    """The tests of these names, as python -m unittest finds them from the folder it stands in."""
    sys.path[:] = [os.getcwd(), *(path for path in sys.path if path not in (TOOLS, ""))]
    sys.argv[1:] = []
    return unittest.defaultTestLoader.loadTestsFromNames(names)


def _listed(modules):
    """[class or module, [its tests], alone, apart] for all that these modules hold."""
    found = {}
    for module in modules:
        for test in _cases(_load([module])):
            kind = type(test)
            loaded = not kind.__module__.startswith("unittest.")  # else the module does not load, and running it says why
            name = f"{module}.{kind.__qualname__}" if loaded else module
            row = found.setdefault(name, [name, [], getattr(kind, "alone", None), getattr(kind, "apart", None)])
            row[1].append(test.id() if loaded else module)
    return list(found.values())


class _Result(unittest.TextTestResult):
    def __init__(self, *args, **more):
        super().__init__(*args, **more)
        self.done, self.excused, self.took, self.last = [], [], {}, time.monotonic()

    def startTest(self, test):
        super().startTest(test)
        self.done.append(test.id())

    def stopTest(self, test):  # what a class sets up is in the time of its first test
        super().stopTest(test)
        now, name = time.monotonic(), f"{type(test).__module__}.{type(test).__qualname__}"
        self.took[name] = self.took.get(name, 0) + now - self.last
        self.last = now

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        if not isinstance(test, unittest.TestCase):  # a whole class: its tests never start
            self.excused.append(test.id())


def _run(names, report):
    result = unittest.TextTestRunner(verbosity=2, resultclass=_Result).run(_load(names))
    Path(report).write_text(json.dumps({"ok": result.wasSuccessful(), "done": result.done, "excused": result.excused, "took": result.took}), encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


# ---- the run ----
class Part:
    def __init__(self, rows, took):
        self.names = [row[0] for row in rows]
        self.tests = [test for row in rows for test in row[1]]
        self.alone, self.apart = rows[0][2], rows[0][3]
        self.took = sum(took.get(name, 0) for name in self.names)
        self.name = self.names[0] if len(rows) == 1 else f"{self.names[0].split('.')[0]}, {len(rows)} small classes"


def parts(rows, took):
    """What gets a process of its own, in the order in which to start: the short ones first, so that a fault is known soon, then
    the longest, so that none is left over at the end. Those that run alone are last."""
    own, small = [], {}
    for row in rows:
        if row[2] or row[3] or took.get(row[0], 0) >= SMALL:
            own.append(Part([row], took))
        else:
            small.setdefault(row[0].split(".")[0], []).append(row)
    own += [Part(some, took) for some in small.values()]
    return sorted(own, key=turn)


def turn(part):
    return part.alone is not None, part.took >= SMALL, -part.took if part.took >= SMALL else part.took, part.name


def cost(part):
    """What a part takes of a computer: all of it where it runs alone, and else one of the places side by side."""
    return (part.took or NEW) / (1 if part.alone else HOSTED)


def ends(some):
    """When a computer with these parts is done: each starts in its turn, on the place that is free first, and those that run alone
    come after all of them. No part can be divided, so four places do not make five long ones four times as quick."""
    places = [0] * HOSTED
    for part in sorted(some, key=turn):
        if part.alone:
            places = [max(places) + (part.took or NEW)] * HOSTED
        else:
            places[places.index(min(places))] += part.took or NEW
    return max(places)


def dealt(waiting, shard):
    """The parts of computer K of N ("2/4"), in their order. Each of the N deals the same list the same way, so every part is in one."""
    at, of = (int(number) for number in re.fullmatch(r"(\d+)/(\d+)", shard).groups()) if re.fullmatch(r"\d+/\d+", shard) else (0, 0)
    if not 1 <= at <= of:
        raise ValueError(f"no shard {shard!r}: K/N, with K from 1 to N")
    hands = [[] for _ in range(of)]
    for part in sorted(waiting, key=lambda part: (-cost(part), part.name)):
        # The one that is done soonest with this part more. Beside a long part some do not show: then the one with less to do.
        min(hands, key=lambda hand: (ends([*hand, part]), sum(map(cost, hand)))).append(part)
    mine = {part.name for part in hands[at - 1]}
    return [part for part in waiting if part.name in mine]


class Running:
    def __init__(self, part, folder, tests, env):
        self.part, self.started = part, time.monotonic()
        self.report, self.took = Path(folder, f"{id(part)}.json"), {}
        self.log = open(Path(folder, f"{id(part)}.txt"), "w+b")
        # On Windows each gets a desktop, so that no window takes the focus of another part's. What runs alone keeps the one of
        # the caller, which on a hosted runner is the only one with a real mouse, keyboard and clipboard.
        command = [sys.executable, str(ROOT / "tools/private_desktop.py"), "--timeout", str(LIMIT), *(["--normal-priority"] if part.alone else ["--force-private"]),
                   "--", sys.executable, "-B", str(Path(__file__).resolve()), "--run", str(self.report), *part.names]
        self.process = subprocess.Popen(command, cwd=tests, env=env, stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT,
                                        **({} if os.name == "nt" else {"preexec_fn": private_desktop._make_linux_pgid_preexec(None)}))

    def stop(self):
        self.process.kill()  # what it started ends with it
        self.process.wait(30)
        self.log.close()

    def result(self):
        """The faults of a part that has ended, and what it wrote."""
        self.log.seek(0)
        said = self.log.read().decode("utf-8", "replace")
        self.log.close()
        try:
            report = json.loads(self.report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            why = f"was stopped after {LIMIT} s" if self.process.returncode == 124 else f"ended with {self.process.returncode}"
            return [f"{self.part.name} {why} and gave no result"], said
        self.took = report["took"]
        faults = [] if report["ok"] and not self.process.returncode else [f"{self.part.name} failed"]
        left = sorted(self.part.tests)
        for test in report["done"]:
            if test in left:
                left.remove(test)
            elif test in self.part.tests:
                faults.append(f"{test} ran twice")
        left = [test for test in left if not any(f"({test.rsplit('.', 1)[0]})" in whole for whole in report["excused"])]
        if left and report["ok"]:
            faults.append(f"{self.part.name}: {len(left)} of its tests never ran: {', '.join(left[:5])}")
        return faults, said


def run(tests, modules, env=None, most=None, took=None, shard=None):
    """Run every test of these modules once, or those of one shard. True where all of them passed."""
    env = {**(os.environ if env is None else env), "PYTHONIOENCODING": "utf-8"}
    listing = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--list", *modules], cwd=tests, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, text=True, encoding="utf-8", timeout=600)
    if listing.returncode:
        raise SystemExit(f"run_tests: the tests of {', '.join(modules)} cannot be listed")
    rows = json.loads(listing.stdout.splitlines()[-1])
    empty = set(modules) - {row[0].split(".")[0] for row in rows}
    waiting = parts(rows, times() if took is None else took)
    if shard:
        print(f"run_tests: shard {shard} of {len(waiting)} parts", flush=True)
        waiting = dealt(waiting, shard)
    most = most or workers.count()
    faults, ended, running = [f"{module} has no test" for module in sorted(empty)], [], []
    began = time.monotonic()
    print(f"run_tests: {sum(len(part.tests) for part in waiting)} tests in {len(waiting)} parts, {most} at a time", flush=True)
    with tempfile.TemporaryDirectory(prefix="impossible-tests-", ignore_cleanup_errors=True) as folder:
        try:
            while waiting or running:
                for part in list(waiting):
                    busy = [other.part for other in running]
                    if len(busy) >= most or any(other.alone for other in busy) or part.alone and busy:
                        break
                    if part.apart and part.apart in [other.apart for other in busy]:
                        continue
                    waiting.remove(part)
                    running.append(Running(part, folder, tests, env))
                over = [one for one in running if one.process.poll() is not None]
                for one in over:
                    running.remove(one)
                    found, said = one.result()
                    seconds = time.monotonic() - one.started
                    ended.append((seconds, one.part, one.took))
                    faults += found
                    print(f"\n==== {one.part.name}: {'FAILED' if found else 'ok'} after {seconds:.0f} s\n{said.rstrip()}", flush=True)
                if not over:
                    time.sleep(0.1)
        finally:
            for one in running:
                one.stop()
    print(f"\nrun_tests: {time.monotonic() - began:.0f} s in all")
    for seconds, part, _ in sorted(ended, key=lambda one: -one[0])[:20]:
        print(f"  {seconds:6.0f} s  {part.name}{' (alone: ' + part.alone + ')' if part.alone else ''}")
    for name, seconds in sorted((name, seconds) for _, _, took in ended for name, seconds in took.items() if seconds >= 0.5):
        print(f"time: {name} {seconds:.0f}")  # what --times reads
    print("\n".join(["", *(f"run_tests: {fault}" for fault in faults)] if faults else ["run_tests: every test ran once, and none failed"]), flush=True)
    return not faults


def _compiled(lines):
    """The seconds in which a computer compiled the SDK, which all of them do alike, from its part of the log of a Build."""
    steps = re.findall(r"\t(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\S* \[\d+/(\d+)\] ", lines)
    most = max((int(of) for _, of in steps), default=0)
    at = [datetime.datetime.fromisoformat(moment) for moment, of in steps if int(of) == most]
    return (at[-1] - at[0]).total_seconds() if at else 0


def learn(runs):
    """Write tests/times.json from the logs of full Builds on GitHub, by which the shards, the live tests and the order are dealt. The
    computers of GitHub are not equally fast, so the seconds of a build job count as those of a computer that compiles the SDK in the
    middle time of its system. Where several Builds are named, the middle one of the times of a class counts."""
    found, speeds, urls = {"linux": {}, "windows": {}, "live": {}}, {"linux": [], "windows": []}, []
    for run in runs:
        log = subprocess.run(["gh", "run", "view", run, "--log"], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8", timeout=600).stdout
        seen, shares = set(), {}
        for job, lines in itertools.groupby(log.splitlines(keepends=True), key=lambda line: line.split("\t")[0]):
            lines, system = "".join(lines), re.match(r"build \((windows|ubuntu)-latest|(live) \(", job)
            if not system:
                continue
            host = "live" if system[2] else "windows" if system[1] == "windows" else "linux"
            took = {name: int(seconds) for name, seconds in re.findall(r" time: (test_\w+(?:\.\w+)?) (\d+)\s*$", lines, re.M)}
            share = re.search(r"\b(\d+)/(\d+)\)$", job)
            if took and share:
                seen.add(host)
                shares.setdefault((host, int(share[2])), set()).add(int(share[1]))
            compiled = _compiled(lines) if host in speeds else 1
            if not compiled:
                raise SystemExit(f"run_tests: run {run}: the log of {job} does not show how long the SDK took to compile")
            if host in speeds:
                speeds[host].append(compiled)
            for name, seconds in took.items():
                found[host].setdefault(name, []).append((seconds, compiled))
        if seen != set(found) or any(of != set(range(1, most + 1)) for (_, most), of in shares.items()):
            raise SystemExit(f"run_tests: run {run} is no full Build: the times of a share of a system or of the live tests are not in its log")
        urls.append(subprocess.run(["gh", "run", "view", run, "--json", "url", "--jq", ".url"], cwd=ROOT, check=True, capture_output=True, text=True, timeout=60).stdout.strip())
    middle = {"live": 1, **{host: statistics.median(all_of) for host, all_of in speeds.items()}}
    new = TIMES.with_suffix(".new")
    new.write_text(json.dumps({"from": urls, **{host: {name: round(statistics.median(seconds * middle[host] / compiled for seconds, compiled in took)) for name, took in sorted(names.items())}
                                                for host, names in found.items()}}, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(new, TIMES)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--run", metavar="REPORT", help=argparse.SUPPRESS)
    parser.add_argument("--times", metavar="RUN", nargs="+", help="take the times in tests/times.json from these full Builds on GitHub")
    parser.add_argument("--shard", metavar="K/N", help="only the parts that computer K of N runs")
    parser.add_argument("modules", nargs="*", metavar="module")
    args = parser.parse_args()
    if args.times:
        return learn(args.times)
    if not args.modules:
        parser.error("name the test modules")
    if args.run:
        return _run(args.modules, args.run)
    if args.list:
        print(json.dumps(_listed(args.modules)))
        return 0
    for out in (sys.stdout, sys.stderr):  # a test may say what the code page of a console has no letter for
        if hasattr(out, "reconfigure"):
            out.reconfigure(errors="backslashreplace")
    here = Path.cwd() if Path(f"{args.modules[0]}.py").is_file() else ROOT / "tests"
    build = ROOT / "build" / bootstrap.host()
    return 0 if run(here, args.modules, {"IMPOSSIBLE_BUILD": str(build), "IMPOSSIBLE_SDK_DIR": str(ROOT), **os.environ}, shard=args.shard) else 1


if __name__ == "__main__":
    raise SystemExit(main())
