"""Unit tests for the Impossible Symbols drawings and tools: icons/source, tools/check_icons.py, tools/winui/icons.py."""

from __future__ import annotations

import ast
import contextlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_icons

sys.path.insert(0, str(ROOT / "icons" / "source"))
sys.path.insert(0, str(ROOT / "tools" / "winui"))
import checks
import workers
import core
import cutback
import export
import fluent
import glyphs2
import icons as compiler
import publish
import icon_run
import land
import segoe
import sheets
from core import Part
from cutback import GAP, SLACK, Ink, cut_back
from glyphs2 import GLYPHS
from more import MORE

ICONS = ROOT / "icons"


def _json(rel):
    return json.loads((ICONS / rel).read_text(encoding="utf-8"))


def _alpha(name, n):
    from render import raster, svg
    parts = GLYPHS[name]["fn"](n)
    return raster(svg(parts, n, "regular", {"fg": "#000000", "acc": "#000000", "bg": "#fff"}), n).split()[3]


def _drawn(part, name, n, style):
    from render import raster, svg
    return raster(svg(part[name]["fn"](n), n, style, {"fg": "#000000", "acc": "#000000", "bg": "#fff"}), n).split()[3]


def _files(d):
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in Path(d).rglob("*") if p.is_file()}


class ModuleTests(unittest.TestCase):
    """One test process loads the symbol tools and the tools of the other folders, each by its bare name."""

    def test_no_symbol_module_shares_its_name_with_another_tool(self):
        mine = {p.stem for p in (ICONS / "source").glob("*.py")}
        self.assertIn("icon_run", mine)
        others = {p.stem: p.relative_to(ROOT).as_posix() for d in ("reference", "tests", "tools", "tools/winui", "tools/winvm", "scripts") for p in (ROOT / d).glob("*.py")}
        self.assertEqual({name: others[name] for name in mine & others.keys()}, {})

    def test_no_drawing_helper_is_defined_twice(self):
        """A symbol calls its helpers when it is drawn, so a second helper of the same name changes symbols far above it.
        A drawing that only its decorator keeps is named `_`, which no code calls."""
        for module in ("glyphs2.py", *sorted(p.name for p in (ICONS / "source").glob("more*.py"))):
            tree = ast.parse((ICONS / "source" / module).read_text(encoding="utf-8"))
            names = [x.name for x in tree.body if isinstance(x, ast.FunctionDef)]
            self.assertEqual(sorted({name for name in names if names.count(name) > 1} - {"_"}), [], module)
            self.assertEqual([x.lineno for x in ast.walk(tree) if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "_"], [], module)


class NameTests(unittest.TestCase):
    """The names and code points against the documented list."""

    def setUp(self):
        self.names = segoe.load()
        self.manifest, self.aliases = _json("manifest.json"), segoe.load_aliases(ICONS / "legacy-aliases.json")

    def wrong(self, complete=False):
        return " | ".join(segoe.disagreements(self.manifest, self.aliases, self.names, complete))

    def entry(self, name):
        return next(e for e in self.manifest if e["name"] == name)

    def test_the_list_and_the_repository_agree(self):
        self.assertEqual((len(self.names), sum(map(len, self.names.values()))), (1577, 1578))
        self.assertEqual(self.names["DefenderApp"], ["U+E83D", "U+F08A"])
        self.assertFalse(set(segoe.LEGACY) & {cp for cps in self.names.values() for cp in cps})
        self.assertGreaterEqual(len(self.manifest), 204)
        self.assertEqual(self.wrong(), "")

    def test_swapped_code_points_are_refused_by_name(self):
        a, b = self.entry("Save"), self.entry("Delete")
        a["codepoint"], b["codepoint"] = b["codepoint"], a["codepoint"]
        self.assertIn("Save: U+E74D is documented as Delete", self.wrong())
        self.assertIn("Delete: U+E74E is documented as Save", self.wrong())

    def test_wrong_repeated_and_malformed_entries_are_refused_by_name(self):
        self.manifest.append(dict(self.entry("Save")))
        self.assertIn("Save: in the manifest twice", self.wrong())
        self.manifest[-1] = {**self.entry("Save"), "name": "Sav"}
        self.assertIn("Sav: not a documented name", self.wrong())
        for bad in ("E74E", "U+74E", "U+e74e", "U+E74E ", 7):
            self.manifest[-1] = {"name": "Broken", "codepoint": bad}
            self.assertIn("Broken: malformed code point", self.wrong(), bad)

    def test_aliases_are_exactly_the_documented_ones(self):
        self.assertEqual({k: v for k, v in self.aliases.items() if k in segoe.LEGACY}, segoe.LEGACY)
        self.aliases["U+E10A"] = "Clear"
        self.assertIn("Clear: alias U+E10A belongs to Cancel", self.wrong())
        del self.aliases["U+E10A"]
        self.assertIn("Cancel: alias U+E10A is missing", self.wrong())
        self.aliases["U+F08A"] = "Shield"
        self.assertIn("Shield: alias U+F08A belongs to DefenderApp", self.wrong())
        self.aliases["U+E700"] = "GlobalNavButton"
        self.assertIn("GlobalNavButton: U+E700 is not a legacy code point", self.wrong())

    def test_a_drawn_name_with_two_code_points_needs_its_alias(self):
        if "DefenderApp" not in GLYPHS:
            self.manifest.append({"name": "DefenderApp", "codepoint": "U+E83D"})
        self.aliases.pop("U+F08A", None)
        self.assertIn("DefenderApp: alias U+F08A is missing", self.wrong())

    def test_complete_refuses_a_partial_set(self):
        self.manifest = [e for e in self.manifest if e["name"] != "Save"]
        self.assertEqual(self.wrong(), "")
        self.assertIn("Save: U+E74E is not drawn", self.wrong(complete=True))

    def test_a_changed_list_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "list.csv"
            p.write_bytes(segoe.LIST.read_bytes().replace(b"E74E,Save", b"E74E,Sale"))
            with self.assertRaisesRegex(segoe.ListError, "is not the recorded"):
                segoe.load(p)

    def test_an_alias_given_twice_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.json"
            p.write_text('{"U+E10A": "Cancel", "U+E10A": "Clear"}', encoding="utf-8")
            with self.assertRaisesRegex(segoe.ListError, "U\\+E10A is given twice"):
                segoe.load_aliases(p)

    def test_the_file_formats_stay_as_impossible_fonts_reads_them(self):
        for e in self.manifest:
            self.assertEqual(list(e), ["name", "codepoint", "meaning", "styles", "mirror"], e["name"])
            self.assertIsInstance(e["mirror"], bool)
            self.assertEqual(e["styles"][0], "regular", e["name"])
        self.assertTrue(all(isinstance(v, str) for v in self.aliases.values()))


