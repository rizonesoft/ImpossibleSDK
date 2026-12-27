#!/usr/bin/env python3
"""Play through a real device and look for gaps in its loopback recording (D07 T01 §12). Run by hand:

    python3 tests/sound_loop.py [seconds]    600 unless given

It needs Windows, or WSL on it, with a sound device. The sweep is too quiet to hear. A short sound of another program
does not spoil the run: see tests/fixtures/sound_loop.c. The check itself is proved on the recording: silence, 10 ms left out, 10 ms played twice and an
early end, each planted in it, must be refused. Exits 0 when the recording passes and all four are refused.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap
import private_desktop


def main():
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    llvm = bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")) / "bin"
    cc = llvm / ("x86_64-w64-mingw32-clang" + (".exe" if os.name == "nt" else ""))
    folder = Path(tempfile.mkdtemp(prefix="im_sound_"))
    try:
        exe = folder / "sound_loop.exe"
        private_desktop.run([str(cc), "-std=gnu23", "-O2", "-Wall", "-Wextra", "-Werror", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00",
                        f"-I{ROOT / 'include'}", str(ROOT / "tests/fixtures/sound_loop.c"), str(ROOT / "src/sound_out.c"),
                        str(ROOT / "src/sound_win.c"), str(ROOT / "src/thread.c"), "-lwinmm", "-lole32", "-o", str(exe)], check=True, timeout=300)
        played = subprocess.run([str(exe), "play", "sweep.raw", str(seconds)], cwd=folder, timeout=seconds + 60).returncode
        right = subprocess.run([str(exe), "check", "sweep.raw", str(seconds)], cwd=folder, timeout=300).returncode
        whole = (folder / "sweep.raw").read_bytes()
        rate = int.from_bytes(whole[:4], "little")
        middle, part = 4 + 4 * (len(whole) // 8), 4 * (rate // 100)
        wrong = {"silence": whole[:4] + bytes(len(whole) - 4),
                 "10 ms left out": whole[:middle] + whole[middle + part:],
                 "10 ms played twice": whole[:middle] + whole[middle - part:],
                 "ended after 30 s" if seconds > 31 else "ended early": whole[:4 + 4 * rate * min(30, seconds - 2)]}
        missed = []
        for name, data in wrong.items():
            (folder / "wrong.raw").write_bytes(data)
            print(f"planted, {name}:", flush=True)
            if subprocess.run([str(exe), "check", "wrong.raw", str(seconds)], cwd=folder, timeout=300).returncode != 1:
                missed.append(name)
        print("sound_loop: " + ("OK" if not (played or right or missed) else f"play {played}, check {right}, not refused: {missed}"))
        return 1 if played or right or missed else 0
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
