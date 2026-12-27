#!/usr/bin/env python3
"""Build and test a program that lives in its own repository.

    python <sdk>/tools/app_build.py <program folder> [--no-test] [--any-sdk]

The program's sdk.json names the SDK commit it is built with. When this checkout
is at another commit or has local changes, that commit is copied out of its
history once and used instead, so a program and the SDK can move separately. A
copy that no build took for seven days goes when a new one is made or once a day.
--any-sdk builds with this checkout as it is, for working on both at once.

Where the computer has a queue for heavy work (bosun), a program with more than one test file gets a short place for the build and one for each
test file, so that nobody waits an hour for a whole suite. Started with `bosun run` it is in one place already: there it is refused before anything is
built, and says the commands to give instead. A run that has to keep one place for everything says why: --in-one-place "<reason>". GitHub has no queue,
and there all of it runs at once.
"""
import argparse
import ast
import atexit
import contextlib
import fnmatch
import functools
import io
import json
import os
import posixpath
import re
import shlex
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
import app_json
import bootstrap
import check_imports
import workers
from build import build, test_environment

SDK = Path(__file__).resolve().parents[1]
KEEP = 7 * 24 * 3600  # seconds for which the cache keeps a copy of the SDK that no build takes
AT_ONCE = 10  # how many old copies go at a time, since a build waits for it
DAY = 24 * 3600  # seconds after which a cache is cleaned, also when no copy is new
LOCK = ".sdk-copies.lock"  # like the notes, where every version of this tool looks, since programs with several of them share a cache
OWN = ".sdk-copies"  # the folder of a cache with what is being deleted, and the time of the last cleaning
FEW = 1  # so many test files run in the place of the build
NO_TESTS = 5  # how unittest ends when it found none
PICTURES = "pictures-run"  # in the build folder: which run the list of pictures belongs to
_held = []  # the open notes of the copies that this process uses


def pinned(program):
    try:
        wanted = json.loads((program / "sdk.json").read_text(encoding="utf-8"))["commit"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"error: {program / 'sdk.json'} does not name a commit ({type(error).__name__})") from None
    if not isinstance(wanted, str) or not re.fullmatch(r"[0-9a-f]{40}", wanted):
        raise SystemExit(f"error: {program / 'sdk.json'}: the commit is not a full hash")
    return wanted


def sdk_of(program, args):
    return SDK if args.any_sdk else sdk_at(args.pin or pinned(program))


def _note(copy):
    """The file beside a copy whose time is that of the last build that took it. It is not in the copy, which has the files of its commit only."""
    return copy.with_name(f"{copy.name}.used")


def _take(copy):
    """Note that a build uses this copy now, and hold the note until this process and the ones that it hands the note to end, however they end.
    The caller has the lock of the cache. False when the note cannot be held: then nothing keeps another build from deleting the copy."""
    if _note(copy).is_symlink():
        return False
    try:
        held = open(_note(copy), "ab")  # Windows removes no file that Python has open
    except OSError:
        return False
    try:
        os.set_inheritable(held.fileno(), True)
        if os.name != "nt":
            import fcntl
            fcntl.flock(held, fcntl.LOCK_SH)
        os.utime(_note(copy))
    except OSError:
        held.close()
        return False
    _held.append(held)
    return True


def give_back():
    """Hold no copy any more. The end of the process does it too; a test does it before it deletes its cache."""
    while _held:
        _held.pop().close()


