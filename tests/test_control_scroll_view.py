"""ui/controls/scroll_view.c on the kit's engine; the movement itself is held in test_scroller.py and test_scroll_trace.py."""
import os
import pathlib
import shutil
import sys
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import kit_objects
import private_desktop


def built(name, folder, *language, flags=()):
    """The program of tests/fixtures/<name>.c with the kit's portable code, compiled four files at a time.
    language is what the compiler is told of the program's own file, as in "-std=c++23"; flags are for every file."""
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise AssertionError("C compiler required to execute the scroll view control test")
    folder = pathlib.Path(folder)
    # Arithmetic that C leaves open ends the program, where the compiler can see to that without a library.
    watch = ["-fsanitize=undefined", "-fsanitize-trap=undefined"]
    if subprocess.run([cc, *watch, "-x", "c", "-c", os.devnull, "-o", os.devnull], capture_output=True).returncode:
        watch = []
    watch += flags
    sources = [*map(pathlib.Path, kit_objects.kit(ROOT)), ROOT / "tests" / "fixtures" / f"{name}.c"]
    page = {"scroll_view": "scroll_view.c", "gallery_buttons": "buttons.c", "scroll_pane": "scroll.c", "calendar_page": "calendar_view.c", "text_box": "text_box.c", "text_page": "text_box.c", "navigation_page": "navigation_view.c"}.get(name)
    if page:
        sources.append(ROOT / "samples" / "gallery" / page)  # a page of the gallery that the fixture works
    # The lists of words that the fixture takes: a real box parts Thai into words.
    sources += [ROOT / "parts" / "words" / f"{word}.c" for word in {"edit_driver": ["thai"], "text_box": ["thai"], "paragraph_edits": ["thai", "khmer"]}.get(name, ())]

    cxx = "-std=c++23" in language and (os.environ.get("CXX") or shutil.which("c++") or shutil.which("clang++") or shutil.which("g++"))
    if "-std=c++23" in language and not cxx:
        raise AssertionError("C++ compiler required to build a C++ program")

    def run(*command, compiler=cc):
        done = subprocess.run([compiler, *watch, *command], capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])

    own = ROOT / "tests" / "fixtures" / f"{name}.c"
    objects = kit_objects.compiled(cc, ROOT, [source for source in sources if source != own], folder, watch)
    objects += kit_objects.compiled(cxx or cc, ROOT, [own], folder, [*watch, *language])
    exe = folder / (name + (".exe" if os.name == "nt" else ""))
    run(*objects, "-o", exe, compiler=cxx or cc)
    return exe


class TestControlScrollView(unittest.TestCase):
    def test_scroll_view_states_input_painting_and_peer(self):
        with tempfile.TemporaryDirectory() as folder:
            ran = private_desktop.run([str(built("scroll_view", folder))], capture_output=True, text=True, timeout=300)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)


if __name__ == "__main__":
    unittest.main()
