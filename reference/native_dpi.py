#!/usr/bin/env python3
"""Captures the cases of native-dpi.json on a display with a scale of 150 % (Windows only).

    python reference/native_dpi.py --display vm|desktop --out FILE [--until HH:MM]

WinUI rounds its layout to the pixels of the display it stands on, so this is the only capture that needs a display with another
scale. It runs beside a packed Reference.exe, in the test machine (tools/winvm/live.py --native-dpi) or, only when the operator
says so, on their desktop.

The test machine is set to 100 % and then to 150 %. Its scale goes back when the capture ends in any way: a second process waits for
the end of this one. On a desktop no setting is changed: the primary display has to stand at 150 % already. The capture there begins
after five minutes without input, and ends at once when a person moves the mouse, presses a key or locks the desktop, and at --until
at the latest; then FILE stays as it was. native-dpi.json is no part of the reference store, whose cases all stand at 100 %.
"""
import argparse
import ctypes
import datetime
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUIET = 300  # seconds without input before a desktop is used
STEPS = (100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500)
SCALES = (100, 150)


class Luid(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_int32)]


class Header(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int32), ("size", ctypes.c_uint32), ("adapter", Luid), ("id", ctypes.c_uint32)]


class SourceName(ctypes.Structure):
    _fields_ = [("header", Header), ("name", ctypes.c_wchar * 32)]


class GetScale(ctypes.Structure):
    _fields_ = [("header", Header), ("least", ctypes.c_int32), ("now", ctypes.c_int32), ("most", ctypes.c_int32)]


class SetScale(ctypes.Structure):
    _fields_ = [("header", Header), ("step", ctypes.c_int32)]


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("monitor", ctypes.c_int32 * 4), ("work", ctypes.c_int32 * 4), ("flags", ctypes.c_uint32), ("name", ctypes.c_wchar * 32)]


def percent(scale):
    """The scale in per cent. Windows counts its steps from the one it recommends, which is 0: least is that far below."""
    return STEPS[scale.now - scale.least]


def step_for(scale, wanted):
    """The step to set for a scale in per cent. ValueError when the display does not offer it."""
    step = STEPS.index(wanted) + scale.least
    if step > scale.most:
        raise ValueError(f"this display offers up to {STEPS[scale.most - scale.least]} %")
    return step


def primary_source():
    """The adapter and number of the source that shows the primary display."""
    user = ctypes.windll.user32
    user.MonitorFromPoint.restype = ctypes.c_void_p
    user.MonitorFromPoint.argtypes = [ctypes.c_int64, ctypes.c_uint32]
    user.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
    if not user.GetMonitorInfoW(user.MonitorFromPoint(0, 1), ctypes.byref(info)):
        raise OSError("no primary display")
    paths, modes = ctypes.c_uint32(), ctypes.c_uint32()
    if user.GetDisplayConfigBufferSizes(2, ctypes.byref(paths), ctypes.byref(modes)):
        raise OSError("the display paths cannot be read")
    path_bytes, mode_bytes = (ctypes.c_ubyte * (72 * paths.value))(), (ctypes.c_ubyte * (64 * modes.value))()
    if user.QueryDisplayConfig(2, ctypes.byref(paths), path_bytes, ctypes.byref(modes), mode_bytes, None):
        raise OSError("the display paths cannot be read")
    for at in range(0, 72 * paths.value, 72):   # a path starts with its source: the adapter and the number on it
        adapter, number = Luid.from_buffer(path_bytes, at), ctypes.c_uint32.from_buffer(path_bytes, at + 8).value
        name = SourceName(Header(1, ctypes.sizeof(SourceName), adapter, number))
        if user.DisplayConfigGetDeviceInfo(ctypes.byref(name)) == 0 and name.name == info.name:
            return adapter, number
    raise OSError("the primary display has no active path")


def read_scale():
    asked = GetScale(Header(-3, ctypes.sizeof(GetScale), *primary_source()))
    code = ctypes.windll.user32.DisplayConfigGetDeviceInfo(ctypes.byref(asked))
    if code:
        raise OSError(f"the scale cannot be read ({code})")
    return asked


