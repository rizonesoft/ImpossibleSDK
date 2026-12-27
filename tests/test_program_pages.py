"""The pages of a program are made from its app.json, and no text of it becomes markup."""
import contextlib
import copy
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("IMPOSSIBLE_BUILD") or ROOT / "build" / ("windows" if os.name == "nt" else "linux"))
sys.path.insert(0, str(ROOT / "tools"))
import app_json
import bootstrap
import png_look
import private_desktop
import program_pages
import program_repair
import program_site

sys.path.insert(0, str(ROOT / "tests/fixtures"))
import sample_program
from sample_program import MANIFEST, PAGE, png

PICTURE = ('<picture>\n<source media="(prefers-color-scheme: dark)" srcset="../screenshots/first-run-dark.png">\n'
           '<img alt="A run" src="../screenshots/first-run-light.png">\n</picture>\n')
MEMBERS = [
    {"name": "Impossible OS", "short": "OS", "header": True, "kind": "family", "line": "The system", "site": "https://impossibleos.co/", "repository": "https://github.com/rizonesoft/impossible-os"},
    {"name": "Not Public", "short": "None", "header": True, "kind": "family", "line": "Has no public repository", "site": "https://none.impossibleos.co/", "repository": None},
    {"name": "Sample", "short": "Sample", "header": False, "kind": "program", "line": "This program", "site": None, "repository": "https://github.com/rizonesoft/Sample"},
]

OLD = png([[7] * 4 * 640])  # a picture that is there: a window 320 wide, taken at 200 percent
YES = [sys.executable, "-c", ""]  # a proof that passes


