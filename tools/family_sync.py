#!/usr/bin/env python3
"""Does what the repositories take from each other still fit? The rows stand in site/family.json. Stdlib only.

    python3 tools/family_sync.py status       every row: in step, behind, changed, missing, gone or unreachable
    python3 tools/family_sync.py check        the same, and exit code 1 when a row is not in step
    python3 tools/family_sync.py repair DIR --repository OWNER/NAME [--pins --proof COMMAND ...]
                                              put right what this one repository is behind in, on its main branch

A repository is read at the newest commit of its main branch, never in its working tree, where unreleased work stands.
Where the checkout beside this one has that commit it is read there, otherwise in a copy of its own in the cache.
Only repair writes, and only into the one checkout it is given. When nobody answers, the last good copy is read and that is said.
"""
import argparse
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
SDK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SDK / "tools"), str(SDK / "tools/site")]
import live
import program_pages
from pages import DIRECTIVE, Marks, changed_since, facts_of, wrong_commands

KINDS = {"copy": "the same bytes as the owner's", "pin": "a commit of the owner that is not old", "made": "made again it is the same",
         "live": "the published copy is the built one", "docs": "the guide fits its sources"}
KEYS = {"copy": {"from"}, "pin": {"from"}, "made": {"from"}, "live": set(), "docs": set()}  # beside kind, owner, consumer and to
DAYS, RELEASES = 7, 2
MOST = 120  # files of a website that one look compares: every page, and other files that change with the day
HOURS = 24  # a website that is older than this behind the newest commit is behind
OWNER = "https://github.com/rizonesoft/"
TAKEN = (".svg", ".png", ".ico", ".cur", ".ttf", ".otf", ".woff2")
MORE = {"copy": {"part"}, "pin": {"key", "review"}, "made": {"args"}, "live": {"from", "args"}}  # what a row of the kind may have besides
_PATH = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_. -]*(/[A-Za-z0-9_.][A-Za-z0-9_. -]*)*")
_SHA = re.compile(r"[0-9a-f]{40}")


class Unreachable(Exception):
    """Nobody answered, so nothing is known. It is never a pass and never a difference."""


def safe(path):
    """A path inside a repository, which is no option of a command either."""
    return isinstance(path, str) and len(path) <= 200 and bool(_PATH.fullmatch(path)) and not {"..", ".", ".git"} & set(path.lower().split("/"))


def check_rows(data):
    """What is wrong with the rows and with the folders whose files others may take, one line each."""
    public = {m["repository"].removeprefix(OWNER) for m in data["members"] if m["repository"]}
    faults, seen = [], set()
    rows, owned = data.get("rows"), data.get("owned")
    if not isinstance(rows, list) or not isinstance(owned, list):
        return ["rows and owned: must be lists"]
    for i, row in enumerate(rows):
        where = f"rows[{i}]"
        kind = row.get("kind") if isinstance(row, dict) else None
        if kind not in KINDS:
            faults.append(f"{where}.kind: must be one of {', '.join(KINDS)}")
            continue
        want, may = {"kind", "owner", "consumer", "to"} | KEYS[kind], MORE.get(kind, set())
        if want - set(row) or set(row) - want - may:
            faults.append(f"{where}: a row of kind {kind} has {', '.join(sorted(want))}")
            continue
        for name in ("owner", "consumer"):
            if row[name] not in public:
                faults.append(f"{where}.{name}: {json.dumps(row[name])} is no public repository of members")
        for name in ("from", "to"):
            if name in row and not (name == "to" and kind == "live" and re.fullmatch(r"https://[a-z0-9.-]+/", str(row[name]))) and not safe(row[name]):
                faults.append(f"{where}.{name}: {json.dumps(row[name])} is no path inside the repository")
        for name in ("key", "args"):
            if name in row and not (isinstance(row[name], list) and row[name] and all(isinstance(k, str) and k for k in row[name])):
                faults.append(f"{where}.{name}: must be a list of words")
        if kind == "live" and (("from" in row) != ("args" in row) or "from" in row and "{out}" not in row["args"]):
            faults.append(f"{where}: names the tool that builds the site in from, and in args where {{out}} is its folder, or neither")
        for name, means in (("part", "a folder that has only some of the owner's files"), ("review", "a pin that moves only with a review")):
            if row.get(name, True) is not True:
                faults.append(f"{where}.{name}: is true, for {means}, or it is not there")
        # Two rows for one place would each be right and together say two things.
        place = (str(row["consumer"]).lower(), str(row["to"]).lower(), json.dumps(row.get("key")))
        if place in seen:
            faults.append(f"{where}: {row['consumer']} {row['to']} has a row already")
        seen.add(place)
    for i, folder in enumerate(owned):
        if not isinstance(folder, dict) or set(folder) != {"owner", "path"} or folder["owner"] not in public or not safe(folder["path"]):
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