def _in_use(copy):
    if os.name == "nt":
        try:
            _note(copy).rename(_note(copy))
        except PermissionError:
            return True
        return False
    import fcntl
    with open(_note(copy), "rb") as note:
        try:
            fcntl.flock(note, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def _git(sdk):
    safe = str(sdk.resolve()).replace("\\", "/")
    safe = f"%(prefix)/{safe}" if safe.startswith("//") else safe
    return ["git", "-c", f"safe.directory={safe}", "-C", str(sdk)]


def _archive(commit, sdk):
    """The files of a commit in the history of an SDK, as a tar archive."""
    return subprocess.run([*_git(sdk), "archive", "--format=tar", commit], capture_output=True, check=True).stdout


def _files(archive):
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        return {m.name: bundle.extractfile(m).read() for m in bundle if m.isfile()}


@contextlib.contextmanager
def _alone(cache):
    """Hold the lock under which copies are made, taken and deleted. Gives False where there is none to have."""
    lock = bootstrap._DirLock(cache / LOCK, allow_readonly=True)
    try:
        for folder in (OWN, f"{OWN}/gone"):
            (cache / folder).mkdir(exist_ok=True)
            if (cache / folder).resolve() != cache.resolve() / folder:
                raise ValueError(f"{cache / folder} is a link")
        lock.__enter__()
    except (OSError, ValueError) as error:
        print(f"note: the copies of the SDK cannot be locked: {error}", file=sys.stderr)
    try:
        yield lock.handle is not None
    finally:
        lock.__exit__(None, None, None)


def _is_whole(copy, files, part=False):
    """Whether a copy holds these files, or only a part of them, and no others. Whoever imports a tool of the copy leaves compiled ones, which are
    no part of the commit."""
    there = {p.relative_to(copy).as_posix(): p for p in copy.rglob("*") if (p.is_symlink() or not p.is_dir()) and not (p.suffix == ".pyc" and p.parent.name == "__pycache__")}
    return (part or len(there) == len(files)) and set(there) <= set(files) and all(files[name] == path.read_bytes() for name, path in there.items())


def _drop_compiled(copy):
    for made in copy.rglob("__pycache__"):
        for one in made.glob("*.pyc"):
            one.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            made.rmdir()  # with something else in it, it stays, and the copy is not whole


def _copies(cache, sdk):
    """The folders of a cache that have the name of a commit in the history of this SDK. Nothing else in the cache is looked into or noted."""
    named = [p for p in cache.glob("sdk-*") if re.fullmatch(r"sdk-[0-9a-f]{40}", p.name) and p.is_dir() and p.resolve() == cache.resolve() / p.name]  # no link
    asked = subprocess.run([*_git(sdk), "cat-file", "--batch-check=%(objecttype)"], input="".join(f"{p.name[4:]}\n" for p in named), capture_output=True, text=True, check=True).stdout.splitlines()
    return [p for p, kind in zip(named, asked, strict=True) if kind == "commit"]


def _delete(copy):
    """Delete a copy that nobody has. It moves away in one step, so that no build finds a part of it."""
    gone = copy.parent / OWN / "gone"
    copy.rename(gone / copy.name)
    _note(copy).unlink()
    shutil.rmtree(gone / copy.name)


def _let_go(cache, sdk):
    """Delete the oldest copies that no build took for KEEP seconds, and only what the history of this SDK can make again. The caller has the
    lock of the cache. What cannot be deleted stays and takes no other's turn, and no build fails for it."""
    whole = functools.cache(lambda copy: _is_whole(copy, _files(_archive(copy.name[4:], sdk))))
    noted, gone = [], 0
    try:
        (cache / OWN / "cleaned").unlink(missing_ok=True)  # what stands here can be a link
        (cache / OWN / "cleaned").touch()
        for left in _copies(cache / OWN / "gone", sdk):  # a deletion that did not end
            with contextlib.suppress(OSError):
                if _is_whole(left, _files(_archive(left.name[4:], sdk)), part=True):
                    shutil.rmtree(left)
        for copy in _copies(cache, sdk):
            if _note(copy).is_symlink():
                continue
            if not _note(copy).is_file():  # from before there were notes: its time begins now
                _note(copy).touch()
            noted.append((_note(copy).stat().st_mtime, copy))
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"note: no old copy of the SDK is deleted now: {error}", file=sys.stderr)
        return
    noted.sort()
    newest = None
    for used, copy in noted:
        try:
            if gone == AT_ONCE or time.time() - used <= KEEP:
                break
            if _in_use(copy):
                continue
            if newest is None:  # the last whole one stays, whatever its age
                newest = next((other for _, other in reversed(noted) if whole(other)), copy)
            if copy == newest:
                break
            if not whole(copy):
                raise OSError("its files are not those of its commit")
            _delete(copy)
            gone += 1
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"note: the old copy {copy} stays: {error}", file=sys.stderr)


def _is_due(cache):
    try:
        return time.time() - (cache / OWN / "cleaned").lstat().st_mtime > DAY
    except OSError:
        return True


