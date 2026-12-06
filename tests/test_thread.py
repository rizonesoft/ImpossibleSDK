"""Base's public thread interface, include/impossible/thread.h (D07 T01 §17).

The fixture tests/fixtures/thread_test.c runs every case through the public interface. On Linux it runs natively
under ThreadSanitizer against src/thread.c's POSIX backend (this service's fake), with and without the fault and
clock hooks; on Windows it runs against the built ImpossibleSDK. A planted no-op im_mutex_unlock must stall or fail
the fixture: the harness stops the whole process group at a watchdog and names the step that stalled.
"""
import os
import platform
import re
import shutil
import signal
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
EXE = ".exe" if os.name == "nt" else ""
FIXTURE = ROOT / "tests/fixtures/thread_test.c"
HEADER = ROOT / "include/impossible/thread.h"
WATCHDOG_SECONDS = 60


def run_with_watchdog(cmd, timeout=WATCHDOG_SECONDS):
    """Runs `cmd` in its own process group and returns (returncode or None on timeout, stdout, stderr). On timeout
    the whole group is killed, so no thread or child outlives the test."""
    if os.name == "nt":
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
    else:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        out, err = proc.communicate(timeout=timeout)
        return proc.returncode, out, err
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30, check=False)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
        out, err = proc.communicate()
        return None, out, err


def last_step(out):
    steps = re.findall(r"^step: (\S+)$", out, re.MULTILINE)
    return steps[-1] if steps else "<none>"


def can_run_windows_programs():
    return os.name == "nt" or "microsoft" in platform.release().lower()


def public_functions():
    return sorted(set(re.findall(r"\b(im_[a-z0-9_]+)\s*\(", re.sub(r"/\*.*?\*/", "", HEADER.read_text(encoding="utf-8"), flags=re.S))))


@unittest.skipUnless(sys.platform.startswith("linux"), "the native ThreadSanitizer run is on Linux (tools/prove.py)")
class ThreadSanitizerHost(unittest.TestCase):
    """The public interface under ThreadSanitizer on the POSIX backend."""

    def _build(self, out, sources, hooks):
        clang = shutil.which("clang")
        self.assertIsNotNone(clang, "clang with ThreadSanitizer is required on Linux")
        cmd = [clang, "-std=gnu23", "-O1", "-g", "-fsanitize=thread", "-pthread", "-Wall", "-Wextra", "-Werror",
               f"-I{ROOT / 'include'}", *(["-DIM_THREADING_TEST_HOOKS"] if hooks else []),
               str(FIXTURE), *map(str, sources), "-o", str(out)]
        comp = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        self.assertEqual(comp.returncode, 0, comp.stderr)
        symbols = subprocess.run(["nm", str(out)], capture_output=True, text=True, timeout=60, check=True).stdout
        self.assertIn("__tsan_init", symbols, "the fixture was not built with ThreadSanitizer")

    def test_public_interface_under_thread_sanitizer(self):
        with tempfile.TemporaryDirectory() as td:
            for hooks in (False, True):
                exe = Path(td) / f"thread_tsan_{int(hooks)}"
                self._build(exe, [ROOT / "src/thread.c"], hooks)
                rc, out, err = run_with_watchdog([str(exe)])
                self.assertIsNotNone(rc, f"stalled at step {last_step(out)} (hooks={hooks})")
                self.assertEqual(rc, 0, f"hooks={hooks} step {last_step(out)}\n{out[-2000:]}\n{err[-4000:]}")
                self.assertIn("thread_test: OK 800000", out)
                self.assertNotIn("ThreadSanitizer", err)

    def test_noop_unlock_is_caught(self):
        src = (ROOT / "src/thread.c").read_text(encoding="utf-8")
        target = ("    __atomic_store_n(&mutex->owner_, 0ULL, __ATOMIC_RELAXED);\n"
                  "    im_os_unlock(&mutex->state_);\n"
                  "    return IM_STATUS_OK;")
        self.assertEqual(src.count(target), 1)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Keep im_os_unlock referenced so -Werror does not stop the build before the fixture runs.
            (tmp / "thread.c").write_text(src.replace(target, "    if (0) im_os_unlock(&mutex->state_);\n    return IM_STATUS_OK;", 1),
                                          encoding="utf-8")
            shutil.copy2(ROOT / "src/thread_hooks.h", tmp / "thread_hooks.h")
            exe = tmp / "thread_mut"
            self._build(exe, [tmp / "thread.c"], hooks=True)
            rc, out, _err = run_with_watchdog([str(exe)], timeout=20)
            self.assertNotEqual(rc, 0, "a no-op im_mutex_unlock passed the fixture")
            # A build or start failure would leave no step; the mutation must be caught at a mutex step.
            self.assertTrue(last_step(out).startswith("mutex"), f"caught at an unexpected step: {last_step(out)}")