class Repo:
    """One repository at the newest commit of its main."""

    def __init__(self, name, beside, cache, address=None):
        self.name, self.note = name, None
        self.address = address or f"{OWNER}{name}.git"
        asked = _git(None, "ls-remote", "--exit-code", self.address, "refs/heads/main", timeout=60)
        newest = asked.stdout.split("\t")[0] if asked.returncode == 0 else ""
        self.folder, self.commit = beside, newest if _SHA.fullmatch(newest) else None
        if self.commit and beside and self._has(self.commit):
            return
        copy = Path(cache) / f"{name}.git"
        if self.commit:
            if not copy.is_dir():
                self._clone(copy)
            elif _git(copy, "fetch", "-q", "origin", "+refs/heads/main:refs/heads/main", "+refs/tags/*:refs/tags/*").returncode:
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

    def older(self, path):
        """The names of what stood at this path before."""
        commits = _git(self.folder, "log", "-n", "500", "--format=%H", self.commit, "--", path).stdout.split()
        said = _git(self.folder, "cat-file", "--batch-check=%(objectname)", text="".join(f"{c}:{path}\n" for c in commits)).stdout
        return {line for line in said.split("\n") if _SHA.fullmatch(line)}

    def text(self, path):
        done = _git(self.folder, "cat-file", "blob", f"{self.commit}:{path}")
        if done.returncode:
            if self.id(path):
                raise Unreachable(f"{self.name}: {path} could not be fetched")
            return None
        return done.stdout

    def export(self, out):
        """The files of that commit in a new folder, without the history."""
        try:
            done = subprocess.run(["git", "-C", str(self.folder), "archive", "--format=tar", self.commit], capture_output=True, timeout=600)
        except subprocess.TimeoutExpired:
            done = None
        if not done or done.returncode:
            raise Unreachable(f"{self.name}: its files could not be fetched")
        with tarfile.open(fileobj=io.BytesIO(done.stdout)) as files:
            files.extractall(out, filter="data")

    def files(self, path=None):
        """{path: name of its bytes} of every ordinary file."""
        found = {}
        for line in _git(self.folder, "ls-tree", "-r", "-z", self.commit, *(["--", path] if path else [])).stdout.split("\0"):
            head, _, name = line.partition("\t")
            if name and head.startswith("100"):
                found[name] = head.split()[2]
        return found


