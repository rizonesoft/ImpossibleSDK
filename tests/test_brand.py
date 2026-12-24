"""The icons are what Windows and Impossible OS can use."""
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import brand


class Brand(unittest.TestCase):
    def test_the_icons_use_only_what_the_os_renders(self):
        """The system SVG profile of Impossible OS: no mask, filter, text or CSS, and every gradient is there."""
        icons = sorted((brand.BRAND / "icon").glob("*.svg"))
        self.assertEqual(len(icons), 2 + len(brand.SMALL))
        for path in icons:
            text = path.read_text(encoding="utf-8")
            brand.still(path)
            self.assertEqual(set(re.findall(r"url\(#([^)]+)\)", text)) - set(re.findall(r'id="([^"]+)"', text)), set(), path.name)
            self.assertNotIn("style=", text, path.name)

    def test_the_icon_file_has_every_size(self):
        data = (brand.BRAND / "icon.ico").read_bytes()
        count = struct.unpack_from("<H", data, 4)[0]
        self.assertEqual(sorted(data[6 + 16 * i] or 256 for i in range(count)), [16, 20, 24, 32, 48, 64, 256])

    def test_pinned_runtime_licences_are_present(self):
        import hashlib
        import json

        manifest = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
        rt = next(s for s in manifest["sources"] if s["name"] == "llvm-runtimes")
        version = rt["version"]
        expected = {
            "libcxx": ("libc++", "539dd7aed86e8a4f12cbdd0e6c50c189c7d74847e4fecc64ce2c6ee3a01da38b"),
            "libcxxabi": ("libc++abi", "e2b35be49f7284a45b7baca8fc7b3ab7440e7902392b2528a457816b5bb2a15c"),
            "libunwind": ("libunwind", "b5efebcaca80879234098e52d1725e6d9eb8fb96a19fce625d39184b705f7b6d"),
        }
        for comp, (display, body_sha) in expected.items():
            path = ROOT / "licenses" / f"LLVM-{comp}.txt"
            self.assertTrue(path.is_file(), f"missing licence notice {path}")
            raw = path.read_bytes()
            sep = b"\n\n"
            self.assertIn(sep, raw, f"{path} missing local component/version header")
            head_bytes, body_bytes = raw.split(sep, 1)
            head = head_bytes.decode("utf-8")
            self.assertIn(display, head, f"{path} header must name {display}")
            self.assertIn(version, head, f"{path} header must name pinned version {version}")
            self.assertEqual(
                hashlib.sha256(body_bytes).hexdigest(),
                body_sha,
                f"{path} upstream LICENSE.TXT body drifted from LLVM {version}",
            )
            upstream = ROOT / "build" / "llvm-runtimes" / comp / "LICENSE.TXT"
            if upstream.is_file():
                self.assertEqual(body_bytes, upstream.read_bytes(), f"{path} body differs from {upstream}")


