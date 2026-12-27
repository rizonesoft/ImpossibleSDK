#!/usr/bin/env python3
"""The live reference tests, in the test machine and never on this desktop (WSL only).

    python3 tools/winvm/live.py            run a pass: 0 passed, 1 failed, 75 not now
    python3 tools/winvm/live.py --only test_live_menu_keys   the tests of that name alone: the machine turns itself off after
                                          270 seconds, and the whole pass takes longer
    python3 tools/winvm/live.py --wait     the same, trying again every 2 minutes while the answer is not now
    python3 tools/winvm/live.py --native-dpi FILE   the cases of reference/native-dpi.json at 100 % and 150 %, written to FILE
    python3 tools/winvm/live.py --scroll-trace FILE  where a real ScrollView stands after each input (reference/scroll_trace.json)
    python3 tools/winvm/live.py --bar-trace FILE     what a real ScrollBar does with a held button and its thumb (reference/bar_trace.json)
    python3 tools/winvm/live.py --calendar-trace FILE  what a real CalendarView does with the wheel, a finger, its arrows and the keys (reference/calendar_trace.json)
    python3 tools/winvm/live.py --text-trace FILE      what a real TextBox does with the keys, a mouse, a finger, the clipboard and a program (reference/text_trace.json)
    python3 tools/winvm/live.py --edit-trace FILE      the same box again: words in many scripts, marks and signs, limits, long runs of undo (reference/edit_trace.json)
    python3 tools/winvm/live.py --number-trace FILE  what a real NumberBox holds after each text, key and press (reference/number_trace.json)
    python3 tools/winvm/live.py --nav-trace FILE     where the parts of a real NavigationView stand and what it tells after each input (reference/nav_trace.json)
    python3 tools/winvm/live.py --reader-trace FILE  what a screen reader gets from a real TextBox and PasswordBox (reference/reader_trace.json)

Nothing owes a pass here: the `live` job of .github/workflows/build.yml is the proof, and this reproduces a red one. Not now
means the machine is busy, another machine is running or memory is short. The design is
docs/specs/2026-11-24-ui-test-vm-design.md.
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import tomllib
import urllib.request
import zipfile
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows, where only the tests import this
    fcntl = None

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CACHE = Path.home() / ".cache/impossible-sdk/winvm"
NOT_NOW = 75
FLOOR_MB = 5120         # what must be available to start
FLOOR_SECONDS = 1800    # of waiting; after that Hyper-V alone decides
HARD_SECONDS = 270      # the guest turns itself off; with start and stop the turn stays within 300
TURN_SECONDS = 340      # the last resort, below the 360 inventory waits
RETRY_SECONDS = 120
LIVE_JOB = r"python\python.exe repo\reference\live_job.py"
NATIVE_DPI = r"python\python.exe repo\reference\native_dpi.py --display vm --out ..\out\native-dpi.json"
TRACE = r"python\python.exe repo\reference\trace.py ..\out {} {}"
PARTS = {"scroll": 4, "bar": 1, "calendar": 5, "text": 8, "edit": 10, "number": 4, "nav": 10, "reader": 6}  # a start of the machine is short, so a trace is recorded in so many


def files(root):
    """Every file of the working tree that git tracks or would, as it is now."""
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "-co", "--exclude-standard"],
                            capture_output=True, check=True, timeout=60).stdout.decode().split("\0")
    return sorted({name for name in listed if name and (root / name).is_file()})


def reference_sources(names):
    for name in names:
        if name.startswith("reference/") or name in {
            "fonts/selawk.ttf", "fonts/selawksb.ttf",
            "icons/regular/Calculator.svg", "icons/regular/Calculator.20.svg",
            "icons/regular/Search.svg", "icons/regular/Search.20.svg",
        }:
            yield name


def symbols_said(root, names):
    """The words in quotes in the live tests and what they are helped by: the symbols among them are read by a test."""
    return {word for name in names if name == "tests/test_live.py" or (name.startswith("tests/") and name.endswith("_window.py"))
            for word in re.findall(r"""["']([A-Z][A-Za-z0-9]+)["']""", (root / name).read_text(encoding="utf-8"))}


def packed(names, said=()):
    """What the job takes along: the tree without its symbols, more than 11,000 files, of which the program shows a few and the tests
    name a few in `said`."""
    shown = set(reference_sources(names))
    return [name for name in names if name in shown or not (name.startswith("icons/") and name.endswith((".svg", ".png")))
            or (name.startswith("icons/regular/") and name.rpartition("/")[2].partition(".")[0] in said)]


def copy_reference_sources(root, dest, names):
    for name in reference_sources(names):
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, dest / name)


