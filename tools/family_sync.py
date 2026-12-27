#!/usr/bin/env python3
"""Does what the repositories take from each other still fit? The rows stand in site/family.json. Stdlib only.

    python3 tools/family_sync.py status       every row: in step, behind, changed, missing, gone, unreachable, or in part
    python3 tools/family_sync.py check        the same, and exit code 1 when a row is not in step
    python3 tools/family_sync.py site NAME    the website of one repository, every file of it read and every fault named
    python3 tools/family_sync.py repair DIR --repository OWNER/NAME [--pins --proof COMMAND ...]
                                              put right what this one repository is behind in, on its main branch

A repository is read at the newest commit of its main branch, never in its working tree, where unreleased work stands.
Where the checkout beside this one has that commit it is read there, otherwise in a copy of its own in the cache.
A website with `turns` is too large to be read at once every day: what was read of it fits, and in part is no pass. `site` reads it whole.
Only repair writes, and only into the one checkout it is given. When nobody answers, the last good copy is read and that is said.
"""
import argparse
import datetime
import hashlib
import html
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
SDK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SDK / "tools"), str(SDK / "tools/site")]
import program_pages
import web
from pages import DAY, DIRECTIVE, Marks, changed_since, facts_of, not_so

KINDS = {"copy": "the same bytes as the owner's", "pin": "a commit of the owner that is not old", "made": "made again it is the same",
         "live": "the published copy is the built one", "docs": "the guide fits its sources"}
KEYS = {"copy": {"from"}, "pin": {"from"}, "made": {"from"}, "live": set(), "docs": set()}  # beside kind, owner, consumer and to
DAYS, RELEASES = 7, 2
HOURS = 24  # a website that is older than this behind the newest commit is behind
OWNER = "https://github.com/rizonesoft/"
TAKEN = (".svg", ".png", ".ico", ".cur", ".ani", ".jpg", ".wav", ".mp3", ".ogg", ".flac", ".ttf", ".otf", ".woff2")
MORE = {"copy": {"part", "review", "but"}, "pin": {"key", "review", "proof"}, "made": {"args"}, "live": {"from", "args", "names", "record", "turns"}}  # what a row of the kind may have besides
_PATH = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_. -]*(/[A-Za-z0-9_.][A-Za-z0-9_. -]*)*")
_SHA = re.compile(r"[0-9a-f]{40}")


class Unreachable(Exception):
    """Nobody answered, so nothing is known. It is never a pass and never a difference."""


def safe(path):
    """A path inside a repository, which is no option of a command either."""
    return isinstance(path, str) and len(path) <= 200 and bool(_PATH.fullmatch(path)) and not {"..", ".", ".git"} & set(path.lower().split("/"))


def check_rows(data):
    """What is wrong with the rows and with the folders whose files others may take, one line each."""
    word = lambda value: isinstance(value, str)  # noqa: E731
    public = {m["repository"].removeprefix(OWNER) for m in data["members"] if m["repository"]}
    faults, seen = [], set()
    rows, owned = data.get("rows"), data.get("owned")
    if not isinstance(rows, list) or not isinstance(owned, list):
        return ["rows and owned: must be lists"]
    for i, row in enumerate(rows):
        where = f"rows[{i}]"
        kind = row.get("kind") if isinstance(row, dict) else None
        if not word(kind) or kind not in KINDS:
            faults.append(f"{where}.kind: must be one of {', '.join(KINDS)}")
            continue
        want, may = {"kind", "owner", "consumer", "to"} | KEYS[kind], MORE.get(kind, set())
        if want - set(row) or set(row) - want - may:
            faults.append(f"{where}: a row of kind {kind} has {', '.join(sorted(want))}")
            continue
        for name in ("owner", "consumer"):
            if not word(row[name]) or row[name] not in public:
                faults.append(f"{where}.{name}: {json.dumps(row[name])} is no public repository of members")
        for name in ("from", "to"):
            if name in row and not (name == "to" and kind == "live" and re.fullmatch(r"https://[a-z0-9.-]+/", str(row[name]))) and not safe(row[name]):
                faults.append(f"{where}.{name}: {json.dumps(row[name])} is no path inside the repository")
        for name in ("key", "args", "names", "but"):
            if name in row and not (isinstance(row[name], list) and row[name] and all(isinstance(k, str) and k for k in row[name])):
                faults.append(f"{where}.{name}: must be a list of words")
        if kind == "live" and (("from" in row) != ("args" in row) or isinstance(row.get("args"), list) and "{out}" not in row["args"]):
            faults.append(f"{where}: names the tool that builds the site in from, and in args where {{out}} is its folder, or neither")
        if kind == "live" and sum(key in row for key in ("from", "names", "record")) != 1 or isinstance(row.get("names"), list) and not safe(row["names"][:1] and row["names"][0]):
            faults.append(f"{where}: a website that is not built here has in names its tool and the words that make it print the name of every file, as a list in JSON, or record where its own repository builds it again and compares it")
        if "but" in row and (not row.get("part") or not isinstance(row["but"], list) or not all(safe(path) for path in row["but"])):
            faults.append(f"{where}.but: names files of a folder with part that the consumer keeps as its own")
        if "turns" in row and not (type(row["turns"]) is int and 50 <= row["turns"] <= 2000):
            faults.append(f"{where}.turns: is how many files one look reads of a large website, 50 to 2000")
        if "proof" in row and not re.fullmatch(r"[a-z0-9-]+\.yml", str(row["proof"])):
            faults.append(f"{where}.proof: is the name of the workflow that proves the owner's main, where that is not build.yml")
        for name, means in (("part", "a folder that has only some of the owner's files"), ("review", "a row that moves only with a review"),
                            ("record", "a website whose site.json is taken for the list of its files")):
            if row.get(name, True) is not True:
                faults.append(f"{where}.{name}: is true, for {means}, or it is not there")
        # Two rows for one place would each be right and together say two things.
        # A website is one place, whoever's repository a row compares it with.
        place = ("" if kind == "live" else str(row["consumer"]).lower(), str(row["to"]).lower(), json.dumps(row.get("key", ["commit"] if kind == "pin" else None)))
        if place in seen:
            faults.append(f"{where}: {row['to'] if kind == 'live' else row['consumer'] + ' ' + row['to']} has a row already")
        seen.add(place)
    for i, folder in enumerate(owned):
        if not isinstance(folder, dict) or set(folder) != {"owner", "path"} or not word(folder["owner"]) or folder["owner"] not in public or not safe(folder["path"]):
            faults.append(f"owned[{i}]: must have the owner, a public repository, and a path inside it")
    return faults


def load(path=SDK / "site/family.json"):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        faults = program_pages.check_family(data) or check_rows(data)
    except (OSError, ValueError) as error:
        faults = [str(error)]
    if faults:
        raise SystemExit("\n".join(f"error: {Path(path).name}: {fault}" for fault in faults))
    return data