class CompilerTests(unittest.TestCase):
    """tools/winui/icons.py: the packed table, and what it refuses."""

    def compile(self, change, expect):
        """Run the compiler over a changed copy of the inputs; it must fail with every text and leave its outputs."""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for f in ("manifest.json", "legacy-aliases.json"):
                shutil.copy(ICONS / f, d / f)
            change(d)
            outs = [d / "x.h", d / "x.c", d / "y.h", d / "y.c"]
            for o in outs:
                o.write_text("old", encoding="utf-8")
            err = io.StringIO()
            argv = ["icons.py", "--icons", str(d), "--h", str(outs[0]), "--c", str(outs[1]), "--more-h", str(outs[2]), "--more-c", str(outs[3])]
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(err):
                self.assertEqual(compiler.main(), 1)
            for text in expect:
                self.assertIn(text, err.getvalue())
            self.assertEqual([o.read_text(encoding="utf-8") for o in outs], ["old"] * 4)

    @staticmethod
    def edit(d, file, old, new):
        text = (d / file).read_text(encoding="utf-8")
        assert old in text, old
        (d / file).write_text(text.replace(old, new), encoding="utf-8")

    def test_bad_inputs_are_refused_by_name(self):
        def swap(d):
            self.edit(d, "manifest.json", "U+E74E", "U+0000")
            self.edit(d, "manifest.json", "U+E74D", "U+E74E")
            self.edit(d, "manifest.json", "U+0000", "U+E74D")
        self.compile(swap, ["Save: U+E74D is documented as Delete", "Delete: U+E74E is documented as Save"])
        self.compile(lambda d: self.edit(d, "manifest.json", "U+E74E", "U+E74"), ["Save: malformed code point 'U+E74'"])
        self.compile(lambda d: self.edit(d, "legacy-aliases.json", "U+E10C", "U+E10A"), ["U+E10A is given twice"])
        with mock.patch.dict(GLYPHS):
            del GLYPHS["Save"]
            self.compile(lambda d: None, ["'Save'", "not found in icons/source/glyphs2.py"])

    def test_an_unknown_path_operation_and_a_full_pool_are_refused(self):
        pool = compiler.PathPool()
        with self.assertRaisesRegex(RuntimeError, "Save regular 16 px: path operation 4 "):
            pool.add([{"cmd": 4}], "Save regular 16 px")
        for d, said in (("M1 1 X2 2", "unknown path command 'X'"), ("M1 1 L2", "")):
            with self.subTest(d), mock.patch.dict(GLYPHS, Save={**GLYPHS["Save"], "fn": lambda n, d=d: [core.Part(d)]}):
                self.compile(lambda d: None, ["Save regular 16 px: ", said])
        with mock.patch.object(compiler, "MAX_COORDS", 40):
            self.compile(lambda d: None, ["more than 40 different coordinates"])

    def test_bad_drawings_of_the_second_part_are_refused_by_name(self):
        with mock.patch.dict(MORE, Zed=MORE["Table"]):
            self.compile(lambda d: None, ["Zed: not in icons/source/more-symbols.csv"])
        with mock.patch.dict(MORE, Table={**MORE["Table"], "fn": lambda n: [core.Part("M1 1 X2 2")]}):
            self.compile(lambda d: None, ["Table regular 16 px: ", "unknown path command 'X'"])
        with mock.patch.object(compiler, "ID_LIMIT", len(GLYPHS) + 3), self.assertRaisesRegex(RuntimeError, r"^\w+: identifier \d+ is the end of"):
            compiler.generate_more(len(GLYPHS) + 1)

    def test_drift_in_each_of_the_four_files_is_named(self):
        real = {"--h": "icon_data.h", "--c": "icon_data.c", "--more-h": "icon_more_data.h", "--more-c": "icon_more_data.c"}
        made = [(ROOT / "ui" / n).read_text(encoding="utf-8") for n in real.values()]
        with tempfile.TemporaryDirectory() as td, mock.patch.object(compiler, "generate", return_value=tuple(made[:2])), \
                mock.patch.object(compiler, "generate_more", return_value=tuple(made[2:])):
            for option, name in real.items():
                changed, err = Path(td) / name, io.StringIO()
                changed.write_text((ROOT / "ui" / name).read_text(encoding="utf-8") + "/* drift */\n", encoding="utf-8")
                for argv, code in (([option, str(changed)], 1), ([], 0)):
                    with mock.patch.object(sys, "argv", ["icons.py", "--check", *argv]), contextlib.redirect_stderr(err), \
                            contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(compiler.main(), code)
                self.assertEqual(err.getvalue(), f"{name} has drifted; run python3 tools/winui/icons.py\n")

    def test_a_failed_replacement_of_the_second_table_is_named_and_a_second_run_completes_the_set(self):
        real = os.replace

        def busy(a, b):
            if Path(b).name == "y.c":
                raise PermissionError(13, "in use")
            real(a, b)
        with tempfile.TemporaryDirectory() as td, mock.patch.object(compiler, "generate", return_value=("    IM_ICON_COUNT = 2,", "c")), \
                mock.patch.object(compiler, "generate_more", return_value=("mh", "mc")):
            d, err = Path(td), io.StringIO()
            argv = ["icons.py", *(x for o, n in (("--h", "x.h"), ("--c", "x.c"), ("--more-h", "y.h"), ("--more-c", "y.c")) for x in (o, str(d / n)))]
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                with mock.patch.object(publish.os, "replace", busy):
                    self.assertEqual(compiler.main(), 1)
                self.assertRegex(err.getvalue(), "in use; already replaced: .*/x.h, .*/x.c, .*/y.h; run the same command again")
                self.assertEqual(compiler.main(), 0)
            self.assertEqual(_files(d), {"x.h": b"    IM_ICON_COUNT = 2,", "x.c": b"c", "y.h": b"mh", "y.c": b"mc"})

    def test_the_compiler_starts_whatever_the_repository_holds(self):
        """Its helpers must not read icons/ before its own checks can name the entry that is wrong."""
        code = """
import pathlib, sys
real = pathlib.Path.read_text
def read(self, *a, **k):
    text = real(self, *a, **k)
    return text.replace("U+E74E", "U+XXYY") if self.name == "manifest.json" else text
pathlib.Path.read_text = read
sys.path.insert(0, "tools/winui")
import icons
sys.exit(icons.main())
"""
        got = subprocess.run([sys.executable, "-c", code, "--check"], cwd=ROOT, capture_output=True, text=True, timeout=300,
                             **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))
        self.assertEqual(got.returncode, 1, got.stderr)
        self.assertIn("icons: Save: malformed code point 'U+XXYY'", got.stderr)
        self.assertNotIn("Traceback", got.stderr)

    def test_the_packed_table_holds_every_coordinate_exactly(self):
        pools = []
        real = compiler.PathPool

        class Kept(real):
            def __init__(self):
                super().__init__()
                self.given = {}
                pools.append(self)

            def add(self, segs, where):
                i = super().add(segs, where)
                self.given.setdefault(i, []).append([(s["cmd"], *(s[f] for f in compiler.SEG_FIELDS[s["cmd"]])) for s in segs])
                return i
        given = []
        lines = compiler.cmd_lines
        with mock.patch.object(compiler, "PathPool", Kept), mock.patch.object(compiler, "cmd_lines", lambda cmds: given.extend(cmds) or lines(cmds)):
            _, c_text = compiler.generate()
        pool, = pools
        self.assertEqual(c_text, (ROOT / "ui" / "icon_data.c").read_text(encoding="utf-8"))

        # Read the table back from the C file itself.
        def table(name):
            body = c_text.split(f" {name}[] = {{", 1)[1].split("};", 1)[0]
            return [int(v) for v in body.replace("{", "").replace("}", "").replace("u", "").replace("\n", " ").split(",") if v.strip()]
        # A command takes four bytes: its operation with the flags, its stroke width as an index, and its path.
        flat, widths = table("im_icon_cmds"), table("im_icon_widths")
        self.assertEqual([(look & 0xF, look & ~0xF, widths[width], path) for look, width, path in zip(*[iter(flat)] * 3)], given)
        self.assertLessEqual(max(flat[0::3] + flat[1::3]), 255)
        back = real()
        back.packed, back.coords, back.refs, back.ops = True, table("im_icon_coords"), table("im_icon_path_refs"), table("im_icon_path_ops")
        flat = table("im_icon_paths")
        back.paths = [tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)]
        self.assertEqual(sorted(pool.given), list(range(len(back.paths))))
        for i, given in pool.given.items():
            for segs in given:
                self.assertEqual(back.decode(i), segs, f"path {i}")
        self.assertLessEqual(set(back.ops), {0, 1, 2, 3, 5}, "arcs are compiled to cubics")
        self.assertEqual(len(set(back.coords)), len(back.coords))
        self.assertLessEqual(max(back.refs), 255)
        places = sum(len(seg) - 1 for i in range(len(back.paths)) for seg in back.decode(i))
        self.assertLess(len(back.refs), 1.4 * places, "the coordinates that are used most take one byte")
        self.assertEqual(len({tuple(back.decode(i)) for i in range(len(back.paths))}), len(back.paths), "equal paths are shared")
        self.assertLess(len(back.ops), 4096, "and so are equal rows of operations, of which 6,700 paths have some 230")

    def test_a_reference_takes_one_byte_for_the_128_most_used_coordinates_and_two_for_the_others(self):
        pool = compiler.PathPool()
        line = lambda x, y: [{"cmd": 1, "x1": x, "y1": y}]
        shapes = [line(x, x + 1) for x in range(0, 600, 2)] + [line(7, y) for y in range(1000, 1300)] + [[{"cmd": 5}]]
        at = [pool.add(s, "here") for s in shapes]
        before = [pool.decode(i) for i in at]
        pool.pack()
        self.assertEqual([pool.decode(i) for i in at], before)
        self.assertEqual(pool.coords[:3], [7, 0, 1], "the most used comes first, and equals stay in their order")
        self.assertEqual(sorted(pool.coords), sorted({*range(600), *range(1000, 1300)}))
        ones = 301 + 127       # 7 in each of its places, and the 127 after it
        self.assertEqual(len(pool.refs), ones + 2 * (1200 - ones))
        start = pool.paths[pool.add(line(126, 127), "here")][0]
        self.assertEqual(pool.refs[start:start + 4], [126, 127, 0x80, 128], "the last two of one byte, and the first of two in the shape after it")
        with mock.patch.object(compiler, "MAX_COORDS", 1), self.assertRaisesRegex(RuntimeError, "here: more than 1 different coordinates"):
            compiler.PathPool().add(line(1, 2), "here")

    def test_a_table_that_a_field_cannot_hold_is_refused(self):
        pool = compiler.PathPool()
        with mock.patch.object(compiler, "MAX_INDEX", 3):
            pool.ops = [0, 1, 1]
            self.assertEqual(pool._ops_at((1, 1), "here"), 1, "what stands there already takes no room")
            with self.assertRaisesRegex(RuntimeError, "here: more than 3 operations"):
                pool._ops_at((5,), "here")
        with mock.patch.object(compiler, "_compile_part_ops", lambda *_: [(0, 0, 0, 0)] * 256), self.assertRaisesRegex(RuntimeError, "Dot regular 16 px: 256 commands"):
            compiler.compile_set([("Dot", "DOT", 16, {"styles": ["regular"], "mirror": False, "codepoint": None})], {"Dot": {"fn": lambda grid: []}}, "here")


class LandTests(unittest.TestCase):
    """One landing is one batch of at most 100 new symbols (D01 T02 s15, s16)."""

    def test_a_batch_above_a_hundred_is_refused_before_anything_is_written(self):
        landed, new = ["Save", "Open"], [f"New{i:03}" for i in range(101)]
        self.assertEqual(land.new_names(landed, [*landed, *new[:100]]), new[:100])
        with self.assertRaisesRegex(land.LandError, "101 new symbols, and a batch holds at most 100: hold 1 back, such as New100"):
            land.new_names(landed, [*landed, *new])
        with self.assertRaisesRegex(land.LandError, "no new symbol"):
            land.new_names(landed, landed)
        with mock.patch.dict(MORE, {n: {} for n in new}), mock.patch.object(land, "run", side_effect=AssertionError("it wrote")), \
                self.assertRaisesRegex(land.LandError, "a batch holds at most 100"):
            land.main()

    def test_a_count_that_is_not_in_the_document_is_refused(self):
        self.assertEqual(land.counted("of 1,438 symbols now", r"[\d,]+ symbols", "1,491 symbols"), "of 1,491 symbols now")
        for text in ("none", "1 symbols and 2 symbols"):
            with self.assertRaises(land.LandError):
                land.counted(text, r"[\d,]+ symbols", "3 symbols")

    def test_a_landing_that_stops_names_every_output_that_is_written_and_those_that_are_not(self):
        steps = list(land.WRITERS)
        for at in range(len(steps)):
            ran = []

            def step(*command):
                name = " ".join(command)
                if name == steps[at]:
                    raise land.LandError("the disk is full")
                ran.append(name)
            written, begun = [], []
            with self.subTest(steps[at]), mock.patch.object(land, "run", step), mock.patch.object(land, "data_kb", lambda: 1), \
                    mock.patch.object(land, "new_names", lambda *_: ["New"]), \
                    mock.patch.object(land, "write_counts", lambda *_: step("write_counts")), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(land.LandError) as why:
                    land.main(written, begun)
                self.assertEqual(written, steps[:at])
                said = land.stopped(why.exception, written, begun)
                self.assertIn("the disk is full", said)
                self.assertIn("run the landing again", said)       # the first writer too: it may have replaced some of its files
                self.assertNotIn("nothing was written", said)
                for i, name in enumerate(steps):
                    self.assertIn(name, said.split("not written, or in part: ")[i >= at])

    def test_a_landing_that_is_refused_before_a_writer_starts_wrote_nothing(self):
        written, begun = [], []
        with mock.patch.object(land, "new_names", side_effect=land.LandError("no new symbol is drawn")), self.assertRaises(land.LandError) as why:
            land.main(written, begun)
        self.assertEqual(land.stopped(why.exception, written, begun), "land: no new symbol is drawn\nnothing was written")

    def test_a_landing_that_stops_leaves_whole_documents_and_the_next_one_finishes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            readme, guide = root / "icons/README.md", root / "docs/guide/drawing.md"
            before = {readme: "It has 1,438 symbols, 6,000 SVGs, in the same shape, by about 772 KB.\n", guide: "A second part of the set, 1,438 symbols, grows a program by about 772 KB.\n"}
            for path, text in before.items():
                path.parent.mkdir(parents=True)
                path.write_text(text, encoding="utf-8")
            real, calls = os.replace, []

            def stops(a, b):
                calls.append(b)
                if len(calls) == 2:
                    raise OSError(28, "the disk is full")
                real(a, b)
            with mock.patch("os.replace", stops), self.assertRaisesRegex(publish.PublishError, 'already replaced'):
                land.write_counts(root, 1491, 6200, 800)
            after = {readme: before[readme].replace("1,438", "1,491").replace("6,000", "6,200").replace("772", "800"), guide: before[guide].replace("1,438", "1,491").replace("772", "800")}
            for path in before:
                self.assertIn(path.read_text(encoding="utf-8"), (before[path], after[path]), "half a document")
            land.write_counts(root, 1491, 6200, 800)
            self.assertEqual({path: path.read_text(encoding="utf-8") for path in after}, after)
            self.assertEqual(sorted(p.name for p in root.rglob("*") if p.is_file()), ["README.md", "drawing.md"], "a temporary file is left")


