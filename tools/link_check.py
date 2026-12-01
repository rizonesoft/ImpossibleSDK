#!/usr/bin/env python3
"""Record build-produced objects/archives in objects.json and gate shipping links. Stdlib only."""
import argparse
import errno
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True

_LOCK_TIMEOUT_S = 60.0
_THIN_ARCHIVE_MAGIC = b"!<thin>\n"
_ARCHIVE_MAGIC = b"!<arch>\n"
_OBJECT_EXTS = frozenset({".o", ".obj", ".res", ".a", ".lib"})
_VALUE_FLAGS_COMPILE = frozenset({
    "-o", "-I", "-isystem", "-iquote", "-include", "-imacros", "-D", "-U",
    "-MF", "-MT", "-MQ", "-x", "-target", "-arch", "-Xclang", "-mllvm",
    "-fmodule-file", "-fprebuilt-module-path", "--output", "--input",
    "-O", "-F", "-J",
})
_VALUE_FLAGS_LINK_SKIP = frozenset({
    "-o", "-MF", "-MT", "-MQ", "-target", "-arch", "-m", "-e", "-u",
    "--entry", "--undefined", "--out-implib", "--output-def", "--Map", "-Map",
    "--major-image-version", "--minor-image-version", "--subsystem",
    "--stack", "--heap", "--image-base", "--section-alignment", "--file-alignment",
    "-fuse-ld", "-B",
})


class LinkCheckError(ValueError):
    """Raised when a link input or build artifact violates the build-here boundary."""


class _FileLock:
    """Interprocess file lock serializing objects.json publication across parallel Ninja jobs."""

    def __init__(self, lock_path):
        self.lock_path = Path(lock_path)
        self.handle = None

    def __enter__(self):
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = open(self.lock_path, "a+b")
        if os.name == "nt":
            import msvcrt
            self.handle.seek(0)
            if self.lock_path.stat().st_size == 0:
                self.handle.write(b"\0")
                self.handle.flush()
                self.handle.seek(0)
            deadline = time.monotonic() + _LOCK_TIMEOUT_S
            while True:
                try:
                    msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as err:
                    if err.errno not in (errno.EACCES, errno.EDEADLK, errno.EAGAIN):
                        self.handle.close()
                        self.handle = None
                        raise LinkCheckError(f"could not lock {self.lock_path}: {err}") from err
                    if time.monotonic() >= deadline:
                        self.handle.close()
                        self.handle = None
                        raise LinkCheckError(f"timed out waiting for lock {self.lock_path}") from err
                    time.sleep(0.05)
        else:
            import fcntl
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.handle is not None:
            try:
                if os.name == "nt":
                    import msvcrt
                    self.handle.seek(0)
                    msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            finally:
                self.handle.close()
                self.handle = None


