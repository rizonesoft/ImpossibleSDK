#!/usr/bin/env python3
"""Run a Windows program on a window station of its own, with a clipboard of its own.

    python3 tools/private_station.py [--timeout SEC] -- <program> [arguments...]

A private desktop (tools/private_desktop.py) hides windows, but all desktops of a station share one clipboard: a test that
writes there writes over what the person copied. Here the program and all that it starts share a desktop on a station that
has no screen, made for this run and gone after it. Works from Windows and WSL and needs no administrator. The program does not start when no such station can be made: the exit code is then 125.
It gets IMPOSSIBLE_PRIVATE_STATION with the station's name. After the timeout, or when this ends, all that it started ends.

As a module: run(cmd) gives a subprocess.CompletedProcess, with 124 and 125 as above, and OSError when not even the launcher
ran. Only there can the program be given input, with input=; from the command line it reads an empty one.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import private_desktop  # noqa: E402

FAILED = 125


def windows_path(path):
    try:
        return private_desktop._wsl_to_win(path)
    except subprocess.SubprocessError as error:  # its own time limit is not the program's
        raise OSError(f"no Windows path for {path}: {error}") from error


def run(cmd, *, timeout=60, cwd=None, env=None, input=None, capture_output=False, text=False):
    """Run `cmd` on a station of its own."""
    program = str(cmd[0])
    if "/" in program:
        program = windows_path(program)
    inside = [*private_desktop.find_windows_python(), windows_path(Path(__file__).resolve()), "--inside",
              "--timeout", str(timeout), "--", program, *map(str, cmd[1:])]
    try:
        return private_desktop.run(inside, timeout=timeout + 30, cwd=cwd, env=env, input=input,
                                   capture_output=capture_output, text=text)
    except subprocess.SubprocessError as error:  # the program's own time limit is kept inside, and ends in 124
        raise OSError(f"the launcher did not start: {error}") from error


def make_station():
    """Move this process to a new station that has no screen and that no other program has. Gives its name.

    Windows names the station of an ordinary user after the sign-in, so all programs of a sign-in would share one. A sign-in
    that is only for other computers (runas /netonly has the same) checks no password, and gives this run a name of its own:
    the station is made in its name and then used in the person's. OSError when any of that fails."""
    from ctypes import wintypes
    user32, advapi32, kernel32 = (ctypes.WinDLL(name, use_last_error=True) for name in ("user32", "advapi32", "kernel32"))
    user32.CreateWindowStationW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    user32.CreateWindowStationW.restype = wintypes.HANDLE
    user32.SetProcessWindowStation.argtypes = [wintypes.HANDLE]
    user32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                                 ctypes.c_void_p]
    advapi32.ImpersonateLoggedOnUser.argtypes = kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def must(done, what):
        if not done:
            error = ctypes.get_last_error()
            raise OSError(error, f"{what} failed (winerror={error})")
        return done

    sign_in = wintypes.HANDLE()
    must(advapi32.LogonUserW("private-station", ".", "", 9, 3, ctypes.byref(sign_in)), "LogonUserW")  # NEW_CREDENTIALS
    try:
        must(advapi32.ImpersonateLoggedOnUser(sign_in), "ImpersonateLoggedOnUser")
        try:
            # CWF_CREATE_ONLY: one that is there already is not taken. WINSTA_ALL_ACCESS and the standard rights.
            station = must(user32.CreateWindowStationW(None, 1, 0x37F | 0x000F0000, None), "CreateWindowStationW")
        finally:
            if not advapi32.RevertToSelf():
                os._exit(FAILED)  # nothing may go on in another name
    finally:
        kernel32.CloseHandle(sign_in)
    flags = (wintypes.DWORD * 3)()  # USEROBJECTFLAGS
    must(user32.GetUserObjectInformationW(station, 1, flags, ctypes.sizeof(flags), None), "GetUserObjectInformationW")
    must(not flags[2] & 1, "a station without a screen")  # WSF_VISIBLE: the person's own
    must(user32.SetProcessWindowStation(station), "SetProcessWindowStation")
    return must(private_desktop.current_window_station_name(), "the name of the station")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("cmd", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    if not cmd:
        parser.error("name a program after --")
    try:
        if not args.inside:
            return run(cmd, timeout=args.timeout).returncode
        env = {**os.environ, "IMPOSSIBLE_PRIVATE_STATION": make_station()}
        return private_desktop._run_windows_private(cmd, timeout=args.timeout, passthrough_stdin=True, env=env).returncode
    except subprocess.TimeoutExpired:  # of the program: every other one is an OSError by now
        print(f"private_station: stopped after {args.timeout:g} seconds", file=sys.stderr)
        return 124
    except (OSError, RuntimeError) as error:  # no station, desktop, program or path
        print(f"private_station: {error}. The program was not started.", file=sys.stderr)
        return FAILED


if __name__ == "__main__":
    sys.exit(main())
