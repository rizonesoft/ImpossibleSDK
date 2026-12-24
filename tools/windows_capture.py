#!/usr/bin/env python3
"""Shared Windows capture and process-tree helper for WSL and Windows test runners.

Provides a single reusable API for app repositories (such as Calculator and Minesweeper)
to launch trusted Windows test/capture executables from WSL or Windows with:
- WSL-to-Windows output and argument path conversion (`to_windows_path`)
- Windows-local scratch directory creation (`capture_temp_dir`) avoiding UNC paths
- Bounded finite timeouts (`subprocess.TimeoutExpired`) without misclassifying exit 124 or 256
- Private invisible desktop isolation and Job Object descendant teardown via `tools/private_desktop.py`
- Bounded output draining (`max_output_bytes`) so flooding children never exhaust memory
- POSIX process-group + parent-death teardown (`run_tree`) on normal exit, timeout, and cancellation

Usage (CLI):
    python3 tools/windows_capture.py [--timeout SEC] [--out DIR] [--no-private] -- <program> [args...]
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Iterator, Mapping, Sequence

TOOLS_DIR = Path(__file__).resolve().parent
SDK_ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import private_desktop

DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_OUTPUT_BYTES = 4 * 1024 * 1024


def _validate_timeout(timeout: float) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError(f"timeout must be a finite positive number, got {timeout!r}")
    val = float(timeout)
    if not math.isfinite(val) or val <= 0.0:
        raise ValueError(f"timeout must be a finite positive number, got {timeout!r}")
    return val


def _validate_path_str(path: str | Path) -> str:
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("path must be a non-empty string or Path")
    if "\x00" in raw:
        raise ValueError("path must not contain NUL bytes")
    return raw


def is_wsl() -> bool:
    """Return True when running inside WSL on Linux."""
    return private_desktop._is_wsl()


def is_windows_path(path: str | Path) -> bool:
    """Return True when path is already a Windows drive or UNC path."""
    raw = _validate_path_str(path)
    return private_desktop._is_windows_path(raw)


def to_windows_path(path: str | Path) -> str:
    """Convert a WSL path to a Windows path via wslpath -w; pass Windows/nt paths through."""
    raw = _validate_path_str(path)
    if os.name == "nt" or private_desktop._is_windows_path(raw):
        return raw
    if not is_wsl():
        return raw
    # wslpath -w works cleanly for existing paths; for not-yet-existing leaf paths,
    # convert the existing ancestor and join the remaining relative tail with backslashes.
    p = Path(raw)
    if p.exists():
        return private_desktop._wsl_to_win(str(p))
    abs_p = p if p.is_absolute() else (Path.cwd() / p)
    tail: list[str] = []
    cur = abs_p
    while not cur.exists() and cur != cur.parent:
        tail.append(cur.name)
        cur = cur.parent
    base = private_desktop._wsl_to_win(str(cur))
    if not tail:
        return base
    sep = "" if base.endswith("\\") else "\\"
    return base + sep + "\\".join(reversed(tail))


def find_windows_python(env: Mapping[str, str] | None = None) -> list[str]:
    """Locate a Windows Python 3 launcher without hardcoded user paths."""
    env_dict = None if env is None else dict(env)
    return private_desktop.find_windows_python(env_dict)


SCRATCH = (Path("/mnt/r/scratch"), Path("/mnt/c/Windows/Temp"))    # where WSL finds a drive of Windows, the first that is there


def is_local_windows_drive_dir(cand: Path) -> bool:
    """Whether a folder is on a drive of Windows: /mnt/r is a plain folder of Linux while Windows has no R:."""
    if not cand.is_dir() or not os.access(cand, os.W_OK):
        return False
    if os.name == "nt" or not is_wsl():
        return True
    win = private_desktop._wsl_to_win(str(cand))
    return len(win) >= 2 and win[1] == ":" and win[0].isalpha()


def _read_local_toml_scratch(local_toml: Path) -> str | None:
    raw = local_toml.read_text(encoding="utf-8")
    try:
        import tomllib
        data = tomllib.loads(raw)
        paths = data.get("paths")
        val = paths.get("scratch") if isinstance(paths, dict) else None
        return val.strip() if isinstance(val, str) and val.strip() else None
    except ModuleNotFoundError:
        m = re.search(r'(?m)^\s*scratch\s*=\s*"([^"]+)"', raw)
        return m.group(1).strip() if m and m.group(1).strip() else None


def _scratch_base_dir(repository: Path | None = None) -> Path | None:
    """Return a Windows-local drive scratch directory accessible from WSL or Windows, or None. The setting of a repository goes first."""
    if os.name == "nt":
        return Path(tempfile.gettempdir())
    if not is_wsl():
        return None  # no Windows here, whatever a setting says
    settings = dict.fromkeys(Path(root).resolve() for root in (repository, SDK_ROOT) if root)
    # Each place is found only when it is its turn, since any of them can be on a drive that is not there.
    for find in (*(functools.partial(_read_local_toml_scratch, root / ".conclave/local.toml") for root in settings),
                 *(functools.partial(str, place) for place in SCRATCH)):
        with contextlib.suppress(OSError, ValueError, subprocess.SubprocessError):
            place = find()
            if place and private_desktop._is_windows_path(place):
                place = subprocess.run(["wslpath", "-u", place], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                       timeout=15, check=True).stdout.strip()
            if not place:
                continue
            there = next(each for each in (Path(place), *Path(place).parents) if each.exists())
            if is_local_windows_drive_dir(there):
                Path(place).mkdir(parents=True, exist_ok=True)
                return Path(place)
    return None


@contextlib.contextmanager
def capture_temp_dir(prefix: str = "im-capture-", repository: Path | None = None) -> Iterator[Path]:
    """Create a temporary directory on a Windows-local drive (never a WSL UNC path) and remove it on exit."""
    base = _scratch_base_dir(repository)
    if base is None:
        if is_wsl():
            raise RuntimeError("no writable Windows-local scratch drive available (refusing WSL UNC /tmp)")
        tmp = Path(tempfile.mkdtemp(prefix=prefix))
    else:
        tmp = Path(tempfile.mkdtemp(prefix=prefix, dir=str(base)))
    try:
        yield tmp
    finally:
        for _ in range(50):  # Windows lets go of the file of a program that was ended a moment later
            shutil.rmtree(tmp, ignore_errors=True)
            if not tmp.exists():
                break
            time.sleep(0.1)
        else:
            print(f"{tmp} is still in use, and is left there", file=sys.stderr)


def _convert_flagged_args(args: Sequence[str | Path], path_flags: Sequence[str]) -> list[str]:
    flag_set = set(path_flags)
    out: list[str] = []
    convert_next = False
    for item in args:
        s = os.fspath(item) if isinstance(item, Path) else str(item)
        if convert_next:
            out.append(to_windows_path(s))
            convert_next = False
            continue
        if s in flag_set:
            out.append(s)
            convert_next = True
            continue
        matched_eq = False
        for fl in flag_set:
            prefix = fl + "="
            if s.startswith(prefix):
                out.append(prefix + to_windows_path(s[len(prefix):]))
                matched_eq = True
                break
        if not matched_eq:
            out.append(s)
    return out


def run_windows_capture(
    program: str | Path,
    args: Sequence[str | Path] = (),
    *,
    out_dir: str | Path | None = None,
    out_flag: str = "--out",
    path_flags: Sequence[str] = (),
    cwd: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    force_private: bool = True,
    capture_output: bool = False,
    text: bool = False,
    check: bool = True,
    max_output_bytes: int | None = DEFAULT_MAX_OUTPUT_BYTES,
    normal_priority: bool = False,
) -> subprocess.CompletedProcess:
    """Run a trusted Windows capture/test executable from WSL or Windows with full tree teardown.

    Converts `program`, `out_dir`, and any values following `path_flags` to Windows paths when
    invoked from WSL, isolates the process on a private desktop (when `force_private=True`) inside
    a kill-on-close Job Object via `tools/private_desktop.py`, preserves exact exit codes (including
    124, 125, and 256), and raises `subprocess.TimeoutExpired` only on genuine timeouts.
    """
    valid_timeout = _validate_timeout(timeout)
    prog_raw = _validate_path_str(program)
    if max_output_bytes is not None and max_output_bytes <= 0:
        raise ValueError("max_output_bytes must be positive or None")

    # Keep program as WSL path if private_desktop needs to recognize .exe, or convert cleanly;
    # private_desktop.is_windows_exe checks suffix (.exe/.cmd/.bat) and converts WSL paths itself.
    cmd: list[str] = [prog_raw]
    cmd.extend(_convert_flagged_args(args, path_flags))
    if out_dir is not None:
        win_out = to_windows_path(out_dir)
        cmd.extend([out_flag, win_out])

    env_dict = None if env is None else dict(env)
    return private_desktop.run(
        cmd,
        cwd=cwd,
        env=env_dict,
        timeout=valid_timeout,
        capture_output=capture_output,
        text=text,
        check=check,
        force_private=force_private,
        max_output_bytes=max_output_bytes,
        normal_priority=normal_priority,
    )


def run_tree(
    command: Sequence[str | Path],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    cwd: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    capture_output: bool = False,
    text: bool = False,
    check: bool = True,
    max_output_bytes: int | None = DEFAULT_MAX_OUTPUT_BYTES,
    normal_priority: bool = False,
) -> subprocess.CompletedProcess:
    """Run a non-Windows command with bounded timeout and full descendant process-tree teardown.

    On POSIX/Linux, runs in a new session with PR_SET_PDEATHSIG(SIGKILL) and kills the entire
    process group in `finally` (covering normal exit, timeout, and cancellation). On Windows,
    delegates to `private_desktop.run` (Job Object kill-on-close).
    """
    valid_timeout = _validate_timeout(timeout)
    str_cmd = [os.fspath(c) if isinstance(c, Path) else str(c) for c in command]
    if not str_cmd:
        raise ValueError("command must not be empty")
    if max_output_bytes is not None and max_output_bytes <= 0:
        raise ValueError("max_output_bytes must be positive or None")
    env_dict = None if env is None else dict(env)
    return private_desktop.run(
        str_cmd,
        cwd=cwd,
        env=env_dict,
        timeout=valid_timeout,
        capture_output=capture_output,
        text=text,
        check=check,
        force_private=False,
        max_output_bytes=max_output_bytes,
        normal_priority=normal_priority,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="timeout in seconds")
    parser.add_argument("--out", type=str, default=None, help="output directory (converted to Windows path on WSL)")
    parser.add_argument("--out-flag", type=str, default="--out", help="flag name for --out (default: --out)")
    parser.add_argument("--path-flag", action="append", default=[], help="extra argument flag whose value is a path")
    parser.add_argument("--cwd", type=str, default=None, help="working directory")
    parser.add_argument("--no-private", action="store_true", help="allow default desktop instead of forcing private")
    parser.add_argument("--exit-code-file", type=str, default=None, help="write lossless integer exit code to this file")
    parser.add_argument("cmd", nargs=argparse.REMAINDER, help="command after --")
    args = parser.parse_args(argv)

    cmd = list(args.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.error("command is required after --")

    if args.exit_code_file:
        Path(args.exit_code_file).unlink(missing_ok=True)

    try:
        res = run_windows_capture(
            cmd[0],
            cmd[1:],
            out_dir=args.out,
            out_flag=args.out_flag,
            path_flags=args.path_flag,
            cwd=args.cwd,
            timeout=args.timeout,
            force_private=not args.no_private,
            check=False,
        )
        if args.exit_code_file:
            Path(args.exit_code_file).write_text(f"{res.returncode}\n", encoding="utf-8")
        # Guard against POSIX 8-bit exit truncation (e.g. Windows exit 256 -> 0).
        if res.returncode != 0 and (res.returncode & 0xFF) == 0:
            return 1
        return res.returncode
    except subprocess.TimeoutExpired:
        print(f"windows_capture: timed out after {args.timeout}s", file=sys.stderr)
        return 124
    except (ValueError, FileNotFoundError) as exc:
        print(f"windows_capture: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