class PublishTests(unittest.TestCase):
    """Whole outputs: nothing half done, and a second run completes the set."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.d = Path(self.td.name)
        for n in "abc":
            (self.d / n).write_text("old " + n, encoding="utf-8")
        self.new = {self.d / n: "new " + n for n in "abc"}

    def test_an_option_is_never_taken_for_the_output_folder(self):
        for tool in (export, sheets):
            for argv in (["--help"], ["a", "b"]):
                with self.subTest(tool=tool.__name__, argv=argv), contextlib.redirect_stderr(io.StringIO()) as err, \
                        mock.patch.object(tool, "publish", side_effect=AssertionError("it wrote")):
                    self.assertEqual(tool.main(argv), 2)
                    self.assertIn("usage", err.getvalue())

    def test_a_failed_write_changes_nothing(self):
        real = Path.open

        def full(path, *a, **k):
            if path.name.startswith(".c."):
                raise OSError(28, "No space left on device")
            return real(path, *a, **k)
        before = _files(self.d)
        with mock.patch.object(Path, "open", full), self.assertRaisesRegex(publish.PublishError, "no file was replaced"):
            publish.publish(self.new)
        self.assertEqual(_files(self.d), before)

    def test_a_failed_second_replacement_is_named_and_repaired_by_a_second_run(self):
        real = os.replace

        def busy(a, b):
            if Path(b).name == "b":
                raise PermissionError(13, "in use")
            real(a, b)
        with mock.patch.object(publish.os, "replace", busy), self.assertRaisesRegex(publish.PublishError, "already replaced: .*/a; "):
            publish.publish(self.new)
        self.assertEqual(_files(self.d), {"a": b"new a", "b": b"old b", "c": b"old c"})
        (self.d / f".b.0123{publish.LEFTOVER}").write_text("left by a stopped run", encoding="utf-8")
        publish.publish(self.new)
        self.assertEqual(_files(self.d), {n: f"new {n}".encode() for n in "abc"})

    def test_a_temporary_file_never_takes_the_name_of_an_output_or_of_another_file(self):
        out = {self.d / "a": "new a", self.d / "a.tmp": "new a.tmp"}
        (self.d / "a.tmp").write_text("old a.tmp", encoding="utf-8")
        (self.d / "b.tmp").write_text("the user's own", encoding="utf-8")
        before, real = _files(self.d), Path.open

        def full(path, *a, **k):
            if path.name.startswith(".a.tmp."):
                raise OSError(28, "No space left on device")
            return real(path, *a, **k)
        with mock.patch.object(Path, "open", full), self.assertRaisesRegex(publish.PublishError, "no file was replaced"):
            publish.publish(out)
        self.assertEqual(_files(self.d), before)
        publish.publish({**out, self.d / "b": "new b"})
        self.assertEqual(_files(self.d), {**before, "a": b"new a", "a.tmp": b"new a.tmp", "b": b"new b"})

    def test_a_half_done_set_names_each_file_with_its_folder(self):
        out = {self.d / st / "Save.svg": st for st in ("accent", "filled", "regular")}
        real = os.replace

        def busy(a, b):
            if Path(b).parent.name == "regular":
                raise PermissionError(13, "in use")
            real(a, b)
        with mock.patch.object(publish.os, "replace", busy), \
                self.assertRaisesRegex(publish.PublishError, "already replaced: .*/accent/Save.svg, .*/filled/Save.svg; "):
            publish.publish(out)

    def small(self):
        return mock.patch.multiple(export, GLYPHS={n: GLYPHS[n] for n in ("Save", *dict.fromkeys(segoe.LEGACY.values()))}, MORE={})

    def test_export_builds_everything_before_the_first_file_changes(self):
        out, err = self.d / "icons", io.StringIO()
        with self.small(), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(export.main([str(out)]), 0)
        before = _files(out)
        self.assertIn("filled/Save.20.svg", before)
        for late, said in (({"Zed": GLYPHS["Save"]}, "Zed: "), ({"Copy": {**GLYPHS["Copy"], "fn": lambda n: 1 / 0}}, None)):
            with self.small(), mock.patch.dict(export.GLYPHS, late), contextlib.redirect_stderr(err):
                if said is None:
                    self.assertRaises(ZeroDivisionError, export.main, [str(out)])
                else:
                    self.assertEqual(export.main([str(out)]), 1)
                    self.assertIn(said, err.getvalue())
            self.assertEqual(_files(out), before)

    def test_export_retires_a_style_and_finishes_a_stopped_removal(self):
        out = self.d / "icons"
        quiet = contextlib.redirect_stdout(io.StringIO())
        with self.small(), quiet:
            self.assertEqual(export.main([str(out)]), 0)
        (out / "regular" / "notes.txt").write_text("not ours", encoding="utf-8")
        plain = {**GLYPHS["Save"], "styles": ("regular",)}
        real, err = Path.unlink, io.StringIO()

        def stuck(path, missing_ok=False):
            if path.name == "Save.svg":
                raise PermissionError(13, "in use")
            real(path, missing_ok=missing_ok)
        with self.small(), mock.patch.dict(export.GLYPHS, Save=plain), quiet:
            with mock.patch.object(Path, "unlink", stuck), contextlib.redirect_stderr(err):
                self.assertEqual(export.main([str(out)]), 1)
            self.assertRegex(err.getvalue(), "already replaced: .*Save.20.svg; run the same command again")
            self.assertEqual(export.main([str(out)]), 0)
        got = {f for f in _files(out) if "Save" in f}
        self.assertEqual(got, {"regular/Save.svg", "regular/Save.20.svg"})
        self.assertIn("regular/notes.txt", _files(out))


FAKE = """import json, subprocess, sys, time
from pathlib import Path
out, cards = sys.argv[1], sys.argv[2:]
names = cards[::3]
d = Path(out).parent
n = 0
while True:                                                # calls run side by side: each takes its own number
    try:
        with (d / f"call{n}").open("x") as f:
            f.write(" ".join(names))
        break
    except FileExistsError:
        n += 1
alone = json.loads((d / "alone").read_text()) if (d / "alone").exists() else {}
step = alone[names[0]] if len(names) == 1 and names[0] in alone else (d / "script").read_text().split()[n]
if step == "hang":
    kid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    (d / "kid").write_text(str(kid.pid))
    time.sleep(60)
if step == "fail":
    sys.exit(3)
said = {"pass": '{"verdict": "PASS", "defects": []}', "fix": '{"verdict": "FIX", "defects": ["the tail is grey"]}',
        "text": "Looks good to me: PASS", "half": '{"verdict": "PASS", "def', "both": '{"verdict": "PASS", "defects": ["grey"]}',
        "empty": '{"verdict": "FIX", "defects": []}', "bare": '{"verdict": "PASS"}'}
if len(names) > 1 and step != "silent":                    # one word for each name, then any names not asked for
    words = step.split(",")
    entries = []
    for name, word in zip(names + words[len(names):], words[:len(names)] + ["pass"] * len(words[len(names):])):
        if word != "drop":
            entries += [{"name": name, **json.loads(said[word.removesuffix("2")])}] * (2 if word.endswith("2") else 1)
    Path(out).write_text(json.dumps({"reviews": entries}), encoding="utf-8")
elif step != "silent":
    Path(out).write_text(said[step], encoding="utf-8")
