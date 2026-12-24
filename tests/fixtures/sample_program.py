"""A made-up program with an identity, two pictures and a guide, for its pages: python3 tests/fixtures/sample_program.py DIR"""
import json
import struct
import sys
import zlib
from pathlib import Path

PAGE = {
    "line": "A sample that shows what the pages of a program say.",
    "topics": ["windows", "sample"],
    "address": "https://sample.impossibleos.co/",
    "repository": "https://github.com/rizonesoft/Sample",
    "highlights": ["Starts in less than half a second", "Keeps your work when the power fails"],
    "screenshots": [{"name": "first-run", "alt": "The window of the sample with an empty page"}],
}
MANIFEST = {"name": "Sample", "label": "Sample", "version": "0.0.0", "tier": 1, "opens": [], "needs": [], "page": PAGE}
LICENSE = b"MIT License\n\nCopyright (c) 2026 A person\n\nPermission is hereby granted, free of charge, to any person obtaining a copy\nof this software and more.\n"
# The names are of guides that the SDK has too: its workflow makes this sample with the address of the SDK, and follows every link.
GUIDE = {
    "install": "# Start here\n\nWhat to do first.\n\n## Open it\n\nSee [the keys](first-window.md#save) and [the licence](../../LICENSE).\n\n```sh\nsample.exe  # starts\n```\n",
    "first-window": "# Keys\n\nEvery key and what it does.\n\n## Save\n\n| Key | What it does |\n| --- | --- |\n| Ctrl+S | Saves |\n",
}


def png(rows, bits=8, colour=6):
    chunk = lambda name, body: struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))  # noqa: E731
    size = struct.pack(">IIBBBBB", len(rows[0]) // {2: 3, 6: 4}[colour], len(rows), bits, colour, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", size) + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + bytes(r) for r in rows))) + chunk(b"IEND", b"")


def picture(size, square, ground):
    """A square on a ground with a few shades, which is what a window has too."""
    edge = size // 6
    return png([[v for x in range(size) for v in (square if edge < x < size - edge and edge < y < size - edge else (*ground[:2], ground[2] + x % 9))] for y in range(size)], colour=2)


def make(root, repository=MANIFEST["page"]["repository"]):
    manifest = {**MANIFEST, "page": {**MANIFEST["page"], "repository": repository}}
    root, icon = Path(root), picture(256, (200, 30, 40), (240, 240, 240))
    files = {"identity/icon-256.png": icon, "identity/icon.ico": struct.pack("<HHHBBBBHHII", 0, 1, 1, 0, 0, 0, 0, 1, 32, len(icon), 22) + icon,
             "docs/screenshots/first-run-light.png": picture(480, (200, 30, 40), (240, 240, 240)), "docs/screenshots/first-run-dark.png": picture(480, (200, 30, 40), (24, 24, 24)),
             "LICENSE": LICENSE, "app.json": json.dumps(manifest, indent=2).encode()}
    files.update({f"docs/guide/{name}.md": text.encode() for name, text in GUIDE.items()})
    for name, data in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)


if __name__ == "__main__":
    make(*sys.argv[1:3])  # the folder, and a repository that is there when the links are followed