def reference_digest(root, names):
    """What the reference program is built from: the packed one is kept until this changes."""
    digest = hashlib.sha256()
    for name in reference_sources(names):
        digest.update(name.encode() + b"\0" + hashlib.sha256((root / name).read_bytes()).digest())
    return digest.hexdigest()


def read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def floor_mb(waited):
    """The memory target holds for the first 30 minutes of a wait."""
    return FLOOR_MB if waited < FLOOR_SECONDS else 0


def fetch(need):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / need["url"].rsplit("/", 1)[1]
    if not path.is_file():
        part = path.with_name(f"{path.name}.{os.getpid()}.part")
        with urllib.request.urlopen(need["url"], timeout=120) as answer:
            part.write_bytes(answer.read())
        os.replace(part, path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != need["sha256"]:
        path.unlink()
        raise SystemExit(f"error: {path.name} is not the pinned file, and was removed")
    return path


def there(path):
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, text=True, check=True, timeout=30).stdout.strip()


def windows_temp():
    text = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "[IO.Path]::GetTempPath()"],
                          capture_output=True, text=True, check=True, timeout=60).stdout.strip()
    return Path(subprocess.run(["wslpath", "-u", text], capture_output=True, text=True, check=True, timeout=30).stdout.strip())


@contextlib.contextmanager
def alone(root):
    """One attempt at a time for a checkout: they share the folder the job is packed in. False when another has it."""
    path = root / "build/live.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def _kill_process_tree(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _run_with_tree_kill(command, cwd, timeout, check=False):
    kwargs = {"cwd": cwd, "stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    proc = subprocess.Popen(command, **kwargs)
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        proc.wait()
        raise
    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(proc.returncode, command)
    return proc.returncode


def live_test_binaries(root):
    """Every test binary tests/test_live.py asks for through _test_binary, so the pack never misses one a test needs."""
    text = (Path(root) / "tests" / "test_live.py").read_text(encoding="utf-8")
    return sorted(set(re.findall(r'_test_binary\(\s*"([A-Za-z0-9_.-]+\.exe)"', text)))


def live_sample_binaries(root):
    """Every top-level sample binary tests/test_live.py asks for through _sample_binary."""
    text = (Path(root) / "tests" / "test_live.py").read_text(encoding="utf-8")
    return sorted(set(re.findall(r'_sample_binary\(\s*"([A-Za-z0-9_.-]+\.exe)"', text)))


def publish(source, out, seconds=1200):
    """Builds Reference.exe into out. The limit is the program's own, because the line for a slot may be longer than that."""
    command = ["timeout", "--kill-after=10", str(seconds), "dotnet.exe", "publish", "-c", "Release", "-p:SelfContained=true", "-v", "q", "--nologo", "-o", out]
    if shutil.which("bosun"):
        command = ["bosun", "run", "--", *command]
    _run_with_tree_kill(command, cwd=source, timeout=None, check=True)


def build_reader(root, out):
    """The screen reader of --reader-trace, a process of its own beside the reference program."""
    sys.path.insert(0, str(root / "tools"))
    import bootstrap
    tools = bootstrap.home(next(part for part in bootstrap.components() if part["name"] == "llvm-mingw")) / "bin"
    out.mkdir(parents=True, exist_ok=True)
    _run_with_tree_kill([tools / "x86_64-w64-mingw32-clang", "-std=c23", "-O2", "-Wall", "-Wextra", "-Werror", "-D_WIN32_WINNT=0x0A00", "-DNTDDI_VERSION=0x0A000008", "-DTEXT_READER_MAIN",
                         "text_reader.c", "-o", out / "text_reader.exe", "-lole32", "-loleaut32", "-luuid", "-luser32"], cwd=root / "tests/fixtures", timeout=120, check=True)


def pack(root, tests=True):
    """The whole job in one folder on a Windows disk: the tree, the program, Python and a font. Its path.
    Without tests it needs no build of this checkout."""
    work = windows_temp() / "impossible-live" / hashlib.sha256(str(root).encode()).hexdigest()[:12]
    job = work / "in"
    for part in ("repo", "python", "fonts"):
        shutil.rmtree(job / part, ignore_errors=True)
    listed = files(root)
    names = packed(listed, symbols_said(root, listed))
    for name in names:
        target = job / "repo" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
    built_from = reference_digest(job / "repo", names)  # the copy that is built, not a tree that may have moved
    if tests and (not (root / "build/linux/build.ninja").is_file() or not shutil.which("cmake")):
        raise RuntimeError("pack requires cmake and configured build/linux to rebuild the live test binaries")
    binaries = live_test_binaries(root) if tests else []
    samples = live_sample_binaries(root) if tests else []
    targets = [Path(b).stem for b in binaries] + [Path(b).stem for b in samples]
    if targets:
        _run_with_tree_kill(["cmake", "--build", str(root / "build/linux"), "--target", *targets],
                            cwd=root, timeout=300, check=True)
    for bin_name in binaries:
        src_bin = root / "build/linux/test" / bin_name
        if not src_bin.is_file():
            raise RuntimeError(f"{bin_name} missing after rebuild: {src_bin}")
        dst_bin = job / "repo/build/test" / bin_name
        dst_bin.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_bin, dst_bin)
    for bin_name in samples:
        src_bin = root / "build/linux" / bin_name
        if not src_bin.is_file():
            raise RuntimeError(f"{bin_name} missing after rebuild: {src_bin}")
        dst_bin = job / "repo/build" / bin_name
        dst_bin.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_bin, dst_bin)
    needs = read(HERE / "needs.json")
    with zipfile.ZipFile(fetch(needs["python"])) as archive:
        archive.extractall(job / "python")
    (job / "fonts").mkdir(parents=True)
    font = fetch(needs["font"])
    shutil.copyfile(font, job / "fonts" / font.name)
    mark = work / "exe.txt"
    if not (job / "exe/Reference.exe").is_file() or not mark.is_file() or mark.read_text() != built_from:
        mark.unlink(missing_ok=True)
        shutil.rmtree(job / "exe", ignore_errors=True)
        source = work / "source/reference"
        shutil.rmtree(work / "source", ignore_errors=True)
        copy_reference_sources(job / "repo", source.parent, names)
        publish(source, there(job) + "\\exe")
        mark.write_text(built_from)
    return work