def site_tool():
    """tools/site/build.py under a name of its own: tests of the SDK's build import a build.py too."""
    spec = importlib.util.spec_from_file_location("site_build_of_pages", ROOT / "tools/site/build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Program(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "Sample"
        for name in ("identity/banner-dark.png", "identity/banner-light.png", "docs/screenshots/first-run-dark.png", "docs/screenshots/first-run-light.png"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(OLD)
        (self.root / "LICENSE").write_bytes(sample_program.LICENSE)
        (self.root / "README.md").write_text(program_pages.new_readme("Sample", "## My own words\n\nThey stay, `<b>` and all.\n"), encoding="utf-8", newline="\n")
        self.manifest = copy.deepcopy(MANIFEST)
        self.save()

    def save(self):
        (self.root / "app.json").write_text(json.dumps(self.manifest), encoding="utf-8")

    def text(self):
        return (self.root / "README.md").read_bytes().decode("utf-8")

    def refused(self, says):
        before = self.text()
        with self.assertRaisesRegex(program_pages.PageError, says):
            program_pages.readme(self.root, write=True, members=MEMBERS)
        self.assertEqual(self.text(), before)


class Readme(Program):
    def test_readme_is_written_once_and_then_stays(self):
        self.assertEqual(program_pages.readme(self.root, members=MEMBERS), list(program_pages.PARTS))
        self.assertNotIn("Starts in less", self.text())  # a check writes nothing
        program_pages.readme(self.root, write=True, members=MEMBERS)
        text = self.text()
        for said in ("identity/banner-dark.png", "docs/screenshots/first-run-light.png", 'alt="The window of the sample with an empty page"', "- Starts in less than half a second",
                     "[Website](https://sample.impossibleos.co/) · [Impossible OS](https://impossibleos.co/)\n", "no release yet", "There is no download yet",
                     "git clone https://github.com/rizonesoft/Sample.git Sample\n", "MIT. See [LICENSE](LICENSE)", "They stay, `<b>` and all.\n"):
            self.assertIn(said, text)
        for theme in ("dark", "light"):  # both banners and both pictures, each for its own theme
            for path in (f"identity/banner-{theme}.png", f"docs/screenshots/first-run-{theme}.png"):
                self.assertIn(f'<source media="(prefers-color-scheme: {theme})" srcset="{path}">', text)
        self.assertIn('src="identity/banner-light.png" width="100%"', text)
        for wide in (320, 451):  # as large as the window, never blurred, and in the middle
            for theme in ("dark", "light"):
                (self.root / f"docs/screenshots/first-run-{theme}.png").write_bytes(png([[7] * 4 * 2 * wide]))
            program_pages.readme(self.root, write=True, members=MEMBERS)
            self.assertRegex(self.text(), rf'<div align="center">\n\n<picture>\n.*\n.*\n.*src="docs/screenshots/first-run-light.png" width="{wide}">\n</picture>\n\n</div>')
        text = self.text()
        said = ("identity/banner-dark.png", "[Website](", "**Status: ", "- Starts in less", "first-run-light.png", "git clone ", "MIT. See ")
        self.assertEqual(sorted(said, key=text.index), list(said))  # in the order of the README of the SDK
        self.assertNotIn("Not Public", text)
        self.assertNotIn("badge.svg?branch", text)  # it has no Build of its own
        self.assertEqual(program_pages.readme(self.root, write=True, members=MEMBERS), [])
        self.assertEqual(self.text(), text)

    def test_readme_of_a_new_program_of_either_kind_is_what_its_facts_say(self):
        who = {f"GIT_{role}_{part}": said for role in ("AUTHOR", "COMMITTER") for part, said in (("NAME", "ImpossibleSDK Test"), ("EMAIL", "test@impossibleos.co"))}
        (self.root.parent / "LICENSE").write_bytes(sample_program.LICENSE)
        for name, more in (("Console", ()), ("Window", ("--window",))):
            with self.subTest(name):
                made = subprocess.run([sys.executable, str(ROOT / "tools/new_app.py"), str(self.root.parent / name), "--label", name, "--tier", "1", "--license", str(self.root.parent / "LICENSE"), *more],
                                      capture_output=True, text=True, timeout=300, env={**who, **os.environ})
                self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
                self.checked(ROOT, self.root.parent / name)

    def checked(self, sdk, program, **more):
        """The command that a person and a build give, with the SDK that it chooses by the pin."""
        done = subprocess.run([sys.executable, "-B", str(sdk / "tools/program_pages.py"), "readme", str(program), "--check"], capture_output=True, text=True, timeout=300, **more)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("as it should be", done.stdout)

    def test_readme_says_what_is_released_and_has_a_build(self):
        self.manifest["version"] = "1.2.0"
        self.save()
        (self.root / ".github/workflows").mkdir(parents=True)
        (self.root / ".github/workflows/build.yml").write_text("name: Build\n", encoding="utf-8")
        program_pages.readme(self.root, write=True, members=MEMBERS)
        self.assertIn("version 1.2.0 is out", self.text())
        self.assertIn("https://github.com/rizonesoft/Sample/releases/tag/v1.2.0", self.text())
        self.assertIn("https://github.com/rizonesoft/Sample/actions/workflows/build.yml/badge.svg?branch=main", self.text())
        self.assertNotIn("no download yet", self.text())
        self.manifest["page"]["unreleased"] = True  # made, and not out
        self.save()
        program_pages.readme(self.root, write=True, members=MEMBERS)
        self.assertIn("no download yet", self.text())
        self.assertNotIn("1.2.0", self.text())
        page = self.text()
        named = "names version 1.2.0, and app.json says that it is not out"
        for words, wrong in (("Sample 1.2.0 is out.", [named]), ("Sample v1.2.0 is out.", [named]), ("Download version 1.2.0 for Windows.", [named]), ("Python 11.2.0 and 1.2.01 are others.", []),
                             (r"Sample 1\.2\.0 is out.", [named]), ("Sample 1.**2**.0 is out.", [named]), ("[Get it](https://example.com/v1.2.0)", [named]), ("Words <!-- 1.2.0 --> here.", []),
                             ("[Get it](https://example.com/v1%2E2%2E0)", [named]), ("<a href='https://example.com/v1%2E2%2E0'>Get</a>", [named]), ("Python **1**1.2.0 is another.", [])):
            (self.root / "README.md").write_text(f"{page}\n{words}\n", encoding="utf-8")
            with self.subTest(words):
                self.assertEqual(program_pages.prose(self.root, program_pages.facts(self.root)), wrong)
        shot = PAGE["screenshots"][0]
        for field, change in (("line", {"line": "Sample 1.2.0 is out for Windows."}), ("highlights[1]", {"highlights": ["Starts in less than a second.", "Version 1.2.0 is here."]}),
                              ("screenshots[0].alt", {"screenshots": [{**shot, "alt": "The window of Sample 1.2.0 with a sum in it."}]})):
            with self.subTest(field):
                page = {**PAGE, "unreleased": True, **change}
                said = [(f"page.{field}", "names version 1.2.0, and `unreleased` says that it is not out")]
                self.assertEqual(app_json.validate_data({**self.manifest, "page": page}, tiers=[0, 1]), said)
                del page["unreleased"]
                self.assertEqual(app_json.validate_data({**self.manifest, "page": page}, tiers=[0, 1]), [])
        said = [("label", "names version 1.2.0, and `unreleased` says that it is not out")]
        self.assertEqual(app_json.validate_data({**self.manifest, "label": "Sample 1.2.0"}, tiers=[0, 1]), said)

    def test_readme_keeps_the_bytes_of_the_prose(self):
        for line in ("\n", "\r\n"):
            with self.subTest(line=line):
                prose = "Two  spaces \t and a tab, no end".replace("\n", line)
                text = program_pages.new_readme("Sample", "@@").replace("\n", line).replace("@@", prose) + line * 3 + "The end"
                (self.root / "README.md").write_bytes(text.encode("utf-8"))
                program_pages.readme(self.root, write=True, members=MEMBERS)
                outside = lambda whole: re.sub(r"(<!-- page:(\w+) -->).*?(<!-- /page:\2 -->)", r"\1\3", whole, flags=re.S)  # noqa: E731
                self.assertEqual(outside(self.text()), outside(text))
                self.assertEqual(self.text().count("\n"), self.text().count(line))

    def test_readme_stays_whole_when_the_disk_is_full_or_the_file_is_held(self):
        before, names = self.text(), sorted(p.name for p in self.root.iterdir())
        for error in (OSError(28, "No space left on device"), PermissionError(13, "in use")):
            with mock.patch.object(program_pages.os, "replace", side_effect=error), self.assertRaises(OSError):
                program_pages.readme(self.root, write=True, members=MEMBERS)
            self.assertEqual((self.text(), sorted(p.name for p in self.root.iterdir())), (before, names))
        opened = os.fdopen

        class Full:  # the disk fills while the bytes are written, and not when the file is put in its place
            def __init__(self, handle, mode):
                self.file = opened(handle, mode)

            def __enter__(self):
                return self

            def __exit__(self, *_):
                self.file.close()

            def write(self, data):
                self.file.write(data[:9])
                raise OSError(28, "No space left on device")
        with mock.patch.object(program_pages.os, "fdopen", Full), self.assertRaises(OSError):
            program_pages.readme(self.root, write=True, members=MEMBERS)
        self.assertEqual((self.text(), sorted(p.name for p in self.root.iterdir())), (before, names))
        self.assertTrue(program_pages.readme(self.root, write=True, members=MEMBERS))

    def test_readme_that_somebody_saves_meanwhile_keeps_what_they_wrote(self):
        text, real = self.text().replace("They stay", "They were saved just now, and stay"), program_pages._alone

        def slow(*given):
            (self.root / "README.md").write_text(text, encoding="utf-8", newline="\n")
            return real(*given)
        with mock.patch.object(program_pages, "_alone", slow), self.assertRaisesRegex(program_pages.PageError, "somebody changed it"):
            program_pages.readme(self.root, write=True, members=MEMBERS)
        self.assertEqual(self.text(), text)

    def test_readme_shows_the_name_as_it_is_written(self):
        from pages import MarkdownIt
        (self.root / "identity/banner-dark.png").unlink()
        (self.root / "identity/banner-light.png").unlink()
        for label in ("Editor #", "~~Demo~~", "C# *Pad*", "A_b_c"):
            with self.subTest(label):
                self.manifest["label"] = label
                self.save()
                program_pages.readme(self.root, write=True, members=MEMBERS)
                self.assertIn(f"<h1>{label}</h1>", MarkdownIt("commonmark").enable("strikethrough").render(self.text()))

    def test_a_list_of_the_family_that_never_ends_is_a_fault(self):
        path = self.root / "deep.json"
        path.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        with self.assertRaisesRegex(program_pages.PageError, "deep.json: .*too deep"):
            program_pages.family(path)

    def test_readme_marks_that_do_not_fit_are_refused(self):
        whole = self.text()
        for name, text in {
            "missing": whole.replace("<!-- page:get -->", ""), "twice": whole + "<!-- page:head -->",
            "turned": whole.replace("<!-- page:get -->", "@").replace("<!-- /page:get -->", "<!-- page:get -->").replace("@", "<!-- /page:get -->"),
            "inside": whole.replace("<!-- /page:head -->\n\n<!-- page:status -->", "<!-- page:status -->\n\n<!-- /page:head -->"),
        }.items():
            with self.subTest(name):
                self.assertNotEqual(text, whole)
                (self.root / "README.md").write_text(text, encoding="utf-8", newline="\n")
                self.refused("README.md: ")

    def test_readme_parts_that_a_person_moved_are_refused_and_named(self):
        program_pages.readme(self.root, write=True, members=MEMBERS)
        whole = self.text()
        part = {name: whole[whole.index(f"<!-- page:{name} -->"):whole.index(f"<!-- /page:{name} -->") + len(f"<!-- /page:{name} -->")] for name in program_pages.PARTS}
        close = "<!-- /page:get -->"
        for says, text in {
            "the parts stand as status, head, ": whole.replace(part["head"], "@").replace(part["status"], part["head"]).replace("@", part["status"]),
            "the part get holds '## My own words', which is a person's": whole.replace(close, "").replace("They stay, `<b>` and all.\n", "They stay, `<b>` and all.\n" + close + "\n"),
            "<!-- page:what --> must stand alone on its line": whole.replace("<!-- page:what -->", "Write <!-- page:what --> above it."),
            "<!-- page:head --> and then": whole + "\n```\n<!-- page:head -->\n<!-- /page:head -->\n```\n",  # an example of the marks
        }.items():
            with self.subTest(says):
                self.assertNotEqual(text, whole)
                (self.root / "README.md").write_text(text, encoding="utf-8", newline="\n")
                self.refused("README.md: .*" + re.escape(says))

    def test_readme_is_written_by_the_sdk_that_the_program_is_pinned_to(self):
        import app_build
        pin = lambda commit: (self.root / "sdk.json").write_text(json.dumps({"sdk": "ImpossibleSDK", "commit": commit}), encoding="utf-8")  # noqa: E731
        self.assertIsNone(program_pages.pinned_tool(self.root))  # no pin
        old = self.root.parent / "old"
        (old / "tools").mkdir(parents=True)
        pin("0" * 40)
        with mock.patch.object(app_build, "sdk_at", return_value=old) as asked:
            with self.assertRaisesRegex(program_pages.PageError, "the SDK at 00000000 does not write a README yet"):
                program_pages.pinned_tool(self.root)
            (old / "tools/program_pages.py").write_text("import sys\nprint('the old one', *sys.argv[1:])\nraise SystemExit(3)\n", encoding="utf-8")
            before = self.text()
            with mock.patch.object(sys, "argv", ["program_pages.py", "readme", str(self.root)]), self.assertRaises(SystemExit) as ended:
                program_pages.main()
            self.assertEqual((ended.exception.code, self.text()), (3, before))
            asked.assert_called_with("0" * 40)

    def own_sdk(self):
        """An SDK with a history of one commit, and its git."""
        sdk = self.root.parent / "SDK"
        for folder in ("tools", "site", "abi"):
            shutil.copytree(ROOT / folder, sdk / folder, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
        shutil.copyfile(ROOT / ".gitattributes", sdk / ".gitattributes")
        who = {f"GIT_{role}_{part}": said for role in ("AUTHOR", "COMMITTER") for part, said in (("NAME", "ImpossibleSDK Test"), ("EMAIL", "test@impossibleos.co"))}
        git = lambda *more: subprocess.run(["git", "-C", str(sdk), *more], check=True, capture_output=True, text=True, env={**who, **os.environ}).stdout.strip()  # noqa: E731
        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "the SDK")
        return sdk, git

    def test_readme_of_a_new_program_is_right_at_once_when_the_list_of_the_family_has_a_change_that_is_not_committed(self):
        sdk, _ = self.own_sdk()
        listed = sdk / "site/family.json"
        renamed = listed.read_text(encoding="utf-8").replace('"Impossible OS"', '"Renamed Here"')
        who = {f"GIT_{role}_{part}": said for role in ("AUTHOR", "COMMITTER") for part, said in (("NAME", "ImpossibleSDK Test"), ("EMAIL", "test@impossibleos.co"))}
        env = {**who, **os.environ, "IMPOSSIBLE_TOOLS": str(self.root.parent / "cache")}
        (self.root.parent / "LICENSE").write_bytes(sample_program.LICENSE)
        for name, more, text in (("Console", (), renamed), ("Window", ("--window",), renamed), ("Malformed", (), "{"), ("Missing", (), None)):
            with self.subTest(name):
                listed.write_text(text, encoding="utf-8") if text else listed.unlink()
                program = self.root.parent / name
                made = subprocess.run([sys.executable, "-B", str(sdk / "tools/new_app.py"), str(program), "--label", name, "--tier", "1", "--license", str(self.root.parent / "LICENSE"), *more],
                                      capture_output=True, text=True, timeout=300, env=env)
                self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
                self.assertNotIn("Renamed Here", (program / "README.md").read_text(encoding="utf-8"))
                self.checked(sdk, program, env=env)

    def test_a_new_program_is_refused_before_its_first_file_when_the_pinned_list_of_the_family_is_no_good(self):
        sdk, git = self.own_sdk()
        (self.root.parent / "LICENSE").write_bytes(sample_program.LICENSE)
        program, listed = self.root.parent / "Never", sdk / "site/family.json"
        damaged = listed.read_bytes().replace(b"Sudoku with", b"\xffudoku with")  # a list like any other, but for one byte that is no text
        self.assertIn(b"\xff", damaged)
        for case, data, says in (("no list", b"{", "family.json: "), ("one byte", damaged, "the list of the family cannot be read"), ("missing", None, "the list of the family cannot be read")):
            with self.subTest(case):
                listed.write_bytes(data) if data else listed.unlink()
                git("commit", "-qam", "a list that is none")
                made = subprocess.run([sys.executable, "-B", str(sdk / "tools/new_app.py"), str(program), "--label", "Never", "--tier", "0", "--license", str(self.root.parent / "LICENSE")],
                                      capture_output=True, text=True, timeout=300)
                self.assertEqual(made.returncode, 2, made.stdout + made.stderr)
                self.assertIn(says, made.stderr)
                self.assertFalse(program.exists())

    def test_the_pages_are_read_from_the_pinned_commit_and_not_from_what_is_changed_beside_it(self):
        import app_build
        self.addCleanup(app_build.give_back)
        sdk, git = self.own_sdk()
        (self.root / "sdk.json").write_text(json.dumps({"sdk": "ImpossibleSDK", "commit": git("rev-parse", "HEAD")}), encoding="utf-8")
        real, listed = app_build.sdk_at, sdk / "site/family.json"
        with mock.patch.object(program_pages, "SDK", sdk), mock.patch.object(app_build, "sdk_at", lambda commit: real(commit, sdk, self.root.parent / "cache")):
            self.assertIsNone(program_pages.pinned_tool(self.root))
            listed.write_text(listed.read_text(encoding="utf-8").replace('"Impossible OS"', '"Renamed Here"'), encoding="utf-8")
            for change in ("not committed", "committed"):
                with self.subTest(change):
                    tool = program_pages.pinned_tool(self.root)
                    for command in ("readme", "check"):
                        done = subprocess.run([sys.executable, "-B", str(tool), command, str(self.root), *(["--no-pictures"] if command == "check" else [])], capture_output=True, text=True)
                        self.assertNotIn("README.md: the part", done.stderr)
                    self.assertIn("[Impossible OS](", self.text())
                    self.assertNotIn("Renamed Here", self.text())
                git("commit", "-qam", "a later one") if change == "not committed" else None

    def test_readme_needs_the_files_it_names(self):
        for name, says in (("identity/banner-light.png", "not the other"), ("docs/screenshots/first-run-dark.png", "first-run-dark.png: missing"), ("LICENSE", "LICENSE: missing")):
            with self.subTest(name):
                kept = (self.root / name).read_bytes()
                (self.root / name).unlink()
                self.refused(says)
                (self.root / name).write_bytes(kept)
        (self.root / "docs/screenshots/first-run-light.png").write_bytes(b"a picture")
        self.refused("first-run-light.png: the picture is not a PNG")
        (self.root / "docs/screenshots/first-run-light.png").write_bytes(png([[7] * 4 * 641]))
        self.refused("first-run-dark.png: is not as wide as the light one")
        (self.root / "docs/screenshots/first-run-light.png").write_bytes(OLD)
        real = Path.open

        def held(path, *arguments, **named):
            if path.name == "first-run-dark.png":
                raise PermissionError("held")
            return real(path, *arguments, **named)
        with mock.patch.object(Path, "open", held):
            self.refused("first-run-dark.png: the picture held")
        (self.root / "LICENSE").write_text("Do as you like\n", encoding="utf-8")
        self.refused("LICENSE: is none of")

    @unittest.skipIf(sys.platform == "win32", "a link needs a right there")
    def test_readme_follows_no_link_out_of_the_folder(self):
        outside = self.root.parent / "outside.md"
        outside.write_text(self.text(), encoding="utf-8")
        (self.root / "README.md").unlink()
        (self.root / "README.md").symlink_to(outside)
        self.refused("README.md: missing")

    def test_readme_of_a_link_to_another_program_is_refused(self):
        other = self.root.parent / "other.json"
        shutil.move(self.root / "app.json", other)
        try:
            (self.root / "app.json").symlink_to(other)
        except OSError:
            self.skipTest("a link needs a right there")
        self.refused("app.json: leads out of the program")

    def test_readme_names_the_licence_by_its_own_words(self):
        gpl = "                    GNU GENERAL PUBLIC LICENSE\n                       Version 3, 29 June 2007\n\n Copyright (C) 2007 Free Software Foundation\n"
        for text, name in ((gpl, "GPL-3.0-only"), ("Apache License\nVersion 2.0, January 2004\nhttp://www.apache.org/\n", "Apache-2.0"), (sample_program.LICENSE.decode(), "MIT"),
                           ("This is not the MIT License. All rights reserved.\n", None), ("MIT License\n\nAll rights reserved.\n", None), ("Terms of use. See the " + gpl, None), ("x" * 5000 + gpl, None)):
            with self.subTest(text[:40]):
                (self.root / "LICENSE").write_text(text, encoding="utf-8")
                if name:
                    self.assertEqual(program_pages.licence(self.root / "LICENSE"), name)
                else:
                    self.refused("LICENSE: is none of")

    def test_readme_of_a_program_without_a_repository_says_what_works_where_it_is(self):
        self.manifest["page"]["repository"] = None
        self.save()
        program_pages.readme(self.root, write=True, members=MEMBERS)
        self.assertIn("ImpossibleSDK.git ../SDK\npython ../SDK/tools/bootstrap.py\npython ../SDK/tools/app_build.py .\n", self.text())

    def test_readme_shows_a_label_as_text(self):
        self.manifest["label"] = "<b>*Bold*</b> [x](y)"
        self.save()
        for banner in ("dark", "light"):
            (self.root / f"identity/banner-{banner}.png").unlink()
        program_pages.readme(self.root, write=True, members=MEMBERS)
        self.assertIn("# &lt;b&gt;\\*Bold\\*&lt;/b&gt; \\[x\\](y)\n", self.text())

    def test_readme_command_checks_and_writes(self):
        tool = [sys.executable, "-B", str(ROOT / "tools/program_pages.py"), "readme", str(self.root)]
        run = lambda *more: subprocess.run([*tool, *more], capture_output=True, text=True, timeout=300)  # noqa: E731
        self.assertIn("error: README.md: the part head is old", run("--check").stderr)
        self.assertEqual(run().returncode, 0)
        self.assertEqual(run("--check").returncode, 0)


@unittest.skipUnless(os.name == "nt" or private_desktop._is_wsl(), "the pictures are taken by Windows")
class Screenshots(Program):
    """A real capture program, built with the kit, makes the pictures."""

    def setUp(self):
        super().setUp()
        self.built = self.root / "build" / bootstrap.host()
        self.built.mkdir(parents=True)
        self.capture = self.built / "Sample-capture.exe"
        shutil.copyfile(BUILD / "test/page-capture.exe", self.capture)
        self.shots = self.root / "docs/screenshots"

    def name(self, *names):
        self.manifest["page"]["screenshots"] = [{"name": n, "alt": "The window of the sample, as it is"} for n in names]
        self.save()

    def files(self):
        return {p.name: p.read_bytes() for p in self.shots.iterdir()}

    def test_screenshot_is_taken_once_and_again_when_the_program_changed(self):
        self.assertEqual(program_pages.screenshots(self.root), ["first-run"])
        self.assertEqual(self.files()["first-run-dark.png"], OLD)  # a check writes nothing
        self.assertEqual(program_pages.screenshots(self.root, write=True), ["first-run"])
        first = self.files()
        self.assertEqual(sorted(first), ["first-run-dark.png", "first-run-light.png", "made-from.json"])
        self.assertNotEqual(first["first-run-dark.png"], first["first-run-light.png"])
        with mock.patch.object(program_pages, "_take", side_effect=AssertionError("an unchanged program makes no new picture")):
            self.assertEqual(program_pages.screenshots(self.root, write=True), [])
        (self.shots / "first-run-dark.png").write_bytes(first["first-run-light.png"])
        self.assertEqual(program_pages.screenshots(self.root), ["first-run"])  # changed by hand
        self.assertEqual(program_pages.screenshots(self.root, write=True), ["first-run"])
        self.assertEqual(self.files(), first)
        with self.capture.open("ab") as program:
            program.write(b"\0")
        self.assertEqual(program_pages.screenshots(self.root), ["first-run"])
        self.assertEqual(program_pages.screenshots(self.root, look=True), [])  # it still draws the same
        program_pages.screenshots(self.root, write=True)
        after = self.files()
        self.assertEqual([n for n in first if first[n] != after[n]], ["made-from.json"])

    def test_screenshot_that_is_no_good_is_refused_by_name_and_nothing_is_written(self):
        before = self.files()
        for state, says in (("empty", "empty, light: the picture is empty"), ("plain", "plain, dark: the picture is of one colour"), ("cut", "cut, light: the picture is cut at its bottom edge"),
                            ("unsteady", "unsteady, light: the picture is another one each time"), ("nowhere", r"nowhere, dark: Sample-capture.exe has no such picture \(exit code 2\)")):
            with self.subTest(state):
                self.name("first-run", state)
                with self.assertRaisesRegex(program_pages.PageError, says):
                    program_pages.screenshots(self.root, write=True)
                self.assertEqual(self.files(), before)

    def test_screenshot_of_a_program_that_does_not_heed_what_it_is_asked_is_refused(self):
        before = self.files()
        for state, says in (("one-theme", "one-theme, dark: the picture is the same as that of one-theme, light"),
                            ("one-size", "one-size, light: is 400 by 300 at 200 percent and 400 by 300 at 100"),
                            ("dark-size", "^dark-size, dark: is 400 by 300 at 200 percent and 400 by 300 at 100$"),
                            ("twin", "twin, light: the picture is the same as that of first-run, light")):
            with self.subTest(state):
                self.name(*["first-run"][:state == "twin"], state)
                with self.assertRaisesRegex(program_pages.PageError, says):
                    program_pages.screenshots(self.root, write=True)
                self.assertEqual(self.files(), before)

    def test_screenshot_of_a_program_that_hangs_ends_with_it(self):
        self.name("stuck")
        with mock.patch.object(program_pages, "LONGEST", 4), self.assertRaisesRegex(program_pages.PageError, "stuck, light: Sample-capture.exe did not end within 4 seconds"):
            program_pages.screenshots(self.root, write=True)
        self.capture.unlink()  # Windows keeps the file of a program that still runs

    def test_screenshot_of_a_program_that_talks_much_is_taken(self):
        self.name("loud")
        self.assertEqual(program_pages.screenshots(self.root, write=True), ["loud"])

    def test_screenshot_runs_hidden_and_keeps_little_of_what_it_says(self):
        with mock.patch.object(program_pages.private_desktop, "run", return_value=mock.Mock(returncode=2)) as run, self.assertRaises(program_pages.PageError):
            program_pages._take(self.capture, "first-run", "dark")
        self.assertTrue(run.call_args.kwargs["force_private"])
        self.assertLessEqual(run.call_args.kwargs["max_output_bytes"], 1 << 20)
        self.assertRegex(run.call_args.args[0][-1], r"^[A-Za-z]:\\")  # over the file share of WSL a program can hold no file lock
        with mock.patch.object(program_pages.windows_capture, "_scratch_base_dir", return_value=None), \
                mock.patch.object(program_pages.windows_capture, "is_wsl", return_value=True), \
                self.assertRaisesRegex(program_pages.PageError, "first-run, dark: no folder for the picture"):
            program_pages._take(self.capture, "first-run", "dark")
        with mock.patch.object(Path, "mkdir", side_effect=OSError(28, "No space left on device")), \
                mock.patch.object(program_pages.windows_capture, "_scratch_base_dir", return_value=self.root) as place, \
                self.assertRaisesRegex(program_pages.PageError, "first-run, light: no folder for the picture: .*No space left"):
            program_pages._obeyed(self.capture, {("first-run", "light"): png([[1, 2], [3, 4]])}, {}, self.root)
        gone = subprocess.CalledProcessError(1, "wslpath")
        with mock.patch.object(program_pages.private_desktop, "_wsl_to_win", side_effect=gone), \
                mock.patch.object(program_pages.windows_capture, "_scratch_base_dir", return_value=self.root), \
                self.assertRaisesRegex(program_pages.PageError, "first-run, dark: no folder for the picture: .*wslpath"):
            program_pages._take(self.capture, "first-run", "dark")
        place.assert_called_once_with(self.root)  # the setting of the program's own repository goes first

    def test_screenshot_is_written_to_a_drive_of_windows(self):
        """A program that writes its picture under a file lock cannot do that on the network path of a Linux folder (Calculator, 2026-12-24)."""
        with mock.patch.object(program_pages.private_desktop, "run", return_value=mock.Mock(returncode=2)) as run, self.assertRaises(program_pages.PageError):
            program_pages._take(self.capture, "first-run", "dark")
        command = run.call_args.args[0]
        for path in (command[command.index("--out") + 1], run.call_args.kwargs["env"]["LOCALAPPDATA"]):
            self.assertRegex(path, r"^[A-Za-z]:\\")

    def test_screenshot_that_is_kept_is_held_to_the_same_rules(self):
        draw = lambda *square: png([[v for x in range(square[3]) for v in (square[:3] if 9 < x < 90 and 9 < y < 90 else (x % 256, y % 256, 9))] for y in range(square[3])], colour=2)  # noqa: E731
        good = {(n, t, s): draw(i * 40, j * 90, 7, s * 2 + 200) for i, n in enumerate(("one", "two")) for j, t in enumerate(program_pages.THEMES) for s in (200,)}
        good |= {(n, t, 100): draw(1, 2, 3, 300) for n in ("one", "two") for t in program_pages.THEMES}
        with mock.patch.object(program_pages, "_take", lambda capture, name, theme, scale=200, repository=None: good[name, theme, scale]):
            self.name("one", "two")
            program_pages.screenshots(self.root, write=True)
            kept = dict(good)
            self.name("one", "two", "three")
            good.update({("three", t, s): good["one", t, s] for t in program_pages.THEMES for s in (100, 200)})
            with self.assertRaisesRegex(program_pages.PageError, "three, light: the picture is the same as that of one, light"):  # one was not taken again
                program_pages.screenshots(self.root, write=True)
            self.name("one", "two")
            with self.capture.open("ab") as program:
                program.write(b"\0")
            self.assertEqual(program_pages.screenshots(self.root, look=True), [])
            good["two", "dark", 100] = b"no picture"
            with self.assertRaisesRegex(program_pages.PageError, "two, dark: the picture at 100 percent is not a PNG"):
                program_pages.screenshots(self.root, look=True)
            good.update(kept)
            bad = png([[9, 9, 9] * 600] * 600, colour=2)
            good["two", "dark", 200] = bad  # the program and the folder agree, and it is still no picture
            (self.shots / "two-dark.png").write_bytes(bad)
            with self.assertRaisesRegex(program_pages.PageError, "two, dark: the picture is of one colour"):
                program_pages.screenshots(self.root, look=True)

    @unittest.skipIf(os.name == "nt", "a link needs a right there")
    def test_screenshot_folder_that_leads_out_is_refused(self):
        outside = self.root.parent / "outside"
        shutil.move(self.shots, outside)
        self.shots.symlink_to(outside)
        before = {p.name: p.read_bytes() for p in outside.iterdir()}
        with self.assertRaisesRegex(program_pages.PageError, "docs/screenshots: leads out of the program"):
            program_pages.screenshots(self.root, write=True)
        self.assertEqual({p.name: p.read_bytes() for p in outside.iterdir()}, before)

    def test_screenshot_writing_that_stops_half_way_is_seen_and_made_again(self):
        real, done = program_pages._replace, []

        def full(path, data):
            if done:
                raise OSError(28, "No space left on device")
            done.append(real(path, data))
        with mock.patch.object(program_pages, "_replace", full), self.assertRaises(OSError):
            program_pages.screenshots(self.root, write=True)
        self.assertEqual(program_pages.screenshots(self.root), ["first-run"])
        self.assertEqual(program_pages.screenshots(self.root, write=True), ["first-run"])
        self.assertEqual(program_pages.screenshots(self.root), [])

    def test_screenshot_needs_the_capture_program(self):
        self.capture.unlink()
        with self.assertRaisesRegex(program_pages.PageError, "Sample-capture.exe: is not built"):
            program_pages.screenshots(self.root)
        self.name()
        self.assertEqual(program_pages.screenshots(self.root), [])


class Pictures(unittest.TestCase):
    """What is no picture of a window, whichever program wrote it."""

    def test_each_kind_of_damage_has_its_words(self):
        good = png([[v for x in range(200) for v in (x, y, 9)] for y in range(200)], colour=2)
        self.assertIsNone(png_look.fault(good))
        with mock.patch.object(png_look, "read", side_effect=AssertionError("looked at twice")):
            self.assertIsNone(png_look.fault(bytes(bytearray(good))))
        for says, data in (("is not a PNG", b"GIF89a"), ("ends too early", good[:33]), ("is cut short or damaged", good[:-20]), ("is cut short or damaged", good.replace(b"IDAT", b"IDAX")),
                           ("is of a kind", png([[0] * 800] * 200, bits=16)), ("is only 199 by 200", png([[1, 2, 3] * 199] * 200, colour=2)), ("is empty", png([[9, 9, 9, 0] * 200] * 200))):
            with self.subTest(says):
                self.assertIn(says, png_look.fault(data) or "nothing")

    def test_words_beside_the_pixels_are_refused(self):
        good = png([[v for x in range(200) for v in (x, y, 9)] for y in range(200)], colour=2)
        for kind in (b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"tIME"):
            body = b"Author\0a person"
            chunk = struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
            self.assertEqual(png_look.fault(good[:33] + chunk + good[33:]), f"carries words beside its pixels ({kind.decode()})")

    def test_what_is_cut_is_named_by_its_side(self):
        for side, stands in (("top", lambda x, y: y < 60 and x // 8 % 2), ("bottom", lambda x, y: y > 140 and x // 8 % 2),
                             ("left", lambda x, y: x < 60 and y // 8 % 2), ("right", lambda x, y: x > 140 and y // 8 % 2)):
            with self.subTest(side):
                rows = [[v for x in range(200) for v in ((0, 0, 0) if stands(x, y) else (255, 255, 240 + (x + y) % 9))] for y in range(200)]
                self.assertEqual(png_look.fault(png(rows, colour=2)), f"is cut at its {side} edge")


    def test_one_wide_control_that_is_cut_is_named_and_a_bar_is_not(self):
        ground = lambda x, y: (240, 240, 230 + (x + y) % 9)  # noqa: E731
        bottom, right = "is cut at its bottom edge", "is cut at its right edge"
        for stands, says in ((lambda x, y: 40 < x < 100 and y > 180, bottom), (lambda x, y: 40 < x < 121 and y > 180, bottom), (lambda x, y: 20 < x < 180 and y > 180, bottom),  # buttons
                             (lambda x, y: 40 < y < 121 and x > 150, right), (lambda x, y: y > 180, None),  # one at the side, and a status bar
                             *((lambda x, y, deep=deep: 40 < y < 81 and x >= 200 - deep, right) for deep in (60, 89, 90, 120, 170, 179, 180, 184, 190, 199)),  # one that is longer than half of the window
                             *((lambda x, y, deep=deep: 40 < x < 121 and y >= 200 - deep, bottom) for deep in (90, 120, 170, 180, 190, 199)),
                             (lambda x, y: y < 30 or 60 < x < 120, None), (lambda x, y: y == 30 or 60 < x < 120 and y > 30, None),  # a pane up to a bar, and up to a line
                             (lambda x, y: 40 < y < 81 and x >= 80 or 90 < x < 95 and 25 < y < 41, right),  # what stands beside it is no bar
                             (lambda x, y: 40 < y < 81, None), (lambda x, y: 60 < x < 120 and y != 90, "is cut at its top edge"),  # one that goes all the way, and two with a step of ground between
                             (lambda x, y: x < 60, None), (lambda x, y: x < 60 or x > 150, None),  # a pane at one side, and at both
                             (lambda x, y: x < 60 or x > 150 or (80 < x < 130 and 20 < y < 60), None),  # and something in the middle one
                             (lambda x, y: x == 70 or (40 < x < 121 and y > 180), bottom), (lambda x, y: x == 70 or (40 < x < 100 and y > 180), bottom),  # a line that goes into a button
                             (lambda x, y: x == 41 or (40 < x < 121 and y > 180), bottom), (lambda x, y: x == 120 or (20 < x < 121 and y > 180), bottom),  # and one along its side
                             (lambda x, y: x == 100, None), (lambda x, y: 60 < x < 140 and not (70 < x < 130 and 5 < y % 20 < 13), None)):  # a line alone, and a pane full of rows
            rows = [[v for x in range(200) for v in ((0, 90, 200) if stands(x, y) else ground(x, y))] for y in range(200)]
            self.assertEqual(png_look.fault(png(rows, colour=2)), says)


class Website(Program):
    """The site of a made-up program: every page, no dead link, and nothing of the program becomes markup."""

    def setUp(self):
        super().setUp()
        sample_program.make(self.root)

    def guide(self, name, text):
        path = self.root / f"docs/guide/{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def site(self):
        return program_pages.site(self.root, members=MEMBERS)

    def test_site_has_every_page_and_says_what_app_json_says(self):
        files = self.site()
        for name in ("index.html", "404.html", "docs/index.html", "docs/install.html", "docs/first-window.html", "docs/search.json", "sitemap.xml", "robots.txt", "social.png", "favicon.ico", "CNAME", "img/first-run-dark.png"):
            self.assertIn(name, files)
        home = files["index.html"]
        for said in ("<h1>Sample</h1>", PAGE["line"], "Starts in less than half a second", "No release yet", 'alt="The window of the sample with an empty page"', "https://impossibleos.co/", "git clone https://github.com/rizonesoft/Sample.git Sample"):
            self.assertIn(said, home)
        self.assertNotIn("releases/tag", home)
        self.assertNotIn("Not Public", home)
        self.assertIn('href="first-window.html#save"', files["docs/install.html"])
        self.assertIn('href="https://github.com/rizonesoft/Sample/blob/main/LICENSE"', files["docs/install.html"])
        self.assertEqual(files["CNAME"], "sample.impossibleos.co\n")
        self.assertNotIn("404", files["sitemap.xml"])
        for name in ("index.html", "docs/index.html", "docs/install.html", "docs/first-window.html"):  # each page says its own address
            self.assertIn(f'<link rel="canonical" href="https://sample.impossibleos.co/{name.removesuffix("index.html")}">', files[name])
        self.assertFalse([n for n, text in files.items() if isinstance(text, str) and re.search(r"\{\{\w+\}\}", text)])

    def test_site_shows_the_download_only_of_a_release(self):
        self.manifest["version"] = "1.2.3"
        self.save()
        self.assertIn('href="https://github.com/rizonesoft/Sample/releases/tag/v1.2.3">Download Sample', self.site()["index.html"])

    def test_site_without_a_guide_has_no_docs(self):
        shutil.rmtree(self.root / "docs/guide")
        files = self.site()
        self.assertFalse([n for n in files if n.startswith("docs/")])
        self.assertNotIn("Read the docs", files["index.html"])

    def test_site_search_knows_the_words_in_code_and_a_list_leads_to_the_right_page(self):
        self.guide("install", "# Start here\n\nWhat to do [first](#open-it).\n\n## Open it\n\nPress `Ctrl+F9` twice.\n")
        files = self.site()
        entry = next(e for e in json.loads(files["docs/search.json"]) if e["u"] == "install.html#open-it")
        self.assertEqual(entry["k"], "Ctrl+F9")
        self.assertIn('href="install.html#open-it"', files["docs/index.html"])

    def test_site_refuses_a_guide_that_names_a_version_that_is_not_out(self):
        self.guide("start", "# Start\n\nDownload version 1.2.0 first.\n")
        self.manifest["version"] = "1.2.0"
        self.save()
        self.site()
        self.manifest["page"]["unreleased"] = True
        self.save()
        for words in ("Download version 1.2.0 first.", r"Download 1\.2\.0 first.", "Download 1.*2*.0 first.", "Get [it](https://example.com/v1.2.0).",
                      "First.\n\n```\nget 1.2.0\n```", "First.\n\nWords <!-- 1.2.0 --> here.", "Get [it](https://example.com/v1%2E2%2E0)."):
            self.guide("start", f"# Start\n\n{words}\n")
            named = "docs/guide/start.md: names version 1.2.0, and app.json says that it is not out"
            with self.subTest(words):
                with self.assertRaisesRegex(program_pages.PageError, named):
                    self.site()
                self.assertEqual(program_pages.held_back(self.root, program_pages.facts(self.root)), [named])
        self.guide("start", "# Start\n\nFirst.\n\n<!-- 1.2.0 -->\n")
        self.site()
        self.manifest["page"]["address"] = None  # no website yet, and the guide is looked at all the same
        self.save()
        for words, found in (("Download 1.2.0.", True), ("Download it.\n\n  <!-- 1.2.0 -->", False), ("Python **1**1.2.0.", False), (f"Look.\n\n{PICTURE}Get 1\\.2\\.0", True)):
            self.guide("start", f"# Start\n\n{words}\n")
            self.assertEqual(any("start.md: names version" in fault for fault in program_pages.check(self.root, pictures=False, members=MEMBERS)[0]), found)
        self.guide("GettingStarted", "# Start\n\nDownload 1.2.0.\n")  # a name that a website would refuse
        self.assertEqual(program_pages.held_back(self.root, program_pages.facts(self.root))[:1], ["docs/guide/GettingStarted.md: names version 1.2.0, and app.json says that it is not out"])

    def test_site_refuses_a_guide_that_says_what_is_not_so(self):
        for text, says in (("```sh\npython SDK/tools/app_build.py . --quick\n```", ""), ("```sh\npython tools/app_build.py . --quick\n```", "tools/app_build.py has no --quick"),
                           ("See `docs/gone.md`.", "names docs/gone.md, which is not there"), ("Sample 9.9.9 is out.", "says Sample 9.9.9, and app.json says 0.0.0")):
            self.guide("first-window", f"# Keys\n\nEvery key.\n\n## Save\n\n{text}\n")
            with self.subTest(text):
                if not says:
                    self.site()
                    continue
                with self.assertRaisesRegex(program_pages.PageError, "docs/guide/first-window.md: " + re.escape(says)):
                    self.site()

    def test_site_of_two_programs_has_the_words_and_colours_of_each(self):
        one = self.site()
        self.manifest.update(name="Other", label="Another One", version="2.0.0")
        self.manifest["page"].update(line="It does something else entirely.", address="https://other.impossibleos.co/", repository="https://github.com/rizonesoft/Other")
        self.save()
        (self.root / "identity/icon-256.png").write_bytes(sample_program.picture(256, (20, 60, 220), (240, 240, 240)))
        for theme, ground in (("dark", (10, 30, 60)), ("light", (230, 240, 235))):  # its own pictures
            (self.root / f"docs/screenshots/first-run-{theme}.png").write_bytes(sample_program.picture(256, (20, 60, 220), ground))
        two = self.site()
        self.assertEqual(set(one), set(two))
        hero = lambda files: re.search(r'(?s)<section class="hero">.*?</section>', files["index.html"])[0]  # noqa: E731
        for theme in ("dark", "light"):
            path = f"img/first-run-{theme}.png"
            self.assertIn(path, hero(one))
            self.assertIn(path, hero(two))
            self.assertEqual(two[path], (self.root / f"docs/screenshots/first-run-{theme}.png").read_bytes())
            self.assertNotEqual(one[path], two[path])
        self.assertNotEqual(one["icon.png"], two["icon.png"])
        for name, text in two.items():
            if name.endswith((".html", ".xml", ".txt")) or name == "CNAME":
                self.assertNotRegex(text, "(?i)sample[.]impossibleos|rizonesoft/Sample|<title>[^<]*Sample")
        self.assertNotEqual(one["style.css"], two["style.css"])
        self.assertIn("releases/tag/v2.0.0", two["index.html"])

    def test_site_shows_markup_of_a_program_as_text(self):
        self.manifest["page"]["highlights"] = ["It says {{label}} and that is all"]
        self.save()
        self.guide("install", "# A <script>x()</script> title\n\nA <img src=x onerror=y> lead.\n\n<script>z()</script>\n\n<iframe src='https://bad.example/'></iframe>\n")
        files = self.site()
        for name in ("docs/install.html", "docs/index.html", "docs/first-window.html"):
            for bad in ("<script>x", "<script>z", "<img src=x", "<iframe"):
                self.assertNotIn(bad, files[name])
        self.assertIn("&lt;script&gt;z()", files["docs/install.html"])
        self.assertIn("It says {{label}} and that is all", files["index.html"])

    def test_site_shows_the_pictures_of_a_guide_and_not_its_comments(self):
        def picture(name="first-run", folder="../screenshots", other=None, alt="A &quot;first&quot; run"):
            return (f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="{folder}/{name}-dark.png">\n'
                    f'  <source media="(prefers-color-scheme: light)" srcset="{folder}/{name}-light.png">\n'
                    f'  <img alt="{alt}" src="{folder}/{other or name}-light.png" width="60%">\n</picture>\n')
        start = "<!-- of a tool -->\n# Start here\n\nWhat to do first.\n\n"
        self.guide("start", f"{start}## Open it\n<!-- where\nit is from -->\n\nBefore.\n\n{picture()}\nAfter.\n\n```\n<!-- shown -->\n{picture()}```\n")
        files = self.site()
        page = files["docs/start.html"]
        for name, theme in (("day", "light"), ("night", "dark")):
            self.assertEqual(page.count(f'<img class="{name}" src="../img/first-run-{theme}.png" alt="A &quot;first&quot; run" width="240" height="240" loading="lazy">'), 1)
            self.assertIn(f"img/first-run-{theme}.png", files)
        self.assertLess(page.index("Before."), page.index("<figure"))
        self.assertLess(page.index("<figure"), page.index("After."))
        self.assertNotIn("of a tool", page)
        self.assertNotIn("it is from", page)
        self.assertIn("&lt;!-- shown --&gt;", page)
        self.assertIn("&lt;picture&gt;", page)
        for body in (picture(folder="https://bad.example"), picture(folder="../../identity"), picture(other="second"), picture(alt="a&quot; b" + '" onload="x()')):
            with self.subTest(body):  # any other markup is text, as before
                self.guide("start", start + body)
                page = self.site()["docs/start.html"]
                self.assertNotIn("<figure", page)
                self.assertIn("&lt;picture&gt;", page)
        self.guide("start", start + "<pre>text</pre>\n" + picture("first-run") + "\nBeside.\n")
        page = self.site()["docs/start.html"]
        self.assertIn("<figure", page)
        self.assertNotRegex(page, "picture[0-9a-f]{24}")
        for body, shown, hidden in (
                ("<!-- note --> Words [x](install.md).\n\nMore.\n\n<!-- end -->", ("Words", "More."), ()),
                ("<!--\n```\nsecret\n```\n-->\n\nAfter.", ("After.",), ("secret",)),
                ("  ~~~\n  <!-- kept -->\n  ~~~", ("&lt;!-- kept --&gt;",), ()),
                ("```\n<!-- kept -->", ("&lt;!-- kept --&gt;",), ()),
                ("  <!-- secret -->\n\nAfter.", ("After.",), ("secret",)),
                ("<!-- Sample 0.0.1, `tools/secret.py` -->\n\nAfter.", ("After.",), ("secret",)),
                ("- <!-- shown -->", ("&lt;!-- shown --&gt;",), ()),
                ("```program-picture \u00b2\nkept\n```", ("kept",), ("<figure",))):
            with self.subTest(body):
                self.guide("start", start + body + "\n")
                page = self.site()["docs/start.html"]
                for words in shown:
                    self.assertIn(words, page)
                for words in hidden:
                    self.assertNotIn(words, page)
        self.guide("start", start + picture() + "What it shows.\n\n" + picture("first-run") + picture("first-run") + "\n")
        page = self.site()["docs/start.html"]
        self.assertEqual(page.count("<figure"), 3)
        self.guide("start", start + picture() + "Words.\n" + picture("first-run"))
        self.assertRegex(self.site()["docs/start.html"], r"(?s)</figure>\s*<p>Words.</p>\s*<figure")
        self.guide("start", start + picture() + "Use `<!-- kept -->` here.\n")
        self.assertIn("Use <code>&lt;!-- kept --&gt;</code> here.", self.site()["docs/start.html"])
        self.guide("start", start + "<!-- note --> ```html\n\n" + picture("first-run") + "\n```\n")
        with self.assertRaisesRegex(program_pages.PageError, "a picture stands where a page cannot show it"):
            self.site()
        self.assertIn("<p>What it shows.</p>", page)
        self.guide("start", start + "<div>\n```\n\n" + picture("first-run") + "```\n")
        page = self.site()["docs/start.html"]
        self.assertEqual((page.count("<figure"), page.count("&lt;picture&gt;")), (0, 1))
        self.assertNotRegex(page, "picture[0-9a-f]{24}")
        self.guide("start", "# Start\n\n" + picture("first-run") + "\n\nWords.\n")
        with self.assertRaisesRegex(program_pages.PageError, "must begin with a title and one paragraph"):
            self.site()
        for body in ("Lead [x][ref].\n<!-- note -->\n[ref]: gone.md", "<!-- note --> [x](gone.md)", "<div>\n[x](gone.md)\n</div>", "<div>\n[x][ref]\n</div>\n\n[ref]: gone.md"):
            self.guide("start", start + body + "\n")
            with self.subTest(body), self.assertRaisesRegex(program_pages.PageError, "leads nowhere: gone.md"):
                self.site()
        self.guide("start", start + picture("gone"))
        with self.assertRaisesRegex(program_pages.PageError, "docs/screenshots/gone-light.png: missing, and a page shows it"):
            self.site()

    @unittest.skipIf(os.name == "nt", "a link to a folder needs a right of its own there")
    def test_site_refuses_guides_from_outside(self):
        other = self.root.parent / "elsewhere"
        shutil.move(self.root / "docs/guide", other)
        self.addCleanup(shutil.rmtree, other, True)
        (self.root / "docs/guide").symlink_to(other, target_is_directory=True)
        with self.assertRaisesRegex(program_pages.PageError, "docs/guide/.*: .*a file of the program itself"):
            self.site()

    def test_the_first_picture_fits_a_window(self):
        for theme in ("light", "dark"):
            (self.root / f"docs/screenshots/first-run-{theme}.png").write_bytes(png([[v for x in range(800) for v in (x % 256, y % 256, 9)] for y in range(2000)], colour=2))
        self.assertIn('width="224" height="560"', self.site()["index.html"])

    def test_a_picture_is_never_shown_larger_than_the_window_was(self):
        for size, width in ((480, "240"), (1656, "828"), (1700, "100%")):
            for theme in ("light", "dark"):
                (self.root / f"docs/screenshots/first-run-{theme}.png").write_bytes(png([[0, 0, 0] * size], colour=2))
            self.assertIn(f'first-run-light.png" width="{width}">', program_pages.parts(program_pages.facts(self.root), MEMBERS)["screenshots"])

    def test_site_refuses_what_leads_nowhere_or_out(self):
        good = "# Start here\n\nWhat to do first.\n\n"
        for body, says in (("[x](gone.md)", "leads nowhere: gone.md"), ("[x](first-window.md#gone)", "no such part: first-window.html#gone"), ("[x](../../../../etc/passwd)", "leads nowhere"),
                           ("[x](http://plain.example/)", "no link a page may have"), ("![x](https://bad.example/x.png)", "loads from another host: https://bad.example/x.png"),
                           ("![x](gone.png)", "leads nowhere: gone.png")):
            with self.subTest(body):
                self.guide("install", good + body + "\n")
                with self.assertRaisesRegex(program_pages.PageError, re.escape(says)):
                    self.site()
        self.guide("install", good)
        (self.root / "docs/screenshots/first-run-dark.png").write_bytes(b"a picture")
        with self.assertRaisesRegex(program_pages.PageError, "first-run-dark.png: the picture is not a PNG"):
            self.site()

    @unittest.skipIf(os.name == "nt", "Windows makes a link only for an administrator")
    def test_site_takes_no_file_from_outside_the_program(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        for name, says in (("identity", "identity/icon-256.png: missing, or outside the program"), ("docs/guide", "docs/guide/first-window.md: .*a file of the program itself")):
            with self.subTest(name):
                folder, moved = self.root / name, outside / Path(name).name
                folder.rename(moved)
                folder.symlink_to(moved, target_is_directory=True)
                try:
                    with self.assertRaisesRegex(program_pages.PageError, says):
                        self.site()
                finally:
                    folder.unlink()
                    moved.rename(folder)
        (outside / "private.png").write_bytes(b"not for anybody")
        (self.root / "identity/social-preview.png").symlink_to(outside / "private.png")
        self.assertNotIn(b"not for anybody", self.site().values())

    def test_site_gives_a_name_with_quotes_whole_to_who_links_it(self):
        self.manifest["label"] = 'Sample "Pro"'
        self.save()
        self.assertIn('property="og:title" content="Sample &quot;Pro&quot;"', self.site()["index.html"])

    def test_site_shows_an_example_that_names_another_host_and_refuses_a_page_that_loads_one(self):
        self.guide("install", "# Start here\n\nWhat to do first.\n\nWrite `url(https://example.org/font)`:\n\n```\n@import \"https://example.org/x.css\"\n```\n")
        self.assertIn("url(https://example.org/font)", self.site()["docs/install.html"])
        for text in ('<p style="background:url(https://bad.example/x)">x</p>', "<style>p{background:url(https://bad.example/x)}</style>", '<script src="https://bad.example/x.js"></script>'):
            with self.subTest(text):
                said = []
                page = mock.Mock(files={"index.html": text}, address="https://sample.impossibleos.co/", fault=said.append)
                program_site.Site.check(page)
                self.assertRegex("".join(said), "loads from another host: https://bad.example/x")

    def test_site_of_a_guide_whose_name_ends_in_index_has_its_own_address(self):
        self.guide("reindex", "# Index it again\n\nWhen the list is old.\n")
        files = self.site()
        self.assertIn('<link rel="canonical" href="https://sample.impossibleos.co/docs/reindex.html">', files["docs/reindex.html"])
        self.assertIn("<loc>https://sample.impossibleos.co/docs/reindex.html</loc>", files["sitemap.xml"])
        self.assertIn("<loc>https://sample.impossibleos.co/docs/</loc>", files["sitemap.xml"])

    def test_site_stands_at_the_root_of_its_host(self):
        self.manifest["page"]["address"] = "https://example.org/tools/"
        self.save()
        with self.assertRaisesRegex(program_pages.PageError, "stands at the root of its host, and not at https://example.org/tools/"):
            self.site()

    def test_site_search_knows_what_stands_before_the_first_heading(self):
        self.guide("short", "# Look inside\n\nFor who builds it.\n\nPress `F12` to inspect.\n")
        entry = next(e for e in json.loads(self.site()["docs/search.json"]) if e["u"] == "short.html")
        self.assertEqual((entry["k"], "Press F12 to inspect." in entry["x"]), ("F12", True))

    def test_site_that_gets_its_first_guide_replaces_the_one_without(self):
        out, held = self.root.parent / "grown", self.root.parent / "held"
        (self.root / "docs/guide").rename(held)
        program_site.write(self.site(), out)
        held.rename(self.root / "docs/guide")
        program_site.write(self.site(), out)
        self.assertTrue((out / "docs/index.html").is_file())

    def test_site_takes_its_colour_from_the_icon_and_stays_readable(self):
        red = self.site()["style.css"]
        blue = png([[v for x in range(240) for v in (20, 60, 220)] for _ in range(240)], colour=2)
        (self.root / "identity/icon-256.png").write_bytes(blue)
        self.assertNotEqual(self.site()["style.css"], red)
        for colour in ((255, 240, 0), (0, 0, 40), (255, 255, 255), (200, 30, 40), (0, 255, 160), (128, 128, 128)):
            said = {k: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for k, v in program_site.theme(colour).items()}
            for text, grounds in (("light", ((255, 255, 255), (245, 248, 253), said["light_ground"])), ("dark", ((10, 15, 28), (20, 30, 51), said["dark_ground"]))):
                for ground in grounds:
                    self.assertGreaterEqual(program_site.contrast(said[text], ground), 4.5, (colour, text, ground))

    def test_site_is_written_whole_and_never_over_something_else(self):
        out = self.root.parent / "out"
        run = lambda *more: subprocess.run([sys.executable, str(ROOT / "tools/program_pages.py"), "site", str(self.root), *more], capture_output=True, text=True)  # noqa: E731
        self.assertEqual(run("--out", str(out)).returncode, 0)
        (out / "old.html").write_text("old", encoding="utf-8")
        self.assertEqual(run("--out", str(out)).returncode, 0)
        self.assertFalse((out / "old.html").exists())
        self.assertEqual(run("--check").returncode, 0)
        (out / "sitemap.xml").unlink()
        self.assertIn("holds something else than a site", run("--out", str(out)).stderr)
        (out / "sitemap.xml").write_text("<loc>https://other.impossibleos.co/</loc>", encoding="utf-8")
        self.assertIn("holds something else than a site", run("--out", str(out)).stderr)  # the site of another program
        ours = "<loc>https://sample.impossibleos.co/</loc><loc>old</loc>"
        (out / "sitemap.xml").write_text(ours, encoding="utf-8")
        before, real = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}, Path.rename

        def held(path, to):  # the old site has moved away, and the new one cannot take its place
            if Path(to) == out and not (path / "sitemap.xml").read_text(encoding="utf-8") == ours:
                raise PermissionError(13, "in use")
            return real(path, to)
        with mock.patch.object(Path, "rename", held), self.assertRaises(PermissionError):
            program_site.write({"index.html": "new", "sitemap.xml": "<loc>https://sample.impossibleos.co/</loc>"}, out)
        self.assertEqual({p: p.read_bytes() for p in out.rglob("*") if p.is_file()}, before)
        self.assertEqual([p.name for p in out.parent.iterdir() if p.name.startswith("out.")], [])
        self.assertTrue((out / "index.html").exists())
        self.assertEqual(run().returncode, 2)

    def test_what_the_publishing_job_is_given_is_enough_to_compare_the_site(self):
        text = (ROOT / ".github/workflows/program-site.yml").read_text(encoding="utf-8")
        listed = re.search(r"name: site\n\s+path: \|\n((?:\s+\S+\n)+?)\n", text)[1].split()
        self.assertIn("_site", listed)
        for name in listed[1:]:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name.removeprefix("SDK/"), self.root / name)
        done = subprocess.run([sys.executable, "-B", str(self.root / "SDK/tools/site/live.py"), "--help"], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_site_workflow_publishes_only_from_a_program_and_only_to_pages(self):
        text = (ROOT / ".github/workflows/program-site.yml").read_text(encoding="utf-8")
        build, deploy = text.split("\n  deploy:\n")
        self.assertNotIn("write", re.sub(r"(?m)^ *#.*$|\.write\(", "", build))
        self.assertEqual(re.findall(r"(\S+): write", deploy), ["pages", "id-token"])
        self.assertIn("github.repository != 'rizonesoft/ImpossibleSDK' && github.ref == 'refs/heads/main'", deploy)
        self.assertNotIn("secrets", text)

    def test_site_workflow_publishes_the_commit_that_passed_or_nothing(self):
        text = (ROOT / ".github/workflows/program-site.yml").read_text(encoding="utf-8")
        self.assertIn("          PASSED: ${{ inputs.commit }}\n", text)
        self.assertIn("\n  group: program-site-${{ github.ref }}\n", text)
        self.assertIn("      commit: ${{ steps.program.outputs.checked }}\n", text)
        script = textwrap.dedent(text.split("python3 - <<'PY'\n")[1].split("          PY\n")[0])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "program"
            root.mkdir()
            git = lambda *command: subprocess.run(["git", "-C", str(root), "-c", "user.name=a", "-c", "user.email=a@b", *command], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q")
            (root / "app.json").write_text(json.dumps({"page": {"address": "https://sample.example/"}}), encoding="utf-8")
            (root / "sdk.json").write_text(json.dumps({"commit": "a" * 40}), encoding="utf-8")
            git("add", "-A")
            git("commit", "-qm", "one")
            head = git("rev-parse", "HEAD")
            for passed, address in (("", "https://sample.example/"), (head, "https://sample.example/"), ("b" * 40, "")):
                out = Path(folder) / "out"
                out.write_text("", encoding="utf-8")
                subprocess.run([sys.executable, "-c", script], cwd=folder, env={**os.environ, "PASSED": passed, "GITHUB_OUTPUT": str(out)}, check=True, capture_output=True)
                self.assertEqual(out.read_text(encoding="utf-8"), f"address={address}\ncommit={'a' * 40}\nchecked={head}\n")

    @unittest.skipIf(os.name == "nt", "the step runs in the shell of a Linux runner")
    def test_site_workflow_publishes_nothing_once_main_has_moved_on(self):
        workflow = (ROOT / ".github/workflows/program-site.yml").read_text(encoding="utf-8")
        self.assertIn("  group: program-site-${{ github.ref }}\n  queue: max\n", workflow)
        deploy = workflow.split("\n  deploy:\n")[1]
        ask, publish = deploy.split("      - id: deployment\n")
        self.assertIn("        id: newest\n        env:\n          CHECKED: ${{ needs.build.outputs.commit }}\n", ask)
        self.assertTrue(publish.startswith("        if: steps.newest.outputs.is == 'yes'\n        uses: actions/deploy-pages@"))
        self.assertIn("    if: needs.deploy.outputs.published != ''\n", publish)
        script = textwrap.dedent(ask.split("        run: |\n")[1])
        with tempfile.TemporaryDirectory() as folder:
            git = lambda *command: subprocess.run(["git", "-C", folder, "-c", "user.name=a", "-c", "user.email=a@b", *command], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q", "-b", "main")
            git("commit", "-q", "--allow-empty", "-m", "passed")
            passed, out = git("rev-parse", "HEAD"), Path(folder) / "out"

            def step(commit, repository=folder):
                out.write_text("", encoding="utf-8")
                code = subprocess.run(["bash", "-eo", "pipefail", "-c", script], env={**os.environ, "CHECKED": commit, "REPOSITORY": repository, "GITHUB_OUTPUT": str(out)}, capture_output=True).returncode
                return code, out.read_text(encoding="utf-8")
            self.assertEqual((step(passed), step("")), ((0, "is=yes\n"), (0, "")))
            git("commit", "-q", "--allow-empty", "-m", "newer")  # while the site of the first was built
            self.assertEqual((step(passed), step("")), ((0, ""), (0, "")))
            code, said = step(passed, folder + "/none")  # GitHub gave no answer
            self.assertEqual((code != 0, said), (True, ""))
            # The live look: a difference counts, unless a newer commit is on its way.
            look = textwrap.dedent(publish.split("        run: |\n")[1])
            tool = Path(folder) / "SDK/tools/site/live.py"
            tool.parent.mkdir(parents=True)
            newest = git("rev-parse", "HEAD")
            for same, commit, repository, right in ((0, newest, folder, True), (3, newest, folder, False), (3, passed, folder, True), (3, "", folder, False), (3, passed, folder + "/none", False), (1, passed, folder, False), (2, passed, folder, False)):
                tool.write_text(f"raise SystemExit({same})", encoding="utf-8")
                code = subprocess.run(["bash", "-eo", "pipefail", "-c", look], cwd=folder, env={**os.environ, "CHECKED": commit, "REPOSITORY": repository, "ADDRESS": "x"}, capture_output=True).returncode
                self.assertEqual(code == 0, right, (same, commit, repository))

    def test_building_page_is_published_linked_and_indexed(self):
        (self.root / "docs/building.md").write_text("# Building\n\nBuild on Windows or WSL, or see [Start](guide/start.md).\n\n## Steps\n\n```sh\npython3 ../SDK/tools/app_build.py . --no-test\n```\n", encoding="utf-8")
        self.guide("start", "# Start\n\nRead [Building](../building.md) first.\n")
        files = self.site()
        self.assertIn("docs/building.html", files)
        self.assertIn('href="building.html"', files["docs/start.html"])
        self.assertIn('href="start.html"', files["docs/building.html"])
        self.assertIn('href="docs/building.html"', files["index.html"])
        self.assertIn("docs/building.md", files["docs/building.html"])
        self.assertTrue(any(e["u"] == "building.html" for e in json.loads(files["docs/search.json"])))
        self.assertIn('id="q-status"', files["index.html"])
        self.assertIn('id="q-retry"', files["index.html"])
        self.assertIn('aria-keyshortcuts="/ Control+k Meta+k"', files["index.html"])
        self.assertIn("delete document.documentElement.dataset.theme", files["index.html"])

    @unittest.skipIf(os.name == "nt", "Windows makes a link only for an administrator")
    def test_site_refuses_symlinks(self):
        real_shot = self.root / "docs/screenshots/first-run-light.png"
        self.assertTrue(real_shot.is_file(), f"missing fixture screenshot: {real_shot}")
        copy = self.root / "docs/screenshots/real-first-run-light.png"
        copy.write_bytes(real_shot.read_bytes())
        real_shot.unlink()
        os.symlink(copy, real_shot)
        with self.assertRaises(program_pages.PageError):
            self.site()
        real_shot.unlink()
        copy.rename(real_shot)
        # Symlinked guide file must be refused without reading the target.
        secret = self.root.parent / "secret.md"
        secret.write_text("# Secret\n\nDo not read.\n", encoding="utf-8")
        guide_link = self.root / "docs/guide/secret.md"
        os.symlink(secret, guide_link)
        real_read_text = Path.read_text
        read_paths = []

        def spy_read(path, *args, **kwargs):
            read_paths.append(Path(path))
            return real_read_text(path, *args, **kwargs)
        with mock.patch.object(Path, "read_text", spy_read), self.assertRaises(program_pages.PageError):
            self.site()
        self.assertNotIn(guide_link, read_paths)
        self.assertNotIn(secret, read_paths)
        guide_link.unlink()
        secret.unlink()
        # Escaping symlink ancestor inside program (including build/../site) must be caught before collapsing '..'.
        outside_dir = self.root.parent / "escaped-build"
        outside_dir.mkdir(exist_ok=True)
        build_link = self.root / "build"
        os.symlink(outside_dir, build_link)
        for bad_out in (build_link / "site", build_link / ".." / "site"):
            with mock.patch.object(sys, "argv", ["program_pages.py", "site", str(self.root), "--out", str(bad_out)]), \
                    self.assertRaises(SystemExit):
                program_pages.main()
        self.assertFalse((outside_dir / "site").exists())
        build_link.unlink()
        out_link = self.root.parent / "site-link"
        target_dir = self.root.parent / "site-real"
        target_dir.mkdir(exist_ok=True)
        os.symlink(target_dir, out_link)
        with self.assertRaisesRegex(program_site.SiteError, "symlink"):
            program_site.write({"index.html": "x", "sitemap.xml": "<loc>https://sample.impossibleos.co/</loc>"}, out_link)
        out_link.unlink()

    def test_site_refuses_out_of_boundary_outputs_and_collisions(self):
        outside = self.root.parent / "outside-site"
        with self.assertRaisesRegex(program_site.SiteError, "outside"):
            program_site.write({"index.html": "x", "sitemap.xml": "<loc>https://sample.impossibleos.co/</loc>"}, outside, boundary=self.root)
        # Colliding docs/guide/building.md and docs/building.md must raise explicitly.
        self.guide("building", "# Guide Building\n\nInside guide.\n")
        (self.root / "docs/building.md").write_text("# Root Building\n\nAt root.\n", encoding="utf-8")
        with self.assertRaisesRegex(program_pages.PageError, "collides"):
            self.site()
        (self.root / "docs/guide/building.md").unlink()
        (self.root / "docs/building.md").unlink()
        # --check --audit must be rejected cleanly.
        with mock.patch.object(sys, "argv", ["program_pages.py", "site", str(self.root), "--check", "--audit"]), \
                self.assertRaises(SystemExit) as raised:
            program_pages.main()
        self.assertEqual(raised.exception.code, 2)

    def test_site_recover_restores_backup_and_preserves_prior_on_disk_or_audit_failure(self):
        out = self.root.parent / "recoverable"
        first = {"index.html": "good", "sitemap.xml": "<loc>https://sample.impossibleos.co/</loc>"}
        origin = "<loc>https://sample.impossibleos.co/"
        program_site.write(first, out)
        # Empty backup left behind is cleaned automatically; empty out is never moved into backup.
        backup = program_site._backup_of(out)
        backup.mkdir()
        self.assertFalse(program_site.recover(out, expected_origin=origin))
        self.assertFalse(backup.exists())
        # Two different site origins with recover(out) (no expected_origin) must conflict safely.
        other_site = self.root.parent / "other-site"
        other_backup = program_site._backup_of(other_site)
        program_site.write({"index.html": "other", "sitemap.xml": "<loc>https://other.impossibleos.co/</loc>"}, other_site)
        program_site.write(first, other_backup)
        with self.assertRaisesRegex(program_site.SiteError, "conflicts with backup"):
            program_site.recover(other_site)
        self.assertEqual((other_site / "index.html").read_text(encoding="utf-8"), "other")
        self.assertTrue((other_backup / "index.html").is_file())
        shutil.rmtree(other_backup)
        # Unrelated backup alongside unrelated out must never be deleted or overwritten.
        unrelated = self.root.parent / "unrelated"
        unrelated.mkdir()
        (unrelated / "keep.txt").write_text("user data", encoding="utf-8")
        unrelated_prev = program_site._backup_of(unrelated)
        unrelated_prev.mkdir()
        (unrelated_prev / "prev.txt").write_text("manual backup", encoding="utf-8")
        with self.assertRaisesRegex(program_site.SiteError, "does not belong"):
            program_site.recover(unrelated, expected_origin=origin)
        self.assertEqual((unrelated / "keep.txt").read_text(encoding="utf-8"), "user data")
        self.assertEqual((unrelated_prev / "prev.txt").read_text(encoding="utf-8"), "manual backup")
        # Simulate crash between renaming out -> .prev and new -> out.
        out.rename(backup)
        self.assertFalse(out.exists())
        self.assertTrue(program_site.recover(out, expected_origin=origin))
        self.assertEqual((out / "index.html").read_text(encoding="utf-8"), "good")
        # Matching backup alongside unrelated non-empty out leaves both intact.
        out.rename(backup)
        out.mkdir()
        (out / "other.txt").write_text("keep me", encoding="utf-8")
        with self.assertRaisesRegex(program_site.SiteError, "conflicts with backup"):
            program_site.recover(out, expected_origin=origin)
        self.assertEqual((out / "other.txt").read_text(encoding="utf-8"), "keep me")
        self.assertTrue((backup / "index.html").is_file())
        shutil.rmtree(out)
        self.assertTrue(program_site.recover(out, expected_origin=origin))
        # Disk exhaustion during staging leaves previous site untouched.
        with mock.patch.object(Path, "write_bytes", side_effect=OSError(28, "No space left")), self.assertRaises(OSError):
            program_site.write({"index.html": "new", "sitemap.xml": "<loc>https://sample.impossibleos.co/</loc>"}, out)
        self.assertEqual((out / "index.html").read_text(encoding="utf-8"), "good")
        # Destination change outside sitemap.xml during staging/audit prevents promote() from overwriting it.
        state = {}
        staged = program_site.stage({"index.html": "new", "sitemap.xml": "<loc>https://sample.impossibleos.co/</loc>"}, out, _state=state)
        (out / "index.html").write_text("edited by user", encoding="utf-8")
        with self.assertRaisesRegex(program_site.SiteError, "destination changed"):
            program_site.promote(staged, out, **state)
        self.assertEqual((out / "index.html").read_text(encoding="utf-8"), "edited by user")
        self.assertFalse(staged.exists())
        (out / "index.html").write_text("good", encoding="utf-8")
        # Restore sharing violation during promote() propagates while keeping backup intact for recover().
        real_rename = Path.rename

        def fail_both(path, to):
            if Path(path) == backup or (Path(to) == out and Path(path) != backup):
                raise PermissionError(13, "sharing violation")
            return real_rename(path, to)
        with mock.patch.object(Path, "rename", fail_both), self.assertRaises(PermissionError):
            program_site.write({"index.html": "new", "sitemap.xml": "<loc>https://sample.impossibleos.co/</loc>"}, out)
        self.assertTrue(backup.exists())
        self.assertTrue(program_site.recover(out, expected_origin=origin))
        self.assertEqual((out / "index.html").read_text(encoding="utf-8"), "good")
        # Failed --audit must leave prior site bytes untouched.
        with mock.patch.object(program_pages.subprocess, "run", return_value=subprocess.CompletedProcess(["node"], 1)), \
                mock.patch.object(sys, "argv", ["program_pages.py", "site", str(self.root), "--out", str(out), "--audit"]), \
                self.assertRaises(SystemExit) as raised:
            program_pages.main()
        self.assertIn("audit failed", str(raised.exception))
        self.assertEqual((out / "index.html").read_text(encoding="utf-8"), "good")
        self.assertEqual([p.name for p in out.parent.iterdir() if p.name.startswith("recoverable.")], [])
        # A directory with a matching sitemap.xml plus an unrelated file must be refused intact.
        mixed = self.root.parent / "mixed-site"
        program_site.write(first, mixed)
        (mixed / "keep.txt").write_text("user work", encoding="utf-8")
        with self.assertRaisesRegex(program_site.SiteError, "something else"):
            program_site.write({"index.html": "new", "sitemap.xml": "<loc>https://sample.impossibleos.co/</loc>"}, mixed)
        self.assertEqual((mixed / "keep.txt").read_text(encoding="utf-8"), "user work")
        self.assertEqual((mixed / "index.html").read_text(encoding="utf-8"), "good")
        self.assertEqual((mixed / "sitemap.xml").read_text(encoding="utf-8"), first["sitemap.xml"])
        # A mixed backup alongside a valid site must be refused without deleting either directory.
        mixed_prev = program_site._backup_of(out)
        program_site.write(first, mixed_prev)
        (mixed_prev / "keep-prev.txt").write_text("user backup", encoding="utf-8")
        with self.assertRaisesRegex(program_site.SiteError, "does not belong"):
            program_site.recover(out, expected_origin=origin)
        self.assertEqual((mixed_prev / "keep-prev.txt").read_text(encoding="utf-8"), "user backup")
        self.assertEqual((mixed_prev / "sitemap.xml").read_text(encoding="utf-8"), first["sitemap.xml"])
        self.assertEqual((out / "index.html").read_text(encoding="utf-8"), "good")
        shutil.rmtree(mixed_prev)
        # Directory enumeration errors in os.walk must propagate instead of bypassing ownership/snapshot checks.
        def failing_walk(_top, followlinks=False, onerror=None):
            err = PermissionError(13, "denied")
            if onerror:
                onerror(err)
            return iter(())
        with mock.patch.object(program_site.os, "walk", failing_walk):
            with self.assertRaises(PermissionError):
                program_site._is_site(out, origin)
            with self.assertRaises(PermissionError):
                program_site._snapshot(out)
        # _lock_out must not call unlock when locking itself fails (preserving the original OSError).
        if os.name == "nt":
            import msvcrt
            calls = []

            def fake_lock(_fd, mode, _n):
                calls.append(mode)
                if mode == msvcrt.LK_LOCK:
                    raise OSError(36, "Resource deadlock avoided")
            with mock.patch.object(msvcrt, "locking", fake_lock), self.assertRaises(OSError) as err:
                with program_site._lock_out(self.root.parent / "lock-fail"):
                    pass
            self.assertEqual(err.exception.errno, 36)
            self.assertEqual(calls, [msvcrt.LK_LOCK])
        else:
            import fcntl
            calls = []

            def fake_flock(_fd, op):
                calls.append(op)
                if op == fcntl.LOCK_EX:
                    raise OSError(36, "Resource deadlock avoided")
            with mock.patch.object(fcntl, "flock", fake_flock), self.assertRaises(OSError) as err:
                with program_site._lock_out(self.root.parent / "lock-fail"):
                    pass
            self.assertEqual(err.exception.errno, 36)
            self.assertEqual(calls, [fcntl.LOCK_EX])


class Drift(Program):
    """What the pages say and what the program is may part ways: each difference is named, and no answer is no pass."""

    def setUp(self):
        super().setUp()
        sample_program.make(self.root)
        self.members = [*MEMBERS]
        self.real_family = program_pages.family
        listed = mock.patch.object(program_pages, "family", lambda *_: self.members)  # the repair reads the real list
        listed.start()
        self.addCleanup(listed.stop)
        program_pages.readme(self.root, write=True, members=MEMBERS)
        self.about = {"description": PAGE["line"], "homepage": PAGE["address"], "topics": ["windows", "sample"]}
        self.live = {name: data if isinstance(data, bytes) else data.encode() for name, data in program_pages.site(self.root, members=MEMBERS).items()}
        self.elsewhere = {}

    def get(self, url, token=None):
        if url.startswith("https://api.github.com/"):
            return 200, json.dumps(self.about).encode()
        if not url.startswith(PAGE["address"]):
            return self.elsewhere.get(url, 200), b""
        name = url.removeprefix(PAGE["address"]).partition("?")[0]
        name = "404.html" if name.startswith("nothing-is-here") else name + "index.html" if name in ("", "docs/") else name
        return (404 if name == "404.html" else 200), self.live[name]

    def look(self, **more):
        return program_pages.check(self.root, pictures=False, online=True, members=self.members, get=more.pop("get", self.get))

    def test_nothing_is_found_where_nothing_is_wrong(self):
        self.assertEqual(self.look(), ([], []))

    def test_each_difference_is_named(self):
        text = self.text()
        (self.root / "README.md").write_text(text.replace("- Starts in less", "- Starts in more"), encoding="utf-8", newline="\n")
        self.assertRegex("\n".join(self.look()[0]), "README.md: the part what is old")
        (self.root / "README.md").write_text(text, encoding="utf-8", newline="\n")
        (self.root / "docs/guide/install.md").write_text("# Start\n\nFirst.\n\n[x](gone.md)\n", encoding="utf-8")
        self.assertRegex("\n".join(self.look()[0]), "docs/guide/install.md: leads nowhere: gone.md")
        sample_program.make(self.root)
        readme = self.text()
        for more, says in (("[x](docs/gone.md)", "README.md: leads nowhere: docs/gone.md"), ("[x](../../secret)", "README.md: leads nowhere: ../../secret"), ("Sample 3.0.0 is out.", "README.md: says Sample 3.0.0, and app.json says 0.0.0")):
            (self.root / "README.md").write_text(readme + more + "\n", encoding="utf-8", newline="\n")
            self.assertEqual(self.look()[0], [says])
        (self.root / "README.md").write_text(readme, encoding="utf-8", newline="\n")
        self.members = MEMBERS[:2]
        self.assertRegex("\n".join(self.look()[0]), "https://github.com/rizonesoft/Sample is missing")
        self.members = MEMBERS
        self.about["description"], self.about["topics"] = "Something else", ["windows"]
        said = self.look()[0]
        self.assertEqual(len(said), 2)
        self.assertIn('the description of rizonesoft/Sample on GitHub is "Something else", and app.json says', said[0])
        self.about = {"description": PAGE["line"], "homepage": PAGE["address"].rstrip("/"), "topics": ["sample", "windows"]}
        self.live["docs/first-window.html"] += b" "
        self.assertEqual(self.look(), (["https://sample.impossibleos.co/docs/first-window.html: is not what the program says (200)"], []))

    def test_the_site_command_follows_the_links_when_asked(self):
        given = mock.patch.object(sys, "argv", ["program_pages.py", "site", str(self.root), "--check", "--links"])
        for status, says in ((200, None), (403, None), (404, "which is not there any more"), (410, "which is not there any more"), (0, "^1$"), (503, "^1$")):
            with self.subTest(status), given, mock.patch.object(program_pages.outward, "__defaults__", (lambda url: (status, b""),)):
                if says:
                    with self.assertRaisesRegex(SystemExit, says):
                        program_pages.main()
                else:
                    program_pages.main()

    def test_a_link_to_the_issues_or_the_download_that_is_gone_is_named(self):
        manifest = json.loads((self.root / "app.json").read_text(encoding="utf-8"))
        (self.root / "app.json").write_text(json.dumps({**manifest, "version": "1.2.3"}), encoding="utf-8")
        asked, files = [], program_pages.site(self.root, members=MEMBERS)
        gone, unknown = program_pages.outward(files, PAGE["address"], PAGE["repository"], lambda url: asked.append(url) or (404 if url.startswith(PAGE["repository"]) else 200, b""))
        at = PAGE["repository"]
        self.assertEqual((gone, unknown), ([f"the website links to {url}, which is not there any more" for url in sorted((at, f"{at}/issues", f"{at}/releases/tag/v1.2.3", *(f"{at}/blob/main/{file}" for file in ("LICENSE", "docs/guide/first-window.md", "docs/guide/install.md"))))], []))
        self.assertFalse([url for url in asked if "/edit/" in url])  # that page asks for a sign-in: the file is asked for

    def test_every_link_of_the_sample_in_the_workflow_leads_to_a_file_of_the_sdk(self):
        at = "https://github.com/rizonesoft/ImpossibleSDK"
        self.assertIn(f"sample_program.py program {at}\n", (ROOT / ".github/workflows/program-site.yml").read_text(encoding="utf-8"))
        sample_program.make(self.root, at)
        asked = []
        program_pages.outward(program_pages.site(self.root, members=MEMBERS), PAGE["address"], at, lambda url: asked.append(url) or (200, b""))
        named = [url.removeprefix(f"{at}/blob/main/") for url in asked if url.startswith(f"{at}/blob/main/")]
        self.assertEqual(len(named), 3)
        self.assertEqual([name for name in named if not (ROOT / name).is_file()], [])

    def test_a_link_to_another_site_that_is_gone_is_named(self):
        os_site = "https://impossibleos.co/"
        for status, old, unknown in ((404, [f"the website links to {os_site}, which is not there any more"], []), (495, [f"the website links to {os_site}, which has no good certificate"], []), (0, [], [f"the link of the website to {os_site}: no answer"]), (403, [], [])):
            with self.subTest(status):
                self.elsewhere = {os_site: status}
                self.assertEqual(self.look(), (old, unknown))

    def test_a_download_without_its_release_is_named(self):
        manifest = json.loads((self.root / "app.json").read_text(encoding="utf-8"))
        (self.root / "app.json").write_text(json.dumps({**manifest, "version": "1.2.3"}), encoding="utf-8")
        program_pages.readme(self.root, write=True, members=MEMBERS)
        self.live = {name: data if isinstance(data, bytes) else data.encode() for name, data in program_pages.site(self.root, members=MEMBERS).items()}
        for status, old, unknown in ((200, [], []), (404, ["rizonesoft/Sample: has no release v1.2.3, and the pages offer it"], []), (0, [], ["the release v1.2.3 of rizonesoft/Sample: no answer"])):
            with self.subTest(status):
                self.assertEqual(self.look(get=lambda url, token=None: (status, b"") if url.endswith("/releases/tags/v1.2.3") else self.get(url)), (old, unknown))
        (self.root / "app.json").write_text(json.dumps({**manifest, "version": "1.2.3", "page": {**PAGE, "unreleased": True}}), encoding="utf-8")
        program_pages.readme(self.root, write=True, members=MEMBERS)
        self.live = {name: data if isinstance(data, bytes) else data.encode() for name, data in program_pages.site(self.root, members=MEMBERS).items()}
        self.assertNotIn(b"1.2.3", self.live["index.html"])
        for status, old, unknown in ((404, [], []), (200, ["rizonesoft/Sample: has the release v1.2.3, and app.json says that it is unreleased"], []), (0, [], ["the release v1.2.3 of rizonesoft/Sample: no answer"])):
            with self.subTest(status, unreleased=True):
                self.assertEqual(self.look(get=lambda url, token=None: (status, b"") if url.endswith("/releases/tags/v1.2.3") else self.get(url)), (old, unknown))

    def test_no_answer_is_said_and_is_no_difference(self):
        for answer in ((0, b""), (503, b"busy"), (403, b"no")):
            with self.subTest(answer):
                old, unknown = self.look(get=lambda url, token=None: answer)
                self.assertEqual(old, [])
                unknown = [text for text in unknown if not text.startswith("the link of the website to ")]
                self.assertEqual(len(unknown), len(self.live))  # each file but CNAME, and the About box

    def git(self, where, *arguments):
        return subprocess.run(["git", "-C", str(where), "-c", "user.name=a", "-c", "user.email=a@example.com", *arguments], check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()

    def repository(self):
        far, near = self.root.parent / "far.git", self.root.parent / "near"
        self.git(self.root.parent, "init", "-q", "--bare", "-b", "main", str(far))
        self.git(self.root, "init", "-q", "-b", "main")
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", "a program")
        self.git(self.root, "push", "-q", str(far), "main")
        self.git(self.root.parent, "clone", "-q", str(far), str(near))
        return far, near

    def test_repair_commits_the_generated_parts_and_nothing_else(self):
        program_pages.readme(self.root, write=True)  # the real family list, as the repair has it
        (self.root / "README.md").write_text(self.text().replace("- Starts in less", "- Starts in more").replace("They stay", "Mine stay"), encoding="utf-8", newline="\n")
        far, near = self.repository()
        self.assertEqual(program_repair.repair(near, YES), ["what"])
        self.assertEqual(self.git(far, "diff", "--name-only", "main~1", "main"), "README.md")
        said = self.git(far, "show", "main:README.md")
        self.assertIn("- Starts in less", said)
        self.assertIn("Mine stay", said)
        self.assertEqual(program_repair.repair(near, YES), [])
        self.assertEqual(self.git(far, "rev-list", "--count", "main"), "2")

    def test_repair_commits_only_what_the_build_of_the_program_passes(self):
        program_pages.readme(self.root, write=True)
        (self.root / "README.md").write_text(self.text().replace("- Starts in less", "- Starts in more"), encoding="utf-8", newline="\n")
        far, near = self.repository()
        for proof, says in ((None, "no proof to change it with: what"), ([sys.executable, "-c", "print('error: docs/screenshots: main is old'); raise SystemExit(1)"], "docs/screenshots: main is old")):
            with self.subTest(says), self.assertRaisesRegex(RuntimeError, says):
                program_repair.repair(near, proof)
            self.assertEqual(self.git(far, "rev-list", "--count", "main"), "1")
        sees = [sys.executable, "-c", "raise SystemExit('- Starts in less' not in open('README.md', encoding='utf-8').read())"]  # it judges the new README
        self.assertEqual(program_repair.repair(near, sees), ["what"])

    def main(self, near, issues, get, proof=YES):
        """One run of the workflow, with GitHub's issues in a list. It returns how the run ends."""
        def gh(command, **more):
            if command[2] == "create":
                issues.append({"number": len(issues) + 1, "title": program_repair.TITLE, "body": more["input"], "author": {"login": "github-actions[bot]"}})
            if command[2] == "edit":
                issues[0]["body"] = more["input"]
            if command[2] == "close":
                issues.clear()
            return mock.Mock(stdout=json.dumps(issues))
        real_check, real_tell = program_pages.check, program_repair.tell
        with mock.patch.object(sys, "argv", ["x", str(near), "--repository", "rizonesoft/Sample", *(["--proof", *proof] if proof else [])]), \
                mock.patch.object(program_pages, "check", lambda *a, **more: real_check(*a, **{**more, "members": MEMBERS, "get": get})), \
                mock.patch.object(program_repair, "tell", lambda *a, **more: real_tell(*a, **{**more, "run": gh})), contextlib.redirect_stdout(io.StringIO()) as said:
            return program_repair.main(), said.getvalue()

    def test_repair_from_a_planted_change_to_the_published_site(self):
        """The whole way: a generated part is put right on main and published, and a person's words stay and make one issue."""
        planted = self.text().replace("- Starts in less", "- Starts in more")
        (self.root / "README.md").write_text(planted, encoding="utf-8", newline="\n")
        far, near = self.repository()
        issues, live = [], {}

        def publish():
            self.git(near, "fetch", "-q", "origin")
            self.git(near, "checkout", "-q", "--force", "--detach", "origin/main")
            live.clear()
            live.update({name: data if isinstance(data, bytes) else data.encode() for name, data in program_pages.site(near, members=MEMBERS).items()})
        publish()
        self.live = live
        self.assertEqual(self.main(near, issues, self.get)[0], 0)
        publish()
        self.assertEqual((issues, self.git(far, "diff", "--name-only", "main~1", "main")), ([], "README.md"))
        self.assertEqual(program_pages.check(near, pictures=False, online=True, members=MEMBERS, get=self.get), ([], []))
        # Now the words of a person say what is not so.
        words = self.git(far, "show", "main:README.md") + "\n\nSample 3.0.0 is out.\n"
        (self.root / "README.md").write_text(words, encoding="utf-8", newline="\n")
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", "words")
        self.git(self.root, "push", "-qf", str(far), "main")
        for _ in range(2):  # and the second run opens no second one
            self.assertEqual(self.main(near, issues, self.get)[0], 0)
            self.assertEqual(len(issues), 1)
            self.assertIn("README.md: says Sample 3.0.0, and app.json says 0.0.0", issues[0]["body"])
        self.assertEqual(self.git(far, "show", "main:README.md"), words.strip())

    def test_repair_that_a_person_has_to_help_leaves_the_checkout_as_it_was(self):
        """A generated part is old and a sentence is wrong as well: each run says the sentence, and none trips over the last."""
        program_pages.readme(self.root, write=True)
        old = self.text().replace("- Starts in less", "- Starts in more") + "\n\nSample 3.0.0 is out.\n"
        (self.root / "README.md").write_text(old, encoding="utf-8", newline="\n")
        far, near = self.repository()
        issues = []
        for _ in range(2):
            self.assertEqual(self.main(near, issues, self.get)[0], 0)
            self.assertIn("README.md: says Sample 3.0.0, and app.json says 0.0.0", issues[0]["body"])
            self.assertEqual(self.git(near, "status", "--porcelain"), "")

    def test_repair_that_cannot_read_the_list_of_the_family_ends_as_failed(self):
        far, near = self.repository()
        issues = [{"number": 1, "title": program_repair.TITLE, "body": "A machine cannot put this right:\n\n    x", "author": {"login": "github-actions[bot]"}}]
        with tempfile.TemporaryDirectory() as folder:
            missing, broken = Path(folder) / "none.json", Path(folder) / "broken.json"
            broken.write_bytes(b"\xff")
            for path in (missing, broken, Path(folder)):  # not there, no text, and a folder, which gives an error of the file system
                with self.subTest(path.name), mock.patch.object(program_pages, "family", lambda *_: self.real_family(path)):
                    code, said = self.main(near, issues, lambda url, token=None: (200, b""))
                    self.assertEqual((code, len(issues)), (1, 1))
                    self.assertIn("::warning::not known: the list of the family cannot be read", said)

    def test_pages_are_written_by_the_sdk_of_the_pin_and_by_no_other(self):
        text = (ROOT / ".github/workflows/program-repair.yml").read_text(encoding="utf-8")
        asked = re.search(r"-SimpleMatch '([^']+)' (pinned/\S+?)\)", text)
        self.assertEqual(asked[1], "program_pages.NotLooked")  # the tool of 8a4589b7 has the proof, and not this
        self.assertIn(asked[1], (ROOT / asked[2].removeprefix("pinned/")).read_text(encoding="utf-8"))  # today's tool has it, so it is used
        # The proof of an older pin wants the pages as that SDK writes them, so a newer one that writes them is refused each time.
        self.assertEqual(re.findall(r"python \S*program_repair\.py", text), ["python pinned/tools/program_repair.py"])
        refused, used = text.index("::error::The pages were not looked at"), text.index("python pinned/tools/program_repair.py")
        self.assertIn("exit 1", text[refused:used])
        moved = text.index("name: The newest SDK whose Build is green")  # and the step that moves the pin runs after that failure
        self.assertIn("if: ${{ !cancelled()", text[moved:moved + 200])

    def test_repair_that_nobody_answered_ends_as_failed(self):
        far, near = self.repository()
        issues = [{"number": 1, "title": program_repair.TITLE, "body": "A machine cannot put this right:\n\n    x", "author": {"login": "github-actions[bot]"}}]
        for answer in ((0, b""), (503, b"busy")):
            with self.subTest(answer):
                code, said = self.main(near, issues, lambda url, token=None: answer)
                self.assertEqual((code, len(issues)), (1, 1))  # and what the issue says may still be so
                self.assertIn("::warning::not known:", said)

    def test_repair_starts_again_from_a_main_that_moved(self):
        program_pages.readme(self.root, write=True)
        (self.root / "README.md").write_text(self.text().replace("- Starts in less", "- Starts in more"), encoding="utf-8", newline="\n")
        far, near = self.repository()
        real, pushed = program_repair._git, []

        def other_push_first(root, *arguments, **more):
            if arguments[0] == "push" and not pushed:
                pushed.append(1)
                (self.root / "new.txt").write_text("another run", encoding="utf-8")
                self.git(self.root, "add", "new.txt")
                self.git(self.root, "commit", "-qm", "another run")
                self.git(self.root, "push", "-q", str(far), "main")
            return real(root, *arguments, **more)
        with mock.patch.object(program_repair, "_git", other_push_first):
            self.assertEqual(program_repair.repair(near, YES), ["what"])
        self.assertEqual(self.git(far, "log", "--format=%s", "main").split("\n")[1:], ["another run", "a program"])

    def test_repair_commits_nothing_that_the_check_refuses(self):
        program_pages.readme(self.root, write=True)
        (self.root / "README.md").write_text(self.text().replace("- Starts in less", "- Starts in more") + "\n[x](gone.md)\n", encoding="utf-8", newline="\n")
        far, near = self.repository()
        with self.assertRaisesRegex(program_pages.PageError, "leads nowhere: gone.md"):
            program_repair.repair(near, YES)
        self.assertEqual(self.git(far, "rev-list", "--count", "main"), "1")

    def test_repair_stops_when_the_sdk_moved_in_between(self):
        program_pages.readme(self.root, write=True)
        (self.root / "README.md").write_text(self.text().replace("- Starts in less", "- Starts in more"), encoding="utf-8", newline="\n")
        (self.root / "sdk.json").write_text("{}", encoding="utf-8")
        far, near = self.repository()
        real = program_repair._git

        def new_sdk_first(root, *arguments, **more):
            if arguments[0] != "push" or "2" in (near / "sdk.json").read_text(encoding="utf-8"):
                return real(root, *arguments, **more)
            (self.root / "sdk.json").write_text('{"sdk": 2}', encoding="utf-8")
            self.git(self.root, "commit", "-qam", "a new SDK")
            self.git(self.root, "push", "-q", str(far), "main")
            return real(root, *arguments, **more)
        with mock.patch.object(program_repair, "_git", new_sdk_first), self.assertRaisesRegex(RuntimeError, "sdk.json moved in between"):
            program_repair.repair(near, YES)
        self.assertEqual(self.git(far, "log", "-1", "--format=%s", "main"), "a new SDK")

    def test_repair_leaves_a_checkout_with_changes_alone(self):
        program_pages.readme(self.root, write=True)
        _, near = self.repository()
        (near / "app.json").write_text("mine", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "not committed"):
            program_repair.repair(near, YES)
        self.assertEqual((near / "app.json").read_text(encoding="utf-8"), "mine")

    def test_repair_keeps_one_issue(self):
        issues, calls = [], []

        def gh(command, **more):
            calls.append(command[1:3])
            if command[2] == "create":
                issues.append({"number": 7, "title": program_repair.TITLE, "body": more["input"], "author": {"login": "github-actions[bot]"}})
            if command[2] == "edit":
                issues[0]["body"] = more["input"]
            if command[2] == "close":
                issues.clear()
            return mock.Mock(stdout=json.dumps(issues))
        for faults, does in ((["a <b> @someone\n# x"], "create"), (["a <b> @someone\n# x"], None), (["b"], "edit"), ([], "close"), ([], None)):
            calls.clear()
            program_repair.tell("rizonesoft/Sample", faults, run=gh)
            self.assertEqual([c[1] for c in calls], ["list", *([does] if does else [])])
            if does == "edit":  # what it says may still be so where somebody did not answer, and one that a person wrote is theirs
                body_before = issues[0]["body"]
                program_repair.tell("rizonesoft/Sample", [], run=gh, sure=False)
                program_repair.tell("rizonesoft/Sample", ["partial"], run=gh, sure=False)
                self.assertEqual(issues[0]["body"], body_before)
                mine = [{**issues[0], "body": "I wrote this."}]
                program_repair.tell("rizonesoft/Sample", [], run=lambda command, **more: calls.append(command[1:3]) or mock.Mock(stdout=json.dumps(mine)))
                self.assertEqual([c[1] for c in calls], ["list", "edit", "list", "list", "list"])
            if faults:
                self.assertTrue(all(line.startswith("    ") for line in issues[0]["body"].split("\n") if "@" in line or "#" in line))

    def test_repair_brings_what_the_tests_of_the_program_need_before_it_proves(self):
        text = (ROOT / ".github/workflows/program-repair.yml").read_text(encoding="utf-8")
        steps = re.split(r"\n      - ", text.split("\n  pin:\n")[1])
        needs = [i for i, step in enumerate(steps) if "-r $needs" in step]
        proofs = [i for i, step in enumerate(steps) if "--proof python" in step]
        self.assertEqual((len(needs), len(proofs)), (1, 3))
        self.assertLess(needs[0], proofs[0])
        for step in (steps[needs[0]], steps[proofs[0]]):  # always run, and the first proof only after an install that passed
            self.assertNotRegex(step, r"\n        (if|continue-on-error):")
        self.assertIn("steps.needs.outcome == 'success' && steps.pages.outcome == 'success'", steps[proofs[0] + 1])
        self.assertIn("steps.needs.outcome == 'success' && ((steps.pages.outcome == 'success' && steps.copies.outcome == 'success') || steps.pages.outputs.legacy_pin == 'true' || steps.pages.outputs.missing_check == 'true')", steps[proofs[0] + 2])
        step = steps[needs[0]]
        self.assertIn("\n        id: needs\n", step)
        self.assertIn("\n            python -m pip install --disable-pip-version-check -r $needs\n            if ($LASTEXITCODE) { exit $LASTEXITCODE }\n", step)
        self.assertIn("\n            if (Select-String -Quiet '^playwright\\b' $needs) { python -m playwright install --with-deps chromium }\n", step)
        self.assertIn('$needs = "program/tools/ci-requirements.txt"', step)
        self.assertIn("if (Test-Path $needs)", step)  # most programs need nothing
        self.assertNotIn("GH_TOKEN", step)

    def test_repair_workflow_has_the_least_rights(self):
        text = (ROOT / ".github/workflows/program-repair.yml").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"(\S+): write", text)), {"contents", "issues"})
        self.assertNotIn("secrets", text)
        self.assertIn("github.event_name != 'pull_request'", text)
        self.assertIn("EXTRA_CHECK: ${{ inputs.check }}", text)
        self.assertIn("steps.pages.outcome == 'success' && steps.copies.outcome == 'success'", text)
        self.assertIn("EXPECTED_SDK: ${{ needs.repair.outputs.commit }}", text)
        self.assertIn("names an Impossible SDK without --check support", text)

    def test_repair_screen_step_checks_windows_bounds(self):
        text = (ROOT / ".github/workflows/program-repair.yml").read_text(encoding="utf-8")
        steps = re.split(r"\n      - ", text.split("\n  pin:\n")[1])
        screen_steps = [step for step in steps if step.startswith("name: A screen that the whole page has room on\n")]
        self.assertEqual(len(screen_steps), 1)
        run_block = screen_steps[0].split("\n        run: |\n", 1)[1]
        script = textwrap.dedent(run_block)
        self.assertIn("Set-DisplayResolution -Width 1920 -Height 1080 -Force", script)
        self.assertIn("powershell -NoProfile -NonInteractive", script)
        self.assertIn("[System.Windows.Forms.Screen]::PrimaryScreen.Bounds", script)
        self.assertIn("$b.Width -ne 1920 -or $b.Height -ne 1080", script)
        self.assertIn("if ($LASTEXITCODE) { exit $LASTEXITCODE }", script)
        self.assertNotIn("Get-DisplayResolution", script)
        match = re.search(r"powershell -NoProfile -NonInteractive -Command '([^']+)'", script)
        self.assertIsNotNone(match)
        ps_cmd = match.group(1)
        if sys.platform == "win32" and os.environ.get("GITHUB_ACTIONS") == "true":
            def run_ps(command):
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=flags,
                )
                try:
                    stdout, stderr = proc.communicate(timeout=60)
                except subprocess.TimeoutExpired:
                    subprocess.run(
                        ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                        capture_output=True,
                        timeout=30,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    proc.communicate()
                    raise
                return proc.returncode, stdout, stderr

            # build.py runs unittest inside a private desktop where Set-DisplayResolution
            # returns DISP_CHANGE_FAILED, so verify the non-mutating bounds command directly.
            probe = 'Add-Type -AssemblyName System.Windows.Forms; $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; Write-Output "$($b.Width)x$($b.Height)"'
            code, stdout, stderr = run_ps(probe)
            self.assertEqual(code, 0, stdout + stderr)
            self.assertNotIn("\x00", stdout)
            dims = re.fullmatch(r"(\d+)x(\d+)", stdout.strip())
            self.assertIsNotNone(dims, repr(stdout))
            width, height = int(dims.group(1)), int(dims.group(2))

            code, stdout, stderr = run_ps(ps_cmd)
            if (width, height) == (1920, 1080):
                self.assertEqual(code, 0, stdout + stderr)
                self.assertEqual(stdout.strip(), "1920x1080")
                mismatch_cmd = ps_cmd.replace("-ne 1920 -or $b.Height -ne 1080", "-ne 1 -or $b.Height -ne 1")
                self.assertNotEqual(mismatch_cmd, ps_cmd)
                code, stdout, stderr = run_ps(mismatch_cmd)
                self.assertNotEqual(code, 0, stdout + stderr)
                self.assertIn(f"got {width}x{height}", stdout + stderr)
            else:
                self.assertNotEqual(code, 0, stdout + stderr)
                self.assertIn(f"expected 1920x1080 display resolution, got {width}x{height}", stdout + stderr)
                matched_cmd = ps_cmd.replace("-ne 1920 -or $b.Height -ne 1080", f"-ne {width} -or $b.Height -ne {height}")
                self.assertNotEqual(matched_cmd, ps_cmd)
                code, stdout, stderr = run_ps(matched_cmd)
                self.assertEqual(code, 0, stdout + stderr)
                self.assertEqual(stdout.strip(), f"{width}x{height}")

    def test_site_json_and_footer_commit_link_and_damaged_git_refusal(self):
        import hashlib
        import program_site
        # Non-git folder omits site.json and commit link.
        non_git = program_pages.site(self.root, members=MEMBERS)
        self.assertNotIn("site.json", non_git)
        self.assertNotIn("Published from", non_git["index.html"])
        # Git repo emits site.json matching HEAD and SHA-256 digests plus footer link, accepted by _is_site().
        far, near = self.repository()
        head = self.git(near, "rev-parse", "HEAD")
        built = program_pages.site(near, members=MEMBERS)
        self.assertIn("site.json", built)
        rec = json.loads(built["site.json"])
        self.assertEqual(rec["commit"], head)
        self.assertEqual(set(rec["files"].keys()), set(built.keys()) - {"site.json"})
        for name, digest in rec["files"].items():
            raw = built[name] if isinstance(built[name], bytes) else built[name].encode("utf-8")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
        self.assertIn(f'/commit/{head[:7]}"><code>{head[:7]}</code></a>', built["index.html"])
        css = built["style.css"].decode("utf-8") if isinstance(built["style.css"], bytes) else built["style.css"]
        self.assertIn("footer span+span{display:block;line-height:2}", css)
        self.assertIn("footer span+span a{padding:0 2px;margin-inline:0 -2px;border-radius:3px}", css)
        self.assertIn("footer span+span a:focus-visible{outline-offset:0}", css)
        marker = "@media(max-width:768px){"
        start = css.find(marker)
        self.assertNotEqual(start, -1, "missing @media(max-width:768px) block")
        depth, end = 1, start + len(marker)
        while end < len(css) and depth:
            depth += (css[end] == "{") - (css[end] == "}")
            end += 1
        mobile_block = css[start + len(marker):end - 1]
        self.assertIn("footer span+span{margin-top:-2px}", mobile_block)
        self.assertIn("footer span+span a:not(:has(code)){margin-inline-start:-2px}", mobile_block)
        self.assertNotIn("footer span+span{gap:", css)
        self.assertIsNone(re.search(r"footer span\+span\{[^}]*display\s*:\s*flex", css))
        out = self.root.parent / "site-out"
        program_site.write(built, out)
        self.assertTrue(program_site._is_site(out))
        # Damaged .git metadata raises SiteError explicitly.
        damaged = self.root.parent / "damaged"
        shutil.copytree(near, damaged, ignore=shutil.ignore_patterns(".git"))
        (damaged / ".git").write_text("broken gitdir", encoding="utf-8")
        with self.assertRaisesRegex(program_pages.PageError, "git commit could not be established"):
            program_pages.site(damaged, members=MEMBERS)

    def test_not_looked_cli_prints_not_known(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "none.json"
            with mock.patch.object(program_pages, "family", lambda *_: self.real_family(missing)), \
                    mock.patch.object(sys, "argv", ["program_pages.py", "check", str(self.root), "--no-pictures"]), \
                    self.assertRaises(SystemExit) as ended:
                program_pages.main()
            self.assertTrue(str(ended.exception).startswith("not known:"))

    def test_expected_sdk_and_isolated_check_and_human_issue_and_operational_exit(self):
        program_pages.readme(self.root, write=True)
        pin_a, pin_b = "a" * 40, "b" * 40
        (self.root / "sdk.json").write_text(json.dumps({"commit": pin_a}), encoding="utf-8")
        far, near = self.repository()
        # Wrong expected SDK fails operationally before any write and leaves near untouched.
        with self.assertRaises(program_repair.OperationalError):
            program_repair.repair(near, YES, expected_sdk=pin_b)
        self.assertEqual(self.git(far, "rev-list", "--count", "main"), "1")
        # Human-authored issue with identical title and body prefix is never edited or closed.
        human = [{"number": 9, "title": program_repair.TITLE, "body": "A machine cannot put this right:\n\n    old\n", "author": {"login": "person"}}]
        calls = []

        def gh(command, **more):
            calls.append(command[2])
            return mock.Mock(stdout=json.dumps(human))

        program_repair.tell("rizonesoft/Sample", ["README.md: bad"], run=gh, run_url="https://example/run/1")
        program_repair.tell("rizonesoft/Sample", [], run=gh, sure=True)
        self.assertEqual(calls, ["list", "create", "list"])
        # Repeat run with a new run URL makes zero edits when fault payload is identical.
        bot_issues = []

        def gh_bot(command, **more):
            calls.append(command[2])
            if command[2] == "create":
                bot_issues.append({"number": 3, "title": program_repair.TITLE, "body": more["input"], "author": {"login": "github-actions[bot]"}})
            elif command[2] == "edit":
                bot_issues[0]["body"] = more["input"]
            return mock.Mock(stdout=json.dumps(bot_issues))

        calls.clear()
        program_repair.tell("rizonesoft/Sample", ["docs/guide/keys.md: gone J"], run=gh_bot, run_url="https://example/run/1", has_readme_kit=True)
        program_repair.tell("rizonesoft/Sample", ["docs/guide/keys.md: gone J"], run=gh_bot, run_url="https://example/run/2", has_readme_kit=True)
        self.assertEqual(calls, ["list", "create", "list"])
        self.assertIn("Source: https://github.com/rizonesoft/Sample/blob/main/docs/guide/keys.md", bot_issues[0]["body"])
        self.assertIn("Fix: python3 tools/readme_kit.py guide", bot_issues[0]["body"])
        self.assertIn("Verify: python3 tools/readme_kit.py check --live", bot_issues[0]["body"])
        self.assertIn("First seen in run: https://example/run/1", bot_issues[0]["body"])
        # Without tools/readme_kit.py, standard SDK-generated programs get program_pages.py commands.
        std_issues = []

        def gh_std(command, **more):
            if command[2] == "create":
                std_issues.append({"number": 5, "title": program_repair.TITLE, "body": more["input"], "author": {"login": "github-actions[bot]"}})
            return mock.Mock(stdout=json.dumps(std_issues))

        program_repair.tell("rizonesoft/Sample", ["README.md: the part head is old"], run=gh_std, run_url="https://example/run/3")
        self.assertIn("Fix: python3 ../SDK/tools/program_pages.py readme .", std_issues[0]["body"])
        self.assertIn("Verify: python3 ../SDK/tools/program_pages.py check . --live", std_issues[0]["body"])
        # Isolated extra_check passes IMPOSSIBLE_TRACKED_FILES, strips secrets, refuses mutation, preserves caller edits.
        (near / "local-untracked.txt").write_text("keep", encoding="utf-8")
        check_cmd = [sys.executable, "-c", "import os, pathlib; assert 'TOKEN' not in os.environ and 'MY_SECRET' not in os.environ; assert pathlib.Path(os.environ['IMPOSSIBLE_TRACKED_FILES']).is_file()"]
        with mock.patch.dict(os.environ, TOKEN="s", MY_SECRET="x"):
            self.assertEqual(program_repair.extra_check(check_cmd, near), [])
        mutate_cmd = [sys.executable, "-c", "open('evil.txt', 'w').write('x')"]
        with self.assertRaisesRegex(program_repair.OperationalError, "modified its checkout"):
            program_repair.extra_check(mutate_cmd, near)
        self.assertEqual((near / "local-untracked.txt").read_text(encoding="utf-8"), "keep")
        self.assertFalse((near / "evil.txt").exists())
        (near / "local-untracked.txt").unlink()
        # Operational failure in main() returns 1 and keeps an existing bot issue open (real gh handler).
        open_bot = [{"number": 4, "title": program_repair.TITLE, "body": "A machine cannot put this right:\n\n    x", "author": {"login": "github-actions[bot]"}}]
        bot_calls = []

        def gh_open(command, **more):
            bot_calls.append(command[2])
            if command[2] == "close":
                open_bot.clear()
            elif command[2] == "edit":
                open_bot[0]["body"] = more["input"]
            return mock.Mock(stdout=json.dumps(open_bot))

        real_tell = program_repair.tell
        with mock.patch.object(sys, "argv", ["x", str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_b]), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell(repo, faults, run=gh_open, **kw)):
            self.assertEqual(program_repair.main(), 1)
        self.assertEqual(len(open_bot), 1)
        self.assertNotIn("close", bot_calls)
        # Outside-page-marks byte check rejects changes outside generated regions (preserving CRLF/LF) and ignores non-SDK marker names.
        raw_crlf = b"Top\r\n<!-- page:what -->\r\nold\r\n<!-- /page:what -->\r\nBottom\r\n"
        good_crlf = b"Top\r\n<!-- page:what -->\r\nnew\r\n<!-- /page:what -->\r\nBottom\r\n"
        bad_crlf = b"Top\n<!-- page:what -->\nnew\n<!-- /page:what -->\nBottom\n"
        self.assertEqual(program_repair._outside_page_marks(raw_crlf), program_repair._outside_page_marks(good_crlf))
        self.assertNotEqual(program_repair._outside_page_marks(raw_crlf), program_repair._outside_page_marks(bad_crlf))
        notes_before = b"Top\n<!-- page:notes -->\nkeep me\n<!-- /page:notes -->\nBottom\n"
        notes_after = b"Top\n<!-- page:notes -->\ntampered\n<!-- /page:notes -->\nBottom\n"
        self.assertNotEqual(program_repair._outside_page_marks(notes_before), program_repair._outside_page_marks(notes_after))
        # CLI parser accepts flags inside --build-cmd, --check (including a nested --check), and --proof without collision.
        parsed = program_repair._parse_args([
            str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_a,
            "--screenshots", "--build-cmd", "python", "../SDK/tools/app_build.py", ".", "--no-test", "--skip-pages", "--out", "{out}",
            "--check", "python3", "tools/program_pages.py", "readme", ".", "--check",
            "--proof", "python", "../SDK/tools/app_build.py", ".",
        ])
        self.assertEqual(parsed.build_cmd, ["python", "../SDK/tools/app_build.py", ".", "--no-test", "--skip-pages", "--out", "{out}"])
        self.assertEqual(parsed.check, ["python3", "tools/program_pages.py", "readme", ".", "--check"])
        self.assertEqual(parsed.proof, ["python", "../SDK/tools/app_build.py", "."])
        # Real _git_auth_env propagates local and includeIf http.*.extraheader to git env only, never to _safe_env.
        extra_cfg = near.parent / "auth-include.cfg"
        extra_cfg.write_text("[http \"https://github.com/\"]\n\textraheader = AUTHORIZATION: basic inc456\n", encoding="utf-8")
        include_key = f"includeIf.gitdir/i:{near.resolve().as_posix()}/.path"
        self.git(near, "config", "--local", include_key, extra_cfg.as_posix())
        auth = program_repair._git_auth_env(near)
        self.assertEqual(auth["GIT_CONFIG_COUNT"], "1")
        self.assertEqual(auth["GIT_CONFIG_KEY_0"], "http.https://github.com/.extraheader")
        self.assertEqual(auth["GIT_CONFIG_VALUE_0"], "AUTHORIZATION: basic inc456")
        with mock.patch.dict(os.environ, auth):
            safe = program_repair._safe_env()
        self.assertFalse([k for k in safe if "GIT_CONFIG_" in k])
        self.assertEqual(safe["PYTHONDONTWRITEBYTECODE"], "1")
        self.git(near, "config", "--local", "--unset-all", include_key)
        extra_cfg.unlink()
        # program_pages._take() strips tokens and sets PYTHONDONTWRITEBYTECODE=1 before launching capture.
        import contextlib
        captured_env = {}

        @contextlib.contextmanager
        def fake_cap_dir(prefix, repo=None):
            with tempfile.TemporaryDirectory(dir=near.parent, prefix=prefix) as d:
                yield Path(d)

        def fake_pd_run(cmd, env=None, **kw):
            captured_env.update(env or {})
            return mock.Mock(returncode=1)

        with mock.patch.dict(os.environ, GH_TOKEN="secret", MY_SECRET="s2", GIT_CONFIG_COUNT="1"), \
                mock.patch.object(program_pages.windows_capture, "capture_temp_dir", fake_cap_dir), \
                mock.patch.object(program_pages.private_desktop, "_wsl_to_win", lambda p: str(p)), \
                mock.patch.object(program_pages.private_desktop, "run", fake_pd_run), \
                self.assertRaises(program_pages.PageError):
            program_pages._take(near / "missing.exe", "main", "light", repository=near)
        self.assertTrue(captured_env)
        self.assertFalse([k for k in captured_env if any(w in k.upper() for w in ("TOKEN", "SECRET", "GIT_CONFIG_"))])
        self.assertEqual(captured_env.get("PYTHONDONTWRITEBYTECODE"), "1")
        # extra_check treats exit code 2 or Python tracebacks as OperationalError, while clean exit code 1 returns faults.
        self.assertEqual(program_repair.extra_check([sys.executable, "-c", "print('drift fault'); raise SystemExit(1)"], near), ["drift fault"])
        with self.assertRaisesRegex(program_repair.OperationalError, "operationally"):
            program_repair.extra_check([sys.executable, "-c", "raise SystemExit(2)"], near)
        with self.assertRaisesRegex(program_repair.OperationalError, "operationally"):
            program_repair.extra_check([sys.executable, "-c", "import nonexistent_module_xyz"], near)
        # extra_check treats "not known:" on exit 1 as NotLooked so main() exits 1 and keeps issues open.
        with self.assertRaises(program_pages.NotLooked):
            program_repair.extra_check([sys.executable, "-c", "print('not known: offline'); raise SystemExit(1)"], near)
        # PageError during repair/check still runs extra_check against the verified readback clone.
        with mock.patch.object(program_repair, "repair_pages", side_effect=program_pages.PageError(["bad readme"])), \
                mock.patch.object(program_pages, "check", return_value=([], [])), \
                mock.patch.object(program_repair, "extra_check", return_value=["guide fault"]) as extra_mock, \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: self.assertEqual(faults, ["bad readme", "guide fault"])):
            self.assertEqual(program_repair.main([str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_a, "--check", "x"]), 0)
            extra_mock.assert_called_once()
        # extra_check resolves sibling ../SDK relative to the caller checkout parent.
        sibling = near.parent / "SDK"
        had_sibling = sibling.exists()
        if not had_sibling:
            sibling.mkdir()
        try:
            self.assertEqual(program_repair.extra_check(
                [sys.executable, "-c", "import pathlib; assert pathlib.Path('../SDK').is_dir()"], near), [])
        finally:
            if not had_sibling:
                sibling.rmdir()
        # Proof modifying human README prose is rejected after prove().
        readme_path = near / "README.md"
        orig_readme = readme_path.read_text(encoding="utf-8")
        readme_path.write_text(orig_readme.replace("<!-- /page:head -->", "\n<!-- /page:head -->"), encoding="utf-8")
        (near / "app.json").write_text(json.dumps({**MANIFEST, "label": "ChangedSample", "page": PAGE}), encoding="utf-8")
        self.git(near, "add", "-A")
        self.git(near, "commit", "-qm", "drift")
        self.git(near, "push", "-q", "origin", "HEAD:main")
        bad_proof = [sys.executable, "-c", "from pathlib import Path; p = Path('README.md'); p.write_text(p.read_text() + '\\ntampered\\n')"]
        with self.assertRaisesRegex(program_repair.OperationalError, "outside its generated page marks"):
            program_repair.repair(near, bad_proof, expected_sdk=pin_a)
        # Simultaneous README + screenshot drift is repaired in a single repair_pages transaction.
        import family_sync
        app_with_shot = {**MANIFEST, "label": "ShotSample", "page": {**PAGE, "screenshots": [{"name": "main", "alt": "Main window view of the sample program"}]}}
        (near / "app.json").write_text(json.dumps(app_with_shot), encoding="utf-8")
        (near / "docs/screenshots").mkdir(parents=True, exist_ok=True)
        valid_png = (near / "identity/icon-256.png").read_bytes()
        for theme in ("light", "dark"):
            (near / f"docs/screenshots/main-{theme}.png").write_bytes(valid_png)
        self.git(near, "add", "-A")
        self.git(near, "commit", "-qm", "both drift")
        self.git(near, "push", "-q", "origin", "HEAD:main")
        new_shot_bytes = valid_png + b"new-shot"
        shot_calls = []

        def fake_shots(work, built=None, write=False, look=False):
            shot_calls.append(write)
            if write:
                (Path(work) / "docs/screenshots/main-light.png").write_bytes(new_shot_bytes)
            return ["main"]

        with mock.patch.object(program_pages, "check", return_value=([], [])), \
                mock.patch.object(program_pages, "screenshots", side_effect=fake_shots):
            def strict_proof(cmd, work, said):
                self.assertIn("ShotSample", (Path(work) / "README.md").read_text(encoding="utf-8"))
                self.assertEqual((Path(work) / "docs/screenshots/main-light.png").read_bytes(), new_shot_bytes)
                self.assertEqual(shot_calls, [False, True])
            with mock.patch.object(family_sync, "prove", strict_proof):
                parts, shots = program_repair.repair_pages(near, proof=YES, build_cmd=YES, expected_sdk=pin_a)
        self.assertTrue(parts)
        self.assertEqual(shots, ["main"])
        self.assertIn("ShotSample", self.git(far, "show", "main:README.md"))
        committed_shot = subprocess.run(["git", "-C", str(far), "show", "main:docs/screenshots/main-light.png"], check=True, capture_output=True).stdout
        self.assertEqual(committed_shot, new_shot_bytes)
        # Screenshot PageError becomes OperationalError (exit 1).
        with mock.patch.object(program_pages, "screenshots", side_effect=program_pages.PageError(["capture timed out"])):
            with self.assertRaisesRegex(program_repair.OperationalError, "capture timed out"):
                program_repair.repair_screenshots(near, build_cmd=YES, proof=YES, expected_sdk=pin_a)
        # Readback verifies sdk.json did not move after repair, and operational errors skip tell().
        with mock.patch.object(program_repair, "repair_pages", return_value=([], [])), \
                mock.patch.object(program_repair, "_verify_pin", side_effect=program_repair.OperationalError("sdk.json moved in between")), \
                mock.patch.object(program_repair, "tell") as tell_mock:
            self.assertEqual(program_repair.main([str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_a]), 1)
            tell_mock.assert_not_called()
        # Combined page drift followed by operational failure in extra_check leaves an open bot issue untouched (zero gh calls).
        combined_bot = [{"number": 9, "title": program_repair.TITLE, "body": "A machine cannot put this right:\n\n    existing\n", "author": {"login": "github-actions[bot]"}}]
        combined_calls = []

        def gh_combined(command, **more):
            combined_calls.append(command[2])
            return mock.Mock(stdout=json.dumps(combined_bot))

        real_tell_combined = program_repair.tell
        with mock.patch.object(program_repair, "repair_pages", return_value=([], [])), \
                mock.patch.object(program_pages, "check", return_value=(["README.md: stale"], [])) as check_mock, \
                mock.patch.object(program_repair, "extra_check", side_effect=program_repair.OperationalError("timed out")) as extra_mock, \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell_combined(repo, faults, run=gh_combined, **kw)):
            self.assertEqual(program_repair.main([str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_a, "--check", "x"]), 1)
        check_mock.assert_called_once()
        extra_mock.assert_called_once()
        self.assertEqual(combined_calls, [])
        self.assertEqual(combined_bot[0]["body"], "A machine cannot put this right:\n\n    existing\n")
        # PageError in repair_pages skips online checks and sets sure=False so an existing open bot issue is not overwritten.
        page_err_calls = []

        def gh_page_err(command, **more):
            page_err_calls.append(command[2])
            return mock.Mock(stdout=json.dumps(combined_bot))

        with mock.patch.object(program_repair, "repair_pages", side_effect=program_pages.PageError(["README.md: missing"])), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell_combined(repo, faults, run=gh_page_err, **kw)):
            self.assertEqual(program_repair.main([str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_a]), 0)
        self.assertEqual(page_err_calls, ["list"])
        self.assertEqual(combined_bot[0]["body"], "A machine cannot put this right:\n\n    existing\n")
        # site() raising PageError inside real program_pages.check() skips published/outward and marks check_incomplete so open issue stays intact.
        site_err_calls = []

        def gh_site_err(command, **more):
            site_err_calls.append(command[2])
            return mock.Mock(stdout=json.dumps(combined_bot))

        real_check_fn = program_pages.check
        about_ok = {"description": MANIFEST["page"]["line"], "homepage": MANIFEST["page"]["address"].rstrip("/"), "topics": MANIFEST["page"]["topics"]}
        with mock.patch.object(program_repair, "repair_pages", return_value=([], [])), \
                mock.patch.object(program_pages, "family", return_value=MEMBERS), \
                mock.patch.object(program_pages, "site", side_effect=program_pages.PageError(["invalid guide"])) as site_mock, \
                mock.patch.object(program_pages, "check", lambda *a, **kw: real_check_fn(*a, **{**kw, "get": lambda u, **g: (200, json.dumps(about_ok).encode("utf-8"))})), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell_combined(repo, faults, run=gh_site_err, **kw)):
            self.assertEqual(program_repair.main([str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_a]), 0)
        site_mock.assert_called_once()
        self.assertEqual(site_err_calls, ["list"])
        self.assertEqual(combined_bot[0]["body"], "A machine cannot put this right:\n\n    existing\n")
        # outward() treats HTTP 429 as unknown alongside HTTP 404 faults.
        mixed_files = {"index.html": '<a href="https://gone.example/">a</a><a href="https://limit.example/">b</a>'}
        out_old, out_unknown = program_pages.outward(
            mixed_files, "https://sample.example/", "https://github.com/rizonesoft/Sample",
            get=lambda url: (404, b"") if "gone.example" in url else (429, b""),
        )
        self.assertTrue(any("gone.example" in f for f in out_old), out_old)
        self.assertTrue(any("limit.example" in u and "429" in u for u in out_unknown), out_unknown)
        # Changed live HTML in program_repair.main() -> real check() -> published() -> outward() marks incomplete so open issue stays intact.
        html_calls = []

        def gh_html(command, **more):
            html_calls.append(command[2])
            return mock.Mock(stdout=json.dumps(combined_bot))

        built_sample = program_pages.site(near, members=MEMBERS)
        raw_sample = {k: (v if isinstance(v, bytes) else v.encode("utf-8")) for k, v in built_sample.items()}
        sample_base = MANIFEST["page"]["address"].rstrip("/")

        def changed_html_get(url, **kw):
            if "api.github.com/repos/" in url:
                return 200, json.dumps(about_ok).encode("utf-8")
            if url.startswith(sample_base):
                rel = url[len(sample_base):].lstrip("/").partition("?")[0]
                if rel.startswith("nothing-is-here-"):
                    return 404, raw_sample["404.html"]
                if not rel or rel == "index.html":
                    return 200, b'<p>stale</p><a href="https://dead.example/">dead</a>'
                target = rel + "index.html" if rel.endswith("/") else rel
                return 200, raw_sample[target]
            return 200, b""

        with mock.patch.object(program_repair, "repair_pages", return_value=([], [])), \
                mock.patch.object(program_pages, "family", return_value=MEMBERS), \
                mock.patch.object(program_pages, "check", lambda *a, **kw: real_check_fn(*a, **{**kw, "get": changed_html_get})), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell_combined(repo, faults, run=gh_html, **kw)):
            self.assertEqual(program_repair.main([str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_a]), 0)
        self.assertEqual(html_calls, ["list"])
        self.assertEqual(combined_bot[0]["body"], "A machine cannot put this right:\n\n    existing\n")
        # Concurrent push to origin during program_pages.check() (with no automatic repairs) marks unknown and keeps open bot issue intact.
        race_calls = []

        def gh_race(command, **more):
            race_calls.append(command[2])
            return mock.Mock(stdout=json.dumps(combined_bot))

        def check_and_push(*a, **kw):
            other = near.parent / "race-other"
            if other.exists():
                shutil.rmtree(other)
            self.git(near.parent, "clone", "-q", str(far), str(other))
            (other / "concurrent-note.txt").write_text("moved\n", encoding="utf-8")
            self.git(other, "add", "concurrent-note.txt")
            self.git(other, "commit", "-qm", "concurrent push")
            self.git(other, "push", "-q", "origin", "HEAD:main")
            return ["README.md: stale"], []

        with mock.patch.object(program_repair, "repair_pages", return_value=([], [])), \
                mock.patch.object(program_pages, "check", side_effect=check_and_push), \
                mock.patch.object(program_repair, "tell", lambda repo, faults, **kw: real_tell_combined(repo, faults, run=gh_race, **kw)):
            self.assertEqual(program_repair.main([str(near), "--repository", "rizonesoft/Sample", "--expected-sdk", pin_a]), 1)
        self.assertEqual(race_calls, ["list"])
        self.assertEqual(combined_bot[0]["body"], "A machine cannot put this right:\n\n    existing\n")
        # Capture build mutating human README prose is rejected before README regeneration.
        tamper_build = [sys.executable, "-c", "from pathlib import Path; p = Path('README.md'); p.write_text(p.read_text() + '\\ncapture tamper\\n')"]
        with mock.patch.object(program_pages, "screenshots", return_value=[]):
            with self.assertRaisesRegex(program_repair.OperationalError, "outside its generated page marks"):
                program_repair.repair_pages(near, proof=YES, build_cmd=tamper_build, expected_sdk=pin_a)
        # app_build.py --skip-pages requires --no-test.
        bad_build = subprocess.run([sys.executable, "-B", str(ROOT / "tools/app_build.py"), str(near), "--skip-pages"], capture_output=True, text=True)
        self.assertNotEqual(bad_build.returncode, 0)
        self.assertIn("--skip-pages requires --no-test", bad_build.stderr)
        # new_app.py SITE template and program-repair.yml compatibility gating.
        import new_app
        self.assertIn("if: ${{ !failure() && !cancelled() }}", new_app.SITE)
        self.assertNotIn("if: always()", new_app.SITE)
        wf_text = (ROOT / ".github/workflows/program-repair.yml").read_text(encoding="utf-8")
        self.assertIn("steps.pages.outputs.legacy_pin == 'true'", wf_text)
        self.assertIn("steps.pages.outputs.missing_check == 'true'", wf_text)
        self.assertIn("--skip-pages", wf_text)


