#!/usr/bin/env python3
"""Build and test a program that lives in its own repository.

    python <sdk>/tools/app_build.py <program folder> [--no-test] [--any-sdk]

The program's sdk.json names the SDK commit it is built with. When this checkout
is at another commit or has local changes, that commit is copied out of its
history once and used instead, so a program and the SDK can move separately.
--any-sdk builds with this checkout as it is, for working on both at once.
"""
import argparse
import io
import json
import os
import re
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import bootstrap
import check_imports
from build import build

SDK = Path(__file__).resolve().parents[1]


def pinned(program):
    try:
        wanted = json.loads((program / "sdk.json").read_text(encoding="utf-8"))["commit"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"error: {program / 'sdk.json'} does not name a commit ({type(error).__name__})") from None
    if not isinstance(wanted, str) or not re.fullmatch(r"[0-9a-f]{40}", wanted):
        raise SystemExit(f"error: {program / 'sdk.json'}: the commit is not a full hash")
    return wanted


def sdk_at(commit, sdk=SDK, cache=None):
    """A folder that holds the SDK at that commit: a copy from its history, compared file by file."""
    def git(*arguments, **more):
        return subprocess.run(["git", "-C", str(sdk), *arguments], capture_output=True, check=True, **more).stdout

    try:
        archive = git("archive", "--format=tar", commit)
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit(f"error: {sdk} does not have the pinned commit {commit}: fetch it first") from None
    target = (cache or bootstrap.tools_root()) / f"sdk-{commit}"
    if not target.is_dir():
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
                bundle.extractall(Path(temp, "sdk"), filter="data")
            try:
                Path(temp, "sdk").rename(target)
            except OSError:
                if not target.is_dir():  # otherwise another build copied it first
                    raise
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        files = {m.name: bundle.extractfile(m).read() for m in bundle if m.isfile()}
    there = {p.relative_to(target).as_posix(): p for p in target.rglob("*") if not p.is_dir()}
    if set(there) != set(files) or any(there[name].read_bytes() != data for name, data in files.items()):
        raise SystemExit(f"error: {target} is not the SDK at that commit: delete it and build again")
    return target


def refuse_test_builds(out):
    """Refuse any executable marked as a test-only build under out; fail closed on unreadable entries."""
    root = Path(out)
    if not root.exists():
        return
    if not root.is_dir():
        raise SystemExit(f"error: {root}: output path is not a directory")

    def _on_walk_error(err):
        bad = Path(err.filename) if err.filename else root
        try:
            label = bad.relative_to(root).as_posix()
        except ValueError:
            label = str(bad)
        raise SystemExit(f"error: {label}: could not inspect directory ({err})")

    visited_dirs = set()
    queue = [root]
    while queue:
        current = queue.pop(0)
        try:
            st = os.stat(current)
        except OSError as err:
            try:
                label = current.relative_to(root).as_posix()
            except ValueError:
                label = str(current)
            raise SystemExit(f"error: {label}: could not inspect directory ({err})")
        dir_key = (st.st_dev, st.st_ino)
        if dir_key in visited_dirs:
            continue
        visited_dirs.add(dir_key)
        for dirpath, dirnames, filenames in os.walk(current, followlinks=False, onerror=_on_walk_error):
            dirnames.sort()
            filenames.sort()
            dp = Path(dirpath)
            for dname in list(dirnames):
                child = dp / dname
                if child.is_symlink():
                    dirnames.remove(dname)
                    queue.append(child)
            for fname in filenames:
                exe = dp / fname
                if exe.suffix.lower() != ".exe":
                    continue
                rel = exe.relative_to(root).as_posix()
                try:
                    data = exe.read_bytes()
                except OSError as err:
                    raise SystemExit(f"error: {rel}: could not inspect executable ({err})")
                try:
                    reason = check_imports.test_build_reason(data)
                except (ValueError, struct.error):
                    continue
                if reason:
                    raise SystemExit(f"error: {rel}: {reason}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("program", type=Path)
    parser.add_argument("--no-test", action="store_true")
    parser.add_argument("--any-sdk", action="store_true")
    parser.add_argument("--out", type=Path, help="build folder (default <program>/build/<host>)")
    args = parser.parse_args()
    program = args.program.resolve()
    out = (args.out or program / "build" / bootstrap.host()).resolve()
    sdk = SDK if args.any_sdk else sdk_at(pinned(program))
    if sdk != SDK:
        print(f"Impossible SDK {sdk.name}", flush=True)
        subprocess.run([sys.executable, "-B", str(sdk / "tools/app_build.py"), str(program), "--any-sdk", "--out", str(out),
                        *(["--no-test"] if args.no_test else [])],
                       check=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    else:
        build(program, out, test=not args.no_test, definitions={"IMPOSSIBLE_SDK_DIR": SDK})
    refuse_test_builds(out)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