"""


class ReviewTests(unittest.TestCase):
    """icons/source/icon_run.py review against a fake reviewer."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.d = Path(self.td.name)
        self.store = self.d / "verdicts.json"
        (self.d / "fake.py").write_text(FAKE, encoding="utf-8")

    def review(self, script, timeout=30):
        for p in (self.d / "out").glob("call*"):
            p.unlink()
        (self.d / "out").mkdir(exist_ok=True)
        (self.d / "out" / "script").write_text(script, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = icon_run.main(["review", "Save", "--again", "--reviewer", str(self.d / "fake.py"), "--timeout", str(timeout),
                                  "--out", str(self.d / "out"), "--verdicts", str(self.store)])
        return code, json.loads(self.store.read_text(encoding="utf-8"))["Save"], len(list((self.d / "out").glob("call*")))

    def test_a_pass_and_a_fix_are_stored_with_the_drawing_they_judged(self):
        code, v, calls = self.review("pass")
        self.assertEqual((code, v["verdict"], v["defects"], calls), (0, "PASS", [], 1))
        self.assertEqual(v["drawing"], export.drawing_digest("Save", GLYPHS["Save"]))
        self.assertRegex(v["reviewed"], r"^\d{4}-\d\d-\d\d$")
        code, v, calls = self.review("fix")
        self.assertEqual((code, v["verdict"], v["defects"], calls), (1, "FIX", ["the tail is grey"], 1))

    def test_an_error_is_tried_once_more(self):
        code, v, calls = self.review("fail pass")
        self.assertEqual((code, v["verdict"], calls), (0, "PASS", 2))

    def test_no_bad_answer_after_a_pass_counts_as_one(self):
        for bad in ("fail", "text", "half", "silent", "both", "empty", "bare"):
            with self.subTest(bad):
                self.assertEqual(self.review("pass")[1]["verdict"], "PASS")
                code, v, calls = self.review(f"{bad} {bad} pass")
                self.assertEqual((code, v["verdict"], calls), (1, "ERROR", 2))

    def test_only_a_reply_that_is_the_verdict_and_nothing_else_counts(self):
        good = '{"verdict":"PASS","defects":[]}'
        self.assertEqual(icon_run.verdict_in(f" {good}\n"), {"verdict": "PASS", "defects": []})
        for bad in (f"[{good}", f"[{good}]", f"Cannot review. Example: {good}", f"{good}\nThe card was not readable.", f"{good}{good}",
                    '{"reply":' + good, '{"reply":' + good + "}", '{"verdict":"PASS"}', '{"verdict":"PASS","defects":[],"note":"cut"}', "", "null"):
            with self.subTest(bad), self.assertRaises(ValueError):
                icon_run.verdict_in(bad)

    def test_a_hung_reviewer_is_stopped_with_its_children(self):
        code, v, calls = self.review("hang hang", timeout=3)
        self.assertEqual((code, v["verdict"], calls), (1, "ERROR", 2))
        pid = int((self.d / "out" / "kid").read_text())
        for _ in range(50):
            if not self.alive(pid):
                return
            time.sleep(0.1)
        self.fail("the reviewer's child is still running")

    def run_names(self, script, *args, alone=None):
        out = self.d / "out"
        out.mkdir(exist_ok=True)
        for p in [*out.glob("call*"), *out.glob("alone")]:
            p.unlink()
        if alone:                                             # what a call for that one name answers, in any order
            (out / "alone").write_text(json.dumps(alone), encoding="utf-8")
        (out / "script").write_text(script, encoding="utf-8")
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
            code = icon_run.main(["review", *args, "--reviewer", str(self.d / "fake.py"), "--out", str(out),
                                  "--verdicts", str(self.store)])
        calls = sorted(p.read_text() for p in out.glob("call*"))
        return code, json.loads(self.store.read_text(encoding="utf-8")), calls, said.getvalue()

    def test_names_share_a_call_and_each_gets_its_own_stored_verdict(self):
        code, v, calls, _ = self.run_names("pass,fix " * 4, "Save", "Copy", "Cut", "Paste", "Save", "--group", "2",
                                           alone={"Save": "pass", "Cut": "pass"})
        self.assertEqual(calls, ["Cut", "Cut Paste", "Save", "Save Copy"])
        self.assertEqual(code, 1)
        self.assertEqual({n: set(r) for n, r in v.items()}, {n: {"verdict", "defects", "drawing", "reviewed"} for n in ("Save", "Copy", "Cut", "Paste")})
        self.assertEqual({n: r["verdict"] for n, r in v.items()}, {"Save": "PASS", "Copy": "FIX", "Cut": "PASS", "Paste": "FIX"})
        for name, r in v.items():
            self.assertEqual(r["drawing"], export.drawing_digest(name, GLYPHS[name]))

    def test_a_shared_call_can_find_a_fault_and_cannot_pass_a_name(self):
        code, v, calls, _ = self.run_names("pass,fix fix", "Save", "Copy")
        self.assertEqual(calls, ["Save", "Save Copy"])                   # the FIX is stored as it is
        self.assertEqual((code, v["Save"]["verdict"], v["Copy"]["verdict"]), (1, "FIX", "FIX"))

    def test_a_confirmation_that_errors_is_tried_once_more_and_never_passes(self):
        code, v, calls, _ = self.run_names("pass,pass fail pass pass", "Save", "Copy")
        self.assertEqual((code, calls), (0, ["Copy", "Save", "Save", "Save Copy"]))
        code, v, calls, _ = self.run_names("pass,pass fail fail pass", "Save", "Copy", "--again")
        self.assertEqual((code, v["Save"]["verdict"], v["Copy"]["verdict"]), (1, "ERROR", "PASS"))

    def test_a_group_of_one_is_asked_once(self):
        code, _, calls, _ = self.run_names("pass pass", "Save", "Copy", "--group", "1")
        self.assertEqual((code, calls), (0, ["Copy", "Save"]))

    def test_a_call_holds_six_names_unless_told_otherwise(self):
        names = list(GLYPHS)[:7]
        _, _, calls, _ = self.run_names(" ".join(["silent"] * 4), *names)
        self.assertEqual(sorted(len(c.split()) for c in calls), [1, 1, 6, 6])

    def test_a_name_without_its_own_verdict_is_asked_again_and_is_never_a_pass(self):
        for word in ("drop", "pass2", "bare", "both", "empty"):
            with self.subTest(word):
                alone = "silent" if word in ("drop", "pass2") else word    # the name left over is asked alone
                code, v, calls, _ = self.run_names(f"pass,{word},pass {alone} pass pass", "Save", "Copy", "Cut", "--again")
                self.assertEqual(calls, ["Copy", "Cut", "Save", "Save Copy Cut"])
                self.assertEqual((code, v["Save"]["verdict"], v["Copy"]["verdict"], v["Cut"]["verdict"]), (1, "PASS", "ERROR", "PASS"))

    def test_a_reply_that_names_another_symbol_stands_for_nobody_else(self):
        code, v, calls, _ = self.run_names("pass,drop,Paste silent pass", "Save", "Copy")
        self.assertEqual((code, v["Save"]["verdict"], v["Copy"]["verdict"], sorted(v)), (1, "PASS", "ERROR", ["Copy", "Save"]))

    def test_only_a_drawing_that_was_not_judged_is_judged(self):
        self.assertEqual(self.run_names("pass,fix pass", "Save", "Copy")[0], 1)
        code, _, calls, said = self.run_names("", "Save", "Copy")
        self.assertEqual((code, calls), (1, []))                      # the stored FIX still counts as not passed
        self.assertIn("stored review", said)
        self.assertEqual(self.run_names("", "Save")[0], 0)
        self.assertEqual(self.run_names("pass,pass pass pass", "Save", "Copy", "--again")[2], ["Copy", "Save", "Save Copy"])
        stored = json.loads(self.store.read_text(encoding="utf-8"))
        stored["Save"]["drawing"] = "0" * 16                          # drawn anew since
        stored["Copy"]["verdict"] = "ERROR"
        self.store.write_text(json.dumps(stored), encoding="utf-8")
        self.assertEqual(self.run_names("pass,pass,pass pass pass pass", "Save", "Copy", "Cut")[2], ["Copy", "Cut", "Save", "Save Copy Cut"])

    def test_only_one_whole_list_of_reviews_is_read(self):
        one = {"name": "Save", "verdict": "PASS", "defects": []}
        good = json.dumps({"reviews": [one]})
        self.assertEqual(icon_run.verdicts_in(good, ["Save"]), {"Save": {"verdict": "PASS", "defects": []}})
        for bad in ("", "null", f"[{good}]", f"Here: {good}", good[:-2], json.dumps([one]), json.dumps(one),
                    json.dumps({"reviews": [one], "note": "cut"}), json.dumps({"reviews": one})):
            with self.subTest(bad), self.assertRaises(ValueError):
                icon_run.verdicts_in(bad, ["Save"])
        for entry in ({**one, "name": "save"}, {**one, "name": 1}, {**one, "extra": 1}, {**one, "verdict": "OK"}, "Save: PASS"):
            with self.subTest(entry):
                self.assertEqual(icon_run.verdicts_in(json.dumps({"reviews": [entry]}), ["Save"])["Save"]["verdict"], "ERROR")

    @staticmethod
    def alive(pid):
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout
            return str(pid) in out
        try:
            return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False

    def test_a_failed_save_keeps_the_earlier_verdicts(self):
        self.assertEqual(self.review("pass")[0], 0)
        before = self.store.read_bytes()
        with mock.patch.object(publish.os, "replace", side_effect=OSError(28, "No space left on device")):
            self.assertEqual(self.review("fix")[0], 1)
        self.assertEqual(self.store.read_bytes(), before)
        self.assertEqual(self.review("fix")[1]["verdict"], "FIX")


CODEX = """#!%s
import json, sys
from pathlib import Path
args = sys.argv[1:]
out = Path(args[args.index("-o") + 1])
with (out.parent / "codex-calls").open("a") as f:
    f.write(json.dumps(args) + "\\n")
cards = [Path(args[i + 1]).stem for i, a in enumerate(args) if a == "-i"]
one = {"verdict": "PASS", "defects": []}
out.write_text(json.dumps(one if len(cards) == 1 else {"reviews": [{"name": n, **one} for n in cards]}))
"""


@unittest.skipIf(os.name == "nt", "a script stands in for codex on the PATH, and review.sh runs under bash")
class ReviewScriptTests(unittest.TestCase):
    """icons/source/review.sh, through icon_run.py, with a fake codex first on the PATH."""

    def call(self, *names):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "bin").mkdir()
            (d / "bin" / "codex").write_text(CODEX % sys.executable, encoding="utf-8")
            (d / "bin" / "codex").chmod(0o755)
            (d / "config.toml").write_text("[mcp_servers.slow]\ncommand = 'x'\n", encoding="utf-8")
            env = {"PATH": f"{d / 'bin'}{os.pathsep}{os.environ['PATH']}", "CODEX_HOME": str(d)}
            with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(shutil.which("codex"), str(d / "bin" / "codex"))
                code = icon_run.main(["review", *names, "--out", str(d / "out"), "--verdicts", str(d / "verdicts.json")])
            calls = [json.loads(line) for line in (d / "out" / "codex-calls").read_text().splitlines()]
            return code, json.loads((d / "verdicts.json").read_text()), calls

    def test_one_card_and_several_cards_are_asked_under_the_same_rules(self):
        code, v, [one] = self.call("Save")
        self.assertEqual((code, v["Save"]["verdict"]), (0, "PASS"))
        code, v, [many, *alone] = self.call("Save", "Copy", "Cut")
        self.assertEqual([[Path(a[i + 1]).name for i, x in enumerate(a) if x == "-i"] for a in alone],
                         [["Save.png"], ["Copy.png"], ["Cut.png"]])
        self.assertEqual((code, [r["verdict"] for r in v.values()]), (0, ["PASS"] * 3))
        for args, names in ((one, ["Save"]), (many, ["Save", "Copy", "Cut"])):
            self.assertEqual(args[:5], ["exec", "-c", "mcp_servers.slow.enabled=false", "-s", "read-only"])
            self.assertEqual([Path(args[i + 1]).name for i, a in enumerate(args) if a == "-i"], [f"{n}.png" for n in names])
            self.assertEqual(args[-3], "-o")                          # -i takes every word up to the next option
        rules = one[-1][one[-1].index("Rules: "):one[-1].index(" Reply with JSON only:")]
        self.assertIn(rules, many[-1])
        self.assertIn('Review ONE glyph, "Save" (meaning: ' + GLYPHS["Save"]["meaning"] + ")", one[-1])
        for i, n in enumerate(("Save", "Copy", "Cut"), 1):
            self.assertIn(f'\n{i}. "{n}" (meaning: {GLYPHS[n]["meaning"]})', many[-1])
        self.assertIn("on its own", many[-1])