def _git(folder, *arguments, timeout=300, text=None):
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}
    where = ["-C", str(folder)] if folder else []
    try:
        return subprocess.run(["git", *where, *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env, input=text)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Unreachable(f"git {arguments[0]}: {type(error).__name__}") from None


def _said(folder, *arguments, text=None):
    """What git answers. Where it fails, nothing is known, and an empty answer would read as nothing to say."""
    done = _git(folder, *arguments, text=text)
    if done.returncode:
        raise Unreachable(f"git {arguments[0]}: {' '.join(done.stderr.split())[-160:] or 'failed'}")
    return done.stdout


def _under(path, folder):
    return path == folder or path.startswith(folder + "/")


def _within(folder, commit, of):
    """Whether the commit is `of` or one before it."""
    code = _git(folder, "merge-base", "--is-ancestor", commit, of).returncode
    if code > 1 and _git(folder, "rev-parse", "--verify", "-q", f"{commit}^{{commit}}").returncode == 0:
        raise Unreachable("git merge-base: failed")
    return code == 0


class Repo:
    """One repository at the newest commit of its main."""

    def __init__(self, name, beside, cache, address=None):
        self.name, self.note = name, None
        self.address = address or f"{OWNER}{name}.git"
        self.tags = None
        if beside and _git(beside, "rev-parse", "--is-shallow-repository").stdout.strip() != "false":
            beside = None  # it does not know when a file changed
        try:
            asked = _git(None, "ls-remote", "--exit-code", self.address, "refs/heads/main", timeout=60)
            newest = asked.stdout.split("\t")[0] if asked.returncode == 0 else ""
        except Unreachable:
            newest = ""
        self.folder, self.commit = beside, newest if _SHA.fullmatch(newest) else None
        if self.commit and beside and self._has(self.commit):
            return
        copy = Path(cache) / f"{name}.git"
        if self.commit:
            try:
                if not copy.is_dir():
                    self._clone(copy)
                elif _git(copy, "fetch", "-q", "origin", "+refs/heads/main:refs/heads/main").returncode:
                    self.commit = None
            except Unreachable:
                self.commit = None
            self.folder = copy
            if self.commit and self._has(self.commit):
                return
        # The last good copy, the newer one of two, and the word that it is one.
        self.note, found = "nobody answered, so this is the last copy", []
        for folder, ref in ((copy, "refs/heads/main"), (beside, "refs/remotes/origin/main")):
            if folder and Path(folder).is_dir():
                said = _git(folder, "log", "-1", "--format=%ct %H", ref, "--").stdout.split()
                found += [(int(said[0]), said[1], folder)] if len(said) == 2 else []
        if found:
            _, self.commit, self.folder = max(found, key=lambda one: one[0])
            return
        raise Unreachable(f"{name}: nobody answered, and there is no copy")

    def _clone(self, copy):
        copy.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=copy.parent, ignore_cleanup_errors=True) as folder:  # one that is cut short is never used
            new = Path(folder) / "new"
            if _git(None, "clone", "-q", "--bare", "--filter=blob:none", "--single-branch", "--branch", "main", self.address, str(new), timeout=900).returncode == 0 and not copy.exists():
                new.rename(copy)

    def _has(self, commit):
        return _git(self.folder, "rev-parse", "--verify", "-q", f"{commit}^{{tree}}").returncode == 0

    def id(self, path, commit=None):
        """The name git has for the bytes of a file, or for a whole folder with the names in it."""
        done = _git(self.folder, "rev-parse", "--verify", "-q", f"{commit or self.commit}:{path}")
        return done.stdout.strip() if done.returncode == 0 else None

    def releases(self):
        """{name: commit} of the releases as the owner has them now; the tags of a copy may be old."""
        if self.tags is None:
            found = {}
            for line in _said(None, "ls-remote", "--tags", self.address, "refs/tags/v*").splitlines():
                commit, _, ref = line.partition("\t")
                name = ref.removeprefix("refs/tags/")
                if name.endswith("^{}") or name not in found:  # what the tag itself points to comes after it
                    found[name.removesuffix("^{}")] = commit
            self.tags = {name: commit for name, commit in found.items() if re.fullmatch(r"v\d+\.\d+\.\d+", name)}
        return self.tags

    def older(self, path):
        """The names of what stood at this path before."""
        commits = _said(self.folder, "log", "-n", "500", "--format=%H", self.commit, "--", path).split()
        said = _said(self.folder, "cat-file", "--batch-check=%(objectname)", text="".join(f"{c}:{path}\n" for c in commits))
        return {line for line in said.split("\n") if _SHA.fullmatch(line)}

    def text(self, path):
        done = _git(self.folder, "cat-file", "blob", f"{self.commit}:{path}")
        if done.returncode:
            if self.id(path):
                raise Unreachable(f"{self.name}: {path} could not be fetched")
            return None
        return done.stdout

    def export(self, out, commit=None):
        """The files of that commit, or of an older one, in a new folder, without the history. Their bytes are those of the commit:
        Git for Windows would write other line ends."""
        try:
            done = subprocess.run(["git", "-C", str(self.folder), "-c", "core.autocrlf=false", "archive", "--format=tar", commit or self.commit], capture_output=True, timeout=600)
        except subprocess.TimeoutExpired:
            done = None
        if not done or done.returncode:
            raise Unreachable(f"{self.name}: its files could not be fetched")
        with tarfile.open(fileobj=io.BytesIO(done.stdout)) as files:
            files.extractall(out, filter="data")

    def has(self, path):
        """Whether there is a file or a folder of that name."""
        return _git(self.folder, "cat-file", "-e", f"{self.commit}:{path}").returncode == 0

    def files(self, path=None):
        """{path: name of its bytes} of every ordinary file."""
        found = {}
        for line in _said(self.folder, "ls-tree", "-r", "-z", self.commit, *(["--", path] if path else [])).split("\0"):
            head, _, name = line.partition("\t")
            if name and head.startswith("100"):
                found[name] = head.split()[2]
        return found


class Judgment(tuple):
    """(word, more) pair carrying explicit completeness metadata for repair()."""
    def __new__(cls, word, more, *, unreachable="", partly="", complete=True):
        self = super().__new__(cls, (word, more))
        self.word = word
        self.more = more
        self.unreachable = unreachable
        self.partly = partly
        self.complete = complete
        return self


