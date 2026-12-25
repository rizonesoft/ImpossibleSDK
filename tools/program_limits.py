#!/usr/bin/env python3
"""Measure how fast a program answers and what it uses, on its real window.

    python tools/program_limits.py <program.exe> [--json] [--only time|resources] [-- <arguments of the program>]

The program runs on a private desktop, so nothing shows on the screen and no input is taken from it. Its window is made
as large as it is at 150 percent. It gets 40 hovers, 40 presses and 40 keys, and each is timed until the window has drawn:
Windows' own message goes in, and src/window.c says when the next picture after it reached the window. A press is let go outside the
window, so no button is ever carried out. Then come 10 seconds without input, and 1,000 hovers, presses and keys. A
round takes 40 answers, whatever the first of them say, and gives up after 120 inputs. A program whose times are too
long is not measured further: the rest would take many minutes.

A computer that is busy makes every time longer, so a time counts as too long only when three rounds in a row have a
median above the limit and 40 answers each, the first picture only when twelve starts are, and growth only when it goes on
for 2,700 actions. The share of the window that one hover asks to draw does not depend on the computer at all. A kind of input
that the program does not answer with a picture is printed with 0 answers and is not a fault. On a computer where a
thread that is ready waits longer than 10 ms for the processor, a time above its limit is no verdict: the program is
"not measured" (exit code 2), and has to be measured again. The same holds for one that answers too few inputs for
three whole rounds and is above the limit in those that it answers. A program in a folder of WSL starts over the file share
between WSL and Windows, which can take seconds: tools/app_build.py, which knows every file that a program ships with,
measures a copy on a disk of Windows. A program that draws
without end while nothing happens is one: its times are measured, and it never rests.

A program that was built in WSL is copied to a disk of Windows first, where a person has it: Windows reads the first
pages of a program over the bridge to WSL ten times as slowly, and that would be counted as its start.

A program whose app.json says `no_window` is only started: it has to end with 0 and show no window.

Exit code: 0 when every number is within its limit, 1 when one is not, 2 when the program could not be measured.
"""
import argparse
import contextlib
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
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
SPANS = 3  # growth counts when so many spans of 900 actions in a row bring it
LATE = 5000  # so many milliseconds a picture may still come that the window waits for
THREAD = 2000  # so many after the last input of a kind that got none, for work in another thread
BUSY = 10  # a thread that is ready waits longer than this for the processor: such a computer cannot time a program
# How far a limit may be above twice what the program takes. With Direct3D the driver takes its memory in the process: the
# same program has 12 MB on a computer without a graphics card and 60 MB on one with, so a limit that fits both is not loose.
ROOM = {"file_kb": 512, "private_kb": 8192}
ASK_FRAMES, ASK_LAST_FRAME, ASK_FIRST_FRAME, ASK_LAST_INPUT, ASK_WAITING = range(0x494D4601, 0x494D4606)  # src/window_state.h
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
        elif name in ROOM and limit > 2 * value + ROOM[name] and not (name == "private_kb" and result.get("direct3d")):
            faults.append(f"{SAID[name]}: {value} KB, and the limit of {limit} KB is far above it: write {-(-value * 11 // 10)}")
        elif name == "idle_ms" and result.get("restless"):
            faults.append("it draws without end while nothing happens")
    return faults


def said(result, name):
    """A number for the line of a build, with the slowest time, or that this input got no picture."""
    kind = name.removesuffix("_ms")
    if result.get(f"{kind}_answers") == 0:
        return f"{name}: never answered with a picture"
    slowest, answers = result.get(f"{kind}_slowest_ms"), result.get(f"{kind}_answers", EACH)
    few = f", of {answers}" if answers < EACH else ""
    return f"{name} {result[name]:g}" + (f" (slowest {slowest:g}{few})" if slowest is not None else "")


def hold(program, limits, arguments=()):
    """The faults of a program against the limits of its app.json, and its numbers. Raises NotMeasured."""
    if "no_window" in limits:
        result = measure(program, arguments, only="start")
        faults = judge(result, {"file_kb": limits["file_kb"]})
        if result["opened"]:
            faults.append("a plain start opens a window, and its app.json says no_window: measure it with --suggest and write its limits")
        elif result["ended"]:
            faults.append(f"a plain start opens no window and ends with {result['ended']}")
        return faults, result
    result = measure(program, arguments, limits=limits)
    return judge(result, limits), result


