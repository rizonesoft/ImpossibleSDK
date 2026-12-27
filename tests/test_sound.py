"""Sound out, include/impossible/sound.h, and the mixer in parts/mix (D07 T01 §12).

tests/fixtures/sound_test.c has a device that plays by a clock of its own and keeps the number of every frame. On
Linux the feeder in src/sound_out.c runs on it under ThreadSanitizer; on Windows it stands for winmm below
src/sound_win.c too. A real device is played and recorded by hand with tests/sound_loop.py.
"""
import os
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("IMPOSSIBLE_BUILD", ROOT / "build" / ("windows" if os.name == "nt" else "linux")))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import bootstrap
import private_desktop
from test_thread import can_run_windows_programs, last_step, run_with_watchdog

LLVM = bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")) / "bin"
EXE = ".exe" if os.name == "nt" else ""
FIXTURE = ROOT / "tests/fixtures/sound_test.c"
CORE, WIN, THREAD = ROOT / "src/sound_out.c", ROOT / "src/sound_win.c", ROOT / "src/thread.c"
# What src/sound_win.c calls and the fixture has its own of.
RENAMED = ["CreateEventW", "CloseHandle", "SetEvent", "WaitForSingleObject", "waveOutOpen", "waveOutPrepareHeader",
           "waveOutUnprepareHeader", "waveOutWrite", "waveOutPause", "waveOutRestart", "waveOutReset", "waveOutGetPosition",
           "waveOutClose", "im_clock_monotonic_ns", "im_thread_sleep_ms"]


def run(command, **more):
    return private_desktop.run([str(c) for c in command], capture_output=True, text=True, timeout=300, check=False, **more)


def planted(source, old, new):
    text = source.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{source.name}: {old!r} stands there {text.count(old)} times"
    # Beside the copy stands no header.
    return text.replace(old, new).replace('"sound_internal.h"', f'"{(ROOT / "src/sound_internal.h").as_posix()}"')


