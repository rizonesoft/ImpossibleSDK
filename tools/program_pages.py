#!/usr/bin/env python3
"""The public pages of a program, made from its app.json. Stdlib only.

    python3 tools/program_pages.py readme <program>          writes the generated parts of its README.md
    python3 tools/program_pages.py screenshots <program>     takes the pictures that app.json names, from the built program
    python3 tools/program_pages.py site <program> --out DIR  writes its website, with the pages of its docs/guide
    python3 tools/program_pages.py check <program>           names everything that is not what the program says; tools/app_build.py
                                                             runs it. --live asks GitHub and the website too
    python3 tools/program_pages.py <command> <program> --check  names what is not as it should be, and writes nothing

A part stands between <!-- page:NAME --> and <!-- /page:NAME -->. What stands outside keeps its bytes.
"""
import argparse
import contextlib
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent / "site")]
import app_json
import bootstrap
import png_look
import private_desktop
import windows_capture

SDK = Path(__file__).resolve().parents[1]
README_WIDTH = 830  # pixels that GitHub gives the text of a README on a wide screen
PARTS = ("head", "status", "what", "screenshots", "get", "licence")
SDK_URL = "https://github.com/rizonesoft/ImpossibleSDK"
KINDS = ("family", "program")
_MEMBER_KEYS = {"name", "short", "header", "kind", "line", "site", "repository"}
# The words that each licence itself begins with, not its name: a text may name one that it is not.
_LICENCES = ((r"GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007 ", "GPL-3.0-only"), (r"Apache License Version 2\.0, January 2004 ", "Apache-2.0"),
             (r"(?:The )?(?:MIT License )?(?:\(MIT\) )?(?:Copyright .{1,300}? )?Permission is hereby granted, free of charge, to any person obtaining a copy of this software ", "MIT"))


class NotLooked(Exception):
    """What is needed to look could not be read, so nothing is known."""


class PageError(ValueError):
    """Everything that keeps the pages from being written, one line each."""

    def __init__(self, faults):
        self.faults = list(faults)
        super().__init__("\n".join(self.faults))


def check_family(data):
    """What is wrong with the family list."""
    members = data.get("members") if isinstance(data, dict) else None
    if not isinstance(members, list) or not members:
        return ["members: must be a list that is not empty"]
    faults, seen = [], set()
    for i, member in enumerate(members):
        where = f"members[{i}]"
        if not isinstance(member, dict) or set(member) != _MEMBER_KEYS:
            faults.append(f"{where}: must have exactly {', '.join(sorted(_MEMBER_KEYS))}")
            continue
        for key, most in (("name", 60), ("short", 30), ("line", 120)):
            faults += [f"{f}: {m}" for f, m in app_json._check_clean_text(member[key], f"{where}.{key}", 2, most, forbid_chars=app_json.PAGE_FORBIDDEN)]
        if member["kind"] not in KINDS:
            faults.append(f"{where}.kind: must be one of {', '.join(KINDS)}")
        if not isinstance(member["header"], bool):  # the header is as wide as that of impossibleos.co, so it takes only some
            faults.append(f"{where}.header: must be true or false")
        faults += [f"{f}: {m}" for f, m in app_json.check_address(member["site"], f"{where}.site")]
        faults += [f"{f}: {m}" for f, m in app_json.check_repository(member["repository"], f"{where}.repository")]
        if str(member["name"]).lower() in seen:
            faults.append(f"{where}.name: {member['name']!r} stands there twice")
        seen.add(str(member["name"]).lower())
    return faults


def family(path=SDK / "site/family.json"):
    try:
        data = Path(path).read_bytes()
    except OSError as error:  # this is of the SDK, so no fault of the program and nothing it can mend
        raise NotLooked(f"the list of the family cannot be read: {error}") from None
    return _members(data, Path(path).name)


def _members(data, name="family.json"):
    """The members in the bytes of a list, wherever they were read: a byte that is no text is refused here, for the folder and for a commit."""
    try:
        data, twice = app_json._parse_json_no_dups(data.decode("utf-8"))
    except UnicodeDecodeError as error:
        raise NotLooked(f"the list of the family cannot be read: {error}") from None
    except ValueError as error:
        raise PageError([f"{name}: {error}"]) from None
    faults = [message for _, message in twice] or check_family(data)
    if faults:
        raise PageError(f"{name}: {fault}" for fault in faults)
    return data["members"]