@contextlib.contextmanager
def on_windows(package, repository=None):
    """The files of a package by their names, for as long as they are measured: from a folder of WSL, in a copy on a disk of Windows, the
    one that the settings of the repository name or another. For Windows that folder is on the network: each start reads the whole file through it, and none of that is the program's own time."""
    import private_desktop
    import windows_capture
    with contextlib.ExitStack() as stack:
        try:
            if private_desktop._is_wsl() and any(private_desktop._wsl_to_win(file).startswith("\\\\") for file in package.values()):
                folder = stack.enter_context(windows_capture.capture_temp_dir("impossible-limits-", repository))
                package = {name: Path(shutil.copyfile(file, folder / name)) for name, file in package.items()}
        except (OSError, RuntimeError, subprocess.SubprocessError) as why:
            raise NotMeasured(f"no copy on a disk of Windows: {why}") from None
        yield package


def suggest(result):
    """The limits for an app.json: the shared ones, and size and private memory as measured plus a tenth."""
    return {**LIMITS, **{name: -(-result[name] * 11 // 10) for name in app_json.OWN_LIMITS}}


def best_round(measure, limit, rounds=ROUNDS, each=EACH):
    """Times of the first round whose median is within the limit, or of the best one. Only whole rounds can say that a program
    is too slow: with fewer answers it is not measured."""
    best, whole = None, 0
    for _ in range(rounds):
        times = measure()
        if not times and best is None:
            return times  # it does not answer this input, and another round would not either
        whole += len(times) == each
        if times and (best is None or statistics.median(times) < statistics.median(best)):
            best = times
        if statistics.median(best) <= limit:
            return best
    if whole < rounds:
        raise NotMeasured(f"above the limit in the inputs that it answers ({up(statistics.median(best))} ms), but it answers too few of them to judge: "
                          f"{whole} of {rounds} rounds have {each} answers")
    return best


def up(value):
    """One decimal, rounded up, so that a number above its limit never becomes the limit."""
    return math.ceil(value * 10 - 1e-6) / 10


def too_busy(waits):
    """Refuse to judge times on a computer where a ready thread waits for the processor as long as a slow program takes."""
    wait = statistics.median(waits) if waits else 0
    if wait > BUSY:
        raise NotMeasured(f"the computer is too busy to time a program: a thread that is ready waits {up(wait)} ms for the processor")


FOLDER, LONGER = "impossible-limits-", 30  # what the folder's name begins with, and the seconds that the inside has to end by itself


def measure(program, arguments=(), only=None, timeout=1800, limits=None, each=EACH, whole=False):
    """The numbers of a program, from Windows or WSL. Raises NotMeasured. A build asks for EACH answers in a round; fewer are for
    a test whose program is late by design, where each answer takes seconds, and `whole` for one that asks for each span."""
    import private_desktop
    windows = os.name == "nt"
    name = str if windows else private_desktop._wsl_to_win
    try:
        python = [sys.executable] if windows else private_desktop.find_windows_python()
        script, place = name(Path(__file__).resolve()), name(Path(program).resolve())
    except (OSError, subprocess.SubprocessError) as why:
        raise NotMeasured(f"{Path(program).name}: no way to Windows: {why}") from None
    command = [*python, "-B", script, "--inside", place,
               *(["--only", only] if only else []), "--each", str(each), *(["--whole"] if whole else []),
               "--limits", json.dumps({**LIMITS, **(limits or {})}), "--within", str(timeout), "--", *arguments]
    try:  # what runs inside ends itself in time and takes its folder away
        done = private_desktop.run(command, capture_output=True, text=True, timeout=timeout + LONGER, force_private=True, normal_priority=True)
    except subprocess.TimeoutExpired as late:  # it hangs in a call that nothing interrupts, into a share that does not answer: it has been ended
        cleanup_err = None
        for line in (late.output or "").splitlines():
            if line.startswith("FOLDER ") and re.fullmatch(FOLDER + r"\w+", line.rpartition("\\")[2]):
                try:
                    private_desktop.run([*python, "-B", script, "--take-away", line[7:]], timeout=60)
                except (OSError, RuntimeError, subprocess.SubprocessError) as err:
                    cleanup_err = err
        what = f"no end within {timeout} s" if late.timeout == timeout + LONGER else f"no start: {late}"
        if cleanup_err is not None:
            what += f" (cleanup failed: {cleanup_err})"
        raise NotMeasured(f"{Path(program).name}: {what}") from None
    except (OSError, RuntimeError, subprocess.SubprocessError) as why:
        raise NotMeasured(f"{Path(program).name}: no start: {why}") from None
    lines = [line for line in done.stdout.splitlines() if line.startswith("RESULT ")]
    if done.returncode or not lines:
        raise NotMeasured((done.stderr.strip() or done.stdout.strip() or f"exit {done.returncode}")[-800:])
    if done.stderr:
        print(done.stderr.strip(), file=sys.stderr)  # what stayed behind
    return json.loads(lines[-1][7:])


# ---- inside: Windows only, on the private desktop ----
class Program:
    def __init__(self, command, home=None, image=None, watch=False):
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
        # It starts as from its own folder and with empty user folders: it reads and writes no settings of a person.
        own = {name: str(home) for name in ("LOCALAPPDATA", "APPDATA", "TEMP", "TMP")} if home else {}
        if watch:
            self.watch()
        # What it writes is not read here, and would run into the line with the result.
        self.child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      env={**os.environ, **own},
                                      cwd=Path(command[0]).parent, executable=image)
        self.handle = w.HANDLE(int(self.child._handle))
        self.window = None
        self.restless = self.ticks = False
        self.turn, self.waits = 0, []

    def now(self):
        count = self.c.c_int64()
        self.kernel.QueryPerformanceCounter(self.c.byref(count))
        return count.value

    def ms(self, ticks):
        return ticks * 1000 / self.frequency

    def rest(self):
        """Sleep for 1 ms, and remember how much longer it took until this thread had the processor again."""
        start = self.now()
        time.sleep(0.001)
        self.waits.append(self.ms(self.now() - start) - 1)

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

    def windows(self):
        """The visible windows of the program."""
        found = []

        @self.c.WINFUNCTYPE(self.w.BOOL, self.w.HWND, self.w.LPARAM)
        def each(window, _):
            owner = self.w.DWORD()
            self.user.GetWindowThreadProcessId(self.w.HWND(window), self.c.byref(owner))
            if owner.value == self.child.pid and self.user.IsWindowVisible(self.w.HWND(window)):
                found.append(window)
            return True

        self.user.EnumWindows(each, 0)
        return found

    def open(self):
        """Wait for the first picture and return its time."""
        end = time.monotonic() + 30
        while time.monotonic() < end:
            if self.child.poll() is not None:
                raise NotMeasured(f"the program ended with {self.child.returncode} before its first picture")
            for window in self.windows():
                self.window = self.w.HWND(window)
                if self.frames()[0]:
                    return self.ms(self.send(0x003D, 0, ASK_FIRST_FRAME) - self.started)
            time.sleep(0.005)
        raise NotMeasured("no window of the SDK showed a picture within 30 s")

    def watch(self):
        """Remember each window that anything shows from now on, also one that is gone a moment later. Nothing but the
        program and what it starts shows any on this private desktop."""
        c, w = self.c, self.w
        self.shown = []
        kind = c.WINFUNCTYPE(None, w.HANDLE, w.DWORD, w.HWND, w.LONG, w.LONG, w.DWORD, w.DWORD)
        self.noted = kind(lambda _hook, _event, window, thing, _child, _thread, _time: self.shown.append(window) if thing == 0 else None)
        self.user.SetWinEventHook.argtypes = [w.DWORD, w.DWORD, w.HMODULE, kind, w.DWORD, w.DWORD, w.DWORD]
        self.user.SetWinEventHook.restype = w.HANDLE
        if not self.user.SetWinEventHook(0x8002, 0x8002, None, self.noted, 0, 0, 0):  # EVENT_OBJECT_SHOW
            raise NotMeasured("Windows did not say which windows are shown")

    def end(self):
        """Whether a plain start showed a window, and the code of one that ended without. Needs `watch`."""
        message, end = self.w.MSG(), time.monotonic() + 30
        while time.monotonic() < end:
            ended = self.child.poll()  # before the messages: what it showed until then has been posted
            while self.user.PeekMessageW(self.c.byref(message), None, 0, 0, 1):
                self.user.DispatchMessageW(self.c.byref(message))
            if self.shown:
                return {"opened": True, "ended": None}
            if ended is not None:
                return {"opened": False, "ended": ended}
            time.sleep(0.002)
        raise NotMeasured("the program opened no window and did not end within 30 s")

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
        dpi = self.user.GetWindowRect(self.window, self.c.byref(rect)) and self.user.GetDpiForWindow(self.window)
        if not dpi or not self.user.SetWindowPos(self.window, None, 0, 0, round((rect.right - rect.left) * 144 / dpi),
                                                 round((rect.bottom - rect.top) * 144 / dpi), 0x0016):
            raise NotMeasured("Windows did not give the window its size at 150 percent")
        self.settle(0.3)  # a program may hold its window smaller; that is the size a person gets too, and it is printed
        if not self.user.GetClientRect(self.window, self.c.byref(rect)):
            raise NotMeasured("Windows gave no size of the window")
        self.width, self.height = rect.right, rect.bottom
        if self.width < 8 or self.height < 8:
            raise NotMeasured("the window has no room")

    def spot(self, index):
        """All 96 fields of the window in turn, each far from the one before."""
        y, x = divmod(index * 41 % 96, 12)
        return ((2 * y + 1) * self.height // 16) << 16 | ((2 * x + 1) * self.width // 24)

    def ticking(self):
        """2 where a clock or a caret has its next picture coming, input or not. The late picture of an earlier input comes
        once: the window is waited for, and it is a clock when it waits again after that picture."""
        if self.ticks or not self.send(0x003D, 0, ASK_WAITING) & 2:
            return self.send(0x003D, 0, ASK_WAITING) & 2
        frames, start = self.frames()[0], self.now()
        while self.ms(self.now() - start) < LATE and self.frames()[0] == frames and self.send(0x003D, 0, ASK_WAITING) & 2:
            self.rest()
        self.settle()
        self.ticks = bool(self.send(0x003D, 0, ASK_WAITING) & 2)
        return 2 * self.ticks

    def answer(self, message, wide, longer):
        """Milliseconds from a message to the picture and the share of the window drawn, or None when no picture is to come."""
        self.clock = self.ticking()
        frames, pixels = self.frames()
        start = self.now()
        if not self.user.PostMessageW(self.window, message, wide, longer):
            raise NotMeasured("the window is gone")
        self.asked = start, frames, pixels
        while self.ms(self.now() - start) < LATE:
            taken = self.send(0x003D, 0, ASK_LAST_INPUT) >= start  # it has the message, and what it asked for is known
            waiting = self.send(0x003D, 0, ASK_WAITING) & ~self.clock
            if taken and (got := self.picture()):
                return got
            if taken and not waiting:
                return None
            self.rest()
        return None

    def picture(self):
        """What answer() gives, when a picture came after the last input."""
        start, frames, pixels = self.asked
        after = self.frames()
        end = self.send(0x003D, 0, ASK_LAST_FRAME) if after[0] != frames else 0
        if end > self.send(0x003D, 0, ASK_LAST_INPUT) >= start:
            return self.ms(end - start), (after[1] - pixels) / (self.width * self.height)
        return None

    def late(self):
        """The picture of another thread's work, which the window does not know of before it comes."""
        while not self.clock and self.ms(self.now() - self.asked[0]) < THREAD:
            if got := self.picture():
                return got
            time.sleep(0.005)
        return None

    def times(self, kind, each=EACH):
        """The times of one round, and the largest share that was drawn. Nothing drawn at all gives no times."""
        times, shares = [], []
        for i in range(each * 3):
            if len(times) == each:  # also when the verdict is known before: the next round would begin in the same busy moment
                break
            at = self.spot(self.turn)
            self.turn += kind != "key"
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
            if not times and not got and i % each == each - 1:
                got = self.late()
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

    def idle(self, seconds):
        """(the cycles of the process while nothing happens, those of them that are the program's own). Windows has threads of its own in
        every process: the text service of a private desktop takes 3 to 5 ms in 10 seconds in the first window there. What
        those take is told by their handles, which keep the count of a thread that has ended, and all the rest is the program's."""
        known = {}
        start, before = self.together(known)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            time.sleep(0.05)
            self.threads(known)
        stop, after = self.together(known)
        for thread, _ in known.values():
            self.kernel.CloseHandle(thread)
        return stop - start, max(0, stop - start - sum(count - before.get(thread, 0) for thread, count in after.items()))

    def together(self, known):
        """(the cycles of the process, those of each thread of Windows in it), read while neither changed."""
        for _ in range(50):
            count, found = self.cycles(), self.threads(known)
            if self.cycles() == count:
                break
        return count, found

    def threads(self, known):
        """The cycles of each thread that Windows began, also of one that has ended since it was first seen. `known` has all threads."""
        c, w = self.c, self.w

        class Entry(c.Structure):
            _fields_ = [("size", w.DWORD), ("uses", w.DWORD), ("thread", w.DWORD), ("process", w.DWORD), ("base", w.LONG), ("change", w.LONG), ("flags", w.DWORD)]

        class Module(c.Structure):
            _fields_ = [("base", c.c_size_t), ("size", w.DWORD), ("entry", c.c_size_t)]
        self.kernel.CreateToolhelp32Snapshot.restype = self.kernel.OpenThread.restype = w.HANDLE
        self.kernel.Thread32First.argtypes = self.kernel.Thread32Next.argtypes = [w.HANDLE, c.c_void_p]
        self.kernel.QueryThreadCycleTime.argtypes = [w.HANDLE, c.POINTER(c.c_uint64)]
        self.kernel.K32EnumProcessModules.argtypes = [w.HANDLE, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
        self.kernel.K32GetModuleInformation.argtypes = [w.HANDLE, w.HMODULE, c.c_void_p, w.DWORD]
        first, room, module, entry = w.HMODULE(), w.DWORD(), Module(), Entry()
        entry.size = c.sizeof(Entry)
        if not self.kernel.K32EnumProcessModules(self.handle, c.byref(first), c.sizeof(first), c.byref(room)) or \
           not self.kernel.K32GetModuleInformation(self.handle, first, c.byref(module), c.sizeof(module)):
            raise NotMeasured("Windows gave no place of the program in its memory")
        shot = w.HANDLE(self.kernel.CreateToolhelp32Snapshot(4, 0))
        try:
            more = self.kernel.Thread32First(shot, c.byref(entry))
            if not more:
                raise NotMeasured("Windows gave no list of threads")
            while more:
                if entry.process == self.child.pid and entry.thread not in known:
                    thread, began = w.HANDLE(self.kernel.OpenThread(0x0840, False, entry.thread)), c.c_size_t()
                    if thread:  # one that ended since the list was made has none, and counts as the program's
                        if c.WinDLL("ntdll").NtQueryInformationThread(thread, 9, c.byref(began), c.sizeof(began), None):
                            raise NotMeasured("Windows gave no beginning of a thread")
                        known[entry.thread] = thread, module.base <= began.value < module.base + module.size
                more = self.kernel.Thread32Next(shot, c.byref(entry))
        finally:
            self.kernel.CloseHandle(shot)
        if not any(own for _, own in known.values()):
            raise NotMeasured("no thread of the program was found")
        found = {}
        for number, (thread, own) in known.items():
            count = c.c_uint64()
            if not self.kernel.QueryThreadCycleTime(thread, c.byref(count)):
                raise NotMeasured("Windows gave no processor time of a thread")
            if not own:
                found[number] = count.value
        return found

    def has(self, library):
        """Whether the process has this library loaded."""
        self.kernel.K32EnumProcessModules.argtypes = [self.w.HANDLE, self.c.c_void_p, self.w.DWORD, self.c.POINTER(self.w.DWORD)]
        self.kernel.K32GetModuleBaseNameW.argtypes = [self.w.HANDLE, self.w.HMODULE, self.w.LPWSTR, self.w.DWORD]
        all_of_them, size, name = (self.w.HMODULE * 1024)(), self.w.DWORD(), self.c.create_unicode_buffer(260)
        if not self.kernel.K32EnumProcessModules(self.handle, all_of_them, self.c.sizeof(all_of_them), self.c.byref(size)):
            raise NotMeasured("Windows gave no list of the libraries of the program")
        for module in all_of_them[:min(1024, size.value // self.c.sizeof(self.w.HMODULE))]:
            if self.kernel.K32GetModuleBaseNameW(self.handle, module, name, 260) and name.value.lower() == library:
                return True
        return False

    def first_memory(self):
        """Private memory in KB when the first picture has settled, before any input."""
        self.settle(0.3)
        return -(-self.sample()[0] // 1024)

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


def growth(program, limits, whole=False):
    """What the program keeps over 900 actions. The heap of Windows and a cache that fills grow too, and then stop, so
    growth above a limit counts only when each of SPANS spans of 900 actions brings as much again. The result
    has the least of them, and beside it what the actions from 100 to 1,000 kept, and the memory of each span. With `whole` no
    span is left out when the verdict is known before."""
    names, kept, first = ("memory_growth_kb", "handle_growth", "gdi_growth", "user_growth"), {}, program.sample()
    began, spans = {}, []
    for span in range(SPANS):
        program.act(900)
        last = program.sample()
        for i, name in enumerate(names):
            more = max(0, last[i] - first[i]) // (1 if i else 1024)
            kept[name] = min(kept.get(name, more), more)
            began.setdefault(name, more)
        spans.append((last[0] - first[0]) // 1024)
        if not whole and all(kept[name] <= limits[name] for name in names):
            break
        first = last
    return {**kept, "from_100_to_1000": began, "memory_of_spans_kb": spans}


def on_a_share(path):
    """Whether Windows reads it over the network: \\\\server\\share, which WSL's disk is too, or a letter that stands for one."""
    import ctypes
    path = os.path.realpath(path)  # a folder on a disk can be a link to a share
    if path.startswith("\\\\?\\") and path[5:6] == ":":
        path = path[4:]  # a long path of a disk
    return path.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(path[:2] + "\\") == 4  # DRIVE_REMOTE


def on_a_disk(program, folder):
    """The program as somebody starts it. To load a build in WSL from its share took 750 ms where the same file took 110 ms from a
    disk (2026-12-24): that is the time of the share. A program of the SDK is one file, and folder takes its copy."""
    if on_a_share(folder):
        raise NotMeasured(f"the program and the temporary folder {folder} are both on a network share, and the first picture would be timed from there")
    return copy(program, os.path.join(folder, os.path.basename(program)))  # not that it can only be read: such a file stays


COPY = "import shutil, sys; shutil.copyfile(sys.argv[1], sys.argv[2])"


def copy(source, target):
    """By a process of its own: the end of time does not interrupt a call into a share that does not answer, and a process that is ended
    holds its file no more."""
    with subprocess.Popen([sys.executable, "-I", "-c", COPY, str(source), str(target)], stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as child:
        said = None
        try:
            while said is None:
                try:
                    said = child.communicate(timeout=0.02)[1]
                except subprocess.TimeoutExpired:
                    pass
        finally:
            child.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.wait(5)
        if child.returncode:
            raise NotMeasured(f"the program was not copied from its share: {said.strip()[-300:]}")
    return target


MARK = "in-use"  # open for as long as its run is, so that Windows does not let another take it


def take_away(folder, tries=50):
    """A scanner of the computer can hold a program for a moment after its end. The mark goes last, so that whatever still stands
    when this is ended too belongs to a later run."""
    folder = Path(folder)
    for left in reversed(range(tries)):
        others = [one for one in folder.glob("*") if one.name != MARK]
        for one in others:
            with contextlib.suppress(OSError):
                shutil.rmtree(one) if one.is_dir() else one.unlink()
        if not any(one.exists() for one in others):
            shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        if left:
            time.sleep(0.1)
    print(f"{folder} stays: another program holds a file in it", file=sys.stderr)


def sweep(room):
    """Takes away what runs left that were stopped from outside, a day later. One that is still going keeps its folder, and a folder
    without the mark is another's."""
    for left in room.parent.glob(FOLDER + "*"):
        try:
            if left != room and time.time() - left.stat().st_mtime >= 24 * 3600:
                (left / MARK).unlink()  # refused while its run is going
                (left / MARK).touch()
                take_away(left, tries=1)
        except OSError:
            continue


def inside(command, only, limits, within, each=EACH, whole=False):
    import _thread
    import ctypes
    import threading
    import private_desktop
    private_desktop.require_private_job()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    result = {"file_kb": -(-Path(command[0]).stat().st_size // 1024)}
    program, image = None, None
    far = on_a_share(command[0])  # asked before there is a folder: a share that does not answer cannot be left before the end from outside
    made = tempfile.mkdtemp(prefix=FOLDER)  # all that stands in it goes with it
    print("FOLDER " + made, flush=True)  # for the outside, which takes it away when this process has to be ended
    held = Path(made, MARK).open("w")  # noqa: SIM115 (open for as long as the run is)
    starting = threading.Lock()  # a program that is half started when the time runs out would be ended by nobody

    def stop():
        with starting:
            _thread.interrupt_main()
    late = threading.Timer(within, stop)
    late.daemon = True
    try:
        late.start()
        sweep(Path(made))
        if far:  # Windows reads the copy, and the program is told its own path, where it finds the files beside it
            image = on_a_disk(command[0], made)
        if only == "start":
            with starting:
                program = Program(command, tempfile.mkdtemp(dir=made), image, watch=True)
            print("RESULT " + json.dumps(result | program.end()))
            return 0
        starts, waits = [], []
        while True:
            home = tempfile.mkdtemp(dir=made)  # each start is a first one
            with starting:
                program = Program(command, home, image)
            starts.append(program.open())
            waits += program.waits
            if only == "resources" or starts[-1] <= limits["first_picture_ms"] or len(starts) == STARTS:
                break
            program.close()
            for _ in range(100):
                program.rest()
            waits += program.waits
            time.sleep(1)  # one start is one number, so a busy moment gets time to pass
        result["private_kb"] = program.first_memory()
        result["direct3d"] = program.has("d3d11.dll")
        program.enlarge()
        result["window"] = [program.width, program.height]
        if only != "resources":
            result["first_picture_ms"] = up(min(starts))
            if min(starts) > limits["first_picture_ms"]:
                too_busy(waits)
            for kind in ("hover", "press", "key"):
                shares, program.waits = [], []

                def round_of():
                    if shares:
                        time.sleep(1)  # a busy moment gets time to pass
                    times, drawn = program.times(kind, each)
                    shares.extend(drawn)
                    return times
                times = best_round(round_of, limits[f"{kind}_ms"], each=each)
                if times and statistics.median(times) > limits[f"{kind}_ms"]:
                    too_busy(program.waits)
                result[f"{kind}_ms"] = up(statistics.median(times)) if times else 0.0
                result[f"{kind}_slowest_ms"] = up(max(times, default=0))
                result[f"{kind}_answers"] = len(times)
                result[f"{kind}_share"] = round(statistics.median(shares), 3) if shares else 0
            if any(result[name] > limits[name] for name in ("hover_ms", "press_ms", "key_ms")):
                result["stopped_after_times"] = True
        if only != "time" and not result.get("stopped_after_times"):
            program.settle(0.5)
            cycles = program.cycles_per_ms()
            result["idle_ms"], result["own_idle_ms"] = (up(count / cycles) for count in program.idle(10))
            program.frames()  # one that ended or hangs has used no time either, and is not measured
            result["restless"] = program.restless
            program.act(100)
            result |= growth(program, limits, whole)
    except NotMeasured as why:
        print(f"{Path(command[0]).name}: {why}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(f"{Path(command[0]).name}: no end within {within:g} s", file=sys.stderr)
        return 2
    finally:
        late.cancel()
        try:
            if program:
                program.close()
        finally:
            held.close()
            take_away(made)
    print("RESULT " + json.dumps(result))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("program", type=Path)
    parser.add_argument("arguments", nargs="*")
    parser.add_argument("--only", choices=("time", "resources", "start"), metavar="{time,resources}")
    parser.add_argument("--json", action="store_true", help="print the numbers as JSON")
    parser.add_argument("--suggest", action="store_true", help="print the limits for the app.json of this program")
    parser.add_argument("--limits", type=json.loads, help=argparse.SUPPRESS)
    parser.add_argument("--each", type=int, default=EACH, help=argparse.SUPPRESS)
    parser.add_argument("--whole", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--within", type=float, help=argparse.SUPPRESS)
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--take-away", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.take_away:
        take_away(args.program)
        return 0
    if args.inside:
        return inside([str(args.program), *args.arguments], args.only, args.limits, args.within, args.each, args.whole)
    if args.only == "start":
        parser.error("argument --only: invalid choice: 'start': the build asks that, from no_window in app.json")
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