def _unpack(archive, target):
    """Make a copy in one step: nobody sees one that is not whole."""
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(Path(temp, "sdk"), filter="data")
        try:
            Path(temp, "sdk").rename(target)
        except OSError:
            if not target.is_dir():  # otherwise another build copied it first
                raise


def _of_its_own(archive, commit):
    """A copy for this process alone, which goes when it ends. For a cache in which none can be held."""
    folder = Path(tempfile.mkdtemp(prefix="impossible-"))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    _unpack(archive, folder / f"sdk-{commit}")
    return folder / f"sdk-{commit}"


def sdk_at(commit, sdk=SDK, cache=None):
    """A folder that holds the SDK at that commit: a copy from its history, compared file by file."""
    try:
        archive = _archive(commit, sdk)
    except OSError as error:
        raise SystemExit(f"error: git could not be started, so the pinned commit {commit} could not be read ({error})") from None
    except subprocess.CalledProcessError as error:
        said = error.stderr.decode("utf-8", "replace").strip().splitlines()[-1:]
        if "not a valid object name" in "".join(said) or "not a tree object" in "".join(said):
            raise SystemExit(f"error: {sdk} does not have the pinned commit {commit}: fetch it first") from None
        raise SystemExit(f"error: git could not read the pinned commit {commit} in {sdk}: {''.join(said) or f'it ended with {error.returncode}'}") from None
    target = (cache or bootstrap.tools_root()) / f"sdk-{commit}"
    target.parent.mkdir(parents=True, exist_ok=True)
    with _alone(target.parent) as alone:
        new = alone and not target.is_dir()
        held = alone and not new and _take(target)
        if new or alone and _is_due(target.parent):
            _let_go(target.parent, sdk)
        if new:
            _unpack(archive, target)
            held = _take(target)
    if not held:
        return _of_its_own(archive, commit)
    _drop_compiled(target)
    if not _is_whole(target, _files(archive)):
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
    """Request CMake File API codemodel-v2 safely inside out without following symlinks or truncating."""
    out_path = Path(out)
    out_path.mkdir(parents=True, exist_ok=True)
    out_root = out_path.resolve()
    cur = out_path
    for part in (".cmake", "api", "v1", "query", "client-im-app-build"):
        cur = cur / part
        if cur.is_symlink():
            raise SystemExit(f"error: {cur}: CMake File API path must not be a symlink")
        if cur.exists():
            if not cur.is_dir() or not cur.resolve().is_relative_to(out_root):
                raise SystemExit(f"error: {cur}: CMake File API path must be a directory inside {out_root}")
        else:
            cur.mkdir()
    query = cur / "codemodel-v2"
    if query.is_symlink():
        raise SystemExit(f"error: {query}: CMake File API query must not be a symlink")
    if query.exists() and (not query.is_file() or not query.resolve().is_relative_to(out_root)):
        raise SystemExit(f"error: {query}: CMake File API query must be a regular file inside {out_root}")
    flags = os.O_CREAT | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(query, flags, 0o644)
    except OSError as err:
        raise SystemExit(f"error: {query}: cannot create CMake File API query ({err})") from None
    os.close(fd)