class Family:
    def __init__(self, data, beside=SDK.parent, cache=None, get=None, now=None, addresses=None, there=None):
        self.data, self.get, self.addresses = data, get or program_pages._get, addresses or {}
        self.there = there or live.there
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
                if theirs.get(path) != name:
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
    def _run(tool, row, cwd, arguments):
        """What went wrong, or None. The tool sees no token of this computer."""
        env = {k: v for k, v in os.environ.items() if not re.search("TOKEN|SECRET|PASSWORD|KEY", k.upper())}
        try:
            done = subprocess.run([sys.executable, "-B", str(tool / row["from"]), *arguments], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        except subprocess.TimeoutExpired:
            return f"{row['from']} did not end within five minutes"
        return f"{row['from']} says: {' '.join(done.stderr.split())[-200:]}" if done.returncode else None

    def live(self, row):
        """The website against the site that its tool builds, or, where that needs more than this computer has, the commit it names."""
        owner, consumer = self.repo(row["owner"]), self.repo(row["consumer"])
        if "from" not in row:
            status, body = self.get(f"{row['to']}?at={int(self.now.timestamp())}")
            if status != 200:
                return ("missing", f"answers {status}") if status in (404, 410) else ("unreachable", f"{status or 'no answer'}")
            text = body.decode("utf-8", "replace")
            named = re.search(re.escape(f"{OWNER}{consumer.name}") + r"/commit/([0-9a-f]{7,40})", text)
            commit = named and _git(consumer.folder, "rev-parse", "--verify", "-q", f"{named[1]}^{{commit}}").stdout.strip()
            if not commit or _git(consumer.folder, "merge-base", "--is-ancestor", commit, consumer.commit).returncode:
                return "changed", "names no commit of main"
            after = _git(consumer.folder, "log", "--first-parent", "--format=%ct", f"{commit}..{consumer.commit}").stdout.split()
            hours = (self.now.timestamp() - min(map(int, after))) / 3600 if after else 0
            if hours > HOURS:
                return "behind", f"published from {commit[:8]}, and the next commit is {hours:.0f} hours old"
            looked, hrefs = "", [h for h in Marks(text).hrefs if h.startswith("https://")]
        else:
            with tempfile.TemporaryDirectory(prefix="impossible-family-", ignore_cleanup_errors=True) as folder:
                out = Path(folder) / "site"
                tool = self._exports(owner, consumer, Path(folder))
                wrong = self._run(tool, row, Path(folder) / "consumer", [str(out) if a == "{out}" else a for a in row["args"]])
                if wrong:
                    return "changed", wrong
                files = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
            if not files:
                return "changed", f"{row['from']} built no site"
            whole = len(files)
            pages = sorted((n for n in files if n.endswith((".html", ".css", ".js"))), key=lambda n: (n.count("/"), n))[:MOST]
            rest = sorted(set(files) - set(pages))
            day = self.now.toordinal() * (MOST - len(pages)) % len(rest) if rest else 0
            files = {n: files[n] for n in pages + (rest[day:] + rest[:day])[:MOST - len(pages)]}
            old, unknown = program_pages.published(files, row["to"], self.get)
            if old:
                return "changed", f"{len(old)} of {len(files)} files: {'; '.join(old[:3])}"
            if unknown:
                return "unreachable", f"{len(unknown)} of {len(files)} files: {'; '.join(unknown[:3])}"
            looked = f"{len(files)} of {whole} files looked at" if len(files) < whole else ""
            hrefs = [h for name, data in files.items() if name.endswith(".html") for h in Marks(data.decode("utf-8", "replace")).hrefs if h.startswith("https://")]
        # A page to edit needs a signed-in reader, and a host of fonts has no first page.
        asked = sorted({h.split("#")[0] for h in hrefs if "/edit/" not in h and not h.startswith(("https://fonts.googleapis.com", "https://fonts.gstatic.com"))})
        with ThreadPoolExecutor(6) as pool:
            answers = list(zip(asked, pool.map(self.there, asked)))
        gone = [url for url, status in answers if status in (404, 410)]
        silent = [url for url, status in answers if status in (0, 429) or status >= 500]
        if gone:
            return "changed", f"links that lead nowhere: {', '.join(gone[:3])}"
        return "unreachable" if silent else "in step", "; ".join(filter(None, [looked, f"no answer from {', '.join(silent[:3])}" if silent else ""]))

    def docs(self, row):
        """Each guide names its sources and the day it was read against them, on its first line. It is never rewritten here."""
        consumer = self.repo(row["consumer"])
        guides = [path for path in consumer.files(row["to"]) if path.endswith(".md")]
        if not guides:
            return "missing", f"{row['consumer']} has no guide in {row['to']}"
        there, found, old = consumer.files(), [], []
        version = self._version(consumer)

        def git(*arguments):
            return _git(consumer.folder, *arguments).stdout.strip()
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
                if sources and datetime.date.fromisoformat(fields.get("reviewed", "")) > self.now.date() + datetime.timedelta(days=1):
                    found.append(f"{page} was reviewed in the future")
            except ValueError:
                found.append(f"{page} does not say when it was reviewed")
            old += [f"{s} changed after {page}" for s in changed_since(git, page, [s for s in sources if s not in gone], consumer.commit)]
            for language, code in re.findall(r"^```(\w*)[^\n]*\n(.*?)^```", text, re.M | re.S):
                if language in ("sh", "powershell", "bash", "console"):
                    found += [f"{page}: {wrong}" for wrong in wrong_commands(code, lambda tool: consumer.text(tool) if tool in there else None)]
            for path in sorted(set(re.findall(r"`((?:tools|scripts|docs|src|tests|site|include|ui)/[\w./-]+\.[a-z]+)`", text))):
                if path not in there:
                    found.append(f"{page} names {path}, which is not there")
            if version:
                label, number = version
                found += [f"{page} says {label} {said}, and app.json says {number}"
                          for said in re.findall(rf"\b{re.escape(label)}\s+(?:version\s+)?(\d+\.\d+\.\d+)\b", text) if said != number]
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
            wrong = self._run(tool, row, there, row.get("args", []))
            if wrong:
                return "changed", wrong
            after = look()
        differ = sorted(n for n in before.keys() | after.keys() if before.get(n) != after.get(n))
        return ("changed", f"made again it is another one: {', '.join(differ[:3])}") if differ else ("in step", "")

    def green(self, owner):
        """The newest commit of main that its Build proved."""
        if owner.name not in self.greens:
            status, body = self.get(f"https://api.github.com/repos/rizonesoft/{owner.name}/actions/workflows/build.yml/runs?branch=main&event=push&status=success&per_page=1", token=os.environ.get("GH_TOKEN"))
            try:
                self.greens[owner.name] = json.loads(body)["workflow_runs"][0]["head_sha"] if status == 200 else None
            except (ValueError, KeyError, IndexError, TypeError):
                self.greens[owner.name] = None
        found = self.greens[owner.name]
        if not found or not _SHA.fullmatch(found) or _git(owner.folder, "merge-base", "--is-ancestor", found, owner.commit).returncode:
            raise Unreachable(f"{owner.name}: its newest green Build is not known")
        return found

    def pin(self, row):
        owner, consumer = self.repo(row["owner"]), self.repo(row["consumer"])
        text = consumer.text(row["to"])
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
        if not isinstance(pin, str) or not _SHA.fullmatch(pin) or _git(owner.folder, "merge-base", "--is-ancestor", pin, owner.commit).returncode:
            return "gone", f"{str(pin)[:12]} is no commit of the main of {row['owner']}"
        green = self.green(owner)
        after = _git(owner.folder, "log", "--first-parent", "--format=%ct", f"{pin}..{green}").stdout.split()
        if not after:
            return "in step", ""
        days = (self.now.timestamp() - min(map(int, after))) / 86400
        count = _git(owner.folder, "rev-list", "--count", f"{pin}..{green}").stdout.strip()
        tags = [t for t in _git(owner.folder, "tag", "--merged", green, "--no-merged", pin, "--list", "v*").stdout.split() if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
        old = days > DAYS or len(tags) >= RELEASES
        return "behind" if old else "in step", f"{count} commits and {len(tags)} releases, the first {days:.0f} days ago"

    def judge(self, row):
        try:
            word, more = getattr(self, row["kind"])(row)
            notes = [f"{n}: {self.repos[n].note}" for n in sorted({row["owner"], row["consumer"]}) if self.repos[n].note]
            if notes and word == "in step":  # it was so when somebody last answered
                word = "unreachable"
            return word, "; ".join(filter(None, [more, *notes]))
        except Unreachable as error:
            return "unreachable", str(error)
        except tarfile.TarError as error:  # such as a link that leads out of the repository
            return "changed", str(error)

    def without_row(self):
        """The files that somebody took and that no row names."""
        names = sorted({m["repository"].removeprefix(OWNER) for m in self.data["members"] if m["repository"]})
        self.open(names)
        whose = {}
        for folder in self.data["owned"]:
            if not isinstance(self.repos.get(folder["owner"]), Exception):
                for path, name in self.repos[folder["owner"]].files(folder["path"]).items():
                    if path.endswith(TAKEN):
                        whose.setdefault(name, []).append((folder["owner"], path))
        found = []
        for name in names:
            if isinstance(self.repos[name], Exception):
                continue
            rows = [r["to"] for r in self.data["rows"] if r["consumer"] == name and r["kind"] in ("copy", "made")]
            own = [f["path"] for f in self.data["owned"] if f["owner"] == name]
            for path, blob in self.repos[name].files().items():
                of = [w for w in whose.get(blob, ()) if w[0] != name]
                if of and path.endswith(TAKEN) and not any(path == to or path.startswith(to + "/") for to in rows + own):
                    found.append((name, path, *of[0]))
        folders = {}
        for name, path, owner, there in found:  # one line for a folder of them
            folders.setdefault((name, path.rpartition("/")[0], owner, there.rpartition("/")[0]), []).append((path, there))
        return [(name, files[0][0] if len(files) == 1 else into or ".", owner, files[0][1] if len(files) == 1 else there or ".", len(files))
                for (name, into, owner, there), files in sorted(folders.items())]

    def private_pins(self):
        """The programs beside this repository that the public list does not name. They are shown here and never published."""
        rows, named = [], {r["consumer"].lower() for r in self.data["rows"] if r["kind"] == "pin"}
        names = [n for n, folder in self.beside.items() if n.lower() not in named and n != "ImpossibleSDK" and (folder / "sdk.json").is_file()]
        self.open(names)
        return [{"kind": "pin", "owner": "ImpossibleSDK", "from": "sdk.json", "consumer": n, "to": "sdk.json", "private": True} for n in names]

    def status(self, private=True):
        rows = list(self.data["rows"])
        self.open({n for r in rows for n in (r["owner"], r["consumer"])})
        rows += self.private_pins() if private else []
        with ThreadPoolExecutor(8) as pool:
            said = [(row, *answer) for row, answer in zip(rows, pool.map(self.judge, rows))]
        return said + [({"kind": "copy", "owner": o, "from": f, "consumer": c, "to": p}, "no row", f"{n} taken, and the map does not say so") for c, p, o, f, n in self.without_row()]


TITLE = "What this repository takes from others is not in step"


def _bytes(repo, path):
    done = subprocess.run(["git", "-C", str(repo.folder), "cat-file", "blob", f"{repo.commit}:{path}"], capture_output=True, timeout=300)
    if done.returncode:
        raise Unreachable(f"{repo.name}: {path} could not be fetched")
    return done.stdout


def take(family, row, root):
    """Write the owner's files over the copy in a checkout. Where the copy has only some of them, only those are taken."""
    owner, source, to = family.repo(row["owner"]), row["from"], Path(root) / row["to"]
    if to.is_symlink() or not to.resolve().is_relative_to(Path(root).resolve()):
        raise RuntimeError(f"{row['to']} leads out of the checkout")
    files = owner.files(source)
    if source in files:
        want = {to: _bytes(owner, source)}
        old = []
    else:
        old = [p for p in to.rglob("*") if p.is_file() or p.is_symlink()] if to.is_dir() else []
        want = {to / path[len(source) + 1:]: path for path in files}
        want = {at: _bytes(owner, path) for at, path in want.items() if not row.get("part") or at in old}
    for at, data in want.items():
        at.parent.mkdir(parents=True, exist_ok=True)
        if at.is_symlink() or not at.resolve().is_relative_to(Path(root).resolve()):
            raise RuntimeError(f"{at} is a link")
        program_pages._replace(at, data)
    if not row.get("part"):
        for at in set(old) - set(want):
            at.unlink()


def prove(proof, root, said):
    """The build and tests of the repository itself, with the change in it."""
    ran = subprocess.run(proof, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5400)
    if ran.returncode:
        lines = (ran.stdout + "\n" + ran.stderr).split("\n")
        first = next((line for line in lines if re.match(r"(FAIL|ERROR)[: ]|.*\berror\b", line)), next((line for line in reversed(lines) if line.strip()), "no word"))
        raise RuntimeError(f"stays as it is, because the proof fails with {said}: {first.strip()[:200]}")


def repair(family, name, root, pins=False, proof=None):
    """(what was put right, what a person has to do) in the repository that this checkout is of.
    Where there is a proof, the build and tests of the repository, each change has to pass it. A pin does not move without one."""
    import program_repair
    program_repair.must_be_clean(root)  # before anything: a try that fails is undone by force
    left, done = [], []
    for row in [r for r in family.data["rows"] if r["consumer"] == name]:
        if (row["kind"] == "pin") != pins:
            continue
        said = f"{row['to']}, taken from {row['owner']}"
        word, more = family.judge(row)
        if word == "in step":
            continue
        if word == "unreachable":
            print(f"::warning::not known: {said}: {more}")
            continue
        if row["kind"] in ("live", "docs") or word in ("gone", "missing") or row["kind"] == "pin" and word != "behind":
            left.append(f"{said}: {word}: {more}")
            continue
        if row.get("review"):
            left.append(f"{said}: {word}, and it moves only with a review: {more}")
            continue
        try:
            if row["kind"] == "copy":
                def change(root, row=row):
                    take(family, row, root)
                    if proof:
                        prove(proof, root, family.repo(row["owner"]).commit[:8])
                    return [row["to"]], f"sync: {row['to']} as {row['owner']} has it at {family.repo(row['owner']).commit[:8]}", True
            elif row["kind"] == "made":
                def change(root, row=row):
                    with tempfile.TemporaryDirectory(prefix="impossible-family-", ignore_cleanup_errors=True) as folder:
                        tool = Path(root).resolve()
                        if row["owner"] != name:
                            tool = Path(folder) / "owner"
                            family.repo(row["owner"]).export(tool)
                        wrong = family._run(tool, row, root, row.get("args", []))
                    if wrong:
                        raise RuntimeError(wrong)
                    if proof:
                        prove(proof, root, "it made again")
                    return [row["to"]], f"sync: {row['to']} made again", True
            else:
                def change(root, row=row):
                    return move_pin(family, row, root, proof)
            if program_repair.publish(root, change):
                done.append(said)
            else:  # doing it again changes nothing, so the difference has another cause
                left.append(f"{said}: {word}: {more}")
        except (RuntimeError, tarfile.TarError, subprocess.SubprocessError) as error:
            program_repair._git(root, "checkout", "-q", "--force", "--detach", "origin/main")  # what the failed try left
            left.append(f"{said}: {error}")
    return done, left


def move_pin(family, row, root, proof):
    owner = family.repo(row["owner"])
    green, at = family.green(owner), Path(root) / row["to"]
    text = at.read_text(encoding="utf-8")
    old = json.loads(text)
    for key in row.get("key", ["commit"]):
        old = old[key]
    if text.count(old) != 1:
        raise RuntimeError(f"{old[:8]} does not stand in it once")
    program_pages._replace(at, text.replace(old, green).encode("utf-8"))
    if not proof:
        raise RuntimeError("there is no proof to move it with")
    prove(proof, root, green[:8])
    return [row["to"]], f"sync: Impossible SDK {green[:8]}" if row["owner"] == "ImpossibleSDK" else f"sync: {row['owner']} {green[:8]}", True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["status", "check", "repair"])
    parser.add_argument("checkout", nargs="?", type=Path)
    parser.add_argument("--repository", help="OWNER/NAME of the checkout")
    parser.add_argument("--pins", action="store_true", help="move the pins, and nothing else")
    parser.add_argument("--proof", nargs=argparse.REMAINDER, help="the command that has to pass with each change; the last option")
    parser.add_argument("--public", action="store_true", help="only what the published list names")
    parser.add_argument("--json", type=Path, metavar="FILE", help="write the states to this file, for the website")
    args = parser.parse_args()
    if (args.command == "repair") != bool(args.checkout and args.repository):
        parser.error("repair needs a checkout and --repository, and the others need neither")
    if args.command == "repair":
        import program_repair
        done, left = repair(Family(load(), beside=None), args.repository.partition("/")[2], args.checkout, args.pins, args.proof)
        for text in done:
            print(f"put right: {text}")
        for text in left:
            print(f"::warning::{text}")
        program_repair.tell(args.repository, left, title=f"{TITLE}: the pins" if args.pins else TITLE)
        return 0
    family = Family(load())
    said = family.status(private=not args.public)
    if args.json:
        args.json.write_text(json.dumps({"looked": f"{family.now:%Y-%m-%dT%H:%MZ}", "rows": [{"consumer": row["consumer"], "to": row["to"], "state": word} for row, word, _ in said]}, indent=1) + "\n", encoding="utf-8")
    else:
        for row, word, more in sorted(said, key=lambda s: (s[1] == "in step", s[0]["consumer"], s[0]["to"])):
            print(f"{word:12} {row['kind']:5} {row['consumer']} {row['to']}  from {row['owner']} {row.get('from', '')}" + (f"  ({more})" if more else ""))
    words = [word for _, word, _ in said]
    print(", ".join(f"{words.count(w)} {w}" for w in sorted(set(words))), file=sys.stderr)
    return int(args.command == "check" and set(words) != {"in step"})


if __name__ == "__main__":
    raise SystemExit(main())
