"""ui/controls/scroll_view.c on the kit's engine; the movement itself is held in test_scroller.py."""
import json
import os
import pathlib
import shutil
import sys
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import private_desktop


class TestControlScrollView(unittest.TestCase):
    def test_scroll_view_states_input_painting_and_peer(self):
        cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        self.assertIsNotNone(cc, "C compiler required to execute the scroll view control test")
        parts = ROOT / "parts" / "unicode"
        sources = {ROOT / "ui" / name for name in json.loads((ROOT / "ui" / "sources.json").read_text(encoding="utf-8"))["portable"]}
        with tempfile.TemporaryDirectory() as folder:
            exe = pathlib.Path(folder) / ("test.exe" if os.name == "nt" else "test")
            built = subprocess.run([cc, "-I", ROOT, "-I", ROOT / "ui", "-I", parts, ROOT / "tests" / "fixtures" / "scroll_view_test.c",
                                    *sorted(sources), parts / "unicode.c", parts / "unicode_data.c", "-o", exe],
                                   capture_output=True, text=True, timeout=300)
            self.assertEqual(built.returncode, 0, built.stderr[-3000:])
            ran = private_desktop.run([str(exe)], capture_output=True, text=True, timeout=60)
            self.assertEqual(ran.returncode, 0, ran.stdout)


if __name__ == "__main__":
    unittest.main()