@unittest.skipIf(os.name == "nt", "the pictures are drawn on Linux")
class Redraw(unittest.TestCase):
    """A redraw goes to a checkout of Impossible Brand, whole or not at all."""

    def redraw(self, folder, run, linked=None, name="Brand", change=lambda home: None, origin="https://github.com/rizonesoft/ImpossibleBrand.git", compare=None):
        """Run the tool on a small checkout of Impossible Brand, with RUN in place of the programs that draw: (how it ended, what differs after it)."""
        folder, real = Path(folder), subprocess.run
        home = folder / "Brand/identity/sdk"
        shutil.copytree(ROOT / "brand", home)
        for file in ("Brand/README.md", "os/resources/fonts/selawk.ttf", "SDK/docs/images/buttons.png"):
            (folder / file).parent.mkdir(parents=True, exist_ok=True)
            (folder / file).touch()
        if origin:
            for words in (["init", "-q"], ["remote", "add", "origin", origin], ["add", "-A"]):
                real(["git", "-C", folder / "Brand", *words], check=True)
        if linked:  # one folder of the checkout stands elsewhere
            place = folder / "Brand" / linked
            (folder / "elsewhere").mkdir()
            if place.exists():
                shutil.copytree(place, folder / "elsewhere", dirs_exist_ok=True)
                shutil.rmtree(place)
            place.symlink_to(folder / "elsewhere")
        change(home)

        def look():
            return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file() and ".git" not in path.parts}
        before, ended = look(), None
        with mock.patch.object(brand, "BRAND", brand.BRAND), mock.patch.object(brand, "ROOT", folder / "SDK"), mock.patch.object(brand, "chromium", lambda: "chrome"), \
                mock.patch.object(brand, "comparison", compare or (lambda out: out.write_bytes(b"compared"))), \
                mock.patch.object(brand.subprocess, "run", lambda command, **more: (real if command[0] == "git" else run)(command, **more)), \
                mock.patch.object(sys, "argv", ["brand.py", "--os", str(folder / "os"), "--brand", str(folder / name)]), mock.patch.object(sys, "stderr"):
            try:
                brand.main()
            except (SystemExit, OSError, subprocess.CalledProcessError) as error:
                ended = error
        after = look()
        self.assertEqual([p.name for p in (folder / "Brand/build").glob("*")] if not linked else [], [])
        return ended, {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}

    @staticmethod
    def drawn(command, **_):
        """What each program would write: a word, and what it read."""
        out = next((a.split("=", 1)[1] for a in map(str, command) if a.startswith("--screenshot=")), command[-1])
        if command[0] == "rsvg-convert":
            read = command[3].read_bytes()
        elif command[0] == "chrome":
            read = Path(command[-1].removeprefix("file://")).read_bytes()
        else:
            read = b"".join(Path(name).read_bytes() for name in command[1:-1] if isinstance(name, Path))
        Path(out).write_bytes(b"drawn " + read)

    def test_a_redraw_goes_to_impossible_brand_whole(self):
        with tempfile.TemporaryDirectory() as folder:
            def change(home):
                path = home / "icon/icon.svg"
                path.write_text(path.read_text(encoding="utf-8").replace("<defs>", '<defs id="edited-in-brand">'), encoding="utf-8")
            ended, changed = self.redraw(folder, self.drawn, change=change)
            for name in ("png/icon-48.png", "icon.ico", "banner-dark.png", "wordmark-light.png", "social-preview.png"):
                self.assertIn(b"edited-in-brand", Path(folder, "Brand/identity/sdk", name).read_bytes(), name)
        self.assertIsNone(ended)
        self.assertEqual(changed, {"SDK/docs/images/buttons.png", *("Brand/identity/sdk/" + name for name in (
            "icon.ico", "social-preview.png", *(f"png/icon-{size}.png" for size in brand.SMALL + brand.LARGE), *(f"{name}-{ground}.png" for name in ("badge", "banner", "wordmark") for ground in ("dark", "light"))))})

    def test_a_failed_redraw_changes_nothing(self):
        def full(*_):
            raise OSError("No space left on device")

        def half(out):
            out.write_bytes(b"half")
            full()
        for last in (1, 8, 12):  # after the first PNG, before the icon file, among the pages
            calls = []

            def run(command, **options):
                calls.append(command)
                if len(calls) > last:
                    raise subprocess.CalledProcessError(1, command)
                self.drawn(command)
            with self.subTest(last=last), tempfile.TemporaryDirectory() as folder:
                ended, changed = self.redraw(folder, run)
                self.assertIsInstance(ended, subprocess.CalledProcessError)
                self.assertEqual(changed, set())
        for what, more in (("comparison", {"compare": half}), ("exchange", {}), ("replace", {})):
            with self.subTest(what=what), tempfile.TemporaryDirectory() as folder, \
                    mock.patch.object(brand, "exchange", full if what == "exchange" else brand.exchange), mock.patch.object(brand.os, "replace", full if what == "replace" else brand.os.replace):
                ended, changed = self.redraw(folder, self.drawn, **more)
                self.assertIsInstance(ended, OSError)
                self.assertEqual(changed, set())

    def test_impossible_brand_is_known_by_each_address_of_github(self):
        for origin in ("git@github.com:rizonesoft/ImpossibleBrand.git", "ssh://git@github.com/rizonesoft/ImpossibleBrand", "https://github.com/rizonesoft/ImpossibleBrand",
                       "https://github.com/rizonesoft/ImpossibleBrand.git/", "https://someone@github.com/rizonesoft/ImpossibleBrand.git",
                       "https://dev_team@github.com/rizonesoft/ImpossibleBrand.git", "https://some.one%40example.org:x-1@github.com/rizonesoft/ImpossibleBrand"):
            with self.subTest(origin=origin), tempfile.TemporaryDirectory() as folder:
                self.assertIsNone(self.redraw(folder, self.drawn, origin=origin)[0])

    def test_a_browser_that_saves_no_picture_leaves_the_old_ones(self):
        with tempfile.TemporaryDirectory() as folder:
            ended, changed = self.redraw(folder, lambda command, **_: None if command[0] == "chrome" else self.drawn(command))
        self.assertIsInstance(ended, OSError)
        self.assertEqual(changed, set())

    def test_what_is_nowhere_else_is_never_deleted(self):
        """An edit is saved while it draws, or after the folders changed places, and then a step fails or a person stops it."""
        real = brand.exchange
        for what in ("not put back", "stopped", "edited after"):
            with self.subTest(what=what), tempfile.TemporaryDirectory() as folder:
                home, calls = Path(folder, "Brand/identity/sdk"), []

                def edit():
                    (home / "icon/icon.svg").write_text("edited", encoding="utf-8")

                def exchange(one, other):
                    calls.append(one)
                    if what == "not put back" and len(calls) == 2:
                        raise OSError("Input/output error")
                    real(one, other)
                    if what == "stopped":
                        raise KeyboardInterrupt

                def replace(*_):
                    edit()
                    raise OSError("Input/output error")

                def compare(out):
                    out.write_bytes(b"compared")
                    if what != "edited after":
                        edit()
                with mock.patch.object(brand, "exchange", exchange), mock.patch.object(brand.os, "replace", replace if what == "edited after" else os.replace), \
                        self.assertRaises(KeyboardInterrupt if what == "stopped" else AssertionError):  # redraw() finds what is left in build/
                    self.redraw(folder, self.drawn, compare=compare)
                self.assertEqual(len(calls), 1 if what == "stopped" else 2)
                kept = list(Path(folder, "Brand/build").glob("*/sdk/icon/icon.svg"))
                self.assertEqual([path.read_text(encoding="utf-8") for path in kept], ["edited"])

    def test_the_drawings_that_are_drawn_are_the_ones_that_were_checked(self):
        real = shutil.copytree

        def copytree(source, *rest, **more):
            if Path(source).parts[-3:] == ("Brand", "identity", "sdk"):  # a drawing changes just before it is taken
                Path(source, "icon/icon.svg").write_text("<script>1</script>", encoding="utf-8")
            return real(source, *rest, **more)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(brand.shutil, "copytree", copytree):
            ended, _ = self.redraw(folder, self.fail)
        self.assertEqual(ended.code, 2)

    def test_a_draft_beside_the_buttons_is_not_touched(self):
        def run(command, **_):
            raise subprocess.CalledProcessError(1, command)
        with tempfile.TemporaryDirectory() as folder:
            draft = Path(folder, "SDK/docs/images/buttons.new.png")
            draft.parent.mkdir(parents=True)
            draft.write_bytes(b"mine")
            self.redraw(folder, run)
            self.assertEqual(draft.read_bytes(), b"mine")

    def test_the_two_folders_change_places_in_one_step(self):
        with tempfile.TemporaryDirectory() as folder:
            one, other = Path(folder, "one"), Path(folder, "other")
            one.mkdir()
            other.mkdir()
            (one / "a").touch()
            brand.exchange(one, other)
            self.assertEqual(([p.name for p in one.iterdir()], [p.name for p in other.iterdir()]), ([], ["a"]))
            with self.assertRaises(OSError):
                brand.exchange(one, Path(folder, "nowhere"))
            self.assertTrue(one.is_dir())

    def test_an_edit_made_while_it_draws_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            def compare(out):
                out.write_bytes(b"compared")
                Path(folder, "Brand/identity/sdk/icon/icon.svg").write_text("edited", encoding="utf-8")
            ended, changed = self.redraw(folder, self.drawn, compare=compare)
            self.assertIn("was changed while", str(ended))
            self.assertEqual(changed, {"Brand/identity/sdk/icon/icon.svg"})
            self.assertEqual(Path(folder, "Brand/identity/sdk/icon/icon.svg").read_text(encoding="utf-8"), "edited")

    def test_a_folder_that_is_not_impossible_brand_is_refused(self):
        for options in ({"name": "os"}, {"name": "nowhere"}, {"name": "Brand/identity"}, {"origin": None}, {"origin": "https://github.com/rizonesoft/ImpossibleSDK.git"}, {"origin": "https://github.com/another-owner/ImpossibleBrand.git"},
                        {"origin": "https://git.example.org/rizonesoft/ImpossibleBrand.git"}, {"origin": "https://github.com.example.org/rizonesoft/ImpossibleBrand.git"}, {"origin": "/tmp/rizonesoft/ImpossibleBrand"}, {"origin": "git@github.com/rizonesoft/ImpossibleBrand.git"},
                        {"origin": "github.com/rizonesoft/ImpossibleBrand"}, {"origin": "https://github.com@git.example.org/rizonesoft/ImpossibleBrand.git"}, {"origin": "https://git.example.org/@github.com/rizonesoft/ImpossibleBrand.git"},
                        *({"origin": f"https://git.example.org{mark}@github.com/rizonesoft/ImpossibleBrand.git"} for mark in ("?", "#", "/", "\\", ":443?", "@git.example.org", " ")), {"origin": "https://github.com/rizonesoft/ImpossibleBrand.git/../../another-owner/ImpossibleBrand"}, {"origin": "https:/github.com/rizonesoft/ImpossibleBrand"},
                        {"linked": "identity/sdk"}, {"linked": "identity/sdk/png"}, {"linked": "identity/sdk/icon"}, {"linked": "build"}):
            with self.subTest(**options), tempfile.TemporaryDirectory() as folder:
                ended, changed = self.redraw(folder, self.fail, **options)
                self.assertEqual((ended.code, changed), (2, set()))

    def test_a_drawing_that_does_more_than_draw_is_refused(self):
        for more in ('<script>1</script>', '<image href="file:///etc/passwd"/>', '<path onload="x()"/>', '<path fill="url(https://a.example/x)"/>', '<path style="fill:red"/>',
                     '<linearGradient href="https://a.example/x.svg#a"/>', '<linearGradient xmlns:x="http://www.w3.org/1999/xlink" x:href="#a"/>', "<!-- x -->", "<foreignObject/>", "<path>"):
            def change(home, more=more):
                path = home / "icon/icon.svg"
                path.write_text(path.read_text(encoding="utf-8").replace("</svg>", more + "</svg>"), encoding="utf-8")
            with self.subTest(more=more), tempfile.TemporaryDirectory() as folder:
                ended, changed = self.redraw(folder, self.fail, change=change)
                self.assertEqual((ended.code, changed), (2, set()))


if __name__ == "__main__":
    unittest.main()