def family_at(commit):
    """The family as this commit of the SDK has it, whatever stands in the folder now."""
    done = subprocess.run(["git", "-c", f"safe.directory={SDK.as_posix()}", "-C", str(SDK), "show", f"{commit}:site/family.json"], capture_output=True)
    if done.returncode:
        raise NotLooked(f"the list of the family cannot be read: {done.stderr.decode('utf-8', 'replace').strip()}")
    return _members(done.stdout)


def shown(members, kind="family"):
    """The members that a page links, as (member, address). One without a public repository is not linked."""
    return [(m, m["site"] or m["repository"]) for m in members if m["kind"] == kind and m["repository"]]


def _file(root, name):
    """Whether the program has this file, and has it inside its own folder."""
    path = root / name
    return path.is_file() and path.resolve().is_relative_to(root.resolve())


def licence(path):
    """The name of the licence that a LICENSE file holds."""
    with path.open("rb") as file:
        start = " ".join(file.read(4096).decode("utf-8", "replace").split())
    found = next((name for words, name in _LICENCES if re.match(words, start)), None)
    if not found:
        raise PageError(["LICENSE: is none of " + ", ".join(name for _, name in _LICENCES)])
    return found


def manifest(root):
    """The checked app.json of the program itself, not of another one that a link leads to."""
    if (root / "app.json").exists() and not _file(root, "app.json"):
        raise PageError(["app.json: leads out of the program"])
    try:
        return app_json.load_file(root / "app.json")
    except app_json.AppJsonError as error:
        raise PageError(str(error).splitlines()) from None


def facts(program):
    """The checked app.json of a program, with what is read from its folder."""
    root = Path(program)
    data = manifest(root)
    if "page" not in data:
        raise PageError(["app.json: page: missing, and the pages of the program are made from it"])
    faults = []
    banners = [name for name in ("banner-dark.png", "banner-light.png") if _file(root, f"identity/{name}")]
    if len(banners) == 1:
        faults.append(f"identity: has {banners[0]} and not the other of banner-dark.png and banner-light.png")
    shots = []
    for shot in data["page"]["screenshots"]:
        widths = set()
        for theme in ("light", "dark"):
            name = f"docs/screenshots/{shot['name']}-{theme}.png"
            if not _file(root, name):
                faults.append(f"{name}: missing, and app.json names it")
                continue
            try:
                with (root / name).open("rb") as picture:
                    widths.add(png_look.size(picture.read(24))[0])  # whether it is whole, the check of the pictures says
            except (OSError, png_look.PngError) as error:
                faults.append(f"{name}: the picture {error}")
        if len(widths) > 1:
            faults.append(f"docs/screenshots/{shot['name']}-dark.png: is not as wide as the light one, and a README gives both one width")
        shots.append({**shot, "width": _display_width(max(widths, default=0))})
    held = None
    try:
        if not _file(root, "LICENSE"):
            raise PageError(["LICENSE: missing"])
        held = licence(root / "LICENSE")
    except PageError as error:
        faults += error.faults
    if faults:
        raise PageError(faults)
    return {**data["page"], "screenshots": shots, "name": data["name"], "label": data["label"], "version": data["version"], "licence": held,
            "banner": bool(banners), "build": _file(root, ".github/workflows/build.yml"), "released": data["version"] != "0.0.0" and "unreleased" not in data["page"],
            "held": data["version"] if "unreleased" in data["page"] else None}


def _display_width(pixels):
    """How wide a README shows a picture: as wide as the window was, and never wider than GitHub's page."""
    wide = pixels * 100 // SCALE
    return str(wide) if wide < README_WIDTH else "100%"


def _plain(text):
    """Text that Markdown shows as it is."""
    return re.sub(r"([\\`*_\[\]|~#])", r"\\\1", html.escape(text, quote=False))


def _picture(dark, light, alt, width):
    return (f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="{dark}">\n'
            f'  <source media="(prefers-color-scheme: light)" srcset="{light}">\n'
            f'  <img alt="{html.escape(alt)}" src="{light}" width="{width}">\n</picture>\n')


