#!/usr/bin/env python3
"""Run a Windows program on a window station of its own, with a clipboard of its own.

    python3 tools/private_station.py [--timeout SEC] -- <program> [arguments...]

A private desktop (tools/private_desktop.py) hides windows, but all desktops of a station share one clipboard: a test that
writes there writes over what the person copied. Here the program and all that it starts share a desktop on a station that
has no screen. Works from Windows and WSL, needs no administrator, and waits when another run of the same person has the
station. Its clipboard is empty at the start. The program does not start when no such station can be made: the exit code is then 125.
It gets IMPOSSIBLE_PRIVATE_STATION with the station's name. After the timeout, or when this ends, all that it started ends.

As a module: run(cmd, timeout=60, **options of private_desktop.run) gives a subprocess.CompletedProcess. Only there can the
program be given input, with input=; from the command line it reads an empty one.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import private_desktop  # noqa: E402

FAILED = 125
WAIT_SECONDS = 30  # for the run of the same person that has the station


def run(cmd, *, timeout=60, **options):
    """Run `cmd` on a station of its own. The time that it waits for the station is not part of `timeout`."""
    program = str(cmd[0])
    if "/" in program:
        program = private_desktop._wsl_to_win(program)
    inside = [*private_desktop.find_windows_python(), private_desktop._wsl_to_win(Path(__file__).resolve()), "--inside",
              "--timeout", str(timeout), "--", program, *map(str, cmd[1:])]
    return private_desktop.run(inside, timeout=timeout + WAIT_SECONDS + 30, **options)


def join_station():
    """Move this process to a station that has no screen, so it is not the person's, or raise OSError.

    Only an administrator may make one with a name of its own. For others Windows has one for each sign-in, which another
    program may have made already. Runs take turns in that one, and do not start when somebody else has something on its
    clipboard. Gives the name and the file that says that what is there is of a run."""
    from ctypes import wintypes
    user32, kernel32 = (ctypes.WinDLL(name, use_last_error=True) for name in ("user32", "kernel32"))
    user32.CreateWindowStationW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    user32.CreateWindowStationW.restype = kernel32.CreateMutexW.restype = wintypes.HANDLE
    user32.SetProcessWindowStation.argtypes = [wintypes.HANDLE]
    user32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                                 ctypes.c_void_p]
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]

    def failed(what):
        error = ctypes.get_last_error()
        return OSError(error, f"{what} (winerror={error})")

    access = 0x37F | 0x000F0000  # WINSTA_ALL_ACCESS and the standard rights
    station = user32.CreateWindowStationW(f"im-test-{uuid.uuid4().hex[:12]}", 1, access, None)  # CWF_CREATE_ONLY
    if not station:
        turn = kernel32.CreateMutexW(None, False, "Local\\ImpossiblePrivateStation")  # kept until this process ends
        if not turn or kernel32.WaitForSingleObject(turn, WAIT_SECONDS * 1000) not in (0, 0x80):  # got it, or left behind
            raise failed("another run has the station")
        station = user32.CreateWindowStationW(None, 0, access, None)
    if not station:
        raise failed("CreateWindowStationW failed")
    flags = (wintypes.DWORD * 3)()  # USEROBJECTFLAGS
    if not user32.GetUserObjectInformationW(station, 1, flags, ctypes.sizeof(flags), None):
        raise failed("the flags of the station could not be read")
    if flags[2] & 1:  # WSF_VISIBLE: the one with the screen, the keyboard and the person's clipboard
        raise OSError(0, "the station is the person's own")
    if not user32.SetProcessWindowStation(station):
        raise failed("SetProcessWindowStation failed")
    name = private_desktop.current_window_station_name()
    if not name or name.lower() == "winsta0":
        raise OSError(0, f"this is the station {name!r}")
    ours = Path(tempfile.gettempdir(), f"impossible-station-{name.strip('$')}")  # left behind by a run that was killed
    if user32.CountClipboardFormats() and not ours.exists():
        raise OSError(0, f"the clipboard of the station {name!r} holds something of another program")
    ours.touch()
    clear(user32)
    return name, ours


def clear(user32=None):
    """Empty the clipboard of this process's station. False when that did not work."""
    user32 = user32 or ctypes.WinDLL("user32", use_last_error=True)
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    for _ in range(20):
        if user32.OpenClipboard(None):
            done = user32.EmptyClipboard()
            user32.CloseClipboard()
            return bool(done)
        time.sleep(.05)
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("cmd", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    if not cmd:
        parser.error("name a program after --")
    if not args.inside:
        return run(cmd, timeout=args.timeout).returncode
    ours = None
    try:
        name, ours = join_station()
        return private_desktop._run_windows_private(cmd, timeout=args.timeout, passthrough_stdin=True,
                                                    env={**os.environ, "IMPOSSIBLE_PRIVATE_STATION": name}).returncode
    except subprocess.TimeoutExpired:
        print(f"private_station: stopped after {args.timeout:g} seconds", file=sys.stderr)
        return 124
    except OSError as error:  # no station, or no desktop or program on it
        print(f"private_station: {error}. The program was not started.", file=sys.stderr)
        return FAILED
    finally:
        if ours and clear():
            ours.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