class Family:
    def __init__(self, data, beside=SDK.parent, cache=None, get=None, now=None, addresses=None, there=None):
        self.data, self.get, self.addresses = data, get or program_pages._get, addresses or {}
        self.there = there or web.there
        self.whole = False  # every file of a website is read, and every fault is told
        self.partly = []  # what repair() could look at in part only
        self.operational = []  # operational failures during repair() that must block deployment
        self.on_github = os.environ.get("GITHUB_ACTIONS") == "true"
        self.now = now or datetime.datetime.now(datetime.timezone.utc)
        self.cache = Path(cache) if cache else Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "impossible-family"
        self.beside = {}
        for folder in sorted(Path(beside).iterdir()) if beside else ():
            if (folder / ".git").is_dir() and not folder.is_symlink():
                url = _git(folder, "remote", "get-url", "origin").stdout.strip().removesuffix(".git")
                if url.lower().startswith(OWNER):
                    self.beside.setdefault(url[len(OWNER):], folder)
        self.repos, self.greens = {}, {}

    def open(self, names):
        def one(name):
            folder = next((f for n, f in self.beside.items() if n.lower() == name.lower()), None)
            try:
                return Repo(name, folder, self.cache, self.addresses.get(name))
            except Unreachable as error:
                return error
        new = sorted(set(names) - set(self.repos))
        if not new:
            return
        with ThreadPoolExecutor(8) as pool:
            self.repos.update(zip(new, pool.map(one, new)))

    def repo(self, name):
        self.open([name])
        if isinstance(self.repos[name], Exception):
            raise self.repos[name]
        return self.repos[name]

    # Each kind: (word, what a person needs to know)

    def copy(self, row):
        owner, consumer = self.repo(row["owner"]), self.repo(row["consumer"])
        want, has = owner.id(row["from"]), consumer.id(row["to"])
        if not want:
            return "gone", f"{row['owner']} has no {row['from']}"
        if not has:
            return "missing", f"{row['consumer']} has no {row['to']}"
        if want == has:
            return "in step", ""
        if row.get("part"):
            theirs = {path[len(row["from"]) + 1:]: name for path, name in owner.files(row["from"]).items()}
            words = {}
            for path, name in consumer.files(row["to"]).items():
                path = path[len(row["to"]) + 1:]
                if theirs.get(path) != name and path not in row.get("but", ()):
                    word = "gone" if path not in theirs else "behind" if name in owner.older(f"{row['from']}/{path}") else "changed"
                    words.setdefault(word, []).append(path)
            word = next((w for w in ("changed", "gone", "behind") if w in words), "in step")
            return word, "; ".join(f"{len(paths)} {w}: {', '.join(paths[:3])}" for w, paths in words.items())
        return ("behind", "an older one of the owner") if has in owner.older(row["from"]) else ("changed", "the owner never had this one")

    @staticmethod
    def _exports(owner, consumer, folder):
        """Both at their newest commit, in folders that are thrown away. Returns the one with the tool."""
        consumer.export(folder / "consumer")
        if owner is consumer:
            return folder / "consumer"
        owner.export(folder / "owner")
        return folder / "owner"

    @staticmethod
    def _run(tool, name, cwd, arguments):
        """(what went wrong or None, what it printed). The tool is one of the family that its owner reviewed; it still gets no token and no home."""
        env = {k: v for k, v in os.environ.items() if k.upper() in ("PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")}
        env |= {"HOME": tempfile.gettempdir(), "USERPROFILE": tempfile.gettempdir(), "PYTHONUTF8": "1"}
        try:
            done = subprocess.run([sys.executable, "-B", str(tool / name), *arguments], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        except subprocess.TimeoutExpired:
            return f"{name} did not end within five minutes", ""
        return f"{name} says: {' '.join(done.stderr.split())[-200:]}" if done.returncode else None, done.stdout

    def _turn(self, files, most):
        """The files that this look reads: all of them, unless the row says that the website is too large for that. Then it is the
        first page, the page for what is not there, and those whose day it is, so that every file has its turn. GitHub refuses a
        computer that asks for thousands of files, so away from its own machines the look is those two pages alone."""
        if self.whole or not most or len(files) <= most:
            return files
        names, days = sorted(files), -(-len(files) // (most - 2))
        turn = names[self.now.toordinal() % days::days] if self.on_github else []
        return {name: files[name] for name in {*turn, "index.html", "404.html"} & set(files)}

    def live(self, row):
        """Every file of the website against the site that its tool builds. Where that needs more than this computer has: the commit that
        the first page names, and every file against site.json, in which the build of that commit wrote their digests."""
        result = self._live(row)
        if isinstance(result, Judgment):
            return result
        word, more = result
        return Judgment(word, more, complete=False)

    def _live(self, row):
        owner, consumer = self.repo(row["owner"]), self.repo(row["consumer"])
        if "from" not in row:
            status, body = self.get(f"{row['to']}?at={int(self.now.timestamp())}")
            if status != 200:
                return ("missing", f"answers {status}") if status in (404, 410) else ("changed", "its certificate is not good") if status == web.UNTRUSTED else ("unreachable", f"{status or 'no answer'}")
            text = body.decode("utf-8", "replace")
            named = re.search(re.escape(f"{OWNER}{consumer.name}") + r"/commit/([0-9a-f]{7,40})", text)
            commit = named and _git(consumer.folder, "rev-parse", "--verify", "-q", f"{named[1]}^{{commit}}").stdout.strip()
            if not commit or not _within(consumer.folder, commit, consumer.commit):
                return "changed", "names no commit of main"
            # GitHub starts nothing for a commit that says so, so such a one is never published.
            quiet = ("-F", "--invert-grep", "--grep=[skip ci]", "--grep=[ci skip]")
            after = _said(consumer.folder, "log", "--first-parent", *quiet, "--format=%ct", f"{commit}..{consumer.commit}").split()
            hours = (self.now.timestamp() - min(map(int, after))) / 3600 if after else 0
            if hours > HOURS:
                return "behind", f"published from {commit[:8]}, and the next commit is {hours:.0f} hours old"
            status, body = self.get(f"{row['to']}site.json?at={int(self.now.timestamp())}")
            if status != 200:
                return ("changed", f"has no site.json: answers {status}") if status in (404, 410) else ("unreachable", f"site.json: {status or 'no answer'}")
            try:
                built = json.loads(body)
                files = {str(name): str(digest) for name, digest in built["files"].items()}
                if built["commit"] != commit:
                    return "changed", f"names {commit[:8]}, and its site.json is of {str(built['commit'])[:8]}"
            except (ValueError, KeyError, TypeError, AttributeError):
                return "changed", "its site.json is none"
            # The list on the site cannot say what it leaves out. The tool of that commit says which files a site has. A row with record has
            # no such tool: there the repository itself builds its site again and compares it, and a page that another links to is still missed here.
            if "names" in row:
                with tempfile.TemporaryDirectory(prefix="impossible-family-", ignore_cleanup_errors=True) as folder:
                    consumer.export(Path(folder) / "at", commit)
                    wrong, said = self._run(Path(folder) / "at", row["names"][0], Path(folder) / "at", row["names"][1:])
                if wrong:
                    return "changed", wrong
                try:
                    names = set(json.loads(said))
                except (ValueError, TypeError):
                    return "changed", f"{row['names'][0]} prints no list of names"
                if not names or names != set(files):
                    return "changed", "; ".join(f"its site.json {has} {', '.join(sorted(some)[:3])}" for has, some in (("leaves out", names - set(files)), ("has what is not of the site:", set(files) - names)) if some) or "a site without a file"
            elif "index.html" not in files:
                return "changed", "its site.json leaves out index.html, the page that everybody opens"
            look, bodies = self._turn(files, row.get("turns")), {}
            old, unknown = program_pages.published(look, row["to"], self.get, digests=True, bodies=bodies)
            unscanned = sorted(name for name in look if name.endswith(".html") and name not in bodies)
            pages = {"index.html": text} | {name: data.decode("utf-8", "replace") for name, data in bodies.items() if name.endswith(".html")}
        else:
            with tempfile.TemporaryDirectory(prefix="impossible-family-", ignore_cleanup_errors=True) as folder:
                out = Path(folder) / "site"
                tool = self._exports(owner, consumer, Path(folder))
                wrong, _ = self._run(tool, row["from"], Path(folder) / "consumer", [str(out) if a == "{out}" else a for a in row["args"]])
                if wrong:
                    return "changed", wrong
                files = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
            if not files:
                return "changed", f"{row['from']} built no site"
            bodies = {}
            old, unknown = program_pages.published(files, row["to"], self.get, bodies=bodies)
            unscanned = sorted(name for name in files if name.endswith(".html") and name not in bodies)
            pages = {name: data.decode("utf-8", "replace") for name, data in files.items() if name.endswith(".html")}
        gone, asked, own = set(), set(), f"{OWNER}{consumer.name}/"
        for name, text in pages.items():
            for href in {urllib.parse.urljoin(row["to"] + name, h).split("#")[0] for h in Marks(text).hrefs}:
                if href.startswith(row["to"]):  # a page of its own: it is in the site or it is not
                    path = urllib.parse.unquote(href[len(row["to"]):].partition("?")[0])
                    # GitHub Pages gives a.html for a, and a/index.html for a/ and for a. It never gives a.html for a/.
                    there = {f"{path}index.html"} if path.endswith("/") or not path else {path, f"{path}.html", f"{path}/index.html"}
                    gone |= set() if there & set(files) else {href}
                elif found := re.match(re.escape(own) + r"(?:blob|tree|edit)/main/([^?]+)", href):  # hundreds of a site: they are known without a question
                    gone |= set() if consumer.has(urllib.parse.unquote(found[1]).rstrip("/")) else {href}
                elif href.startswith(("https://", "http://")):
                    asked.add(href)
        # To edit a file of GitHub needs a signed-in reader, so the file itself is asked for. A page of settings answers 404 to all but its owners,
        # whether it is there or not, so nobody asks for one. The two hosts are only named, to connect early.
        asked = sorted({re.sub(r"^(https://github\.com/[^/]+/[^/]+)/edit/", r"\1/blob/", h) for h in asked
                        if h.rstrip("/") not in ("https://fonts.googleapis.com", "https://fonts.gstatic.com") and not SETTINGS.match(h)})
        with ThreadPoolExecutor(6) as pool:
            answers = list(zip(asked, pool.map(self.there, asked)))
        gone = sorted(gone | {url for url, status in answers if status in (404, 410, web.UNTRUSTED)})
        silent = [url for url, status in answers if status in (0, 429) or status >= 500]
        read = len(look) - len(unknown) if "from" not in row else len(files)  # one that was not asked for, or gave no answer, was not read
        part = f"{read} of {len(files)} files were read this time" if "from" not in row and len(look) < len(files) else ""
        few = None if self.whole else 3
        mute = [line for line in unknown if not line.endswith(program_pages.NOT_ASKED)]
        said = [f"{len(old)} of {len(files)} files: {'; '.join(old[:few])}" if old else "", f"links that lead nowhere: {', '.join(gone[:few])}" if gone else "",
                f"nobody answered for {len(unknown)} of {len(files)} files: {'; '.join(mute[:few])}{f"; the other {len(unknown) - len(mute)} were not asked for" if self.whole and len(mute) < len(unknown) else ''}" if unknown else "", f"no answer from {', '.join(silent[:few])}" if silent else "",
                part or (f"{read if unknown else 'all'} {'of ' if unknown else ''}{len(files)} files were read" if self.whole and "from" not in row else "")]
        unreachable_note = "; ".join(filter(None, [
            f"nobody answered for {len(unknown)} of {len(files)} files" if unknown else "",
            f"no answer from {', '.join(silent[:few])}" if silent else "",
        ]))
        partly_note = "; ".join(filter(None, [
            part,
            f"links of {len(unscanned)} changed html file(s) were not read" if unscanned else "",
        ]))
        word = "changed" if old or gone else "unreachable" if unknown or silent else "in part" if part else "in step"
        return Judgment(
            word,
            "; ".join(filter(None, said)),
            unreachable=unreachable_note,
            partly=partly_note,
            complete=not (unreachable_note or partly_note),
        )

    def docs(self, row):
        """Each guide names its sources and the day it was read against them, on its first line. It is never rewritten here."""
        consumer = self.repo(row["consumer"])
        guides = [path for path in consumer.files(row["to"]) if path.endswith(".md")]
        if not guides:
            return "missing", f"{row['consumer']} has no guide in {row['to']}"
        there, found, old = consumer.files(), [], []
        version = self._version(consumer)

        def git(*arguments):
            return _said(consumer.folder, *arguments).strip()
        for page in guides:
            text = consumer.text(page)
            first = DIRECTIVE.match(text)
            fields = facts_of(first[1]) if first else {}
            sources = [s for s in fields.get("sources", "").split(",") if s]
            if not sources:
                found.append(f"{page} names no sources")
            gone = [s for s in sources if not safe(s) or not (s in there or any(p.startswith(s.rstrip("/") + "/") for p in there))]
            found += [f"{page} names {s}, which is not there" for s in gone]
            try:
                if not DAY.fullmatch(fields.get("reviewed", "")):  # the one way of writing a day that changed_since looks for
                    raise ValueError
                if sources and datetime.date.fromisoformat(fields["reviewed"]) > (self.now + datetime.timedelta(hours=14)).date():  # there it is that day already
                    found.append(f"{page} was reviewed in the future")
            except ValueError:
                found.append(f"{page} does not say when it was reviewed")
            old += [f"{s} changed after {page}" for s in changed_since(git, page, [s for s in sources if s not in gone], consumer.commit)]
            found += [f"{page} {wrong}" for wrong in not_so(text, there.__contains__, lambda path: consumer.text(path) if path in there else None,
                                                           version, [s for s in sources if s in there])]
        said = "; ".join((found + old)[:4]) + (f"; {len(found + old) - 4} more" if len(found + old) > 4 else "")
        return ("changed" if found else "behind" if old else "in step"), said

    @staticmethod
    def _version(repo):
        try:
            data = json.loads(repo.text("app.json") or "")
            return str(data["label"]), str(data["version"])
        except (ValueError, KeyError, TypeError):
            return None

    def made(self, row):
        """Run the tool of the owner in an export of the consumer, and see whether the made part keeps its bytes."""
        owner, consumer = self.repo(row["owner"]), self.repo(row["consumer"])
        if not owner.id(row["from"]):
            return "gone", f"{row['owner']} has no {row['from']}"
        if not consumer.id(row["to"]):
            return "missing", f"{row['consumer']} has no {row['to']}"
        with tempfile.TemporaryDirectory(prefix="impossible-family-", ignore_cleanup_errors=True) as folder:
            there = Path(folder) / "consumer"

            def look():
                at = there / row["to"]
                files = [at] if at.is_file() else sorted(p for p in at.rglob("*") if p.is_file()) if at.is_dir() else []
                return {p.relative_to(there).as_posix(): p.read_bytes() for p in files}
            tool = self._exports(owner, consumer, Path(folder))
            before = look()
            for name, data in before.items():  # what the tool does not make again is not there afterwards
                text = data.decode("utf-8", "replace")
                empty = re.sub(r"(<!-- (\w+:[\w-]+) -->).*?(<!-- /\2 -->)", r"\1\n\3", text, flags=re.S)
                (there / name).unlink() if empty == text else (there / name).write_bytes(empty.encode("utf-8"))
            wrong, _ = self._run(tool, row["from"], there, row.get("args", []))
            if wrong:
                return Judgment("changed", wrong, complete=False)
            after = look()
        differ = sorted(n for n in before.keys() | after.keys() if before.get(n) != after.get(n))
        return ("changed", f"made again it is another one: {', '.join(differ[:3])}") if differ else ("in step", "")

    def green(self, owner, proof):
        """The newest commit of main that the workflow which proves that repository passed on."""
        place = owner.name, proof
        if place not in self.greens:
            status, body = self.get(f"https://api.github.com/repos/rizonesoft/{owner.name}/actions/workflows/{proof}/runs?branch=main&event=push&status=success&per_page=1", token=os.environ.get("GH_TOKEN"))
            try:
                self.greens[place] = json.loads(body)["workflow_runs"][0]["head_sha"] if status == 200 else None
            except (ValueError, KeyError, IndexError, TypeError):
                self.greens[place] = None
        found = self.greens[place]
        if not found or not _SHA.fullmatch(found) or not _within(owner.folder, found, owner.commit):
            raise Unreachable(f"{owner.name}: its newest commit with a green {proof} is not known")
        return found

    def pin(self, row):
        owner, consumer = self.repo(row["owner"]), self.repo(row["consumer"])
        text = consumer.text(row["to"])
        if not owner.id(row["from"]):
            return "gone", f"{row['owner']} has no {row['from']}"
        if text is None:
            return "missing", f"{row['consumer']} has no {row['to']}"
        try:
            pin = json.loads(text)
            for key in row.get("key", ["commit"]):
                pin = pin[key]
        except (ValueError, KeyError, TypeError):
            return "changed", f"{row['to']} names no commit"
        if pin is None:
            return "missing", "nothing was taken yet"
        if not isinstance(pin, str) or not _SHA.fullmatch(pin) or not _within(owner.folder, pin, owner.commit):
            return "gone", f"{str(pin)[:12]} is no commit of the main of {row['owner']}"
        green = self.green(owner, row.get("proof", "build.yml"))
        if not _within(owner.folder, pin, green):
            return "changed", f"{pin[:12]} is newer than {green[:12]}, the newest commit that a Build proved"
        after = _said(owner.folder, "log", "--first-parent", "--format=%ct", f"{pin}..{green}").split()
        if not after:
            return "in step", ""
        days = (self.now.timestamp() - min(map(int, after))) / 86400
        since = _said(owner.folder, "rev-list", f"{pin}..{green}").split()
        count, tags = len(since), [name for name, commit in owner.releases().items() if commit in since]
        old = days > DAYS or len(tags) >= RELEASES
        return "behind" if old else "in step", f"{count} commits and {len(tags)} releases, the first {days:.0f} days ago"

    def judge(self, row):
        try:
            result = getattr(self, row["kind"])(row)
            if isinstance(result, Judgment):
                word, more, unreachable, partly, complete = result.word, result.more, result.unreachable, result.partly, result.complete
            else:
                word, more, unreachable, partly, complete = result[0], result[1], "", "", True
            notes = [f"{n}: {self.repos[n].note}" for n in sorted({row["owner"], row["consumer"]}) if self.repos[n].note]
            if notes:
                complete = False
                unreachable = "; ".join(filter(None, [unreachable, *notes]))
                if word == "in step":  # it was so when somebody last answered
                    word = "unreachable"
            return Judgment(word, "; ".join(filter(None, [more, *notes])), unreachable=unreachable, partly=partly, complete=complete)
        except Unreachable as error:
            return Judgment("unreachable", str(error), unreachable=str(error), complete=False)
        except tarfile.TarError as error:  # such as a link that leads out of the repository
            return Judgment("changed", str(error), partly=str(error), complete=False)

    def without_row(self):
        """The files that somebody took and that no row names. Who does not answer is in self.silent."""
        names = sorted({m["repository"].removeprefix(OWNER) for m in self.data["members"] if m["repository"]})
        self.open(names)
        self.silent = {name for name in names if isinstance(self.repos[name], Exception) or self.repos[name].note}
        whose = {}
        for folder in self.data["owned"]:
            if not isinstance(self.repos.get(folder["owner"]), Exception):
                for path, name in self.repos[folder["owner"]].files(folder["path"]).items():
                    if path.lower().endswith(TAKEN):
                        whose.setdefault(name, []).append((folder["owner"], path))
        found = []
        for name in names:
            if isinstance(self.repos[name], Exception):
                continue
            rows = [r["to"] for r in self.data["rows"] if r["consumer"] == name and r["kind"] in ("copy", "made")]
            files = self.repos[name].files()
            given = {}  # (who has it from here, where it stands there): where it stands here
            for r in self.data["rows"]:
                if r["owner"] == name and r["consumer"] != name and r["kind"] == "copy" and not isinstance(self.repos.get(r["consumer"]), (Exception, type(None))):
                    has = self.repos[r["consumer"]].files(r["to"])
                    given |= {(r["consumer"], there): path for path, blob in files.items() if _under(path, r["from"]) and has.get(there := r["to"] + path[len(r["from"]):]) == blob}
            taken = {(taker, path) for (taker, _), path in given.items()}
            for path, blob in files.items():
                # A copy that another really has from here is no source, and this file is none of the one that took it. The same bytes at
                # any other place, there or here, are not settled by that row.
                of = [w for w in whose.get(blob, ()) if w[0] != name and w not in given and (w[0], path) not in taken]
                if of and path.lower().endswith(TAKEN) and not any(_under(path, to) for to in rows):
                    found.append((name, path, *of[0]))
        folders = {}
        for name, path, owner, there in found:  # one line for a folder of them
            folders.setdefault((name, path.rpartition("/")[0], owner, there.rpartition("/")[0]), []).append((path, there))
        return [(name, files[0][0] if len(files) == 1 else into or ".", owner, files[0][1] if len(files) == 1 else there or ".", len(files))
                for (name, into, owner, there), files in sorted(folders.items())]

    def unread_sites(self):
        """(name, website, what is wrong) for each website of the family without the one row that compares it with the repository of its member."""
        rows, found = [(r["consumer"], r["to"].lower()) for r in self.data["rows"] if r["kind"] == "live"], []
        for m in self.data["members"]:
            if not m["site"]:
                continue
            of = [taker for taker, to in rows if to == m["site"].lower()]
            if not m["repository"]:
                found.append((m["name"], m["site"], "nobody can compare this website, since its member names no public repository: write it there, or take the address out until there is one"))
            elif (name := m["repository"].removeprefix(OWNER)) not in of:
                found.append((name, m["site"], "no row compares this website, and one has to: record if its repository builds the site again and compares it, names if its tool only lists the files"))
            elif len(of) > 1:
                found.append((name, m["site"], f"{len(of)} rows compare this website, of {', '.join(sorted(of))}, and only that of {name} is right"))
        return found

    def private_pins(self):
        """The programs beside this repository that the public list does not name. They are shown here and never published."""
        rows, named = [], {r["consumer"].lower() for r in self.data["rows"] if r["kind"] == "pin"}
        names = [n for n, folder in self.beside.items() if n.lower() not in named and n != "ImpossibleSDK" and (folder / "sdk.json").is_file()]
        self.open(names)
        return [{"kind": "pin", "owner": "ImpossibleSDK", "from": "tools/app_build.py", "consumer": n, "to": "sdk.json", "private": True} for n in names]

    def status(self, private=True):
        rows = list(self.data["rows"])
        self.open({n for r in rows for n in (r["owner"], r["consumer"])})
        rows += self.private_pins() if private else []
        with ThreadPoolExecutor(8) as pool:
            said = [(row, *answer) for row, answer in zip(rows, pool.map(self.judge, rows))]
        said += [({"kind": "copy", "owner": o, "from": f, "consumer": c, "to": p}, "no row", f"{n} taken, and the map does not say so") for c, p, o, f, n in self.without_row()]
        said += [({"kind": "live", "owner": name, "consumer": name, "to": site}, "no row", why) for name, site, why in self.unread_sites()]
        return said + [({"kind": "copy", "owner": n, "from": "", "consumer": n, "to": "every file"}, "unreachable", "nobody looked for copies that the map does not name") for n in sorted(self.silent)]


# GitHub's pages of settings: of an organisation, of a repository and of whoever is signed in.
SETTINGS = re.compile(r"https://github\.com/(?:organizations/[^/?#]+/|[^/?#]+/[^/?#]+/)?settings(?=[/?#]|$)")
TITLE = "What this repository takes from others is not in step"


def _bytes(repo, blobs):
    """{name: bytes} of these blobs, from one run of git."""
    try:
        done = subprocess.run(["git", "-C", str(repo.folder), "cat-file", "--batch"], input="".join(f"{b}\n" for b in blobs).encode(), capture_output=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        done = None
    found, at = {}, 0
    while done and at < len(done.stdout):
        end = done.stdout.index(b"\n", at)
        name, kind, *size = done.stdout[at:end].decode().split()
        if kind != "blob":
            break
        found[name] = done.stdout[end + 1:end + 1 + int(size[0])]
        at = end + int(size[0]) + 2
    if not done or done.returncode or set(found) != set(blobs):
        raise Unreachable(f"{repo.name}: its files could not be fetched")
    return found


def _beside(row, root):
    """The README.md that Git keeps beside a copied file, and never one that is a link or behind one."""
    root = Path(root).resolve()
    at = root / Path(row["to"]).parent / "README.md"
    return at if at.is_file() and at.resolve() == at and _said(root, "ls-files", "--", at.relative_to(root).as_posix()).strip() else None


def _sum(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _dated(row, text):
    """Whether a paragraph names a commit together with the folder that the file is from."""
    folder = re.escape(Path(row["from"]).parent.as_posix())
    return any(re.search(r"\b[0-9a-f]{40}\b", part) and re.search(rf"(?<![\w.-]){folder}(?![\w-])", part) for part in re.split(r"\n[ \t\r]*\n", text))


# What a README.md says is so now of the files beside it stands in fields, which a reader does not see:
#     | `one.png` | <!-- family sum one.png -->`0f3c...`<!-- /family --> |
#     from commit <!-- family commit one.png two.png -->`4b1d...`<!-- /family -->
# <!-- family past one.png --> says that the text names this file and its values only for what was.
FIELD = re.compile(r"<!-- family past((?: [^\s<>]+)+) -->|<!-- family (sum|commit)((?: [^\s<>]+)+) -->(.*?)<!-- /family -->", re.S)


def fields(text):
    """{(sum, commit or past, file name): where its value stands, or None for past}. An error names what a person has to put right."""
    found = {}
    for field in FIELD.finditer(text):
        kind, names, value = field[2] or "past", field[1] or field[3], None
        if kind != "past":
            values = list(re.finditer(rf"(?<![0-9a-f])[0-9a-f]{{{64 if kind == 'sum' else 40}}}(?![0-9a-f])", field[4]))
            if len(values) != 1 or "<!-- family" in field[4]:
                raise RuntimeError(f"has no single {kind} between <!-- family {kind}{names} --> and <!-- /family -->")
            value = tuple(field.start(4) + at for at in values[0].span())
        for name in names.split():
            if (kind, name) in found:
                raise RuntimeError(f"has two fields for the {kind} of {name}")
            found[kind, name] = value
    if text.count("<!-- family ") != sum(1 for _ in FIELD.finditer(text)):
        raise RuntimeError("has a <!-- family --> field that is not whole")
    return found


def _named(row, root):
    """The names of the files that the README.md beside a copy has fields for, but not for what was. A text with a wrong field has none here:
    take_together says what is wrong with it."""
    at = _beside(row, root)
    try:
        return {name for (kind, name) in fields(at.read_bytes().decode("utf-8")) if kind != "past"} if at else set()
    except (RuntimeError, UnicodeDecodeError):
        return set()


def together(family, row, root):
    """The rows that are taken in one commit with this one, itself among them: all whose sum or commit the same README.md has a field for.
    One commit may be told for all of them, and that is so only when they move at once."""
    names = _named(row, root) if row["kind"] == "copy" else set()
    if Path(row["to"]).name not in names:
        return [row]

    def with_it(one):
        file = Path(root) / one["to"]
        return one["kind"] == "copy" and Path(one["to"]).name in names and not one.get("review") and (one["owner"], one["consumer"]) == (row["owner"], row["consumer"]) \
            and Path(one["to"]).parent == Path(row["to"]).parent and file.is_file() and not file.is_symlink()
    found = [one for one in family.data["rows"] if with_it(one)]
    return found if row in found else [row]


def take_together(family, rows, root, orig_root=None):
    """Write the files of these rows, with their sums and their commit in the fields of the README.md beside them. The paths that may have changed."""
    root, owner, at, paths = Path(root).resolve(), family.repo(rows[0]["owner"]), _beside(rows[0], root), [row["to"] for row in rows]
    files = [row for row in rows if (root / row["to"]).is_file() and not (root / row["to"]).is_symlink()]
    was = {row["to"]: _sum(root / row["to"]) for row in files}
    before, told = at.read_bytes().decode("utf-8") if at else "", (Path(rows[0]["to"]).parent / "README.md").as_posix()
    try:
        there = fields(before)
    except RuntimeError as wrong:
        raise RuntimeError(f"{told} {wrong}") from None
    places = {}  # {(from, to): (which value, the rows it is told of)}
    for row in files:
        name = Path(row["to"]).name
        mine = [kind for kind in ("sum", "commit", "past") if (kind, name) in there]
        if not mine and (was[row["to"]] in before or _dated(row, before)):
            raise RuntimeError(f"{told} names the sum or the commit of {row['to']} outside of a field, and <!-- family past {name} --> does not say that this is history")
        for kind in mine:
            if kind != "past":
                places.setdefault(there[kind, name], (kind, []))[1].append(row)
    for kind in ("sum", "commit"):  # a value that is told of a file which does not move now would be wrong of that one afterwards
        for (which, name), span in there.items():
            if which == kind and span in places and name not in {Path(row["to"]).name for row in places[span][1]}:
                raise RuntimeError(f"{told} tells one {kind} of {name} and of {places[span][1][0]['to']}, and the two are not taken together")
    for (start, end), (which, of) in places.items():
        value = before[start:end]
        if which == "sum" and any(was[row["to"]] != value for row in of):
            raise RuntimeError(f"{told} gives {value[:8]} as the sum of {of[0]['to']}, and the file here has another one")
        if which == "commit" and not (_within(owner.folder, value, owner.commit)
                                      and all(owner.id(row["from"], value) == _said(root, "hash-object", "--no-filters", "--", row["to"]).strip() for row in of)):
            raise RuntimeError(f"{told} names {value[:8]}, and that is not a commit of {owner.name} that all of these files are from")
    for row in rows:
        take(family, row, root, orig_root=orig_root)
    text = before
    for (start, end), (which, of) in sorted(places.items(), reverse=True):
        sums = {_sum(root / row["to"]) for row in of}
        if which == "sum" and len(sums) != 1:
            raise RuntimeError(f"{told} does not say which file a sum is of")
        if any(_sum(root / row["to"]) != was[row["to"]] for row in of):
            text = text[:start] + (sums.pop() if which == "sum" else owner.commit) + text[end:]
    if text == before:
        return paths
    program_pages._replace(at, text.encode("utf-8"))
    return [*paths, at.relative_to(root).as_posix()]


def take(family, row, root, orig_root=None):
    """Write the owner's files over the copy in a checkout. Where the copy has only some of them, only those are taken."""
    owner, source, to, root = family.repo(row["owner"]), row["from"], row["to"], Path(root).resolve()
    files = owner.files(source)
    if not files:
        raise Unreachable(f"{row['owner']}: {source} has no files")
    # Only what this repository has committed is replaced or taken away.
    old = {}
    for line in _said(root, "ls-files", "-s", "-z", "--", to).split("\0"):
        head, _, name = line.partition("\t")
        if name:
            old[name] = head.split()[1]
    want = {to: files[source]} if source in files else {f"{to}/{path[len(source) + 1:]}": blob for path, blob in files.items()}
    if row.get("part"):
        want = {name: blob for name, blob in want.items() if name in old and name[len(to) + 1:] not in row.get("but", ())}
    new = {name: blob for name, blob in want.items() if old.get(name) != blob}
    for name in sorted({*new, *old}):
        at = root / name
        if at.is_symlink() or not at.resolve().is_relative_to(root):
            raise RuntimeError(f"{name} leads out of the checkout")
        if name not in old and (at.exists() or (orig_root is not None and (Path(orig_root) / name).exists())):
            raise RuntimeError(f"{name} is there and not committed")
    data = _bytes(owner, set(new.values()))
    for name, blob in new.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        program_pages._replace(root / name, data[blob])
    if not row.get("part"):
        for name in set(old) - set(want):
            (root / name).unlink()


def prove(proof, root, said):
    """The build and tests of the repository itself, with the change in it. They get no token."""
    import program_repair
    env = program_repair._safe_env()
    try:
        code, stdout, stderr = program_repair._run_tree(proof, root, env, timeout=5400)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"stays as it is, because the proof timed out with {said}") from None
    if code:
        lines = (stdout + "\n" + stderr).split("\n")
        candidates = [
            line for line in lines
            if not re.search(r"\.\.\.\s*(?:ok|skipped|expected failure)\b", line)
        ]
        first = next(
            (line for line in candidates if re.match(r"^(?:FAIL|ERROR)[: ]", line)),
            next(
                (line for line in candidates if re.search(r"\berror\b", line, re.IGNORECASE)),
                next((line for line in reversed(lines) if line.strip()), "no word"),
            ),
        )
        raise RuntimeError(f"stays as it is, because the proof fails with {said}: {first.strip()[:200]}")


def repair(family, name, root, pins=False, proof=None, expected_sdk=None):
    """(what was put right, what a person has to do, what nobody answered about) in the repository that this checkout is of.
    Each change has to pass the proof, the build and tests of the repository. Without one, nothing is changed and a person is told.
    Operational failures are recorded on family.operational so callers keep existing 3-tuple unpacking while CLI exits 1."""
    import program_repair
    program_repair.must_be_clean(root)  # before anything: never touch a dirty checkout
    family.operational = []
    left, done, unknown, settled = [], [], [], []
    family.open([name])  # before any owner: what another run wrote here meanwhile is then never newer than what is taken now
    for row in [r for r in family.data["rows"] if r["consumer"] == name]:
        if (row["kind"] == "pin") != pins or row in settled:
            continue
        said, before = f"{row['to']}, taken from {row['owner']}", len(settled)
        verdict = family.judge(row)
        word, more = verdict
        if word == "in step":
            continue
        if word == "in part":
            family.partly.append(f"{said}: {more}")
            continue
        owner_note = getattr(family.repos.get(row["owner"]), "note", None)
        consumer_note = getattr(family.repos.get(row["consumer"]), "note", None)
        if word == "unreachable" or owner_note or consumer_note:  # the last copy may be older than what is here
            unknown.append(f"{said}: {more}")
            continue
        if isinstance(verdict, Judgment):
            if verdict.unreachable:
                unknown.append(f"{said}: {verdict.unreachable}")
            if verdict.partly:
                family.partly.append(f"{said}: {verdict.partly}")
            elif not verdict.complete and not verdict.unreachable:
                family.partly.append(f"{said}: {more}")
        if row["kind"] in ("live", "docs") or word in ("gone", "missing") or row["kind"] == "pin" and word != "behind":
            left.append(f"{said}: {word}: {more}")
            continue
        if row.get("review"):
            left.append(f"{said}: {word}, and it moves only with a review: {more}")
            continue
        if not proof:
            left.append(f"{said}: {word}, and there is no proof to change it with: {more}")
            continue
        try:
            if row["kind"] == "copy":
                def change(work, row=row):
                    rows = together(family, row, work)
                    settled.extend(one for one in rows if one not in settled)  # with one answer for all, also when it is no
                    paths = take_together(family, rows, work, orig_root=root)
                    prove(proof, work, family.repo(row["owner"]).commit[:8])
                    return paths, f"sync: {', '.join(one['to'] for one in rows)} as {row['owner']} has it at {family.repo(row['owner']).commit[:8]}", True
            elif row["kind"] == "made":
                def change(root, row=row):
                    with tempfile.TemporaryDirectory(prefix="impossible-family-", ignore_cleanup_errors=True) as folder:
                        tool = Path(root).resolve()
                        if row["owner"] != name:
                            tool = Path(folder) / "owner"
                            family.repo(row["owner"]).export(tool)
                        wrong, _ = family._run(tool, row["from"], root, row.get("args", []))
                    if wrong:
                        raise RuntimeError(wrong)
                    prove(proof, root, "it made again")
                    return [row["to"]], f"sync: {row['to']} made again", True
            else:
                def change(root, row=row):
                    return move_pin(family, row, root, proof)

            def still(root, row=row, change=change):
                """Another run may have been faster: what it wrote is judged in the next run, and never made older here."""
                for one in together(family, row, root):
                    if _git(root, "rev-parse", "--verify", "-q", f"HEAD:{one['to']}").stdout.strip() != (family.repo(name).id(one["to"]) or ""):
                        return [], None, "moved"
                return change(root)
            answer = program_repair.publish(root, still, expected_sdk=expected_sdk)
            if answer == "moved":
                unknown.append(f"{said}: it changed meanwhile")
            elif answer:
                done.append(said)
            else:  # doing it again changes nothing, so the difference has another cause
                family.operational.append(f"{said}: unexpected no-op during repair")
                left.append(f"{said}: {word}: {more}")
        except (RuntimeError, Unreachable, UnicodeDecodeError, OSError, tarfile.TarError, subprocess.SubprocessError) as error:
            more = [one["to"] for one in settled[before:] if one is not row]
            msg = f"{said}{', with ' + ', '.join(more) if more else ''}: {error}"
            if isinstance(error, Unreachable):
                unknown.append(msg)
            else:
                family.operational.append(msg)
                left.append(msg)
    consumer = family.repos.get(name)
    if isinstance(consumer, Exception):
        unknown.append(f"{name}: {consumer}")
    elif getattr(consumer, "note", None):
        if not any(u.startswith(f"{name}:") or f"{name}: {consumer.note}" in u for u in unknown):
            unknown.append(f"{name}: {consumer.note}")
    elif not done and consumer is not None and getattr(consumer, "commit", None):
        remote = getattr(consumer, "address", None) or family.addresses.get(name)
        if not remote:
            unknown.append(f"{name}: could not confirm main stayed still")
        else:
            try:
                ref = _git(None, "ls-remote", "--exit-code", remote, "refs/heads/main", timeout=30)
            except Unreachable:
                unknown.append(f"{name}: could not confirm main stayed still")
            else:
                tip = ref.stdout.split("\t")[0] if ref.returncode == 0 and ref.stdout else ""
                if tip != consumer.commit:
                    unknown.append(f"{name}: main moved during scan" if tip else f"{name}: could not confirm main stayed still")
    return done, left, unknown


def _tiers_record(owner, green):
    """Build tests/sdk_tiers.json content from abi/tiers.json at the target SDK commit."""
    raw = _said(owner.folder, "show", f"{green}:abi/tiers.json")
    tiers = json.loads(raw)["tiers"]
    if [tier["tier"] for tier in tiers] != list(range(len(tiers))):
        raise RuntimeError(f"abi/tiers.json at {green[:8]} has non-contiguous tier indices")
    return {
        "commit": green,
        "libraries": [sorted({name for key in ("functions", "resolved") for name in tier.get(key, {})}) for tier in tiers],
    }


def move_pin(family, row, root, proof):
    owner = family.repo(row["owner"])
    green, at = family.green(owner, row.get("proof", "build.yml")), Path(root) / row["to"]
    text = at.read_text(encoding="utf-8")
    old = json.loads(text)
    for key in row.get("key", ["commit"]):
        old = old[key]
    if text.count(old) != 1:
        raise RuntimeError(f"{old[:8]} does not stand in it once")
    program_pages._replace(at, text.replace(old, green).encode("utf-8"))
    readme, paths = Path(root) / "README.md", [row["to"]]
    if row["owner"] == "ImpossibleSDK" and (Path(root) / "tests/test_sdk_facts.py").is_file() and (Path(root) / "tests/sdk_tiers.json").is_file():
        tiers_path = Path(root) / "tests/sdk_tiers.json"
        record = _tiers_record(owner, green)
        program_pages._replace(tiers_path, (json.dumps(record, indent=2) + "\n").encode("utf-8"))
        paths.append("tests/sdk_tiers.json")
    if row["owner"] == "ImpossibleSDK" and readme.is_file() and "<!-- page:head -->" in readme.read_text(encoding="utf-8"):
        # The new SDK may word these parts anew, and its build refuses the old ones: both move together, or neither ever would.
        with tempfile.TemporaryDirectory(prefix="impossible-family-", ignore_cleanup_errors=True) as folder:
            owner.export(Path(folder) / "SDK", green)
            wrong, _ = family._run(Path(folder) / "SDK", "tools/program_pages.py", root, ["readme", str(Path(root).resolve())])
        if wrong:
            raise RuntimeError(wrong)
        paths.append("README.md")
    prove(proof, root, green[:8])
    return paths, f"sync: Impossible SDK {green[:8]}" if row["owner"] == "ImpossibleSDK" else f"sync: {row['owner']} {green[:8]}", True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["status", "check", "site", "repair"])
    parser.add_argument("checkout", nargs="?", type=Path, metavar="DIR or NAME")
    parser.add_argument("--repository", help="OWNER/NAME of the checkout")
    parser.add_argument("--pins", action="store_true", help="move the pins, and nothing else")
    parser.add_argument("--expected-sdk", help="40-hex SDK commit that sdk.json must match before writing and on every retry")
    parser.add_argument("--proof", nargs=argparse.REMAINDER, help="the command that has to pass with each change; the last option")
    parser.add_argument("--public", action="store_true", help="only what the published list names")
    parser.add_argument("--json", type=Path, metavar="FILE", help="write the states to this file, for the website")
    args = parser.parse_args()
    if (args.command == "repair") != bool(args.repository) or (args.command in ("repair", "site")) != bool(args.checkout):
        parser.error("repair needs a checkout and --repository, site needs the name of a repository, and the others need neither")
    if args.command == "repair":
        import program_repair
        family = Family(load(), beside=None)
        done, left, unknown = repair(family, args.repository.partition("/")[2], args.checkout, args.pins, args.proof, expected_sdk=args.expected_sdk)
        operational = list(getattr(family, "operational", ()))
        for text in done:
            print(f"put right: {text}")
        for text in operational:
            print(f"::error::{text}")
        for text in left:
            print(f"::warning::{text}")
        for text in unknown:
            print(f"::warning::not known: {text}")
        for text in family.partly:  # what was not read today may be wrong, so an older issue stays open
            print(f"::notice::{text}")
        if not operational:
            program_repair.tell(args.repository, left, sure=not (unknown or family.partly or done), title=f"{TITLE}: the pins" if args.pins else TITLE)
        return int(bool(unknown or operational))  # nobody answered or an operational failure occurred
    family = Family(load())
    if args.command == "site":
        rows = [row for row in family.data["rows"] if row["kind"] == "live" and row["consumer"].lower() == str(args.checkout).lower()]
        if not rows:
            parser.error(f"{args.checkout} has no website in site/family.json. These have: {', '.join(sorted({row['consumer'] for row in family.data['rows'] if row['kind'] == 'live'}))}")
        family.whole = True
        family.open({name for row in rows for name in (row["owner"], row["consumer"])})
        said = [(row, *family.judge(row)) for row in rows]
        for row, word, more in said:
            print(f"{word}: {row['to']}: {more}")
        return int(any(word != "in step" for _, word, _ in said))
    said = family.status(private=not args.public)
    if args.json:
        args.json.write_text(json.dumps({"looked": f"{family.now:%Y-%m-%dT%H:%MZ}", "rows": [{"consumer": row["consumer"], "to": row["to"], "state": word, "owner": row["owner"], "kind": row["kind"]} for row, word, _ in said]}, indent=1) + "\n", encoding="utf-8")
    else:
        for row, word, more in sorted(said, key=lambda s: (s[1] == "in step", s[0]["consumer"], s[0]["to"])):
            print(f"{word:12} {row['kind']:5} {row['consumer']} {row['to']}  from {row['owner']} {row.get('from', '')}" + (f"  ({more})" if more else ""))
    words = [word for _, word, _ in said]
    print(", ".join(f"{words.count(w)} {w}" for w in sorted(set(words))), file=sys.stderr)
    return int(args.command == "check" and set(words) != {"in step"})


if __name__ == "__main__":
    raise SystemExit(main())
