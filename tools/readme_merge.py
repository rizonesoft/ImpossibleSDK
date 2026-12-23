#!/usr/bin/env python3
"""Merge two README.md whose generated parts differ: git's merge driver for tools/contribute.py.

    python3 tools/readme_merge.py <base> <ours> <theirs>    writes the result to <ours>

What stands between `<!-- site:name -->` and `<!-- /site:name -->`, the first of each name below, is made by tools/site/build.py --sync,
so two versions of it are no conflict: ours stays, and it is made again after the merge. Everything else merges as git merges it.
"""
import re
import subprocess
import sys
from pathlib import Path

PARTS = ("family", "programs", "tiers", "status", "small", "start", "hello", "cmake")


def part(name, text):
    """The first part of that name, as tools/site/build.py finds it: a second one is an example that somebody wrote."""
    return re.search(rf"(?<=<!-- site:{name} -->\n\n).*?(?=\n<!-- /site:{name} -->)", text, re.S)


def main():
    base, ours, theirs = map(Path, sys.argv[1:])
    kept = ours.read_bytes().decode("utf-8")
    for path in (base, theirs):
        text = path.read_bytes().decode("utf-8")
        for name in PARTS:
            mine, other = part(name, kept), part(name, text)
            if mine and other:
                text = text[:other.start()] + mine[0] + text[other.end():]
        path.write_bytes(text.encode("utf-8"))
    return subprocess.run(["git", "merge-file", str(ours), str(base), str(theirs)]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
