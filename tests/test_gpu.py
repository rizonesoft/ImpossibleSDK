"""Tests for the gpu part, its run-time loading (D09 T03 §5), and its devices, resources and draw calls (D09 T03 §6)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("IMPOSSIBLE_BUILD", ROOT / "build" / ("windows" if os.name == "nt" else "linux")))
sys.path.insert(0, str(ROOT / "tools"))
import build as sdk_build
import check_imports
import check_parts


def _pe_imports(exe):
    by_dll = {}
    for dll, sym in check_imports.Image(Path(exe).read_bytes()).imports():
        by_dll.setdefault(dll.lower(), set()).add(sym)
    return by_dll


def _can_run_windows_exe():
    if os.name == "nt":
        return True
    return shutil.which("wslpath") is not None


class GpuPartManifest(unittest.TestCase):
    def test_gpu_part_manifest_and_invalid_tier_refusal(self):
        _, parts = check_parts.load_manifest(ROOT / "parts.json")
        self.assertIn("gpu", parts)
        self.assertEqual(parts["gpu"]["tier"], 6)
        self.assertTrue(parts["gpu"]["portable"])
        self.assertEqual(parts["gpu"]["folder_rel"], "parts/gpu")

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            shutil.copytree(ROOT / "abi", troot / "abi")
            shutil.copytree(ROOT / "parts" / "gpu", troot / "parts" / "gpu")
            base_doc = {
                "parts": [
                    {
                        "name": "gpu",
                        "folder": "parts/gpu",
                        "depends": ["base"],
                        "tier": 6,
                        "sources": ["parts/gpu/gpu.c"],
                    }
                ]
            }
            mpath = troot / "parts.json"
            mpath.write_text(json.dumps(base_doc), encoding="utf-8")
            _, loaded = check_parts.load_manifest(mpath)
            self.assertEqual(loaded["gpu"]["tier"], 6)

            # Omitting 'tier' is valid.
            omit_doc = json.loads(json.dumps(base_doc))
            omit_doc["parts"][0].pop("tier")
            mpath.write_text(json.dumps(omit_doc), encoding="utf-8")
            _, loaded_omit = check_parts.load_manifest(mpath)
            self.assertIsNone(loaded_omit["gpu"]["tier"])

            for bad_tier in (None, -1, True, "6", 99):
                bad_doc = json.loads(json.dumps(base_doc))
                bad_doc["parts"][0]["tier"] = bad_tier
                mpath.write_text(json.dumps(bad_doc), encoding="utf-8")
                with self.assertRaises(check_parts.PartsError):
                    check_parts.load_manifest(mpath)

            # Missing abi/tiers.json must also be refused when a part declares a tier.
            shutil.rmtree(troot / "abi")
            bad_doc = json.loads(json.dumps(base_doc))
            bad_doc["parts"][0]["tier"] = 99
            mpath.write_text(json.dumps(bad_doc), encoding="utf-8")
            with self.assertRaisesRegex(check_parts.PartsError, "missing"):
                check_parts.load_manifest(mpath)


class Drawing(unittest.TestCase):
    """tests/fixtures/gpu_draw_test.c holds every pixel against numbers that it works out. It fails on another device than it is told."""

    def draws(self, device):
        exe = BUILD / "test" / "gpu-draw-test.exe"
        self.assertTrue(exe.is_file(), f"missing {exe}")
        if not _can_run_windows_exe():
            self.skipTest("cannot execute Windows PE on this host")
        import private_desktop
        run = private_desktop.run([str(exe), device, "window"], capture_output=True, text=True, timeout=300)
        if run.returncode == 3:
            self.assertEqual((device, run.stdout), ("card", "no graphics card\n"))
            self.skipTest("this computer has no graphics card")
        self.assertEqual(run.returncode, 0, f"gpu-draw-test {device}:\n{run.stdout}\n{run.stderr}")
        self.assertIn(f"device: {device}\n", run.stdout)
        self.assertTrue(run.stdout.endswith("gpu-draw-test ok\n"), run.stdout)

    def test_draws_on_the_software_device(self):
        self.draws("software")

    def test_draws_on_the_graphics_card(self):
        self.draws("card")


class Sample(unittest.TestCase):
    """samples/gpu/main.c with nothing in its way, with each thing that can go wrong at its start, and with each loss (D09 T03 §9, §10).
    tests/fixtures/gpu_sample_test.c is one program with all of them. It starts the sample through its own im_main."""

    maxDiff = None  # each fault that the program names

    def drives(self, device):
        exe = BUILD / "test" / "gpu-sample-test.exe"
        self.assertTrue(exe.is_file(), f"missing {exe}")
        if not _can_run_windows_exe():
            self.skipTest("cannot execute Windows PE on this host")
        import private_desktop
        run = private_desktop.run([str(exe), device], capture_output=True, text=True, timeout=300)
        if run.returncode == 3 and device == "card":
            self.assertEqual(run.stdout, "no graphics card\n")
            self.skipTest("this computer has no graphics card")
        self.assertEqual((run.returncode, run.stdout), (0, f"device: {device}\ngpu-sample-test ok\n"), run.stderr)

    def test_the_canvas_on_the_software_device(self):
        self.drives("software")

    def test_the_canvas_on_the_graphics_card(self):
        self.drives("card")

    def test_the_sample_that_ships(self):
        exe = BUILD / "hello-gpu.exe"
        self.assertEqual(check_imports.problems(exe.read_bytes(), 6, parts=("gpu",)), [])
        imports = _pe_imports(exe)
        self.assertNotIn("d3d11.dll", imports)
        self.assertNotIn("dxgi.dll", imports)
        self.assertEqual(sorted(p.name for p in (ROOT / "samples" / "gpu").iterdir()), ["layer.hlsl", "main.c"])
        self.assertNotRegex((ROOT / "samples" / "gpu" / "main.c").read_text(encoding="utf-8"), r"DXBC|im_test_|IM_D3D|0x43425844")
        if not _can_run_windows_exe():
            self.skipTest("cannot execute Windows PE on this host")
        import private_desktop
        run = private_desktop.run([str(exe), "--one-frame"], capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(run.stdout, ("drawing with Direct3D\n", *(f"drawing on the processor: {why}\n" for why in ("no_dll", "no_export", "no_feature_level", "unsupported", "failed"))))


class HooksStayOut(unittest.TestCase):
    """The hooks of the test build are in no program that ships, and they have no way of their own to Direct3D (D09 T03 §8)."""
    SOURCES = sorted((ROOT / "src" / "gpu").glob("*.c"))

    def left(self, path, *more):
        import bootstrap
        llvm = next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")
        clang = bootstrap.home(llvm) / "bin" / ("x86_64-w64-mingw32-clang" + (".exe" if os.name == "nt" else ""))
        run = subprocess.run([str(clang), "-E", "-P", "-I", str(ROOT / "include"), *more, str(path)], capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def test_nothing_of_the_hooks_is_in_what_ships(self):
        import link_check
        self.assertEqual(json.loads((ROOT / "parts.json").read_text(encoding="utf-8"))["windows_layer_test"], ["src/gpu/test_hook.c"])
        self.assertNotIn("test_hook.c", repr(link_check.validate_sdk_windows_layer(ROOT)))
        ships = [p for p in self.SOURCES if p.name != "test_hook.c"]
        self.assertEqual({f"src/gpu/{p.name}" for p in ships}, {s for s in json.loads((ROOT / "parts.json").read_text(encoding="utf-8"))["windows_layer"] if s.startswith("src/gpu/")})
        for path in ships:
            text = self.left(path)
            for trace in ("im_test_", "IM_GPU_REMOVED", "removed_at"):
                with self.subTest(path.name, trace=trace):
                    self.assertNotIn(trace, text)
        self.assertIn("removed_at", self.left(ROOT / "src/gpu/device.c", "-DIM_GPU_TEST_HOOKS=1"))  # the same look finds them where they are

    def test_direct3d_is_called_through_the_generated_wrappers(self):
        for path in [*self.SOURCES, *(p for p in (ROOT / "src" / "gpu").glob("*.h") if p.name != "im_d3d.h")]:
            with self.subTest(path.name):
                self.assertNotIn("lpVtbl", path.read_text(encoding="utf-8"))


class GpuLoaderAndShippingConsumer(unittest.TestCase):
    def test_gpu_loader_fixture_runs_all_fault_ownership_and_reopen_cases(self):
        exe = BUILD / "test" / "gpu-loader-test.exe"
        self.assertTrue(exe.is_file(), f"missing {exe}")

        imp = _pe_imports(exe)
        self.assertNotIn("d3d11.dll", imp)
        self.assertNotIn("dxgi.dll", imp)

        chk = subprocess.run(
            [sys.executable, str(ROOT / "tools/check_imports.py"), "--tier", "6", "--allow-test-build", str(exe)],
            capture_output=True, text=True, timeout=300,
        )
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

        if not _can_run_windows_exe():
            self.skipTest("cannot execute Windows PE on this host")
        import private_desktop
        run = private_desktop.run([str(exe)], capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, f"gpu-loader-test failed ({run.returncode}):\n{run.stdout}\n{run.stderr}")
        self.assertIn("gpu-loader-test ok", run.stdout)

    def test_cpp23_shipping_consumer_hook_exclusion_and_non_gpu_control(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app_dir = root / "app"
            out_dir = root / "build"
            app_dir.mkdir()
            (app_dir / "main.cpp").write_text(
                '#include <impossible/base.h>\n'
                '#include <impossible/gpu.h>\n'
                'extern "C" const unsigned char quad_vs[], quad_ps[];\n'
                'extern "C" const unsigned int quad_vs_size, quad_ps_size;\n'
                'static bool draws(im_gpu *gpu) {\n'
                '    static const float at[] = {-1, 1, 3, 1, -1, -3};\n'
                '    static const unsigned short order[] = {0, 1, 2};\n'
                '    static const im_gpu_input inputs[] = {{"POSITION", 0, IM_GPU_FLOAT2, 0, false}};\n'
                '    im_gpu_program_info shaders = {quad_vs, quad_vs_size, quad_ps, quad_ps_size, inputs, 1, 8, 0};\n'
                '    im_gpu_texture_info size = {};\n'
                '    size.format = IM_GPU_RGBA8; size.width = size.height = 1;\n'
                '    im_gpu_draw_info draw = {};\n'
                '    unsigned pixel = 0;\n'
                '    im_gpu_canvas *canvas = nullptr;\n'
                '    bool good = im_gpu_buffer_open(gpu, IM_GPU_VERTICES, at, sizeof at, &draw.vertices) == IM_GPU_OK\n'
                '        && im_gpu_buffer_open(gpu, IM_GPU_INDICES, order, sizeof order, &draw.indices) == IM_GPU_OK\n'
                '        && im_gpu_program_open(gpu, &shaders, &draw.program) == IM_GPU_OK && im_gpu_texture_open(gpu, &size, &draw.target.texture) == IM_GPU_OK;\n'
                '    draw.index_count = 3;\n'
                '    good = good && im_gpu_draw(gpu, &draw) == IM_GPU_OK && im_gpu_texture_read(draw.target.texture, 0, 0, &pixel, 4, 4) == IM_GPU_OK\n'
                '        && pixel == 0xFF0080FFu && im_gpu_canvas_open(gpu, nullptr, &canvas) == IM_GPU_INVALID;\n'
                '    im_gpu_texture_close(draw.target.texture);\n'
                '    im_gpu_program_close(draw.program);\n'
                '    im_gpu_buffer_close(draw.vertices);\n'
                '    im_gpu_buffer_close(draw.indices);\n'
                '    return good;\n'
                '}\n'
                'int im_main(void) {\n'
                '    im_gpu *gpu = nullptr;\n'
                '    im_gpu_status st = im_gpu_open(&gpu);\n'
                '    im_print(im_gpu_status_name(st));\n'
                '    im_print(im_gpu_status_is_no_gpu(st) ? " fallback\\n" : " direct\\n");\n'
                '    if (st == IM_GPU_OK) im_print(draws(gpu) ? "drawn\\n" : "not drawn\\n");\n'
                '    im_gpu_close(gpu);\n'
                '    return (st == IM_GPU_OK || im_gpu_status_is_no_gpu(st)) ? 0 : 1;\n'
                '}\n',
                encoding="utf-8",
            )
            (app_dir / "quad.hlsl").write_text(
                "float4 quad_vs(float2 at : POSITION) : SV_Position { return float4(at, 0, 1); }\n"
                "float4 quad_ps() : SV_Target { return float4(1, 128 / 255.0, 0, 1); }\n", encoding="utf-8")
            (app_dir / "plain.c").write_text(
                '#include <impossible/base.h>\n'
                'int im_main(void) {\n'
                '    im_print("plain\\n");\n'
                '    return 0;\n'
                '}\n',
                encoding="utf-8",
            )
            (app_dir / "CMakeLists.txt").write_text(
                'cmake_minimum_required(VERSION 4.0)\n'
                'project(GpuShipTest LANGUAGES C CXX)\n'
                f'include("{ROOT.as_posix()}/cmake/ImpossibleSDK.cmake")\n'
                'impossible_add_program(gpu-cpp-ship CONSOLE CXX GPU TIER 6 SOURCES main.cpp)\n'
                'impossible_add_shader(gpu-cpp-ship SOURCE quad.hlsl PROFILE vs_5_0 SYMBOL quad_vs ENTRY quad_vs)\n'
                'impossible_add_shader(gpu-cpp-ship SOURCE quad.hlsl PROFILE ps_5_0 SYMBOL quad_ps ENTRY quad_ps)\n'
                'impossible_add_program(plain-ship CONSOLE TIER 0 SOURCES plain.c)\n',
                encoding="utf-8",
            )
            sdk_build.build(app_dir, out_dir, test=False, check_headers=False)

            ship_exe = out_dir / "gpu-cpp-ship.exe"
            self.assertTrue(ship_exe.is_file(), f"missing {ship_exe}")
            imp = _pe_imports(ship_exe)
            self.assertNotIn("d3d11.dll", imp)
            self.assertNotIn("dxgi.dll", imp)
            k32 = imp.get("kernel32.dll", set())
            self.assertIn("LoadLibraryW", k32, "gpu_win.o was not extracted into shipping binary")
            self.assertIn("GetProcAddress", k32, "gpu_win.o was not extracted into shipping binary")

            chk = subprocess.run(
                [sys.executable, str(ROOT / "tools/check_imports.py"), "--tier", "6", str(ship_exe)],
                capture_output=True, text=True, timeout=300,
            )
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

            # Non-GPU shipping control must omit ImpossibleGpu from its link inputs, while GPU target includes it.
            ninja_text = (out_dir / "build.ninja").read_text(encoding="utf-8")
            plain_block = ninja_text.split("build plain-ship.exe:", 1)[1].split("\n\n", 1)[0]
            gpu_block = ninja_text.split("build gpu-cpp-ship.exe:", 1)[1].split("\n\n", 1)[0]
            self.assertNotIn("ImpossibleGpu", plain_block)
            self.assertIn("libImpossibleGpu.a", gpu_block)
            self.assertNotIn("ImpossibleGpuTest", gpu_block)

            if _can_run_windows_exe():
                # Place corrupt decoy graphics DLLs next to the executable: System32 path loading must ignore them.
                (out_dir / "d3d11.dll").write_bytes(b"NOT_A_VALID_DLL")
                (out_dir / "dxgi.dll").write_bytes(b"NOT_A_VALID_DLL")
                try:
                    import private_desktop
                    run = private_desktop.run([str(ship_exe)], capture_output=True, text=True, timeout=300)
                    self.assertEqual(run.returncode, 0, f"gpu-cpp-ship failed with app-local decoy DLLs:\n{run.stdout}\n{run.stderr}")
                    self.assertIn("ok direct\ndrawn\n", run.stdout)  # a draw of a program that ships, with a shader of its own
                finally:
                    (out_dir / "d3d11.dll").unlink(missing_ok=True)
                    (out_dir / "dxgi.dll").unlink(missing_ok=True)

            # External shipping projects must not have access to ImpossibleGpuTest.
            ext_bad_dir = root / "ext_bad"
            ext_bad_out = root / "ext_bad_build"
            ext_bad_dir.mkdir()
            (ext_bad_dir / "main.c").write_text(
                '#include <impossible/base.h>\n'
                'void im_test_gpu_set_open_fault(int fault);\n'
                'int im_main(void) { im_test_gpu_set_open_fault(0); return 0; }\n',
                encoding="utf-8",
            )
            (ext_bad_dir / "CMakeLists.txt").write_text(
                'cmake_minimum_required(VERSION 4.0)\n'
                'project(ExtBadGpuTest LANGUAGES C)\n'
                f'include("{ROOT.as_posix()}/cmake/ImpossibleSDK.cmake")\n'
                'impossible_add_program(ext-bad CONSOLE TIER 6 SOURCES main.c)\n'
                'target_link_libraries(ext-bad PRIVATE ImpossibleGpuTest)\n',
                encoding="utf-8",
            )
            with self.assertRaises(subprocess.CalledProcessError):
                sdk_build.build(ext_bad_dir, ext_bad_out, test=False, check_headers=False)

            # Negative hook-link test on the same shipping fixture: calling the test hook must fail to link
            # and name the hook symbol as undefined.
            (app_dir / "main.cpp").write_text(
                '#include <impossible/base.h>\n'
                '#include <impossible/gpu.h>\n'
                'extern "C" void im_test_gpu_set_open_fault(int fault);\n'
                'extern "C" void im_test_gpu_remove_device(im_gpu *gpu, int when);\n'
                'int im_main(void) {\n'
                '    im_test_gpu_set_open_fault(0);\n'
                '    im_gpu *gpu = nullptr;\n'
                '    im_gpu_open(&gpu);\n'
                '    im_test_gpu_remove_device(gpu, 1);\n'
                '    im_gpu_close(gpu);\n'
                '    return 0;\n'
                '}\n',
                encoding="utf-8",
            )
            import bootstrap
            part = {p["name"]: p for p in bootstrap.components()}
            cmake_exe = str(bootstrap.home(part["cmake"]) / part["cmake"]["probe"])
            bad = subprocess.run(
                [cmake_exe, "--build", str(out_dir), "--target", "gpu-cpp-ship"],
                capture_output=True, text=True, timeout=300,
            )
            self.assertNotEqual(bad.returncode, 0, "shipping target linking test hook unexpectedly succeeded")
            self.assertIn("im_test_gpu_set_open_fault", bad.stdout + bad.stderr)
            self.assertIn("im_test_gpu_remove_device", bad.stdout + bad.stderr)


if __name__ == "__main__":
    unittest.main()