@unittest.skipUnless(sys.platform.startswith("linux"), "ThreadSanitizer runs on Linux (tools/prove.py)")
class Portable(unittest.TestCase):
    def build(self, folder, name, core=CORE, sanitizer="thread"):
        flags = ["-std=gnu23", "-O1", "-g", f"-fsanitize={sanitizer}", "-pthread", "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'include'}"]
        part, exe = Path(folder) / f"{name}.o", Path(folder) / name
        for command in ([*flags, "-Dim_thread_join=test_join", "-c", core, "-o", part], [*flags, FIXTURE, part, THREAD, "-o", exe]):
            built = run([shutil.which("clang") or "clang", *command])
            self.assertEqual(built.returncode, 0, built.stderr[-3000:])
        return exe

    def test_feeder(self):
        with tempfile.TemporaryDirectory() as td:
            for sanitizer in ("thread", "address,undefined"):
                code, out, err = run_with_watchdog([str(self.build(td, sanitizer.replace(",", "_"), sanitizer=sanitizer))], timeout=150)
                self.assertEqual(code, 0, f"{sanitizer}, step {last_step(out)}\n{out[-1500:]}\n{err[-3000:]}")
                self.assertIn("sound_test: OK", out)
                self.assertNotIn("ThreadSanitizer", err)
                self.assertNotIn("runtime error", err)
                self.assertNotIn("AddressSanitizer", err)
                self.assertNotIn("LeakSanitizer", err)

    def test_feeder_faults(self):
        faults = (
            ("heard before all are filled", "    if (!f->running && !d->hold(f->device,true)) return false;", "", "steady"),
            ("dry is not counted", "            p->dry++;", "", "slow"),
            ("the last frames are cut", "        } else if (f.last && !d->queued(f.device)) {", "        } else if (f.last) {", "ends"),
            ("a full buffer more", "        else frames = p->frames;", "", "ends"),
            ("queued before a seek is heard", "f.next != f.begin && !d->empty(f.device)", "false", "states followed"),
            ("a pause that plays on", "            f.held = d->hold(f.device,true);", "            f.held = true;", "states followed"),
            ("the position stands between two buffers", "        p->moving = !f->held && queued;", "        p->moving = false;", "followed"),
            ("a lost device begins at what was filled", "    begin(f,f->sure);\n}", "    begin(f,f->next);\n}", "removed"),
            ("a lost device ends the sound", "            if (f.again) settle(", "            settle(", "removed"),
            ("a device that fails is opened for ever", "            f.again = true;", "", "removed"),
            ("a still device is waited for", "    return now-f->moved_at < SECOND;", "    return true;", "removed"),
            ("a closed player is touched", "    while (p && p != player) p = p->other;", "    p = player;", "threads"),
            ("a buffer after the command", "        if (changed(p,f)) return true; /* it filled what is no longer wanted */\n", "", "threads"),
            ("the position waits for a slow program", "        if (!look(p,f)) return false;\n        if (frames", "        if (frames", "slow"),
            ("a thread that runs on loses its player", "    if (im_thread_join(&p->thread) != IM_STATUS_OK) return IM_SOUND_OUT_FAILED;", "    im_thread_join(&p->thread);", "threads"),
            ("a player is freed under a call", "    p->device->wake(p->signal);\n    im_mutex_unlock(&p->mutex);",
             "    im_mutex_unlock(&p->mutex);\n    p->device->wake(p->signal);", "threads"),
            ("a command without the lock", "    im_mutex_unlock(&all_mutex);\n    return p != NULL;", "    if (p) im_mutex_unlock(&p->mutex);\n    im_mutex_unlock(&all_mutex);\n"
             "    return p != NULL;", "threads"),
        )
        with tempfile.TemporaryDirectory() as td:
            for i, (name, old, new, parts) in enumerate(faults):
                core = Path(td) / f"fault{i}.c"
                core.write_text(planted(CORE, old, new), encoding="utf-8")
                code, out, err = run_with_watchdog([str(self.build(td, f"fault{i}", core)), *parts.split()], timeout=60)
                with self.subTest(name):
                    self.assertTrue(code not in (0, None) and ("FAIL:" in out or "ThreadSanitizer" in err), f"{code} {out[-500:]}")

    def mixer(self, folder):
        exe = Path(folder) / "mix_test"
        built = run([shutil.which("clang") or "clang", "-std=gnu23", "-O2", "-fsanitize=address,undefined", "-fno-sanitize-recover",
                     "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'parts/mix'}", ROOT / "tests/fixtures/mix_test.c",
                     *sorted((ROOT / "parts/mix").glob("*.c")), "-lm", "-o", exe])
        self.assertEqual(built.returncode, 0, built.stderr[-3000:])
        return exe

    def test_mixer_limits_rates_and_pieces(self):
        with tempfile.TemporaryDirectory() as td:
            exe = self.mixer(td)
            for part in ("limits", "rate", "pieces"):
                done = run([exe, part])
                self.assertEqual(done.returncode, 0, f"{part}: {done.stdout[-1500:]}{done.stderr[-2000:]}")
                self.assertIn("mix_test: OK", done.stdout)

    def test_mix_is_the_exact_sum(self):
        rng = random.Random(12)
        given, wanted = [], []
        for case in range(10000):
            frames, channels, count = rng.randint(0, 6), rng.randint(1, 2), rng.randint(0, 32 if case % 10 == 0 else 5)
            given.append(f"{frames} {channels} {count}")
            sides = [[0, 0] for _ in range(frames)]
            for _ in range(count):
                length, own = rng.randint(0, 8), rng.randint(1, 2)
                volume = [rng.choice((0, 1, 32768, 65536, 16 * 65536, rng.randint(0, 65536), rng.randint(0, 16 * 65536))) for _ in "lr"]
                samples = [rng.choice((-32768, 32767, 0, 1, -1, rng.randint(-32768, 32767))) for _ in range(length * own)]
                given.append(" ".join(map(str, [length, own, *volume, *samples])))
                for at in range(min(length, frames)):
                    for side in (0, 1):
                        sides[at][side] += samples[at * own + (side if own == 2 else 0)] * volume[side]
            over = 65536 if channels == 2 else 2 * 65536
            wanted.append([max(-32768, min(32767, (2 * total + over) // (2 * over)))
                           for frame in sides for total in (frame if channels == 2 else [sum(frame)])])
        with tempfile.TemporaryDirectory() as td:
            done = run([self.mixer(td), "mix"], input="\n".join(given) + "\n")
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        came = [[int(v) for v in line.split()] for line in done.stdout.split("\n")[:-1]]
        self.assertEqual(len(came), 10000)
        for case, (is_, want) in enumerate(zip(came, wanted)):
            self.assertEqual(is_, want, f"case {case}")

    def test_kernel_is_as_made(self):
        done = run([sys.executable, ROOT / "tools/make_resample.py", "--check"])
        self.assertEqual(done.returncode, 0, done.stdout)


EVERY = r'''
#include <impossible/sound.h>
#include <impossible/thread.h>
static uint32_t silence(IM_CONTEXT void *context, int64_t first, int16_t *samples, uint32_t frames) {
    uint32_t n;
    (void)context;
    if (first >= 4800) return 0;
    for (n = 0; n < frames*2; n++) samples[n] = 0;
    return frames;
}
int im_main(void) {
    im_sound_out *player = 0;
    im_sound_out_info info;
    int tries;
    im_sound_out_result opened = im_sound_out_open(&player, 48000, 2, silence, 0);
    if (opened == IM_SOUND_OUT_INVALID || opened == IM_SOUND_OUT_NO_MEMORY) return 1;
    if (opened != IM_SOUND_OUT_OK) return player || im_sound_out_play(player) != IM_SOUND_OUT_INVALID ? 2 : 100;
    if (im_sound_out_play(player) != IM_SOUND_OUT_OK || im_sound_out_pause(player) != IM_SOUND_OUT_OK) return 3;
    if (im_sound_out_look(player, &info) != IM_SOUND_OUT_OK || info.state != IM_SOUND_OUT_PAUSED) return 4;
    if (im_sound_out_stop(player) != IM_SOUND_OUT_OK || im_sound_out_seek(player, 960) != IM_SOUND_OUT_OK) return 5;
    if (im_sound_out_play(player) != IM_SOUND_OUT_OK) return 6;
    for (tries = 0; tries < 500 && info.state != IM_SOUND_OUT_ENDED && info.state != IM_SOUND_OUT_LOST; tries++) {
        im_thread_sleep_ms(10);
        im_sound_out_look(player, &info);
    }
    if (info.state == IM_SOUND_OUT_ENDED && info.position != 4800) return 7;
    if (info.state == IM_SOUND_OUT_PLAYING) return 8;
    return im_sound_out_close(&player) == IM_SOUND_OUT_OK && !player ? 0 : 9;
}
'''


class Windows(unittest.TestCase):
    def compiler(self, plus=False):
        return LLVM / f"x86_64-w64-mingw32-clang{'++' if plus else ''}{EXE}"

    def build(self, folder, name, win=WIN):
        flags = ["-std=gnu23", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00",
                 f"-I{ROOT / 'include'}"]
        part, core, exe = (Path(folder) / f"{name}{end}" for end in (".o", "_core.o", ".exe"))
        for command in ([*flags, *(f"-D{f}=fake_{f}" for f in RENAMED), "-Dim_sound_out_open_on=test_open_on", "-D_WINMM_", "-c", win, "-o", part],
                        [*flags, "-Dim_thread_join=test_join", "-c", CORE, "-o", core],
                        [*flags, FIXTURE, part, core, THREAD, "-o", exe]):
            built = run([self.compiler(), *command])
            self.assertEqual(built.returncode, 0, built.stderr[-3000:])
        return exe

    def test_winmm_layer(self):
        if not can_run_windows_programs():
            self.skipTest("Windows execution requires a Windows or WSL host")
        faults = (
            ("each refusal has one name", "    case MMSYSERR_ALLOCATED: return IM_SOUND_OUT_IN_USE;\n", "", "named"),
            ("the device stays open", "            done(d);\n            return result;", "            im_free(d);\n            return result;", "named"),
            ("bytes are taken for frames", "unit == TIME_BYTES ? d->played/d->bytes : unit", "unit", "followed"),
            ("the counter wraps", "        d->played += more;", "        d->played = raw;", "counted"),
            ("milliseconds are counted in frames of 32 bits", "d->played*d->rate/1000", "(DWORD)d->played*d->rate/1000", "counted"),
            ("a reset does not count from 0", "    d->raw = 0;\n    d->played = 0;\n", "", "states"),
            ("milliseconds are taken for frames", "unit == TIME_MS ? d->played*d->rate/1000 : d->played", "d->played", "followed"),
            ("what the device keeps is freed", "if (waveOutClose(d->out) != WAVERR_STILLPLAYING && back) im_free(d);", "(void)back; waveOutClose(d->out); im_free(d);", "removed"),
            ("what is still prepared is freed", "sizeof d->head[i]) != MMSYSERR_NOERROR)) back = false;", "sizeof d->head[i]) == 12345)) back = false;", "removed"),
        )
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            code, out, err = run_with_watchdog([str(self.build(td, "whole"))], timeout=150)
            self.assertEqual(code, 0, f"step {last_step(out)}\n{out[-1500:]}\n{err[-1500:]}")
            self.assertIn("step: counted", out)
            self.assertIn("sound_test: OK", out)
            for i, (name, old, new, part) in enumerate(faults):
                win = Path(td) / f"fault{i}.c"
                win.write_text(planted(WIN, old, new), encoding="utf-8")
                code, out, err = run_with_watchdog([str(self.build(td, f"fault{i}", win)), part], timeout=60)
                with self.subTest(name):
                    self.assertTrue(code not in (0, None) and "FAIL:" in out, f"{code} {out[-500:]}")

    def test_every_function_from_the_archives_at_tier_3(self):
        sdk, windows = BUILD / "libImpossibleSDK.a", BUILD / "generated/libim_win.a"
        for path in (sdk, windows):
            self.assertTrue(path.is_file(), f"missing {path}: run python3 tools/build.py")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            for language, standard in (("c", "c11"), ("c", "c23"), ("c++", "c++23")):
                source, exe = Path(td) / f"every.{'cpp' if language == 'c++' else 'c'}", Path(td) / f"{standard}.exe"
                source.write_text(EVERY if language == "c" else EVERY.replace("int im_main", 'extern "C" int im_main'), encoding="utf-8")
                built = run([self.compiler(language == "c++"), f"-std={standard}", "-O2", "-fno-builtin", "-fno-stack-protector",
                             *(["-fno-exceptions"] if language == "c++" else ["-ffreestanding"]), "-Wall", "-Wextra", "-Werror",
                             f"-I{ROOT / 'include'}", source, sdk, windows, "-nostdlib", "-Wl,--entry=impossible_start",
                             "-Wl,--subsystem,console", "-o", exe])
                self.assertEqual(built.returncode, 0, f"{standard}: {built.stderr[-2000:]}")
                for tier, code in (("3", 0), ("2", 1)):
                    imports = run([sys.executable, ROOT / "tools/check_imports.py", exe, "--tier", tier])
                    self.assertEqual(imports.returncode, code, f"{standard}, tier {tier}: {imports.stdout}{imports.stderr}")
                    for name in ("waveOutGetPosition", "waveOutPause", "waveOutRestart"):
                        self.assertEqual(name in imports.stdout + imports.stderr, tier == "2", f"{standard}, tier {tier}: {name}")
                if can_run_windows_programs():
                    code, out, err = run_with_watchdog([str(exe)], timeout=30)
                    self.assertIn(code, (0, 100), f"{standard}: {out}{err}")  # 100: this machine has no sound device


if __name__ == "__main__":
    unittest.main()