def set_scale(wanted):
    """Sets the primary display to a scale in per cent, and returns when the display has it."""
    now = read_scale()
    if percent(now) != wanted:
        given = SetScale(Header(-4, ctypes.sizeof(SetScale), *primary_source()), step_for(now, wanted))
        code = ctypes.windll.user32.DisplayConfigSetDeviceInfo(ctypes.byref(given))
        if code:
            raise OSError(f"the scale cannot be set to {wanted} % ({code})")
    for _ in range(50):
        if percent(read_scale()) == wanted:
            return
        time.sleep(0.2)
    raise OSError(f"the display did not take {wanted} %")


def seconds_until(clock, now):
    """From now to the next time the clock shows HH:MM."""
    hour, minute = map(int, clock.split(":"))
    end = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return ((end if end > now else end + datetime.timedelta(days=1)) - now).total_seconds()


def guard(pid, wanted, seconds):
    """Waits for the end of the capture, not longer than the seconds given, and leaves the display with the scale it had."""
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    handle = kernel.OpenProcess(0x100000, False, pid)
    if handle:
        kernel.WaitForSingleObject(handle, int(seconds * 1000))
    set_scale(wanted)


def larger_screen():
    """The test machine starts with a small screen, for which Windows offers no 150 %."""
    class Mode(ctypes.Structure):
        _fields_ = [("name", ctypes.c_wchar * 32), ("versions", ctypes.c_uint16 * 2), ("size", ctypes.c_uint16), ("extra", ctypes.c_uint16), ("fields", ctypes.c_uint32),
                    ("place", ctypes.c_int32 * 4), ("print", ctypes.c_int16 * 5), ("form", ctypes.c_wchar * 32), ("pixels", ctypes.c_uint16), ("bits", ctypes.c_uint32),
                    ("width", ctypes.c_uint32), ("height", ctypes.c_uint32), ("rest", ctypes.c_uint32 * 10)]
    mode = Mode(size=ctypes.sizeof(Mode), fields=0x180000, width=1920, height=1080)
    code = ctypes.windll.user32.ChangeDisplaySettingsW(ctypes.byref(mode), 0)
    if code:
        raise OSError(f"the test machine did not take 1920 by 1080 ({code})")


def capture(run, program, scale, folder):
    """The cases at a scale, as cases of their own names."""
    specs = json.loads((ROOT / "reference/native-dpi.json").read_text(encoding="utf-8"))["cases"]
    for spec in specs:
        spec.update(id=spec["id"].replace("-s150", f"-s{scale}"), scale=scale / 100)
    cases = folder / f"cases-{scale}.json"
    cases.write_text(json.dumps({"cases": specs}), encoding="utf-8")
    out = folder / f"frames-{scale}"
    run.run_reference(program, out, cases_path=cases)
    kept = ("id", "scale", "host_rasterization_scale", "effective_rasterization_scale", "scale_mode", "layout")
    return [{key: case[key] for key in kept} for case in json.loads((out / "cases.json").read_text(encoding="utf-8"))["cases"]]


def last_input():
    """The tick of the last input of this session, and the tick of now."""
    class Last(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("tick", ctypes.c_uint32)]
    last = Last(ctypes.sizeof(Last))
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
        raise OSError("the last input cannot be read")
    return last.tick, ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF


def locked():
    """Whether another desktop than the one of the person has the input: the lock, or a question of the system."""
    user, name = ctypes.windll.user32, ctypes.create_unicode_buffer(64)
    user.OpenInputDesktop.restype = ctypes.c_void_p
    user.GetUserObjectInformationW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
    user.CloseDesktop.argtypes = [ctypes.c_void_p]
    desktop = user.OpenInputDesktop(0, False, 1)
    if not desktop:
        return True
    try:
        return not user.GetUserObjectInformationW(desktop, 2, name, ctypes.sizeof(name), None) or name.value != "Default"
    finally:
        user.CloseDesktop(desktop)


def undisturbed(start, stop, until, clock=time.monotonic, sleep=time.sleep, seen=last_input, shut=locked):
    """Runs start() once nobody has touched the desktop for QUIET seconds. What it returned, or None when somebody came back, also in
    the last moment, when the desktop is locked or when the time is up. start() returns a process, and it never outlives this."""
    end = clock() + until
    while True:
        before, now = seen()
        quiet = not shut() and (now - before) % (1 << 32) >= QUIET * 1000
        if clock() > end:
            return None
        if quiet:
            break
        sleep(1)
    job = start()
    try:
        while True:
            over = job.poll() is not None
            if seen()[0] != before or shut() or clock() > end:
                return None
            if over:
                return job.returncode
            sleep(0.05)
    finally:
        if job.poll() is None:
            stop(job)


