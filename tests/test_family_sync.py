"""What the repositories take from each other, on real git repositories: each planted difference is found and named by its row."""
import copy
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import family_sync
import program_pages

DAY = 86400
NOW = datetime.datetime(2026, 12, 23, tzinfo=datetime.timezone.utc)
MEMBER = {"short": "XX", "header": False, "kind": "family", "line": "A repository", "site": None}
DATA = {
    "members": [{**MEMBER, "name": name, "repository": f"https://github.com/rizonesoft/{name}"} for name in ("Owner", "Taker")],
    "owned": [{"owner": "Owner", "path": "art"}],
    "rows": [
        {"kind": "copy", "owner": "Owner", "from": "art/a.svg", "consumer": "Taker", "to": "pictures/a.svg"},
        {"kind": "copy", "owner": "Owner", "from": "art/set", "consumer": "Taker", "to": "set"},
        {"kind": "copy", "owner": "Owner", "from": "art/many", "consumer": "Taker", "to": "some", "part": True},
        {"kind": "made", "owner": "Owner", "from": "make.py", "consumer": "Taker", "to": "made.txt", "args": ["loud"]},
        {"kind": "pin", "owner": "Owner", "from": "make.py", "consumer": "Taker", "to": "pin.json"},
    ],
}
MAKE = "import sys\nfrom pathlib import Path\nPath('made.txt').write_text(Path('words.txt').read_text().upper() + sys.argv[1], newline='\\n')\n"


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root, self.data = Path(folder.name), copy.deepcopy(DATA)
        (self.root / "beside").mkdir()
        self.green, self.asked = None, 0
        self.first = self.commit("Owner", {"art/a.svg": "a", "art/set/1.svg": "1", "art/set/2.svg": "2", "art/many/x.png": "x", "art/many/y.png": "y", "make.py": MAKE}, days=20)
        self.commit("Taker", {"pictures/a.svg": "a", "set/1.svg": "1", "set/2.svg": "2", "some/x.png": "x", "words.txt": "words ", "made.txt": "WORDS loud", "pin.json": json.dumps({"commit": self.first})}, days=20)

    def git(self, folder, *arguments, **more):
        return subprocess.run(["git", "-C", str(folder), "-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "core.autocrlf=false", *arguments], check=True, capture_output=True, text=True, **more).stdout.strip()

    def commit(self, name, files, days=0, tag=None):
        """On the main that others see. A None takes the file away."""
        far, work = self.root / f"{name}.git", self.root / "beside" / name
        if not far.is_dir():
            self.git(self.root, "init", "-q", "--bare", "-b", "main", str(far))
            self.git(self.root, "init", "-q", "-b", "main", str(work))
        for path, text in files.items():
            (work / path).parent.mkdir(parents=True, exist_ok=True)
            (work / path).unlink() if text is None else (work / path).write_bytes(text.encode())
        self.git(work, "add", "-A")
        when = f"{int(NOW.timestamp() - days * DAY)} +0000"
        self.git(work, "commit", "-qm", "a change", env={**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when})
        if tag:
            self.git(work, "tag", tag)
        self.git(work, "push", "-q", "--tags", str(far), "main")
        self.git(work, "fetch", "-q", str(far), "main:refs/remotes/origin/main")
        return self.git(work, "rev-parse", "HEAD")

    def get(self, url, token=None):
        self.asked += 1
        if self.green == "nobody":
            return 0, b""
        return 200, json.dumps({"workflow_runs": [{"head_sha": self.green or self.git(self.root / "Owner.git", "rev-parse", "main")}]}).encode()

    def said(self, beside=True, **more):
        for name in ("Owner", "Taker"):  # a checkout is found by the address it was cloned from
            work = self.root / "beside" / name
            if not self.git(work, "remote"):
                self.git(work, "remote", "add", "origin", f"https://github.com/rizonesoft/{name}.git")
        self.family = family_sync.Family(self.data, beside=self.root / "beside" if beside else None, cache=self.root / "cache", get=more.get("get") or self.get, now=NOW, there=more.get("there"),
                                         addresses=more.get("addresses") or {n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        return [(row["to"], word, more) for row, word, more in self.family.status()]

    def odd(self, **more):
        return [(to, word) for to, word, _ in self.said(**more) if word != "in step"]


class Map(unittest.TestCase):
    def test_rows_of_this_repository_are_right(self):
        family_sync.load()

    def test_rows_that_break_a_rule_are_refused_by_name(self):
        for change, says in (
            ({"owner": "Nobody"}, "rows[0].owner: \"Nobody\" is no public"), ({"consumer": "Secret"}, "rows[0].consumer: \"Secret\" is no public"),
            ({"kind": "borrow"}, "rows[0].kind: must be one of"), ({"to": "../out"}, "rows[0].to: \"../out\" is no path"), ({"from": "/etc/passwd"}, "rows[0].from:"),
            ({"to": "a/.git/hooks"}, "rows[0].to:"), ({"to": "--output=x"}, "rows[0].to:"), ({"to": "a\\b"}, "rows[0].to:"), ({"to": ""}, "rows[0].to:"), ({"to": 5}, "rows[0].to:"),
            ({"to": "SET"}, "rows[1]: Taker set has a row already"), ({"extra": 1}, "rows[0]: a row of kind copy has"), ({"part": "yes"}, "rows[0].part:"), ({"key": ["a"]}, "rows[0]: a row"),
        ):
            with self.subTest(change):
                data = copy.deepcopy(DATA)
                data["rows"][0].update(change)
                said = family_sync.check_rows(data)
                self.assertEqual(len(said), 1, said)
                self.assertIn(says, said[0])
        data = copy.deepcopy(DATA)
        del data["rows"][0]["owner"]
        self.assertIn("rows[0]: a row of kind copy has consumer, from, kind, owner, to", family_sync.check_rows(data))
        data = copy.deepcopy(DATA)
        data["owned"].append({"owner": "Owner", "path": ".."})
        self.assertIn("owned[1]", family_sync.check_rows(data)[0])
        self.assertEqual(family_sync.check_rows(DATA), [])
        self.assertEqual(program_pages.check_family(DATA), [])


class Rows(Case):
    def test_rows_in_step(self):
        for beside in (True, False):
            with self.subTest(beside=beside):
                self.assertEqual(self.odd(beside=beside), [])
        self.assertEqual({p.name for p in (self.root / "cache").iterdir()}, {"Owner.git", "Taker.git"})

    def test_rows_of_a_copy(self):
        self.commit("Taker", {"pictures/a.svg": "b", "set/2.svg": "3"})
        self.assertEqual(self.odd(), [("pictures/a.svg", "changed"), ("set", "changed")])
        self.commit("Taker", {"pictures/a.svg": "a", "set/2.svg": "2"})
        self.commit("Owner", {"art/a.svg": "newer", "art/set/3.svg": "3"})
        self.assertEqual(self.odd(), [("pictures/a.svg", "behind"), ("set", "behind")])
        self.commit("Owner", {"art/a.svg": None})
        self.commit("Taker", {"set/1.svg": None, "set/2.svg": None})
        self.assertEqual(self.odd(), [("pictures/a.svg", "gone"), ("set", "missing")])

    def test_rows_of_a_folder_that_has_only_some(self):
        self.commit("Owner", {"art/many/x.png": "newer"})
        self.assertIn(("some", "behind", "1 behind: x.png"), self.said())
        self.commit("Taker", {"some/x.png": "mine", "some/z.png": "z"})
        self.assertIn(("some", "changed", "1 changed: x.png; 1 gone: z.png"), self.said())

    def test_rows_read_what_is_released_and_not_the_working_tree(self):
        for name, path in (("Owner", "art/a.svg"), ("Taker", "pictures/a.svg")):
            (self.root / "beside" / name / path).write_text("not committed", encoding="utf-8")
        self.git(self.root / "beside/Owner", "commit", "-qam", "committed, and not pushed")
        before = {n: self.git(self.root / "beside" / n, "for-each-ref") for n in ("Owner", "Taker")}
        self.assertEqual(self.odd(), [])
        self.assertEqual({n: self.git(self.root / "beside" / n, "for-each-ref") for n in ("Owner", "Taker")}, before)

    def test_rows_of_a_made_part(self):
        self.commit("Taker", {"made.txt": "WORDS louD"})
        self.assertIn(("made.txt", "changed", "made again it is another one: made.txt"), self.said())
        self.commit("Taker", {"made.txt": "WORDS loud", "words.txt": "other "})
        self.assertEqual(self.odd(), [("made.txt", "changed")])
        self.commit("Owner", {"make.py": "raise SystemExit('no')\n"})
        self.assertIn("make.py says: no", dict((to, more) for to, _, more in self.said())["made.txt"])
        self.assertEqual((self.root / "beside/Taker/made.txt").read_text(encoding="utf-8"), "WORDS loud")

    def test_rows_of_a_pin(self):
        def word():
            return next((w, more) for to, w, more in self.said() if to == "pin.json")
        self.commit("Owner", {"new.txt": "1"}, days=6)
        self.assertEqual(word(), ("in step", "1 commits and 0 releases, the first 6 days ago"))
        self.commit("Taker", {"pin.json": json.dumps({"commit": "0" * 40})})
        self.assertEqual(word()[0], "gone")
        self.commit("Taker", {"pin.json": json.dumps({"commit": "main"})})
        self.assertEqual(word()[0], "gone")
        self.commit("Taker", {"pin.json": json.dumps({"commit": None})})
        self.assertEqual(word()[0], "missing")
        self.commit("Taker", {"pin.json": "{"})
        self.assertEqual(word()[0], "changed")
        self.commit("Taker", {"pin.json": json.dumps({"commit": self.first})})
        self.commit("Owner", {"new.txt": "2"}, tag="v1.0.0")
        self.assertEqual(word()[0], "in step")
        self.commit("Owner", {"new.txt": "3"}, tag="v1.1.0")
        self.assertEqual(word()[0], "behind")

    def test_rows_of_a_pin_of_eight_days(self):
        second = self.commit("Owner", {"new.txt": "1"}, days=8)
        self.commit("Owner", {"new.txt": "2"}, days=1)
        self.assertEqual(self.odd(), [("pin.json", "behind")])
        self.commit("Taker", {"pin.json": json.dumps({"commit": second})})
        self.assertEqual(self.odd(), [])
        self.commit("Taker", {"pin.json": json.dumps({"commit": self.first})})
        self.green = self.first  # nothing newer has a green Build, so nothing newer can be taken
        self.assertEqual(self.odd(), [])

    def test_rows_of_who_does_not_answer(self):
        self.green = "nobody"
        self.assertEqual(self.odd(), [("pin.json", "unreachable")])
        self.green = None
        self.said(beside=False)
        gone = {n: str(self.root / "nowhere.git") for n in ("Owner", "Taker")}
        said = self.said(beside=False, addresses=gone)  # from the last good copy, which is no pass
        self.assertEqual({word for _, word, _ in said}, {"unreachable"})
        self.assertIn("the last copy", said[0][2])
        self.commit("Taker", {"pictures/a.svg": "b"})
        self.assertEqual(self.odd(beside=False, addresses=gone)[0], ("pictures/a.svg", "unreachable"))  # the copy does not know of it
        self.assertEqual(self.odd(addresses=gone)[0], ("pictures/a.svg", "changed"))  # the checkout beside this one does
        self.family = family_sync.Family(self.data, beside=None, cache=self.root / "empty", get=self.get, now=NOW, addresses=gone)
        self.assertEqual({word for _, word, _ in self.family.status()}, {"unreachable"})
        self.assertFalse((self.root / "empty").exists())

    def test_rows_that_are_missing_are_found(self):
        self.commit("Taker", {"deep/down/taken.svg": "a", "notes.txt": "a"})
        self.assertEqual(self.odd(), [("deep/down/taken.svg", "no row")])
        self.commit("Taker", {"deep/down/more.svg": "1", "deep/down/most.svg": "2"})
        self.assertIn(("deep/down", "no row", "2 taken, and the map does not say so"), self.said())  # one line for a folder of them
        self.data["rows"] += [{"kind": "copy", "owner": "Owner", "from": "art", "consumer": "Taker", "to": "deep/down", "part": True}]
        self.assertNotIn("no row", dict(self.odd()).values())

    def test_rows_of_a_private_program_are_not_public(self):
        work = self.root / "beside/Hidden"
        self.git(self.root, "init", "-q", "-b", "main", str(work))
        (work / "sdk.json").write_text(json.dumps({"commit": self.first}), encoding="utf-8")
        self.git(work, "add", "-A")
        self.git(work, "commit", "-qm", "a program")
        self.git(work, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.git(work, "remote", "add", "origin", "https://github.com/rizonesoft/Hidden.git")
        self.data["members"][0].update(name="ImpossibleSDK", repository="https://github.com/rizonesoft/ImpossibleSDK")
        addresses = {"ImpossibleSDK": str(self.root / "Owner.git"), "Taker": str(self.root / "Taker.git"), "Hidden": str(work)}
        self.data["rows"], self.data["owned"] = [], []
        self.said(addresses=addresses)
        self.assertEqual([(r["consumer"], word) for r, word, _ in self.family.status()], [("Hidden", "in step")])
        self.assertEqual(self.family.status(private=False), [])

    def test_rows_of_a_website_need_its_builder_whole_or_not_at_all(self):
        for more, right in (({}, True), ({"from": "a.py", "args": ["{out}"]}, True), ({"from": "a.py"}, False), ({"args": ["{out}"]}, False), ({"from": "a.py", "args": ["out"]}, False)):
            data = {**DATA, "rows": [{"kind": "live", "owner": "Owner", "consumer": "Taker", "to": "https://taker.example/", **more}]}
            self.assertEqual(family_sync.check_rows(data) == [], right, more)
        data["rows"] = [{"kind": "live", "owner": "Owner", "consumer": "Taker", "to": "http://taker.example/"}]
        self.assertIn("rows[0].to", family_sync.check_rows(data)[0])


SITE = """import sys
from pathlib import Path
out = Path(sys.argv[1])
out.mkdir()
words = Path('words.txt').read_text().strip()
(out / 'index.html').write_text('<p>' + words + '</p><a href="https://else.example/a#b">x</a>', newline='\\n')
(out / '404.html').write_text('nothing', newline='\\n')
"""


class Repair(Case):
    """Each repository puts itself right, and only on its own main."""

    def setUp(self):
        super().setUp()
        self.far, self.near = self.root / "Taker.git", self.root / "near"
        self.git(self.root, "clone", "-q", str(self.far), str(self.near))

    def repair(self, **more):
        family = family_sync.Family(self.data, beside=None, cache=self.root / "cache", get=self.get, now=NOW, there=lambda url: 200,
                                    addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        return family_sync.repair(family, "Taker", self.near, **more)

    def shown(self, path):
        return self.git(self.far, "show", f"main:{path}")

    def test_repair_takes_copies_and_made_parts_again(self):
        self.commit("Owner", {"art/a.svg": "newer", "art/set/1.svg": None, "art/set/deep/3.svg": "3", "art/many/x.png": "xx", "art/many/z.png": "z"})
        self.commit("Taker", {"made.txt": "old", "pictures/mine.txt": "mine"})
        done, left = self.repair()
        self.assertEqual((len(done), left), (4, []))
        self.assertEqual(self.odd(), [])
        self.assertEqual(self.git(self.far, "ls-tree", "-r", "--name-only", "main").split("\n"),
                         ["made.txt", "pictures/a.svg", "pictures/mine.txt", "pin.json", "set/2.svg", "set/deep/3.svg", "some/x.png", "words.txt"])
        self.assertEqual(self.shown("pictures/mine.txt"), "mine")
        count = self.git(self.far, "rev-list", "--count", "main")
        self.assertEqual(self.repair(), ([], []))  # a second run finds nothing
        self.assertEqual(self.git(self.far, "rev-list", "--count", "main"), count)

    def test_repair_moves_a_pin_only_with_its_proof(self):
        new = self.commit("Owner", {"new.txt": "1"}, days=9)
        self.assertEqual(self.repair(), ([], []))  # pins are asked for by themselves
        no = [sys.executable, "-c", "print('ok'); print('FAIL: test_of_the_taker'); print('error: later'); raise SystemExit(1)"]
        done, left = self.repair(pins=True, proof=no)
        self.assertEqual((done, len(left)), ([], 1))
        self.assertRegex(left[0], "pin.json, taken from Owner: stays as it is, .*FAIL: test_of_the_taker")
        self.assertIn(self.first, self.shown("pin.json"))
        self.assertIn(self.first, (self.near / "pin.json").read_text(encoding="utf-8"))
        look = [sys.executable, "-c", f"raise SystemExit({new!r} not in open('pin.json').read())"]
        self.assertEqual(len(self.repair(pins=True, proof=look)[0]), 1)
        self.assertIn(new, self.shown("pin.json"))

    def test_repair_takes_nothing_that_the_build_refuses_or_that_needs_a_review(self):
        self.commit("Owner", {"art/a.svg": "newer"}, days=9)
        self.commit("Taker", {"made.txt": "old"})
        no = [sys.executable, "-c", "print('FAIL: test_of_the_taker'); raise SystemExit(1)"]
        done, left = self.repair(proof=no)
        self.assertEqual((done, len(left)), ([], 2))
        self.assertEqual((self.shown("pictures/a.svg"), self.shown("made.txt")), ("a", "old"))
        self.assertIn("because the proof fails with", left[0])
        self.assertEqual(len(self.repair(proof=[sys.executable, "-c", "raise SystemExit(open('pictures/a.svg').read() not in ('a', 'newer'))"])[0]), 2)
        next(r for r in self.data["rows"] if r["kind"] == "pin")["review"] = True
        self.assertEqual(family_sync.check_rows(self.data), [])
        done, left = self.repair(pins=True, proof=[sys.executable, "-c", ""])
        self.assertEqual(done, [])
        self.assertIn("behind, and it moves only with a review", left[0])

    def test_repair_leaves_uncommitted_files_alone(self):
        self.commit("Owner", {"art/a.svg": "newer"})
        (self.near / "words.txt").write_text("a session writes here", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "not committed"):
            self.repair()
        self.assertEqual((self.near / "words.txt").read_text(encoding="utf-8"), "a session writes here")
        self.assertEqual(self.shown("pictures/a.svg"), "a")

    def test_repair_never_rewrites_a_guide(self):
        self.data["rows"].append({"kind": "docs", "owner": "Taker", "consumer": "Taker", "to": "docs"})
        self.commit("Taker", {"docs/a.md": "# A guide that names nothing\n"})
        done, left = self.repair()
        self.assertEqual(done, [])
        self.assertIn("docs/a.md names no sources", left[0])

    @unittest.skipIf(sys.platform == "win32", "a link needs a right there")
    def test_repair_follows_no_link_out_of_the_checkout(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.git(self.near, "rm", "-rq", "set")
        (self.near / "set").symlink_to(outside)
        self.git(self.near, "add", "-A")
        self.git(self.near, "commit", "-qm", "a link")
        self.git(self.near, "push", "-q", "origin", "HEAD:main")
        done, left = self.repair()
        self.assertEqual(done, [])
        self.assertEqual([text.split(",")[0] for text in left], ["set", "made.txt"])  # the made part is not made in such a checkout
        self.assertEqual(list(outside.iterdir()), [])


class Docs(Case):
    """What is published and what is written: each planted stale fact is named."""
    GUIDE = ('<!-- page: group="Guide" order=1 sources=tools/run.py,data reviewed=2026-12-20 -->\n# A guide\n\nWhat it says.\n\n'
             "See `tools/run.py`. This is Sample 1.2.3, made with Python 3.13.\n\n```sh\npython3 tools/run.py --fast\n```\n")

    def setUp(self):
        super().setUp()
        self.data["rows"], self.data["owned"] = [{"kind": "docs", "owner": "Taker", "consumer": "Taker", "to": "docs/guide"}], []
        self.commit("Taker", {"tools/run.py": 'add("--fast")\n', "data/one.txt": "1", "app.json": '{"label": "Sample", "version": "1.2.3"}'}, days=5)
        self.commit("Taker", {"docs/guide/a.md": self.GUIDE}, days=4)

    def one(self, **more):
        return self.said(**more)[0][1:]

    def test_docs_in_step(self):
        self.assertEqual(self.one(), ("in step", ""))

    def test_docs_whose_source_changed_are_behind(self):
        self.commit("Taker", {"data/one.txt": "2"}, days=3)
        self.assertEqual(self.one(), ("behind", "data changed after docs/guide/a.md"))
        self.commit("Taker", {"docs/guide/a.md": self.GUIDE + "\nA word was wrong.\n"}, days=1)
        self.assertEqual(self.one()[0], "behind")  # to mend a word is no review
        self.commit("Taker", {"docs/guide/a.md": self.GUIDE.replace("2026-12-20", "2026-12-21")}, days=1)
        self.assertEqual(self.one(), ("in step", ""))

    def test_docs_that_say_what_is_not_so_are_named(self):
        for old, new, says in (
            ("sources=tools/run.py,data ", "", "docs/guide/a.md names no sources"), (self.GUIDE.split("\n")[0], "", "docs/guide/a.md names no sources"),
            ("sources=tools/run.py,data", "sources=tools/gone.py,data", "docs/guide/a.md names tools/gone.py, which is not there"),
            ("sources=tools/run.py,data", "sources=../secret,data", "docs/guide/a.md names ../secret, which is not there"),
            ("--fast", "--slow", "docs/guide/a.md: tools/run.py has no --slow"), ("python3 tools/run.py", "python3 tools/ran.py", "docs/guide/a.md: no such command: tools/ran.py"),
            ("See `tools/run.py`", "See `docs/gone.md`", "docs/guide/a.md names docs/gone.md, which is not there"), ("Sample 1.2.3", "Sample 1.2.4", "docs/guide/a.md says Sample 1.2.4, and app.json says 1.2.3"),
            ("reviewed=2026-12-20", "reviewed=2027-12-20", "docs/guide/a.md was reviewed in the future"), ("reviewed=2026-12-20", "reviewed=soon", "docs/guide/a.md does not say when it was reviewed"),
        ):
            with self.subTest(says):
                self.commit("Taker", {"docs/guide/a.md": self.GUIDE.replace(old, new, 1)})
                word, said = self.one()
                self.assertEqual(word, "changed")
                self.assertIn(says, said)
        self.commit("Taker", {"docs/guide/a.md": None})
        self.assertEqual(self.one()[0], "missing")

    def test_docs_website_is_the_one_that_its_tool_builds(self):
        self.commit("Taker", {"tools/site.py": SITE})
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "from": "tools/site.py", "args": ["{out}"], "consumer": "Taker", "to": "https://taker.example/"}]
        pages = {"": (200, b'<p>words</p><a href="https://else.example/a#b">x</a>'), "nothing": (404, b"nothing")}

        def get(url, token=None):
            name = url.removeprefix("https://taker.example/").partition("?")[0]
            return pages["nothing" if name.startswith("nothing-is-here") else name]
        asked = []
        there = lambda url: asked.append(url) or 200  # noqa: E731
        self.assertEqual(self.one(get=get, there=there), ("in step", ""))
        self.assertEqual(asked, ["https://else.example/a"])
        self.assertEqual(self.one(get=get, there=lambda url: 404), ("changed", "links that lead nowhere: https://else.example/a"))
        self.assertEqual(self.one(get=get, there=lambda url: 0), ("unreachable", "no answer from https://else.example/a"))
        self.assertEqual(self.one(get=get, there=lambda url: 503)[0], "unreachable")
        self.assertEqual(self.one(get=get, there=lambda url: 403)[0], "in step")  # it is there, and lets no machine in
        for answer, word in (((200, b"old"), "changed"), ((404, b"gone"), "changed"), ((0, b""), "unreachable"), ((503, b"busy"), "unreachable")):
            with self.subTest(answer):
                kept, pages[""] = pages[""], answer
                self.assertEqual(self.one(get=get, there=there)[0], word)
                pages[""] = kept
        self.commit("Taker", {"tools/site.py": "raise SystemExit('broken')\n"})
        self.assertEqual(self.one(get=get, there=there), ("changed", "tools/site.py says: broken"))

    def test_docs_website_names_the_commit_it_was_published_from(self):
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "consumer": "Taker", "to": "https://taker.example/"}]
        head = self.commit("Taker", {"new.txt": "1"}, days=3)
        page = [200, f'<a href="https://github.com/rizonesoft/Taker/commit/{head[:7]}">x</a>'.encode()]
        look = lambda: self.one(get=lambda url, token=None: tuple(page), there=lambda url: 200)  # noqa: E731
        self.assertEqual(look(), ("in step", ""))
        self.commit("Taker", {"new.txt": "2"}, days=0.5)
        self.assertEqual(look(), ("in step", ""))  # its publishing may still be on the way
        self.commit("Taker", {"new.txt": "3"}, days=0)
        old = page[1]
        page[1] = f'<a href="https://github.com/rizonesoft/Taker/commit/{self.git(self.root / "Taker.git", "rev-parse", "main~3")}">x</a>'.encode()
        self.assertEqual(look()[0], "behind")
        page[1] = b"no commit"
        self.assertEqual(look(), ("changed", "names no commit of main"))
        page[:] = [0, old]
        self.assertEqual(look()[0], "unreachable")
        page[:] = [404, old]
        self.assertEqual(look()[0], "missing")


if __name__ == "__main__":
    unittest.main()