def _sha256_file(path):
    try:
        with open(path, "rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()
    except OSError as err:
        raise LinkCheckError(f"{path}: could not read file ({err})") from err


def _atomic_write_text(path, text):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    if target.is_file():
        try:
            if target.read_bytes() == data:
                return
        except OSError:
            pass
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _tokenize_rsp(text):
    """Parse a compiler/linker response file on Linux or Windows."""
    if os.name == "nt":
        # Windows response files use double-quote grouping without backslash-escaping normal path separators.
        tokens = []
        buf = []
        in_quote = False
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if ch == '"':
                if in_quote and i + 1 < n and text[i + 1] == '"':
                    buf.append('"')
                    i += 2
                    continue
                in_quote = not in_quote
                i += 1
            elif ch.isspace() and not in_quote:
                if buf:
                    tokens.append("".join(buf))
                    buf = []
                i += 1
            else:
                buf.append(ch)
                i += 1
        if in_quote:
            raise LinkCheckError("unterminated quote in response file")
        if buf:
            tokens.append("".join(buf))
        return tokens
    try:
        return shlex.split(text, posix=True)
    except ValueError as err:
        raise LinkCheckError(f"malformed response file: {err}") from err


def expand_args(args, cwd, _seen=None):
    """Recursively expand @response files with cycle detection and fail-closed I/O."""
    seen = set() if _seen is None else _seen
    out = []
    for arg in args:
        if arg.startswith("@") and len(arg) > 1:
            rsp_raw = arg[1:]
            rsp_path = (Path(cwd) / rsp_raw).resolve()
            if rsp_path in seen:
                raise LinkCheckError(f"cyclic response file: {rsp_raw}")
            try:
                content = rsp_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as err:
                raise LinkCheckError(f"could not read response file {rsp_raw}: {err}") from err
            nested = _tokenize_rsp(content)
            out.extend(expand_args(nested, cwd, seen | {rsp_path}))
        else:
            out.append(arg)
    return out


def _strip_root_prefix(abs_path):
    """Return the path components without leading drive/root for normalizing CMake embedded host paths."""
    p = Path(abs_path).resolve()
    parts = list(p.parts)
    if parts and (parts[0] in ("/", "\\") or parts[0].endswith((":\\", ":/"))):
        parts = parts[1:]
    return "/".join(parts)


def _normalize_logical_rel(real_rel, *, source_dir=None, sdk_dir=None, runtimes_dir=None):
    """Replace any host-specific absolute path segments embedded in CMake object paths with logical tokens."""
    text = real_rel.replace("\\", "/")
    replacements = []
    if runtimes_dir:
        replacements.append((_strip_root_prefix(runtimes_dir), "<llvm-runtimes>"))
    if sdk_dir:
        replacements.append((_strip_root_prefix(sdk_dir), "<sdk>"))
    if source_dir:
        replacements.append((_strip_root_prefix(source_dir), "<src>"))
    # Longest prefix first so nested directories (e.g. build/llvm-runtimes inside sdk) map cleanly.
    replacements.sort(key=lambda item: len(item[0]), reverse=True)
    for host_seg, token in replacements:
        if host_seg and host_seg in text:
            text = text.replace(host_seg, token)
    return text


def _normalize_source(src_path, *, cwd, source_dir=None, sdk_dir=None, runtimes_dir=None):
    p = (Path(cwd) / src_path).resolve()
    roots = []
    if runtimes_dir:
        roots.append((Path(runtimes_dir).resolve(), "llvm-runtimes"))
    if sdk_dir:
        roots.append((Path(sdk_dir).resolve(), "sdk"))
    if source_dir:
        roots.append((Path(source_dir).resolve(), ""))
    roots.sort(key=lambda item: len(str(item[0])), reverse=True)
    for base, prefix in roots:
        try:
            rel = p.relative_to(base).as_posix()
            return f"{prefix}/{rel}" if prefix else rel
        except ValueError:
            continue
    return p.as_posix()


def _receipt_path(objects_dir, real_rel):
    key = hashlib.sha256(real_rel.encode("utf-8")).hexdigest()[:24]
    return Path(objects_dir) / f"{key}.json"


def _real_rel_in_build(file_path, build_dir, cwd):
    bdir = Path(build_dir).resolve()
    fp = (Path(cwd) / file_path).resolve()
    try:
        return fp.relative_to(bdir).as_posix(), fp
    except ValueError:
        return None, fp


def _load_receipts(objects_dir, build_dir):
    """Load valid receipts from objects_dir, pruning entries whose files no longer exist on disk."""
    odir = Path(objects_dir)
    bdir = Path(build_dir).resolve()
    by_real = {}
    if not odir.is_dir():
        return by_real
    for item in sorted(odir.glob("*.json")):
        try:
            rec = json.loads(item.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        real_rel = rec.get("real_rel")
        if not isinstance(real_rel, str) or not real_rel:
            continue
        disk_path = bdir / real_rel
        if not disk_path.is_file():
            try:
                item.unlink()
            except OSError:
                pass
            continue
        by_real[real_rel] = rec
    return by_real


def _publish_manifest_locked(objects_dir, db_path, build_dir):
    by_real = _load_receipts(objects_dir, build_dir)
    entries = sorted(
        (
            {"path": rec["path"], "source": rec["source"], "sha256": rec["sha256"]}
            for rec in by_real.values()
        ),
        key=lambda e: e["path"],
    )
    payload = json.dumps({"objects": entries}, indent=2) + "\n"
    _atomic_write_text(db_path, payload)
    return by_real


def _record_entry(objects_dir, db_path, build_dir, real_rel, logical_path, source, sha256_hex):
    lock_path = Path(build_dir) / ".objects.lock"
    with _FileLock(lock_path):
        rec = {
            "real_rel": real_rel,
            "path": logical_path,
            "source": source,
            "sha256": sha256_hex,
        }
        _atomic_write_text(_receipt_path(objects_dir, real_rel), json.dumps(rec, sort_keys=True) + "\n")
        _publish_manifest_locked(objects_dir, db_path, build_dir)


def _extract_compile_io(cmd, cwd):
    """Return (out_path, src_path) for a compile/windres invocation, or (None, None) for non-object steps."""
    if not cmd:
        return None, None
    exe_name = Path(cmd[0]).name.lower()
    if "clang-scan-deps" in exe_name:
        return None, None
    expanded = expand_args(cmd[1:], cwd)

    if "windres" in exe_name or "llvm-rc" in exe_name:
        out_path = None
        in_path = None
        positionals = []
        i = 0
        while i < len(expanded):
            tok = expanded[i]
            if tok in ("-o", "--output") and i + 1 < len(expanded):
                out_path = expanded[i + 1]
                i += 2
            elif tok.startswith("-o") and len(tok) > 2:
                out_path = tok[2:]
                i += 1
            elif tok in ("-i", "--input") and i + 1 < len(expanded):
                in_path = expanded[i + 1]
                i += 2
            elif tok in ("-I", "-D", "-U", "-O", "-F", "-J", "--include-dir", "--define", "--undefine", "--output-format", "--input-format", "--target") and i + 1 < len(expanded):
                i += 2
            elif tok.startswith("-"):
                i += 1
            else:
                positionals.append(tok)
                i += 1
        if in_path is None and len(positionals) >= 1:
            in_path = positionals[0]
        if out_path is None and len(positionals) >= 2:
            out_path = positionals[1]
        return out_path, in_path

    # C / C++ / ASM compiler: only record when compiling to an object (-c).
    if "-c" not in expanded:
        return None, None
    out_path = None
    src_path = None
    i = 0
    while i < len(expanded):
        tok = expanded[i]
        if tok == "-o" and i + 1 < len(expanded):
            out_path = expanded[i + 1]
            i += 2
        elif tok.startswith("-o") and len(tok) > 2:
            out_path = tok[2:]
            i += 1
        elif tok in _VALUE_FLAGS_COMPILE and i + 1 < len(expanded):
            i += 2
        elif tok.startswith("-"):
            i += 1
        else:
            src_path = tok
            i += 1
    return out_path, src_path


def _check_not_thin_archive(path, label):
    try:
        with open(path, "rb") as handle:
            magic = handle.read(8)
    except OSError as err:
        raise LinkCheckError(f"{label}: could not inspect archive ({err})") from err
    if magic == _THIN_ARCHIVE_MAGIC:
        raise LinkCheckError(f"{label}: thin archives are refused; build a regular static archive")


def _verify_recorded_input(file_arg, by_real, build_dir, cwd):
    real_rel, abs_path = _real_rel_in_build(file_arg, build_dir, cwd)
    if real_rel is None or real_rel not in by_real:
        raise LinkCheckError(f"{file_arg}: link input is not recorded in objects.json")
    rec = by_real[real_rel]
    if abs_path.suffix.lower() in (".a", ".lib"):
        _check_not_thin_archive(abs_path, file_arg)
    actual_sha = _sha256_file(abs_path)
    if actual_sha != rec["sha256"]:
        raise LinkCheckError(
            f"{file_arg}: sha256 mismatch against objects.json (expected {rec['sha256'][:12]}, got {actual_sha[:12]})"
        )
    return rec


def _handle_ar(cmd, args, cwd):
    expanded = expand_args(cmd[1:], cwd)
    if not expanded:
        raise LinkCheckError("empty archiver command")
    op_idx = 0
    # Scan flags before the archive output path.
    for tok in expanded:
        if tok in ("-T", "--thin"):
            raise LinkCheckError(f"thin archive option {tok!r} is refused")
    op = expanded[op_idx]
    if not op.startswith("-") and "T" in op:
        raise LinkCheckError(f"thin archive option {op!r} is refused")
    if len(expanded) < 2:
        raise LinkCheckError(f"malformed archiver command: {expanded!r}")
    archive_arg = expanded[1]
    member_args = [tok for tok in expanded[2:] if not tok.startswith("-")]
    lock_path = Path(args.build_dir) / ".objects.lock"
    with _FileLock(lock_path):
        by_real = _load_receipts(args.objects_dir, args.build_dir)
    member_logical = []
    for member in member_args:
        rec = _verify_recorded_input(member, by_real, args.build_dir, cwd)
        member_logical.append(rec["path"])

    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        return res.returncode

    real_rel, abs_archive = _real_rel_in_build(archive_arg, args.build_dir, cwd)
    if real_rel is None:
        raise LinkCheckError(f"{archive_arg}: archive output lies outside build directory")
    _check_not_thin_archive(abs_archive, archive_arg)
    logical_path = _normalize_logical_rel(
        real_rel, source_dir=args.source_dir, sdk_dir=args.sdk_dir, runtimes_dir=args.runtimes_dir
    )
    _record_entry(
        args.objects_dir, args.db, args.build_dir, real_rel, logical_path,
        sorted(member_logical), _sha256_file(abs_archive),
    )
    return 0


def _handle_ranlib(cmd, args, cwd):
    expanded = expand_args(cmd[1:], cwd)
    targets = [tok for tok in expanded if not tok.startswith("-")]
    if len(targets) != 1:
        raise LinkCheckError(f"unexpected ranlib arguments: {expanded!r}")
    archive_arg = targets[0]
    lock_path = Path(args.build_dir) / ".objects.lock"
    with _FileLock(lock_path):
        by_real = _load_receipts(args.objects_dir, args.build_dir)
    prev_rec = _verify_recorded_input(archive_arg, by_real, args.build_dir, cwd)

    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        return res.returncode

    real_rel, abs_archive = _real_rel_in_build(archive_arg, args.build_dir, cwd)
    _check_not_thin_archive(abs_archive, archive_arg)
    _record_entry(
        args.objects_dir, args.db, args.build_dir, real_rel, prev_rec["path"],
        prev_rec["source"], _sha256_file(abs_archive),
    )
    return 0


def _collect_link_inputs(cmd, cwd):
    """Parse linker command line, expanding @rsp and -Wl,... and refusing library search flags."""
    expanded = expand_args(cmd[1:], cwd)
    inputs = []

    def _inspect_wl_tokens(tokens):
        j = 0
        while j < len(tokens):
            wt = tokens[j]
            if wt.startswith("@") and len(wt) > 1:
                _inspect_wl_tokens(expand_args([wt], cwd))
                j += 1
                continue
            if wt in ("-l", "--library", "-L", "--library-path"):
                nxt = tokens[j + 1] if j + 1 < len(tokens) else ""
                raise LinkCheckError(f"external library flag {wt} {nxt} is refused on shipping targets".strip())
            if wt.startswith(("-l", "-L", "--library=", "--library-path=")):
                raise LinkCheckError(f"external library flag {wt} is refused on shipping targets")
            if wt in ("--out-implib", "--output-def", "-Map", "--Map", "--entry", "-e", "--undefined", "-u",
                      "--subsystem", "--major-image-version", "--minor-image-version", "--stack", "--heap",
                      "--image-base", "--section-alignment", "--file-alignment"):
                j += 2
                continue
            if wt.startswith(("--out-implib=", "--output-def=", "-Map=", "--Map=", "--entry=", "--undefined=",
                              "--subsystem=", "--major-image-version=", "--minor-image-version=")):
                j += 1
                continue
            if not wt.startswith("-"):
                inputs.append(wt)
            j += 1

    i = 0
    while i < len(expanded):
        tok = expanded[i]
        if tok in ("-l", "-L"):
            nxt = expanded[i + 1] if i + 1 < len(expanded) else ""
            raise LinkCheckError(f"external library flag {tok} {nxt} is refused on shipping targets".strip())
        if tok.startswith(("-l", "-L")) and len(tok) > 2:
            raise LinkCheckError(f"external library flag {tok} is refused on shipping targets")
        if tok.startswith("-Wl,"):
            _inspect_wl_tokens(tok[4:].split(","))
            i += 1
            continue
        if tok == "-Xlinker" and i + 1 < len(expanded):
            _inspect_wl_tokens([expanded[i + 1]])
            i += 2
            continue
        if tok in _VALUE_FLAGS_LINK_SKIP and i + 1 < len(expanded):
            i += 2
            continue
        if tok.startswith("-o") and len(tok) > 2:
            i += 1
            continue
        if tok.startswith("-"):
            i += 1
            continue
        inputs.append(tok)
        i += 1
    return inputs


def _cmd_compile(args, cmd):
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        return res.returncode
    cwd = os.getcwd()
    out_path, src_path = _extract_compile_io(cmd, cwd)
    if not out_path or not src_path:
        return 0
    real_rel, abs_out = _real_rel_in_build(out_path, args.build_dir, cwd)
    if real_rel is None or not abs_out.is_file():
        return 0
    logical_path = _normalize_logical_rel(
        real_rel, source_dir=args.source_dir, sdk_dir=args.sdk_dir, runtimes_dir=args.runtimes_dir
    )
    norm_src = _normalize_source(
        src_path, cwd=cwd, source_dir=args.source_dir, sdk_dir=args.sdk_dir, runtimes_dir=args.runtimes_dir
    )
    _record_entry(args.objects_dir, args.db, args.build_dir, real_rel, logical_path, norm_src, _sha256_file(abs_out))
    return 0


def _cmd_record_generated(args):
    cwd = os.getcwd()
    real_rel, abs_out = _real_rel_in_build(args.output, args.build_dir, cwd)
    if real_rel is None:
        raise LinkCheckError(f"{args.output}: generated output lies outside build directory")
    if abs_out.suffix.lower() in (".a", ".lib"):
        _check_not_thin_archive(abs_out, str(args.output))
    logical_path = _normalize_logical_rel(
        real_rel, source_dir=args.source_dir, sdk_dir=args.sdk_dir, runtimes_dir=args.runtimes_dir
    )
    _record_entry(args.objects_dir, args.db, args.build_dir, real_rel, logical_path, args.source, _sha256_file(abs_out))
    return 0


def _cmd_link(args, cmd):
    if not cmd:
        raise LinkCheckError("empty link command")
    cwd = os.getcwd()
    exe_name = Path(cmd[0]).name.lower()
    if exe_name in ("cmake", "cmake.exe") and len(cmd) >= 3 and cmd[1] == "-E" and cmd[2] in ("rm", "remove", "remove_directory"):
        return subprocess.run(cmd, check=False).returncode
    if "llvm-ar" in exe_name or exe_name in ("ar", "ar.exe"):
        return _handle_ar(cmd, args, cwd)
    if "ranlib" in exe_name:
        return _handle_ranlib(cmd, args, cwd)

    inputs = _collect_link_inputs(cmd, cwd)
    if not inputs:
        raise LinkCheckError("shipping link command has no object inputs")
    lock_path = Path(args.build_dir) / ".objects.lock"
    with _FileLock(lock_path):
        by_real = _publish_manifest_locked(args.objects_dir, args.db, args.build_dir)
    for item in inputs:
        _verify_recorded_input(item, by_real, args.build_dir, cwd)
    return subprocess.run(cmd, check=False).returncode


def main(argv=None):
    raw = sys.argv[1:] if argv is None else list(argv)
    if "--" in raw:
        split = raw.index("--")
        own_args, wrapped_cmd = raw[:split], raw[split + 1:]
    else:
        own_args, wrapped_cmd = raw, []

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)

    for name in ("compile", "link"):
        p = sub.add_parser(name)
        p.add_argument("--objects-dir", type=Path, required=True)
        p.add_argument("--db", type=Path, required=True)
        p.add_argument("--build-dir", type=Path, required=True)
        p.add_argument("--source-dir", type=Path)
        p.add_argument("--sdk-dir", type=Path)
        p.add_argument("--runtimes-dir", type=Path)

    pg = sub.add_parser("record-generated")
    pg.add_argument("--objects-dir", type=Path, required=True)
    pg.add_argument("--db", type=Path, required=True)
    pg.add_argument("--build-dir", type=Path, required=True)
    pg.add_argument("--source-dir", type=Path)
    pg.add_argument("--sdk-dir", type=Path)
    pg.add_argument("--runtimes-dir", type=Path)
    pg.add_argument("--source", required=True)
    pg.add_argument("--output", type=Path, required=True)

    args = parser.parse_args(own_args)
    try:
        if args.mode == "compile":
            return _cmd_compile(args, wrapped_cmd)
        if args.mode == "record-generated":
            return _cmd_record_generated(args)
        if args.mode == "link":
            return _cmd_link(args, wrapped_cmd)
    except LinkCheckError as err:
        print(f"link_check: {err}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
