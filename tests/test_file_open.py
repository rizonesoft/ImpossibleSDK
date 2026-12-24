"""The step by step file calls of include/impossible/file.h, and im_print_error and im_exit of base.h.

tests/fixtures/file_open_test.c runs every call and every reason on Windows: real refusals where Windows can be made to give
them, and planted ones for a write of a part, a listing that breaks off, a place without a flush and missing memory."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("IMPOSSIBLE_BUILD", ROOT / "build" / ("windows" if os.name == "nt" else "linux")))
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap

LLVM = bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")) / "bin"
PROGRAM = BUILD / "test" / "file-open-test.exe"


class FileOpenHeader(unittest.TestCase):
    def test_the_header_is_c_and_cxx(self):
        exe = ".exe" if os.name == "nt" else ""
        with tempfile.TemporaryDirectory() as folder:
            for compiler, std, name in (("clang", "c23", "a.c"), ("clang++", "c++23", "a.cpp")):
                source = Path(folder) / name
                source.write_text("#include <impossible/file.h>\nvoid *use(void) { return (void *)im_exit; }\n", encoding="utf-8")
                cc = LLVM / f"x86_64-w64-mingw32-{compiler}{exe}"
                r = subprocess.run([str(cc), f"-std={std}", "-Wall", "-Wextra", "-Werror", "-fsyntax-only",
                                    "-I", str(ROOT / "include"), str(source)], capture_output=True, text=True, timeout=300)
                self.assertEqual(r.returncode, 0, r.stderr)


@unittest.skipUnless(os.name == "nt", "the refusals are Windows'")
class FileOpen(unittest.TestCase):
    def run_it(self, *words):
        import private_desktop
        return private_desktop.run([str(PROGRAM), *words], capture_output=True, timeout=300)

    def test_every_call_and_every_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            r = self.run_it(folder)
            self.assertEqual((r.returncode, r.stdout), (0, b""))

    def test_a_link_is_itself(self):
        """A junction needs no right that a link would: the fixture's calls see it, and a listing says that it is one."""
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "sub"
            target.mkdir()
            work = Path(folder) / "work"
            work.mkdir()
            subprocess.run(["cmd", "/c", "mklink", "/J", str(work / "link"), str(target)], check=True, capture_output=True, timeout=300)
            r = self.run_it("--link", str(work))
            self.assertEqual((r.returncode, r.stdout), (0, b""))
            self.assertTrue(target.is_dir())

    def test_planted_faults_reach_these_calls(self):
        """ImpossibleFileTest plants a full disk, a short write, a flush and a rename that fail here too."""
        import private_desktop
        with tempfile.TemporaryDirectory() as folder:
            r = private_desktop.run([str(BUILD / "test" / "file-step-faults.exe"), folder], capture_output=True, timeout=300)
            self.assertEqual((r.returncode, r.stdout), (0, b""))

    def test_standard_error_and_exit(self):
        r = self.run_it("--error", "gr\u00fc\u00df dich")
        self.assertEqual((r.returncode, r.stderr, r.stdout), (0, "gr\u00fc\u00df dich".encode(), b""))
        self.assertEqual(self.run_it("--exit", "7").returncode, 7)


if __name__ == "__main__":
    unittest.main()
