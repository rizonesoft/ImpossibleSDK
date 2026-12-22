"""The second part of the set: symbols that have a name and no code point.

fluent-names.csv says for each name of Fluent UI System Icons which symbol of either part it leads to, or why it is left
out. Only the names are used, never a drawing. more-symbols.csv holds the new symbols in the order in which they are
drawn and numbered. roles.csv gives the symbols of the documented list a role too."""
import csv
import hashlib
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES, MORE_LIST, ROLES_LIST = HERE / "fluent-names.csv", HERE / "more-symbols.csv", HERE / "roles.csv"

# The names of the icons in microsoft/fluentui-system-icons at this commit, one per line in the order of the file.
FLUENT_COMMIT = "acc9fdaa5aa29883ff9acf9b5c944c18d2eb7331"
FLUENT_SHA256 = "5aebcc81af0ae7a52a0b6f41e715ed584d2079e293fabc1005e64d7ad7880838"

ROLES = ("file", "edit", "navigation", "media", "status", "communication", "people", "devices", "layout", "text", "data",
         "places", "time", "security", "things")
LEFT_OUT = ("size", "script direction", "product mark")


class NameListError(RuntimeError):
    pass


def _rows(path, *columns):
    with Path(path).open(encoding="ascii", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if tuple(reader.fieldnames or ()) != columns:
            raise NameListError(f"{Path(path).name}: the columns are {reader.fieldnames}, not {list(columns)}")
        rows = list(reader)
    for i, row in enumerate(rows, 2):
        if None in row or None in row.values():
            raise NameListError(f"{Path(path).name}:{i}: not {len(columns)} fields")
    return rows


def load(folder=HERE):
    """(rows of the Fluent names, {new symbol: role} in order, {documented symbol: role})."""
    folder = Path(folder)
    fluent = _rows(folder / NAMES.name, "fluent", "symbol", "left_out")
    pair = []
    for path in (MORE_LIST, ROLES_LIST):
        rows = _rows(folder / path.name, "name", "role")
        roles = {r["name"]: r["role"] for r in rows}
        if len(roles) != len(rows):
            seen = set()
            twice = [r["name"] for r in rows if r["name"] in seen or seen.add(r["name"])]
            raise NameListError(f"{path.name}: given twice: {', '.join(twice)}")
        pair.append(roles)
    return fluent, *pair


def disagreements(fluent, more, roles, documented, drawn, complete=False):
    """Everything wrong with the lists, each by name. documented and drawn: the names of the two parts that have a
    drawing. A planned symbol without one is only wrong when the set must be complete."""
    out = []
    got = hashlib.sha256("\n".join(r["fluent"] for r in fluent).encode()).hexdigest()
    if got != FLUENT_SHA256:
        out.append(f"fluent-names.csv: the names have SHA-256 {got}, not the recorded {FLUENT_SHA256}")
    known = {**roles, **more}
    for r in fluent:
        if r["left_out"]:
            if r["symbol"]:
                out.append(f"{r['fluent']}: leads to {r['symbol']} and is left out as well")
            if r["left_out"] not in LEFT_OUT:
                out.append(f"{r['fluent']}: left out for {r['left_out']!r}, which is not one of {', '.join(LEFT_OUT)}")
        elif not r["symbol"]:
            out.append(f"{r['fluent']}: leads to no symbol and has no reason")
        elif r["symbol"] not in known:
            out.append(f"{r['fluent']}: leads to {r['symbol']}, which is in neither part")
    folded = {n.lower(): n for n in roles}
    for name in more:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", name):
            out.append(f"{name}: not a name for a C identifier")
        if name.lower() in folded:
            out.append(f"{name}: differs from {folded[name.lower()]} by the case of its letters at most")
        folded.setdefault(name.lower(), name)
    out += [f"{n}: role {r!r} is not one of {', '.join(ROLES)}" for n, r in known.items() if r not in ROLES]
    out += [f"{n}: no role in roles.csv" for n in documented if n not in roles]
    out += [f"{n}: in roles.csv, and not a documented symbol" for n in roles if n not in documented]
    out += [f"{n}: drawn, and not in more-symbols.csv" for n in drawn if n not in more]
    reached = {r["symbol"] for r in fluent}
    out += [f"{n}: no Fluent name leads to it" for n in more if n not in reached]
    if complete:
        out += [f"{n}: not drawn" for n in more if n not in drawn]
    return out


def leading_to(fluent):
    """{symbol: [the Fluent names that lead to it]}."""
    out = {}
    for r in fluent:
        if r["symbol"]:
            out.setdefault(r["symbol"], []).append(r["fluent"])
    return out
