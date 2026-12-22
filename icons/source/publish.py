"""Put a set of finished outputs in place: every file is written beside its target first, then replaced one by one.

A failure before the first replacement leaves every old file. A failure during the replacements says which files were
already replaced; running the same command again completes the set, because its inputs are committed."""
import os
from pathlib import Path


class PublishError(RuntimeError):
    pass


def _temp(path):
    return path.with_name(path.name + ".tmp")


def publish(files, remove=()):
    """files: {path: str or bytes}. remove: files that no longer belong to the set. Returns the paths that changed."""
    files = {Path(p): (d.encode("utf-8") if isinstance(d, str) else d) for p, d in files.items()}
    changed, done = [], []
    try:
        for path, data in files.items():
            _temp(path).unlink(missing_ok=True)                 # left by a run that was stopped
            if path.is_file() and path.read_bytes() == data:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            changed.append(path)
            _temp(path).write_bytes(data)
        for path in changed:
            os.replace(_temp(path), path)
            done.append(path)
        for path in map(Path, remove):
            path.unlink(missing_ok=True)
            done.append(path)
    except OSError as e:
        for path in changed:
            try:
                _temp(path).unlink(missing_ok=True)
            except OSError:
                pass                                            # the next run removes it
        said = "already replaced: " + ", ".join(p.name for p in done) if done else "no file was replaced"
        raise PublishError(f"could not publish: {e}; {said}; run the same command again to complete the set") from e
    return done