def end_tree(job):
    """Ends the capture with its window. RuntimeError when it is still there afterwards."""
    done = subprocess.run(["taskkill", "/T", "/F", "/PID", str(job.pid)], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        job.wait(10)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"the capture could not be ended (process {job.pid}): {(done.stderr or done.stdout).strip()}") from None


def on_desktop(out, until):
    """The capture as a child of this process, so that it can be ended with its window at any moment. The child writes beside the
    file that was asked for, and only a capture that nobody disturbed takes its place."""
    now = percent(read_scale())
    if now != 150:
        print(f"the primary display stands at {now} %, and no setting of a desktop is changed for this")
        return 2
    out = out.resolve()
    beside = out.with_name(out.name + ".new")
    try:
        code = undisturbed(lambda: subprocess.Popen([sys.executable, __file__, "--display", "desktop", "--out", str(beside), "--now"], creationflags=subprocess.CREATE_NO_WINDOW,
                                                    stdout=sys.stdout, stderr=sys.stderr),  # without a console of its own its words go nowhere
                           end_tree, until)
        if code is None:
            print("no capture: somebody uses the desktop, or the time is up")
            return 75
        if code == 0:
            os.replace(beside, out)
            print(f"kept as {out}")
        return code
    finally:
        beside.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--display", choices=("vm", "desktop"), help="whose display this is")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--until", help="the display is free again at this time at the latest, HH:MM")
    parser.add_argument("--now", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--guard", nargs=3, metavar=("PID", "PERCENT", "SECONDS"), help=argparse.SUPPRESS)
    given = parser.parse_args(argv)
    if given.guard:
        guard(int(given.guard[0]), int(given.guard[1]), float(given.guard[2]))
        return 0
    program = ROOT.parent / "exe/Reference.exe"
    if not given.display or not given.out or not program.is_file() or os.name != "nt":
        print("a capture takes a display: it needs --display, --out and a packed Reference.exe (tools/winvm/live.py)")
        return 2
    seconds = seconds_until(given.until, datetime.datetime.now()) if given.until else 900
    if given.display == "desktop" and not given.now:
        return on_desktop(given.out, seconds)
    sys.path[:0] = [str(ROOT / "reference")]
    import run
    # no font of the person's own is read: no case here asks for one
    os.environ.update(IMPOSSIBLE_DISPLAY=given.display, IMPOSSIBLE_REFERENCE_MONITOR="primary", IMPOSSIBLE_REFERENCE_FONTS="machine")
    if given.display == "vm":
        larger_screen()
    before = percent(read_scale())
    print(f"scale before: {before} %", flush=True)
    if given.display == "desktop" and before != 150:
        print("the primary display changed while the capture waited, and this is a capture of 150 %")
        return 1
    if given.display == "vm":
        subprocess.Popen([sys.executable, __file__, "--guard", str(os.getpid()), str(before), str(seconds)], creationflags=subprocess.CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    found, after = [], None
    try:
        with tempfile.TemporaryDirectory(prefix="impossible-native-dpi-") as folder:
            for scale in SCALES if given.display == "vm" else (150,):
                if given.display == "vm":
                    set_scale(scale)
                    time.sleep(3)   # the shell and its bars settle
                found += capture(run, program, scale, Path(folder))
    finally:
        if given.display == "vm":
            set_scale(before)
        after = percent(read_scale())
        print(f"scale after: {after} %", flush=True)
    if after != before:
        print("the primary display changed while the capture ran, so nobody knows what it saw")
        return 1
    wrong = [case for case in found if case["scale_mode"] != ("native-1x" if case["scale"] == 1 else "native-dpi") or not case["scale"] == case["host_rasterization_scale"] == case["effective_rasterization_scale"]]
    if wrong:   # Windows enlarged the picture, so nothing was rounded at this scale
        print(f"{wrong[0]['id']}: WinUI worked at {wrong[0]['effective_rasterization_scale']} on a window at {wrong[0]['host_rasterization_scale']}, not at {wrong[0]['scale']}, drawn as {wrong[0]['scale_mode']}")
        return 1
    given.out.parent.mkdir(parents=True, exist_ok=True)
    part = given.out.with_suffix(".part")
    part.write_text(json.dumps({"cases": found}, indent=1) + "\n", encoding="utf-8", newline="\n")
    os.replace(part, given.out)
    print(f"{len(found)} cases in {given.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
