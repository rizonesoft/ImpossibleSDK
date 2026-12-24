"""The icons are what Windows and Impossible OS can use."""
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

    def redraw(self, folder, run, linked=None, name="Brand", change=lambda home: None):
        """Run the tool on a small checkout of Impossible Brand, with RUN in place of the programs that draw."""
        folder = Path(folder)
        home = folder / "Brand/identity/sdk"
        shutil.copytree(ROOT / "brand", home)
        if linked:  # one folder of the checkout stands elsewhere
            (folder / "Brand/build").mkdir()
            (folder / "elsewhere/build/sdk-identity/old").mkdir(parents=True)
            place = folder / "Brand" / linked
            if place.exists():
                shutil.rmtree(place)
                shutil.copytree(ROOT / "brand" / place.relative_to(home), folder / "elsewhere", dirs_exist_ok=True)
            place.symlink_to(folder / "elsewhere")
        change(home)
        for file in ("Brand/pack/manifest.json", "os/resources/fonts/selawk.ttf"):
            (folder / file).parent.mkdir(parents=True)
            (folder / file).touch()
        before = {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}
        here = {path: path.read_bytes() for path in (ROOT / "brand").rglob("*") if path.is_file()}
        ended = None
        with mock.patch.object(brand, "BRAND", brand.BRAND), mock.patch.object(brand, "chromium", lambda: "chrome"), \
                mock.patch.object(brand, "comparison") as compared, mock.patch.object(brand.subprocess, "run", run), \
                mock.patch.object(sys, "argv", ["brand.py", "--os", str(folder / "os"), "--brand", str(folder / name)]), mock.patch.object(sys, "stderr"):
            try:
                brand.main()
            except (SystemExit, subprocess.CalledProcessError) as error:
                ended = error
        self.assertEqual({path: path.read_bytes() for path in here}, here)
        after = {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}
        return ended, {path.relative_to(home).as_posix() for path in after if after[path] != before.get(path)}, compared.call_args

    @staticmethod
    def drawn(command, **_):
        """What each program would write, as a word."""
        out = next((a.split("=", 1)[1] for a in map(str, command) if a.startswith("--screenshot=")), command[-1])
        Path(out).write_bytes(b"drawn")

    def test_a_redraw_goes_to_impossible_brand_whole(self):
        with tempfile.TemporaryDirectory() as folder:
            ended, changed, compared = self.redraw(folder, self.drawn)
        self.assertIsNone(ended)
        self.assertEqual(changed, {"icon.ico", "social-preview.png", *(f"png/icon-{size}.png" for size in brand.SMALL + brand.LARGE),
                                   *(f"{name}-{ground}.png" for name in ("badge", "banner", "wordmark") for ground in ("dark", "light"))})
        self.assertEqual(compared.args, (ROOT / "docs/images/buttons.png",))

    def test_a_failed_redraw_changes_nothing(self):
        for last in (1, 8, 12):  # after the first PNG, before the icon file, among the pages
            calls = []

            def run(command, **options):
                calls.append(command)
                if len(calls) > last:
                    raise subprocess.CalledProcessError(1, command)
                self.drawn(command)
            with self.subTest(last=last), tempfile.TemporaryDirectory() as folder:
                ended, changed, compared = self.redraw(folder, run)
                self.assertIsInstance(ended, subprocess.CalledProcessError)
                self.assertEqual((changed, compared), (set(), None))

    def test_a_folder_that_is_not_impossible_brand_is_refused(self):
        for options in ({"name": "os"}, {"name": "nowhere"}, {"linked": "identity/sdk"}, {"linked": "identity/sdk/png"}, {"linked": "identity/sdk/icon"}, {"linked": "build/sdk-identity"}):
            with self.subTest(**options), tempfile.TemporaryDirectory() as folder:
                ended, changed, _ = self.redraw(folder, self.fail, **options)
                self.assertEqual((ended.code, changed), (2, set()))

    def test_a_stopped_exchange_leaves_one_whole_family(self):
        rename = brand.os.rename
        for place in ("old", "sdk"):  # the first and the second move of install()
            def stop(source, target, place=place):
                if Path(target).name == place and Path(source).name != "old":
                    raise OSError("No space left on device")
                rename(source, target)
            with self.subTest(place=place), tempfile.TemporaryDirectory() as folder, mock.patch.object(brand.os, "rename", stop):
                with self.assertRaises(OSError):
                    self.redraw(folder, self.drawn)
                home = Path(folder, "Brand/identity/sdk")
                self.assertEqual({p.relative_to(home): p.read_bytes() for p in home.rglob("*.*")}, {p.relative_to(ROOT / "brand"): p.read_bytes() for p in (ROOT / "brand").rglob("*.*")})

        def killed(home):
            """As a run leaves it that was killed between the two moves."""
            aside = home.parents[1] / brand.ASIDE
            shutil.copytree(home, aside / "new")
            home.rename(aside / "old")
        with tempfile.TemporaryDirectory() as folder:
            ended, _, compared = self.redraw(folder, self.drawn, change=killed)
            self.assertIsNone(ended)
            self.assertEqual(Path(folder, "Brand/identity/sdk/icon.ico").read_bytes(), b"drawn")
            self.assertFalse(Path(folder, "Brand", brand.ASIDE).exists())

    def test_a_drawing_that_does_more_than_draw_is_refused(self):
        for more in ('<script>1</script>', '<image href="file:///etc/passwd"/>', '<path onload="x()"/>', '<path fill="url(https://a.example/x)"/>', '<path style="fill:red"/>',
                     '<use xmlns:x="http://www.w3.org/1999/xlink" x:href="#a"/>', "<!-- x -->", "<foreignObject/>", "<path>"):
            def change(home, more=more):
                path = home / "icon/icon.svg"
                path.write_text(path.read_text(encoding="utf-8").replace("</svg>", more + "</svg>"), encoding="utf-8")
            with self.subTest(more=more), tempfile.TemporaryDirectory() as folder:
                ended, changed, _ = self.redraw(folder, self.fail, change=change)
                self.assertEqual((ended.code, changed), (2, set()))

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


if __name__ == "__main__":
    unittest.main()
