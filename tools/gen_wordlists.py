#!/usr/bin/env python3
"""Pack the word lists of parts/words from the dictionaries of ICU that tools/words/pin.json names.

    python3 tools/gen_wordlists.py          writes parts/words/<language>.c and licenses/ICU.txt
    python3 tools/gen_wordlists.py --check  exits 1 when they are not what it would write

The dictionaries are fetched once into ~/.cache/impossible-sdk/words and are compared with their pins each time.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = json.loads((ROOT / "tools/words/pin.json").read_text(encoding="utf-8"))
CACHE = Path.home() / ".cache/impossible-sdk/words"
END = ""  # the letter that ends a word


def fetched(name, digest):
    path = CACHE / PIN["release"] / Path(name).name
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{path.name}.{os.getpid()}.part")
        try:
            subprocess.run(["curl", "-fsSL", "--retry", "4", "-o", str(part), PIN["base_url"] + name], check=True, timeout=300,
                           stdin=subprocess.DEVNULL)
            os.replace(part, path)
        finally:
            part.unlink(missing_ok=True)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"{path} is not the pinned file: delete it to fetch it again")
    return data.decode("utf-8-sig")


def words_of(text, first):
    """The words that a run of the script can hold: letters and marks of its block, as ui/breaks_dictionary.c takes a run."""
    found = set()
    for line in text.splitlines():
        word = line.split("#")[0].split("\t")[0].strip()
        if word and all(first <= ord(c) < first + (0xA0 if first == 0x1000 else 0x80) and (unicodedata.category(c)[0] in "LM" or ord(c) | 1 == 0x109F)
                        for c in word):
            found.add(word)
    return found


def packed(words):
    """The letters by how often they stand in the graph, and the graph as ui/breaks_dictionary.c reads it: equal ends are kept once."""
    tree = {}
    for word in words:
        node = tree
        for letter in word:
            node = node.setdefault(letter, {})
        node[END] = {}
    number, nodes = {}, []

    def share(node):
        key = tuple((letter, share(on)) for letter, on in sorted(node.items()))
        if key not in number:
            number[key] = len(nodes)
            nodes.append(key)
        return number[key]

    root = share(tree)
    often = Counter(letter for node in nodes for letter, _ in node if letter)
    letters = [END] + [letter for letter, _ in sorted(often.items(), key=lambda item: (-item[1], item[0]))]
    code = {letter: n for n, letter in enumerate(letters)}
    # From the last byte to the first, so what a node goes on to always lies behind it and its place is known.
    back, start = bytearray(), {}

    def lay(node):
        for _, on in nodes[node]:
            if nodes[on] and on not in start:
                lay(on)
        ways = sorted(nodes[node], key=lambda way: way[0] != END)
        near = next((n for n, (_, on) in enumerate(ways) if nodes[on] and start[on] == len(back)), None)
        if near is not None:
            ways.append(ways.pop(near))
        for n, (letter, on) in enumerate(reversed(ways)):
            head = [min(code[letter], 63) | (64 if n == 0 else 0) | (128 if n == 0 and near is not None else 0)]
            if code[letter] >= 63:
                head.append(code[letter] - 63)
            if nodes[on] and not head[0] & 128:
                far = len(back) - start[on]
                head += [far >> 8, far & 255] if far < 0x8000 else [0x80 | far >> 16, far >> 8 & 255, far & 255]
            back.extend(reversed(head))
        start[node] = len(back)

    lay(root)
    return letters, bytes(reversed(back))


def rendered(name, text, first):
    words = words_of(text, first)
    letters, nodes = packed(words)
    rows = lambda data: "".join("    " + "".join(f"{b}," for b in data[at:at + 40]) + "\n" for at in range(0, len(data), 40))
    return (f"/* Made by tools/gen_wordlists.py from {name}dict.txt of ICU {PIN['release']}: {len(words):,} words. Do not edit.\n"
            "   licenses/ICU.txt goes with a program that uses it. */\n#include \"words.h\"\n\n"
            f"static const uint8_t letters[] = {{\n{rows([0] + [ord(c) - first for c in letters[1:]])}}};\n\n"
            f"static const uint8_t nodes[] = {{\n{rows(nodes)}}};\n\n"
            f"const im_word_list im_words_{name} = {{ 0x{first:04X}u, letters, nodes, sizeof nodes }};\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    sys.setrecursionlimit(20000)
    made = {"licenses/ICU.txt": fetched(PIN["license"]["file"], PIN["license"]["sha256"])}
    for name, pin in PIN["lists"].items():
        made[f"parts/words/{name}.c"] = rendered(name, fetched(f"{PIN['folder']}{name}dict.txt", pin["sha256"]), int(pin["first"], 16))
    old = [path for path, text in made.items() if not (ROOT / path).is_file() or (ROOT / path).read_bytes() != text.encode("utf-8")]
    if check:
        for path in old:
            print(f"{path} is not what tools/gen_wordlists.py makes")
        return 1 if old else 0
    for path in old:
        part = (ROOT / path).with_suffix(".part")
        part.write_bytes(made[path].encode("utf-8"))
        os.replace(part, ROOT / path)
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
