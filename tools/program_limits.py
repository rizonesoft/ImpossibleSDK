#!/usr/bin/env python3
"""Measure how fast a program answers and what it uses, on its real window.

    python tools/program_limits.py <program.exe> [--json] [--only time|resources] [-- <arguments of the program>]

The program runs on a private desktop, so nothing shows on the screen and no input is taken from it. Its window is made
as large as it is at 150 percent. It gets 40 hovers, 40 presses and 40 keys, and each is timed until the window has drawn:
Windows' own message goes in, and src/window.c says when the next picture after it reached the window. A press is let go outside the
window, so no button is ever carried out. Then come 10 seconds without input, and 1,000 hovers, presses and keys. A
program whose times are too long is not measured further: the rest would take many minutes and it has failed already.

A computer that is busy makes every time longer, so a time counts as too long only when three rounds in a row have a
median above the limit, the first picture only when twelve starts are, and growth only when it goes on for 2,700
actions. The share of the window that one hover asks to draw does not depend on the computer at all. A kind of input
that the program does not answer with a picture is printed with 0 answers and is not a fault. A program that draws
without end while nothing happens is one: its times are measured, and it never rests.

Exit code: 0 when every number is within its limit, 1 when one is not, 2 when the program could not be measured.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "tools"))
import app_json  # noqa: E402

LIMITS = app_json.SHARED_LIMITS  # The operator's decision of 2026-12-22: first limits, which hold for every program.
SAID = {
    "hover_ms": "from a hover to the picture", "press_ms": "from a press to the picture", "key_ms": "from a key to the picture",
    "first_picture_ms": "from the start to the first picture", "idle_ms": "processor time in 10 idle seconds",
    "memory_growth_kb": "memory kept between 100 and 1,000 actions", "handle_growth": "handles kept between 100 and 1,000 actions",
    "gdi_growth": "drawing objects kept between 100 and 1,000 actions", "user_growth": "window objects kept between 100 and 1,000 actions",
    "file_kb": "size of the program file", "private_kb": "private memory after the first picture",
}
ROUNDS, EACH, STARTS = 3, 40, 12
PATIENCE = 5  # so many inputs without a picture get a whole second, in case the program draws later on its own
ROOM = {"file_kb": 512, "private_kb": 8192}  # how far a limit may be above twice what the program takes
ASK_FRAMES, ASK_LAST_FRAME, ASK_FIRST_FRAME, ASK_LAST_INPUT = 0x494D4601, 0x494D4602, 0x494D4603, 0x494D4604  # src/window_state.h
KEYS = (0x09, 0x27, 0x28, 0x25, 0x26)  # Tab and the arrows: they move the focus and write nothing.


class NotMeasured(Exception):
    """The program gave no number: it did not open, stopped, or no longer answers. Never a pass."""


def judge(result, limits=None):
    """One line for each number that is above its limit. A number that is missing is a fault too."""
    faults = []
    for name, limit in (LIMITS if limits is None else limits).items():
        value = result.get(name)
        if value is None:
            if not result.get("stopped_after_times"):
                faults.append(f"{SAID.get(name, name)}: no number")
        elif value > limit:
            unit = "ms" if name.endswith("_ms") else "KB" if name.endswith("_kb") else ""
            faults.append(f"{SAID.get(name, name)}: {value} {unit}, the limit is {limit} {unit}".replace(" ,", ",").rstrip())
        elif name in ROOM and limit > 2 * value + ROOM[name]:
            faults.append(f"{SAID[name]}: {value} KB, and the limit of {limit} KB is far above it: write {-(-value * 11 // 10)}")
        elif name == "idle_ms" and result.get("restless"):
            faults.append("it draws without end while nothing happens")
    return faults


def said(result, name):
    """A number for the line of a build, with the slowest time, or that this input got no picture."""
    kind = name.removesuffix("_ms")
    if result.get(f"{kind}_answers") == 0:
        return f"{name}: never answered with a picture"
    slowest = result.get(f"{kind}_slowest_ms")
    return f"{name} {result[name]:g}" + (f" (slowest {slowest:g})" if slowest is not None else "")


def hold(program, limits, arguments=()):
    """The faults of a program against the limits of its app.json, and its numbers. Raises NotMeasured."""
    result = measure(program, arguments, limits=limits)
    return judge(result, limits), result


def suggest(result):
    """The limits for an app.json: the shared ones, and size and private memory as measured plus a tenth."""
    return {**LIMITS, **{name: -(-result[name] * 11 // 10) for name in app_json.OWN_LIMITS}}


def best_round(measure, limit, rounds=ROUNDS):
    """Times of the first round whose median is within the limit, or of the best one."""
    best = None
    for _ in range(rounds):
        times = measure()
        if best is None or statistics.median(times) < statistics.median(best):
            best = times
        if statistics.median(best) <= limit:
            break
    return best


def measure(program, arguments=(), only=None, timeout=600, limits=None):
    """The numbers of a program, from Windows or WSL. Raises NotMeasured."""
    import private_desktop
    windows = os.name == "nt"
    name = str if windows else private_desktop._wsl_to_win
    python = [sys.executable] if windows else private_desktop.find_windows_python()
    command = [*python, "-B", name(Path(__file__).resolve()), "--inside", name(Path(program).resolve()),
               *(["--only", only] if only else []),
               "--limits", json.dumps({**LIMITS, **(limits or {})}), "--", *arguments]
    try:
        done = private_desktop.run(command, capture_output=True, text=True, timeout=timeout, force_private=True)
    except subprocess.TimeoutExpired:
        raise NotMeasured(f"{Path(program).name}: no end within {timeout} s") from None
    lines = [line for line in done.stdout.splitlines() if line.startswith("RESULT ")]
    if done.returncode or not lines:
        raise NotMeasured((done.stderr.strip() or done.stdout.strip() or f"exit {done.returncode}")[-800:])
    return json.loads(lines[-1][7:])


# ---- inside: Windows only, on the private desktop ----
class Program:
    def __init__(self, command):
        import ctypes as c
        from ctypes import wintypes as w
        self.c, self.w = c, w
        self.user, self.kernel = c.WinDLL("user32", use_last_error=True), c.WinDLL("kernel32", use_last_error=True)
        self.user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, c.POINTER(c.c_ssize_t)]
        self.user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        self.user.SetWindowPos.argtypes = [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]
        self.user.SetProcessDpiAwarenessContext.argtypes = [c.c_void_p]
        self.user.SetProcessDpiAwarenessContext(c.c_void_p(-4))
        frequency = c.c_int64()
        self.kernel.QueryPerformanceFrequency(c.byref(frequency))
        self.frequency = frequency.value
        self.started = self.now()
        self.child = subprocess.Popen(command, stdin=subprocess.DEVNULL)
        self.handle = w.HANDLE(int(self.child._handle))
        self.window = None
        self.restless = False

    def now(self):
        count = self.c.c_int64()
        self.kernel.QueryPerformanceCounter(self.c.byref(count))
        return count.value

    def ms(self, ticks):
        return ticks * 1000 / self.frequency

    def sample(self):
        """What it uses, from a program that still answers afterwards: one that hangs or ended keeps its last numbers."""
        used = self.uses()
        self.frames()
        return used

    def close(self):
        self.child.kill()
        self.child.wait(10)

    def send(self, message, wide=0, longer=0):
        result = self.c.c_ssize_t()
        self.c.set_last_error(0)
        if not self.user.SendMessageTimeoutW(self.window, message, wide, longer, 0x0002, 5000, self.c.byref(result)):
            try:
                code = self.child.wait(1)  # its window goes a moment before the process does
            except subprocess.TimeoutExpired:
                code = None
            raise NotMeasured(f"the program ended with {code}" if code is not None else "the program has not answered for 5 s")
        return result.value

    def frames(self):
        answer = self.send(0x003D, 0, ASK_FRAMES)
        return answer >> 40, answer & 0xFFFFFFFFFF

    def open(self):
        """Wait for the first picture and return its time."""
        found = []

        @self.c.WINFUNCTYPE(self.w.BOOL, self.w.HWND, self.w.LPARAM)
        def each(window, _):
            owner = self.w.DWORD()
            self.user.GetWindowThreadProcessId(self.w.HWND(window), self.c.byref(owner))
            if owner.value == self.child.pid and self.user.IsWindowVisible(self.w.HWND(window)):
                found.append(window)
            return True

        end = time.monotonic() + 30
        while time.monotonic() < end:
            if self.child.poll() is not None:
                raise NotMeasured(f"the program ended with {self.child.returncode} before its first picture")
            found.clear()
            self.user.EnumWindows(each, 0)
            for window in found:
                self.window = self.w.HWND(window)
                if self.frames()[0]:
                    return self.ms(self.send(0x003D, 0, ASK_FIRST_FRAME) - self.started)
            time.sleep(0.005)
        raise NotMeasured("no window of the SDK showed a picture within 30 s")

    def settle(self, quiet=0.03, limit=5.0):
        """Wait until no frame has come for a while. A window that never rests goes on after the limit."""
        end, last, since = time.monotonic() + (0.05 if self.restless else limit), self.frames()[0], time.monotonic()
        while time.monotonic() < end and time.monotonic() - since < quiet:
            time.sleep(0.002)
            frames = self.frames()[0]
            if frames != last:
                last, since = frames, time.monotonic()
        if time.monotonic() - since < quiet and limit >= 5:
            self.restless = True  # it draws without end, so there is nothing to wait for

    def enlarge(self):
        """Give the window the pixels it has at 150 percent."""
        rect = self.w.RECT()
        self.user.GetWindowRect(self.window, self.c.byref(rect))
        by = 144 / (self.user.GetDpiForWindow(self.window) or 96)
        self.user.SetWindowPos(self.window, None, 0, 0, round((rect.right - rect.left) * by), round((rect.bottom - rect.top) * by), 0x0016)
        self.settle(0.3)
        self.user.GetClientRect(self.window, self.c.byref(rect))
        self.width, self.height = rect.right, rect.bottom
        if self.width < 8 or self.height < 8:
            raise NotMeasured("the window has no room")

    def spot(self, index):
        """Points all over the window, so that one is seldom on the same part as the one before."""
        x, y = (index * 5 + 2) % 12, (index * 3 + 1) % 8
        return ((2 * y + 1) * self.height // 16) << 16 | ((2 * x + 1) * self.width // 24)

    def answer(self, message, wide, longer):
        """Milliseconds from a message to the picture and the share of the window drawn, or None when nothing was drawn."""
        frames, pixels = self.frames()
        start = self.now()
        if not self.user.PostMessageW(self.window, message, wide, longer):
            raise NotMeasured("the window is gone")
        idle, patience = 0.0, 1000 if self.unanswered < PATIENCE else 100
        while idle < patience:  # milliseconds in which it answered at once and had drawn nothing
            asked = self.now()
            after = self.frames()
            waited = self.ms(self.now() - asked)
            end = self.send(0x003D, 0, ASK_LAST_FRAME) if after[0] != frames else 0
            if end > self.send(0x003D, 0, ASK_LAST_INPUT) >= start:
                return self.ms(end - start), (after[1] - pixels) / (self.width * self.height)
            time.sleep(0.001)
            if waited < 5:
                idle += min(5.0, self.ms(self.now() - asked))
        self.unanswered += 1
        return None

    def times(self, kind):
        """The times of one round, and the largest share that was drawn. Nothing drawn at all gives no times."""
        times, shares, self.unanswered = [], [], 0
        for i in range(EACH * 3):
            if len(times) == EACH:
                break
            if i == EACH and not times:
                break
            at = self.spot(self.turn)
            self.turn += 1
            if kind == "hover":
                got = self.answer(0x0200, 0, at)
            elif kind == "press":
                self.send(0x0200, 0, at)
                self.settle()
                got = self.answer(0x0201, 1, at)
                self.release()
            else:
                key = KEYS[i % len(KEYS)]
                got = self.answer(0x0100, key, 1)
                self.send(0x0101, key, 0xC0000001 - (1 << 32))
            self.settle()
            if got:
                times.append(got[0])
                shares.append(got[1])
        return times, shares

    def release(self):
        self.send(0x0202, 0, (0x7000 << 16) | 0x7000)  # far outside, so that no button is carried out

    def act(self, count):
        for i in range(count):
            at = self.spot(self.turn)
            self.turn += 1
            self.send(0x0200, 0, at)
            self.send(0x0201, 1, at)
            self.release()
            self.send(0x0100, KEYS[i % len(KEYS)], 1)
            self.send(0x0101, KEYS[i % len(KEYS)], 0xC0000001 - (1 << 32))
            if i % 10 == 9:
                self.settle(0.005, 1.0)
        self.settle(0.5)

    def cycles(self):
        count = self.c.c_uint64()
        self.kernel.QueryProcessCycleTime.argtypes = [self.w.HANDLE, self.c.POINTER(self.c.c_uint64)]
        if not self.kernel.QueryProcessCycleTime(self.handle, self.c.byref(count)):
            raise NotMeasured("Windows gave no processor time")
        return count.value

    def cycles_per_ms(self):
        """Of a thread that does nothing but work, for 50 ms of its own processor time."""
        self.kernel.GetCurrentThread.restype = self.w.HANDLE
        self.kernel.QueryThreadCycleTime.argtypes = [self.w.HANDLE, self.c.POINTER(self.c.c_uint64)]
        thread, a, b = self.w.HANDLE(self.kernel.GetCurrentThread()), self.c.c_uint64(), self.c.c_uint64()
        best = 0.0
        for _ in range(5):
            read = self.kernel.QueryThreadCycleTime(thread, self.c.byref(a))
            start = time.perf_counter()
            while time.perf_counter() - start < 0.02:
                pass
            if not read or not self.kernel.QueryThreadCycleTime(thread, self.c.byref(b)):
                raise NotMeasured("Windows gave no processor time")
            best = max(best, (b.value - a.value) / ((time.perf_counter() - start) * 1000))
        return best

    def uses(self):
        """Private memory in bytes, and handles, GDI and USER objects."""
        class Counters(self.c.Structure):
            _fields_ = [("size", self.w.DWORD), ("faults", self.w.DWORD), *[(f"n{i}", self.c.c_size_t) for i in range(8)], ("private", self.c.c_size_t)]
        memory, handles = Counters(), self.w.DWORD()
        memory.size = self.c.sizeof(Counters)
        self.kernel.K32GetProcessMemoryInfo.argtypes = [self.w.HANDLE, self.c.c_void_p, self.w.DWORD]
        if not self.kernel.K32GetProcessMemoryInfo(self.handle, self.c.byref(memory), memory.size) or \
           not self.kernel.GetProcessHandleCount(self.handle, self.c.byref(handles)):
            raise NotMeasured("Windows gave no memory or handles")
        self.user.GetGuiResources.argtypes = [self.w.HANDLE, self.w.DWORD]
        objects = []
        for kind in (0, 1):  # GDI and USER; zero is also what a refusal looks like
            self.c.set_last_error(0)
            objects.append(self.user.GetGuiResources(self.handle, kind))
            if not objects[-1] and self.c.get_last_error():
                raise NotMeasured("Windows gave no count of drawing or window objects")
        return memory.private, handles.value, *objects


def growth(program, limits):
    """What the program keeps over 900 actions. The heap of Windows and a cache that fills grow too, and then stop, so
    growth above a limit counts only when the next 900 actions, and the 900 after those, bring as much again."""
    names, kept, first = ("memory_growth_kb", "handle_growth", "gdi_growth", "user_growth"), {}, program.sample()
    for _ in range(ROUNDS):
        program.act(900)
        last = program.sample()
        for i, name in enumerate(names):
            more = max(0, last[i] - first[i]) // (1 if i else 1024)
            kept[name] = min(kept.get(name, more), more)
        if all(kept[name] <= limits[name] for name in names):
            break
        first = last
    return kept


def inside(command, only, limits):
    import ctypes
    import private_desktop
    private_desktop.require_private_job()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    result = {"file_kb": -(-Path(command[0]).stat().st_size // 1024)}
    program = None
    try:
        starts = []
        while True:
            program = Program(command)
            program.turn = 0
            starts.append(program.open())
            if only == "resources" or starts[-1] <= limits["first_picture_ms"] or len(starts) == STARTS:
                break
            program.close()
            time.sleep(1)  # one start is one number, so a busy moment gets time to pass
        program.settle(0.3)
        result["private_kb"] = -(-program.sample()[0] // 1024)
        program.enlarge()
        result["window"] = [program.width, program.height]
        if only != "resources":
            result["first_picture_ms"] = round(min(starts), 1)
            for kind in ("hover", "press", "key"):
                shares, silent = [], False

                def round_of():
                    times, drawn = program.times(kind)
                    shares.extend(drawn)
                    return times or [0.0]
                times = best_round(round_of, limits[f"{kind}_ms"])
                result[f"{kind}_ms"] = round(statistics.median(times), 1)
                result[f"{kind}_slowest_ms"] = round(max(times), 1)
                result[f"{kind}_answers"] = len(shares)
                result[f"{kind}_share"] = round(statistics.median(shares), 3) if shares else 0
            if any(result[name] > limits[name] for name in ("hover_ms", "press_ms", "key_ms")):
                result["stopped_after_times"] = True
        if only != "time" and not result.get("stopped_after_times"):
            program.settle(0.5)
            each = program.cycles_per_ms()
            before = program.cycles()
            time.sleep(10)
            result["idle_ms"] = round((program.cycles() - before) / each, 1)
            program.frames()  # one that ended or hangs has used no time either, and is not measured
            result["restless"] = program.restless
            program.act(100)
            result |= growth(program, limits)
    except NotMeasured as why:
        print(f"{Path(command[0]).name}: {why}", file=sys.stderr)
        return 2
    finally:
        if program:
            program.close()
    print("RESULT " + json.dumps(result))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("program", type=Path)
    parser.add_argument("arguments", nargs="*")
    parser.add_argument("--only", choices=("time", "resources"))
    parser.add_argument("--json", action="store_true", help="print the numbers as JSON")
    parser.add_argument("--suggest", action="store_true", help="print the limits for the app.json of this program")
    parser.add_argument("--limits", type=json.loads, help=argparse.SUPPRESS)
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.inside:
        return inside([str(args.program), *args.arguments], args.only, args.limits)
    try:
        result = measure(args.program, args.arguments, args.only)
    except NotMeasured as why:
        print(f"NOT MEASURED: {why}", file=sys.stderr)
        return 2
    if args.suggest:
        print(json.dumps({"limits": suggest(result)}, indent=2))
        return 0
    print(json.dumps(result, indent=1) if args.json else "\n".join(f"{name:22} {value}" for name, value in result.items()))
    keep = [name for name in LIMITS if (name in ("hover_ms", "press_ms", "key_ms", "first_picture_ms")) != (args.only == "resources") or not args.only]
    faults = judge(result, {name: LIMITS[name] for name in keep})
    for fault in faults:
        print(f"TOO MUCH: {fault}", file=sys.stderr)
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
