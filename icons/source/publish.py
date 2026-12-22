"""Put a set of finished outputs in place: every file is written beside its target first, then replaced one by one.

A failure before the first replacement leaves every old file. A failure during the replacements says which files were
already replaced; running the same command again completes the set, because its inputs are committed."""
import os
import secrets
from pathlib import Path

LEFTOVER = ".publish-tmp"


class PublishError(RuntimeError):
    pass


def _temp(path):
    """A name of its own beside the target, never one that a caller may use."""
    return path.with_name(f".{path.name}.{secrets.token_hex(4)}{LEFTOVER}")


def _clear(folder, keep):
    """Remove what a run that was stopped left in a folder."""
    if folder.is_dir():
        for p in folder.iterdir():
            if p.name.startswith(".") and p.name.endswith(LEFTOVER) and p not in keep:
                p.unlink(missing_ok=True)


def publish(files, remove=()):
    """files: {path: str or bytes}. remove: files that no longer belong to the set. Returns the paths that changed."""
    files = {Path(p): (d.encode("utf-8") if isinstance(d, str) else d) for p, d in files.items()}
    temps, done = {}, []
    try:
        for folder in {p.parent for p in files}:
            _clear(folder, files)
        for path, data in files.items():
            if path.is_file() and path.read_bytes() == data:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            temps[path] = _temp(path)
            with temps[path].open("xb") as f:
                f.write(data)
        for path, temp in temps.items():
            os.replace(temp, path)
            done.append(path)
        for path in map(Path, remove):
            path.unlink(missing_ok=True)
            done.append(path)
    except OSError as e:
        for temp in temps.values():
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass                                            # the next run removes it
        said = "already replaced: " + ", ".join(p.as_posix() for p in done) if done else "no file was replaced"
        raise PublishError(f"could not publish: {e}; {said}; run the same command again to complete the set") from e
    return done
