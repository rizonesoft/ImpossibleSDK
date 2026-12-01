#!/usr/bin/env python3
"""Install and verify the pinned toolchain and runtime sources, hash-checked. Stdlib only.

Host tools and verified source caches land in IMPOSSIBLE_TOOLS when set, otherwise
%LOCALAPPDATA%\\ImpossibleSDK on Windows and ~/.cache/impossible-sdk on Linux, so
every program shares one copy. In an SDK git checkout, pinned source trees are also
materialized into build/<name> unless --no-checkout is passed.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN_RECEIPT = ".bootstrap-pin.json"


def host():
    return "windows" if os.name == "nt" else "linux"


def tools_root():
    if os.environ.get("IMPOSSIBLE_TOOLS"):
        return Path(os.environ["IMPOSSIBLE_TOOLS"])
    if host() == "windows":
        return Path(os.environ["LOCALAPPDATA"]) / "ImpossibleSDK"
    return Path.home() / ".cache" / "impossible-sdk"


def _manifest():
    return json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))


def components():
    return _manifest()[host()]


def sources():
    return _manifest().get("sources", [])


def home(part):
    return tools_root() / f"{part['name']}-{part['version']}-{part['sha256'][:8]}"


def checkout_dir(part):
    return ROOT / "build" / part["name"]


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def tree_sha256(root_dir):
    """Deterministic SHA-256 over sorted POSIX relative paths, file contents, and symlink targets."""
    root = Path(root_dir)
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        filenames.sort()
        dp = Path(dirpath)
        for name in sorted(list(dirnames) + list(filenames)):
            p = dp / name
            rel = p.relative_to(root).as_posix()
            if rel == PIN_RECEIPT:
                continue
            if p.is_symlink():
                target = os.readlink(p)
                digest.update(f"L\0{rel}\0{target}\0".encode("utf-8"))
            elif p.is_file():
                data = p.read_bytes()
                digest.update(f"F\0{rel}\0{len(data)}\0".encode("utf-8"))
                digest.update(data)
    return digest.hexdigest()


class _DirLock:
    """Interprocess file lock serializing directory publication and cleanup."""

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
            while True:
                try:
                    msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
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


def _sweep_stale(parent, prefix):
    if not parent.is_dir():
        return
    for entry in parent.iterdir():
        if entry.name.startswith(prefix) and entry.is_dir():
            shutil.rmtree(entry, ignore_errors=True)


def _rename_with_retry(src, dst):
    for attempt in range(20):
        try:
            src.rename(dst)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def _publish_staged_locked(stage, target):
    """Replace target with stage while holding the directory lock; never leaves target partial."""
    old = None
    if target.exists():
        old = target.parent / f".{target.name}-old-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        try:
            _rename_with_retry(target, old)
        except OSError as err:
            shutil.rmtree(stage, ignore_errors=True)
            raise ValueError(f"could not replace {target}: {err}") from err
    try:
        _rename_with_retry(stage, target)
    except OSError as err:
        shutil.rmtree(stage, ignore_errors=True)
        rollback_note = ""
        if old is not None and old.exists():
            try:
                _rename_with_retry(old, target)
            except OSError as rb_err:
                rollback_note = f" (rollback from {old.name} also failed: {rb_err})"
        raise ValueError(f"could not publish {target}: {err}{rollback_note}") from err
    if old is not None:
        shutil.rmtree(old, ignore_errors=True)
    _sweep_stale(target.parent, f".{target.name}-old-")
    _sweep_stale(target.parent, f".{target.name}-stage-")


def _write_receipt(folder, part):
    payload = {"name": part["name"], "version": part["version"], "sha256": part["sha256"]}
    (folder / PIN_RECEIPT).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")


def _verify_receipt(folder, part):
    receipt = folder / PIN_RECEIPT
    if not receipt.is_file():
        raise ValueError(f"{folder} has no {PIN_RECEIPT} receipt for {part['name']} {part['version']}: run tools/bootstrap.py")
    try:
        data = json.loads(receipt.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise ValueError(f"{receipt} is damaged: {err}") from err
    if data.get("name") != part["name"] or data.get("version") != part["version"] or data.get("sha256") != part["sha256"]:
        raise ValueError(f"{folder} is not the pinned {part['name']} {part['version']} ({part['sha256'][:12]})")


def installed(part):
    """Whether the pinned component is present and verified against toolchain.json."""
    target = home(part)
    if not target.is_dir() or not (target / part["probe"]).is_file():
        return False
    _verify_receipt(target, part)
    for name, pinned in part.get("runs", {}).items():
        path = target / name
        if not path.is_file() or sha256(path) != pinned:
            raise ValueError(f"{path} is not the pinned {part['name']} {part['version']}: delete {target} and run this again")
    if "tree_sha256" in part:
        found_tree = tree_sha256(target)
        if found_tree != part["tree_sha256"]:
            raise ValueError(f"{target} tree sha256 is {found_tree}, the pin is {part['tree_sha256']}")
    return True


def checkout_ready(part, target):
    """Whether a materialized checkout tree matches the pinned tree_sha256."""
    if not target.is_dir() or not (target / part["probe"]).is_file():
        return False
    return tree_sha256(target) == part["tree_sha256"]


def fetch(part, work, archives):
    name = part["url"].rsplit("/", 1)[1]
    path = archives / name if archives and (archives / name).is_file() else work / name
    if not path.is_file():
        print(f"bootstrap: downloading {name}", flush=True)
        with urllib.request.urlopen(part["url"], timeout=300) as reply, open(path, "wb") as out:
            shutil.copyfileobj(reply, out)
    found = sha256(path)
    if found != part["sha256"]:
        raise ValueError(f"{name}: sha256 is {found}, the pin is {part['sha256']}")
    return path


def _extract_selected_tar(archive, out, prefixes):
    out.mkdir(parents=True, exist_ok=True)
    norm_prefixes = tuple(p.strip("/") for p in prefixes)
    with tarfile.open(archive) as bundle:
        members = bundle.getmembers()
        top_names = {m.name.split("/", 1)[0] for m in members if m.name and not m.name.startswith("/")}
        strip_top = (next(iter(top_names)) + "/") if len(top_names) == 1 else ""
        selected = []
        for m in members:
            rel = m.name[len(strip_top):] if strip_top and m.name.startswith(strip_top) else m.name
            rel = rel.lstrip("./")
            if not rel:
                continue
            head = rel.split("/", 1)[0]
            if any(rel == p or rel.startswith(p + "/") for p in norm_prefixes) and head:
                m.name = rel
                selected.append(m)
        bundle.extractall(out, members=selected, filter="data")


def install(part, archives):
    target = home(part)
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.parent / f".{part['name']}.lock"
    with _DirLock(lock_path):
        try:
            if installed(part):
                return
        except ValueError:
            pass  # Legacy or damaged installation: replace from verified archive via staged swap.
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=f".{part['name']}-work-") as temp:
            work = Path(temp)
            archive = fetch(part, work, archives)
            out = work / "out"
            if "extract" in part:
                _extract_selected_tar(archive, out, part["extract"])
                top = out
            elif archive.suffix == ".zip":
                with zipfile.ZipFile(archive) as bundle:
                    bundle.extractall(out)
                    for info in bundle.infolist():
                        mode = info.external_attr >> 16
                        if mode and host() == "linux" and not info.is_dir():
                            (out / info.filename).chmod(mode & 0o777)
                entries = list(out.iterdir())
                top = entries[0] if len(entries) == 1 and entries[0].is_dir() else out
            else:
                with tarfile.open(archive) as bundle:
                    bundle.extractall(out, filter="data")
                entries = list(out.iterdir())
                top = entries[0] if len(entries) == 1 and entries[0].is_dir() else out

            if not (top / part["probe"]).is_file():
                raise ValueError(f"{part['name']}: the archive has no {part['probe']}")
            for name, pinned in part.get("runs", {}).items():
                path = top / name
                if not path.is_file() or sha256(path) != pinned:
                    raise ValueError(f"{part['name']}: extracted {name} does not match pinned sha256")
            if "tree_sha256" in part:
                found_tree = tree_sha256(top)
                if found_tree != part["tree_sha256"]:
                    raise ValueError(f"{part['name']}: extracted tree sha256 is {found_tree}, the pin is {part['tree_sha256']}")

            _write_receipt(top, part)
            stage = target.parent / f".{target.name}-stage-{os.getpid()}-{uuid.uuid4().hex[:8]}"
            top.rename(stage)
            _publish_staged_locked(stage, target)


def sync_checkout(part, target):
    """Materialize a verified source cache into target (e.g. build/llvm-runtimes) atomically."""
    src = home(part)
    if not installed(part):
        raise ValueError(f"{src} is not verified for {part['name']} {part['version']}")
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.parent / f".{target.name}.lock"
    with _DirLock(lock_path):
        if checkout_ready(part, target):
            _sweep_stale(target.parent, f".{target.name}-old-")
            _sweep_stale(target.parent, f".{target.name}-stage-")
            return
        stage = target.parent / f".{target.name}-stage-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        try:
            shutil.copytree(src, stage, symlinks=True, ignore=shutil.ignore_patterns(PIN_RECEIPT))
            found_tree = tree_sha256(stage)
            if found_tree != part["tree_sha256"]:
                raise ValueError(f"{stage} tree sha256 is {found_tree}, the pin is {part['tree_sha256']}")
            _publish_staged_locked(stage, target)
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise


def _should_materialize_checkout(args):
    if args.no_checkout:
        return False
    return (ROOT / ".git").exists()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, help="folder of already downloaded archives (still hash-checked)")
    parser.add_argument("--check", action="store_true", help="verify installed tools and sources without downloading or writing")
    parser.add_argument("--no-checkout", action="store_true", help="skip materializing source trees into build/")
    args = parser.parse_args()
    if platform.machine().lower() not in ("x86_64", "amd64"):
        raise ValueError(f"the pinned tools need a 64-bit x86 host, this is {platform.machine()}")
    materialize = _should_materialize_checkout(args)

    if args.check:
        for part in components():
            if not installed(part):
                raise ValueError(f"{part['name']} {part['version']} is not installed in {home(part)}")
        for part in sources():
            if not installed(part):
                raise ValueError(f"{part['name']} {part['version']} is not installed in {home(part)}")
            if materialize:
                dest = checkout_dir(part)
                if not checkout_ready(part, dest):
                    raise ValueError(f"{dest} does not match pinned {part['name']} {part['version']} ({part['tree_sha256'][:12]})")
        print(f"bootstrap: {len(components())} tools and {len(sources())} source pins verified")
        return 0

    for part in components():
        try:
            ready = installed(part)
        except ValueError:
            ready = False
        if not ready:
            install(part, args.archives)
        print(f"bootstrap: {part['name']} {part['version']} ready")

    for part in sources():
        try:
            ready = installed(part)
        except ValueError:
            ready = False
        if not ready:
            install(part, args.archives)
        if materialize:
            sync_checkout(part, checkout_dir(part))
        print(f"bootstrap: {part['name']} {part['version']} ready")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        print(f"bootstrap: {error}", file=sys.stderr)
        raise SystemExit(1)