def _read_json_reply(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise SystemExit(f"error: {path}: cannot read CMake File API reply ({err})") from None
    if not isinstance(data, dict):
        raise SystemExit(f"error: {path}: CMake File API reply root must be a JSON object")
    return data


def _norm_graph_path(rel):
    """Normalize a CMake/Ninja build-graph relative path (separators and dot segments, preserving exact graph case)."""
    return posixpath.normpath(rel.replace("\\", "/"))


def _default_built_outputs(out):
    """Return host-normalized relative paths of all targets built by Ninja's default 'all' target."""
    ninja_comp = next((p for p in bootstrap.components() if p["name"] == "ninja"), None)
    if ninja_comp is None:
        raise SystemExit("error: ninja component is missing from toolchain.json")
    ninja = str(bootstrap.home(ninja_comp) / ninja_comp["probe"])
    try:
        res = subprocess.run(
            [ninja, "-C", str(out), "-t", "inputs", "-0", "-E", "all"],
            capture_output=True, text=True, check=True,
        )
    except (OSError, subprocess.CalledProcessError) as err:
        raise SystemExit(f"error: {out}: cannot query Ninja default build targets ({err})") from None
    return {_norm_graph_path(entry) for entry in res.stdout.split("\0") if entry}


def _current_build_executables(out):
    """Return ({basename_lower: [(Path, target_name), ...]}, out_root, has_sdk) for EXECUTABLE artifacts built by default 'all'."""
    reply = Path(out) / ".cmake" / "api" / "v1" / "reply"
    try:
        indices = sorted(reply.glob("index-*.json"))
    except OSError as err:
        raise SystemExit(f"error: {reply}: cannot list CMake File API replies ({err})") from None
    if not indices:
        raise SystemExit(f"error: {out}: CMake File API reply index is missing")
    index = _read_json_reply(indices[-1])
    reply_obj = index.get("reply")
    client = reply_obj.get("client-im-app-build") if isinstance(reply_obj, dict) else None
    codemodel_ref = client.get("codemodel-v2") if isinstance(client, dict) else None
    codemodel_file = codemodel_ref.get("jsonFile") if isinstance(codemodel_ref, dict) else None
    if not isinstance(codemodel_file, str) or not codemodel_file:
        raise SystemExit(f"error: {out}: CMake File API codemodel-v2 reply is missing")
    codemodel = _read_json_reply(reply / codemodel_file)
    configs = codemodel.get("configurations")
    if not isinstance(configs, list):
        raise SystemExit(f"error: {reply / codemodel_file}: CMake File API configurations must be a list")
    built_all = _default_built_outputs(out)
    out_root = Path(out).resolve()
    artifacts = {}
    has_sdk = False
    for cfg in configs:
        if not isinstance(cfg, dict):
            continue
        targets = cfg.get("targets", ())
        if not isinstance(targets, list):
            continue
        for target_ref in targets:
            tfile = target_ref.get("jsonFile") if isinstance(target_ref, dict) else None
            if not isinstance(tfile, str) or not tfile:
                continue
            tdata = _read_json_reply(reply / tfile)
            tname = tdata.get("name")
            if tname == "ImpossibleSDK":
                has_sdk = True
            if tdata.get("type") != "EXECUTABLE":
                continue
            if not isinstance(tname, str) or not tname:
                continue
            arts = tdata.get("artifacts", ())
            if not isinstance(arts, list):
                continue
            for art in arts:
                rel = art.get("path") if isinstance(art, dict) else None
                if not isinstance(rel, str) or not rel:
                    continue
                if _norm_graph_path(rel) not in built_all:
                    continue
                cand = Path(out) / rel
                low = cand.name.lower()
                bucket = artifacts.setdefault(low, [])
                item = (cand, tname)
                if item not in bucket:
                    bucket.append(item)
    return artifacts, out_root, has_sdk


def _load_target_parts(out, out_root, target_name, *, required):
    """Read (linked_parts, is_link_verified) for target_name from <out>/.im-parts/targets.txt."""
    parts_dir = Path(out) / ".im-parts"
    if parts_dir.is_symlink():
        raise SystemExit(f"error: {parts_dir}: parts record directory must not be a symlink")
    parts_file = parts_dir / "targets.txt"
    if not parts_file.exists() and not parts_file.is_symlink():
        if required:
            raise SystemExit(f"error: {parts_file}: missing required target parts record for SDK build")
        return (), False
    if parts_file.is_symlink():
        raise SystemExit(f"error: {parts_file}: parts record must not be a symlink")
    try:
        resolved = parts_file.resolve(strict=True)
    except OSError as err:
        raise SystemExit(f"error: {parts_file}: cannot resolve parts record ({err})") from None
    if not resolved.is_relative_to(out_root):
        raise SystemExit(f"error: {parts_file}: parts record resolves outside output directory {out_root}")
    try:
        return check_imports.read_target_parts_info(resolved, target_name)
    except ValueError as err:
        raise SystemExit(f"error: {err}") from None


def verify_app_manifest(program, out, sdk=SDK):
    """Validate <program>/app.json and verify every declared executable's measured tier equals its declared tier.
    Returns each program with its executable and the bytes of it."""
    manifest_path = Path(program) / "app.json"
    if not manifest_path.exists() and not manifest_path.is_symlink():
        return []
    tiers_path = Path(sdk) / "abi" / "tiers.json"
    parts_path = Path(sdk) / "parts.json"
    try:
        manifest = app_json.load_file(manifest_path, tiers_path=tiers_path)
    except app_json.AppJsonError as err:
        raise SystemExit(f"error: {err}") from None

    artifacts, out_root, has_sdk = _current_build_executables(out)
    errors, built = [], []
    for prog in app_json.program_entries(manifest):
        name = prog["name"]
        entry = prog["entry"]
        declared = prog["tier"]
        matches = artifacts.get(entry.lower(), [])
        if not matches:
            errors.append(f"{name}: declared executable {entry} was not produced by the current build")
            continue
        if len(matches) > 1:
            joined = ", ".join(str(p) for p, _ in matches)
            errors.append(f"{name}: declared executable {entry} is ambiguous across multiple build outputs ({joined})")
            continue
        exe_path, target_name = matches[0]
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
        raw_parts, is_link_verified = _load_target_parts(out, out_root, target_name, required=has_sdk)
        linked_parts = list(raw_parts)
        try:
            data = resolved.read_bytes()
            receipt_parts = check_imports.read_link_receipt_parts(
                Path(out) / ".objects", out, resolved, data, required=is_link_verified
            )
            for p_name in receipt_parts:
                if p_name not in linked_parts:
                    linked_parts.append(p_name)
            measured, reasons = check_imports.measure_tier(
                data,
                tiers_path=tiers_path,
                parts=linked_parts,
                parts_path=parts_path,
            )
        except (OSError, ValueError, struct.error) as err:
            errors.append(f"{name}: {entry}: cannot measure tier ({err})")
            continue
        built.append((prog, resolved, data))
        if measured is None:
            detail = "; ".join(reasons)
            errors.append(f"{name}: {entry}: executable is not measurable ({detail})")
            continue
        if measured > declared:
            offenders = check_imports.problems(
                data,
                declared,
                tiers_path=tiers_path,
                parts=linked_parts,
                parts_path=parts_path,
            )
            detail = "; ".join(offenders)
            errors.append(
                f"{name}: {entry}: measured tier {measured} is above declared tier {declared} ({detail}): write \"tier\": {measured} for it in app.json, or take out what needs it"
            )
        elif measured < declared:
            errors.append(
                f"{name}: {entry}: measured tier {measured} is below declared tier {declared}"
            )
    if errors:
        raise SystemExit("\n".join(f"error: {msg}" for msg in errors))
    return built


def opens_window(data):
    """True for a program without a console (PE subsystem 2) that names CreateWindowEx, as an import or as a text to look up."""
    subsystem = int.from_bytes(data[0x3C:0x40], "little") + 24 + 68
    return data[subsystem:subsystem + 2] == b"\2\0" and b"CreateWindowEx" in data


def hold_limits(built, out, program=None):
    """Measure every program with a window and stop the build when one is above a limit of its app.json."""
    import private_desktop
    import program_limits
    errors = []
    named = {exe for _, exe, _ in built}
    aids = Path(out) / ".im-parts/not-shipped.txt"
    aids = set(aids.read_text(encoding="utf-8").split()) if aids.exists() else set()
    others = sorted(path for path in Path(out).resolve().rglob("*.exe") if "CMakeFiles" not in path.parts
                    and path not in named and path.name not in aids and opens_window(path.read_bytes()))
    if others:
        raise SystemExit(f"error: {', '.join(path.name for path in others)}: a program with a window needs its limits in app.json, "
                         "or NOT_SHIPPED in its impossible_add_program when it is an aid of the tests")
    # One that says no_window is started too, whatever its file looks like.
    windows = [(prog, exe) for prog, exe, data in built if opens_window(data) or "no_window" in (prog.get("limits") or {})]
    for prog, exe in windows:
        missing = app_json.missing_limits(prog.get("limits"))
        if missing:
            errors.append(f"{prog['name']}: app.json: limits: missing {', '.join(missing)}. "
                          f"python {Path(program_limits.__file__).name} {exe.name} --suggest prints them all")
    if windows and not errors and not (os.name == "nt" or private_desktop._is_wsl()):
        print("limits of speed and resources: not measured, this computer runs no Windows programs", flush=True)
        return
    if windows and not errors:
        try:
            with program_limits.on_windows({prog.get("entry", exe.name): exe for prog, exe, _ in built}, program) as package:
                for prog, exe in windows:
                    try:
                        faults, result = program_limits.hold(package[prog.get("entry", exe.name)], prog["limits"])
                    except program_limits.NotMeasured as why:
                        errors.append(f"{prog['name']}: not measured: {why}")
                        continue
                    print(f"{prog['name']}: " + ", ".join(program_limits.said(result, name) for name in prog["limits"] if name in result), flush=True)
                    errors += [f"{prog['name']}: {fault}" for fault in faults]
        except program_limits.NotMeasured as why:
            errors.append(f"not measured: {why}")
    if errors:
        raise SystemExit("\n".join(f"error: {msg}" for msg in errors))


def hold_pages(program, out, pictures=True):
    """Refuse a program whose README, pictures or website say something else than app.json and the program do."""
    described = program / "app.json"  # a program without one says nothing that could be old
    if not described.exists() or "page" not in json.loads(described.read_text(encoding="utf-8")):
        return
    import private_desktop
    import program_pages
    try:
        old, _ = program_pages.check(program, built=out, pictures=pictures and (os.name == "nt" or private_desktop._is_wsl()))
    except program_pages.NotLooked as error:
        raise SystemExit(f"error: {error}")
    if old:
        raise SystemExit("\n".join(f"error: {fault}" for fault in old))


def hold_source(out, built):
    """Refuse a program that ships and was compiled from a file that names a Windows header."""
    import source_check
    targets = [Path(path).resolve().relative_to(Path(out).resolve()).as_posix() for _, path, _ in built]
    if not targets:
        return
    files, read, said = source_check.compiled(out, targets)
    layer = [SDK / path for path in json.loads((SDK / "parts.json").read_text(encoding="utf-8"))["windows_layer"]]
    faults, _ = source_check.check(files, layer, read=read, said=said)
    if faults:
        raise SystemExit("\n".join(f"error: {fault}" for fault in faults))


def _command(program, args, *more):
    return [sys.executable, "-B", str(Path(__file__).resolve()), str(program), *(["--any-sdk"] if args.any_sdk else ["--pin", args.pin] if args.pin else []),
            *(["--out", str(args.out.resolve())] if args.out else []), *more]


def _typed(command, windows=os.name == "nt"):
    """A command as a person gives it to a shell: PowerShell on Windows, where a name in quotes is only run behind an &."""
    if not windows:
        return shlex.join(command)
    line = " ".join(part if re.fullmatch(r"[\w./\\:=-]+", part) else "'" + part.replace("'", "''") + "'" for part in command)
    return f"& {line}" if line.startswith("'") else line


def _knows(sdk, option):
    """Whether the app_build.py of a pinned SDK has this option: an older one has not."""
    return f'"{option}"' in (sdk / "tools/app_build.py").read_text(encoding="utf-8")


def _says_its_tests(begins):
    """Whether the __init__.py of a test package may bring tests or a word on them: anything but a description, names like __all__ and whole modules."""
    def silent(step):
        if isinstance(step, ast.Expr):
            return isinstance(step.value, ast.Constant)
        if isinstance(step, ast.Assign):
            return all(isinstance(name, ast.Name) and re.fullmatch(r"__\w+__", name.id) for name in step.targets)
        return isinstance(step, ast.Import) and all(name.asname != "load_tests" for name in step.names)
    try:
        return not all(silent(step) for step in ast.parse(begins.read_bytes()).body)
    except (SyntaxError, ValueError):
        return True  # its part shows what is wrong with it


def test_parts(program):
    """The parts of a whole run, as paths from the folder of the tests, each with the test files that it runs."""
    tests, parts = program / "tests", {}
    for folder, inner, names in os.walk(tests):
        inner[:] = [name for name in inner if (Path(folder) / name / "__init__.py").is_file()]
        # As unittest's own discovery picks them: a name that can be imported, by a pattern that knows no capitals on Windows.
        files = [(Path(folder) / name).relative_to(tests).as_posix() for name in names if fnmatch.fnmatch(name, "test*.py") and re.fullmatch(r"\w+\.py", name, re.IGNORECASE)]
        begins = Path(folder) / "__init__.py"
        whole = next((part for part in parts if part.endswith("/__init__.py") and tests / part in [above / "__init__.py" for above in begins.parents]), None)
        if whole is None and folder != str(tests) and _says_its_tests(begins):  # one part with all below it: only unittest itself knows which tests such a package says that it has
            whole = begins.relative_to(tests).as_posix()
        if whole:
            parts.setdefault(whole, []).extend(files)
        else:
            parts.update((name, [name]) for name in files)
    return dict(sorted(parts.items()))


def _hold_pointer(program):
    import pointer_rules
    moves = pointer_rules.check(program)
    if moves:
        raise SystemExit("\n".join(f"error: {line}" for line in moves))


def run_test_file(program, out, sdk, name):
    """Run one test file of a program that is built already. The exit code of its tests."""
    import private_desktop
    _hold_pointer(program)
    pictures = out / PICTURES
    run = {"IMPOSSIBLE_VISUAL_DUMP_RUN_ID": pictures.read_text(encoding="utf-8")} if pictures.is_file() else {}
    env, _ = test_environment(out, sdk)
    env = {**env, **run, **{key: value for key, value in os.environ.items() if key in run}}
    # By its own name and not by a pattern, which would take each file of that name in every package.
    begin = "import sys, unittest; sys.path.insert(0, sys.argv.pop(1)); unittest.main(module=None)"
    package = name.endswith("/__init__.py")
    what = ["discover", "-s", str((program / "tests" / name).parent), "-t", str(program / "tests")] if package else [name[:-3].replace("/", ".")]
    command = [sys.executable, "-B", "-c", begin, str(program / "tests"), *what, "-v"]
    if os.name == "nt" and private_desktop.should_use_private_desktop(env):
        return private_desktop.run(command, env=env, timeout=None).returncode
    return subprocess.run(command, env=env).returncode


def after_tests(program, out, sdk):
    """What a whole run looks at once the tests have passed: the limits, and the pages with their pictures."""
    if sdk == SDK:
        hold_limits(verify_app_manifest(program, out, sdk=SDK), out, program)
        hold_pages(program, out)
        return
    tool = sdk / "tools/app_build.py"
    if _knows(sdk, "--only-limits"):
        subprocess.run([sys.executable, "-B", str(tool), str(program), "--any-sdk", "--out", str(out), "--only-limits"], check=True, close_fds=False)
    look = "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import app_build; hold = getattr(app_build, 'hold_pages', None); hold and hold(*map(pathlib.Path, sys.argv[2:]))"
    subprocess.run([sys.executable, "-B", "-c", look, str(tool.parent), str(program), str(out)], check=True, close_fds=False)


def in_short_places(program, out, sdk, files, args):
    """Build, run each test file and measure, each in a place of its own of the queue. 1 when a test failed."""
    _hold_pointer(program)
    subprocess.run(_command(program, args, "--no-test"), check=True, close_fds=False)
    failed, empty = [], 0
    for name in files:
        print(f"\n==== {name}", flush=True)
        code = subprocess.run(_command(program, args, "--test-file", name), close_fds=False).returncode
        if code == NO_TESTS:
            empty += 1  # a whole run finds the file too, and minds only when no file has a test
        elif code:
            failed.append(name)
    if failed:
        print(f"\nerror: {len(failed)} of {len(files)} test files failed: {', '.join(failed)}", file=sys.stderr, flush=True)
        return 1
    if empty == len(files):
        print("\nerror: no test file has a test", file=sys.stderr, flush=True)
        return NO_TESTS
    subprocess.run(_command(program, args, "--after-tests"), check=True, close_fds=False)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("program", type=Path)
    parser.add_argument("--no-test", action="store_true")
    parser.add_argument("--skip-pages", action="store_true", help="skip hold_pages() during a --no-test capture build before repair runs full proof")
    parser.add_argument("--only-limits", action="store_true", help="measure the programs that are built already")
    parser.add_argument("--any-sdk", action="store_true")
    parser.add_argument("--in-one-place", metavar="REASON", help="keep one place of the computer's queue for the build and the whole suite, and say why")
    parser.add_argument("--test-file", metavar="NAME", help="run one test file of a program that is built already, named from its folder of tests")
    parser.add_argument("--pin", metavar="COMMIT", help="the SDK to use in place of the one that sdk.json names")
    parser.add_argument("--after-tests", action="store_true", help="what a whole run looks at once the tests have passed: the limits, and the pages with their pictures")
    parser.add_argument("--out", type=Path, help="build folder (default <program>/build/<host>)")
    args = parser.parse_args()
    if args.skip_pages and not args.no_test:
        raise SystemExit("error: --skip-pages requires --no-test")
    if args.in_one_place is not None and not args.in_one_place.strip():
        raise SystemExit("error: --in-one-place needs a reason")
    program = args.program.resolve()
    out = (args.out or program / "build" / bootstrap.host()).resolve()
    part = args.only_limits or args.after_tests or args.test_file or args.no_test
    files = {} if part or args.in_one_place or not (workers.has_a_queue() or workers.is_in_a_place()) else test_parts(program)
    count = sum(max(1, len(inside)) for inside in files.values())  # a package whose own file holds the tests is one too
    if count > FEW:
        args.pin = None if args.any_sdk else args.pin or pinned(program)  # one for all parts, whatever sdk.json says while one waits for its turn
        if workers.is_in_a_place():
            parts = [_typed(["bosun", "run", "--", *_command(program, args, *part)]) for part in (["--no-test"], *(["--test-file", name] for name in files), ["--after-tests"])]
            raise SystemExit(f"error: the {count} test files of {program.name} would hold one place of the shared queue all together. Give each part a place of its own: "
                             "the build, each test file that the change touches (or `bosun suite` for all of them on another computer), and at the end what is measured:\n"
                             + "".join(f"    {part}\n" for part in parts) +
                             "What has to keep one place for everything says why: --in-one-place \"<reason>\"")
        return in_short_places(program, out, sdk_of(program, args), list(files), args)
    if not args.only_limits:  # measured on programs that are built already
        workers.take_a_place()
    sdk = sdk_of(program, args)
    if args.test_file:
        parts = test_parts(program)
        if args.test_file not in parts and not any(args.test_file in files for files in parts.values()):
            raise SystemExit(f"error: {program.name} has no test file {args.test_file}")
        return run_test_file(program, out, sdk, args.test_file)
    if args.after_tests:
        after_tests(program, out, sdk)
    elif sdk != SDK:
        print(f"Impossible SDK {sdk.name}", flush=True)
        forward_skip_pages = args.skip_pages and _knows(sdk, "--skip-pages")
        del_cmd = [sys.executable, "-B", str(sdk / "tools/app_build.py"), str(program), "--any-sdk", "--out", str(out),
                   *(["--no-test"] if args.no_test else []), *(["--skip-pages"] if forward_skip_pages else []),
                   *(["--only-limits"] if args.only_limits else []),
                   *(["--in-one-place", args.in_one_place] if args.in_one_place and _knows(sdk, "--in-one-place") else [])]
        del_env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        import private_desktop
        if not args.no_test and os.name == "nt" and private_desktop.should_use_private_desktop(del_env):
            private_desktop.run(del_cmd, check=True, env=del_env, timeout=None)
        else:
            subprocess.run(del_cmd, check=True, env=del_env, close_fds=False)  # it holds the copy too, should this process end before it
    elif args.only_limits:
        hold_limits(verify_app_manifest(program, out, sdk=SDK), out, program)
    else:
        _prepare_cmake_file_api(out)
        build(program, out, test=not args.no_test, definitions={"IMPOSSIBLE_SDK_DIR": SDK})
        built = verify_app_manifest(program, out, sdk=SDK)
        hold_source(out, built)
        if not args.no_test:
            hold_limits(built, out, program)
        if not args.skip_pages:
            hold_pages(program, out, pictures=not args.no_test)
    refuse_test_builds(out)
    if args.no_test:  # a build begins a list of pictures, and each test file of it adds its own
        (out / PICTURES).write_text(uuid.uuid4().hex, encoding="utf-8")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
