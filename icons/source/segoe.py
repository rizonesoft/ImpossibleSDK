"""The documented Segoe Fluent Icons code points (segoe-codepoints.csv), and what icons/ must agree with.

The list is the one impossible/fonts builds Iodine from (families/iodine/source/data/segoe-fluent-icons.csv), with
U+F614 to U+F617, which only the older list of the Segoe MDL2 Assets names (segoe-mdl2-assets.csv there)."""
import csv
import hashlib
import json
import re
from pathlib import Path

LIST = Path(__file__).resolve().parent / "segoe-codepoints.csv"
LIST_SHA256 = "aaa7bbfced3f004167f3f82fb68312d70b0af1b91c20c2ebd748c844cc85a8a5"

# The old Segoe UI Symbol code points the WinUI templates still use. None of them is in the list.
LEGACY = {
    "U+E001": "CheckMark", "U+E052": "CheckboxIndeterminate", "U+E0B8": "Remove", "U+E0E2": "ChevronLeft",
    "U+E0E3": "ChevronRight", "U+E0E4": "ChevronUp", "U+E0E5": "ChevronDown", "U+E0E7": "CheckMark",
    "U+E10A": "Cancel", "U+E10C": "More", "U+E11A": "Search", "U+E627": "Rewind", "U+E628": "FastForward",
}


class ListError(RuntimeError):
    pass


def load(path=LIST):
    """{name: [code point, ...]} in list order; refuses a list that is not the recorded one."""
    data = Path(path).read_bytes().replace(b"\r\n", b"\n")
    got = hashlib.sha256(data).hexdigest()
    if got != LIST_SHA256:
        raise ListError(f"{Path(path).name}: SHA-256 {got} is not the recorded {LIST_SHA256}")
    names = {}
    for row in csv.DictReader(data.decode("ascii").splitlines()):
        names.setdefault(row["name"], []).append(f"U+{row['codepoint']}")
    return names


def load_aliases(path):
    def once(pairs):
        seen = {}
        for k, v in pairs:
            if k in seen:
                raise ListError(f"{Path(path).name}: {k} is given twice ({seen[k]} and {v})")
            seen[k] = v
        return seen
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=once)


def load_repository(icons_dir):
    """The manifest and the aliases in a folder like icons/, refused by name where they differ from the list."""
    manifest = json.loads((Path(icons_dir) / "manifest.json").read_text(encoding="utf-8"))
    aliases = load_aliases(Path(icons_dir) / "legacy-aliases.json")
    wrong = disagreements(manifest, aliases, load())
    if wrong:
        raise ListError("; ".join(wrong))
    return manifest, aliases


def disagreements(manifest, aliases, names, complete=False):
    """Every way the manifest and the aliases differ from the list, each with its symbol and code point. A name with
    two code points has the first in the manifest and the other as an alias."""
    out, seen_names, seen_cps = [], set(), {}
    by_cp = {cp: n for n, cps in names.items() for cp in cps}
    for e in manifest:
        name, cp = e["name"], e["codepoint"]
        if not isinstance(cp, str) or not re.fullmatch(r"U\+[0-9A-F]{4}", cp):
            out.append(f"{name}: malformed code point {cp!r}")
            continue
        if name in seen_names:
            out.append(f"{name}: in the manifest twice")
        if cp in seen_cps:
            out.append(f"{name}: {cp} is already {seen_cps[cp]}")
        seen_names.add(name)
        seen_cps[cp] = name
        if name not in names:
            out.append(f"{name}: not a documented name ({cp})")
        elif cp != names[name][0]:
            out.append(f"{name}: {cp} is documented as {by_cp.get(cp, 'nothing')}; {name} is {names[name][0]}")
    for cp, name in aliases.items():
        want = LEGACY.get(cp) or (by_cp.get(cp) if cp in by_cp and cp != names[by_cp[cp]][0] else None)
        if not re.fullmatch(r"U\+[0-9A-F]{4}", cp):
            out.append(f"{name}: malformed code point {cp!r}")
        elif want is None:
            out.append(f"{name}: {cp} is not a legacy code point or a second one of a documented name")
        elif name != want:
            out.append(f"{name}: alias {cp} belongs to {want}")
    due = dict(LEGACY)
    due.update({cp: n for n in seen_names if n in names for cp in names[n][1:]})
    out += [f"{n}: alias {cp} is missing" for cp, n in due.items() if cp not in aliases]
    if complete:
        out += [f"{n}: {names[n][0]} is not drawn" for n in names if n not in seen_names]
    return out
