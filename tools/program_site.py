"""The website of a program: a home page and the pages of docs/guide, from site/program and the facts of app.json.
tools/program_pages.py starts it. Every page is checked before a file is written."""
import contextlib
import hashlib
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SDK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SDK / "tools"), str(SDK / "tools/site")]
import app_json
import png_look
from pages import MarkdownIt, check_links, clean, code_block, found_by, not_so, render
from web import address_of

SDK_URL = "https://github.com/rizonesoft/ImpossibleSDK"


class SiteError(ValueError):
    def __init__(self, faults):
        self.faults = list(faults)
        super().__init__("\n".join(self.faults))


# A colour for the program, from its icon

def _light(colour):
    parts = [c / 255 for c in colour]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    a, b = sorted((_light(a), _light(b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _mix(colour, other, share):
    return tuple(round(c + (o - c) * share) for c, o in zip(colour, other))


def _hex(colour):
    return "#%02x%02x%02x" % colour


def own_colour(rows):
    """The strongest colour of an icon: the kind of colour that covers the most of it, weighed by how strong it is."""
    kinds = {}
    for row in rows:
        for r, g, b, a in row:
            strong = max(r, g, b) - min(r, g, b)
            if a > 200 and strong > 60:
                top = max(r, g, b)
                hue = ((g - b) / strong % 6 if top == r else (b - r) / strong + 2 if top == g else (r - g) / strong + 4)
                kind = kinds.setdefault(int(hue * 2), [0, 0, 0, 0])
                for i, c in enumerate((r, g, b, 1)):
                    kind[i] += c * strong
    if not kinds:
        return 10, 95, 196  # an icon without colour takes that of the family
    r, g, b, weight = max(kinds.values(), key=lambda kind: kind[3])
    return round(r / weight), round(g / weight), round(b / weight)


def theme(colour):
    """The colour as text and as a button in light and in dark, each at 4.5 to 1 or more on every ground it stands on."""
    light = dark = colour
    lit = _mix(colour, (255, 255, 255), 0.84)
    dim = _mix(colour, (10, 15, 28), 0.76)
    while min(contrast(light, ground) for ground in ((255, 255, 255), (233, 240, 250), lit)) < 4.6:
        light = _mix(light, (0, 0, 0), 0.06)
    while min(contrast(dark, ground) for ground in ((20, 30, 51), (34, 48, 74), dim)) < 4.6 or contrast(dark, (0, 19, 31)) < 4.6:
        dark = _mix(dark, (255, 255, 255), 0.06)
    return {"light": _hex(light), "dark": _hex(dark), "light_ground": _hex(lit), "dark_ground": _hex(dim)}


HERO = 560  # the most pixels that the first picture may be high, so that it fits a window
# What a guide has for GitHub that is no Markdown: comments, and a picture in both themes as the README has it.
HELD = ", and app.json says that it is not out"
COMMENT = re.compile(r"^ {0,3}<!--(?:(?!-->).)*-->", re.S | re.M)
PICTURE = re.compile(r'''<picture>\s*<source media="\(prefers-color-scheme: dark\)" srcset="\.\./screenshots/([a-z0-9-]+)-dark\.png">\s*'''
                     r'''(?:<source media="\(prefers-color-scheme: light\)" srcset="\.\./screenshots/\1-light\.png">\s*)?'''
                     r'''<img alt="([^"<>]+)" src="\.\./screenshots/\1-light\.png"(?: width="\d+%?")?>\s*</picture>''')


def _git_commit(root):
    """40-hex HEAD commit when root is a Git checkout; empty string for non-git folders; SiteError if .git exists and HEAD cannot be established."""
    root = Path(root)
    if not (root / ".git").exists():
        return ""
    try:
        done = subprocess.run(
            ["git", "-c", f"safe.directory={root.resolve().as_posix()}", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise SiteError([f"{root}: git commit could not be established for site publication: {error}"]) from None
    sha = done.stdout.strip()
    if done.returncode or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise SiteError([f"{root}: git commit could not be established for site publication"])
    return sha


class Site:
    def __init__(self, root, fact, members):
        self.root, self.fact, self.members = Path(root), fact, members
        self.files, self.faults, self.docs, self.commit = {}, [], [], ""

    def fault(self, text):
        self.faults.append(text)

    def fill(self, name, **values):
        text = (SDK / "site/program" / name).read_text(encoding="utf-8")
        # One pass: what a value holds is never filled again.
        return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], text)

    def header(self, base, current=""):
        links = [(f"{base}docs/", "Docs", "", current == "docs")] if self.docs else []
        links += [(address, m["short"], m["name"], False) for m, address in self.members if m["header"]]
        links += [(self.fact["repository"], "GitHub", "", False)]
        nav = "".join(f'<a href="{html.escape(href)}"{f""" title="{html.escape(title)}" """.rstrip() if title else ""}{" aria-current=true" if on else ""}>{clean(text)}</a>'
                      for href, text, title, on in links)
        search = ('<div class="search"><label class="sr" for="q">Search the docs</label><input id="q" type="search" placeholder="Search docs" autocomplete="off" role="combobox" '
                  'aria-expanded="false" aria-controls="results" aria-autocomplete="list" aria-keyshortcuts="/ Control+k Meta+k"><kbd aria-hidden="true">/</kbd>'
                  '<span id="q-status" class="sr" role="status" aria-live="polite"></span>'
                  '<div id="results-box" class="results-box" hidden><ul id="results" class="results" role="listbox" aria-label="Search results" hidden></ul>'
                  '<button id="q-retry" class="retry" type="button" hidden>Retry search</button></div></div>') if self.docs else ""
        return self.fill("header.html", base=base, label=clean(self.fact["label"]), nav=nav, search=search).rstrip("\n")

    def footer(self):
        links = "".join(f'<a href="{html.escape(address)}">{clean(m["name"])}</a>' for m, address in self.members)
        repository = self.fact["repository"]
        published = f'. Published from <a href="{html.escape(repository)}/commit/{self.commit[:7]}"><code>{self.commit[:7]}</code></a>' if self.commit else ""
        return (f'<footer><div class="wrap"><span>{links}<a href="{repository}">GitHub</a><a href="{repository}/issues">Issues</a></span>'
                f'<span>{clean(self.fact["licence"])}. Built by Rizonetech (Pty) Ltd with <a href="{SDK_URL}">Impossible SDK</a>{published}</span></div></footer>')

    def shot(self, shot, first=False, base=""):
        load = ' fetchpriority="high"' if first else ' loading="lazy"'
        pictures = ""
        for theme_name, kind in (("light", "day"), ("dark", "night")):
            name = f"img/{shot['name']}-{theme_name}.png"
            path = self.root / f"docs/screenshots/{shot['name']}-{theme_name}.png"
            if not self.own(f"docs/screenshots/{shot['name']}-{theme_name}.png"):
                self.fault(f"docs/screenshots/{shot['name']}-{theme_name}.png: missing, and a page shows it")
                continue
            self.files[name] = path.read_bytes()
            fault = png_look.fault(self.files[name])
            if fault:
                self.fault(f"docs/screenshots/{shot['name']}-{theme_name}.png: the picture {fault}")
                continue
            width, height = (length / 2 for length in png_look.size(self.files[name]))  # taken at 200 percent
            if first and height > HERO:
                width, height = width * HERO / height, HERO
            pictures += f'<img class="{kind}" src="{base}{name}" alt="{html.escape(shot["alt"])}" width="{round(width)}" height="{round(height)}"{load}>'
        return f'<figure class="shot">{pictures}</figure>'

    def home(self, get, build):
        fact = self.fact
        shots = [self.shot(s, first=not i) for i, s in enumerate(fact["screenshots"])]
        has_building = any(d["name"] == "building" for d in self.docs)
        actions = [(f"{fact['repository']}/releases/tag/v{fact['version']}", f"Download {fact['label']}")] if fact["released"] else []
        actions += [("docs/", "Read the docs")] if self.docs else []
        if not fact["released"] and has_building:
            actions += [("docs/building.html", "Build from source")]
        actions += [(fact["repository"], "See the source")]
        if has_building and "docs/building.html" not in get:
            get += '<p><a href="docs/building.html">Read the full build instructions</a>.</p>'
        buttons = "".join(f'<a class="btn{"" if i else " acc"}" href="{html.escape(href)}">{clean(text)}</a>' for i, (href, text) in enumerate(actions))
        good = "".join(f"<li>{clean(text)}</li>" for text in fact["highlights"])
        self.files["index.html"] = self.fill(
            "home.html", label=html.escape(fact["label"]), line=html.escape(fact["line"]), address=self.address, header=self.header(""), footer=self.footer(),
            shape="hg" if shots else "one", first=shots[0] if shots else "", actions=buttons,
            status=clean(f"Version {fact['version']} for 64-bit Windows." if fact["released"] else "No release yet. It is being built, and parts of it are missing."),
            highlights=f'<section class="band"><div class="wrap"><h2>What does it do?</h2><ul class="good">{good}</ul></div></section>\n' if good else "",
            pictures=f'<section><div class="wrap"><h2>How does it look?</h2><div class="shots">{"".join(shots[1:])}</div></div></section>\n' if shots[1:] else "",
            get=get, build=code_block(build, "sh", "Terminal"))

    # The pages of docs/guide

    def target(self, href, where, base_dir=None):
        if "://" in href or href.startswith(("#", "mailto:")):
            if not href.startswith(("https://", "#", "mailto:")):
                self.fault(f"{where}: no link a page may have: {href}")
                return "#"
            return href
        path, _, part = href.partition("#")
        base = base_dir if base_dir is not None else (self.root / "docs/guide")
        there = (base / path).resolve()
        if ":" in path or not there.is_relative_to(self.root.resolve()) or not there.exists():
            self.fault(f"{where}: leads nowhere: {href}")
            return "#"
        part = f"#{part}" if part else ""
        if there == (self.root / "docs/building.md").resolve() and self.own("docs/building.md"):
            return "building.html" + part
        if there.parent == (self.root / "docs/guide").resolve() and there.suffix == ".md":
            return there.stem + ".html" + part
        kind = "tree" if there.is_dir() else "blob"
        return f"{self.fact['repository']}/{kind}/main/{there.relative_to(self.root.resolve()).as_posix()}{part}"

    def source(self, name):
        """The text of a file of the program, or of the SDK whose tools its guide may name."""
        return next((path.read_text(encoding="utf-8", errors="replace") for root in (self.root.resolve(), SDK)
                     if (path := (root / name).resolve()).is_relative_to(root) and path.is_file()), None)

    def guide(self, text):
        """(the text of a guide without the comments that stand by themselves, its pictures by the word that holds their place)."""
        lines, pictures = text.split("\n"), {}

        def hold(found):
            word = f"picture{secrets.token_hex(12)}"
            pictures[word] = self.shot({"name": found[1], "alt": html.unescape(found[2])}, base="../")
            return f"\n\n{word}\n\n"
        # A page is made without the HTML of its guide, and then code may begin where a block of HTML would hold it.
        code = [block.map for block in MarkdownIt("commonmark", {"html": False}).parse(text) if block.type in ("fence", "code_block")]
        for block in MarkdownIt("commonmark").parse(text):
            if block.type != "html_block" or block.level or any(first <= block.map[0] < end for first, end in code):
                continue
            first, end = block.map
            whole = block.content.strip()
            if PICTURE.match(whole) or COMMENT.match(whole):  # each picture a paragraph of its own, whatever stands beside it
                lines[first:end] = ["\n" + PICTURE.sub(hold, COMMENT.sub("", whole)) + "\n"] + [""] * (end - first - 1)
        return "\n".join(lines), pictures

    def _no_symlinks(self, path, root):
        """Whether path and every ancestor down to root (exclusive of root itself) are free of symlinks."""
        root = Path(root)
        cur = Path(path)
        while True:
            if cur.is_symlink():
                return False
            if cur == root or cur == cur.parent:
                return True
            cur = cur.parent

    def own(self, name):
        """Whether the program has this file, and has it inside its own folder with no symlink along the way."""
        raw = self.root / name
        if not self._no_symlinks(raw, self.root):
            return False
        path = raw.resolve()
        return path.is_file() and path.is_relative_to(self.root.resolve())

    def _read_doc(self, path, where, stem, source_path):
        text = path.read_text(encoding="utf-8")
        text, pictures = self.guide(text)
        title, _, rest = text.strip().partition("\n")
        for wrong in not_so(text, lambda name: self.source(name) is not None, self.source, (self.fact["label"], self.fact["version"])):
            self.fault(f"{where}: {wrong}")
        body = render(rest, where, self.fault, lambda t: code_block(t.content, "sh" if t.info.split()[:1] == ["sh"] else "", t.info.split()[0] if t.info.split() else ""),
                      lambda href: self.target(href, where, base_dir=path.parent))
        for word, shown in pictures.items():
            if f"<p>{word}</p>" not in body:
                self.fault(f"{where}: a picture stands where a page cannot show it: put an empty line before and after it")
            body = body.replace(f"<p>{word}</p>", shown)
        if self.fact["held"] and app_json.page_names_version(clean(title) + body, self.fact["held"]):
            self.fault(f"{where}: names version {self.fact['held']}{HELD}")
        lead = re.match(r"<p>(.*?)</p>\s*", body, re.S)
        if not title.startswith("# ") or not lead:
            self.fault(f"{where}: must begin with a title and one paragraph")
            return
        self.docs.append({"name": stem, "title": title[2:].strip(), "lead": lead[1], "body": body[lead.end():], "source": source_path})

    def read(self):
        guide_dir = self.root / "docs/guide"
        for path in sorted(guide_dir.glob("*.md")):
            where = f"docs/guide/{path.name}"
            if path.is_symlink() or not self.own(where):
                self.fault(f"{where}: must be a file of the program itself, with no symlink along the way")
                continue
            if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", path.stem) or path.stem == "index":
                self.fault(f"{where}: must be called by small letters, digits and single dashes, not index")
            self._read_doc(path, where, path.stem, where)
        if not self._no_symlinks(guide_dir, self.root) and not self.faults:
            self.fault("docs/guide: must be a folder of the program itself, with no symlink along the way")
        building_raw = self.root / "docs/building.md"
        if building_raw.is_symlink() or (building_raw.exists() and not self._no_symlinks(building_raw, self.root)):
            self.fault("docs/building.md: must be a file of the program itself, with no symlink along the way")
            return
        if self.own("docs/building.md"):
            if any(d["name"] == "building" for d in self.docs):
                self.fault("docs/building.md: collides with docs/guide/building.md (both map to docs/building.html)")
                return
            self._read_doc(building_raw, "docs/building.md", "building", "docs/building.md")

    def document(self, doc):
        side = "".join(f'<li><a href="{d["name"]}.html"{" aria-current=page" if d is doc else ""}>{clean(d["title"])}</a></li>' for d in self.docs)
        heads = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', doc["body"], re.S)
        toc = "<p>On this page</p><ul>" + "".join(f'<li><a href="#{i}">{re.sub(r"</?a[^>]*>", "", t)}</a></li>' for i, t in heads) + "</ul>" if heads else ""
        file = doc.get("source", f"docs/guide/{doc['name']}.md")
        edit = (f'<span>Written in <a href="{self.fact["repository"]}/blob/main/{file}"><code>{file}</code></a></span><a href="{self.fact["repository"]}/edit/main/{file}">Edit this page</a>'
                if doc["name"] != "index" else "")
        body = (f'<div class="layout"><nav class="side" aria-label="Documentation" tabindex="0"><ul>{side}</ul></nav>\n'
                f'<main class="doc" id="main" tabindex="-1"><h1>{clean(doc["title"])}</h1><p class="lead">{doc["lead"]}</p>\n{doc["body"]}\n<div class="truth">{edit}</div></main>\n'
                f'<aside class="toc" aria-label="On this page" tabindex="0">{toc}</aside></div>')
        plain = html.unescape(re.sub(r"<[^>]+>", "", doc["lead"]))
        self.page(f"docs/{doc['name']}.html", "../", doc["title"], plain, body, "docs")

    def page(self, name, base, title, description, body, current=""):
        path = address_of(name)
        found = name != "404.html"
        self.files[name] = self.fill("page.html", base=base, title=clean(title), description=html.escape(description[:200]), label=clean(self.fact["label"]), body=body,
                                     robots="" if found else '<meta name="robots" content="noindex">', canonical=f'<link rel="canonical" href="{self.address}{path}">\n' if found else "",
                                     header=self.header(base, current), footer=self.footer())

    def index(self):
        entries = []
        for doc in self.docs:
            text = lambda piece: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", piece))).strip()  # noqa: E731
            start = re.split(r"<h[23] ", doc["body"], maxsplit=1)[0]  # what stands before the first heading
            codes = dict.fromkeys(html.unescape(c).strip() for c in re.findall(r"<code>([^<]+)</code>", doc["lead"] + start) if c.strip())
            entries.append({"t": doc["title"], "h": "", "u": f"{doc['name']}.html", "x": text(f"{doc['lead']} {start}")[:240], **({"k": " ".join(codes)} if codes else {})})
            entries += found_by(doc["name"], doc["title"], doc["body"])
        return entries

    def build(self, get, build):
        fact, identity = self.fact, self.root / "identity"
        self.faults += [f"app.json: page.{name}: a website needs it" for name in ("address", "repository") if not fact[name]]
        self.faults += [f"identity/{name}: missing, or outside the program" for name in ("icon-256.png", "icon.ico") if not self.own(f"identity/{name}")]
        if fact["address"] and fact["address"].rstrip("/").count("/") > 2:  # the domain is the site's own, and the page that is not found names its files from the root
            self.fault(f"app.json: page.address: a website of its own stands at the root of its host, and not at {fact['address']}")
        if self.faults:
            raise SiteError(self.faults)
        self.address = fact["address"].rstrip("/") + "/"
        self.commit = _git_commit(self.root)
        self.read()
        self.home(get, build)
        for doc in self.docs:
            self.document(doc)
        if self.docs:
            at_home = lambda d: d["lead"].replace('href="#', f'href="{d["name"]}.html#')  # noqa: E731
            rows = "".join(f'<li><a href="{d["name"]}.html">{clean(d["title"])}</a><span>{at_home(d)}</span></li>' for d in self.docs)
            self.document({"name": "index", "title": "Documentation", "lead": clean(f"How to use {fact['label']}."), "body": f'<ul class="toc-list">{rows}</ul>'})
            self.files["docs/search.json"] = json.dumps(self.index(), ensure_ascii=False, separators=(",", ":"))
        self.page("404.html", "/", "Not found", "This page is not here.",
                  '<main class="wrap phome" id="main" tabindex="-1"><h1>This page is not here</h1><p>It may have moved. Start again from <a href="/index.html">the first page</a>.</p></main>')
        try:
            colours = theme(own_colour(png_look.read((identity / "icon-256.png").read_bytes())[2]))
        except png_look.PngError as error:
            raise SiteError([f"identity/icon-256.png: {error}"]) from None
        self.files["style.css"] = (SDK / "site/style.css").read_text(encoding="utf-8") + re.sub(r"\{\{(\w+)\}\}", lambda m: colours[m[1]], (SDK / "site/program/style.css").read_text(encoding="utf-8"))
        self.files["app.js"] = (SDK / "site/app.js").read_text(encoding="utf-8")
        self.files["icon.png"], self.files["favicon.ico"] = (identity / "icon-256.png").read_bytes(), (identity / "icon.ico").read_bytes()
        social = identity / "social-preview.png"
        self.files["social.png"] = (social if self.own("identity/social-preview.png") else identity / "icon-256.png").read_bytes()
        self.files["CNAME"] = self.address.split("/")[2] + "\n"
        self.files["robots.txt"] = f"User-agent: *\nAllow: /\nSitemap: {self.address}sitemap.xml\n"
        urls = "".join(f"<url><loc>{self.address}{address_of(n)}</loc></url>" for n in sorted(self.files) if n.endswith(".html") and n != "404.html")
        self.files["sitemap.xml"] = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
        if self.commit:
            self.files["site.json"] = json.dumps({
                "commit": self.commit,
                "files": {name: hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()
                          for name, data in sorted(self.files.items())},
            }, indent=1) + "\n"
        self.check()
        if self.faults:
            raise SiteError(dict.fromkeys(self.faults))
        return self.files

    def check(self):
        check_links(self.files, self.address, self.fault)
        for name, text in self.files.items():
            if isinstance(text, bytes) or not name.endswith((".html", ".css", ".js")):
                continue
            if name.endswith(".html"):  # words that a reader sees load nothing
                text = re.sub(r"(<(?!style\b|script\b)[^>]*>)[^<]+", r"\1", text)
            for part in re.findall(r"""(?:<(?:script|img|iframe|video|source)\b[^>]*\bsrc="|<link\b[^>]*rel="(?:stylesheet|preconnect|icon)"[^>]*href="|url\(["']?|@import\s+["']?)((?:https?:)?//[^"')\s]+)""", text):
                self.fault(f"{name}: loads from another host: {part}")


def _backup_of(out):
    out = Path(out)
    return out.parent / f".{out.name}.prev"


def _origin_of(files):
    found = re.search(r"<loc>https://[^/<]+/", str(files.get("sitemap.xml") or ""))
    return found[0] if found else None


def _site_origin(path):
    path = Path(path)
    sitemap = path / "sitemap.xml"
    if not path.is_dir() or path.is_symlink() or not sitemap.is_file() or sitemap.is_symlink():
        return None
    found = re.search(r"<loc>https://[^/<]+/", sitemap.read_text(encoding="utf-8", errors="replace"))
    return found[0] if found else None


_SITE_STATIC_FILES = frozenset({"404.html", "CNAME", "robots.txt", "sitemap.xml", "site.json", "style.css", "app.js", "favicon.ico", "icon.png", "social.png", "docs/search.json"})
_SITE_DIRS = frozenset({"docs", "img"})


def _raise_walk_error(error):
    raise error


def _is_site(path, expected_origin=None):
    path = Path(path)
    sitemap = path / "sitemap.xml"
    if not path.is_dir() or path.is_symlink() or not sitemap.is_file() or sitemap.is_symlink():
        return False
    text = sitemap.read_text(encoding="utf-8", errors="replace")
    origin_match = re.search(r"<loc>(https://[^/<]+/)", text)
    if not origin_match:
        return False
    origin_tag = f"<loc>{origin_match[1]}"
    if expected_origin and origin_tag != expected_origin:
        return False
    allowed_pages = set()
    for loc in re.findall(r"<loc>([^<]+)</loc>", text):
        if loc.startswith(origin_match[1]):
            rel = loc[len(origin_match[1]):]
            allowed_pages.add("index.html" if rel == "" else (rel + "index.html" if rel.endswith("/") else rel))
    for root, dirs, files in os.walk(path, followlinks=False, onerror=_raise_walk_error):
        base = Path(root)
        rel_root = base.relative_to(path)
        for name in dirs:
            p = base / name
            rel = (rel_root / name).as_posix()
            if p.is_symlink() or rel not in _SITE_DIRS:
                return False
        for name in files:
            p = base / name
            rel = (rel_root / name).as_posix()
            if p.is_symlink():
                return False
            if rel in _SITE_STATIC_FILES or rel in allowed_pages:
                continue
            if rel.startswith("img/") and rel.count("/") == 1 and rel.endswith(".png"):
                continue
            # Allow obsolete generated .html pages from earlier versions of the same site to be pruned cleanly.
            if rel.endswith(".html") and ("/" not in rel or (rel.startswith("docs/") and rel.count("/") == 1)):
                continue
            return False
    return True


def _rm_backup(backup):
    """Remove a backup directory deleting sitemap.xml last, so an interrupted cleanup stays recognizable."""
    backup = Path(backup)
    if not backup.exists() and not backup.is_symlink():
        return
    sitemap = backup / "sitemap.xml"
    for entry in sorted(backup.iterdir()):
        if entry == sitemap:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    if sitemap.exists() or sitemap.is_symlink():
        sitemap.unlink()
    backup.rmdir()


def _snapshot(out):
    out = Path(out)
    if not out.exists() and not out.is_symlink():
        return ("absent",)
    if out.is_symlink():
        return ("symlink", os.readlink(out))
    entries = []
    for root, dirs, files in os.walk(out, followlinks=False, onerror=_raise_walk_error):
        dirs.sort()
        files.sort()
        base = Path(root)
        rel_root = base.relative_to(out)
        for name in dirs:
            p = base / name
            rel = (rel_root / name).as_posix()
            entries.append((rel, "symlink", os.readlink(p)) if p.is_symlink() else (rel, "dir"))
        for name in files:
            p = base / name
            rel = (rel_root / name).as_posix()
            if p.is_symlink():
                entries.append((rel, "symlink", os.readlink(p)))
            else:
                digest = hashlib.sha256(p.read_bytes()).hexdigest()
                entries.append((rel, "file", p.stat().st_size, digest))
    st = out.stat()
    return ("dir", st.st_dev, st.st_ino, tuple(entries))


@contextlib.contextmanager
def _lock_out(out):
    out = Path(out)
    lock_path = out.parent / f".{out.name}.lock"
    out.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+b")
    locked = False
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        locked = True
        yield
    finally:
        try:
            if locked:
                if os.name == "nt":
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def _check_out(out, boundary=None):
    out = Path(out)
    raw_abs = out.absolute()
    if raw_abs.is_symlink():
        raise SiteError([f"{out}: output directory must not be a symlink"])
    if boundary is not None:
        if ".." in out.parts:
            raise SiteError([f"{out}: output directory must not contain '..'"])
        base_abs = Path(boundary).absolute()
        out_norm = Path(os.path.abspath(out))
        base_norm = Path(os.path.abspath(boundary))
        if not out_norm.is_relative_to(base_norm):
            raise SiteError([f"{out}: output directory is outside {base_norm.resolve()}"])
        # Walk every prefix before resolving so symlink ancestors (even before '..') are always caught.
        cur = Path(raw_abs.anchor)
        for part in raw_abs.parts[1:]:
            cur = cur / part
            if cur.is_symlink() and (cur == out_norm or cur.is_relative_to(base_norm)):
                raise SiteError([f"{out}: output directory has a symlink ancestor: {cur}"])
        base_real = base_norm.resolve()
        if not out_norm.resolve().is_relative_to(base_real):
            raise SiteError([f"{out}: output directory is outside {base_real}"])


def _recover_locked(out, expected_origin=None):
    """Restore a prior site left in the deterministic sibling backup after an interrupted swap, verifying ownership first."""
    out = Path(out)
    backup = _backup_of(out)
    if not backup.exists() and not backup.is_symlink():
        return False
    if backup.is_dir() and not backup.is_symlink() and not any(backup.iterdir()):
        backup.rmdir()
        return False
    backup_origin = _site_origin(backup)
    if not backup_origin or (expected_origin and backup_origin != expected_origin) or not _is_site(backup, backup_origin):
        raise SiteError([f"{backup}: backup does not belong to this site; leaving both intact"])
    if out.exists() or out.is_symlink():
        if out.is_dir() and not out.is_symlink() and not any(out.iterdir()):
            out.rmdir()
            backup.rename(out)
            return True
        out_origin = _site_origin(out)
        if out_origin and out_origin == backup_origin and (not expected_origin or out_origin == expected_origin) and _is_site(out, backup_origin):
            _rm_backup(backup)
            return False
        raise SiteError([f"{out}: conflicts with backup {backup} and is not this site; leaving both intact"])
    backup.rename(out)
    return True


def recover(out, expected_origin=None):
    out = Path(out)
    if not out.parent.exists():
        return False
    with _lock_out(out):
        return _recover_locked(out, expected_origin=expected_origin)


def stage(files, out, boundary=None, _state=None):
    """Write a complete site into a sibling temporary directory after checking destination safety."""
    out = Path(out)
    origin = _origin_of(files)
    _check_out(out, boundary)
    out.parent.mkdir(parents=True, exist_ok=True)
    with _lock_out(out):
        _recover_locked(out, expected_origin=origin)
        if out.exists() and any(out.iterdir()) and not _is_site(out, origin):
            raise SiteError([f"{out}: holds something else than a site"])
        snap = _snapshot(out)
    if _state is not None:
        _state.update(boundary=boundary, origin=origin, expected=snap)
    new = Path(tempfile.mkdtemp(dir=out.parent, prefix=out.name + "."))
    try:
        for name, data in files.items():
            path = new / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        new.chmod(0o755)
        return new
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise


def promote(staged, out, boundary=None, expected=None, origin=None):
    """Swap a verified staged site into out under lock using a recoverable deterministic sibling backup."""
    out = Path(out)
    staged = Path(staged)
    backup = _backup_of(out)
    try:
        _check_out(out, boundary)
        with _lock_out(out):
            if expected is not None and _snapshot(out) != expected:
                raise SiteError([f"{out}: destination changed during staging or audit; leaving it untouched"])
            if out.exists() and any(out.iterdir()) and not _is_site(out, origin):
                raise SiteError([f"{out}: holds something else than a site"])
            if (backup.exists() or backup.is_symlink()):
                if backup.is_dir() and not backup.is_symlink() and not any(backup.iterdir()):
                    backup.rmdir()
                elif not _is_site(backup, origin):
                    raise SiteError([f"{backup}: backup does not belong to this site; leaving both intact"])
            if out.exists() and not any(out.iterdir()):
                out.rmdir()
                staged.rename(out)
            elif out.exists():
                if backup.exists():
                    _rm_backup(backup)
                out.rename(backup)  # the old site is whole until the new one stands
                try:
                    staged.rename(out)
                except BaseException:
                    backup.rename(out)
                    raise
                _rm_backup(backup)
            else:
                staged.rename(out)
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise


def write(files, out, boundary=None):
    """The whole site beside its place first, and then into it. A folder that is no site is left alone."""
    state = {}
    staged = stage(files, out, boundary=boundary, _state=state)
    promote(staged, out, **state)