class IconGateTests(unittest.TestCase):
    """tools/check_icons.py: verdicts, final calls, artists, published files, sheets and counts."""

    def test_repository_reviews_and_names_pass(self):
        manifest = _json("manifest.json")
        digests = {n: export.drawing_digest(n, g) for n, g in GLYPHS.items()}
        calls = check_icons.final_calls((ICONS / "README.md").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(calls), 19)
        self.assertEqual(check_icons.check_verdicts(manifest, _json("review/astra-verdicts.json"), calls, digests), [])
        self.assertEqual(check_icons.check_names(manifest, _json("legacy-aliases.json"), _json("review/artists.json")), [])

    def test_only_a_current_pass_or_a_matching_final_call_is_accepted(self):
        now, day = "a" * 16, "2026-12-22"
        fix = {"verdict": "FIX", "defects": ["x"], "drawing": now, "reviewed": day}
        row = f"| `G` | the tip | `{now}` | {check_icons.review_id(fix)} |\n"

        def errors(verdict, readme=""):
            calls = check_icons.final_calls(f"# Icons\n\n## Review record\n\n- **G:** kept.\n\n### Final calls\n\n{readme}\n## Next\n")
            return " | ".join(check_icons.check_verdicts([{"name": "G"}], {"G": verdict} if verdict else {}, calls, {"G": now}))
        self.assertEqual(errors({**fix, "verdict": "PASS"}), "")
        self.assertEqual(errors(fix, row), "")
        self.assertIn("G: no review", errors(None, row))
        self.assertIn("G: the review gave 'ERROR'", errors({**fix, "verdict": "ERROR"}, row))
        self.assertIn("G: the review judged drawing bbbb", errors({**fix, "verdict": "PASS", "drawing": "b" * 16}))
        self.assertIn("G: the review judged drawing bbbb", errors({**fix, "drawing": "b" * 16}, row.replace(now, "b" * 16)))
        self.assertIn("G: FIX, and no row", errors(fix))                          # a bold name in the record is not enough
        self.assertIn("G: FIX, and no row", errors(fix, row.replace("the tip", " ")))
        self.assertIn("G: the final call answers", errors(fix, row.replace(now, "b" * 16)))
        self.assertIn("G: the final call answers", errors({**fix, "reviewed": "2026-12-23"}, row))
        self.assertIn("G: the final call answers", errors({**fix, "defects": ["another fault"]}, row))    # found on the same day
        self.assertIn("G: FIX, and no row", errors(fix, row.replace(check_icons.review_id(fix), day)))    # a day names no review

    def test_a_row_stands_only_for_a_symbol_that_needs_one(self):
        verdicts = {**_json("review/astra-verdicts.json"), **_json("more/astra-verdicts.json")}
        calls = check_icons.final_calls((ICONS / "README.md").read_text(encoding="utf-8"))
        self.assertEqual([n for n in calls if verdicts[n]["verdict"] == "PASS"], [])

    def test_the_gates_never_ask_for_more_processes_than_windows_can_wait_on(self):
        used = []
        with mock.patch.object(workers.os, "cpu_count", return_value=256), mock.patch.dict(workers.os.environ, GITHUB_ACTIONS="true", BOSUN_SLOT=""):
            for module, run in ((check_icons, lambda: check_icons.check_gates([])), (icon_run, lambda: icon_run.main(["check", "Save"]))):
                with mock.patch.object(module.cf, "ProcessPoolExecutor", side_effect=lambda max_workers: used.append(max_workers) or 1 / 0), \
                        self.assertRaises(ZeroDivisionError):
                    run()
        self.assertEqual(used, [61, 61])

    def test_a_missing_or_other_artist_is_refused(self):
        manifest, artists = _json("manifest.json"), _json("review/artists.json")
        del artists["Save"]
        artists["Copy"] = "Someone"
        got = " | ".join(check_icons.check_names(manifest, _json("legacy-aliases.json"), artists))
        self.assertIn("Save: artist is None", got)
        self.assertIn("Copy: artist is 'Someone'", got)

    def test_published_files_sheets_and_counts_are_held_to_the_drawings(self):
        few = {n: GLYPHS[n] for n in ("Save", *dict.fromkeys(segoe.LEGACY.values()))}
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            files = export.build(few, segoe.LEGACY)
            publish.publish({d / rel: text for rel, text in files.items()})
            publish.publish({d / f"final-{st}.png": sheets.sheet(st, few) for st in export.STYLES})
            svgs = len(files) - 1
            (d / "README.md").write_text(f"{len(few)} glyphs, {svgs} SVGs.", encoding="utf-8")
            self.assertEqual(check_icons.check_published(d, files) + check_icons.check_catalogue(d, few), [])
            (d / "regular" / "Save.svg").write_text("<svg/>", encoding="utf-8")
            (d / "filled" / "Save.20.svg").unlink()
            (d / "accent" / "Ghost.svg").write_text("<svg/>", encoding="utf-8")
            got = " | ".join(check_icons.check_published(d, files))
            self.assertIn("regular/Save.svg: not the present drawing", got)
            self.assertIn("filled/Save.20.svg: missing", got)
            self.assertIn("accent/Ghost.svg: no such symbol or style", got)
            more = {**few, "Copy": GLYPHS["Copy"]}
            got = " | ".join(check_icons.check_catalogue(d, more))
            for st in more["Copy"]["styles"]:
                self.assertIn(f"final-{st}.png: not the present symbols", got)
            self.assertIn(f"README.md: does not say '{len(more)} glyphs", got)