class WindowsBuild(unittest.TestCase):
    """The public interface built into ImpossibleSDK for Windows."""

    def _archives(self):
        sdk_a = BUILD / "libImpossibleSDK.a"
        win_a = BUILD / "generated" / "libim_win.a"
        private_h = BUILD / "generated" / "im_private.h"
        for p in (sdk_a, win_a, private_h):
            self.assertTrue(p.is_file(), f"missing {p}: run python3 tools/build.py")
        return sdk_a, win_a, private_h

    def test_c_and_cxx_programs_link_against_base_alone_at_tier_0(self):
        """Every function, called from C23 and from C++23, links against ImpossibleSDK without src/thread.c."""
        sdk_a, win_a, _ = self._archives()
        fns = public_functions()
        self.assertGreaterEqual(len(fns), 20, "the header parse found too few functions")
        entries = ",\n".join(f"    (void *)(uintptr_t)&{fn}" for fn in fns)
        body = ("#include <impossible/thread.h>\n"
                "static volatile uintptr_t sink;\n"
                "static void * const volatile fn_table[] = {\n" + entries + "\n};\n"
                "int im_main(void) {\n"
                "    uintptr_t acc = 0;\n"
                "    for (size_t i = 0; i < sizeof(fn_table) / sizeof(fn_table[0]); i++) acc ^= (uintptr_t)fn_table[i];\n"
                "    im_mutex m = IM_MUTEX_INIT; (void)im_mutex_lock(&m); (void)im_mutex_unlock(&m);\n"
                "    sink = acc ^ (uintptr_t)im_thread_id();\n    return sink == 0 ? 1 : 0;\n}\n")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for lang, compiler, std, name in (("c", "clang", "-std=c23", "every.c"),
                                              ("c++", "clang++", "-std=c++23", "every.cpp")):
                src = tmp / name
                src.write_text(body if lang == "c" else body.replace("int im_main", 'extern "C" int im_main'),
                               encoding="utf-8")
                exe = tmp / f"every_{lang.replace('+', 'x')}.exe"
                cmd = [str(LLVM / f"x86_64-w64-mingw32-{compiler}{EXE}"), std, "-O2", "-ffreestanding",
                       "-fno-builtin", "-fno-stack-protector", "-Wall", "-Wextra", "-Werror",
                       f"-I{ROOT / 'include'}", str(src), str(sdk_a), str(win_a),
                       "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,console", "-o", str(exe)]
                if lang == "c++":
                    cmd[cmd.index("-ffreestanding")] = "-fno-exceptions"
                link = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
                self.assertEqual(link.returncode, 0, f"{lang}: {link.stderr}")
                imp = subprocess.run([sys.executable, str(ROOT / "tools/check_imports.py"), str(exe), "--tier", "0"],
                                     capture_output=True, text=True, timeout=60, check=False)
                self.assertEqual(imp.returncode, 0, f"{lang}: {imp.stdout}{imp.stderr}")
                if can_run_windows_programs():
                    rc, out, err = run_with_watchdog([str(exe)])
                    self.assertEqual(rc, 0, f"{lang} runtime failed: {out}{err}")

    def test_fixture_runs_on_windows(self):
        sdk_a, win_a, private_h = self._archives()
        cc = LLVM / f"x86_64-w64-mingw32-clang{EXE}"
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            builds = {
                "thread_test.exe": [str(FIXTURE), str(sdk_a), str(win_a)],
                # The hooked build compiles its own src/thread.c; the archive's copy is then never pulled in.
                "thread_hooks.exe": ["-DIM_THREADING_TEST_HOOKS", "-include", str(private_h),
                                     str(FIXTURE), str(ROOT / "src/thread.c"), str(sdk_a), str(win_a)],
            }
            for name, inputs in builds.items():
                exe = tmp / name
                cmd = [str(cc), "-std=c23", "-O2", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
                       "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'include'}", *inputs, "-lkernel32",
                       "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,console", "-o", str(exe)]
                link = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
                self.assertEqual(link.returncode, 0, f"{name}: {link.stderr}")
                if not can_run_windows_programs():
                    continue
                rc, out, err = run_with_watchdog([str(exe)])
                self.assertIsNotNone(rc, f"{name} stalled at step {last_step(out)}")
                self.assertEqual(rc, 0, f"{name} step {last_step(out)}\n{out[-2000:]}\n{err[-2000:]}")
                self.assertIn("thread_test: OK 800000", out)


if __name__ == "__main__":
    unittest.main()