class FamilyPage(unittest.TestCase):
    def test_site_of_the_sdk_shows_every_row_and_no_state_it_does_not_know(self):
        site_build = site_tool()
        page = site_build.Site.shared(mock.Mock(read=lambda name: (ROOT / name).read_text(encoding="utf-8"), repository_link=lambda target, where: target))
        rows = json.loads((ROOT / "site/family.json").read_text(encoding="utf-8"))["rows"]
        self.assertEqual(re.findall('data-row="([^"]+)"', page.body), [f"{row['consumer']} {row['to']}" for row in rows])
        self.assertEqual(page.body.count("not looked at"), len(rows))


class Facts(unittest.TestCase):
    def faults(self, **change):
        page = {**PAGE, **change}
        return app_json.validate_data({**MANIFEST, "page": {k: v for k, v in page.items() if v is not ...}}, tiers=[0, 1])

    def test_readme_facts_as_they_are_pass(self):
        self.assertEqual(self.faults(), [])
        self.assertEqual(self.faults(address=None, repository=None, highlights=[], screenshots=[]), [])
        two = {k: v for k, v in MANIFEST.items() if k not in ("tier", "entry", "opens", "limits")}
        two["programs"] = [{"name": name, "entry": f"{name.lower()}.exe", "tier": 0} for name in ("Sample", "SampleTool")]
        for page in ({}, {"page": PAGE}):  # a manifest of either form may leave it out
            self.assertEqual(app_json.validate_data({**two, **page}, tiers=[0, 1]), [])
            self.assertEqual(app_json.validate_data({**{k: v for k, v in MANIFEST.items() if k != "page"}, **page}, tiers=[0, 1]), [])

    def test_readme_each_missing_fact_is_named(self):
        for name in PAGE:
            with self.subTest(name):
                self.assertEqual(self.faults(**{name: ...}), [(f"page.{name}", "missing required field")])

    def test_readme_what_is_computed_is_refused(self):
        for name in ("version", "status", "commit", "counts", "release", "license"):
            with self.subTest(name):
                self.assertEqual(self.faults(**{name: "1"}), [(f"page.{name}", "is computed, never written here")])
        self.assertEqual(self.faults(motto="x"), [("page.motto", "unknown key")])
        self.assertEqual(self.faults(unreleased=True), [])
        for wrong in (False, "true", 1):
            self.assertEqual(self.faults(unreleased=wrong), [("page.unreleased", "must be true, or not there: a released version says nothing")])

    def test_readme_each_unsafe_value_is_named(self):
        shot = PAGE["screenshots"][0]
        for where, change in (
            ("page.line", {"line": "Short"}), ("page.line", {"line": "A line with <script>alert(1)</script> in it"}), ("page.line", {"line": "A line that is long " * 10}),
            ("page.line", {"line": "A line that ends <!-- /page:head --> its part"}), ("page.line", {"line": "A line with a\nbreak in the middle of it"}), ("page.line", {"line": 7}),
            ("page.line", {"line": "~~~ opens a piece of code there"}), ("page.line", {"line": "# A heading that nobody asked for"}), ("page.highlights[0]", {"highlights": ["- a list in a list"]}),
            ("page.highlights[0]", {"highlights": ["1. a list with numbers"]}), ("page.highlights[0]", {"highlights": ["    a piece of code"]}), ("page.line", {"line": "See https://bad.example/ for all of it"}),
            ("page.topics", {"topics": []}), ("page.topics", {"topics": ["Windows"]}), ("page.topics", {"topics": ["a", "a"]}), ("page.topics", {"topics": [None]}),
            ("page.address", {"address": "http://sample.impossibleos.co/"}), ("page.address", {"address": "javascript:alert(1)"}), ("page.address", {"address": "https://a.co/) [x](y"}),
            ("page.address", {"address": "https://a.co/../b"}), ("page.address", {"address": "https://user@a.co/"}), ("page.address", {"address": []}),
            ("page.repository", {"repository": "https://gitlab.com/a/b"}), ("page.repository", {"repository": "https://github.com/a/b.git"}), ("page.repository", {"repository": "https://github.com/a/b/c"}),
            ("page.highlights", {"highlights": "text"}), ("page.highlights[1]", {"highlights": ["A good highlight", "[a link](https://a.co/)"]}), ("page.highlights", {"highlights": ["A good highlight"] * 9}),
            ("page.screenshots", {"screenshots": {}}), ("page.screenshots[0]", {"screenshots": [{"name": "a"}]}), ("page.screenshots[0].name", {"screenshots": [{**shot, "name": "../a"}]}),
            ("page.screenshots[0].name", {"screenshots": [{**shot, "name": "con"}]}), ("page.screenshots[1].name", {"screenshots": [shot, shot]}), ("page.screenshots[0].alt", {"screenshots": [{**shot, "alt": "A picture"}]}),
        ):
            with self.subTest(change=change):
                self.assertEqual([field for field, _ in self.faults(**change)], [where])
        self.assertEqual(self.faults(highlights=["64 squares, and 3.5 seconds for each"]), [])
        self.assertEqual([field for field, _ in app_json.validate_data({**MANIFEST, "page": []}, tiers=[0, 1])], ["page"])