class SecondPartTests(unittest.TestCase):
    """icons/more/: the names of Fluent, the symbols without a code point, and what the checks refuse."""

    def setUp(self):
        self.names, self.new, self.old = fluent.load()

    def wrong(self, complete=False, drawn=MORE):
        return " | ".join(fluent.disagreements(self.names, self.new, self.old, segoe.load(), drawn, complete))

    def row(self, name):
        return next(r for r in self.names if r["fluent"] == name)

    def test_every_fluent_name_leads_somewhere_or_says_why_not(self):
        self.assertEqual(len(self.names), 3041)
        self.assertEqual(self.wrong(), "")
        self.assertEqual({**self.old, **self.new}[self.row("Table")["symbol"]], self.new["Table"])

    def test_wrong_rows_are_refused_by_name(self):
        for change, said in (
                (lambda: self.names.remove(self.row("Table")), "not the recorded"),
                (lambda: self.row("Table").update(fluent="Tablet"), "not the recorded"),
                (lambda: self.names[0].update(fluent=self.names[1]["fluent"]), "not the recorded"),
                (lambda: self.row("Table").update(symbol="Nowhere"), "Table: leads to Nowhere, which is in neither part"),
                (lambda: self.row("Table").update(symbol=""), "Table: leads to no symbol and has no reason"),
                (lambda: self.row("Table").update(symbol="", left_out="too hard"), "Table: left out for 'too hard'"),
                (lambda: self.row("Table").update(left_out="size"), "Table: leads to Table and is left out as well"),
                (lambda: self.new.update(SAVE="edit"), "SAVE: differs from Save by the case of its letters at most"),
                (lambda: self.new.update({"3D": "things"}), "3D: not a name for a C identifier"),
                (lambda: self.new.update(Spare="things"), "Spare: no Fluent name leads to it"),
                (lambda: self.new.update(Table="stuff"), "Table: role 'stuff' is not one of"),
                (lambda: self.old.pop("Save"), "Save: no role in roles.csv")):
            self.setUp()
            change()
            self.assertIn(said, self.wrong(), said)

    def test_a_planned_symbol_is_only_wrong_when_the_set_must_be_complete(self):
        few = {n: MORE[n] for n in MORE if n != "Table"}
        self.assertEqual(self.wrong(drawn=few), "")
        self.assertIn("Table: not drawn", self.wrong(True, few))
        self.assertIn("Zed: drawn, and not in more-symbols.csv", self.wrong(drawn={**few, "Zed": MORE["Table"]}))

    def test_the_repository_passes(self):
        self.assertEqual(check_icons.check_more(MORE, _json("more/artists.json")) + check_icons.check_first_part(ICONS), [])

    def test_every_identifier_of_the_index_is_one_of_the_headers(self):
        heads = [set(re.findall(r"\bIM_ICON_\w+", (ROOT / "ui" / name).read_text(encoding="utf-8")))
                 for name in ("icon_data.h", "icon_more_data.h")]
        index = _json("index.json")
        self.assertEqual([e["c"] for e in index if e["c"] not in heads[e["codepoint"] is None]], [])
        self.assertEqual(len({e["c"] for e in index}), len(index))

    def test_published_files_artists_verdicts_and_index_are_held_to_the_drawings(self):
        few = {n: MORE[n] for n in ("Table", "DocumentAdd" if "DocumentAdd" in MORE else "MailAdd")}
        other = [*few][1]
        with tempfile.TemporaryDirectory() as td:
            d, files = Path(td), export.build_more({"Save": GLYPHS["Save"]}, few)
            publish.publish({d / rel: text for rel, text in files.items()})
            publish.publish({d / "more" / f"final-{st}.png": sheets.sheet(st, few) for st in export.STYLES})
            svgs = len(files) - 1
            (d / "README.md").write_text(f"2 symbols, {svgs} SVGs.", encoding="utf-8")
            self.assertEqual(check_icons.check_published(d, files) + check_icons.check_catalogue(d, few, "more"), [])
            index = json.loads((d / "index.json").read_text(encoding="utf-8"))
            self.assertEqual([e["name"] for e in index], ["Save", *sorted(few, key=[*self.new].index)])
            self.assertEqual(index[0]["codepoint"], "U+E74E")
            table = next(e for e in index if e["name"] == "Table")
            self.assertEqual((table["codepoint"], table["sizes"], table["mirror"]), (None, [16, 20], False))
            self.assertIn("Table", table["fluent"])
            self.assertEqual((index[0]["c"], table["c"]), ("IM_ICON_SAVE", "IM_ICON_TABLE"))
            (d / "more" / "regular" / "Table.svg").write_text("<svg/>", encoding="utf-8")
            (d / "more" / "filled" / "Table.20.svg").unlink()
            for name in ("Ghost.svg", "Table-copy.svg", "Table.24.svg"):
                (d / "more" / "accent" / name).write_text("<svg/>", encoding="utf-8")
            table["role"] = "things"
            (d / "index.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
            got = " | ".join(check_icons.check_published(d, files))
            for said in ("more/regular/Table.svg: not the present drawing", "more/filled/Table.20.svg: missing",
                         "more/accent/Ghost.svg: no such symbol or style", "more/accent/Table-copy.svg: no such symbol or style",
                         "more/accent/Table.24.svg: no such symbol or style", "index.json: not the present entries: Table; run"):
                self.assertIn(said, got)
            for text, said in (("[]", f"entries: Save, {index[1]['name']}, {index[2]['name']};"), ("{", "it is no list of symbols"),
                               (files["index.json"].replace("\n", ""), "the same ones, in another order or form")):
                (d / "index.json").write_text(text, encoding="utf-8")
                self.assertIn(said, " | ".join(check_icons.check_published(d, files)))
            self.assertIn("more/final-filled.png: not the present symbols", " | ".join(check_icons.check_catalogue(d, {"Table": few["Table"]}, "more")))
        self.assertIn(f"{other}: artist is None", " | ".join(check_icons.check_more(few, {"Table": check_icons.ARTIST})))
        self.assertIn("Zed: has an artist, and no drawing", " | ".join(check_icons.check_more(few, {**dict.fromkeys(few, check_icons.ARTIST), "Zed": "x"})))
        stale = {n: {**v, "drawing": "b" * 16} if n == "Table" else v for n, v in _json("more/astra-verdicts.json").items()}
        self.assertIn("Table: the review judged drawing bbbb", " | ".join(check_icons.check_verdicts(
            [{"name": n} for n in few], stale, {}, {n: export.drawing_digest(n, g) for n, g in few.items()})))

    def test_one_changed_byte_in_a_file_of_the_first_part_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for rel in ("manifest.json", "legacy-aliases.json", "review/artists.json", "regular/Save.svg", "accent/Save.svg"):
                (d / rel).parent.mkdir(exist_ok=True)
                shutil.copy(ICONS / rel, d / rel)
            with mock.patch.object(export, "FIRST_PART", d / "digest"):
                export.FIRST_PART.write_text(export.first_part_digest(d) + "\n", encoding="ascii")
                self.assertEqual(check_icons.check_first_part(d), [])
                for rel in ("manifest.json", "review/artists.json", "regular/Save.svg"):
                    kept = (d / rel).read_bytes()
                    (d / rel).write_bytes(kept + b" ")
                    self.assertIn("the first part changed", " | ".join(check_icons.check_first_part(d)), rel)
                    (d / rel).write_bytes(kept)

    def test_an_arrow_along_the_line_flips_and_a_tick_does_not(self):
        flags = {n: g["mirror"] for n, g in MORE.items()}
        ways = [n for n in flags if re.search(r"Arrow(Left|Right|Forward|Reply|Back)", n)]
        self.assertGreaterEqual(len(ways), 2)
        numbers = {"DecimalArrowLeft", "DecimalArrowRight"}  # a number reads from left to right in every language, and its arrow with it
        self.assertEqual({n for n in ways if not flags[n]}, numbers)
        self.assertEqual([n for n in flags if flags[n] and re.search(r"(Checkmark|Clock|Edit|Search|Sync|ArrowUp|ArrowDown)$", n)], [])


class AccentGateTests(unittest.TestCase):
    def test_an_accent_style_without_a_part_in_the_accent_colour_is_refused(self):
        # Comma and BeakerEmpty had one that was the Regular drawing again, and only the renderer test on GitHub saw it.
        plain = Part("M1.5 8.5H14.5", name="line")
        for part, wanted in ((plain, 2), (Part("M1.5 8.5H14.5", name="line", acc=True), 0)):
            for styles in (("regular", "accent"), ("regular",)):
                said = checks.gate("X", {"X": {"fn": lambda n: [part], "styles": styles, "small": True, "offcentre": True}})
                self.assertEqual(sum("no part in the accent colour" in d for d in said), wanted if "accent" in styles else 0)


class MarkKindTests(unittest.TestCase):
    def test_a_second_mark_of_one_name_is_refused(self):
        # The symbols that carry the first one would change without a word: SlideTextCall did, by a second handset.
        said = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'icons/source'); import more, more_marks\n"
                               "for kind, tail in (('handset', 'Unheard'), ('unheard', 'Phone')):\n"
                               "    try:\n        more_marks.mark_kind(kind, tail, '{}')(lambda n: [])\n"
                               "    except ValueError as fault:\n        print(fault)"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(said.stdout.count("is there already"), 2, said.stdout + said.stderr[-500:])