def _badge(text, picture, address):
    return f"[![{text}]({picture})]({address})\n"


def _from_source(fact):
    """What a reader types to build the program."""
    if not fact["repository"]:  # who reads this has the folder, and stands in it
        return f"git clone {SDK_URL}.git ../SDK\npython ../SDK/tools/bootstrap.py\npython ../SDK/tools/app_build.py .\n"
    return f"git clone {SDK_URL}.git SDK\ngit clone {fact['repository']}.git {fact['name']}\npython SDK/tools/bootstrap.py\npython SDK/tools/app_build.py {fact['name']}\n"


def parts(fact, members):
    """The generated parts of the README by name. One that has nothing to say is empty."""
    label, repository = _plain(fact["label"]), fact["repository"]
    head = '<div align="center">\n\n'
    if fact["banner"]:
        head += _picture("identity/banner-dark.png", "identity/banner-light.png", f"{fact['label']}: {fact['line']}", "100%") + "\n<br>\n<br>\n\n"
    else:
        head += f"# {label}\n\n"
    if fact["build"] and repository:
        head += _badge("Build", f"{repository}/actions/workflows/build.yml/badge.svg?branch=main", f"{repository}/actions/workflows/build.yml")
    head += _badge(f"License: {fact['licence']}", f"https://img.shields.io/badge/license-{fact['licence'].replace('-', '--')}-blue.svg", "LICENSE")
    head += _badge("Windows x64", "https://img.shields.io/badge/Windows-x64-0078D4", f"{SDK_URL}/blob/main/abi/tiers.json")
    head += _badge("For Impossible OS", "https://img.shields.io/badge/for-Impossible%20OS-1B6FE0", "https://impossibleos.co/")
    links = [f"[Website]({fact['address']})"] if fact["address"] else []
    links += [f"[{m['name']}]({address})" for m, address in shown(members) if m["repository"] != repository]
    head += "\n" + " · ".join(links) + f"\n\n</div>\n\n{_plain(fact['line'])}\n"
    if fact["released"]:
        status = f"> [!NOTE]\n> **Status: version {fact['version']} is out.**\n"
        get = f"[Download {label} {fact['version']}]({repository}/releases/tag/v{fact['version']}) for 64-bit Windows, or build it:\n" if repository else "Build it:\n"
    else:
        status = "> [!NOTE]\n> **Status: no release yet.** It is being built, and parts of it are missing.\n"
        get = "There is no download yet. Build it on Windows or in WSL, with Python 3.12 or newer (in WSL the command is `python3`):\n"
    get += (f"\n```\n{_from_source(fact)}```\n"
            "\nThe two folders stand beside each other. The build uses the commit of Impossible SDK that `sdk.json` names.\n")
    shots = "\n".join(_picture(*(f"docs/screenshots/{s['name']}-{theme}.png" for theme in ("dark", "light")), s["alt"], s["width"]) for s in fact["screenshots"])
    if shots:
        shots = f'<div align="center">\n\n{shots}\n</div>\n'
    return {"head": head, "status": status, "what": "".join(f"- {_plain(text)}\n" for text in fact["highlights"]), "screenshots": shots, "get": get,
            "licence": f"{fact['licence']}. See [LICENSE](LICENSE).\n"}


def _between(text, name):
    """Where the part stands: the first and the last place of what is between its marks."""
    opening, closing = f"<!-- page:{name} -->", f"<!-- /page:{name} -->"
    if text.count(opening) != 1 or text.count(closing) != 1 or text.index(opening) > text.index(closing):
        raise PageError([f"README.md: must have {opening} and then {closing}, once"])
    return text.index(opening) + len(opening), text.index(closing)


def _replace(path, data):
    """Written beside the old file first, so that a stop half way leaves the old one."""
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        if path.exists():
            shutil.copymode(path, name)
        else:
            os.chmod(name, 0o644)
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise


def _alone(text, name):
    """The marks of a part stand on lines of their own, and no heading of a person is between them: that is where a mark was moved."""
    start, end = _between(text, name)
    faults = [f"README.md: {mark} must stand alone on its line" for mark in (f"<!-- page:{name} -->", f"<!-- /page:{name} -->")
              if not re.search(rf"^{re.escape(mark)}\r?$", text, re.M)]
    if heading := re.search(r"^##+ .*$", text[start:end], re.M):
        faults.append(f"README.md: the part {name} holds {heading[0].strip()!r}, which is a person's: put <!-- /page:{name} --> before it")
    if faults:
        raise PageError(faults)
    return start, end