class FactsTime(unittest.TestCase):
    alone = "it measures how long an address takes"
    faults = Facts.faults

    def test_readme_a_long_address_is_judged_at_once(self):
        began = time.monotonic()  # each of these once took longer the longer it was, without an end
        for address in ("https://" + "a" * 180, "https://a.co/" + "a" * 180 + "!", "https://a.co/" + "a." * 90 + "!"):
            self.assertEqual([field for field, _ in self.faults(address=address)], ["page.address"])
        self.assertLess(time.monotonic() - began, 5)


class Family(unittest.TestCase):
    def test_readme_list_is_good_and_a_member_without_a_repository_is_not_linked(self):
        self.assertEqual(program_pages.check_family({"members": MEMBERS}), [])
        self.assertEqual([m["name"] for m, _ in program_pages.shown(MEMBERS)], ["Impossible OS"])
        self.assertEqual([a for _, a in program_pages.shown(MEMBERS, "program")], ["https://github.com/rizonesoft/Sample"])

    def test_readme_and_pages_of_the_sdk_show_the_list(self):
        members = program_pages.family()
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for kind in program_pages.KINDS:
            shown = [(m, a) for m, a in program_pages.shown(members, kind) if m["name"] != "Impossible SDK"]
            self.assertGreaterEqual(len(shown), 4)
            for member, address in shown:
                self.assertIn(f"[{member['name']}]({address})", readme)
        for page in ("header.html", "home.html"):  # filled from the list by tools/site/build.py
            text = (ROOT / "site" / page).read_text(encoding="utf-8")
            self.assertIn("{{family}}", text)
            self.assertNotRegex(text, r"https://\w+\.impossibleos\.co")

    def test_readme_list_that_cannot_be_read_ends_each_command_with_its_reason(self):
        import app_build
        site_build, real = site_tool(), program_pages.family
        with tempfile.TemporaryDirectory() as folder:
            root, broken = Path(folder), Path(folder) / "broken.json"
            sample_program.make(root / "program")
            broken.write_bytes(b"\xff")

            def command(module, *arguments):
                with mock.patch.object(sys, "argv", [module.__name__, *arguments]):
                    module.main()
            for path in (root / "none.json", broken, root):  # not there, no text, and an error of the file system
                for name, run, error in (("site", lambda: site_build.Site(ROOT, ROOT / "build/none", run=False), site_build.Drift),
                                         ("readme", lambda: command(program_pages, "readme", str(root / "program")), SystemExit),
                                         ("build", lambda: app_build.hold_pages(root / "program", root, pictures=False), SystemExit)):
                    with self.subTest(name, path=path.name), mock.patch.object(program_pages, "family", lambda *_, path=path: real(path)), \
                            contextlib.redirect_stderr(io.StringIO()) as told, self.assertRaises(error) as ended:
                        run()
                    self.assertIn("the list of the family cannot be read", str(ended.exception) + told.getvalue())

    def test_readme_header_and_home_page_have_the_members_of_the_list_and_no_other(self):
        site_build = site_tool()
        page = site_build.Site(ROOT, ROOT / "build/none", run=False)
        page.status_table = lambda: ""  # it runs tests, and has no member
        size = mock.Mock(return_value=mock.Mock(st_size=2048))
        new = {**page.members[0], "name": "Newcomer", "short": "New", "site": "https://new.impossibleos.co/", "repository": "https://github.com/rizonesoft/New", "header": True}
        for members in (page.members, page.members[1:] + [new, {**new, "name": "New Program", "short": "Prog", "site": "https://prog.impossibleos.co/", "repository": "https://github.com/rizonesoft/Prog", "kind": "program"}]):
            page.members = members
            with mock.patch.object(Path, "stat", size), mock.patch.object(page, "state", lambda row: "Works"):
                parts = page.regions()
            # The whole text of the place of the list on each page, so nothing in it can be missing, wrong, moved or one too many.
            listed = {kind: [(m, m["site"] or m["repository"]) for m in members if m["kind"] == kind and m["repository"] and m["repository"] != page.project["repo_url"]] for kind in ("family", "program")}
            nav = '<a href="docs/">Docs</a><a href="docs/api-base.html">API</a><a href="docs/tiers.html">Tiers</a><a href="docs/status.html">Status</a>'
            for where, text, want in (
                    ("header", re.search(r'aria-label="Main">(.*?)<a href="[^"]+">GitHub</a></nav>', page.header(""), re.S)[1],
                     nav + "".join(f'<a href="{a}" title="{m["name"]}">{m["short"]}</a>' for m, a in listed["family"] if m["header"])),
                    ("home page", re.search(r'<footer><div class="wrap"><span>(.*?)<a href="docs/">Docs</a>', page.home(), re.S)[1], "".join(f'<a href="{a}">{m["name"]}</a>' for m, a in listed["family"])),
                    ("README, family", parts["family"], " · ".join(f"[{m['name']}]({a})" for m, a in listed["family"]) + "\n"),
                    ("README, programs", parts["programs"], "| Program | What it is |\n| --- | --- |\n" + "".join(f"| [{m['name']}]({a}) | {m['line']} |\n" for m, a in listed["program"]))):
                with self.subTest(where, members=len(members)):
                    self.assertEqual(text, want)
            self.assertGreaterEqual(min(len([m for m, _ in listed["family"] if m["header"]]), len(listed["program"])), 2)
            self.assertEqual("https://impossibleos.co/" in [a for _, a in listed["family"]], any(m["name"] == "Impossible OS" for m in members))

    def test_readme_bad_list_is_refused_by_name(self):
        good = MEMBERS[0]
        for where, members in (("members:", []), ("members\\[0\\]:", [{"name": "x"}]), ("members\\[0\\].site", [{**good, "site": "javascript:x"}]), ("members\\[0\\].kind", [{**good, "kind": "x"}]), ("members\\[0\\].header", [{**good, "header": 1}]),
                               ("members\\[0\\].line", [{**good, "line": "<b>x</b>"}]), ("members\\[1\\].name", [good, good]), ("members\\[0\\].repository", [{**good, "repository": "x"}])):
            with self.subTest(where):
                self.assertRegex("\n".join(program_pages.check_family({"members": members})), where)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "family.json"
            for text in ('{"members": [', "[]", '{"members": [], "members": ' + json.dumps(MEMBERS) + "}"):
                path.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(program_pages.PageError, "family.json: "):
                    program_pages.family(path)


if __name__ == "__main__":
    unittest.main()