def command_for(settings, work, out, floor, bosun, job=LIVE_JOB):
    machine = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", there(HERE / "vm.ps1"), "-Run",
               "-Name", settings["name"], "-VmPath", settings["path"], "-In", there(work) + "\\in", "-Out", there(work) + "\\" + out,
               "-Command", job, "-HardSec", str(HARD_SECONDS)]
    if settings.get("avoid"):
        machine += ["-Avoid", ",".join(settings["avoid"])]
    if not bosun:
        return machine
    return ["bosun", "run", "--ns", "Bosun.VM", "--slots", "1", "--min-avail-mb", str(floor), "--max-wait", "10", "--or-skip", "--", *machine]


def run_machine(command, out):
    """The runner's exit code, then what the machine wrote ({} when nothing)."""
    try:
        code = _run_with_tree_kill(command, cwd=out.parent, timeout=TURN_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        code = 3
    return code, read(out / "result.json")


def attempt(root, settings, floor=FLOOR_MB, machine=run_machine, packer=pack, now=time.time, native_dpi=None, trace=None, only=()):
    """`trace` is what to record, the part of it, and the file that it goes to."""
    if not settings.get("name"):
        print("not now: .conclave/local.toml names no machine ([winvm])")
        return NOT_NOW
    work = packer(root, tests=False) if trace else packer(root)
    if trace and trace[0] == "reader":
        build_reader(root, work / "in/repo/build/test")
    out = work / f"out-{os.getpid()}-{int(now() * 1000)}"
    try:
        began = time.monotonic()
        code, result = machine(command_for(settings, work, out.name, floor, bool(shutil.which("bosun")), NATIVE_DPI if native_dpi else TRACE.format(*trace[:2]) if trace else " ".join([LIVE_JOB, *only])), out)
        if (code == NOT_NOW and result.get("outcome") != "ran") or result.get("outcome") == "not-now" or (code == 4 and not result):
            print(f"not now: {result.get('reason', 'the machine is in use, or memory is short')}")
            return NOT_NOW
        passed = code == 0 and result.get("outcome") == "ran" and result.get("exit") == 0
        log = out / "stdout.txt"
        if log.is_file():
            text = log.read_text(encoding="utf-8", errors="replace")
            print(text[-1500:] if passed else text[-6000:])
        recorded = out / f"{trace[0]}-trace.json" if trace else None
        if trace and passed:
            add_part(recorded, trace[2], trace[1])
        elif trace and recorded.is_file():  # how far it came
            shutil.copyfile(recorded, trace[2].with_name(trace[2].name + ".failed"))
        if not passed:
            late = not result and time.monotonic() - began >= HARD_SECONDS
            print(f"FAILED: exit {code}, {result or 'no result'}" + (f": the machine turned itself off after {HARD_SECONDS} s, so name one test with --only" if late else ""))
            return 1
        if native_dpi:
            shutil.copyfile(out / "native-dpi.json", native_dpi)
        print(f"passed in {result.get('seconds')} s")
        return 0
    finally:
        shutil.rmtree(out, ignore_errors=True)


def add_part(recorded, to, part):
    """The first part begins the file, as one that is recorded alone; each other one adds to its lists."""
    whole = json.loads(recorded.read_text(encoding="utf-8"))
    if part > 1 and to.is_file():
        more, whole = whole, json.loads(to.read_text(encoding="utf-8"))
        for name, value in more.items():
            if isinstance(value, list):
                whole[name] += value
            elif whole[name] != value:
                raise RuntimeError(f"{to.name}: {name} is {whole[name]}, and {value} in part {part}")
    beside = to.with_name(to.name + ".new")
    beside.write_text(json.dumps(whole, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    os.replace(beside, to)


def settings_of(root):
    try:
        return tomllib.loads((root / ".conclave/local.toml").read_text(encoding="utf-8")).get("winvm", {})
    except OSError:
        return {}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--only", action="append", default=[], metavar="TEST", help="the live tests whose name holds this")
    parser.add_argument("--native-dpi", type=Path, metavar="FILE")
    for name in PARTS:
        parser.add_argument(f"--{name}-trace", type=Path, metavar="FILE")
    parser.add_argument("--from-part", type=int, default=1, metavar="N", help="of a trace whose earlier parts are in the file")
    parser.add_argument("--part", type=int, metavar="N", help="only this one of a trace, to a file of its own")
    given = parser.parse_args(argv)
    kind, file = next(((kind, getattr(given, f"{kind}_trace")) for kind in PARTS if getattr(given, f"{kind}_trace")), ("", None))
    if not file:
        return turns(given)
    if given.from_part > 1 and not file.is_file():
        parser.error(f"{file} does not hold the parts before {given.from_part}")
    for part in [given.part] if given.part else range(given.from_part, PARTS[kind] + 1):
        code = turns(given, (kind, part, file))
        if code:
            print(f"part {part} is missing: go on with --{'' if given.part else 'from-'}part {part}")
            return code
    return 0


def turns(given, trace=None):
    start = time.monotonic()
    while True:
        with alone(ROOT) as mine:
            if mine:
                code = attempt(ROOT, settings_of(ROOT), floor_mb(time.monotonic() - start), native_dpi=given.native_dpi, trace=trace, only=given.only)
            else:
                print("not now: another pass of this checkout is under way")
                code = NOT_NOW
        if code != NOT_NOW or not given.wait:
            return code
        time.sleep(RETRY_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
