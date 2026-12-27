"""What the repositories take from each other, on real git repositories: each planted difference is found and named by its row."""
import contextlib
import copy
import datetime
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import family_sync
import private_desktop
import program_pages

DAY = 86400
NOW = datetime.datetime(2026, 12, 23, tzinfo=datetime.timezone.utc)
MEMBER = {"short": "XX", "header": False, "kind": "family", "line": "A repository", "site": None}
GH = "https://github.com/"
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

    def commit(self, name, files, days=0, tag=None, onto=False, says="a change"):
        """On the main that others see, and onto what a repair wrote there if asked. A None takes the file away."""
        far, work = self.root / f"{name}.git", self.root / "beside" / name
        if onto:
            self.git(work, "pull", "-q", "--rebase", str(far), "main")
        if not far.is_dir():
            self.git(self.root, "init", "-q", "--bare", "-b", "main", str(far))
            self.git(self.root, "init", "-q", "-b", "main", str(work))
        for path, text in files.items():
            (work / path).parent.mkdir(parents=True, exist_ok=True)
            (work / path).unlink() if text is None else (work / path).write_bytes(text.encode())
        self.git(work, "add", "-A")
        when = f"{int(NOW.timestamp() - days * DAY)} +0000"
        self.git(work, "commit", "-qm", says, env={**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when})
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

    def test_every_website_of_the_family_has_the_one_row_that_compares_it(self):
        family = family_sync.Family(family_sync.load(), beside=None)
        real = family.data
        self.assertEqual(family.unread_sites(), [])
        for at, row in enumerate(real["rows"]):
            if row["kind"] == "live":
                other = next(m["repository"].rsplit("/", 1)[-1] for m in real["members"] if m["repository"] and m["repository"].rsplit("/", 1)[-1] != row["consumer"])
                rest = real["rows"][:at] + real["rows"][at + 1:]
                for more in ([], [{**row, "to": "https://other.example/"}], [{**row, "owner": other, "consumer": other}]):
                    family.data = {**real, "rows": [*rest, *more]}
                    self.assertEqual(family_sync.check_rows(family.data), [])  # nothing else stops it
                    ((name, site, why),) = family.unread_sites()
                    self.assertEqual((name, site), (row["consumer"], row["to"]))
                    self.assertIn("no row compares this website", why)

    def test_a_website_has_one_row_whoever_it_is_compared_with(self):
        real = family_sync.load()
        row = next(r for r in real["rows"] if r["kind"] == "live")
        other = next(m["repository"].rsplit("/", 1)[-1] for m in real["members"] if m["repository"] and m["repository"].rsplit("/", 1)[-1] != row["consumer"])
        for second in (row, {**row, "owner": other, "consumer": other}, {**row, "to": row["to"].upper().replace("HTTPS", "https")}):
            data = {**real, "rows": [*real["rows"], second]}
            self.assertTrue(any("has a row already" in fault or "is no path" in fault for fault in family_sync.check_rows(data)), second)
        family = family_sync.Family({**real, "rows": [*real["rows"], {**row, "owner": other, "consumer": other}]}, beside=None)
        ((name, site, why),) = family.unread_sites()  # a map that nobody checked says it too
        self.assertEqual((name, site), (row["consumer"], row["to"]))
        self.assertIn(f"only that of {name} is right", why)

    def test_a_website_without_a_public_repository_is_told(self):
        real = family_sync.load()
        early = {**next(m for m in real["members"] if m["site"]), "name": "Impossible Early", "site": "https://early.impossibleos.co/", "repository": None}
        data = {**real, "members": [*real["members"], early]}
        self.assertEqual((program_pages.check_family(data), family_sync.check_rows(data)), ([], []))
        ((name, site, why),) = family_sync.Family(data, beside=None).unread_sites()
        self.assertEqual((name, site), ("Impossible Early", "https://early.impossibleos.co/"))
        self.assertIn("names no public repository", why)

    def test_rows_that_break_a_rule_are_refused_by_name(self):
        for change, says in (
            ({"owner": "Nobody"}, "rows[0].owner: \"Nobody\" is no public"), ({"consumer": "Secret"}, "rows[0].consumer: \"Secret\" is no public"),
            ({"kind": "borrow"}, "rows[0].kind: must be one of"), ({"to": "../out"}, "rows[0].to: \"../out\" is no path"), ({"from": "/etc/passwd"}, "rows[0].from:"),
            ({"to": "a/.git/hooks"}, "rows[0].to:"), ({"to": "--output=x"}, "rows[0].to:"), ({"to": "a\\b"}, "rows[0].to:"), ({"to": ""}, "rows[0].to:"), ({"to": 5}, "rows[0].to:"),
            ({"to": "SET"}, "rows[1]: Taker set has a row already"), ({"extra": 1}, "rows[0]: a row of kind copy has"), ({"part": "yes"}, "rows[0].part:"), ({"but": ["a"]}, "rows[0].but:"), ({"part": True, "but": ["../a"]}, "rows[0].but:"), ({"key": ["a"]}, "rows[0]: a row"),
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
        for change in ({"kind": ["copy"]}, {"kind": {}}, {"owner": ["Owner"]}, {"consumer": {}}, {"to": None}, {"from": [1]}):
            with self.subTest(change):
                data = copy.deepcopy(DATA)
                data["rows"][0].update(change)
                self.assertEqual(len(family_sync.check_rows(data)), 1)
        data = copy.deepcopy(DATA)
        data["rows"].append({**data["rows"][4], "key": ["commit"]})  # what a row without a key means
        self.assertEqual(family_sync.check_rows(data), ["rows[5]: Taker pin.json has a row already"])
        data = copy.deepcopy(DATA)
        data["owned"].append({"owner": ["Owner"], "path": "art"})
        self.assertIn("owned[1]", family_sync.check_rows(data)[0])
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
        self.data["rows"][2]["but"] = ["x.png"]  # a file that the taker keeps as its own, as a notice of its own licence
        self.assertIn(("some", "gone", "1 gone: z.png"), self.said())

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

    def test_rows_of_a_made_part_need_a_tool_that_makes_it(self):
        self.commit("Owner", {"make.py": "print('nothing to do')\n"})
        self.assertIn(("made.txt", "changed", "made again it is another one: made.txt"), self.said())
        inside = ("import re\nfrom pathlib import Path\nat = Path('made.txt')\ntext = at.read_text()\n"
                  "new = re.sub('(<!-- page:x -->).*?(<!-- /page:x -->)', r'\\1\\nWORDS\\n\\2', text, flags=re.S)\nif new != text: at.write_text(new, newline='\\n')\n")
        self.commit("Owner", {"make.py": inside})
        self.commit("Taker", {"made.txt": "mine\n<!-- page:x -->\nWORDS\n<!-- /page:x -->\nmine too\n"})
        self.assertEqual(self.odd(), [])  # it writes only what differs, between its marks
        for name in ("Owner", "Taker"):
            self.git(self.root / "beside" / name, "config", "core.autocrlf", "true")
        self.assertEqual(self.odd(), [])  # as Git for Windows is set up
        self.commit("Owner", {"make.py": "print('nothing to do')\n"})
        self.assertEqual(self.odd(), [("made.txt", "changed")])

    def test_rows_of_a_made_part_get_no_token_and_no_home(self):
        self.commit("Owner", {"make.py": "import os\nfrom pathlib import Path\nassert 'GH_TOKEN' not in os.environ and 'SSH_AUTH_SOCK' not in os.environ\nassert str(Path.home()) != " + repr(str(Path.home())) + "\n" + MAKE})
        with mock.patch.dict(os.environ, {"GH_TOKEN": "x", "SSH_AUTH_SOCK": "x"}):
            self.assertEqual(self.odd(), [])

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
        self.green = self.first
        self.assertIn(("pin.json", "changed", f"{second[:12]} is newer than {self.first[:12]}, the newest commit that a Build proved"), self.said())
        self.commit("Taker", {"pin.json": json.dumps({"commit": self.first})})
        self.assertEqual(self.odd(), [])  # nothing newer has a green Build, so nothing newer can be taken

    def test_rows_of_a_pin_count_the_releases_that_the_owner_has(self):
        for number in "12":
            new = self.commit("Owner", {"new.txt": number}, days=1)
            self.git(self.root / "Owner.git", "tag", *(["-a", "-m", "x"] if number == "1" else []), f"v1.{number}.0", new)  # the copy beside knows no tag
        self.assertEqual(self.odd(), [("pin.json", "behind")])
        self.commit("Owner", {"make.py": None})
        self.assertIn(("pin.json", "gone", "Owner has no make.py"), self.said())

    def test_rows_when_git_fails_are_not_known(self):
        self.commit("Taker", {"pictures/a.svg": "b", "some/x.png": "z"})
        self.commit("Owner", {"new.txt": "1"}, days=9)
        self.assertEqual({word for to, word, _ in self.said() if to in ("pictures/a.svg", "some", "pin.json")}, {"changed", "behind"})
        real = family_sync._git
        for command, rows in (("ls-tree", ["some"]), ("log", ["pictures/a.svg", "some", "pin.json"]), ("rev-list", ["pin.json"])):
            def failing(folder, *arguments, **more):
                return subprocess.CompletedProcess(arguments, 128, "", "fatal: disk") if arguments[0] == command else real(folder, *arguments, **more)
            with self.subTest(command), mock.patch.object(family_sync, "_git", failing):
                for row in self.data["rows"]:
                    if row["to"] in rows:
                        self.assertEqual(self.family.judge(row), ("unreachable", f"git {command}: fatal: disk"))

    def test_rows_of_a_checkout_that_is_cut_short_are_read_from_a_copy(self):
        self.commit("Taker", {"words.txt": "words "[:5] + " ", "more.txt": "1"})
        work = self.root / "beside/Taker"
        private_desktop.run(["rm", "-rf", str(work)] if os.name != "nt" else ["cmd", "/c", "rmdir", "/s", "/q", str(work)], check=True, timeout=300)
        self.git(self.root, "clone", "-q", "--depth", "1", (self.root / "Taker.git").as_uri(), str(work))
        self.git(work, "remote", "set-url", "origin", "https://github.com/rizonesoft/Taker.git")
        self.assertEqual(self.odd(), [])
        self.assertEqual(self.family.repo("Taker").folder, self.root / "cache/Taker.git")

    def test_rows_of_a_remote_that_hangs_come_from_the_last_copy(self):
        self.said(beside=False)
        real = family_sync._git

        def hangs(folder, *arguments, **more):
            if arguments[0] == "ls-remote":
                raise family_sync.Unreachable("git ls-remote: TimeoutExpired")
            return real(folder, *arguments, **more)
        with mock.patch.object(family_sync, "_git", hangs):
            said = self.said(beside=False)
        self.assertEqual({word for _, word, _ in said}, {"unreachable"})
        self.assertIn("the last copy", said[0][2])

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
        self.assertEqual(self.odd(), [("deep/down", "gone")])  # art/set/1.svg is no art/1.svg: a row that is wrong is not hidden either

    def test_every_kind_of_art_is_missed_when_it_has_no_row(self):
        kinds = ("svg", "png", "ico", "cur", "ani", "jpg", "wav", "ttf")
        self.commit("Owner", {f"art/{kind}/new.{kind}": f"bytes of {kind}" for kind in kinds})
        self.commit("Taker", {f"{kind}/new.{kind}": f"bytes of {kind}" for kind in kinds})
        self.assertEqual(sorted(self.odd()), sorted((f"{kind}/new.{kind}", "no row") for kind in kinds))

    def test_a_website_that_nothing_compares_is_said_with_its_repository_and_what_to_write(self):
        self.data["members"][1]["site"] = "https://taker.example/"
        self.assertEqual(self.odd(), [("https://taker.example/", "no row")])
        row, _, more = self.family.status()[-1]
        self.assertEqual((row["kind"], row["consumer"]), ("live", "Taker"))
        for word in ("record if", "names if"):
            self.assertIn(word, more)

    def test_rows_that_are_missing_are_found_in_the_folders_that_a_repository_owns_too(self):
        self.data["owned"].append({"owner": "Taker", "path": "mine"})
        self.commit("Taker", {"mine/own.svg": "of the taker", "mine/taken.svg": "a", "mine/LOUD.PNG": "x"})
        self.assertEqual(sorted(self.odd()), [("mine/LOUD.PNG", "no row"), ("mine/taken.svg", "no row")])
        self.commit("Owner", {"art/BIG.SVG": "big"})
        self.commit("Taker", {"mine/LOUD.PNG": None, "mine/taken.svg": None, "mine/big.svg": "big"})
        self.assertEqual(sorted(self.odd()), [("art/BIG.SVG", "no row"), ("mine/big.svg", "no row")])  # both say it is theirs
        # One row says who took it from whom, and that settles both.
        self.data["rows"].append({"kind": "copy", "owner": "Taker", "from": "mine/big.svg", "consumer": "Owner", "to": "art/BIG.SVG"})
        self.assertEqual(self.odd(), [])

    def test_rows_that_give_a_file_on_do_not_say_where_it_came_from(self):
        self.commit("Taker", {"from/else/taken.svg": "a"})  # the owner's art/a.svg or the like, without a row
        before = self.odd()
        self.assertEqual(before, [("from/else/taken.svg", "no row")])
        self.data["rows"].append({"kind": "copy", "owner": "Taker", "from": "from/else/taken.svg", "consumer": "Third", "to": "here/taken.svg"})
        self.assertIn(before[0], self.odd())
        # Nor does a folder that goes back to the owner of this one, as long as it has only other files of it.
        self.commit("Taker", {"from/else/mine.svg": "of the taker"})
        self.commit("Owner", {"back/mine.svg": "of the taker"})
        self.data["rows"].append({"kind": "copy", "owner": "Taker", "from": "from/else", "consumer": "Owner", "to": "back", "part": True})
        self.assertIn(before[0], self.odd())
        # Nor does a copy of the same bytes that did go there: it settles that one place there and that one here.
        self.commit("Taker", {"from/else/mine.svg": "a"})
        self.commit("Owner", {"back/mine.svg": "a"})
        self.assertEqual([(path, word) for path, word in self.odd() if path.startswith("from")], [before[0]])
        self.commit("Taker", {"from/else/mine.svg": "of the taker"})
        self.commit("Owner", {"back/mine.svg": "of the taker"})
        # The one that has it from here is no source of it, under whichever name the same bytes stand here.
        self.data["owned"].append({"owner": "Third", "path": "here"})
        self.data["rows"].append({"kind": "copy", "owner": "Owner", "from": "art/a.svg", "consumer": "Taker", "to": "from/else/taken.svg"})
        self.assertNotIn(("from/else/taken.svg", "no row"), self.odd())

    def test_rows_that_nobody_could_look_for_are_said(self):
        self.said()
        self.family.repos["Taker"] = family_sync.Unreachable("Taker: nobody answered")
        self.assertIn(({"kind": "copy", "owner": "Taker", "from": "", "consumer": "Taker", "to": "every file"}, "unreachable"), [(row, word) for row, word, _ in self.family.status()])

    def test_rows_of_a_private_program_are_not_public(self):
        self.first = self.commit("Owner", {"tools/app_build.py": "build"}, days=20)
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
        for more, right in (({}, False), ({"names": ["a.py", "--names"]}, True), ({"names": ["a.py"], "turns": 500}, True), ({"names": ["a.py"], "turns": 5}, False), ({"names": ["a.py"], "turns": True}, False), ({"names": ["../a.py"]}, False),
                            ({"names": []}, False), ({"record": True}, True), ({"record": True, "turns": 500}, True), ({"record": False}, False), ({"record": "yes"}, False), ({"record": True, "names": ["a.py"]}, False), ({"names": "a.py"}, False), ({"names": [5]}, False), ({"from": "a.py", "args": ["{out}"], "names": ["a.py"]}, False), ({"from": "a.py", "args": ["{out}"]}, True), ({"from": "a.py"}, False), ({"args": ["{out}"]}, False), ({"from": "a.py", "args": ["out"]}, False)):
            data = {**DATA, "rows": [{"kind": "live", "owner": "Owner", "consumer": "Taker", "to": "https://taker.example/", **more}]}
            self.assertEqual(family_sync.check_rows(data) == [], right, more)
        for args in (None, "{out}", 5, [], [None], {}):  # refused by name, and never a crash
            with self.subTest(args):
                data["rows"] = [{"kind": "live", "owner": "Owner", "consumer": "Taker", "to": "https://taker.example/", "from": "a.py", "args": args}]
                self.assertIn("rows[0].args: must be a list of words", family_sync.check_rows(data))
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


YES = [sys.executable, "-c", ""]


class Repair(Case):
    """Each repository puts itself right, and only on its own main."""

    def setUp(self):
        super().setUp()
        self.far, self.near = self.root / "Taker.git", self.root / "near"
        self.git(self.root, "clone", "-q", str(self.far), str(self.near))

    def repair(self, **more):
        family = family_sync.Family(self.data, beside=None, cache=self.root / "cache", get=self.get, now=NOW, there=lambda url: 200,
                                    addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        self.done, self.left, self.unknown = family_sync.repair(family, "Taker", self.near, **{"proof": YES, **more})
        return self.done, self.left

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

    def test_repair_leaves_a_file_that_the_consumer_keeps_as_its_own(self):
        self.data["rows"][2]["but"] = ["x.png"]
        self.commit("Taker", {"some/x.png": "mine", "some/y.png": "old"})
        self.repair()
        self.assertEqual([self.shown("some/x.png"), self.shown("some/y.png")], ["mine", "y"])

    def test_repair_takes_the_sum_and_the_commit_of_a_picture_along(self):
        def words(one, two, commit):
            return (f"From Owner at <!-- family commit one.png two.png -->{commit}<!-- /family -->.\n\n| `one.png` | <!-- family sum one.png -->`{hashlib.sha256(one).hexdigest()}`<!-- /family --> |\n"
                    f"| `two.png` | <!-- family sum two.png -->`{hashlib.sha256(two).hexdigest()}`<!-- /family --> |\n")
        first = self.commit("Owner", {"art/one.png": "1", "art/two.png": "2"})
        self.data["rows"] += [{"kind": "copy", "owner": "Owner", "from": f"art/{name}.png", "consumer": "Taker", "to": f"identity/{name}.png"} for name in ("one", "two")]
        self.commit("Taker", {"identity/one.png": "1", "identity/two.png": "2", "identity/README.md": words(b"1", b"2", first)})
        # The taker's own test holds each picture to its sum and to the commit that is named, as Calculator's does.
        proof = [sys.executable, "-c", "import hashlib, pathlib as p, re, subprocess, sys; t = p.Path('identity/README.md').read_text()\n"
                 "commit = re.search('[0-9a-f]{40}', t)[0]\n"
                 "for n in ('one', 'two'):\n"
                 "    data = p.Path(f'identity/{n}.png').read_bytes()\n"
                 "    assert f'{n}.png -->`' + hashlib.sha256(data).hexdigest() + '`' in t\n"
                 "    assert subprocess.check_output(['git', '-C', sys.argv[1], 'show', f'{commit}:art/{n}.png']) == data", str(self.root / "Owner.git")]
        self.assertEqual(self.repair(proof=proof), ([], []))
        self.commit("Owner", {"else.txt": "x"})
        self.assertEqual(self.repair(proof=proof), ([], []))  # the pictures are the same, so the commit named is as right as before
        self.commit("Owner", {"art/one.png": "11", "art/two.png": "22"})
        new = self.git(self.root / "Owner.git", "rev-parse", "main").strip()
        done, left = self.repair(proof=proof)
        self.assertEqual((len(done), left, self.unknown), (1, [], []))  # both in one commit, so none of them ever says what is not so
        self.assertEqual(self.shown("identity/README.md").strip(), words(b"11", b"22", new).strip())
        self.assertEqual((self.shown("identity/one.png"), self.shown("identity/two.png")), ("11", "22"))
        self.assertEqual(self.repair(proof=proof), ([], []))
        self.commit("Owner", {"art/two.png": "222"})  # one alone: the other is the same in the new commit
        self.assertEqual((len(self.repair(proof=proof)[0]), self.left), (1, []))
        self.commit("Owner", {"art/one.png": "3", "art/two.png": "3"})
        no = [sys.executable, "-c", "raise SystemExit(1)"]
        with mock.patch.object(family_sync, "prove", wraps=family_sync.prove) as asked:
            self.assertEqual((self.repair(proof=no)[0], self.shown("identity/one.png"), self.shown("identity/two.png")), ([], "11", "222"))
        self.assertEqual((asked.call_count, len(self.left)), (1, 1))  # one build says no for both
        self.assertEqual(len(self.repair(proof=proof)[0]), 1)
        self.commit("Owner", {"art/one.png": "4", "art/two.png": "5"})  # the same bytes before, and two pictures now
        self.assertEqual((len(self.repair(proof=proof)[0]), self.left), (1, []))
        self.commit("Owner", {"art/one.png": "5", "art/two.png": "4"})
        self.assertEqual((len(self.repair(proof=proof)[0]), self.left), (1, []))
        # A commit that the text names for another reason stays.
        new, other = self.git(self.root / "Owner.git", "rev-parse", "main").strip(), self.git(self.far, "rev-parse", "main").strip()
        beside = f"\nThe icon came with {other} of this repository.\n"
        self.commit("Taker", {"identity/README.md": words(b"5", b"4", new) + beside}, onto=True)
        newer = self.commit("Owner", {"art/one.png": "6"})
        self.assertEqual((len(self.repair()[0]), self.left), (1, []))
        self.assertEqual(self.shown("identity/README.md").strip(), (words(b"6", b"4", newer) + beside).strip())
        # Where the files are from no commit that is named, the newer ones would be from none either: a person has to look.
        self.commit("Owner", {"art/one.png": "7", "art/two.png": "8"})
        for wrong in (first, other, "0" * 40):
            self.commit("Taker", {"identity/README.md": words(b"6", b"4", wrong)}, onto=True)
            self.assertEqual((self.repair()[0], len(self.left), self.shown("identity/one.png")), ([], 1, "6"))
            self.assertIn(f"identity/one.png, taken from Owner, with identity/two.png: identity/README.md names {wrong[:8]}, and that is not a commit of Owner", self.left[0])

    def test_repair_leaves_the_history_that_a_text_tells(self):
        """A README.md may name the same commit and the same sum for what was, in the very words of what is. Only a field, which no prose has by itself, is written."""
        one, two = (hashlib.sha256(data).hexdigest() for data in (b"1", b"2"))
        first = self.commit("Owner", {"art/one.png": "1"})
        prose = "Copied from `art/` of Owner at {}.\n\n| `one.png` | `{}` |\n"
        now = "Copied from `art/` of Owner at <!-- family commit one.png -->{}<!-- /family -->.\n\n| `one.png` | <!-- family sum one.png -->`{}`<!-- /family --> |\n"
        self.data["rows"].append({"kind": "copy", "owner": "Owner", "from": "art/one.png", "consumer": "Taker", "to": "identity/one.png"})
        past = "\n## History\n\nThe first drawing was approved at {0}.\nIts sum was `{1}`, read by hand.\n\n".format(first, one) + prose.format(first, one)
        for text in (now + past, past.strip() + "\n\n" + now):  # before and after what is so now
            self.commit("Taker", {"identity/one.png": "1", "identity/README.md": text.replace("{}", first, 1).replace("{}", one, 1)}, onto=True)
            newer = self.commit("Owner", {"art/one.png": "2"})
            self.assertEqual((len(self.repair()[0]), self.left), (1, []))
            self.assertEqual(self.shown("identity/README.md").strip(), text.replace("{}", newer, 1).replace("{}", two, 1).strip())
            self.commit("Owner", {"art/one.png": "1"})
            self.repair()
            first = self.git(self.root / "Owner.git", "rev-parse", "main").strip()
            past = past.replace(past.split("approved at ")[1][:40], first)
        # Where a field is there twice, is not whole or tells something else than what is here, and where the text names a value outside of
        # every field, nothing is written and a person is told: a text that only tells of the past is such a one, whatever its words are.
        newer = self.commit("Owner", {"art/one.png": "2"})
        self.repair()
        self.commit("Owner", {"art/one.png": "3"})
        outside = "names the sum or the commit of identity/one.png outside of a field"
        for text, why in ((now.format(newer, two) * 2, "has two fields for the commit of one.png"), (now.format(newer, one), f"gives {one[:8]} as the sum of identity/one.png"),
                          (now.format(newer, "none"), "has no single sum between"), (now.format(newer, f"{two}` `{one}"), "has no single sum between"),
                          (now.format(newer, two).replace("<!-- /family --> |", "|"), "field that is not whole"),
                          (now.format(newer, two).replace("<!-- /family -->.", "."), "has no single commit between"),
                          (now.format(newer, two).replace("sum one.png", "sum one.png two.png"), "tells one sum of two.png and of identity/one.png"),
                          (prose.format(newer, two), outside), (f"The drawing of `art/` at {newer}.\n", outside), (f"Release 1 had `{two}`.\n", outside)):
            with self.subTest(why=why, text=text):
                self.commit("Taker", {"identity/README.md": text}, onto=True)
                self.assertEqual((self.repair()[0], len(self.left), self.shown("identity/one.png"), self.shown("identity/README.md").strip()), ([], 1, "2", text.strip()))
                self.assertIn(why, self.left[0])
        # A person who read it says so in the text: then the picture is taken and the history stays, byte for byte.
        history = "<!-- family past one.png -->\n" + prose.format(newer, two)
        self.commit("Taker", {"identity/README.md": history}, onto=True)
        self.assertEqual((len(self.repair()[0]), self.left, self.shown("identity/one.png"), self.shown("identity/README.md").strip()), (1, [], "3", history.strip()))

    def test_repair_leaves_the_words_of_the_programs_where_they_tell_of_the_past(self):
        """The sentences and rows that Minesweeper, Calculator and Sudoku have for what is, under a heading for what was."""
        names = ("banner-dark.png", "banner-light.png", "social-preview.png")
        told = {"minesweeper": "The banners of the README, `banner-light.png` and `banner-dark.png` (2560 x 720), and `social-preview.png` (1280 x 640), which the owner sets by hand under Settings of the repository on GitHub, are copies of `identity/programs/minesweeper/` of Impossible Brand at `{}`; its `docs/program-banners.md` says how they are made.\n",
                "calculator": "The banners and `social-preview.png` are copied from `identity/programs/calculator/` of Impossible Brand at commit {}, under the same names.\n\n| Picture | SHA-256 |\n|---|---|\n" + "".join(f"| `identity/{name}` | `{{}}` |\n" for name in names),
                "sudoku": "The banners and the picture for links are copies too, from `identity/programs/sudoku/` of [Impossible Brand](https://github.com/rizonesoft/ImpossibleBrand) at commit `{}`; its `docs/program-banners.md` says how they are made.\n\n| File | SHA-256 |\n|---|---|\n" + "".join(f"| `{name}` | `{{}}` |\n" for name in names)}
        field = "Now at <!-- family commit " + " ".join(names) + " -->`{}`<!-- /family -->.\n" + "".join(f"{name}: <!-- family sum {name} -->`{{}}`<!-- /family -->\n" for name in names)
        for program, text in told.items():
            with self.subTest(program=program):
                made = {f"identity/programs/{program}/{name}": f"{program} {name}" for name in names}
                first = self.commit("Owner", made)
                sums = [hashlib.sha256(data.encode()).hexdigest() for data in made.values()]
                self.data["rows"] = [{"kind": "copy", "owner": "Owner", "from": path, "consumer": "Taker", "to": "identity/" + path.rpartition("/")[2]} for path in made]
                was = "## History\n\n" + text.format(first, *sums)
                self.commit("Taker", {**{"identity/" + path.rpartition("/")[2]: data for path, data in made.items()}, "identity/README.md": was + "\n" + field.format(first, *sums)}, onto=True)
                newer = self.commit("Owner", {path: data + " again" for path, data in made.items()})
                self.assertEqual((len(self.repair()[0]), self.left), (1, []))
                now = field.format(newer, *(hashlib.sha256((data + " again").encode()).hexdigest() for data in made.values()))
                self.assertEqual(self.shown("identity/README.md").strip(), (was + "\n" + now).strip())

    def test_repair_takes_the_commit_along_where_no_sum_is_told(self):
        text = "The banners are copies of `art/banners/` of Owner at <!-- family commit a.png b.png -->`{}`<!-- /family -->.\n\nThe icon is from `art/icons/one.png`, always the newest.\n"
        first = self.commit("Owner", {"art/banners/a.png": "a", "art/banners/b.png": "b", "art/icons/one.png": "1"})
        self.data["rows"] += [{"kind": "copy", "owner": "Owner", "from": f"art/{name}.png", "consumer": "Taker", "to": f"identity/{Path(name).name}.png"} for name in ("banners/a", "banners/b", "icons/one")]
        self.commit("Taker", {"identity/a.png": "a", "identity/b.png": "b", "identity/one.png": "1", "identity/README.md": text.format(first)})
        self.commit("Owner", {"art/icons/one.png": "2"})
        self.assertEqual((len(self.repair()[0]), self.left), (1, []))  # the icon alone says nothing of a commit
        self.assertEqual((self.shown("identity/one.png"), self.shown("identity/README.md").strip()), ("2", text.format(first).strip()))
        newer = self.commit("Owner", {"art/banners/a.png": "aa", "art/banners/b.png": "bb"})
        self.assertEqual((len(self.repair()[0]), self.left), (1, []))  # both in one commit
        self.assertEqual((self.shown("identity/a.png"), self.shown("identity/b.png"), self.shown("identity/README.md").strip()), ("aa", "bb", text.format(newer).strip()))

    def test_repair_of_pictures_that_go_together_makes_none_of_them_older(self):
        sums = "".join(f"<!-- family sum {name}.png -->`{hashlib.sha256(name.encode()).hexdigest()}`<!-- /family -->\n" for name in ("one", "two"))
        self.commit("Owner", {"art/one.png": "one", "art/two.png": "two"})
        self.data["rows"] += [{"kind": "copy", "owner": "Owner", "from": f"art/{name}.png", "consumer": "Taker", "to": f"identity/{name}.png"} for name in ("one", "two")]
        self.commit("Taker", {"identity/one.png": "one", "identity/two.png": "two", "identity/README.md": sums})
        self.commit("Owner", {"art/one.png": "newer"})
        real = family_sync.prove

        def prove(*arguments):  # while the first picture is proved, somebody writes a still newer second one
            real(*arguments)
            self.commit("Taker", {"identity/two.png": "newest", "identity/README.md": sums.replace(hashlib.sha256(b"two").hexdigest(), hashlib.sha256(b"newest").hexdigest())})
        with mock.patch.object(family_sync, "prove", prove):
            self.assertEqual(self.repair()[0], [])
        self.assertIn("it changed meanwhile", " ".join(self.unknown))
        self.assertEqual((self.shown("identity/one.png"), self.shown("identity/two.png")), ("one", "newest"))

    def test_repair_reads_the_taker_before_the_owner(self):
        self.commit("Owner", {"art/a.svg": "newer"})
        real, seen = family_sync.Repo, []

        def repo(name, *arguments, **more):
            """Whoever is read second is read after another run has brought the newest picture here."""
            seen.append(name)
            if len(seen) == 2:
                self.commit("Owner", {"art/a.svg": "newest"})
                self.commit("Taker", {"pictures/a.svg": "newest"})
            return real(name, *arguments, **more)
        with mock.patch.object(family_sync, "Repo", repo):
            self.repair()
        self.assertEqual((seen[0], self.shown("pictures/a.svg")), ("Taker", "newest"))

    def test_repair_takes_nothing_from_an_old_copy_of_the_owner(self):
        self.repair()
        self.commit("Taker", {"pictures/a.svg": "newest"})
        (self.root / "Owner.git").rename(self.root / "Away.git")
        self.assertEqual(self.repair(), ([], []))
        self.assertIn("pictures/a.svg", " ".join(self.unknown))
        self.assertEqual(self.shown("pictures/a.svg"), "newest")

    def test_repair_goes_on_after_a_text_that_nobody_can_read(self):
        self.commit("Owner", {"art/a.svg": "newer", "art/one.png": "one"})
        self.data["rows"].insert(0, {"kind": "copy", "owner": "Owner", "from": "art/one.png", "consumer": "Taker", "to": "identity/one.png"})
        self.git(self.near, "pull", "-q", "origin", "main")
        (self.near / "identity").mkdir()
        (self.near / "identity/README.md").write_bytes(b"\xff\xfe")
        (self.near / "identity/one.png").write_bytes(b"old")
        self.git(self.near, "add", "-A")
        self.git(self.near, "commit", "-qm", "another encoding")
        self.git(self.near, "push", "-q", "origin", "HEAD:main")
        done, left = self.repair()
        self.assertEqual((len(done), len(left), self.shown("pictures/a.svg")), (1, 1, "newer"))

    def test_repair_goes_on_after_a_file_that_cannot_be_written(self):
        self.commit("Owner", {"art/a.svg": "newer", "art/set/1.svg": "newer"})
        real = program_pages._replace

        def replace(path, data):
            if Path(path).name == "a.svg":
                raise PermissionError("another program has it open")
            real(path, data)
        with mock.patch.object(program_pages, "_replace", replace):
            done, left = self.repair()
        self.assertEqual((len(done), len(left), self.shown("set/1.svg")), (1, 1, "newer"))
        self.assertIn("another program has it open", left[0])

    def test_repair_as_a_command_says_what_it_did(self):
        import program_repair
        for unknown, operational, code in (([], [], 0), (["b"], [], 1), ([], ["proof failed"], 1)):
            family_obj = family_sync.Family(self.data, beside=None, cache=self.root / "cache")
            family_obj.operational = operational
            def fake_repair(fam, *_a, **_kw):
                fam.operational = list(operational)
                return (["a"], ["c"], unknown)
            with mock.patch.object(sys, "argv", ["family_sync.py", "repair", str(self.near), "--repository", "rizonesoft/Taker"]), \
                 mock.patch.object(family_sync, "Family", return_value=family_obj), \
                 mock.patch.object(family_sync, "repair", fake_repair), \
                 mock.patch.object(program_repair, "tell") as tell, contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(family_sync.main(), code)
            self.assertIn("put right: a\n", out.getvalue())
            if operational:
                self.assertIn("::error::proof failed\n", out.getvalue())
                tell.assert_not_called()
            else:
                self.assertEqual((tell.call_args.args, tell.call_args.kwargs["sure"]), (("rizonesoft/Taker", ["c"]), False))
            self.assertIn("::warning::c\n", out.getvalue())

    @unittest.skipIf(os.name == "nt", "a link needs a right on Windows")
    def test_repair_leaves_a_text_that_is_a_link(self):
        self.commit("Owner", {"art/one.png": "one"})
        self.data["rows"].append({"kind": "copy", "owner": "Owner", "from": "art/one.png", "consumer": "Taker", "to": "identity/one.png"})
        text = f"`one.png` `{hashlib.sha256(b'one').hexdigest()}`\n"
        self.commit("Taker", {"identity/one.png": "one", "shared.md": text})
        self.git(self.near, "pull", "-q", "origin", "main")
        (self.near / "identity/README.md").symlink_to("../shared.md")
        self.git(self.near, "add", "-A")
        self.git(self.near, "commit", "-qm", "a link")
        self.git(self.near, "push", "-q", "origin", "HEAD:main")
        self.commit("Owner", {"art/one.png": "newer"})
        self.assertEqual(len(self.repair()[0]), 1)
        self.assertEqual((self.shown("shared.md").strip(), self.shown("identity/README.md").strip()), (text.strip(), "../shared.md"))

    def test_a_pin_is_held_against_the_workflow_that_proves_its_owner(self):
        row = next(r for r in self.data["rows"] if r["kind"] == "pin")
        asked = []
        family = family_sync.Family(self.data, beside=None, cache=self.root / "cache", now=NOW, there=lambda url: 200,
                                    get=lambda url, token=None: asked.append(url.split("/workflows/")[1].partition("/")[0]) or self.get(url),
                                    addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        for more in {}, {"proof": "tests.yml"}, {}:
            family.pin({**row, **more})
        self.assertEqual(asked, ["build.yml", "tests.yml"])  # and what one workflow said is not asked twice
        for proof in ("tests.yml/../../x.yml", "", 5, None):
            self.assertIn("proof", family_sync.check_rows({**self.data, "rows": [{**row, "proof": proof}]})[0])

    def test_the_command_itself_repairs_and_tells(self):
        """As program-repair.yml calls it."""
        family = mock.Mock(partly=["the live page was not read"], operational=[])
        words = ["family_sync.py", "repair", str(self.near), "--repository", "rizonesoft/Taker", "--proof", *YES]
        for done, unknown, partly, sure in (([], [], [], True), (["a"], [], [], False), ([], [], ["the live page was not read"], False), ([], ["Owner did not answer"], [], False)):
            family.partly = partly
            family.operational = []
            with self.subTest(done=done, unknown=unknown, partly=partly), mock.patch.object(sys, "argv", words), mock.patch.object(family_sync, "Family", return_value=family), \
                    mock.patch.object(family_sync, "repair", return_value=(done, ["b"], unknown)) as did, mock.patch("program_repair.tell") as tell, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(family_sync.main(), int(bool(unknown)))
                self.assertIs(did.call_args.args[0], family)
                self.assertEqual((tell.call_args.args, tell.call_args.kwargs["sure"]), (("rizonesoft/Taker", ["b"]), sure))
        family.partly = []
        family.operational = ["proof failed"]
        with self.subTest(operational=True), mock.patch.object(sys, "argv", words), mock.patch.object(family_sync, "Family", return_value=family), \
                mock.patch.object(family_sync, "repair", return_value=(["a"], ["b"], [])), mock.patch("program_repair.tell") as tell, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(family_sync.main(), 1)
            tell.assert_not_called()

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

    def test_repair_moves_sdk_pin_and_tiers_json_atomically(self):
        tiers_v1 = {"tiers": [{"tier": 0, "functions": {"alpha": {}}, "resolved": {"beta": {}}}]}
        tiers_v2 = {"tiers": [
            {"tier": 0, "functions": {"alpha": {}, "gamma": {}}, "resolved": {"beta": {}}},
            {"tier": 1, "functions": {"delta": {}}},
        ]}
        self.data["members"][0]["name"] = "ImpossibleSDK"
        pin_row = next(r for r in self.data["rows"] if r["kind"] == "pin")
        pin_row["owner"] = "ImpossibleSDK"
        pin_row["to"] = "sdk.json"
        for r in self.data["rows"]:
            if r["owner"] == "Owner":
                r["owner"] = "ImpossibleSDK"
        first_sdk = self.commit("Owner", {"abi/tiers.json": json.dumps(tiers_v1)}, days=20)
        old_tiers = {"commit": first_sdk, "libraries": [["alpha", "beta"]]}
        self.commit("Taker", {
            "sdk.json": json.dumps({"commit": first_sdk}),
            "tests/test_sdk_facts.py": "# marker\n",
            "tests/sdk_tiers.json": json.dumps(old_tiers, indent=2) + "\n",
        }, days=20)
        second_sdk = self.commit("Owner", {"abi/tiers.json": json.dumps(tiers_v2)}, days=9)
        self.green = second_sdk
        addresses = {"ImpossibleSDK": str(self.root / "Owner.git"), "Taker": str(self.root / "Taker.git")}

        def run_repair(proof):
            fam = family_sync.Family(self.data, beside=None, cache=self.root / "cache", get=self.get, now=NOW, there=lambda url: 200, addresses=addresses)
            done, left, unknown = family_sync.repair(fam, "Taker", self.near, pins=True, proof=proof)
            return fam, done, left, unknown

        # Failed proof rolls back both files and records an operational failure.
        no = [sys.executable, "-c", "print('FAIL: tiers mismatch'); raise SystemExit(1)"]
        fam, done, left, unknown = run_repair(no)
        self.assertEqual((done, unknown), ([], []))
        self.assertEqual(len(left), 1)
        self.assertEqual(len(fam.operational), 1)
        self.assertEqual(json.loads(self.shown("sdk.json"))["commit"], first_sdk)
        self.assertEqual(json.loads(self.shown("tests/sdk_tiers.json")), old_tiers)
        # Happy path updates sdk.json and tests/sdk_tiers.json in a single commit.
        commits_before = int(self.git(self.far, "rev-list", "--count", "main"))
        proof = [
            sys.executable, "-c",
            "import json, pathlib; p = json.loads(pathlib.Path('sdk.json').read_text()); "
            "t = json.loads(pathlib.Path('tests/sdk_tiers.json').read_text()); "
            "raise SystemExit(not (p['commit'] == t['commit'] and t['libraries'] == [['alpha', 'beta', 'gamma'], ['delta']]))",
        ]
        fam, done, left, unknown = run_repair(proof)
        self.assertEqual((len(done), left, unknown, fam.operational), (1, [], [], []))
        self.assertEqual(int(self.git(self.far, "rev-list", "--count", "main")), commits_before + 1)
        self.assertEqual(json.loads(self.shown("sdk.json"))["commit"], second_sdk)
        self.assertEqual(json.loads(self.shown("tests/sdk_tiers.json")), {
            "commit": second_sdk,
            "libraries": [["alpha", "beta", "gamma"], ["delta"]],
        })
        # Second run is a clean no-op with 0 new commits.
        fam, done, left, unknown = run_repair(proof)
        self.assertEqual((done, left, unknown, fam.operational), ([], [], [], []))
        self.assertEqual(int(self.git(self.far, "rev-list", "--count", "main")), commits_before + 1)
        # Verify CLI exits 1 on operational failure when main() sees family.operational.
        fam_mock = mock.Mock(partly=[], operational=["tiers update failed"])
        words = ["family_sync.py", "repair", str(self.near), "--repository", "rizonesoft/Taker", "--pins", "--proof", *YES]
        with mock.patch.object(sys, "argv", words), mock.patch.object(family_sync, "Family", return_value=fam_mock), \
                mock.patch.object(family_sync, "repair", return_value=([], ["tiers update failed"], [])), \
                mock.patch("program_repair.tell") as tell, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(family_sync.main(), 1)
            tell.assert_not_called()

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
        done, left = self.repair(pins=True, proof=YES)
        self.assertEqual(done, [])
        self.assertIn("behind, and it moves only with a review", left[0])
        self.commit("Owner", {"art/a.svg": "newest"}, days=9)
        next(r for r in self.data["rows"] if r["to"] == "pictures/a.svg")["review"] = True  # such as a folder that the taker has to put together itself
        self.assertEqual(family_sync.check_rows(self.data), [])
        done, left = self.repair()
        self.assertEqual((done, self.shown("pictures/a.svg")), ([], "newer"))
        self.assertIn("behind, and it moves only with a review", left[0])

    def test_repair_leaves_uncommitted_files_alone(self):
        self.commit("Owner", {"art/a.svg": "newer"})
        (self.near / "words.txt").write_text("a session writes here", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "not committed"):
            self.repair()
        self.assertEqual((self.near / "words.txt").read_text(encoding="utf-8"), "a session writes here")
        self.assertEqual(self.shown("pictures/a.svg"), "a")

    def test_repair_leaves_a_new_file_of_a_session_alone(self):
        self.commit("Owner", {"art/set/2.svg": "newer"})
        (self.near / "set/mine.svg").write_text("not committed yet", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "not committed"):
            self.repair()
        self.assertEqual((self.near / "set/mine.svg").read_text(encoding="utf-8"), "not committed yet")
        (self.near / ".git/info/exclude").write_text("mine.svg\nnew.svg\n", encoding="utf-8")  # git does not speak of these
        self.commit("Owner", {"art/set/new.svg": "of the owner"})
        (self.near / "set/new.svg").write_text("of the session", encoding="utf-8")
        self.assertIn("set/new.svg is there and not committed", self.repair()[1][0])
        (self.near / "set/new.svg").unlink()
        self.assertEqual(len(self.repair()[0]), 1)
        self.assertEqual((self.near / "set/mine.svg").read_text(encoding="utf-8"), "not committed yet")

    def test_repair_without_a_proof_changes_nothing(self):
        self.commit("Owner", {"art/a.svg": "newer"}, days=9)
        for pins, to in ((False, "pictures/a.svg"), (True, "pin.json")):
            done, left = self.repair(proof=None, pins=pins)
            self.assertEqual((done, len(left)), ([], 1))
            self.assertRegex(left[0], f"{to}, taken from Owner: behind, and there is no proof")
        self.assertEqual(self.shown("pictures/a.svg"), "a")

    def test_repair_takes_nothing_from_an_answer_that_is_none(self):
        self.commit("Owner", {"art/set/2.svg": "newer"})
        for files in (lambda repo, path=None: {}, mock.Mock(side_effect=family_sync.Unreachable("git ls-tree: fatal: disk"))):
            with mock.patch.object(family_sync.Repo, "files", files):
                self.assertEqual(self.repair(), ([], []))
            self.assertIn("set, taken from Owner", self.unknown[0])  # so the issue stays open
        self.assertEqual(self.shown("set/1.svg"), "1")

    def test_repair_never_puts_back_what_a_faster_run_wrote(self):
        second = self.commit("Owner", {"new.txt": "1"}, days=9)
        third = self.commit("Owner", {"new.txt": "2"}, days=8)
        self.green = second
        real = family_sync.prove

        def prove(*arguments):
            real(*arguments)
            self.commit("Taker", {"pin.json": json.dumps({"commit": third})})
        with mock.patch.object(family_sync, "prove", prove):
            self.assertEqual(self.repair(pins=True), ([], []))
        self.assertIn("it changed meanwhile", self.unknown[0])
        self.assertIn(third, self.shown("pin.json"))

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

    @unittest.skipIf(sys.platform == "win32", "a link needs a right there")
    def test_repair_makes_no_folder_behind_a_link(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.near / "set/deep").symlink_to(outside)
        self.git(self.near, "add", "-A")
        self.git(self.near, "commit", "-qm", "a link inside")
        self.git(self.near, "push", "-q", "origin", "HEAD:main")
        self.commit("Owner", {"art/set/deep/new/3.svg": "3"})
        self.assertIn("leads out of the checkout", self.repair()[1][0])
        self.assertEqual(list(outside.iterdir()), [])


class Docs(Case):
    """What is published and what is written: each planted stale fact is named."""
    GUIDE = ('<!-- page: group="Guide" order=1 sources=tools/run.py,data,data/set.json reviewed=2026-12-20 -->\n# A guide\n\nWhat it says.\n\n'
             "See `tools/run.py`. This is Sample 1.2.3, made with Python 3.13.\n\n```sh\npython3 tools/run.py --fast\n```\n")

    def setUp(self):
        super().setUp()
        self.data["rows"], self.data["owned"] = [{"kind": "docs", "owner": "Taker", "consumer": "Taker", "to": "docs/guide"}], []
        self.commit("Taker", {"tools/run.py": 'parser.add_argument("--fast")\n', "data/one.txt": "1", "data/set.json": '{"window": {"size": 5}}', "app.json": '{"label": "Sample", "version": "1.2.3"}'}, days=5)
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
        self.commit("Taker", {"docs/guide/a.md": self.GUIDE.replace("reviewed=2026-12-20", 'reviewed="2026-12-21"')}, days=1)
        self.assertEqual(self.one(), ("in step", ""))
        self.commit("Taker", {"data/one.txt": "3"}, days=0)
        self.assertEqual(self.one(), ("behind", "data changed after docs/guide/a.md"))  # a day in quotation marks is a day
        real = family_sync._git
        for command in ("log", "diff", "show"):
            with self.subTest(command), mock.patch.object(family_sync, "_git", lambda folder, *a, **more: subprocess.CompletedProcess(a, 128, "", "fatal: no object") if a[0] == command else real(folder, *a, **more)):
                self.assertEqual(self.family.judge(self.data["rows"][0]), ("unreachable", f"git {command}: fatal: no object"))

    def test_docs_that_say_what_is_not_so_are_named(self):
        for old, new, says in (
            ("sources=tools/run.py,data,data/set.json ", "", "docs/guide/a.md names no sources"), (self.GUIDE.split("\n")[0], "", "docs/guide/a.md names no sources"),
            ("sources=tools/run.py,data", "sources=tools/gone.py,data", "docs/guide/a.md names tools/gone.py, which is not there"),
            ("sources=tools/run.py,data", "sources=../secret,data", "docs/guide/a.md names ../secret, which is not there"),
            ("--fast", "--fast2", "tools/run.py has no --fast2"), ("made with", "`size = 8`, made with", "says size = 8, and data/set.json says 5"), ("--fast", "--slow", "docs/guide/a.md tools/run.py has no --slow"), ("python3 tools/run.py", "python3 tools/ran.py", "docs/guide/a.md no such command: tools/ran.py"),
            ("See `tools/run.py`", "See `docs/gone.md`", "docs/guide/a.md names docs/gone.md, which is not there"), ("Sample 1.2.3", "Sample 1.2.4", "docs/guide/a.md says Sample 1.2.4, and app.json says 1.2.3"),
            ("reviewed=2026-12-20", "reviewed=2027-12-20", "docs/guide/a.md was reviewed in the future"), ("reviewed=2026-12-20", "reviewed=2026-12-24", "docs/guide/a.md was reviewed in the future"), ("reviewed=2026-12-20", "reviewed=soon", "docs/guide/a.md does not say when it was reviewed"),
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

    def test_docs_website_of_any_size_is_looked_at_whole(self):
        many = SITE + "for n in range(300):\n    (out / f'{n:03}.html').write_text(str(n), newline='\\n')\n"
        self.commit("Taker", {"tools/site.py": many})
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "from": "tools/site.py", "args": ["{out}"], "consumer": "Taker", "to": "https://taker.example/"}]
        old = []

        def get(url, token=None):
            name = url.removeprefix("https://taker.example/").partition("?")[0]
            if name.startswith("nothing-is-here"):
                return 404, b"nothing"
            return 200, b"old" if name in old else b'<p>words</p><a href="https://else.example/a#b">x</a>' if not name else str(int(name[:3])).encode()

        def look():
            return self.one(get=get, there=lambda url: 200)
        self.assertEqual(look(), ("in step", ""))
        for name in ("000.html", "150.html", "299.html"):  # wherever the difference is, the first look finds it
            old[:] = [name]
            self.assertEqual(look(), ("changed", f"1 of 302 files: https://taker.example/{name}: is not what the program says (200)"))

    def test_docs_website_that_is_large_is_read_in_turns_and_says_so(self):
        every = [f"{n:03}.svg" for n in range(300)] + ["index.html", "404.html"]
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "consumer": "Taker", "to": "https://taker.example/", "names": ["tools/names.py"], "turns": 52}]
        self.assertEqual(family_sync.check_rows(self.data), [])
        wrong = set()
        head = self.commit("Taker", {"tools/names.py": f"import json\nprint(json.dumps({every!r}))\n"}, days=0)
        first = f'<a href="https://github.com/rizonesoft/Taker/commit/{head}">x</a><a href="299.svg">y</a>'.encode()
        data = {name: name.encode() for name in every} | {"index.html": first}
        site = json.dumps({"commit": head, "files": {name: hashlib.sha256(b).hexdigest() for name, b in data.items()}}).encode()
        asked = []

        def get(url, token=None):
            name = url.removeprefix("https://taker.example/").partition("?")[0] or "index.html"
            asked.append(name)
            return (200, site) if name == "site.json" else (404, data["404.html"]) if name.startswith("nothing") else (200, b"old" if name in wrong else data[name])
        seen = set()
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            for day in range(7):  # 302 files, 50 of them a day
                asked.clear()
                with mock.patch.object(family_sync.Family, "_turn", lambda family, files, most, day=day, turn=family_sync.Family._turn: (setattr(family, "now", family.now + datetime.timedelta(days=day)), turn(family, files, most))[1]):
                    word, said = self.one(get=get, there=lambda url: 200)
                self.assertEqual(word, "in part")  # what was read fits, and that is no pass
                self.assertRegex(said, r"^4\d of 302 files were read this time$|^50 of 302 files were read this time$|^4[4-6] of 302 files were read this time$")
                self.assertLessEqual(len(asked), 55)
                seen |= set(asked)
        self.assertLessEqual(set(every) - {"404.html"}, seen)
        asked.clear()
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}):  # not from the computer of a person
            self.assertEqual(self.one(get=get, there=lambda url: 200), ("in part", "2 of 302 files were read this time"))
        self.assertLessEqual(len(asked), 4)
        with mock.patch.object(family_sync, "Family", lambda *_: self.family), mock.patch.object(family_sync, "load", lambda: self.data), \
                mock.patch.object(sys, "argv", ["family_sync.py", "check"]), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(family_sync.main(), 1)
        for name in ("000.svg", "150.svg", "299.svg"):  # the first, the middle and the last one: each is found on its day, and on no other day is the site in step
            wrong.clear()
            wrong.add(name)
            words = []
            with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
                for day in range(7):
                    with mock.patch.object(family_sync.Family, "_turn", lambda family, files, most, day=day, turn=family_sync.Family._turn: (setattr(family, "now", family.now + datetime.timedelta(days=day)), turn(family, files, most))[1]):
                        words.append(self.one(get=get, there=lambda url: 200)[0])
            self.assertEqual(sorted(words), ["changed"] + ["in part"] * 6, name)

        def whole(name="taker"):
            """The command that reads all of it at once, from the computer of a person too."""
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}), mock.patch.object(family_sync, "Family", lambda *_: self.family), mock.patch.object(family_sync, "load", lambda: self.data), \
                    mock.patch.object(sys, "argv", ["family_sync.py", "site", name]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                return family_sync.main(), out.getvalue().strip()
        wrong.clear()
        asked.clear()
        self.one(get=get, there=lambda url: 200)
        self.assertEqual(whole(), (0, "in step: https://taker.example/: all 302 files were read"))
        self.assertLessEqual(set(every) - {"404.html"}, set(asked))
        wrong.update(f"{n:03}.svg" for n in range(0, 300, 50))  # each of them is named, where the daily line has three
        code, text = whole()
        self.assertEqual((code, [name for name in every if name in text]), (1, sorted(wrong)))
        self.assertIn("6 of 302 files", text)
        # Where the website stops to answer, the rest is not asked for, and what was not read is not said to be.
        real, silent = get, []

        def tired(url, token=None):
            if url.endswith(".svg") or ".svg?" in url:
                silent.append(url)
                return 0, b""
            return real(url)
        self.one(get=tired, there=lambda url: 200)
        code, text = whole()
        self.assertEqual((code, "all 302" in text, "not asked for, because" in text), (1, False, False), text[:300])
        self.assertRegex(text, r"nobody answered for 30[0-2] of 302 files: .*; the other 2\d\d were not asked for; [0-2] of 302 files were read$")
        self.assertLess(len(silent), 100)
        with self.assertRaises(SystemExit):
            whole("Nobody")

    def test_docs_website_that_says_nothing_is_not_asked_for_every_file(self):
        asked = []
        old, unknown = program_pages.published({f"{n}.html": "x" for n in range(500)}, "https://taker.example/", lambda url, token=None: asked.append(url) or (0, b""))
        self.assertEqual((old, len(unknown)), ([], 500))
        self.assertLess(len(asked), 60)

    def test_docs_website_says_every_kind_of_fault_at_once(self):
        site = SITE.replace('b">x</a>', 'b">x</a><a href="gone.html#a">y</a><a href="404">z</a><a href="/">home</a><a href="https://mute.example/">m</a>')
        self.commit("Taker", {"tools/site.py": site})
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "from": "tools/site.py", "args": ["{out}"], "consumer": "Taker", "to": "https://taker.example/"}]
        word, said = self.one(get=lambda url, token=None: (404, b"nothing") if "nothing-is-here" in url else (200, b"old"),
                              there=lambda url: {"https://else.example/a": 404, "https://mute.example/": 0}.get(url, 200))
        self.assertEqual(word, "changed")
        self.assertEqual(said, "1 of 2 files: https://taker.example/index.html: is not what the program says (200); links that lead nowhere: https://else.example/a, "
                               "https://taker.example/gone.html; no answer from https://mute.example/")

    def test_repair_mixed_live_partial_and_unreachable_preserve_open_issue(self):
        import program_repair
        # Case 1: rotating partial live scan finds drift in a sampled non-HTML SVG (HTML matches); repair() records left and rotation partly so main() passes sure=False.
        every = [f"{n:03}.svg" for n in range(60)] + ["index.html", "404.html"]
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "consumer": "Taker", "to": "https://taker.example/", "names": ["tools/names.py"], "turns": 10}]
        head = self.commit("Taker", {"tools/names.py": f"import json\nprint(json.dumps({every!r}))\n"}, days=0)
        first = f'<a href="https://github.com/rizonesoft/Taker/commit/{head}">x</a><a href="000.svg">y</a>'.encode()
        data = {name: name.encode() for name in every} | {"index.html": first}
        manifest = json.dumps({"commit": head, "files": {name: hashlib.sha256(b).hexdigest() for name, b in data.items()}}).encode()
        clean_taker = self.root / "taker-clean-partial"
        self.git(self.root, "clone", "-q", str(self.root / "Taker.git"), str(clean_taker))
        days = -(-len(every) // (10 - 2))
        sampled_svg = sorted(every)[datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc).toordinal() % days]
        self.assertTrue(sampled_svg.endswith(".svg"), sampled_svg)

        def get_partial(url, token=None):
            name = url.removeprefix("https://taker.example/").partition("?")[0] or "index.html"
            if name == "site.json":
                return 200, manifest
            if name.startswith("nothing"):
                return 404, data["404.html"]
            if name == sampled_svg:
                return 200, data[name] + b"stale"
            return 200, data[name]

        def make_part_family(cache_name):
            return family_sync.Family(self.data, beside=None, cache=self.root / cache_name, get=get_partial, there=lambda url: 200,
                                      now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                      addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})

        bot_issues = [{"number": 11, "title": family_sync.TITLE, "body": "A machine cannot put this right:\n\n    existing\n", "author": {"login": "github-actions[bot]"}}]
        gh_calls = []

        def fake_gh(command, **more):
            gh_calls.append(command[2])
            return mock.Mock(stdout=json.dumps(bot_issues))

        real_tell = program_repair.tell
        words = ["family_sync.py", "repair", str(clean_taker), "--repository", "rizonesoft/Taker"]
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            fam_direct = make_part_family("cache-part-direct")
            done, left, unknown = family_sync.repair(fam_direct, "Taker", clean_taker)
            self.assertEqual((done, unknown), ([], []))
            self.assertEqual(len(left), 1)
            self.assertTrue(any("files were read this time" in p for p in fam_direct.partly), fam_direct.partly)
            self.assertFalse(any("changed html" in p for p in fam_direct.partly), fam_direct.partly)
            fam_cli = make_part_family("cache-part-cli")
            with mock.patch.object(sys, "argv", words), \
                    mock.patch.object(family_sync, "load", return_value=self.data), \
                    mock.patch.object(family_sync, "Family", return_value=fam_cli), \
                    mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=fake_gh, **kw)), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(family_sync.main(), 0)
        self.assertEqual(gh_calls, ["list"])
        self.assertEqual(bot_issues[0]["body"], "A machine cannot put this right:\n\n    existing\n")

        # Case 2: live scan finds drift AND an unanswered link; repair() records both left and unknown so main() exits 1 and leaves the issue intact.
        site = SITE.replace('b">x</a>', 'b">x</a><a href="https://mute.example/">m</a>')
        self.commit("Taker", {"tools/site.py": site})
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "from": "tools/site.py", "args": ["{out}"], "consumer": "Taker", "to": "https://taker.example/"}]
        self.git(clean_taker, "pull", "-q", "origin", "main")
        fam_unreach = family_sync.Family(self.data, beside=None, cache=self.root / "cache-unreach",
                                         get=lambda url, token=None: (404, b"nothing") if "nothing-is-here" in url else (200, b"old"),
                                         there=lambda url: 0 if "mute.example" in url else 200,
                                         now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                         addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        gh_calls.clear()
        with mock.patch.object(sys, "argv", words), \
                mock.patch.object(family_sync, "load", return_value=self.data), \
                mock.patch.object(family_sync, "Family", return_value=fam_unreach), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=fake_gh, **kw)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(family_sync.main(), 1)
        self.assertEqual(gh_calls, ["list"])
        self.assertEqual(bot_issues[0]["body"], "A machine cannot put this right:\n\n    existing\n")

        # Case 3: early return in live() (HTTP 200 error page with no commit link) marks scan incomplete so open issue is not overwritten.
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "consumer": "Taker", "to": "https://taker.example/", "names": ["tools/names.py"]}]
        fam_early = family_sync.Family(self.data, beside=None, cache=self.root / "cache-early",
                                       get=lambda url, token=None: (200, b"<html>error</html>"),
                                       there=lambda url: 200,
                                       now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                       addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        gh_calls.clear()
        with mock.patch.object(sys, "argv", words), \
                mock.patch.object(family_sync, "load", return_value=self.data), \
                mock.patch.object(family_sync, "Family", return_value=fam_early), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=fake_gh, **kw)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(family_sync.main(), 0)
        self.assertEqual(gh_calls, ["list"])
        self.assertEqual(bot_issues[0]["body"], "A machine cannot put this right:\n\n    existing\n")

        # Case 4: changed secondary HTML file in digest mode skips link inspection, so Judgment marks scan incomplete and keeps open issue intact.
        two_pages = ["index.html", "other.html", "404.html"]
        head4 = self.commit("Taker", {"tools/names.py": f"import json\nprint(json.dumps({two_pages!r}))\n"}, days=0)
        idx4 = f'<a href="https://github.com/rizonesoft/Taker/commit/{head4}">x</a><a href="other.html">o</a>'.encode()
        oth4 = b'<a href="https://limit.example/">l</a>'
        data4 = {"index.html": idx4, "other.html": oth4, "404.html": b"missing"}
        manifest4 = json.dumps({"commit": head4, "files": {k: hashlib.sha256(v).hexdigest() for k, v in data4.items()}}).encode()
        self.git(clean_taker, "pull", "-q", "origin", "main")
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "consumer": "Taker", "to": "https://taker.example/", "names": ["tools/names.py"]}]

        def get_changed_html(url, token=None):
            name = url.removeprefix("https://taker.example/").partition("?")[0] or "index.html"
            if name == "site.json":
                return 200, manifest4
            if name.startswith("nothing"):
                return 404, data4["404.html"]
            if name == "other.html":
                return 200, oth4 + b" "
            return 200, data4[name]

        fam_html = family_sync.Family(self.data, beside=None, cache=self.root / "cache-html",
                                      get=get_changed_html, there=lambda url: 429 if "limit.example" in url else 200,
                                      now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                      addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        gh_calls.clear()
        with mock.patch.object(sys, "argv", words), \
                mock.patch.object(family_sync, "load", return_value=self.data), \
                mock.patch.object(family_sync, "Family", return_value=fam_html), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=fake_gh, **kw)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(family_sync.main(), 0)
        self.assertEqual(gh_calls, ["list"])
        self.assertEqual(bot_issues[0]["body"], "A machine cannot put this right:\n\n    existing\n")

        # Case 5: stale cached consumer checkout with review-required pin row records unknown (not left) and keeps open issue intact.
        self.commit("Owner", {"abi/tiers.json": "{}"}, days=9)
        self.commit("Taker", {"sdk.json": json.dumps({"commit": "a" * 40}) + "\n"}, days=0)
        self.git(clean_taker, "pull", "-q", "origin", "main")
        pin_row = {"kind": "pin", "owner": "Owner", "from": "abi/tiers.json", "consumer": "Taker", "to": "sdk.json", "review": True}
        pin_data = {**self.data, "rows": [pin_row]}
        fam_stale_consumer = family_sync.Family(pin_data, beside=None, cache=self.root / "cache-stale-consumer",
                                                get=lambda url, token=None: (200, b"{}"),
                                                now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                                addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        fam_stale_consumer.open(["Owner", "Taker"])
        fam_stale_consumer.repos["Taker"].note = "last copy"
        with mock.patch.object(fam_stale_consumer, "open"), \
                mock.patch.object(fam_stale_consumer, "pin", return_value=("behind", "9 days ago")):
            done5, left5, unknown5 = family_sync.repair(fam_stale_consumer, "Taker", clean_taker, pins=True)
        self.assertEqual((done5, left5), ([], []))
        self.assertTrue(any("Taker: last copy" in u for u in unknown5), unknown5)
        fam_stale_cli = family_sync.Family(pin_data, beside=None, cache=self.root / "cache-stale-cli",
                                           get=lambda url, token=None: (200, b"{}"),
                                           now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                           addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        fam_stale_cli.open(["Owner", "Taker"])
        fam_stale_cli.repos["Taker"].note = "last copy"
        gh_calls.clear()
        pin_words = ["family_sync.py", "repair", str(clean_taker), "--repository", "rizonesoft/Taker", "--pins"]
        with mock.patch.object(fam_stale_cli, "open"), \
                mock.patch.object(fam_stale_cli, "pin", return_value=("behind", "9 days ago")), \
                mock.patch.object(sys, "argv", pin_words), \
                mock.patch.object(family_sync, "load", return_value=pin_data), \
                mock.patch.object(family_sync, "Family", return_value=fam_stale_cli), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=fake_gh, **kw)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(family_sync.main(), 1)
        self.assertEqual(gh_calls, ["list"])
        self.assertEqual(bot_issues[0]["body"], "A machine cannot put this right:\n\n    existing\n")

        # Case 6: build-based live scan with changed live HTML marks scan incomplete so open bot issue is not overwritten.
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "from": "tools/site.py", "args": ["{out}"], "consumer": "Taker", "to": "https://taker.example/"}]
        fam_build_html = family_sync.Family(self.data, beside=None, cache=self.root / "cache-build-html",
                                            get=lambda url, token=None: (404, b"nothing") if "nothing-is-here" in url else (200, b"old <a href='https://limit.example/'>x</a>"),
                                            there=lambda url: 200,
                                            now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                            addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        gh_calls.clear()
        with mock.patch.object(sys, "argv", words), \
                mock.patch.object(family_sync, "load", return_value=self.data), \
                mock.patch.object(family_sync, "Family", return_value=fam_build_html), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=fake_gh, **kw)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(family_sync.main(), 0)
        self.assertEqual(gh_calls, ["list"])
        self.assertEqual(bot_issues[0]["body"], "A machine cannot put this right:\n\n    existing\n")

        # Case 7: made() generator failure (e.g. timeout) without --proof marks Judgment incomplete and preserves open bot issue.
        self.commit("Owner", {"tools/gen.py": "print('gen')\n"}, days=0)
        self.commit("Taker", {"made.txt": "old\n"}, days=0)
        self.git(clean_taker, "pull", "-q", "origin", "main")
        made_data = {**self.data, "rows": [{"kind": "made", "owner": "Owner", "from": "tools/gen.py", "consumer": "Taker", "to": "made.txt"}]}
        fam_made = family_sync.Family(made_data, beside=None, cache=self.root / "cache-made-fail",
                                      get=lambda url, token=None: (200, b"{}"),
                                      now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                      addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        gh_calls.clear()
        with mock.patch.object(fam_made, "_run", return_value=("tools/gen.py did not end within five minutes", "")), \
                mock.patch.object(sys, "argv", words), \
                mock.patch.object(family_sync, "load", return_value=made_data), \
                mock.patch.object(family_sync, "Family", return_value=fam_made), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=fake_gh, **kw)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(family_sync.main(), 0)
        self.assertEqual(gh_calls, ["list"])
        self.assertEqual(bot_issues[0]["body"], "A machine cannot put this right:\n\n    existing\n")

        # Case 8: concurrent consumer push during a review-required copy scan isolates unknown from partly and keeps open bot issue intact.
        self.commit("Owner", {"art/move.png": "v2"}, days=0)
        self.commit("Taker", {"move.png": "v1"}, days=0)
        self.git(clean_taker, "pull", "-q", "origin", "main")
        move_data = {**self.data, "rows": [{"kind": "copy", "owner": "Owner", "from": "art/move.png", "consumer": "Taker", "to": "move.png", "review": True}]}
        fam_move = family_sync.Family(move_data, beside=None, cache=self.root / "cache-move",
                                      get=lambda url, token=None: (200, b"{}"),
                                      now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                      addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        real_copy = fam_move.copy

        def copy_and_push(row):
            res = real_copy(row)
            self.commit("Taker", {"concurrent.txt": "1"}, days=0)
            return res

        gh_calls.clear()
        with mock.patch.object(fam_move, "copy", side_effect=copy_and_push), \
                mock.patch.object(sys, "argv", words), \
                mock.patch.object(family_sync, "load", return_value=move_data), \
                mock.patch.object(family_sync, "Family", return_value=fam_move), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=fake_gh, **kw)), \
                contextlib.redirect_stdout(io.StringIO()) as out_move:
            self.assertEqual(family_sync.main(), 1)
        self.assertEqual(fam_move.partly, [])
        self.assertIn("main moved during scan", out_move.getvalue())
        self.assertEqual(gh_calls, ["list"])
        self.assertEqual(bot_issues[0]["body"], "A machine cannot put this right:\n\n    existing\n")

        # Case 9: Unreachable raised by _git during final ls-remote records unknown cleanly instead of crashing.
        real_git = family_sync._git

        def git_timeout_ls_remote(folder, *args, **kw):
            if folder is None and args[:2] == ("ls-remote", "--exit-code") and args[2] == str(self.root / "Taker.git") and getattr(git_timeout_ls_remote, "armed", False):
                raise family_sync.Unreachable("git ls-remote: TimeoutExpired")
            return real_git(folder, *args, **kw)

        fam_timeout = family_sync.Family(move_data, beside=None, cache=self.root / "cache-timeout",
                                         get=lambda url, token=None: (200, b"{}"),
                                         now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                         addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        real_copy_t = fam_timeout.copy

        def copy_arm(row):
            git_timeout_ls_remote.armed = True
            return real_copy_t(row)

        with mock.patch.object(family_sync, "_git", side_effect=git_timeout_ls_remote), \
                mock.patch.object(fam_timeout, "copy", side_effect=copy_arm):
            _, _, unknown_t = family_sync.repair(fam_timeout, "Taker", clean_taker)
        self.assertTrue(any("could not confirm main stayed still" in u for u in unknown_t), unknown_t)

        # Case 10: unreachable consumer with 0 matching rows still records unknown so an existing open issue is not closed.
        empty_data = {**self.data, "rows": []}
        fam_offline = family_sync.Family(empty_data, beside=None, cache=self.root / "cache-offline",
                                         get=lambda url, token=None: (200, b"{}"),
                                         now=datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc),
                                         addresses={n: str(self.root / f"{n}.git") for n in ("Owner", "Taker")})
        fam_offline.repos["Taker"] = family_sync.Unreachable("offline")
        with mock.patch.object(fam_offline, "open"):
            done_o, left_o, unknown_o = family_sync.repair(fam_offline, "Taker", clean_taker, pins=True)
        self.assertEqual((done_o, left_o), ([], []))
        self.assertTrue(any("Taker: offline" in u for u in unknown_o), unknown_o)

    def test_docs_website_names_the_commit_it_was_published_from(self):
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "consumer": "Taker", "to": "https://taker.example/", "names": ["tools/names.py", "--names"]}]
        self.assertEqual(family_sync.check_rows(self.data), [])
        names = "import json, sys\nassert sys.argv[1:] == ['--names']\nprint(json.dumps(['index.html', 'docs/a.html', '404.html']))\n"
        head = self.commit("Taker", {"new.txt": "1", "tools/names.py": names}, days=3)
        pages, lost, answers = {}, [], {}

        def publish(commit, more=b""):
            """What the build of that commit puts there: the pages and the list of what they are."""
            pages.clear()
            pages[""] = f'<a href="https://github.com/rizonesoft/Taker/commit/{commit[:7]}">x</a><a href="docs/a.html#top">a</a><a href="https://else.example/">e</a>'.encode() + more
            pages["docs/a.html"] = b"a guide"
            pages["404.html"] = b"nothing is here"
            files = {name or "index.html": hashlib.sha256(data).hexdigest() for name, data in pages.items()}
            pages["site.json"] = json.dumps({"commit": commit, "files": files}).encode()

        def get(url, token=None):
            name = url.removeprefix("https://taker.example/").partition("?")[0]
            if name.startswith("nothing-is-here"):
                return 404, pages["404.html"]
            return answers.get(name) or ((200, pages[name]) if name in pages else (404, b""))

        def look():
            return self.one(get=get, there=lambda url: 404 if url in lost else 200)
        publish(head)
        self.assertEqual(look(), ("in step", ""))
        pages["docs/a.html"] += b" that somebody changed"
        self.assertEqual(look(), ("changed", "1 of 3 files: https://taker.example/docs/a.html: is not what the program says (200)"))
        publish(head)
        lost[:] = ["https://else.example/"]
        self.assertEqual(look(), ("changed", "links that lead nowhere: https://else.example/"))
        lost.clear()
        publish(head, b'<a href="docs/b.html">b</a>')
        self.assertEqual(look(), ("changed", "links that lead nowhere: https://taker.example/docs/b.html"))
        # A page that the first one links has links of its own.
        for link, says in (("https://gone.example/x", "https://gone.example/x"), ("https://gone.example/edit/x", "https://gone.example/edit/x"), ("https://fonts.googleapis.com/css2?family=X", "https://fonts.googleapis.com/css2?family=X"),
                           ("https://github.com/rizonesoft/Other/edit/main/gone.md", "https://github.com/rizonesoft/Other/blob/main/gone.md"), ("https://github.com/rizonesoft/Taker/edit/main/new.txt", ""), ("https://fonts.googleapis.com", ""),
                           (f"{GH}organizations/other/settings/rules", ""), (f"{GH}other/tool/settings#danger", ""), (f"{GH}settings/profile", ""), (f"{GH}other/tool/settings.md", f"{GH}other/tool/settings.md"),
                           (f"{GH}other/settings", f"{GH}other/settings"), ("b.html", "https://taker.example/docs/b.html"), ("a/", "https://taker.example/docs/a/"),
                           ("https://github.com/rizonesoft/Taker/blob/main/away.c", "https://github.com/rizonesoft/Taker/blob/main/away.c"),
                           ("https://github.com/rizonesoft/Taker/blob/main/new.txt#L1", ""), ("a", ""), ("../docs/a.html", ""), ("../", "")):
            with self.subTest(link):
                publish(head)
                pages["docs/a.html"] = f'<a href="{link}">x</a>'.encode()
                files = {name or "index.html": hashlib.sha256(data).hexdigest() for name, data in pages.items() if name != "site.json"}
                pages["site.json"] = json.dumps({"commit": head, "files": files}).encode()
                lost[:] = ["https://gone.example/x", "https://gone.example/edit/x", "https://fonts.googleapis.com/css2?family=X", "https://fonts.googleapis.com", "https://github.com/rizonesoft/Other/blob/main/gone.md",
                           *(GH + page for page in ("organizations/other/settings/rules", "other/tool/settings#danger", "settings/profile", "other/tool/settings.md", "other/settings"))]
                self.assertEqual(look(), ("changed", f"links that lead nowhere: {says}") if says else ("in step", ""))
        lost.clear()
        publish(head)
        for name in ("site.json", "docs/a.html"):
            for answer, word in (((404, b""), "changed"), ((0, b""), "unreachable"), ((503, b""), "unreachable")):
                with self.subTest(name, answer=answer):
                    answers[name] = answer
                    self.assertEqual(look()[0], word)
            answers.clear()
        for bad in (b"no list", b"[]", b'{"commit": 1}', b'{"files": {}}', json.dumps({"commit": "f" * 40, "files": {}}).encode(), json.dumps({"commit": head, "files": {}}).encode(),
                    json.dumps({"commit": head, "files": {"index.html": hashlib.sha256(pages[""]).hexdigest()}}).encode()):  # none, and one that leaves a page out
            with self.subTest(bad):
                answers["site.json"] = (200, bad)
                self.assertEqual(look()[0], "changed")
        answers.clear()
        for name in ("404.html", "docs/a.html"):  # a list that leaves out a page, whether another one links to it or not, and one with a page too many
            for change in (lambda files, name=name: files.pop(name), lambda files, name=name: files.__setitem__("more.html", files[name])):
                publish(head)
                listed = json.loads(pages["site.json"])
                change(listed["files"])
                pages["site.json"] = json.dumps(listed).encode()
                self.assertEqual(look(), ("changed", f"its site.json leaves out {name}" if name not in listed["files"] else "its site.json has what is not of the site: more.html"))
        publish(head)
        self.commit("Taker", {"new.txt": "2"}, days=0.5)
        self.assertEqual(look(), ("in step", ""))  # its publishing may still be on the way
        self.commit("Taker", {"new.txt": "3"}, days=0)
        publish(self.git(self.root / "Taker.git", "rev-parse", "main~3"))
        self.assertEqual(look()[0], "behind")
        pages[""] = b"no commit"
        self.assertEqual(look(), ("changed", "names no commit of main"))
        for answer, word in ((0, "unreachable"), (404, "missing")):
            answers[""] = (answer, b"")
            self.assertEqual(look()[0], word)

    def test_docs_website_whose_repository_builds_it_again_is_read_from_its_own_list(self):
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "consumer": "Taker", "to": "https://taker.example/", "record": True}]
        self.assertEqual(family_sync.check_rows(self.data), [])
        head = self.commit("Taker", {"new.txt": "1"}, days=3)
        pages = {}

        def publish(commit, files=None):
            pages.clear()
            pages["index.html"] = f'<a href="https://github.com/rizonesoft/Taker/commit/{commit}">x</a><a href="docs/a.html">a</a>'.encode()
            pages.update({"docs/a.html": b"a guide", "404.html": b"nothing is here"})
            files = pages if files is None else files
            pages["site.json"] = json.dumps({"commit": commit, "files": {name: hashlib.sha256(pages[name]).hexdigest() for name in list(files) if name != "site.json"}}).encode()

        def get(url, token=None):
            name = url.removeprefix("https://taker.example/").partition("?")[0]
            return (404, pages["404.html"]) if name.startswith("nothing-is-here") else (200, pages[name or "index.html"]) if (name or "index.html") in pages else (404, b"")
        look = lambda: self.one(get=get, there=lambda url: 200)  # noqa: E731
        publish(head)
        self.assertEqual(look(), ("in step", ""))
        pages["docs/a.html"] += b" that somebody changed"
        self.assertEqual(look()[0], "changed")
        publish(head, ["index.html", "404.html"])  # a page that the list leaves out and that another one links to
        self.assertEqual(look(), ("changed", "links that lead nowhere: https://taker.example/docs/a.html"))
        publish(head, [])
        self.assertEqual(look()[0], "changed")
        publish(head, ["404.html", "docs/a.html"])  # all that is named fits, and the page that everybody opens is not named
        self.assertEqual(look(), ("changed", "its site.json leaves out index.html, the page that everybody opens"))
        publish(head)
        self.commit("Taker", {"new.txt": "2"}, days=2)
        self.assertEqual(look()[0], "behind")

    def test_docs_website_is_not_behind_a_commit_that_starts_no_workflow(self):
        self.data["rows"] = [{"kind": "live", "owner": "Taker", "consumer": "Taker", "to": "https://taker.example/", "record": True}]
        head = self.commit("Taker", {"new.txt": "1"}, days=5)
        page = f'<a href="https://github.com/rizonesoft/Taker/commit/{head}">x</a>'.encode()
        files = {"index.html": page, "404.html": b"nothing"}
        files["site.json"] = json.dumps({"commit": head, "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}).encode()

        def get(url, token=None):
            name = url.removeprefix("https://taker.example/").partition("?")[0] or "index.html"
            return (200, files[name]) if name in files else (404, files["404.html"])
        look = lambda: self.one(get=get, there=lambda url: 200)  # noqa: E731
        self.commit("Taker", {"new.txt": "2"}, days=3, says="runner: a shortcut [skip ci]")
        self.assertEqual(look(), ("in step", ""))
        self.commit("Taker", {"new.txt": "3"}, days=2)
        self.assertEqual(look()[0], "behind")

    def test_docs_day_of_review_is_written_in_one_way(self):
        for day in ("20261220", "2026-W51-7", "2026-12-32"):  # Python reads the first two, and git would never find them
            with self.subTest(day):
                self.commit("Taker", {"docs/guide/a.md": self.GUIDE.replace("reviewed=2026-12-20", f"reviewed={day}")})
                word, said = self.one()
                self.assertEqual(word, "changed")
                self.assertIn("docs/guide/a.md does not say when it was reviewed", said)

    def test_docs_commands_are_found_however_they_are_written(self):
        for line in ("python3 ./tools/run.py --gone", "./tools/run.py --gone", "python tools\\run.py --gone", "python3 tools/run.py --fast \\\n    --gone"):
            with self.subTest(line):
                self.commit("Taker", {"docs/guide/a.md": self.GUIDE.replace("python3 tools/run.py --fast", line)})
                self.assertEqual(self.one(), ("changed", "docs/guide/a.md tools/run.py has no --gone"))

    def test_docs_option_is_one_that_the_tool_takes(self):
        words = {'GONE = "gone"\nif "--slow" in sys.argv: raise SystemExit(GONE)': False, 'CODE = 2\nif "--slow" in sys.argv: sys.exit(CODE)': False, 'if "--slow" in sys.argv: sys.exit("no {}".format(1))': False,
                 'if "--slow" in sys.argv: raise Gone': False, 'if "--slow" in sys.argv: sys.exit("no " + why)': False, 'if "--slow" in sys.argv: sys.exit(-1)': False, 'if "--slow" in sys.argv: sys.exit(slow())': True, 'if "--slow" in sys.argv: raise SystemExit': True,
                 'gone.add("--slow")': False, 'if "--slow" in sys.argv:\n    print("it went")\n    sys.exit(2)': False, 'for a in sys.argv[1:]:\n    if a == "--slow":\n        print("x")\n        raise SystemExit(1)': False,
                 'if "--slow" in names: pass': False, 'def f(argv):\n    if "--slow" in argv: return 2': False, 'if "--slow" in sys.argv:\n    print(1)\n    sys.exit(0)': True, 'if "--slow" not in sys.argv: sys.exit("say --slow")': True,
                 'add = parser.add_argument\nadd("--slow")': True, 'rest = sys.argv[1:]\nwhile rest:\n    a = rest.pop(0)\nslow = "--slow" in rest': True, 'if sys.argv[1:] == ["--slow"]: pass': True,
                 'GONE = {"--slow"}': False, 'GONE = ["--slow"]': False, 'if "--slow" in sys.argv: sys.exit(2)': False, 'if "--slow" in sys.argv:\n    raise SystemExit("gone")': False,
                 'if "--slow" in sys.argv: parser.error("gone")': False, 'slow = "--slow" in sys.argv': True, 'for a in sys.argv:\n    if a == "--slow": slow = 1': True,
                 'for a in sys.argv:\n    if a == "-h": sys.exit(0)\n    elif a == "--slow": slow = 1': True, 'at = sys.argv.index("--slow")': True, 'parser.add_argument("--fast", choices=["--slow"])': False,
                 'parser.add_argument("--slow")': True, 'if "--slow" in sys.argv: pass': True, 'add = p.add_argument\nadd("-s", "--slow", help="x")': True, 'print("--slow was taken out")': False, 'print("--slow")': False,
                 'subprocess.run(["other", "--slow"])': False, 'parser.add_argument("--fast", help="not --slow")': False, '# "--slow"': False, '"""--slow"""': False}
        for source, takes in words.items():
            with self.subTest(source):
                self.commit("Taker", {"tools/run.py": source + "\n", "docs/guide/a.md": self.GUIDE.replace("--fast", "--slow").replace("reviewed=2026-12-20", "reviewed=2026-12-23")})
                self.assertEqual("tools/run.py has no --slow" in self.one()[1], not takes)


class Prove(unittest.TestCase):
    def test_failure_line_skips_passing_docstrings_that_mention_error(self):
        import program_repair
        cases = (
            (
                "test_refused ... a file that stays refused is still an error. ... ok\n"
                "ERROR handling is verified in unit setup ... ok\n"
                "warning: earlier error budget note before failure header\n"
                "FAIL: test_window (tests.test_measure.Screen)\n"
                "----------------------------------------------------------------------\n"
                "AssertionError: size mismatch\n"
                "Ran 12 tests in 3.000s\n"
                "FAILED (failures=1)\n",
                "",
                "FAIL: test_window (tests.test_measure.Screen)",
            ),
            (
                "test_refused ... a file that stays refused is still an error. ... ok\n"
                "test_skip ... error handling not tested ... skipped 'no display'\n",
                "error: linker exited with status 1\n"
                "ninja: build stopped: subcommand failed.\n",
                "error: linker exited with status 1",
            ),
        )
        for stdout, stderr, expected in cases:
            with self.subTest(expected=expected):
                with mock.patch.object(program_repair, "_run_tree", return_value=(1, stdout, stderr)):
                    with self.assertRaises(RuntimeError) as caught:
                        family_sync.prove(["python", "build.py"], ROOT, "pin.json")
                self.assertIn(expected, str(caught.exception))
                self.assertNotIn("stays refused is still an error", str(caught.exception))
                self.assertNotIn("ERROR handling is verified", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
