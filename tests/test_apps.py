"""A program in its own folder is built only with the SDK it pins."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import app_build


def git(folder, *arguments):
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
    return subprocess.run(["git", "-C", str(folder), *identity, *arguments], capture_output=True, text=True, check=True).stdout.strip()


class Pin(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.sdk, self.program = Path(self.temp.name, "sdk"), Path(self.temp.name, "program")
        self.sdk.mkdir(), self.program.mkdir()
        git(self.sdk, "init", "-q")
        git(self.sdk, "config", "core.hooksPath", os.devnull)
        (self.sdk / "file").write_text("one")
        git(self.sdk, "add", "file")
        git(self.sdk, "commit", "-qm", "one")
        self.pin(git(self.sdk, "rev-parse", "HEAD"))

    def pin(self, commit):
        (self.program / "sdk.json").write_text(json.dumps({"commit": commit}))

    def sdk_used(self):
        return app_build.sdk_at(app_build.pinned(self.program), self.sdk, Path(self.temp.name, "cache"))

    def test_an_edit_git_was_told_not_to_see_is_not_used(self):
        git(self.sdk, "update-index", "--assume-unchanged", "file")
        (self.sdk / "file").write_text("two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")

    def test_the_pinned_commit_is_used_after_the_sdk_moves_on_or_is_edited(self):
        (self.sdk / "file").write_text("two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")
        git(self.sdk, "commit", "-qam", "two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")

    def test_a_copy_that_was_changed_is_refused(self):
        (self.sdk / "file").write_text("two")
        for name in ("file", "extra"):
            copy = self.sdk_used()
            (copy / name).write_text("changed")
            self.assertRaisesRegex(SystemExit, "is not the SDK at that commit", self.sdk_used)
            (copy / name).write_text("one") if name == "file" else None

    def test_an_unknown_commit_a_short_or_a_missing_pin_is_refused(self):
        self.pin("0" * 40)
        self.assertRaisesRegex(SystemExit, "does not have the pinned commit", self.sdk_used)
        self.pin("abc")
        self.assertRaisesRegex(SystemExit, "not a full hash", self.sdk_used)
        (self.program / "sdk.json").unlink()
        self.assertRaisesRegex(SystemExit, "does not name a commit", self.sdk_used)

    def test_two_consecutive_pinned_snapshot_builds_keep_snapshot_immutable(self):
        # Running tools/app_build.py twice consecutively against a pinned SDK commit must
        # pass both times and leave zero generated files inside the immutable sdk-<commit> directory.
        import shutil
        sys.path.insert(0, str(ROOT / "tools"))
        import bootstrap as boot

        for part in boot.components() + boot.sources():
            if not boot.home(part).is_dir():
                self.skipTest(f"needs bootstrapped {part['name']} in {boot.tools_root()}")

        skip = shutil.ignore_patterns("__pycache__", "node_modules", "build")
        for folder in ("tools", "cmake", "abi", "include", "src", "ui", "parts", "licenses"):
            shutil.copytree(ROOT / folder, self.sdk / folder, ignore=skip, dirs_exist_ok=True)
        for rel in ("toolchain.json", "parts.json"):
            shutil.copy2(ROOT / rel, self.sdk / rel)
        git(self.sdk, "add", "tools", "cmake", "abi", "include", "src", "ui", "parts", "licenses", "toolchain.json", "parts.json")
        git(self.sdk, "commit", "-qm", "add sdk build tools and cxx part")
        commit = git(self.sdk, "rev-parse", "HEAD")
        self.pin(commit)
        (self.program / "main.cpp").write_text(
            '#include <impossible/base.h>\n#include <vector>\n'
            'extern "C" int im_main(void) { std::vector<int> v{1, 2, 3}; return v.size() == 3 ? 0 : 1; }\n',
            encoding="utf-8",
            newline="\n",
        )
        (self.program / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.28)\n"
            "project(pin_smoke LANGUAGES C CXX)\n"
            'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
            "add_executable(pin_smoke main.cpp)\n"
            "target_link_libraries(pin_smoke PRIVATE ImpossibleCxx)\n"
            "target_link_options(pin_smoke PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)\n",
            encoding="utf-8",
            newline="\n",
        )
        snap = boot.tools_root() / f"sdk-{commit}"
        self.addCleanup(shutil.rmtree, snap, True)
        out = Path(self.temp.name, "app_out")
        def run_kill_tree(cmd, timeout):
            import errno as _errno
            import signal
            kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True}
            if os.name == "nt":
                kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            else:
                kw["start_new_session"] = True
            proc = subprocess.Popen(cmd, **kw)
            try:
                out_s, err_s = proc.communicate(timeout=timeout)
                return proc.returncode, out_s, err_s
            except BaseException:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError as exc:
                        if exc.errno != _errno.ESRCH:
                            raise
                proc.wait(timeout=10)
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stderr is not None:
                    proc.stderr.close()
                raise

        import hashlib

        def snap_digest(root_dir):
            return {
                p.relative_to(root_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root_dir.rglob("*")) if p.is_file()
            }

        expected_snap = None
        for _ in range(2):
            rc, out_s, err_s = run_kill_tree(
                [sys.executable, str(self.sdk / "tools/app_build.py"), str(self.program), "--no-test", "--out", str(out)],
                timeout=300,
            )
            self.assertEqual(rc, 0, err_s + out_s)
            self.assertTrue(snap.is_dir(), f"expected snapshot {snap}")
            self.assertTrue((out / "pin_smoke.exe").is_file(), "expected pin_smoke.exe built against ImpossibleCxx")
            self.assertFalse((snap / "build").exists(), "app_build must never write into immutable sdk-<commit> snapshot")
            # Verify the entire snapshot tree matches the pinned commit byte-for-byte after every build.
            app_build.sdk_at(commit, self.sdk, boot.tools_root())
            cur_snap = snap_digest(snap)
            if expected_snap is None:
                expected_snap = cur_snap
            else:
                self.assertEqual(cur_snap, expected_snap, "pinned snapshot files changed between consecutive builds")


class CxxProgramBuild(unittest.TestCase):
    """D09 T01 §8: impossible_add_program(... CXX ...), pinned compiler enforcement, tier checks, and app_build isolation."""

    @staticmethod
    def _run_kill_tree(cmd, timeout=180, env=None, cwd=None):
        import errno as _errno
        import signal
        kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True, "env": env, "cwd": cwd}
        if os.name == "nt":
            kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            kw["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kw)
        try:
            out_s, err_s = proc.communicate(timeout=timeout)
            return proc.returncode, out_s, err_s
        except BaseException:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError as exc:
                    if exc.errno != _errno.ESRCH:
                        raise
            proc.wait(timeout=10)
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.stderr is not None:
                proc.stderr.close()
            raise

    @classmethod
    def _tools(cls):
        import bootstrap as boot
        exe = ".exe" if os.name == "nt" else ""
        parts = {p["name"]: boot.home(p) for p in boot.components()}
        srcs = {p["name"]: boot.home(p) for p in boot.sources()}
        return {
            "cmake": parts["cmake"] / "bin" / f"cmake{exe}",
            "ninja": parts["ninja"] / f"ninja{exe}",
            "llvm": parts["llvm-mingw"],
            "runtimes": srcs["llvm-runtimes"],
            "exe": exe,
        }

    def _require_tools(self):
        t = self._tools()
        for k in ("cmake", "ninja"):
            if not t[k].is_file():
                self.skipTest(f"needs bootstrapped {k}")
        if not t["llvm"].is_dir() or not t["runtimes"].is_dir():
            self.skipTest("needs bootstrapped llvm-mingw and llvm-runtimes")
        return t

    @staticmethod
    def _can_run_windows_pe():
        if os.name == "nt":
            return True
        return Path("/proc/sys/fs/binfmt_misc/WSLInterop").exists() or Path("/mnt/c/Windows/System32/cmd.exe").exists()

    def test_cxx_program_flags_prefix_maps_link_order_env_isolation_and_windows_run(self):
        t = self._require_tools()
        with tempfile.TemporaryDirectory() as td:
            # Directory with a space in its path to verify quoted -ffile-prefix-map arguments.
            app_dir = Path(td) / "my cxx app"
            app_dir.mkdir(parents=True)
            (app_dir / "main.cpp").write_text(
                "#if __cplusplus < 202302L\n"
                "#error expected C++23\n"
                "#endif\n"
                "#include <impossible/base.h>\n"
                "#include <charconv>\n"
                "#include <stdexcept>\n"
                "#include <string>\n"
                "static int check_runtime(void) {\n"
                "    char buf[32];\n"
                "    auto res = std::to_chars(buf, buf + sizeof(buf), 12345);\n"
                "    if (res.ec != std::errc{}) return 1;\n"
                "    std::string s(buf, res.ptr);\n"
                "    try { throw std::runtime_error(s); } catch (const std::runtime_error &e) {\n"
                "        return std::string(e.what()) == \"12345\" ? 0 : 2;\n"
                "    }\n"
                "}\n"
                "extern \"C\" int im_main(void) {\n"
                "    int rc = check_runtime();\n"
                "    if (rc == 0) (void)im_print(\"CXX_CMAKE_OK\\n\");\n"
                "    return rc;\n"
                "}\n",
                encoding="utf-8",
                newline="\n",
            )
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(CxxApp LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(CxxApp CONSOLE CXX TIER 0 SOURCES main.cpp)\n",
                encoding="utf-8",
                newline="\n",
            )
            # Distinguish shipping SDK artifact from a sibling MSVC developer-tools build.
            msvc_dir = app_dir / "build" / "msvc"
            msvc_dir.mkdir(parents=True)
            msvc_dummy = b"MSVC_DEV_TOOLS_NOT_SHIPPING"
            (msvc_dir / "CxxApp.exe").write_bytes(msvc_dummy)

            # Pre-seed --out with stale generic AND Release shell flags in CMakeCache.txt and pass hostile env.
            out_dir = Path(td) / "reused_out"
            out_dir.mkdir()
            (out_dir / "CMakeCache.txt").write_text(
                "CMAKE_CXX_FLAGS:STRING=-DOLD_SEEDED_CXX_FLAG=1\n"
                "CMAKE_EXE_LINKER_FLAGS:STRING=-Wl,--old-seeded-ld-flag\n"
                "CMAKE_STATIC_LINKER_FLAGS:STRING=--old-seeded-ar-flag\n"
                "CMAKE_CXX_FLAGS_RELEASE:STRING=-O3 -DNDEBUG -DOLD_RELEASE_CXX_FLAG=1\n"
                "CMAKE_EXE_LINKER_FLAGS_RELEASE:STRING=-Wl,--old-release-ld-flag\n"
                "CMAKE_STATIC_LINKER_FLAGS_RELEASE:STRING=--old-release-ar-flag\n",
                encoding="utf-8",
                newline="\n",
            )
            hostile_env = {
                **os.environ,
                "CC": "/nonexistent/hostile-cc",
                "CXX": "/nonexistent/hostile-cxx",
                "CFLAGS": "-DHOSTILE_ENV_C=1",
                "CXXFLAGS": "-DHOSTILE_ENV_CXX=1",
                "LDFLAGS": "-Wl,--hostile-env-ld",
            }
            rc, out_s, err_s = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(app_dir), "--any-sdk", "--no-test", "--out", str(out_dir)],
                timeout=300,
                env=hostile_env,
            )
            self.assertEqual(rc, 0, err_s + out_s)

            # Inspect build.ninja for all 10 public_cxx_flags, both -ffile-prefix-map args,
            # absence of seeded/hostile flags, and ImpossibleCxx first on the LINK_LIBRARIES line.
            ninja_text = (out_dir / "build.ninja").read_text(encoding="utf-8")
            self.assertNotIn("OLD_SEEDED_CXX_FLAG", ninja_text)
            self.assertNotIn("old-seeded-ld-flag", ninja_text)
            self.assertNotIn("old-seeded-ar-flag", ninja_text)
            self.assertNotIn("OLD_RELEASE_CXX_FLAG", ninja_text)
            self.assertNotIn("old-release-ld-flag", ninja_text)
            self.assertNotIn("old-release-ar-flag", ninja_text)
            self.assertNotIn("HOSTILE_ENV_CXX", ninja_text)
            self.assertNotIn("hostile-env-ld", ninja_text)

            rt_spec = json.loads((ROOT / "parts/cxx/runtime_sources.json").read_text(encoding="utf-8"))
            cxx_obj_idx = ninja_text.find("CMakeFiles/CxxApp.dir/main.cpp.obj")
            self.assertNotEqual(cxx_obj_idx, -1, "missing main.cpp.obj rule in build.ninja")
            cxx_block = ninja_text[cxx_obj_idx:cxx_obj_idx + 4000]
            for flag in rt_spec["public_cxx_flags"]:
                self.assertIn(flag, cxx_block, f"missing public_cxx_flag {flag} in CxxApp compile rule")
            src_posix = app_dir.resolve().as_posix()
            sdk_posix = ROOT.resolve().as_posix()
            self.assertIn(f"-ffile-prefix-map={src_posix}=.", cxx_block)
            self.assertIn(f"-ffile-prefix-map={sdk_posix}=sdk", cxx_block)

            link_idx = ninja_text.find("build CxxApp.exe:")
            self.assertNotEqual(link_idx, -1, "missing CxxApp.exe link rule in build.ninja")
            link_lines = ninja_text[link_idx:].splitlines()[1:]
            edge_bindings = []
            for ln in link_lines:
                if not ln.startswith("  "):
                    break
                edge_bindings.append(ln.strip())
            link_lib_lines = [ln for ln in edge_bindings if ln.startswith("LINK_LIBRARIES =")]
            self.assertTrue(link_lib_lines, f"missing LINK_LIBRARIES binding in CxxApp.exe edge: {edge_bindings}")
            link_libs = link_lib_lines[0]
            pos_cxx = link_libs.find("libImpossibleCxx.a")
            pos_parts = link_libs.find("libImpossibleParts.a")
            pos_ui = link_libs.find("libImpossibleUI.a")
            pos_sdk = link_libs.find("libImpossibleSDK.a")
            self.assertTrue(0 <= pos_cxx < pos_parts < pos_ui < pos_sdk,
                            f"expected ImpossibleCxx before Parts/UI/SDK in LINK_LIBRARIES: {link_libs}")

            exe_path = out_dir / "CxxApp.exe"
            self.assertTrue(exe_path.is_file())
            self.assertNotEqual(exe_path.read_bytes(), msvc_dummy)
            self.assertEqual((msvc_dir / "CxxApp.exe").read_bytes(), msvc_dummy)

            # Verify import check explicitly and execute on Windows when on a Windows host.
            rc_imp, out_imp, err_imp = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/check_imports.py"), str(exe_path), "--tier", "0"],
                timeout=30,
            )
            self.assertEqual(rc_imp, 0, err_imp + out_imp)
            if self._can_run_windows_pe():
                os.chmod(exe_path, 0o755)
                rc_run, out_run, err_run = self._run_kill_tree([str(exe_path)], timeout=30)
                self.assertEqual(rc_run, 0, err_run + out_run)
                self.assertIn("CXX_CMAKE_OK", out_run)

    def test_cxx_tier_checkpoint_window_run_passes_tier1_fails_tier0_and_plain_win32_fails_link(self):
        self._require_tools()
        with tempfile.TemporaryDirectory() as td:
            app_dir = Path(td) / "tier_app"
            app_dir.mkdir()
            (app_dir / "main.cpp").write_text(
                "#include <impossible/base.h>\n"
                "#include <impossible/window.h>\n"
                "extern \"C\" int im_main(void) {\n"
                "    im_window w = {.title = L\"Tier\", .width = 160, .height = 120};\n"
                "    return im_window_run(&w, true) ? 0 : 1;\n"
                "}\n",
                encoding="utf-8",
                newline="\n",
            )
            cmake_tpl = (
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(TierApp LANGUAGES C CXX)\n"
                'include("${{IMPOSSIBLE_SDK_DIR}}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(TierApp CONSOLE CXX TIER {tier} SOURCES main.cpp)\n"
            )
            # Same source succeeds at Tier 1.
            (app_dir / "CMakeLists.txt").write_text(cmake_tpl.format(tier=1), encoding="utf-8", newline="\n")
            out1 = Path(td) / "out_t1"
            rc1, o1, e1 = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(app_dir), "--any-sdk", "--no-test", "--out", str(out1)],
                timeout=600,
            )
            self.assertEqual(rc1, 0, e1 + o1)
            self.assertTrue((out1 / "TierApp.exe").is_file())

            # Same source fails at Tier 0 with the exact tier-0 diagnostic.
            (app_dir / "CMakeLists.txt").write_text(cmake_tpl.format(tier=0), encoding="utf-8", newline="\n")
            out0 = Path(td) / "out_t0"
            rc0, o0, e0 = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(app_dir), "--any-sdk", "--no-test", "--out", str(out0)],
                timeout=600,
            )
            self.assertNotEqual(rc0, 0, "expected Tier 0 build with im_window_run to fail")
            self.assertIn("user32.dll: CreateWindowExW is not in tier 0", o0 + e0)

            # A shipping C++ target calling plain GetSystemMetrics directly fails to link (no system import libs).
            raw_dir = Path(td) / "raw_win32_app"
            raw_dir.mkdir()
            (raw_dir / "main.cpp").write_text(
                "#include <impossible/base.h>\n"
                'extern "C" __declspec(dllimport) int GetSystemMetrics(int);\n'
                'extern "C" int im_main(void) { return GetSystemMetrics(0) > 0 ? 0 : 1; }\n',
                encoding="utf-8",
                newline="\n",
            )
            (raw_dir / "CMakeLists.txt").write_text(cmake_tpl.format(tier=1), encoding="utf-8", newline="\n")
            out_raw = Path(td) / "out_raw"
            rc_raw, o_raw, e_raw = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(raw_dir), "--any-sdk", "--no-test", "--out", str(out_raw)],
                timeout=600,
            )
            self.assertNotEqual(rc_raw, 0, "shipping target calling plain GetSystemMetrics must fail to link")
            self.assertIn("GetSystemMetrics", o_raw + e_raw)
            self.assertIn("undefined symbol", (o_raw + e_raw).lower())

    def test_compiler_pin_payload_and_public_helper_refusals(self):
        import shutil
        t = self._require_tools()
        sdk_posix = ROOT.resolve().as_posix()

        def configure(proj_dir, build_dir, extra_args, use_toolchain=True, llvm_dir=None, runtimes_dir=None):
            cmd = [str(t["cmake"]), "-S", str(proj_dir), "-B", str(build_dir), "-G", "Ninja",
                   f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                   f"-DPython3_EXECUTABLE={sys.executable}",
                   f"-DIMPOSSIBLE_SDK_DIR={sdk_posix}",
                   "-DCMAKE_BUILD_TYPE=Release"]
            if use_toolchain:
                cmd.append(f"-DCMAKE_TOOLCHAIN_FILE={ROOT / 'cmake/toolchain.cmake'}")
                cmd.append(f"-DIMPOSSIBLE_LLVM={llvm_dir if llvm_dir is not None else t['llvm']}")
            if runtimes_dir is not None:
                cmd.append(f"-DIMPOSSIBLE_LLVM_RUNTIMES={runtimes_dir}")
            cmd.extend(extra_args)
            return self._run_kill_tree(cmd, timeout=60)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            # 1) Fake IMPOSSIBLE_LLVM root with runnable marker driver: prove driver writes marker
            #    when invoked directly, then assert configure refuses BEFORE invoking it.
            fake_llvm = td_path / "fake_llvm"
            (fake_llvm / "bin").mkdir(parents=True)
            marker = td_path / "driver_invoked.txt"
            if os.name == "nt":
                marker_src = td_path / "marker_drv.c"
                marker_src.write_text(
                    "#include <stdio.h>\n"
                    "int main(void) {\n"
                    f'    FILE *f = fopen("{marker.as_posix()}", "wb");\n'
                    '    if (f) { fputs("RAN\\n", f); fclose(f); }\n'
                    "    return 0;\n"
                    "}\n",
                    encoding="utf-8",
                    newline="\n",
                )
                marker_bin = td_path / "marker_drv.exe"
                rc_m, om, em = self._run_kill_tree(
                    [str(t["llvm"] / "bin/x86_64-w64-mingw32-clang.exe"), str(marker_src), "-o", str(marker_bin)],
                    timeout=60,
                )
                self.assertEqual(rc_m, 0, em + om)
                for name in ("clang", "x86_64-w64-mingw32-clang", "x86_64-w64-mingw32-clang++"):
                    shutil.copy2(marker_bin, fake_llvm / "bin" / f"{name}.exe")
            else:
                for name in ("clang", "x86_64-w64-mingw32-clang", "x86_64-w64-mingw32-clang++"):
                    drv = fake_llvm / "bin" / name
                    drv.write_text(f"#!/bin/sh\necho RAN > '{marker}'\nexit 0\n", encoding="utf-8", newline="\n")
                    os.chmod(drv, 0o755)
            probe_drv = fake_llvm / "bin" / f"x86_64-w64-mingw32-clang{t['exe']}"
            rc_p, op, ep = self._run_kill_tree([str(probe_drv)], timeout=30)
            self.assertEqual(rc_p, 0, ep + op)
            self.assertTrue(marker.is_file(), "marker driver self-check failed to create marker")
            marker.unlink()

            p1 = td_path / "p_fake_llvm"
            p1.mkdir()
            (p1 / "main.c").write_text("int im_main(void) { return 0; }\n", encoding="utf-8")
            (p1 / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(P1 LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(P1 CONSOLE TIER 0 SOURCES main.c)\n",
                encoding="utf-8",
            )
            rc, o, e = configure(p1, td_path / "b_fake_llvm", [], llvm_dir=fake_llvm)
            self.assertNotEqual(rc, 0)
            self.assertIn("IMPOSSIBLE_LLVM is not the pinned llvm-mingw toolchain", o + e)
            self.assertFalse(marker.exists(), "unpinned driver must never be invoked before pin verification")

            # 2) Tampered compiler/linker payloads while receipt + wrappers match -> --verify-llvm refuses.
            import bootstrap as boot
            tc_data = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
            host_key = "windows" if os.name == "nt" else "linux"
            llvm_runs = next(p for p in tc_data[host_key] if p["name"] == "llvm-mingw")["runs"]
            payload_rels = (
                ("bin/clang-23.exe", "bin/libc++.dll", "bin/libLLVM-23.dll")
                if os.name == "nt"
                else ("bin/ld.lld", "lib/libLLVM.so.23.1")
            )
            for idx_p, payload_rel in enumerate(payload_rels):
                tamper_llvm = td_path / f"tamper_llvm_{idx_p}"
                (tamper_llvm / "bin").mkdir(parents=True)
                (tamper_llvm / "lib").mkdir(parents=True)
                shutil.copy2(t["llvm"] / boot.PIN_RECEIPT, tamper_llvm / boot.PIN_RECEIPT)
                for rel in llvm_runs:
                    dst = tamper_llvm / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if rel == payload_rel:
                        dst.write_bytes(b"TAMPERED_LLVM_PAYLOAD")
                    else:
                        os.symlink(t["llvm"] / rel, dst) if os.name != "nt" else shutil.copy2(t["llvm"] / rel, dst)
                rc_v, o_v, e_v = self._run_kill_tree(
                    [sys.executable, str(ROOT / "tools/bootstrap.py"), "--verify-llvm", str(tamper_llvm)],
                    timeout=30,
                )
                self.assertNotEqual(rc_v, 0, f"expected --verify-llvm to reject tampered {payload_rel}")
                self.assertIn(payload_rel.split("/")[-1], o_v + e_v)

            # 3) Installed i686-w64-mingw32-clang++ override -> refused (driver filename preserved).
            i686_cxx = t["llvm"] / "bin" / f"i686-w64-mingw32-clang++{t['exe']}"
            self.assertTrue(i686_cxx.is_file(), f"expected {i686_cxx} in pinned llvm-mingw")
            rc, o, e = configure(p1, td_path / "b_i686_cxx", [f"-DCMAKE_CXX_COMPILER={i686_cxx}"])
            self.assertNotEqual(rc, 0)
            self.assertIn("shipping targets require the pinned llvm-mingw compiler", o + e)

            # 4) C compiler override -> refused.
            i686_c = t["llvm"] / "bin" / f"i686-w64-mingw32-clang{t['exe']}"
            rc, o, e = configure(p1, td_path / "b_i686_c", [f"-DCMAKE_C_COMPILER={i686_c}"])
            self.assertNotEqual(rc, 0)
            self.assertIn("shipping targets require the pinned llvm-mingw compiler", o + e)

            # 5) Missing toolchain file -> refused with SDK diagnostic (before enable_language(RC)).
            rc, o, e = configure(p1, td_path / "b_no_tc", [], use_toolchain=False)
            self.assertNotEqual(rc, 0)
            self.assertIn("configure with -DCMAKE_TOOLCHAIN_FILE=", " ".join((o + e).split()))

            # 6) Shipping UNCHECKED (without CXX and with CXX) and external impossible_add_test_program -> refused.
            for idx, kw in enumerate(("", "CXX ")):
                pu = td_path / f"p_unchecked_{idx}"
                pu.mkdir()
                src_name = "main.cpp" if kw else "main.c"
                (pu / src_name).write_text('extern "C" int im_main(void) { return 0; }\n' if kw else "int im_main(void) { return 0; }\n", encoding="utf-8")
                (pu / "CMakeLists.txt").write_text(
                    "cmake_minimum_required(VERSION 4.0)\nproject(PU LANGUAGES C CXX)\n"
                    'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                    f"impossible_add_program(PU CONSOLE {kw}UNCHECKED SOURCES {src_name})\n",
                    encoding="utf-8",
                )
                rc, o, e = configure(pu, td_path / f"b_unchecked_{idx}", [], runtimes_dir=t["runtimes"])
                self.assertNotEqual(rc, 0)
                self.assertIn("UNCHECKED is not allowed on impossible_add_program", o + e)

            pt = td_path / "p_ext_test"
            pt.mkdir()
            (pt / "main.c").write_text("int im_main(void) { return 0; }\n", encoding="utf-8")
            (pt / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PT LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_test_program(PT CONSOLE TIER 0 SOURCES main.c)\n",
                encoding="utf-8",
            )
            rc, o, e = configure(pt, td_path / "b_ext_test", [], runtimes_dir=t["runtimes"])
            self.assertNotEqual(rc, 0)
            self.assertIn("impossible_add_test_program is reserved for internal SDK test fixtures", o + e)

            # 7) C++ sources without CXX keyword: uncommon suffix (main.c++) AND explicit LANGUAGE CXX property.
            p_ext = td_path / "p_no_cxx_ext"
            p_ext.mkdir()
            (p_ext / "main.c++").write_text('extern "C" int im_main(void) { return 0; }\n', encoding="utf-8")
            (p_ext / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PExt LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PExt CONSOLE TIER 0 SOURCES main.c++)\n",
                encoding="utf-8",
            )
            rc, o, e = configure(p_ext, td_path / "b_no_cxx_ext", [], runtimes_dir=t["runtimes"])
            self.assertNotEqual(rc, 0)
            self.assertIn("C++ sources require the CXX keyword", o + e)

            p_prop = td_path / "p_no_cxx_prop"
            p_prop.mkdir()
            (p_prop / "main.c").write_text('extern "C" int im_main(void) { return 0; }\n', encoding="utf-8")
            (p_prop / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PProp LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "set_source_files_properties(main.c PROPERTIES LANGUAGE CXX)\n"
                "impossible_add_program(PProp CONSOLE TIER 0 SOURCES main.c)\n",
                encoding="utf-8",
            )
            rc, o, e = configure(p_prop, td_path / "b_no_cxx_prop", [], runtimes_dir=t["runtimes"])
            self.assertNotEqual(rc, 0)
            self.assertIn("C++ sources require the CXX keyword", o + e)

            # 7b) Late target_sources() .cpp added after impossible_add_program without CXX -> build fails.
            p_late = td_path / "p_late_cxx"
            p_late.mkdir()
            (p_late / "main.c").write_text("extern int extra_fn(void); int im_main(void) { return extra_fn(); }\n", encoding="utf-8")
            (p_late / "extra.cpp").write_text('extern "C" int extra_fn(void) { return 0; }\n', encoding="utf-8")
            (p_late / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PLate LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PLate CONSOLE TIER 0 SOURCES main.c)\n"
                "target_sources(PLate PRIVATE extra.cpp)\n",
                encoding="utf-8",
            )
            b_late = td_path / "b_late_cxx"
            rc_lc, o_lc, e_lc = configure(p_late, b_late, [], runtimes_dir=t["runtimes"])
            self.assertEqual(rc_lc, 0, e_lc + o_lc)
            rc_lb, o_lb, e_lb = self._run_kill_tree([str(t["cmake"]), "--build", str(b_late)], timeout=60)
            self.assertNotEqual(rc_lb, 0, "late target_sources() .cpp without CXX must fail build")
            self.assertIn("C++ sources require the CXX keyword in impossible_add_program", o_lb + e_lb)

            # 8) CXX without materialized runtime -> refused; supplying IMPOSSIBLE_LLVM_RUNTIMES -> configures cleanly.
            iso_sdk = td_path / "iso_sdk"
            skip = shutil.ignore_patterns("__pycache__", "node_modules", "build")
            for folder in ("cmake", "abi", "include", "src", "ui", "parts", "tools"):
                shutil.copytree(ROOT / folder, iso_sdk / folder, ignore=skip)
            shutil.copy2(ROOT / "toolchain.json", iso_sdk / "toolchain.json")
            p_rt = td_path / "p_no_rt"
            p_rt.mkdir()
            (p_rt / "main.cpp").write_text('extern "C" int im_main(void) { return 0; }\n', encoding="utf-8")
            (p_rt / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PRt LANGUAGES C CXX)\n"
                f'include("{iso_sdk.as_posix()}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PRt CONSOLE CXX TIER 0 SOURCES main.cpp)\n",
                encoding="utf-8",
            )
            rc_no_rt, o_nr, e_nr = self._run_kill_tree(
                [str(t["cmake"]), "-S", str(p_rt), "-B", str(td_path / "b_no_rt"), "-G", "Ninja",
                 f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                 f"-DCMAKE_TOOLCHAIN_FILE={iso_sdk / 'cmake/toolchain.cmake'}",
                 f"-DIMPOSSIBLE_LLVM={t['llvm']}",
                 f"-DPython3_EXECUTABLE={sys.executable}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                timeout=60,
            )
            self.assertNotEqual(rc_no_rt, 0)
            self.assertIn("CXX requires ImpossibleCxx", o_nr + e_nr)

            rc_ok_rt, o_or, e_or = self._run_kill_tree(
                [str(t["cmake"]), "-S", str(p_rt), "-B", str(td_path / "b_ok_rt"), "-G", "Ninja",
                 f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                 f"-DCMAKE_TOOLCHAIN_FILE={iso_sdk / 'cmake/toolchain.cmake'}",
                 f"-DIMPOSSIBLE_LLVM={t['llvm']}",
                 f"-DIMPOSSIBLE_LLVM_RUNTIMES={t['runtimes']}",
                 f"-DPython3_EXECUTABLE={sys.executable}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                timeout=60,
            )
            self.assertEqual(rc_ok_rt, 0, e_or + o_or)


class CxxProofSample(unittest.TestCase):
    """D09 T01 §9: C++23 proof sample (module, 2-frame unwind, 2-thread TLS, static ctor/dtor, tier 0, negative mutants)."""

    EXPECTED_LINES = [
        "STATIC_CTOR_BEFORE_MAIN",
        "MODULE:49",
        "DTOR_BEFORE_CATCH",
        "CATCH_AFTER_DTOR",
        "TLS:t1=101,t2=202",
        "IM_MAIN_DONE",
        "STATIC_DTOR_AFTER_MAIN",
    ]

    @staticmethod
    def _assert_ddi_module_contract(obj_dir):
        mod_ddi_files = list(obj_dir.rglob("module.cppm.obj.ddi"))
        main_ddi_files = list(obj_dir.rglob("main.cpp.obj.ddi"))
        if not mod_ddi_files or not main_ddi_files:
            raise AssertionError(f"missing P1689 .ddi files under {obj_dir}: mod={mod_ddi_files} main={main_ddi_files}")
        mod_data = json.loads(mod_ddi_files[0].read_text(encoding="utf-8"))
        main_data = json.loads(main_ddi_files[0].read_text(encoding="utf-8"))
        provides = [p.get("logical-name") for r in mod_data.get("rules", []) for p in r.get("provides", [])]
        requires = [q.get("logical-name") for r in main_data.get("rules", []) for q in r.get("requires", [])]
        if "impossible.sample" not in provides:
            raise AssertionError(f"module.cppm does not provide impossible.sample: {mod_data}")
        if "impossible.sample" not in requires:
            raise AssertionError(f"main.cpp does not require impossible.sample: {main_data}")

    @staticmethod
    def _assert_tier0_and_no_ms_crt(exe_path):
        import check_imports
        rc, out_s, err_s = CxxProgramBuild._run_kill_tree(
            [sys.executable, str(ROOT / "tools/check_imports.py"), str(exe_path), "--tier", "0"],
            timeout=30,
        )
        if rc != 0:
            raise AssertionError(f"check_imports --tier 0 failed on {exe_path}: {err_s}{out_s}")
        imports = list(check_imports.Image(exe_path.read_bytes()).imports())
        dlls = sorted({dll.lower() for dll, _ in imports})
        bad_prefixes = ("vcruntime", "msvcp", "ucrtbase", "msvcrt", "api-ms-win-crt")
        bad = [d for d in dlls if d.startswith(bad_prefixes)]
        if bad:
            raise AssertionError(f"{exe_path} imports Microsoft runtime DLLs: {bad}")

    def test_sdk_built_hello_cxx_artifact_imports_modules_and_windows_run(self):
        # Must NOT require bootstrapped build tools in IMPOSSIBLE_TOOLS so tools/prove.py .
        # on a fresh Windows account always verifies and executes the WSL-built artifact.
        import bootstrap as boot
        sdk_build = Path(os.environ.get("IMPOSSIBLE_BUILD", ROOT / "build" / boot.host()))
        sdk_exe = sdk_build / "hello-cxx.exe"
        self.assertTrue(sdk_exe.is_file(), f"expected {sdk_exe} from SDK build")
        self._assert_ddi_module_contract(sdk_build / "CMakeFiles/hello-cxx.dir")
        self._assert_tier0_and_no_ms_crt(sdk_exe)
        if CxxProgramBuild._can_run_windows_pe():
            os.chmod(sdk_exe, 0o755)
            rc, out_s, err_s = CxxProgramBuild._run_kill_tree([str(sdk_exe)], timeout=30)
            self.assertEqual(rc, 0, f"SDK hello-cxx.exe failed (rc={rc}): {err_s}{out_s}")
            self.assertEqual(out_s.splitlines(), self.EXPECTED_LINES)

    def test_external_app_out_of_tree_module_scanner_pin_and_negative_checkpoints(self):
        import shutil
        t = CxxProgramBuild._tools()
        for k in ("cmake", "ninja"):
            if not t[k].is_file():
                self.skipTest(f"needs bootstrapped {k}")
        if not t["llvm"].is_dir() or not t["runtimes"].is_dir():
            self.skipTest("needs bootstrapped llvm-mingw and llvm-runtimes")

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            # 1) Build samples/cxx/ like an external app with nested out-of-tree modules
            #    (../shared/module.cppm and ../shared/detail/helper.cppm) via tools/app_build.py.
            shared_dir = td_path / "shared"
            detail_dir = shared_dir / "detail"
            detail_dir.mkdir(parents=True)
            shutil.copy2(ROOT / "samples/cxx/module.cppm", shared_dir / "module.cppm")
            (detail_dir / "helper.cppm").write_text(
                "export module impossible.sample.detail;\nexport int sample_detail_zero() { return 0; }\n",
                encoding="utf-8",
                newline="\n",
            )
            app_dir = td_path / "cxx_sample_app"
            app_dir.mkdir()
            shutil.copy2(ROOT / "samples/cxx/main.cpp", app_dir / "main.cpp")
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(HelloCxxApp LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(hello-cxx CONSOLE CXX TIER 0 SOURCES main.cpp ../shared/module.cppm ../shared/detail/helper.cppm)\n",
                encoding="utf-8",
                newline="\n",
            )
            app_out = td_path / "app_out"
            rc, o, e = CxxProgramBuild._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(app_dir), "--any-sdk", "--no-test", "--out", str(app_out)],
                timeout=300,
            )
            self.assertEqual(rc, 0, e + o)
            app_exe = app_out / "hello-cxx.exe"
            self.assertTrue(app_exe.is_file())
            self._assert_ddi_module_contract(app_out / "CMakeFiles/hello-cxx.dir")
            self._assert_tier0_and_no_ms_crt(app_exe)
            rules_text = (app_out / "CMakeFiles/rules.ninja").read_text(encoding="utf-8")
            self.assertIn(f"clang-scan-deps{t['exe']}", rules_text)
            self.assertNotIn("x86_64-w64-mingw32-clang-scan-deps", rules_text)
            if CxxProgramBuild._can_run_windows_pe():
                os.chmod(app_exe, 0o755)
                rc_r, out_r, err_r = CxxProgramBuild._run_kill_tree([str(app_exe)], timeout=30)
                self.assertEqual(rc_r, 0, f"app hello-cxx.exe failed (rc={rc_r}): {err_r}{out_r}")
                self.assertEqual(out_r.splitlines(), self.EXPECTED_LINES)

            # 2) Scanner override refusal: overriding CMAKE_CXX_COMPILER_CLANG_SCAN_DEPS is refused.
            rc_so, o_so, e_so = CxxProgramBuild._run_kill_tree(
                [str(t["cmake"]), "-S", str(app_dir), "-B", str(td_path / "b_scan_override"), "-G", "Ninja",
                 f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                 f"-DCMAKE_TOOLCHAIN_FILE={ROOT / 'cmake/toolchain.cmake'}",
                 f"-DIMPOSSIBLE_SDK_DIR={ROOT.resolve().as_posix()}",
                 f"-DIMPOSSIBLE_LLVM={t['llvm']}",
                 f"-DIMPOSSIBLE_LLVM_RUNTIMES={t['runtimes']}",
                 f"-DPython3_EXECUTABLE={sys.executable}",
                 f"-DCMAKE_CXX_COMPILER_CLANG_SCAN_DEPS={t['llvm'] / 'bin' / ('x86_64-w64-mingw32-clang-scan-deps' + t['exe'])}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                timeout=60,
            )
            self.assertNotEqual(rc_so, 0, "overriding CMAKE_CXX_COMPILER_CLANG_SCAN_DEPS must be refused")
            self.assertIn("shipping targets require the pinned llvm-mingw compiler", o_so + e_so)

            # 3) Negative checkpoint 1: narrow single-token catch mutation (runtime_error -> logic_error)
            #    so the thrown std::runtime_error escapes uncaught after printing pre-throw markers.
            mut_catch_dir = td_path / "mut_nocatch"
            mut_catch_dir.mkdir()
            shutil.copy2(ROOT / "samples/cxx/module.cppm", mut_catch_dir / "module.cppm")
            orig_src = (ROOT / "samples/cxx/main.cpp").read_text(encoding="utf-8")
            target_catch = "catch (const std::runtime_error &e)"
            self.assertIn(target_catch, orig_src)
            (mut_catch_dir / "main.cpp").write_text(
                orig_src.replace(target_catch, "catch (const std::logic_error &e)", 1),
                encoding="utf-8",
                newline="\n",
            )
            (mut_catch_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(MutNoCatch LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(mut-nocatch CONSOLE CXX TIER 0 SOURCES main.cpp module.cppm)\n",
                encoding="utf-8",
                newline="\n",
            )
            mut_catch_out = td_path / "mut_nocatch_out"
            rc_mc, o_mc, e_mc = CxxProgramBuild._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(mut_catch_dir), "--any-sdk", "--no-test", "--out", str(mut_catch_out)],
                timeout=300,
            )
            self.assertEqual(rc_mc, 0, e_mc + o_mc)
            if CxxProgramBuild._can_run_windows_pe():
                mut_exe = mut_catch_out / "mut-nocatch.exe"
                os.chmod(mut_exe, 0o755)
                rc_mr, out_mr, _err_mr = CxxProgramBuild._run_kill_tree([str(mut_exe)], timeout=90)
                self.assertNotEqual(rc_mr, 0, "uncaught exception mutant must exit non-zero")
                lines_mr = out_mr.splitlines()
                self.assertIn("STATIC_CTOR_BEFORE_MAIN", lines_mr)
                self.assertIn("MODULE:49", lines_mr)
                self.assertNotIn("CATCH_AFTER_DTOR", lines_mr)

            # 4) Negative checkpoint 2: drop -femulated-tls from parts/cxx/runtime_sources.json in a
            #    disposable SDK copy -> verify -femulated-tls absent from sample compile command and build fails on TLS.
            mut_sdk = td_path / "mut_sdk"
            skip = shutil.ignore_patterns("__pycache__", "node_modules", "build")
            for folder in ("cmake", "abi", "include", "src", "ui", "parts", "tools"):
                shutil.copytree(ROOT / folder, mut_sdk / folder, ignore=skip)
            shutil.copy2(ROOT / "toolchain.json", mut_sdk / "toolchain.json")
            shutil.copy2(ROOT / "parts.json", mut_sdk / "parts.json")
            rt_path = mut_sdk / "parts/cxx/runtime_sources.json"
            rt_data = json.loads(rt_path.read_text(encoding="utf-8"))
            self.assertIn("-femulated-tls", rt_data["public_cxx_flags"])
            rt_data["public_cxx_flags"] = [f for f in rt_data["public_cxx_flags"] if f != "-femulated-tls"]
            rt_path.write_text(json.dumps(rt_data, indent=2) + "\n", encoding="utf-8", newline="\n")

            mut_tls_out = td_path / "mut_tls_out"
            rc_tc, o_tc, e_tc = CxxProgramBuild._run_kill_tree(
                [str(t["cmake"]), "-S", str(app_dir), "-B", str(mut_tls_out), "-G", "Ninja",
                 f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                 f"-DCMAKE_TOOLCHAIN_FILE={mut_sdk / 'cmake/toolchain.cmake'}",
                 f"-DIMPOSSIBLE_SDK_DIR={mut_sdk.as_posix()}",
                 f"-DIMPOSSIBLE_LLVM={t['llvm']}",
                 f"-DIMPOSSIBLE_LLVM_RUNTIMES={t['runtimes']}",
                 f"-DPython3_EXECUTABLE={sys.executable}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                timeout=120,
            )
            self.assertEqual(rc_tc, 0, e_tc + o_tc)
            ninja_tls = (mut_tls_out / "build.ninja").read_text(encoding="utf-8")
            main_idx = ninja_tls.find("CMakeFiles/hello-cxx.dir/main.cpp.obj:")
            self.assertNotEqual(main_idx, -1)
            main_bindings = []
            for ln in ninja_tls[main_idx:].splitlines()[1:]:
                if not ln.startswith("  "):
                    break
                main_bindings.append(ln)
            self.assertNotIn("-femulated-tls", "\n".join(main_bindings))

            rc_tb, o_tb, e_tb = CxxProgramBuild._run_kill_tree(
                [str(t["cmake"]), "--build", str(mut_tls_out), "--target", "hello-cxx"],
                timeout=300,
            )
            self.assertNotEqual(rc_tb, 0, "dropping -femulated-tls must fail the sample build")
            combined_tb = o_tb + e_tb
            self.assertTrue(
                ("_tls_index" in combined_tb) or ("uses thread-local storage" in combined_tb),
                f"expected TLS-specific failure when -femulated-tls is dropped, got:\n{combined_tb}",
            )


if __name__ == "__main__":
    unittest.main()
