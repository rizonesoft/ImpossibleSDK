"""What the pinned compiler said about a header, kept for whoever asks the same again: every build of a program asks about
every header of the SDK. The name of an answer is made of all that it depends on, so a changed one is never found."""
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import bootstrap

DAYS = 30  # an answer that nobody asked for in so long goes
# With these a header can ask for more than the files that it includes, where it lies among them: about such a one nothing is kept.
_LOOKS_ELSEWHERE = re.compile(rb"__has_include|__has_embed|embed\b\s*[<\"]|__DATE__|__TIME__|__TIMESTAMP__|__FILE|__BASE_FILE__|__builtin_FILE|__builtin_source_location|source_location")
_CLANG_READS = ("CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH", "CCC_OVERRIDE_OPTIONS", "SOURCE_DATE_EPOCH")


def folder():
    return bootstrap.tools_root() / "header-answers"


def digest(*parts):
    """One digest of these parts, in which a byte cannot move from one part to the next."""
    whole = hashlib.sha256()
    around = json.dumps([os.name, *sys.version_info[:2], *(os.environ.get(name) for name in _CLANG_READS)])
    for part in (around, *parts):
        held = part if isinstance(part, bytes) else str(part).encode("utf-8")
        whole.update(b"%d:" % len(held) + held)
    return whole.digest()


def name_of(header, inc_dirs, root, rules, read):
    """The name of an answer, or None where nothing may be kept. `read` is every file that the compiler reads from the SDK."""
    if read is None:
        return None
    root = Path(root).resolve()

    def told(path):  # a copy of the same SDK in another folder has the same answers
        path = Path(path).resolve()
        return path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)

    parts = [rules, json.dumps([told(header), [told(one) for one in inc_dirs]])]
    try:
        for path in read:
            held = Path(path).read_bytes()
            if _LOOKS_ELSEWHERE.search(held.replace(b"\\\r\n", b"").replace(b"\\\n", b"")):
                return None
            parts += [told(path), held]
    except OSError:
        return None
    return digest(*parts).hex()


def kept(name, whole):
    """The answer of this name, or None. One that is not whole, or that is another's, is none."""
    if name is None:
        return None
    path = folder() / f"{name}.json"
    try:
        found, answer = json.loads(path.read_text(encoding="utf-8"))
        if found != name or not whole(answer):
            return None
    except (OSError, ValueError, TypeError):
        return None
    try:
        os.utime(path)
    except OSError:
        pass
    return answer


def keep(name, answer):
    """All of it or nothing. Where the folder cannot be written, the next one who asks starts the compiler again."""
    if name is None:
        return
    try:
        folder().mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder(), prefix=".new-") as at:
            new = Path(at, "answer")
            new.write_text(json.dumps([name, answer]), encoding="utf-8")
            os.replace(new, folder() / f"{name}.json")
    except OSError:
        pass


def forget_old():
    for path in folder().glob("*.json"):
        try:
            if time.time() - path.stat().st_mtime > DAYS * 86400:
                path.unlink()
        except OSError:  # another one was faster
            pass