def readme(program, write=False, members=None):
    """The names of the parts of the README that were not as they should be. They are, once written."""
    root = Path(program)
    path = root / "README.md"
    want = parts(facts(root), family() if members is None else members)
    if not _file(root, "README.md"):
        raise PageError(["README.md: missing"])
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise PageError([f"README.md: not UTF-8 ({error})"]) from None
    line = "\r\n" if "\r\n" in text else "\n"
    old, faults, places = [], [], []
    for name in PARTS:
        try:
            places.append((*_alone(text, name), name))
        except PageError as error:
            faults += error.faults
    places.sort()
    faults += [f"README.md: the parts {a[2]} and {b[2]} stand in each other" for a, b in zip(places, places[1:]) if b[0] < a[1]]
    if not faults and [name for *_, name in places] != list(PARTS):
        faults = [f"README.md: the parts stand as {', '.join(name for *_, name in places)}, and their order is {', '.join(PARTS)}"]
    if faults:
        raise PageError(faults)
    for start, end, name in reversed(places):
        body = (f"\n\n{want[name]}\n" if want[name] else "\n").replace("\n", line)
        if text[start:end] != body:
            old.append(name)
            text = text[:start] + body + text[end:]
    if old and write:
        if path.read_bytes() != raw:
            raise PageError(["README.md: somebody changed it while its parts were made: run this again"])
        _replace(path, text.encode("utf-8"))
    return old[::-1]


SHOTS = "docs/screenshots"
THEMES = ("light", "dark")
SCALE = 200  # percent: sharp on the screens that show a README
LONGEST = 60  # seconds for one picture


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _take(capture, state, theme, scale=SCALE, repository=None):
    """The bytes of one picture. The program gets a new empty folder for its settings, so it shows nothing of this computer. In WSL
    that folder is on a disk of Windows, the one that the program's repository names if it names one: over the file share between
    the two a program can hold no file lock."""
    with contextlib.ExitStack() as stack:
        try:
            folder = stack.enter_context(windows_capture.capture_temp_dir("impossible-page-", repository))
            out, home = folder / "out", folder / "home"
            out.mkdir(), home.mkdir()
            target, own = (private_desktop._wsl_to_win(place) for place in (out, home))
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            raise PageError([f"{state}, {theme}: no folder for the picture: {error}"]) from None
        safe = {k: v for k, v in os.environ.items() if not re.search("TOKEN|SECRET|PASSWORD|KEY|GIT_CONFIG_", k.upper())}
        env = {**safe, "PYTHONDONTWRITEBYTECODE": "1", **{name: own for name in ("LOCALAPPDATA", "APPDATA", "USERPROFILE")}, "USERNAME": "person", "COMPUTERNAME": "computer"}
        try:
            done = private_desktop.run([str(capture), "--design-state", state, "--theme", theme, "--scale", str(scale), "--out", target],
                                       cwd=str(capture.parent), env=env, capture_output=True, timeout=LONGEST, force_private=True, max_output_bytes=1 << 16)
        except subprocess.TimeoutExpired:
            raise PageError([f"{state}, {theme}: {capture.name} did not end within {LONGEST} seconds"]) from None
        picture = out / f"{state}-{theme}.png"
        if done.returncode or not picture.is_file():
            raise PageError([f"{state}, {theme}: {capture.name} has no such picture (exit code {done.returncode})"])
        return picture.read_bytes()


def _obeyed(capture, taken, others, root):
    """What shows that the program did not heed the state, the theme or the scale it was asked for."""
    faults, seen = [], dict(others)
    for (name, theme), picture in taken.items():
        other = seen.setdefault(_digest(picture), (name, theme))
        if other != (name, theme):
            faults.append(f"{name}, {theme}: the picture is the same as that of {', '.join(other)}")
        try:
            large, small = png_look.size(picture), png_look.size(_take(capture, name, theme, 100, root))
        except png_look.PngError as error:
            faults.append(f"{name}, {theme}: the picture at 100 percent {error}")
            continue
        if any(abs(2 * a - b) > 4 for a, b in zip(small, large)):  # a line of one pixel stays one
            faults.append(f"{name}, {theme}: is {large[0]} by {large[1]} at {SCALE} percent and {small[0]} by {small[1]} at 100")
    return faults


