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
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import app_json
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
        safe_dir = str(sdk.resolve()).replace("\\", "/")
        if safe_dir.startswith("//"):
            safe_dir = f"%(prefix)/{safe_dir}"
        return subprocess.run(["git", "-c", f"safe.directory={safe_dir}", "-C", str(sdk), *arguments], capture_output=True, check=True, **more).stdout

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
    """Refuse any PE executable marked as a test-only build under out; fail closed on missing or unreadable entries."""
    root = Path(out)
    try:
        root_st = os.stat(root)
    except OSError as err:
        raise SystemExit(f"error: {root}: could not inspect output directory ({err})")
    if not stat.S_ISDIR(root_st.st_mode):
        raise SystemExit(f"error: {root}: output path is not a directory")

    visited_dirs = {(root_st.st_dev, root_st.st_ino)}
    queue = [(root, "")]
    while queue:
        current, rel_prefix = queue.pop(0)
        try:
            with os.scandir(current) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError as err:
            label = rel_prefix or str(root)
            raise SystemExit(f"error: {label}: could not inspect directory ({err})")
        for entry in entries:
            rel = f"{rel_prefix}/{entry.name}" if rel_prefix else entry.name
            try:
                st = os.stat(entry.path)
            except OSError as err:
                raise SystemExit(f"error: {rel}: could not inspect entry ({err})")
            if stat.S_ISDIR(st.st_mode):
                dir_key = (st.st_dev, st.st_ino)
                if dir_key not in visited_dirs:
                    visited_dirs.add(dir_key)
                    queue.append((Path(entry.path), rel))
            elif stat.S_ISREG(st.st_mode):
                try:
                    reason = check_imports.test_build_reason_from_file(entry.path)
                except OSError as err:
                    raise SystemExit(f"error: {rel}: could not inspect executable ({err})")
                if reason:
                    raise SystemExit(f"error: {rel}: {reason}")


def _prepare_cmake_file_api(out):
    """Request CMake File API codemodel-v2 so we know the exact executable artifacts of this build."""
    query = Path(out) / ".cmake" / "api" / "v1" / "query" / "client-im-app-build" / "codemodel-v2"
    query.parent.mkdir(parents=True, exist_ok=True)
    query.write_text("", encoding="utf-8")


def _current_build_executables(out):
    """Return {basename: Path} for every EXECUTABLE artifact produced by the current CMake build."""
    reply = Path(out) / ".cmake" / "api" / "v1" / "reply"
    indices = sorted(reply.glob("index-*.json"))
    if not indices:
        raise SystemExit(f"error: {out}: CMake File API reply index is missing")
    index = json.loads(indices[-1].read_text(encoding="utf-8"))
    client = index.get("reply", {}).get("client-im-app-build", {})
    codemodel_ref = client.get("codemodel-v2", {})
    codemodel_file = codemodel_ref.get("jsonFile")
    if not codemodel_file:
        raise SystemExit(f"error: {out}: CMake File API codemodel-v2 reply is missing")
    codemodel = json.loads((reply / codemodel_file).read_text(encoding="utf-8"))
    out_root = Path(out).resolve()
    artifacts = {}
    seen_lower = {}
    for cfg in codemodel.get("configurations", ()):
        for target_ref in cfg.get("targets", ()):
            tfile = target_ref.get("jsonFile")
            if not tfile:
                continue
            tdata = json.loads((reply / tfile).read_text(encoding="utf-8"))
            if tdata.get("type") != "EXECUTABLE":
                continue
            for art in tdata.get("artifacts", ()):
                rel = art.get("path")
                if not rel:
                    continue
                cand = Path(out) / rel
                base = cand.name
                low = base.lower()
                if low in seen_lower and seen_lower[low] != cand:
                    raise SystemExit(f"error: {out}: ambiguous executable artifact name {base!r}")
                seen_lower[low] = cand
                artifacts[base] = cand
    return artifacts, out_root


def verify_app_manifest(program, out, sdk=SDK):
    """Validate <program>/app.json and verify every declared executable's measured tier equals its declared tier."""
    manifest_path = Path(program) / "app.json"
    if not manifest_path.exists() and not manifest_path.is_symlink():
        return
    tiers_path = Path(sdk) / "abi" / "tiers.json"
    try:
        manifest = app_json.load_file(manifest_path, tiers_path=tiers_path)
    except app_json.AppJsonError as err:
        raise SystemExit(f"error: {err}") from None

    artifacts, out_root = _current_build_executables(out)
    errors = []
    for prog in app_json.program_entries(manifest):
        name = prog["name"]
        entry = prog["entry"]
        declared = prog["tier"]
        exe_path = artifacts.get(entry)
        if exe_path is None:
            errors.append(f"{name}: declared executable {entry} was not produced by the current build")
            continue
        try:
            resolved = exe_path.resolve(strict=True)
        except OSError as err:
            errors.append(f"{name}: declared executable {entry} is missing ({err})")
            continue
        if not resolved.is_relative_to(out_root):
            errors.append(f"{name}: declared executable {entry} resolves outside output directory {out_root}")
            continue
        try:
            st = os.stat(resolved)
        except OSError as err:
            errors.append(f"{name}: declared executable {entry} cannot be inspected ({err})")
            continue
        if not stat.S_ISREG(st.st_mode):
            errors.append(f"{name}: declared executable {entry} is not a regular file")
            continue
        try:
            data = resolved.read_bytes()
            measured, reasons = check_imports.measure_tier(data, tiers_path=tiers_path)
        except (OSError, ValueError, struct.error) as err:
            errors.append(f"{name}: {entry}: cannot measure tier ({err})")
            continue
        if measured is None:
            detail = "; ".join(reasons)
            errors.append(f"{name}: {entry}: executable is not measurable ({detail})")
            continue
        if measured > declared:
            offenders = check_imports.problems(data, declared, tiers_path=tiers_path)
            detail = "; ".join(offenders)
            errors.append(
                f"{name}: {entry}: measured tier {measured} is above declared tier {declared} ({detail})"
            )
        elif measured < declared:
            errors.append(
                f"{name}: {entry}: measured tier {measured} is below declared tier {declared}"
            )
    if errors:
        raise SystemExit("\n".join(f"error: {msg}" for msg in errors))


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
        _prepare_cmake_file_api(out)
        build(program, out, test=not args.no_test, definitions={"IMPOSSIBLE_SDK_DIR": SDK})
        refuse_test_builds(out)
        verify_app_manifest(program, out, sdk=SDK)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
