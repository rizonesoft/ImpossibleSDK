"""ui/controls/scroll_view.c on the kit's engine; the movement itself is held in test_scroller.py and test_scroll_trace.py."""
import json
import os
import pathlib
import shutil
import sys
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import private_desktop


def built(name, folder, *options):
    """The program of tests/fixtures/<name>.c with the kit's portable code, compiled four files at a time with these options as well."""
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise AssertionError("C compiler required to execute the scroll view control test")
    folder, parts = pathlib.Path(folder), ROOT / "parts" / "unicode"
    # Arithmetic that C leaves open ends the program, where the compiler can see to that without a library.
    watch = ["-fsanitize=undefined", "-fsanitize-trap=undefined"]
    if subprocess.run([cc, *watch, "-x", "c", "-c", os.devnull, "-o", os.devnull], capture_output=True).returncode:
        watch = []
    watch += options
    sources = [ROOT / "ui" / kit for kit in json.loads((ROOT / "ui" / "sources.json").read_text(encoding="utf-8"))["portable"]]
    sources += [parts / "unicode.c", parts / "unicode_data.c", ROOT / "tests" / "fixtures" / f"{name}.c"]
    if name == "scroll_view":
        sources.append(ROOT / "samples" / "gallery" / "scroll_view.c")  # the page that the live comparison paints

    def run(*command):
        done = subprocess.run([cc, *watch, *command], capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])

    objects = [folder / "_".join(source.relative_to(ROOT).with_suffix(".o").parts) for source in sources]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda source, made: run("-I", ROOT, "-I", ROOT / "ui", "-I", parts, "-c", source, "-o", made), sources, objects))
    exe = folder / (name + (".exe" if os.name == "nt" else ""))
    run(*objects, "-o", exe)
    return exe


class TestControlScrollView(unittest.TestCase):
    def test_scroll_view_states_input_painting_and_peer(self):
        with tempfile.TemporaryDirectory() as folder:
            ran = private_desktop.run([str(built("scroll_view", folder))], capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stdout)


if __name__ == "__main__":
    unittest.main()