def screenshots(program, built=None, write=False, look=False):
    """The names of the pictures that were not made from the program as it is. They are, once written.
    With look, a picture that the changed program still makes byte for byte is not old."""
    root = Path(program)
    data = manifest(root)
    if not (root / SHOTS).resolve().is_relative_to(root.resolve()):
        raise PageError([f"{SHOTS}: leads out of the program"])
    shots = data.get("page", {}).get("screenshots", [])
    record = root / SHOTS / "made-from.json"
    try:
        old = json.loads(record.read_text(encoding="utf-8"))
        old = old if isinstance(old, dict) else {}
    except (OSError, ValueError):
        old = {}
    if not shots:
        return []
    capture = Path(built or root / "build" / bootstrap.host()) / f"{data['name']}-capture.exe"
    if not capture.is_file():
        raise PageError([f"{capture.name}: is not built, and it makes the pictures that app.json names"])
    of = _digest(capture.read_bytes())
    names, faults, taken, asked, new, kept = [], [], {}, {}, {}, {}
    for shot in shots:
        name = shot["name"]
        paths = {theme: root / SHOTS / f"{name}-{theme}.png" for theme in THEMES}
        has = {theme: _digest(path.read_bytes()) if path.is_file() else None for theme, path in paths.items()}
        if old.get(name) == {"program": of, "scale": SCALE, **has}:
            new[name] = old[name]
            kept |= {digest: (name, theme) for theme, digest in has.items()}
            continue
        if look:
            now = {(name, theme): _take(capture, name, theme, repository=root) for theme in paths}
            if all(path.is_file() and now[name, theme] == path.read_bytes() for theme, path in paths.items()):
                bad = [f"{name}, {theme}: the picture {fault}" for (_, theme), picture in now.items() if (fault := png_look.fault(picture))]
                faults += bad
                asked |= {} if bad else now
                continue
        names.append(name)
        if not write:
            continue
        for theme, path in paths.items():
            try:
                taken[path] = asked[name, theme] = _take(capture, name, theme, repository=root)
                fault = png_look.fault(taken[path]) or (None if _take(capture, name, theme, repository=root) == taken[path] else "is another one each time")
                if fault:
                    raise PageError([f"{name}, {theme}: the picture {fault}"])
            except PageError as error:
                faults += error.faults
        new[name] = {"program": of, "scale": SCALE, **{theme: _digest(taken[path]) for theme, path in paths.items() if path in taken}}
    faults = faults or _obeyed(capture, asked, kept, root)
    if faults:
        raise PageError(faults)
    if write and (taken or new != old):
        (root / SHOTS).mkdir(parents=True, exist_ok=True)
        for path, picture in taken.items():
            _replace(path, picture)
        _replace(record, (json.dumps(new, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return names


def site(program, members=None):
    """The files of the website of a program by name."""
    import program_site
    fact = facts(program)
    get = (f"<p>Download version {html.escape(fact['version'])} for 64-bit Windows, or build it yourself.</p>" if fact["released"]
           else "<p>There is no download yet. You can build it on Windows or in WSL, with Python 3.12 or newer. In WSL the command is <code>python3</code>.</p>")
    get += "<p>The two folders stand beside each other. The build uses the commit of Impossible SDK that <code>sdk.json</code> names.</p>"
    try:
        return program_site.Site(program, fact, shown(members or family())).build(get, _from_source(fact))
    except program_site.SiteError as error:
        raise PageError(error.faults) from None


def _get(url, token=None):
    """(status, body), and status 0 when there was no answer."""
    import web
    return web.get(url, token=token)


def about(fact, get=_get):
    """(what the About box on GitHub says else than app.json, what is not known)."""
    where = fact["repository"].removeprefix("https://github.com/")
    status, body = get(f"https://api.github.com/repos/{where}", token=os.environ.get("GH_TOKEN"))
    if status != 200:
        return [], [f"the About box of {where}: {status or 'no answer'}"]
    try:
        said = json.loads(body)
        said = {"description": said["description"] or "", "homepage": (said["homepage"] or "").rstrip("/"), "topics": sorted(said["topics"])}
    except (ValueError, KeyError, TypeError):
        return [], [f"the About box of {where}: an answer that is none"]
    old, unknown = [], []
    if fact["released"]:  # the pages link it
        status = get(f"https://api.github.com/repos/{where}/releases/tags/v{fact['version']}", token=os.environ.get("GH_TOKEN"))[0]
        if status == 404:
            old.append(f"{where}: has no release v{fact['version']}, and the pages offer it")
        elif status != 200:
            unknown.append(f"the release v{fact['version']} of {where}: {status or 'no answer'}")
    elif fact["version"] != "0.0.0":  # made, and said to be kept back
        status = get(f"https://api.github.com/repos/{where}/releases/tags/v{fact['version']}", token=os.environ.get("GH_TOKEN"))[0]
        if status == 200:
            old.append(f"{where}: has the release v{fact['version']}, and app.json says that it is unreleased")
        elif status != 404:
            unknown.append(f"the release v{fact['version']} of {where}: {status or 'no answer'}")
    want = {"description": fact["line"], "homepage": (fact["address"] or "").rstrip("/"), "topics": sorted(fact["topics"])}
    return old + [f"the {name} of {where} on GitHub is {json.dumps(said[name], ensure_ascii=False)}, and app.json says {json.dumps(want[name], ensure_ascii=False)}"
            for name in want if said[name] != want[name]], unknown


NOT_ASKED = ": not asked for, because nobody answers"


def published(files, address, get=_get, digests=False, bodies=None):
    """(the files of the live website that are not those of this program, what is not known). Every file is looked at; where
    twenty get no answer, the others are not asked for either. With digests, files has the SHA-256 of each and not its bytes.
    What is live and right goes into bodies, when that is given."""
    from web import address_of
    address, mark = address.rstrip("/"), int(time.time())
    names = sorted(name for name in files if name != "CNAME")  # GitHub keeps it

    silent = []

    def look(name):
        if len(silent) >= 20:
            return None, f"{address}/{name}{NOT_ASKED}"
        missing = name == "404.html"
        status, body = get(f"{address}/{f'nothing-is-here-{mark}' if missing else address_of(name)}?at={mark}")
        want = files[name] if isinstance(files[name], bytes) else files[name].encode("utf-8")
        right = (status == 404) == missing and (_digest(body).encode() if digests else body) == want
        if right and bodies is not None:
            bodies[name] = body
        if status in (200, 404):
            return (None if right else f"{address}/{name}: is not what the program says ({status})"), None
        silent.append(name)
        return None, f"{address}/{name}: {status or 'no answer'}"
    with ThreadPoolExecutor(16) as pool:
        found = list(pool.map(look, names))
    return [old for old, _ in found if old], [unknown for _, unknown in found if unknown]


def prose(root, fact):
    """What the words of a person in the README say that is not so, or link that is not there. Nobody but a person changes them."""
    from pages import Marks, MarkdownIt, not_so
    text = (root / "README.md").read_text(encoding="utf-8")

    def read(name):
        return next(((at / name).read_text(encoding="utf-8", errors="replace") for at in (root, SDK) if _file(at, name)), None)
    wrong = not_so(text, lambda name: read(name) is not None, read, (fact["label"], fact["version"]))
    page = MarkdownIt("commonmark").enable("table").render(text)
    if fact["held"] and app_json.page_names_version(page, fact["held"]):
        wrong.append(f"names version {fact['held']}, and app.json says that it is not out")
    for href in dict.fromkeys(Marks(page).hrefs):
        path = href.partition("#")[0]
        if path and not re.match(r"[a-z][a-z0-9+.-]*:|//", path, re.I):
            there = (root / urllib.parse.unquote(path)).resolve()
            if not there.is_relative_to(root.resolve()) or not there.exists():
                wrong.append(f"leads nowhere: {href}")
    return wrong


def held_back(root, fact):
    """The guides that name a version which is not out, of a program that has no website yet, whose pages would be looked at."""
    if not fact["held"]:
        return []
    import program_site
    site = program_site.Site(root, fact, [])
    site.read()
    return [fault for fault in site.faults if fault.endswith(program_site.HELD)]


def outward(files, address, repository, get=_get):
    """(the links of the site that lead to a page that is gone, the ones where nobody answered). A server that answers and refuses is there."""
    from pages import check_links
    from web import UNTRUSTED
    edit, seen = f"{repository}/edit/", f"{repository}/blob/"  # GitHub asks for a sign-in before an edit, so the file itself is asked for
    links = check_links(files, address.rstrip("/") + "/", lambda _: None)
    urls = sorted({seen + u.removeprefix(edit) if u.startswith(edit) else u for u in links if u.startswith("https://")})
    with ThreadPoolExecutor(6) as pool:
        said = list(zip(urls, pool.map(lambda url: get(url)[0], urls)))
    wrong = {404: "is not there any more", 410: "is not there any more", UNTRUSTED: "has no good certificate"}
    return ([f"the website links to {url}, which {wrong[status]}" for url, status in said if status in wrong],
            [f"the link of the website to {url}: {status or 'no answer'}" for url, status in said if status not in wrong and (status in (0, 429) or status >= 500)])


def check(program, built=None, pictures=True, online=False, members=None, get=_get, live_site=True, incomplete=None):
    """(what is not as the program says, what is not known because nobody answered). Nothing is written."""
    old, unknown = [], []
    try:
        fact, members = facts(program), members or family()
        old += [f"README.md: the part {name} is old: run python3 tools/program_pages.py readme" for name in readme(program, members=members)]
    except PageError as error:
        if incomplete is not None:
            incomplete.append("readme")
        return error.faults, []
    if fact["repository"] and fact["repository"] not in [m["repository"] for m in members]:
        old.append(f"site/family.json of Impossible SDK: {fact['repository']} is missing")
    old += [f"README.md: {fault}" for fault in prose(Path(program), fact)]
    if pictures:
        try:
            old += [f"docs/screenshots: {name} is old: run python3 tools/program_pages.py screenshots" for name in screenshots(program, built, look=True)]
        except PageError as error:
            if incomplete is not None:
                incomplete.append("screenshots")
            old += error.faults
    files = None
    if fact["address"] and fact["repository"]:
        try:
            files = site(program, members=members)
        except PageError as error:
            if incomplete is not None:
                incomplete.append("site")
            old += error.faults
    else:
        old += held_back(Path(program), fact)
    if online and fact["repository"]:
        checks = [about(fact, get)]
        if files:
            if live_site:
                bodies = {}
                checks.append(published(files, fact["address"], get, bodies=bodies))
                if incomplete is not None:
                    unscanned = sorted(name for name in files if name.endswith(".html") and name not in bodies)
                    if unscanned:
                        incomplete.append(f"published html ({len(unscanned)})")
            checks.append(outward(files, fact["address"], fact["repository"], get))
        for more in checks:
            old, unknown = old + more[0], unknown + more[1]
    return old, unknown


def new_readme(label, prose):
    """The README of a new program: every part, with its prose between them. readme() fills the parts."""
    mark = {name: f"<!-- page:{name} -->\n<!-- /page:{name} -->\n" for name in PARTS}
    return (f"{mark['head']}\n{mark['status']}\n{mark['what']}\n{mark['screenshots']}\n## How do I get {_plain(label)}?\n\n{mark['get']}\n"
            f"{prose}\n## License\n\n{mark['licence']}")


def pinned_tool(program):
    """This tool as the SDK has it that the program is pinned to, or None when that is this one, with nothing of it changed. app_build.py
    checks the pages with that one, whose list of the family may be another. A copy of a commit has no history and is asked for itself."""
    if not (Path(program) / "sdk.json").is_file() or not (SDK / ".git").exists():
        return None
    import app_build
    commit = app_build.pinned(Path(program))
    same = subprocess.run(["git", "-c", f"safe.directory={SDK.as_posix()}", "-C", str(SDK), "diff", "--quiet", commit, "--", "tools", "site", "abi"], capture_output=True)
    if same.returncode == 0:
        return None
    tool = app_build.sdk_at(commit) / "tools/program_pages.py"
    if not tool.is_file():
        raise PageError([f"sdk.json: the SDK at {commit[:8]} does not write a README yet: name a newer commit first"])
    return tool


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, about in (("readme", "the generated parts of README.md"), ("screenshots", f"the pictures of {SHOTS}"), ("site", "the website"), ("check", "everything")):
        one = commands.add_parser(name, help=about)
        one.add_argument("program", type=Path)
        if name == "check":
            one.add_argument("--live", action="store_true", help="ask GitHub and the website too")
            one.add_argument("--no-pictures", action="store_true", help="for a computer where the program is not built")
        else:
            one.add_argument("--check", action="store_true", help="write nothing, and fail when something is not as it should be")
        if name == "site":
            one.add_argument("--links", action="store_true", help="follow the links that leave the site, and fail on one that is gone or does not answer")
            one.add_argument("--out", type=Path, help="folder for the site; one that holds something else is refused")
            one.add_argument("--audit", action="store_true", help="audit the staged site before swapping it into --out")
        if name in ("screenshots", "check"):
            one.add_argument("--built", type=Path, help="build folder (default <program>/build/<host>)")
    args = parser.parse_args()
    if args.command == "site" and args.check == bool(args.out):
        parser.error("site needs --out DIR, or --check without it")
    if args.command == "site" and args.check and args.audit:
        parser.error("site --audit cannot be used with --check")
    try:
        if args.command in ("readme", "check") and (tool := pinned_tool(args.program)):
            raise SystemExit(subprocess.run([sys.executable, "-B", str(tool), *sys.argv[1:]], close_fds=False).returncode)  # it holds the copy of the SDK too
        if args.command == "check":
            old, unknown = check(args.program, args.built, pictures=not args.no_pictures, online=args.live)
            for text in unknown:
                print(f"not known: {text}")
            if old:
                raise PageError(old)
            if unknown:  # nobody answered, so nobody looked
                raise SystemExit(1)
            print("check: the pages say what the program says")
            return
        if args.command == "site":
            import program_site
            files = site(args.program)
            if args.out:
                try:
                    out_abs = Path(os.path.abspath(args.out))
                    prog_abs = Path(os.path.abspath(args.program))
                    raw_in_prog = args.out.absolute().is_relative_to(args.program.absolute())
                    boundary = args.program if (raw_in_prog or out_abs.is_relative_to(prog_abs)) else None
                    if args.audit:
                        state = {}
                        staged = program_site.stage(files, args.out, boundary=boundary, _state=state)
                        audit_script = SDK / "tools/site/a11y/audit.mjs"
                        try:
                            run = subprocess.run(["node", str(audit_script), str(staged), "program"])
                            if run.returncode:
                                shutil.rmtree(staged, ignore_errors=True)
                                raise PageError([f"audit failed (exit {run.returncode}); previous site at {args.out} kept"])
                            program_site.promote(staged, args.out, **state)
                        except BaseException:
                            if staged.exists():
                                shutil.rmtree(staged, ignore_errors=True)
                            raise
                    else:
                        program_site.write(files, args.out, boundary=boundary)
                except program_site.SiteError as error:
                    raise PageError(error.faults) from None
            if args.links:
                fact = facts(args.program)
                gone, unknown = outward(files, fact["address"], fact["repository"])
                for text in unknown:
                    print(f"not known: {text}")
                if gone:
                    raise PageError(gone)
                if unknown:  # nobody answered, so nobody looked
                    raise SystemExit(1)
            print(f"site: {sum(name.endswith('.html') for name in files)} pages" + (f" in {args.out}" if args.out else ", as they should be"))
            return
        if args.command == "readme":
            old, what = readme(args.program, write=not args.check), "README.md: the part"
        else:
            old, what = screenshots(args.program, args.built, write=not args.check), "screenshot"
    except PageError as error:
        raise SystemExit("\n".join(f"error: {fault}" for fault in error.faults))
    except NotLooked as error:
        raise SystemExit(f"not known: {error}")
    if args.check and old:
        raise SystemExit("\n".join(f"error: {what} {name} is old: run python3 tools/program_pages.py {args.command} {args.program}" for name in old))
    print(f"{args.command}: {', '.join(old) + ' written' if old else 'as it should be'}")


if __name__ == "__main__":
    main()