class TidyCutTests(unittest.TestCase):
    """cut_back(tidy=True): a mark is cut along its outline, and nothing of the ground stays in the corner beyond it."""

    def test_no_scrap_of_the_ground_stands_beyond_the_pencil(self):
        for name in ("DocumentEdit", "MailEdit", "CalendarEdit"):
            for n in (16, 20):
                for style in ("regular", "filled"):
                    a = _drawn(MORE, name, n, style)
                    beyond = [(x, y) for x in range(n) for y in range(n) if x + y > 2 * n - 6 and a.getpixel((x, y)) > 40]
                    self.assertEqual(beyond, [], f"{name} {style} {n}")

    def test_a_line_stops_a_whole_pixel_away_from_the_mark(self):
        for name, own in (("DatabaseWarning", "drum"), ("PersonClock", "body"), ("ClipboardPeople", "board")):
            for n in (16, 20):
                parts = [p for p in MORE[name]["raw"](n) if p.only != "filled" and not p.hole]
                ink = cutback.Ink([p for p in parts if p.acc])
                near = [ink.away(x, y) - p.w / 2 for p in parts if p.name == own for x, y in cutback._points(p.d)]
                self.assertGreaterEqual(min(near), 1 - 1e-6, f"{name} {n}")

    def test_the_styles_stop_at_the_same_place_beside_a_round_mark(self):
        """The right edge of the sheet above the person ends in the same row, outlined or filled."""
        for n in (16, 20):
            ends = [max(y for y in range(n // 2 + 2) if _drawn(MORE, "NotePeople", n, style).getpixel((n - 2, y)) > 200) for style in ("regular", "filled")]
            self.assertEqual(ends[0], ends[1], n)

    def test_the_distance_to_the_ink_is_that_of_the_nearest_dot(self):
        """away() measures only the groups of dots that can hold the nearest one."""
        ink = cutback.Ink([cutback.Part("M10 10H16V16"), cutback.Part("M3 4L7 8", w=2), cutback.Part("M12 3A2 2 0 0 1 14 5")])
        for x, y in ((i * 0.7, j * 0.9) for i in range(25) for j in range(20)):
            self.assertAlmostEqual(ink.away(x, y), min(math.dist((x, y), d[:2]) - d[2] for d in ink.dots), 9)

    def test_a_closed_line_is_cut_whole_out_of_filled(self):
        """A round cap on a closed path left a grey row beside the cut."""
        from render import raster, svg
        parts = [core.Part(core.rrect(1.5, 1.5, 14.5, 14.5, 1), fill=True, closed=True), core.Part("M5.5 4.5H10.5V11.5H5.5Z", inner=True, closed=True)]
        ink = raster(svg(parts, 16, "filled", {"fg": "#000000", "acc": "#000000", "bg": "#fff"}), 16).split()[3]
        self.assertEqual([ink.getpixel((x, 8)) for x in range(3, 13)], [255, 255, 0, 255, 255, 255, 255, 0, 255, 255])

    def test_a_cog_is_cut_in_a_circle(self):
        """The ground reaches into the corner of the square around the cog, and stays 1 px clear of the teeth."""
        for n, corner in ((16, (7, 7)), (20, (9, 9))):
            self.assertGreater(_drawn(MORE, "DatabaseSettings", n, "filled").getpixel(corner), 200, n)

    def test_a_slanting_line_cut_at_its_start_keeps_the_rest(self):
        """The mark takes the start of a slanting line or its end, as the outline is drawn the one way round or the other."""
        ink = cutback.Ink([cutback.Part("M10 10H16V16H10Z", role="solid")])
        for d in ("M13 13L4 1", "M4 1L13 13"):
            with self.subTest(d):
                (_, run), = cutback._prims(cutback.trim(d, ink, 1.5, 0, tidy=True))
                self.assertGreater(math.dist(run[0][1], run[-1][2]), 5)
                self.assertGreaterEqual(min(ink.away(x, y) for x, y in cutback._points(cutback._path(run))), 1.5 - 1e-6)

    def test_the_short_start_of_a_slanting_line_goes(self):
        """What is left past a corner is no hook: under 1.5 px goes, a longer piece stays."""
        ink = cutback.Ink([cutback.Part("M10 0H16V16H10Z", role="solid")])
        for top, lines in ((6.5, 1), (4.5, 2)):
            with self.subTest(top):
                (_, run), = cutback._prims(cutback.trim(f"M{top} 14L{top} 4L14 1", ink, 0.5, 0, tidy=True))
                self.assertEqual(len(run), lines)

    def test_an_end_on_an_ellipse_runs_on_along_it(self):
        """The round end of a cut meridian is lengthened along the ellipse, not along a circle of the same width."""
        a = (2.5, 6.5, 0, 0, 0, 5.6459, 10.188)
        x, y = core._arc_tangent(8, 1.5, a, True)
        near = 8 - 2.5 * math.sqrt(1 - ((10.178 - 8) / 6.5) ** 2)              # the ellipse a little before its end
        want = ((5.6459 - near) / math.hypot(5.6459 - near, 0.01), 0.01 / math.hypot(5.6459 - near, 0.01))
        self.assertAlmostEqual(x, want[0], 2)
        self.assertAlmostEqual(y, want[1], 2)
        self.assertEqual(tuple(round(v, 6) for v in core._arc_tangent(1, 0, (1, 1, 0, 0, 1, 0, 1), True)), (-1, 0))

    def test_every_tooth_of_a_cog_stands_clear_of_the_ground(self):
        parts = MORE["ShieldSettings"]["raw"](20)
        ring, = [p for p in parts if p.name == "ground" and p.hole]
        (cx, cy), reach = cutback._middle(ring), ring.knock_w / 2 + max(x for x, _ in cutback._points(ring.d))
        for p in parts:
            if p.name.startswith("tooth"):
                self.assertGreaterEqual(reach - cx - max(math.dist((cx, cy), q) for q in cutback._points(p.d)), 0.94, p.name)

    def test_no_stump_of_the_next_line_is_left_after_a_slanting_one(self):
        for name in ("StarAdd", "StarDismiss", "StarSettings"):
            for n in (16, 20):
                star, = [p for p in MORE[name]["raw"](n) if p.name == "star" and p.only == "outline"]
                for _, run in cutback._prims(star.d):
                    for end in (run, run[::-1]):
                        self.assertGreaterEqual(cutback._length(end[0]), 1.5, f"{name} {n}")

    def test_the_hill_ends_before_the_cut_around_a_mark(self):
        for name in ("ImageDismiss", "ImageAdd"):
            for n in (16, 20):
                parts = MORE[name]["raw"](n)
                hill, = [p for p in parts if p.name == "hill"]
                box = cutback.Box(cutback.Ink([p for p in parts if p.acc]))
                self.assertGreaterEqual(min(box.away(x, y) for x, y in cutback._points(hill.knock_d)) - hill.knock_w / 2, 2 - 1e-6, f"{name} {n}")

    def test_a_ground_of_lines_alone_has_no_filled_style(self):
        for name in ("LinkAdd", "LinkEdit", "LinkSettings", "LinkPerson"):
            self.assertEqual(MORE[name]["styles"], ("regular", "accent"), name)

    def test_the_first_part_is_cut_as_before(self):
        """The corner of the older symbols starts at the middle of the mark, on a half pixel or not."""
        _, *grounds = [p.d for p in GLYPHS["DateTime"]["fn"](16) if p.hole and p.only == "filled"]
        self.assertIn("M11.5 11.5H29V29H11.5Z", grounds)


# Written by meaning, not read from the exporter: symbols without a Mirrored partner that follow the reading order, and
# symbols that never flip.
FLIPS = "ChevronLeft ChevronRight Undo Redo Share SignOut AlignLeft AlignRight Volume OpenInNewWindow MoveToFolder".split()
STAYS = ("Clock History Play FastForward Rewind Previous Next SkipBack10 SkipForward30 CheckMark Accept Bold Italic Font "
         "Add Cancel Home Settings Pause Stop AlignCenter").split()


class DirectionTests(unittest.TestCase):
    def test_direction_follows_the_meaning(self):
        flags = {e["name"]: e["mirror"] for e in _json("manifest.json")}
        self.assertEqual([n for n in FLIPS if not flags[n]], [])
        self.assertEqual([n for n in STAYS if flags[n]], [])
        for name, flag in flags.items():
            self.assertEqual(flag, export.mirrors(name), name)
            if name.endswith("Mirrored"):
                self.assertFalse(flag, f"{name} is drawn flipped already")
                base = export.MIRRORED_OF.get(name, name.removesuffix("Mirrored"))
                self.assertIn(base, flags, f"{name} names no base")
                self.assertTrue(flags[base], f"{base} has a Mirrored partner")
                self.assertEqual(GLYPHS[name].get("mirror_of"), base)
                self.assertEqual(checks.gate(name, GLYPHS), [])

    def test_a_family_flips_as_one(self):
        """Every symbol whose main drawing is the speaker, and every way to the left or the right in the text's own order."""
        flags, drawn = {e["name"]: e["mirror"] for e in _json("manifest.json")}, []
        real = glyphs2.speaker_parts
        with mock.patch.object(glyphs2, "speaker_parts", side_effect=lambda *a, **k: drawn.append(1) or real(*a, **k)):
            speakers = [n for n in GLYPHS if not drawn.clear() and GLYPHS[n]["raw"](16) and drawn]
        self.assertGreaterEqual(len(speakers), 8)
        ways = [n for n in GLYPHS if re.match(r"(Chevron|Caret|CaretSolid|Arrow|Page)(Left|Right)(?!.*Key)|(Forward|Back|Reply|GoTo)(?!.*(Mirrored|SpaceQ|ToWindow|light|ground))", n)]
        self.assertGreaterEqual(len(ways), 20)
        lists = [n for n in GLYPHS if re.search(r"List(?!ening)", n) and not n.endswith("Mirrored")]
        self.assertEqual([n for n in speakers + ways + lists if not flags[n]], [])

    def test_a_family_flips_as_one_in_the_second_part(self):
        """Lists, ways along the line, answers, panels at a side, and every symbol drawn on one that flips by its meaning."""
        flips = {n: e["mirror"] for n, e in MORE.items()}
        turned = re.compile(r".*(90|270)|.*(Checkmark|Clock|Edit|Search|Sync)$")  # on its side a line runs from top to bottom, and these marks read one way only
        groups = {
            "lists": [n for n in flips if re.search(r"List(?!en)", n)],
            "ways": [n for n in flips if re.search(r"Arrow(Left|Right|Forward|Back|Reply|DoubleBack)(?![a-z])|^Chevron.*(Left|Right)", n) and "Decimal" not in n],
            "panels": [n for n in flips if re.match(r"Panel(Left|Right)", n)],
            "sent": [n for n in flips if n.startswith("Send")]}
        for what, names in groups.items():
            names = [n for n in names if not turned.match(n)]
            self.assertGreaterEqual(len(names), 3, what)
            self.assertEqual([n for n in names if not flips[n]], [], what)
        used = []

        def spied(book):
            return {n: {**e, "raw": lambda grid, n=n, raw=e["raw"]: used.append(n) or raw(grid)} for n, e in book.items()}
        by_meaning = {n for n, flag in flips.items() if flag} | export.MIRROR_GLYPHS | {"Send"}
        left, on_one = [], 0
        with mock.patch.dict(GLYPHS, spied(GLYPHS)), mock.patch.dict(MORE, spied(MORE)):
            for name in flips:
                used.clear()
                MORE[name]["raw"](16)
                if by_meaning & set(used[1:]) and not turned.match(name):  # the first is the symbol itself
                    on_one += 1
                    left += [] if flips[name] else [name]
        self.assertGreaterEqual(on_one, 10)
        self.assertEqual(left, [])
        for name in ("BorderLeft", "SkipForward10", "DecimalArrowLeft", "TextBulletList90", "HandRight", "PeopleQueue", "TextBulletListCheckmark"):
            self.assertFalse(flips[name], f"{name} is a side, a medium, a turned line or a mark that reads one way, not the reading order")

    def test_an_unflipped_partner_fails_the_gate(self):
        with mock.patch.dict(GLYPHS):
            glyphs2.mirrored("SendMirrored", "Send")
            self.assertEqual(checks.gate("SendMirrored", GLYPHS), [])
            GLYPHS["SendMirrored"]["fn"] = GLYPHS["Send"]["fn"]
            self.assertIn("16px: regular is not Send flipped", checks.gate("SendMirrored", GLYPHS))

    def test_a_flip_is_the_mirror_image_in_pixels(self):
        from PIL import ImageChops, ImageOps
        from render import raster, svg
        for name in ("Volume", "Sync", "Globe", "Cut", "Lightbulb"):
            for rows, turned in ((False, ImageOps.mirror), (True, ImageOps.flip)):
                parts = GLYPHS[name]["fn"](20)
                want = turned(raster(svg(parts, 20, "regular"), 20).split()[3])
                got = raster(svg(core.flip(parts, 20, rows), 20, "regular"), 20).split()[3]
                self.assertLessEqual(ImageChops.difference(want, got).getextrema()[1], 24, f"{name} rows={rows}")
                if (name, rows) == ("Volume", False):
                    self.assertGreater(ImageChops.difference(raster(svg(parts, 20, "regular"), 20).split()[3], got).getextrema()[1], 100)


class DiagonalEndTests(unittest.TestCase):
    """A stroke end must ink its last pixel fully in the resvg cards: a grey end frays every arrowhead and chevron."""

    def test_arrowhead_and_chevron_ends_are_solid(self):
        # Back: head arm ends at pixel (7, 1) and (7, 13) on the 16 grid; ChevronDown ends at (1, 4) and (13, 4).
        for name, n, pts in (("Back", 16, [(7, 1), (7, 13)]), ("Back", 20, [(9, 1), (9, 17)]),
                             ("ChevronDown", 16, [(1, 4), (13, 4)]), ("Cancel", 16, [(1, 1), (14, 14)])):
            a = _alpha(name, n)
            for p in pts:
                self.assertGreaterEqual(a.getpixel(p), 240, f"{name} {n}px end pixel {p} is grey")

    def test_gate_still_refuses_an_off_centre_diagonal(self):
        from checks import check
        from core import Part, Path
        bad = [Part(Path().M(1, 1.5).L(13, 13.5).s(), name="d")]
        self.assertTrue(any("45-degree" in d for d in check("t", bad, 16, small=True, offcentre=True)))


class ArrowheadGateTests(unittest.TestCase):
    """The arrowhead class: a head at a curve's tangent angle, or with unequal arms, renders frayed at 16 px."""

    def test_gate_refuses_a_tangent_angled_head(self):
        from checks import check
        from core import Part, Path
        from glyphs2 import head
        crooked = [Part(Path().M(2.5, 8.5).H(12.5).s(), name="shaft", join=("head",)),
                   Part(Path().M(*head((12.5, 8.5), (1, 0.4), 2.8)[0]).L(12.5, 8.5).L(*head((12.5, 8.5), (1, 0.4), 2.8)[2]).s(),
                        name="head", join=("shaft",))]
        self.assertTrue(any("arrowhead" in d for d in check("t", crooked, 16, small=True, offcentre=True)))

    def test_every_curved_arrow_head_passes(self):
        from checks import check
        for name in ("Refresh", "Sync", "History", "UpdateRestore", "SkipBack10", "SkipForward30"):
            for n in (16, 20):
                g = GLYPHS[name]
                self.assertEqual(check(name, g["fn"](n), n, g["small"], g["offcentre"]), [], f"{name} {n}px")



class ClearedOverlapTests(unittest.TestCase):
    """A mark laid over a drawing passes only where a hole has cleared the ground under it."""

    def test_only_a_cleared_overlap_passes(self):
        from checks import check
        from core import Part, Path, rrect
        frame = lambda: Part(rrect(1.5, 1.5, 14.5, 14.5, 0.5), name="frame", closed=True)
        mark = lambda: Part(Path().M(10.5, 10.5).L(14.5, 14.5).s(), name="mark")
        clear = lambda x: Part(rrect(x, 9, x + 7, 16, 0), role="solid", hole=True, name="clear")
        said = lambda *parts: [d for d in check("t", list(parts), 16, offcentre=True) if "overlap" in d]
        self.assertEqual(said(frame(), clear(9), mark()), [])
        self.assertEqual(len(said(frame(), mark())), 1)
        self.assertEqual(len(said(frame(), clear(1), mark())), 1)                # a hole somewhere else
        self.assertEqual(len(said(clear(9), frame(), mark())), 1)                # a hole made too early


class KnockTests(unittest.TestCase):
    def test_a_solid_part_is_cut_out_of_filled_by_the_path_it_names_for_that(self):
        from render import svg
        body = Part("M1.5 1.5H14.5V14.5H1.5Z", name="body", closed=True, fill=True)
        mark = Part("M4 4H12V12H4Z", role="solid", inner=True, name="mark", knock_d="M5 5H11V11H5Z")
        filled = svg([body, mark], 16, "filled")
        self.assertIn("M5 5H11V11H5Z", filled)
        self.assertNotIn(mark.d, filled)
        self.assertIn(mark.d, svg([body, mark], 16, "regular"))


class CutBackTests(unittest.TestCase):
    """A symbol beside a mark: round ends 1 px clear of it, whole details, no scraps."""

    MARK = [Part("M12.5 10.5V14.5M10.5 12.5H14.5", name="plus")]

    def cut(self, part):
        """The one part, after the cut."""
        return next(p for p in cut_back([part], self.MARK) if p.name == part.name)

    def test_a_straight_end_stops_on_a_pixel_centre_clear_of_the_mark(self):
        frame = Part("M1.5 1.5H14.5V14.5H1.5Z", name="frame", closed=True)
        out = self.cut(frame)
        self.assertFalse(out.closed)
        ends = re.findall(r"-?[\d.]+ -?[\d.]+", out.d)
        for x, y in (map(float, ends[0].split()), map(float, ends[-1].split())):
            self.assertEqual((x % 1, y % 1), (0.5, 0.5))
            self.assertGreaterEqual(Ink(self.MARK).away(x, y) - 0.5, GAP - SLACK - 1e-6)

    def test_a_cut_slanting_line_ends_where_it_runs_through_a_pixel_centre(self):
        out = self.cut(Part("M1.5 6.5L14.5 13", name="slant"))
        x, y = map(float, re.findall(r"-?[\d.]+ -?[\d.]+", out.d)[-1].split())
        self.assertAlmostEqual(x % 1, 0.5)
        self.assertAlmostEqual(y % 1, 0.5)

    def test_a_path_clear_of_the_mark_is_left_exactly_as_it_was(self):
        far = Part("M1.5 1.5H6.5A1.5 1.5 0 0 1 8 3V5.5", name="far")
        self.assertEqual(self.cut(far).d, far.d)

    def test_a_curve_keeps_its_centre_and_radius(self):
        out = self.cut(Part("M1.5 8A6.5 6.5 0 0 1 14.5 8A6.5 6.5 0 0 1 1.5 8Z", name="ring", closed=True))
        self.assertNotIn("Z", out.d)
        self.assertEqual({r for r in re.findall(r"A([\d.]+) ([\d.]+)", out.d)}, {("6.5", "6.5")})

    def test_a_dot_is_whole_or_gone_and_a_scrap_goes(self):
        near = Part("M9 9H11V11H9Z", role="solid", inner=True, name="near")
        kept = Part("M3 3H5V5H3Z", role="solid", inner=True, name="kept")
        scrap = Part("M14.5 8.5V14.5", name="scrap")
        names = [p.name for p in cut_back([near, kept, scrap], self.MARK)]
        self.assertEqual(names, ["kept", "ground", "plus"])

    def test_a_ledge_under_two_pixels_goes_and_an_untouched_part_stays_whole(self):
        body = Part("M1.5 8.5H14.5V14.5H1.5Z", name="body", closed=True, fill=True)
        head = Part("M10.5 2.5H13.5V5.5H10.5Z", name="head", closed=True, fill=True)
        parts = {(p.name, p.only): p for p in cut_back([body, head], self.MARK)}
        self.assertEqual(parts["head", None].d, head.d)
        self.assertTrue(parts["ground", "filled"].d.startswith("M9 -10"))       # not from 9: one row of the body would stay
        xs = [float(x) for x in re.findall(r"[ML](-?[\d.]+) ", parts["body", "outline"].d)]
        self.assertLess(max(xs), 9)

    def test_a_solid_ground_is_cut_only_in_the_filled_style(self):
        out = cut_back([Part("M1.5 1.5H14.5V14.5H1.5Z", name="frame", closed=True, fill=True)], self.MARK)
        self.assertEqual([(p.name, p.only) for p in out], [("frame", "filled"), ("ground", "filled"), ("frame", "outline"), ("plus", None)])


class JoinGateTests(unittest.TestCase):
    """Faults the operator found by eye on 2026-12-22: each now fails a gate, and the finished symbols pass."""

    def said(self, word, *parts):
        from checks import check
        return [d for d in check("t", list(parts), 20, small=True, offcentre=True) if word in d]

    def test_a_handle_never_pokes_into_the_lens(self):
        from core import Part, Path, circle
        lens = lambda: Part(circle(8, 8, 5.5), name="lens", closed=True, join=("handle",))
        handle = lambda at: Part(Path().M(at, at).L(16.5, 16.5).s(), name="handle", join=("lens",))
        self.assertEqual(len(self.said("pokes", lens(), handle(11.5))), 1)              # SearchMedium as it was
        self.assertEqual(self.said("pokes", lens(), handle(8 + 5.5 * 0.5 ** 0.5)), [])

    def test_a_head_points_the_way_its_shaft_runs(self):
        from core import Part, Path, poly
        turn = lambda: Part(Path().M(5.5, 8.5).A(4.5, 14.5, 8.5).s(), name="turn", join=("h1",))
        head = lambda *pts: Part(poly(list(pts)), name="h1", join=("turn",))
        self.assertEqual(len(self.said("point the way", turn(), head((11.5, 8.5), (14.5, 8.5), (14.5, 5.5)))), 1)     # StatusCircleSync as it was
        self.assertEqual(self.said("point the way", turn(), head((11.5, 5.5), (14.5, 8.5), (17.5, 5.5))), [])

    def test_a_loose_speck_fails(self):
        from core import Part, rrect
        block = Part(rrect(2, 2, 18, 18, 0), role="solid", name="block")
        cut = lambda y: Part(rrect(2, 10, 18, y, 0), role="solid", hole=True, name="cut")
        side = Part(rrect(2.3, 9, 18, 19, 0), role="solid", hole=True, name="side")
        self.assertEqual(len(self.said("speck", block, cut(17), side)), 1)
        self.assertEqual(self.said("speck", block, cut(18)), [])

    def test_the_symbols_pass(self):
        from checks import gate
        for name in ("Search", "SearchMedium", "ZoomIn", "ZoomOut", "StatusCircleSync", "RestartUpdate", "RingerSilent", "EthernetVPN"):
            self.assertEqual(gate(name, GLYPHS), [], name)


class BatteryLevelTests(unittest.TestCase):
    def test_each_level_is_its_own_picture(self):
        from render import LIGHT, raster, svg
        import itertools
        for kind, n in itertools.product(("Battery", "BatteryCharging", "BatterySaver"), (16, 20)):
            seen = {}
            for level in range(11):
                parts = GLYPHS[f"{kind}{level}"]["fn"](n)
                seen.setdefault(raster(svg(parts, n, "regular", LIGHT), n * 2).tobytes(), []).append(level)
            same = [v for v in seen.values() if len(v) > 1]
            # the case is nine pixels long inside at 16 px, for ten levels: 5 and 6 share a length there
            self.assertEqual(same, [[5, 6]] if n == 16 else [], (kind, n))


class BackspaceTests(unittest.TestCase):
    """CalculatorBackspace and the four Backspace keys are one approved drawing, Regular only."""

    NAMES = ("CalculatorBackspace", "BackSpaceQWERTY", "BackSpaceQWERTYSm", "BackSpaceQWERTYMd", "BackSpaceQWERTYLg")

    def test_the_five_draw_the_approved_geometry(self):
        from PIL import ImageChops
        from render import raster, svg
        entries = {e["name"]: e for e in _json("manifest.json")}
        self.assertEqual([entries[n]["codepoint"] for n in self.NAMES], ["U+E94F", "U+E750", "U+E925", "U+E926", "U+EB96"])
        for grid in (16, 20):
            want = [(p.d, p.w, p.role) for p in GLYPHS[self.NAMES[0]]["fn"](grid)]
            tail = ".20.svg" if grid == 20 else ".svg"
            approved = (ICONS / "source" / "approved" / f"CalculatorBackspace{tail}").read_text(encoding="utf-8")
            for name in self.NAMES:
                self.assertEqual(entries[name]["styles"], ["regular"])
                self.assertEqual([p.relative_to(ICONS).as_posix() for st in export.STYLES
                                  for p in (ICONS / st).glob(f"{name}{tail}")], [f"regular/{name}{tail}"])
                self.assertEqual([(p.d, p.w, p.role) for p in GLYPHS[name]["fn"](grid)], want, name)
                ours = svg(GLYPHS[name]["fn"](grid), grid, "regular")
                for scale, limit in ((1, 48), (2, 0), (64, 16)):
                    a, b = (raster(re.sub(r"<svg[^>]*>", f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {grid} {grid}" width="1" height="1">',
                                          s, count=1), grid * scale).split()[3] for s in (ours, approved))
                    self.assertEqual(a.size, (grid * scale, grid * scale))
                    self.assertLessEqual(ImageChops.difference(a, b).getextrema()[1], limit, f"{name} {grid}px {scale}x")


if __name__ == "__main__":
    unittest.main()
