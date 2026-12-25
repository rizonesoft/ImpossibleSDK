"""Boundary tests for generated src/gpu/im_d3d.h, vtable/signature/IID parity, and check_parts scope."""
import contextlib
import ctypes
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import app_build
import bootstrap
import check_parts
import gen_imports
import header_check
import private_desktop
import source_check
import tiers as tiers_mod
import workers


def _ui_static_libs():
    bdir = Path(os.environ.get("IMPOSSIBLE_BUILD") or (ROOT / "build" / ("windows" if os.name == "nt" else "linux")))
    return [str(bdir / "libImpossibleUI.a"), str(bdir / "libImpossibleParts.a")]


def _run_kill_tree(cmd, *, cwd=None, env=None, timeout=300, startupinfo=None):
    """Run cmd and kill its entire process tree on timeout or error."""
    if cmd and private_desktop.is_windows_exe(cmd[0]):
        return private_desktop.run(
            cmd, cwd=cwd, env=env, timeout=timeout, capture_output=True, text=True, startupinfo=startupinfo,
        )
    popen_kw = {
        "cwd": cwd,
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
    }
    if os.name == "nt":
        popen_kw["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        if startupinfo is not None:
            popen_kw["startupinfo"] = startupinfo
    else:
        parent_pid = os.getpid()
        pgid_fd = None
        pgid_fd_str = os.environ.get("IMPOSSIBLE_TREE_PGID_FD")
        if pgid_fd_str:
            try:
                cand = int(pgid_fd_str)
                if cand > 2:
                    pgid_fd = cand
            except ValueError:
                pgid_fd = None
        if pgid_fd is not None:
            popen_kw["pass_fds"] = (pgid_fd,)

        def _preexec():
            os.setsid()
            if pgid_fd is not None:
                try:
                    os.write(pgid_fd, f"{os.getpid()}\n".encode("ascii"))
                except OSError:
                    pass
                try:
                    os.close(pgid_fd)
                except OSError:
                    pass
            try:
                libc = ctypes.CDLL("libc.so.6")
                libc.prctl(1, signal.SIGKILL, 0, 0, 0)
                if os.getppid() != parent_pid:
                    os._exit(128 + signal.SIGKILL)
            except OSError:
                pass

        popen_kw["preexec_fn"] = _preexec

    proc = subprocess.Popen(cmd, **popen_kw)
    try:
        out, err = proc.communicate(timeout=timeout)
        return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    except BaseException:
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    timeout=300,
                )
            else:
                os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            proc.wait(timeout=10)
        except Exception:
            pass
        raise


def _pinned_llvm():
    part = next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")
    return bootstrap.home(part)


def _pinned_cc():
    llvm = _pinned_llvm()
    return llvm / ("bin/x86_64-w64-mingw32-clang.exe" if os.name == "nt" else "bin/x86_64-w64-mingw32-clang")


def _clang_builtin_include_dir():
    res = _run_kill_tree([str(_pinned_cc()), "-print-resource-dir"], timeout=300)
    if res.returncode != 0:
        raise AssertionError(f"clang -print-resource-dir failed: {res.stderr}{res.stdout}")
    return Path(res.stdout.strip()) / "include"


class Planted(unittest.TestCase):
    """What somebody could do to a boundary of the SDK, one case for each rule (D09 T02 §14). All of them go through all the
    rules, and what is held is who refuses what: a rule that is off leaves its case out, and one that takes another's case adds to it."""
    CASES = ROOT / "tests/fixtures/boundary"

    def test_programs_libraries_and_parts(self):
        part = {p["name"]: p for p in bootstrap.components()}
        cmake, ninja = (str(bootstrap.home(part[name]) / part[name]["probe"]) for name in ("cmake", "ninja"))
        ar = str(_pinned_llvm() / ("bin/llvm-ar.exe" if os.name == "nt" else "bin/llvm-ar"))
        plain = {k: v for k, v in os.environ.items() if k not in ("CC", "CXX", "CFLAGS", "CXXFLAGS", "LDFLAGS", "CMAKE_TOOLCHAIN_FILE")}
        with tempfile.TemporaryDirectory(prefix="im_planted_") as tmp:
            sdk, out = Path(tmp, "sdk"), Path(tmp, "out")
            for name in ("abi", "cmake", "include", "src", "ui", "parts", "tools", "fonts", "licenses"):
                shutil.copytree(ROOT / name, sdk / name, ignore=shutil.ignore_patterns("__pycache__", "node_modules", "build"))
            shutil.copy2(ROOT / "toolchain.json", sdk / "toolchain.json")
            (sdk / "parts/planted").mkdir()
            shutil.copy2(self.CASES / "planted_part.c", sdk / "parts/planted/planted.c")
            shutil.copy2(self.CASES / "gpu_part.c", sdk / "parts/gpu/planted.c")
            parts = json.loads((ROOT / "parts.json").read_text(encoding="utf-8"))
            parts["parts"].append({"name": "planted", "folder": "parts/planted", "depends": [], "sources": ["parts/planted/planted.c"]})
            gpu = next(one for one in parts["parts"] if one["name"] == "gpu")
            gpu["optional"] = [*gpu.get("optional", []), "parts/gpu/planted.c"]
            (sdk / "parts.json").write_text(json.dumps(parts), encoding="utf-8")
            out.mkdir()
            app_build._prepare_cmake_file_api(out)
            done = _run_kill_tree([cmake, "-S", str(self.CASES), "-B", str(out), "-G", "Ninja", f"-DCMAKE_MAKE_PROGRAM={ninja}", f"-DCMAKE_TOOLCHAIN_FILE={sdk / 'cmake/toolchain.cmake'}",
                                   f"-DIMPOSSIBLE_LLVM={_pinned_llvm()}", f"-DIMPOSSIBLE_SDK_DIR={sdk}", f"-DPython3_EXECUTABLE={sys.executable}", "-DCMAKE_BUILD_TYPE=Release"], env=plain, timeout=300)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            made = Path(tmp, "vendor.obj")
            for command in ([str(_pinned_cc()), "-c", str(self.CASES / "vendor.c"), "-o", str(made)], [ar, "qc", str(out / "vendor.lib"), str(made)]):
                done = _run_kill_tree(command, timeout=300)
                self.assertEqual(done.returncode, 0, done.stderr)

            def build(of="tools/link_check.py", old=None, new=None):
                """Who refuses what, and the programs that are accepted, with one rule of the copy changed."""
                whole = (sdk / of).read_text(encoding="utf-8")
                if old:
                    self.assertEqual(whole.count(old), 1, old)
                    (sdk / of).write_text(whole.replace(old, new), encoding="utf-8")
                for made in out.glob("*.exe"):
                    made.unlink()
                done = _run_kill_tree([cmake, "--build", str(out), "--", "-k", "0", "-j", str(workers.count())], env=plain, timeout=600)
                said = (done.stdout + done.stderr).replace("\\", "/")
                refused = {rule: sorted(set(re.findall(pattern, said))) for rule, pattern in (
                    ("not built here", r"([\w.]+): link input is not recorded in objects\.json"),
                    ("undefined symbol", r"ld\.lld: error: undefined symbol: (\S+)"),
                    ("private name", r"([\w.]+)\.obj: private symbol im\$GetLastError is only allowed in the Windows layer"),
                    ("portable part", r"portable part '(\w+)' uses the private symbol im\$GetLastError in parts/\1/planted\.c"),
                    ("tier", r"(\w+)\.exe: part 'gpu' requires tier 6, which is above tier 5"))}
                (sdk / of).write_text(whole, encoding="utf-8")
                if "tier" in refused and refused["tier"]:  # it says what to write
                    self.assertIn("gpu_desktop.exe: write TIER 6 for gpu_desktop in its CMakeLists.txt, or take out what needs it", said)
                failed = re.findall(r"^FAILED: .*?(\w+)\.exe", said, re.M)
                return {rule: names for rule, names in refused.items() if names}, sorted(path.stem for path in out.glob("*.exe") if path.stem not in failed), said

            all_of_them = {"not built here": ["vendor.lib"], "undefined symbol": ["CreateFileW", "GetProcAddress"], "private name": ["names_a_private_one.c"], "portable part": ["gpu", "planted"], "tier": ["gpu_desktop"]}
            refused, built, said = build()
            self.assertEqual((refused, built), (all_of_them, ["gpu_ok", "no_fault", "only_a_type"]), said)
            app = Path(tmp, "app")
            app.mkdir()
            for name, tier, says in (("gpu_ok", 6, None), ("gpu_desktop", 5, "gpu_desktop.exe: measured tier 6 is above declared tier 5(?s:.*)part 'gpu' requires tier 6, which is above tier 5.*write \"tier\": 6 for it in app\\.json")):
                (app / "app.json").write_text(json.dumps({"name": "Planted", "label": "Planted", "version": "0.1.0", "opens": [], "needs": [],
                                                          "programs": [{"name": "Planted", "entry": f"{name}.exe", "tier": tier}]}), encoding="utf-8")
                with self.subTest(package=name):
                    if says:
                        self.assertRaisesRegex(SystemExit, says, app_build.verify_app_manifest, app, out, sdk=sdk)
                        whole = (sdk / "parts.json").read_text(encoding="utf-8")
                        (sdk / "parts.json").write_text(whole.replace('"tier": 6', '"tier": 5'), encoding="utf-8")
                    app_build.verify_app_manifest(app, out, sdk=sdk)  # the same program: with the tier of the part out of the way nothing else refuses it
                    if says:
                        (sdk / "parts.json").write_text(whole, encoding="utf-8")
            # Without its rule each case gets through, and the others do not.
            for rules, cases, *change in (
                    (["not built here"], ["vendor"], "tools/link_check.py", """    if real_rel is None or real_rel not in by_real:
        raise LinkCheckError(f"{file_arg}: link input is not recorded in objects.json")
    rec = by_real[real_rel]
    slot_dir""", """    rec = by_real.get(real_rel) or {"path": real_rel, "source": "", "sha256": _sha256_file(abs_path)}
    slot_dir"""),
                    (["undefined symbol"], ["looks_up_a_function", "opens_a_file"], "tools/link_check.py", "        res = _run_with_optional_rsp(cmd[0], staged_argv, stage_dir)\n",
                     "        res = _run_with_optional_rsp(cmd[0], [*staged_argv, '-Wl,-Xlink=-force:unresolved'], stage_dir)\n"),
                    (["private name"], ["names_a_private_one"], "tools/link_check.py", '    raise LinkCheckError(f"{where}: private symbol {sym} is only allowed', '    str(f"{where}: private symbol {sym} is only allowed'),
                    (["portable part"], ["gpu_part", "part"], "tools/link_check.py", "    if part:\n        raise LinkCheckError(f\"{where}: portable", "    if part:\n        return str(f\"{where}: portable"),
                    (["tier"], ["gpu_desktop"], "parts.json", '"tier": 6', '"tier": 0')):
                with self.subTest(off=rules):
                    refused, built, said = build(*change)
                    self.assertEqual((refused, built), ({rule: names for rule, names in all_of_them.items() if rule not in rules}, sorted(["gpu_ok", "no_fault", "only_a_type", *cases])), said)

    def test_sources(self):
        """The one that takes a type builds and links, as the test above shows. Only the source tells, and without that rule nothing does."""
        faults, _ = source_check.check([self.CASES, ROOT / "include"])
        self.assertEqual(faults, [f"{(self.CASES / 'only_a_type.c').as_posix()}:2: <windows.h> is a header of Windows, and only the Windows layer of the SDK may name one"])
        with mock.patch.object(source_check, "other_headers", return_value=source_check.other_headers() | {"windows.h"}):
            self.assertEqual(source_check.check([self.CASES, ROOT / "include"], headers={"none"})[0], [])  # the rule is off, the case is the same

    def test_headers(self):
        """The planted ones stand in both places that programs see, and each accepted table is held in the same run. Without a rule its own cases pass."""
        rules = {"none": contextlib.nullcontext(), "names of Windows": mock.patch.object(header_check, "_mingw_windows_type_names", return_value=frozenset()),
                 "markers": mock.patch.object(header_check, "_find_unmarked_void_ptr", return_value=None)}
        said = {off: {} for off in rules}
        with tempfile.TemporaryDirectory(prefix="im_planted_") as tmp:
            root = Path(tmp).resolve()
            for name in ("include", "ui", "parts"):
                shutil.copytree(ROOT / name, root / name)
            places = [root / name for name in ("include", "ui", "parts/png", "parts/image", "parts/inflate", "parts/deflate", "parts/checksum")]
            planted = [(root / "include/impossible/handle_in_a_field.h", "handle_in_a_field.h"), (root / "ui/interface_in_a_callback.h", "interface_in_a_callback.h"),
                       (root / "include/impossible/unmarked_pointer.h", "unmarked_pointer.h"), (root / "parts/png/unmarked_pointer.h", "unmarked_pointer.h")]
            for path, name in planted:
                shutil.copy2(self.CASES / name, path)
            for path in [path for path, _ in planted] + [root / "include/impossible/base.h", root / "ui/host.h", root / "parts/png/png.h"]:
                whole = path.read_text(encoding="utf-8")
                for fault, fixed in (("struct HWND__ *native", "struct im_native *native"), ("struct IUnknown *made", "struct im_made *made"), ("    void *native", "    IM_CONTEXT void *native")):
                    if path in dict(planted) and fault in whole:  # with that one word right, nothing else is the matter
                        path.write_text(whole.replace(fault, fixed), encoding="utf-8")
                        self.assertGreater(header_check.check_one_header(path, root, places), 0)
                        path.write_text(whole, encoding="utf-8")
                for off, change in rules.items():
                    try:
                        with change:
                            header_check.check_one_header(path, root, places)
                        said[off][path.relative_to(root).as_posix()] = "passes"
                    except header_check.HeaderCheckError as error:
                        said[off][path.relative_to(root).as_posix()] = str(error)
        unmarked = "declaration 'native' exposes unmarked 'void *' in 'void *' (mark with IM_MEMORY or IM_CONTEXT)"
        whole = {
            "include/impossible/handle_in_a_field.h": "include/impossible/handle_in_a_field.h:6: exported header must not declare Windows/COM type 'HWND__'",
            "ui/interface_in_a_callback.h": "ui/interface_in_a_callback.h:5: exported header must not declare Windows/COM type 'IUnknown'",
            "include/impossible/unmarked_pointer.h": f"include/impossible/unmarked_pointer.h:7: {unmarked}",
            "parts/png/unmarked_pointer.h": f"parts/png/unmarked_pointer.h:7: {unmarked}",
            "include/impossible/base.h": "passes", "ui/host.h": "passes", "parts/png/png.h": "passes"}
        self.assertEqual(said, {"none": whole, "names of Windows": {name: "passes" if "Windows/COM" in fault else fault for name, fault in whole.items()},
                                "markers": {name: "passes" if "unmarked" in fault else fault for name, fault in whole.items()}})
        given = {path.relative_to(ROOT).as_posix() for path, _, _ in check_parts.exported_headers(ROOT)}
        self.assertLessEqual({"include/impossible/base.h", "ui/host.h", "parts/png/png.h"}, given)  # the build looks at them too

    def test_headers_of_the_part_for_cxx(self):
        """Those of libc++ follow the standard, so no marker is asked of them. The source check reads them like any other file."""
        here = {path.relative_to(ROOT).as_posix() for path in (ROOT / "parts/cxx").rglob("*") if path.is_file() and (path.suffix == ".h" or path.parent.name == "include")}
        held = {path.relative_to(ROOT).as_posix() for path, _, owner in check_parts.exported_headers(ROOT) if owner == "cxx"}
        self.assertEqual(held, {"parts/cxx/threading_abi.h", "parts/cxx/unwind_abi.h", "parts/cxx/libc/im_libc.h"})
        self.assertEqual({path for path in here - held if not path.startswith("parts/cxx/include/")}, set())
        with tempfile.TemporaryDirectory(prefix="im_planted_") as tmp:
            copy = Path(tmp, "cxx")
            shutil.copytree(ROOT / "parts/cxx", copy)
            with mock.patch.object(source_check, "_lines", wraps=source_check._lines) as read:
                self.assertEqual(source_check.check([copy, ROOT / "include"], absent=source_check.ELSEWHERE)[0], [])
            self.assertEqual(here - {f"parts/cxx/{Path(call.args[0]).relative_to(copy).as_posix()}" for call in read.call_args_list if Path(call.args[0]).is_relative_to(copy)}, set())  # as they are, before anything is planted
            for name in sorted(here):
                path = copy / Path(name).relative_to("parts/cxx")
                whole = path.read_bytes()
                path.write_bytes(b"#include <windows.h>\n" + whole)
                with self.subTest(name):
                    faults, _ = source_check.check([copy, ROOT / "include"], absent=source_check.ELSEWHERE)
                    self.assertEqual(faults, [f"{path.as_posix()}:1: <windows.h> is a header of Windows, and only the Windows layer of the SDK may name one"])
                path.write_bytes(whole)


class WindowsHostProbe(unittest.TestCase):
    def test_slow_interop_startup_retries_only_the_probe(self):
        timeout = subprocess.TimeoutExpired("cmd.exe", 10)
        with mock.patch.object(
            private_desktop, "run", side_effect=[timeout, subprocess.CompletedProcess([], 0)]
        ) as probe:
            self.assertTrue(_probe_windows_interop("cmd.exe"))
            self.assertEqual(probe.call_count, 2)
        with mock.patch.object(
            private_desktop, "run", side_effect=timeout
        ) as probe:
            with self.assertRaises(subprocess.TimeoutExpired):
                _probe_windows_interop("cmd.exe")
            self.assertEqual(probe.call_count, 2)


def _windows_host_available():
    if os.name == "nt":
        return True
    command = shutil.which("cmd.exe")
    return bool(command) and _probe_windows_interop(command)


def _probe_windows_interop(command):
    # A busy WSL bridge can time out before the first Windows process starts.
    # Retry that launch once. A second timeout must fail, never skip the test.
    args = [command, "/d", "/c", "exit", "0"]
    try:
        result = private_desktop.run(args, timeout=10)
    except subprocess.TimeoutExpired:
        result = private_desktop.run(args, timeout=60)
    return result.returncode == 0


# Explicit canonical type map aligning IM_ types in src/gpu/im_d3d.h with Win32/D3D11/DXGI types in pinned headers.
_TYPE_EQUIV = {
    "IM_D3D_HRESULT": "HRESULT",
    "IM_D3D_BOOL": "BOOL",
    "WINBOOL": "BOOL",
    "IM_D3D_GUID": "GUID",
    "REFIID": "const GUID *",
    "IM_D3D_RECT": "RECT",
    "D3D11_RECT": "RECT",
    "IM_D3D_HWND": "HWND",
    "IM_D3D_HMODULE": "HMODULE",
    "uint32_t": "UINT",
    "uint8_t": "UINT8",
    "ULONG": "UINT",
    "DWORD": "UINT",
    "int32_t": "INT",
    "float": "FLOAT",
    "size_t": "SIZE_T",
    "D3D_DRIVER_TYPE": "UINT",
    "D3D_FEATURE_LEVEL": "UINT",
    "D3D11_MAP": "UINT",
    "DXGI_FORMAT": "UINT",
    "D3D11_PRIMITIVE_TOPOLOGY": "UINT",
    "LPCSTR": "const char *",
}


def _canonicalize_param_type(raw_param):
    """Strip parameter name and normalize whitespace/equivalents into a canonical C type signature."""
    s = re.sub(r"/\*.*?\*/", " ", raw_param)
    s = re.sub(r"\s+", " ", s).strip()
    if s in ("void", ""):
        return "void"
    # Handle array parameters like `const FLOAT BlendFactor[4]` -> `const FLOAT [4]`
    arr_suffix = ""
    m_arr = re.search(r"(\[\s*\d+\s*\])$", s)
    if m_arr:
        arr_suffix = re.sub(r"\s+", "", m_arr.group(1))
        s = s[:m_arr.start()].strip()
    # Strip trailing identifier name (after last space or *)
    s = re.sub(r"([*\s])[A-Za-z_][A-Za-z0-9_]*$", r"\1", s).strip()
    # Normalize IM_ interface/struct prefixes
    s = re.sub(r"\bIM_(ID3D11[A-Za-z0-9_]*|IDXGI[A-Za-z0-9_]*|IUnknown|D3D11_[A-Za-z0-9_]*|DXGI_[A-Za-z0-9_]*)\b", r"\1", s)
    # Apply explicit scalar/typedef equivalences
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\*|\S", s)
    mapped = [_TYPE_EQUIV.get(tok, tok) for tok in tokens]
    out = " ".join(mapped)
    # Collapse `const T *` spacing cleanly
    out = re.sub(r"\s*\*\s*", " *", out)
    out = re.sub(r"\s+", " ", out).strip()
    return f"{out}{arr_suffix}"


def _parse_signature_pair(ret_str, params_str):
    ret = _canonicalize_param_type(ret_str + " _r") if ret_str.strip() != "void" else "void"
    params = [_canonicalize_param_type(p) for p in params_str.split(",") if p.strip()]
    return (ret, tuple(params))


def _extract_im_d3d_signatures(im_d3d_text):
    """Extract {(iface, method): (ret, params)} and {resolved_name: (ret, params)} from im_d3d.h."""
    methods = {}
    for m_vt in re.finditer(r"struct\s+IM_([A-Za-z0-9_]+)Vtbl\s*\{(.*?)\};", im_d3d_text, re.S):
        iface = m_vt.group(1)
        for line in m_vt.group(2).splitlines():
            mm = re.search(r"^\s*(.+?)\s*\(\s*IM_D3D_CALL\s*\*\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*\(([^)]*)\)\s*;", line)
            if mm:
                methods[(iface, mm.group(2))] = _parse_signature_pair(mm.group(1), mm.group(3))
    resolved = {}
    for mr in re.finditer(
        r"typedef\s+([^\n;]+?)\s*\(\s*IM_D3D_CALL\s*\*\s*PFN_im_([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*\(([^)]*)\)\s*;",
        im_d3d_text, re.S,
    ):
        resolved[mr.group(2)] = _parse_signature_pair(mr.group(1), mr.group(3))
    return methods, resolved


def _extract_pinned_header_signatures(inc_dir):
    """Extract real COM vtable method signatures and D3D11CreateDevice/CreateDXGIFactory1 from pinned llvm-mingw headers."""
    all_hdr = "\n".join(
        (inc_dir / h).read_text(encoding="utf-8", errors="ignore")
        for h in ("d3d11.h", "dxgi.h", "dxgi1_2.h")
    )
    methods = {}
    for m_vt in re.finditer(r"typedef\s+struct\s+([A-Za-z0-9_]+)Vtbl\s*\{(.*?)\}\s*\1Vtbl;", all_hdr, re.S):
        iface = m_vt.group(1)
        for decl in m_vt.group(2).split(";"):
            if "STDMETHODCALLTYPE" not in decl:
                continue
            flat = re.sub(r"/\*.*?\*/", " ", decl)
            flat = re.sub(r"\bBEGIN_INTERFACE\b|\bEND_INTERFACE\b", " ", flat)
            flat = re.sub(r"\s+", " ", flat).strip()
            mm = re.search(r"^(.+?)\s*\(\s*STDMETHODCALLTYPE\s*\*\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*\(([^)]*)\)$", flat)
            if mm:
                methods[(iface, mm.group(2))] = _parse_signature_pair(mm.group(1), mm.group(3))
    resolved = {}
    for fn in ("D3D11CreateDevice", "CreateDXGIFactory1"):
        m_fn = re.search(
            rf"\b(HRESULT)\s+(?:WINAPI|STDMETHODCALLTYPE|__stdcall)\s+{fn}\s*\(([^)]*)\)\s*;",
            all_hdr, re.S,
        )
        if m_fn:
            resolved[fn] = _parse_signature_pair(m_fn.group(1), m_fn.group(2))
    return methods, resolved


def _layout_checks(im_d3d_text):
    """An assertion for the size and each field of every struct, and for every constant, that im_d3d.h declares."""
    def of_windows(name):
        return re.sub(r"^(?:IM_D3D_(?=GUID$|RECT$|S_OK$|E_)|IM_)", "", name)
    checks, structs = [], re.findall(r"typedef struct (IM_\w+) \{\n(.*?)\n\} \1;", im_d3d_text, re.S)
    for name, body in structs:
        checks.append(f'_Static_assert(sizeof({name}) == sizeof({of_windows(name)}), "{name}");')
        fields = []
        for line in re.sub(r"/\*.*?\*/", "", body, flags=re.S).splitlines():
            for one in line.split(";")[0].split(",") if ";" in line and "}" not in line else ():
                fields.append(re.search(r"(\w+)\s*(?:\[\w+\])?\s*$", one).group(1))
        for field in fields:
            if field != "_raw":
                checks.append(f'_Static_assert(offsetof({name}, {field}) == offsetof({of_windows(name)}, {field}), "{name}.{field}");')
                checks.append(f'_Static_assert(sizeof((({name} *)0)->{field}) == sizeof((({of_windows(name)} *)0)->{field}), "size of {name}.{field}");')
    constants = re.findall(r"^#define (IM_\w+) +(?=\(\(IM_D3D_HRESULT\)|\d)", im_d3d_text, re.M)
    checks += [f'_Static_assert((long long)({name}) == (long long)({of_windows(name)}), "{name}");' for name in constants]
    if len(structs) < 24 or len(constants) < 70:
        raise AssertionError(f"im_d3d.h was not read whole: {len(structs)} structs, {len(constants)} constants")
    return checks


def _pairs_of_the_tier(tier):
    return {(kind, owner, name) for kind in ("functions", "resolved", "methods") for owner, names in tier[kind].items() for name in names}


def _page_of_the_tier(page):
    """What the page says, read back: (kind, library or interface, name)."""
    imported, looked_up, methods = re.split(r"^## (?:Functions|Names|Methods)[^\n]*\n", page, flags=re.M)[1:]
    pairs = {(kind, dll, name) for kind, part in (("functions", imported), ("resolved", looked_up))
             for dll, names in re.findall(r"^- `(\S+?)`: (.*)$", part, re.M) for name in re.findall(r"`(\w+)`", names)}
    for part in re.split(r"^### ", methods.split("\n## ")[0], flags=re.M)[1:]:
        pairs |= {("methods", part.split()[0], name) for name in re.findall(r"^- `(\w+)`$", part, re.M)}
    return pairs


class GpuNeedOfImpossibleOS(unittest.TestCase):
    def check(self, *more):
        return _run_kill_tree([sys.executable, "-B", str(ROOT / "tools/gen_imports.py"), "--check", *map(str, more)])

    def test_the_kept_files_are_current(self):
        told = self.check()
        self.assertEqual(told.returncode, 0, told.stderr)

    def test_nothing_can_be_left_out_of_the_page(self):
        """Compared with the tier by itself, not with what the generator writes: one of each kind left out is missed."""
        tier = json.loads((ROOT / "abi/tiers.json").read_text(encoding="utf-8"))["tiers"][6]
        page = (ROOT / "docs/impossible-os-gpu.md").read_text(encoding="utf-8")
        self.assertEqual(_page_of_the_tier(page), _pairs_of_the_tier(tier))
        for left_out in (", `LoadLibraryW`", "- `d3d11.dll`: `D3D11CreateDevice`\n", "- `Flush`\n", "### ID3D11Buffer\n\n- `Release`\n"):
            self.assertEqual(page.count(left_out), 1, left_out)
            self.assertTrue(_page_of_the_tier(page.replace(left_out, "")) < _pairs_of_the_tier(tier), left_out)

    def test_the_guide_shows_a_whole_program_and_the_tested_recovery(self):
        guide = (ROOT / "docs/guide/gpu.md").read_text(encoding="utf-8")
        blocks = re.findall(r"^```(\w+) (\w+)=(\S+)\n(.*?)^```", guide, re.M | re.S)
        project = {language: code for language, kind, _, code in blocks if kind == "project"}
        self.assertRegex(project["cmake"], r"impossible_add_program\(\w+ \w+ GPU TIER 6 ")
        self.assertIn("im_gpu_open(", project["c"])
        quoted = [code for _, kind, name, code in blocks if (kind, name) == ("from", "samples/gpu/main.c")]
        sample = (ROOT / "samples/gpu/main.c").read_text(encoding="utf-8")
        for name in ("static bool card_did_it(", "static void move_out("):  # whole, from the name to the brace that closes it
            start = sample.index(name)
            self.assertTrue(any(sample[start:sample.index("\n}\n", start) + 3] in code for code in quoted), name)
        self.assertIn("impossible_add_shader(", "".join(code for _, kind, _, code in blocks if kind == "from"))

    def test_a_changed_tier_or_page_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            tiers = json.loads((ROOT / "abi/tiers.json").read_text(encoding="utf-8"))
            tiers["tiers"][6]["methods"]["ID3D11DeviceContext"].remove("Flush")
            changed = Path(folder, "tiers.json")
            changed.write_text(json.dumps(tiers), encoding="utf-8")
            told = self.check("--tiers", changed, "--os-need", ROOT / "docs/impossible-os-gpu.md")
            self.assertEqual(told.returncode, 1, told.stdout)
            self.assertIn("impossible-os-gpu.md is missing or out of date", told.stderr)
            told = self.check("--tiers", changed)
            self.assertEqual(told.returncode, 1, told.stdout)
            self.assertIn("im_d3d.h is out of date", told.stderr)
            self.assertIn("impossible-os-gpu.md is missing or out of date", told.stderr)
            made = Path(folder, "made.md")
            self.assertEqual(_run_kill_tree([sys.executable, "-B", str(ROOT / "tools/gen_imports.py"), "--tiers", str(changed), "--os-need", str(made)]).returncode, 0)
            self.assertEqual(self.check("--tiers", changed, "--os-need", made).returncode, 0)
            self.assertNotIn("`Flush`", made.read_text(encoding="utf-8"))
            del tiers["tiers"][6]["shaders"]
            changed.write_text(json.dumps(tiers), encoding="utf-8")
            told = self.check("--tiers", changed)
            self.assertEqual(told.returncode, 1, told.stderr)
            self.assertIn("gen_imports: ", told.stderr)
            self.assertNotIn("Traceback", told.stderr)
            self.assertEqual(self.check("--os-need", Path(folder, "no-page.md")).returncode, 1)
            self.assertFalse(Path(folder, "no-page.md").exists())


class GpuMethodHeaderBoundary(unittest.TestCase):
    def test_d3d_header_generation_check_and_refusals(self):
        d3d_h = ROOT / "src" / "gpu" / "im_d3d.h"
        self.assertTrue(d3d_h.is_file(), "src/gpu/im_d3d.h must be generated and committed")

        # --check passes on committed header.
        res_ok = _run_kill_tree([
            sys.executable, "-B", str(ROOT / "tools/gen_imports.py"),
            "--d3d-header", str(d3d_h), "--check",
        ])
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr + res_ok.stdout)

        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            # Drifted header fails --check and leaves file untouched.
            drifted = tmp / "im_d3d.h"
            drifted_text = d3d_h.read_text(encoding="utf-8") + "\n/* drift */\n"
            drifted.write_text(drifted_text, encoding="utf-8")
            res_drift = _run_kill_tree([
                sys.executable, "-B", str(ROOT / "tools/gen_imports.py"),
                "--d3d-header", str(drifted), "--check",
            ])
            self.assertNotEqual(res_drift.returncode, 0)
            self.assertEqual(drifted.read_text(encoding="utf-8"), drifted_text)

            raw_tiers = json.loads((ROOT / "abi/tiers.json").read_text(encoding="utf-8"))

            def write_mut(name, mutator):
                data = json.loads(json.dumps(raw_tiers))
                mutator(data)
                p = tmp / f"{name}.json"
                p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
                return p

            # Unknown COM interface refused.
            t_iface = write_mut("bad_iface", lambda d: d["tiers"][6]["methods"].__setitem__("ID3D11Bogus", ["Release"]))
            with self.assertRaises(gen_imports.GenImportsError):
                gen_imports.collect_gpu_contract(t_iface)

            # Unknown COM method refused.
            t_meth = write_mut("bad_meth", lambda d: d["tiers"][6]["methods"]["ID3D11Device"].append("CreateGeometryShader"))
            with self.assertRaises(gen_imports.GenImportsError):
                gen_imports.collect_gpu_contract(t_meth)

            # Added unknown GPU resolved export refused.
            t_add_res = write_mut("add_res", lambda d: d["tiers"][6]["resolved"]["d3d11.dll"].append("D3D11CreateDeviceAndSwapChain"))
            with self.assertRaises(gen_imports.GenImportsError):
                gen_imports.collect_gpu_contract(t_add_res)

            # Wrong DLL owner for D3D11CreateDevice refused.
            def move_export(d):
                del d["tiers"][6]["resolved"]["d3d11.dll"]
                d["tiers"][6]["resolved"]["dxgi.dll"].append("D3D11CreateDevice")
            t_wrong_dll = write_mut("wrong_dll", move_export)
            with self.assertRaises(gen_imports.GenImportsError):
                gen_imports.collect_gpu_contract(t_wrong_dll)

            # Removal of each required resolved export individually must be refused (P1 #3).
            t_no_dxgi = write_mut("no_dxgi", lambda d: d["tiers"][6]["resolved"].pop("dxgi.dll"))
            with self.assertRaises(gen_imports.GenImportsError):
                gen_imports.collect_gpu_contract(t_no_dxgi)
            t_no_d3d = write_mut("no_d3d", lambda d: d["tiers"][6]["resolved"].pop("d3d11.dll"))
            with self.assertRaises(gen_imports.GenImportsError):
                gen_imports.collect_gpu_contract(t_no_d3d)

            # --check combined with --header or --lib must fail without writing (P2 #5).
            hdr_out = tmp / "should_not_exist.h"
            res_chk_hdr = _run_kill_tree([
                sys.executable, "-B", str(ROOT / "tools/gen_imports.py"),
                "--header", str(hdr_out), "--check",
            ])
            self.assertNotEqual(res_chk_hdr.returncode, 0)
            self.assertFalse(hdr_out.exists())
            res_chk_both = _run_kill_tree([
                sys.executable, "-B", str(ROOT / "tools/gen_imports.py"),
                "--header", str(hdr_out), "--d3d-header", str(d3d_h), "--check",
            ])
            self.assertNotEqual(res_chk_both.returncode, 0)
            self.assertFalse(hdr_out.exists())

    def test_vtable_slots_struct_layouts_signatures_and_iids_match_pinned_headers(self):
        by_iface, resolved_pairs = gen_imports.collect_gpu_contract()
        total_methods = sum(len(v) for v in by_iface.values())
        self.assertEqual(total_methods, 75)

        # 1. Verify ALL COM method signatures and BOTH resolved prototypes against pinned llvm-mingw headers.
        llvm_root = _pinned_llvm()
        inc_dir = next(
            d for d in (llvm_root / "x86_64-w64-mingw32/include", llvm_root / "include")
            if (d / "d3d11.h").is_file()
        )
        im_text = (ROOT / "src/gpu/im_d3d.h").read_text(encoding="utf-8")
        im_methods, im_resolved = _extract_im_d3d_signatures(im_text)
        pin_methods, pin_resolved = _extract_pinned_header_signatures(inc_dir)

        self.assertEqual(len(im_methods), total_methods)
        for iface, mlist in by_iface.items():
            for mname in mlist:
                self.assertIn((iface, mname), im_methods, f"missing {iface}::{mname} in im_d3d.h")
                self.assertIn((iface, mname), pin_methods, f"missing {iface}::{mname} in pinned headers")
                self.assertEqual(
                    im_methods[(iface, mname)],
                    pin_methods[(iface, mname)],
                    f"signature mismatch for {iface}::{mname}",
                )
        for _, sym in resolved_pairs:
            self.assertIn(sym, im_resolved)
            self.assertIn(sym, pin_resolved)
            self.assertEqual(im_resolved[sym], pin_resolved[sym], f"resolved prototype mismatch for {sym}")

        # Negative mutation test: alter one parameter of ID3D11DeviceContext::Map (same slot & pointer size).
        mutated_text = im_text.replace(
            "IM_D3D11_MAPPED_SUBRESOURCE *pMappedResource",
            "void *pMappedResource",
            1,
        )
        self.assertNotEqual(mutated_text, im_text)
        mut_methods, _ = _extract_im_d3d_signatures(mutated_text)
        self.assertNotEqual(
            mut_methods[("ID3D11DeviceContext", "Map")],
            pin_methods[("ID3D11DeviceContext", "Map")],
            "signature verifier failed to catch mutated Map parameter",
        )

        # 2. Compile-time _Static_assert over ALL vtable slot offsets, ALL struct sizes/offsets and constants, and runtime IID check.
        checks = [
            "#include <stddef.h>",
            "#include <string.h>",
            "#include <initguid.h>",
            "#include <d3d11.h>",
            "#include <dxgi1_2.h>",
            f'#include "{(ROOT / "src/gpu/im_d3d.h").as_posix()}"',
            "",
            *_layout_checks(im_text),
        ]
        for iface, mlist in sorted(by_iface.items()):
            for mname in mlist:
                checks.append(
                    f'_Static_assert(offsetof(IM_{iface}Vtbl, {mname}) == offsetof({iface}Vtbl, {mname}), '
                    f'"{iface}::{mname} vtable slot mismatch");'
                )
        checks.append("int main(void) {")
        for idx, iface in enumerate(sorted(by_iface), 1):
            checks.append(f"    if (memcmp(&IM_IID_{iface}, &IID_{iface}, 16) != 0) return {idx};")
        checks.append("    return 0;")
        checks.append("}")

        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            src = tmp / "abi_check.c"
            exe = tmp / "abi_check.exe"
            src.write_text("\n".join(checks) + "\n", encoding="utf-8")
            res_cc = _run_kill_tree([str(_pinned_cc()), "-std=c11", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(exe)])
            self.assertEqual(res_cc.returncode, 0, res_cc.stderr + res_cc.stdout)
            if _windows_host_available():
                res_run = _run_kill_tree([str(exe)], timeout=300)
                self.assertEqual(res_run.returncode, 0, f"IID verification failed rc={res_run.returncode}: {res_run.stderr}{res_run.stdout}")

    def test_standalone_header_unlisted_method_refusal_and_separate_tu_warp(self):
        cc = str(_pinned_cc())
        freestanding_inc = str(_clang_builtin_include_dir())
        d3d_h = (ROOT / "src/gpu/im_d3d.h").as_posix()

        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)

            # 1. Standalone compile with -nostdinc + Clang freestanding headers ONLY (zero Windows SDK headers).
            standalone = tmp / "standalone.c"
            standalone.write_text(
                f'#include "{d3d_h}"\n'
                'IM_D3D_HRESULT probe_listed(IM_ID3D11Device *dev, IM_ID3D11DeviceContext *ctx) {\n'
                '    IM_ID3D11DeviceContext_ClearState(ctx);\n'
                '    return IM_ID3D11Device_GetDeviceRemovedReason(dev);\n'
                '}\n',
                encoding="utf-8",
            )
            res_sa = _run_kill_tree([cc, "-std=c11", "-nostdinc", "-isystem", freestanding_inc, "-c", str(standalone), "-o", str(tmp / "standalone.o")])
            self.assertEqual(res_sa.returncode, 0, res_sa.stderr + res_sa.stdout)

            # 2. Unlisted methods fail to compile.
            for label, code in (
                ("CreateGeometryShader", f'#include "{d3d_h}"\nvoid bad(IM_ID3D11Device *d) {{ d->lpVtbl->CreateGeometryShader(d, 0, 0, 0, 0); }}\n'),
                ("Dispatch", f'#include "{d3d_h}"\nvoid bad(IM_ID3D11DeviceContext *c) {{ c->lpVtbl->Dispatch(c, 1, 1, 1); }}\n'),
            ):
                bad_c = tmp / f"bad_{label}.c"
                bad_c.write_text(code, encoding="utf-8")
                res_bad = _run_kill_tree([cc, "-std=c11", "-nostdinc", "-isystem", freestanding_inc, "-c", str(bad_c), "-o", str(tmp / f"bad_{label}.o")])
                self.assertNotEqual(res_bad.returncode, 0, f"unlisted method {label} unexpectedly compiled")

            # 3. Dropping CreateBuffer from tiers.json and regenerating im_d3d.h makes CreateBuffer fail to compile.
            raw_tiers = json.loads((ROOT / "abi/tiers.json").read_text(encoding="utf-8"))
            raw_tiers["tiers"][6]["methods"]["ID3D11Device"].remove("CreateBuffer")
            mut_tiers = tmp / "tiers_no_cb.json"
            mut_tiers.write_text(json.dumps(raw_tiers, indent=2) + "\n", encoding="utf-8")
            mut_h = tmp / "im_d3d_no_cb.h"
            by_iface, res_pairs = gen_imports.collect_gpu_contract(mut_tiers)
            gen_imports.write_d3d_header(by_iface, res_pairs, mut_h)
            use_cb = tmp / "use_cb.c"
            use_cb.write_text(
                f'#include "{mut_h.as_posix()}"\n'
                'IM_D3D_HRESULT f(IM_ID3D11Device *d) { return IM_ID3D11Device_CreateBuffer(d, 0, 0, 0); }\n',
                encoding="utf-8",
            )
            res_cb = _run_kill_tree([cc, "-std=c11", "-nostdinc", "-isystem", freestanding_inc, "-c", str(use_cb), "-o", str(tmp / "use_cb.o")])
            self.assertNotEqual(res_cb.returncode, 0, "dropped CreateBuffer unexpectedly compiled")

            # 3b. Removing an interface's sole listed method (ID3D11Buffer) while keeping ID3D11Device::CreateBuffer
            # still produces a syntactically valid header with opaque forward-declared IM_ID3D11Buffer (P2 #4).
            raw_no_buf = json.loads((ROOT / "abi/tiers.json").read_text(encoding="utf-8"))
            del raw_no_buf["tiers"][6]["methods"]["ID3D11Buffer"]
            t_no_buf = tmp / "tiers_no_buf.json"
            t_no_buf.write_text(json.dumps(raw_no_buf, indent=2) + "\n", encoding="utf-8")
            h_no_buf = tmp / "im_d3d_no_buf.h"
            bi_nb, rp_nb = gen_imports.collect_gpu_contract(t_no_buf)
            gen_imports.write_d3d_header(bi_nb, rp_nb, h_no_buf)
            use_nb = tmp / "use_nb.c"
            use_nb.write_text(f'#include "{h_no_buf.as_posix()}"\nint ok(void) {{ return 0; }}\n', encoding="utf-8")
            res_nb = _run_kill_tree([cc, "-std=c11", "-nostdinc", "-isystem", freestanding_inc, "-c", str(use_nb), "-o", str(tmp / "use_nb.o")])
            self.assertEqual(res_nb.returncode, 0, res_nb.stderr + res_nb.stdout)

            # 4. Separate-TU WARP proof with compatible cross-TU signature (P3 #8) and single-evaluation
            # receiver check on static inline wrappers (P2 #6).
            warp_use = tmp / "warp_use.c"
            warp_use.write_text(
                f'#include "{d3d_h}"\n'
                'static int g_eval_count = 0;\n'
                'static IM_ID3D11Device *take_once(IM_ID3D11Device *d) { g_eval_count++; return d; }\n'
                'int run_warp_via_generated_header(void (*raw_create_fn)(void)) {\n'
                '    PFN_im_D3D11CreateDevice create_fn = (PFN_im_D3D11CreateDevice)raw_create_fn;\n'
                '    uint32_t want = IM_D3D_FEATURE_LEVEL_11_0;\n'
                '    uint32_t got = 0;\n'
                '    IM_ID3D11Device *dev = 0;\n'
                '    IM_ID3D11DeviceContext *ctx = 0;\n'
                '    IM_D3D_HRESULT hr = create_fn(0, IM_D3D_DRIVER_TYPE_WARP, 0, 0, &want, 1, IM_D3D11_SDK_VERSION, &dev, &got, &ctx);\n'
                '    if (IM_D3D_FAILED(hr) || !dev || !ctx) return 10;\n'
                '    if (got != IM_D3D_FEATURE_LEVEL_11_0) { IM_ID3D11DeviceContext_Release(ctx); IM_ID3D11Device_Release(dev); return 11; }\n'
                '    IM_D3D_HRESULT rem = IM_ID3D11Device_GetDeviceRemovedReason(dev);\n'
                '    IM_ID3D11DeviceContext_Release(ctx);\n'
                '    IM_ID3D11Device_Release(take_once(dev));\n'
                '    if (g_eval_count != 1) return 13;\n'
                '    return (rem == IM_D3D_S_OK) ? 0 : 12;\n'
                '}\n',
                encoding="utf-8",
            )
            warp_use_o = tmp / "warp_use.o"
            r_wu = _run_kill_tree([cc, "-std=c11", "-nostdinc", "-isystem", freestanding_inc, "-c", str(warp_use), "-o", str(warp_use_o)])
            self.assertEqual(r_wu.returncode, 0, r_wu.stderr + r_wu.stdout)

            warp_main = tmp / "warp_main.c"
            warp_main.write_text(
                '#include <windows.h>\n'
                'extern int run_warp_via_generated_header(void (*raw_create_fn)(void));\n'
                'int main(void) {\n'
                '    HMODULE mod = LoadLibraryW(L"d3d11.dll");\n'
                '    if (!mod) return 2;\n'
                '    void (*fn)(void) = (void (*)(void))GetProcAddress(mod, "D3D11CreateDevice");\n'
                '    if (!fn) return 3;\n'
                '    int rc = run_warp_via_generated_header(fn);\n'
                '    FreeLibrary(mod);\n'
                '    return rc;\n'
                '}\n',
                encoding="utf-8",
            )
            warp_exe = tmp / "warp_sep_tu.exe"
            r_link = _run_kill_tree([cc, "-O2", str(warp_main), str(warp_use_o), "-o", str(warp_exe)])
            self.assertEqual(r_link.returncode, 0, r_link.stderr + r_link.stdout)
            if _windows_host_available():
                r_run = _run_kill_tree([str(warp_exe)], timeout=300)
                self.assertEqual(r_run.returncode, 0, f"separate-TU WARP failed rc={r_run.returncode}: {r_run.stderr}{r_run.stdout}")

    def test_check_parts_enforces_im_d3d_h_and_d3d_sdk_header_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)

            def make_mini_repo(name):
                repo = tmp / name
                for sub in ("include", "src/gpu", "ui", "parts/demo", "samples/demo"):
                    (repo / sub).mkdir(parents=True)
                shutil.copy2(ROOT / "src/gpu/im_d3d.h", repo / "src/gpu/im_d3d.h")
                (repo / "parts/demo/demo.h").write_text("#pragma once\n", encoding="utf-8")
                (repo / "parts/demo/demo.c").write_text('#include "demo.h"\n', encoding="utf-8")
                (repo / "src/win_base.c").write_text("int win_base_dummy(void) { return 0; }\n", encoding="utf-8")
                manifest = {
                    "windows_layer": ["src/win_base.c"],
                    "parts": [{"name": "demo", "folder": "parts/demo", "sources": ["parts/demo/demo.c"], "depends": [], "portable": True}],
                }
                (repo / "parts.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
                return repo

            # 1. Including im_d3d.h outside src/gpu/ fails in parts/, ui/, src/, include/, and samples/.
            for label, rel, inc in (
                ("parts", "parts/demo/demo.c", '#include "../../src/gpu/im_d3d.h"\n'),
                ("ui", "ui/bad.c", '#include "../src/gpu/im_d3d.h"\n'),
                ("src_other", "src/other.c", '#include "gpu/im_d3d.h"\n'),
                ("include", "include/bad.h", '#include "../src/gpu/im_d3d.h"\n'),
                ("samples", "samples/demo/main.c", '#include "../../src/gpu/im_d3d.h"\n'),
                ("samples_import", "samples/demo/main.c", '#import "../../src/gpu/im_d3d.h"\n'),
                ("samples_bom_import", "samples/demo/main.c", '\ufeff#import "../../src/gpu/im_d3d.h"\n'),
                ("samples_digraph", "samples/demo/main.c", '%:include "../../src/gpu/im_d3d.h"\n'),
                ("samples_trigraph", "samples/demo/main.c", '??=include "../../src/gpu/im_d3d.h"\n'),
                ("samples_trigraph_splice", "samples/demo/main.c", '??=in??/\nclude "../../src/gpu/im_d3d.h"\n'),
                ("samples_ws_splice", "samples/demo/main.c", '#in\\   \nclude "../../src/gpu/im_d3d.h"\n'),
                ("samples_warning_quote", "samples/demo/main.c", "#warning don't\n#include \"../../src/gpu/im_d3d.h\"\n"),
                ("samples_commented_dir", "samples/demo/main.c", '/* a */ # /* b */ include /* c */ "../../src/gpu/im_d3d.h"\n'),
                ("samples_multiline_comment_dir", "samples/demo/main.c", '# /* header\n */ include /* path\n */ "../../src/gpu/im_d3d.h"\n'),
                ("samples_spliced_comment_dir", "samples/demo/main.c", '/\\\n* comment\n*\\\n/ #include "../../src/gpu/im_d3d.h"\n'),
                ("samples_c11_macro_R_not_raw_string", "samples/demo/main.c", '#define R\nconst char *s = R"(example";\n#include "../../src/gpu/im_d3d.h"\n'),
                ("samples_cxx23_comment_trigraph_no_splice", "samples/demo/main.cpp", '// comment ??/\n#include "../../src/gpu/im_d3d.h"\n'),
            ):
                repo = make_mini_repo(f"out_{label}")
                (repo / rel).write_text(inc, encoding="utf-8")
                with self.assertRaises(check_parts.PartsError, msg=f"{label} should fail") as ctx:
                    check_parts.check_parts(repo / "parts.json")
                self.assertIn(rel, str(ctx.exception))

            # 1b. Outside source reaching im_d3d.h transitively through a src/gpu/ helper header fails with exact file:line.
            repo_trans = make_mini_repo("out_trans_helper")
            (repo_trans / "src/gpu/helper.h").write_text("/* line 1 */\n#include \"im_d3d.h\"\n", encoding="utf-8")
            (repo_trans / "samples/demo/main.c").write_text('#include "../../src/gpu/helper.h"\n', encoding="utf-8")
            with self.assertRaises(check_parts.PartsError) as ctx:
                check_parts.check_parts(repo_trans / "parts.json")
            self.assertIn("src/gpu/helper.h:2:", str(ctx.exception))
            self.assertIn("samples/demo/main.c", str(ctx.exception))

            # 2. Computed #include GPU_HEADER in samples/ and src/ fails with file and physical line (P2 #4).
            for label, rel in (("samples", "samples/demo/main.c"), ("src", "src/other.c")):
                repo = make_mini_repo(f"comp_{label}")
                (repo / rel).write_text("/* line 1 */\n#define GPU_HEADER \"gpu/im_d3d.h\"\n#include GPU_HEADER\n", encoding="utf-8")
                with self.assertRaises(check_parts.PartsError) as ctx:
                    check_parts.check_parts(repo / "parts.json")
                self.assertIn(f"{rel}:3:", str(ctx.exception))

            # 3. Declared vs undeclared src/gpu/probe.c reaching im_d3d.h via private helper header (P1 #2).
            repo_undecl = make_mini_repo("gpu_undecl")
            (repo_undecl / "src/gpu/helper.h").write_text('#include "im_d3d.h"\n', encoding="utf-8")
            (repo_undecl / "src/gpu/probe.c").write_text('#include "helper.h"\n', encoding="utf-8")
            with self.assertRaises(check_parts.PartsError) as ctx:
                check_parts.check_parts(repo_undecl / "parts.json")
            self.assertIn("src/gpu/probe.c", str(ctx.exception))

            repo_decl = make_mini_repo("gpu_decl")
            (repo_decl / "src/gpu/helper.h").write_text('#include "im_d3d.h"\n', encoding="utf-8")
            (repo_decl / "src/gpu/probe.c").write_text('#include "helper.h"\n', encoding="utf-8")
            m_decl = json.loads((repo_decl / "parts.json").read_text(encoding="utf-8"))
            m_decl["windows_layer"] = ["src/gpu/probe.c"]
            (repo_decl / "parts.json").write_text(json.dumps(m_decl, indent=2) + "\n", encoding="utf-8")
            check_parts.check_parts(repo_decl / "parts.json")

            # 4. Declared src/gpu/ source including or importing <d3d11.h> or <unknwnbase.h> (direct or via helper) fails.
            for label, helper_inc, src_inc, needle in (
                ("direct", "", "#include <d3d11.h>\nvoid f(ID3D11DeviceContext *c) { c->lpVtbl->Dispatch(c,1,1,1); }\n", "d3d11.h"),
                ("import", "", "#import <d3d11.h>\nvoid f(ID3D11DeviceContext *c) { c->lpVtbl->Dispatch(c,1,1,1); }\n", "d3d11.h"),
                ("bom_import", "", "\ufeff#import <d3d11.h>\nvoid f(ID3D11DeviceContext *c) { c->lpVtbl->Dispatch(c,1,1,1); }\n", "d3d11.h"),
                ("trigraph_splice", "", "#in??/\nclude <d3d11.h>\nvoid f(ID3D11DeviceContext *c) { c->lpVtbl->Dispatch(c,1,1,1); }\n", "d3d11.h"),
                ("multiline_comment_inc", "", "# /* select\n */ include <d3d11.h>\nvoid f(ID3D11DeviceContext *c) { c->lpVtbl->Dispatch(c,1,1,1); }\n", "d3d11.h"),
                ("digraph_import", "", "%:import <d3d11.h>\nvoid f(ID3D11DeviceContext *c) { c->lpVtbl->Dispatch(c,1,1,1); }\n", "d3d11.h"),
                ("helper", "#include <d3d11.h>\n", '#include "helper.h"\n', "d3d11.h"),
                ("unknwnbase", "", "#include <unknwnbase.h>\n", "unknwnbase.h"),
            ):
                repo_sdk = make_mini_repo(f"gpu_sdk_{label}")
                if helper_inc:
                    (repo_sdk / "src/gpu/helper.h").write_text(helper_inc, encoding="utf-8")
                (repo_sdk / "src/gpu/gpu_win.c").write_text(src_inc, encoding="utf-8")
                m_sdk = json.loads((repo_sdk / "parts.json").read_text(encoding="utf-8"))
                m_sdk["windows_layer"] = ["src/gpu/gpu_win.c"]
                (repo_sdk / "parts.json").write_text(json.dumps(m_sdk, indent=2) + "\n", encoding="utf-8")
                with self.assertRaises(check_parts.PartsError) as ctx:
                    check_parts.check_parts(repo_sdk / "parts.json")
                self.assertIn(needle, str(ctx.exception))

            # 5. Multiline C++ raw string literals (including spliced opener and false spliced terminators) and
            # C++ digit separators before block comments are NOT treated as include directives.
            repo_raw = make_mini_repo("cpp_raw_string")
            (repo_raw / "samples/demo/doc.cpp").write_text(
                'const char *example = R"doc(\n)do\\\nc"\n#include <d3d11.h>\n#include "../../src/gpu/im_d3d.h"\n)doc";\n'
                'const char *spliced = R\\\n"(\n#include "../../src/gpu/im_d3d.h"\n)";\n'
                'int count = 1\'000; /* Example to avoid:\n#include "../../src/gpu/im_d3d.h"\n*/\n',
                encoding="utf-8",
            )
            check_parts.check_parts(repo_raw / "parts.json")


class OpaqueWindowBoundary(unittest.TestCase):
    def test_window_header_opaque_c11_cxx23_and_planted_native_refusal(self):
        # 1. Production include/ passes the build's public window header check.
        check_parts.check_public_window_header(ROOT)

        # 2. Planting native, cursor, HWND, or a full struct im_window_state definition fails the same check.
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            orig_win_h = (ROOT / "include/impossible/window.h").read_text(encoding="utf-8")

            def make_inc(name, win_text, extra=None):
                repo = tmp / name
                (repo / "include/impossible").mkdir(parents=True)
                (repo / "include/impossible/window.h").write_text(win_text, encoding="utf-8")
                if extra:
                    for rel, body in extra.items():
                        p = repo / rel
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_text(body, encoding="utf-8")
                return repo

            bad_native = orig_win_h.replace(
                "struct im_window_state *state;",
                "struct im_window_state *state;\n    void *native;",
            )
            with self.assertRaises(check_parts.PartsError):
                check_parts.check_public_window_header(make_inc("planted_native", bad_native))

            bad_native_comma = orig_win_h.replace(
                "void *user;",
                "void *native, *user;",
            )
            with self.assertRaises(check_parts.PartsError):
                check_parts.check_public_window_header(make_inc("planted_native_comma", bad_native_comma))

            bad_cursor = orig_win_h.replace(
                "struct im_window_state *state;",
                "struct im_window_state *state;\n    void *cursor;",
            )
            with self.assertRaises(check_parts.PartsError):
                check_parts.check_public_window_header(make_inc("planted_cursor", bad_cursor))

            bad_cursor_comma = orig_win_h.replace(
                "void *user;",
                "void *cursor, *user;",
            )
            with self.assertRaises(check_parts.PartsError):
                check_parts.check_public_window_header(make_inc("planted_cursor_comma", bad_cursor_comma))

            bad_def = orig_win_h.replace(
                "struct im_window_state;",
                "struct im_window_state { int leaked; };",
            )
            with self.assertRaises(check_parts.PartsError):
                check_parts.check_public_window_header(make_inc("planted_def", bad_def))

            with self.assertRaises(check_parts.PartsError):
                check_parts.check_public_window_header(
                    make_inc("planted_hwnd", orig_win_h, {"include/impossible/other.h": "typedef HWND bad_h;\n"})
                )

            # 3. Consumer TU compiles by-value im_window in C11 and C++23, links C++23 against C impl,
            #    and refuses sizeof(*w.state) because im_window_state is opaque.
            cc = str(_pinned_cc())
            cxx = str(Path(cc).with_name(Path(cc).name.replace("clang", "clang++")))
            c_ok = tmp / "consumer.c"
            c_ok.write_text(
                '#include <impossible/window.h>\n'
                '#include <stddef.h>\n'
                '_Static_assert(offsetof(im_window, title) == 0, "title");\n'
                '_Static_assert(offsetof(im_window, state) == 64, "state");\n'
                '_Static_assert(offsetof(im_window, cursor_kind) == 72, "cursor_kind");\n'
                '_Static_assert(offsetof(im_window, title_bar_height) == 388, "title_bar_height");\n'
                '_Static_assert(offsetof(im_window, last_error) == 392, "last_error");\n'
                '_Static_assert(offsetof(im_window, active) == 396, "active");\n'
                '_Static_assert(offsetof(im_window, on_close) == 400, "on_close");\n'
                '_Static_assert(offsetof(im_window, theme_mode) == 408, "theme_mode");\n'
                '_Static_assert(offsetof(im_window, has_initial_placement) == 412, "has_initial_placement");\n'
                '_Static_assert(offsetof(im_window, initial_placement) == 416, "initial_placement");\n'
                '_Static_assert(sizeof(im_window_placement) == 24, "sizeof im_window_placement");\n'
                '_Static_assert(sizeof(im_window) == 440, "sizeof im_window");\n'
                '_Static_assert(IM_WINDOW_MOVED == 19, "IM_WINDOW_MOVED");\n'
                '_Static_assert(sizeof(im_event) == 92, "sizeof im_event");\n'
                '_Static_assert(IM_WINDOW_THEME_AUTO == 0, "auto");\n'
                '_Static_assert(IM_WINDOW_THEME_LIGHT == 1, "light");\n'
                '_Static_assert(IM_WINDOW_THEME_DARK == 2, "dark");\n'
                'static void p(im_window *w, im_canvas *c) { (void)w; (void)c; }\n'
                'static bool e(im_window *w, const im_event *ev) { (void)w; (void)ev; return false; }\n'
                'static bool oc(im_window *w) { (void)w; return false; }\n'
                'int use_win(void) {\n'
                '    im_window w = {.title = L"C", .width = 160, .height = 100, .user = 0, .paint = p, .event = e};\n'
                '    if (w.on_close != 0) return 2;\n'
                '    if (w.theme_mode != IM_WINDOW_THEME_AUTO) return 3;\n'
                '    if (!im_window_set_theme_mode(&w, IM_WINDOW_THEME_DARK)) return 4;\n'
                '    w.on_close = oc;\n'
                '    if (im_window_paint_now(&w)) return 5;\n'
                '    return w.state == 0 ? 0 : 1;\n'
                '}\n',
                encoding="utf-8",
            )
            r_c = _run_kill_tree([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'include'}", "-fsyntax-only", str(c_ok)])
            self.assertEqual(r_c.returncode, 0, r_c.stderr + r_c.stdout)
            r_c23 = _run_kill_tree([cc, "-std=c23", "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'include'}", "-fsyntax-only", str(c_ok)])
            self.assertEqual(r_c23.returncode, 0, r_c23.stderr + r_c23.stdout)

            c_opaque = tmp / "opaque_fail.c"
            c_opaque.write_text(
                '#include <impossible/window.h>\n'
                'size_t bad(im_window *w) { return sizeof(*w->state); }\n',
                encoding="utf-8",
            )
            r_op = _run_kill_tree([cc, "-std=c11", f"-I{ROOT / 'include'}", "-fsyntax-only", str(c_opaque)])
            self.assertNotEqual(r_op.returncode, 0, "sizeof(*w->state) must fail for opaque im_window_state")

            # Compile C++23 caller and link against compiled C src/window.c + src/host.c + libImpossibleUI.a to verify extern "C" linkage.
            win_flags = ["-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00", "-DNTDDI_VERSION=0x0A000002"]
            win_obj = tmp / "window.o"
            app_obj = tmp / "appearance.o"
            set_obj = tmp / "settings.o"
            ptr_obj = tmp / "pointer.o"
            popup_obj = tmp / "popup.o"
            host_obj = tmp / "host.o"
            r_w = _run_kill_tree([cc, "-std=c11", "-O2", *win_flags, f"-I{ROOT / 'include'}", "-c", str(ROOT / "src/window.c"), "-o", str(win_obj)])
            self.assertEqual(r_w.returncode, 0, r_w.stderr + r_w.stdout)
            r_ap = _run_kill_tree([cc, "-std=c11", "-O2", *win_flags, f"-I{ROOT / 'include'}", f"-I{ROOT / 'ui'}", "-c", str(ROOT / "src/appearance.c"), "-o", str(app_obj)])
            self.assertEqual(r_ap.returncode, 0, r_ap.stderr + r_ap.stdout)
            r_st = _run_kill_tree([cc, "-std=c11", "-O2", *win_flags, f"-I{ROOT / 'include'}", f"-I{ROOT / 'ui'}", "-c", str(ROOT / "src/settings.c"), "-o", str(set_obj)])
            self.assertEqual(r_st.returncode, 0, r_st.stderr + r_st.stdout)
            r_pt = _run_kill_tree([cc, "-std=c11", "-O2", *win_flags, f"-I{ROOT / 'include'}", f"-I{ROOT / 'ui'}", "-c", str(ROOT / "src/pointer.c"), "-o", str(ptr_obj)])
            self.assertEqual(r_pt.returncode, 0, r_pt.stderr + r_pt.stdout)
            r_p = _run_kill_tree([cc, "-std=c11", "-O2", *win_flags, f"-I{ROOT / 'include'}", f"-I{ROOT / 'ui'}", "-c", str(ROOT / "src/popup.c"), "-o", str(popup_obj)])
            self.assertEqual(r_p.returncode, 0, r_p.stderr + r_p.stdout)
            r_h = _run_kill_tree([cc, "-std=c11", "-O2", *win_flags, f"-I{ROOT / 'include'}", f"-I{ROOT / 'ui'}", "-c", str(ROOT / "src/host.c"), "-o", str(host_obj)])
            self.assertEqual(r_h.returncode, 0, r_h.stderr + r_h.stdout)
            ui_lib = Path(os.environ.get("IMPOSSIBLE_BUILD") or (ROOT / "build" / ("windows" if os.name == "nt" else "linux"))) / "libImpossibleUI.a"
            self.assertTrue(ui_lib.is_file(), f"missing {ui_lib}")
            cpp_ok = tmp / "consumer.cpp"
            cpp_ok.write_text(
                '#include <impossible/window.h>\n'
                '#include <cstddef>\n'
                'static_assert(IM_POINTER_MOVE == 0);\n'
                'static_assert(IM_POINTER_DOWN == 1);\n'
                'static_assert(IM_POINTER_UP == 2);\n'
                'static_assert(IM_KEY_DOWN == 3);\n'
                'static_assert(IM_THEME_CHANGED == 4);\n'
                'static_assert(IM_POINTER_CANCEL == 5);\n'
                'static_assert(IM_POINTER_WHEEL == 6);\n'
                'static_assert(IM_TOUCH_DOWN == 7);\n'
                'static_assert(IM_TOUCH_MOVE == 8);\n'
                'static_assert(IM_TOUCH_UP == 9);\n'
                'static_assert(IM_TOUCH_CANCEL == 10);\n'
                'static_assert(IM_KEY_UP == 11);\n'
                'static_assert(IM_TEXT_INPUT == 12);\n'
                'static_assert(IM_DPI_CHANGED == 13);\n'
                'static_assert(IM_WINDOW_FOCUS_LOST == 14);\n'
                'static_assert(IM_WINDOW_ACTIVE_CHANGED == 15);\n'
                'static_assert(IM_POINTER_LEAVE == 16);\n'
                'static_assert(IM_WINDOW_MINIMIZED_CHANGED == 17);\n'
                'static_assert(IM_SESSION_LOCK_CHANGED == 18);\n'
                'static_assert(IM_WINDOW_MOVED == 19);\n'
                'static_assert(offsetof(im_event, kind) == 0);\n'
                'static_assert(offsetof(im_event, x) == 4);\n'
                'static_assert(offsetof(im_event, y) == 8);\n'
                'static_assert(offsetof(im_event, key) == 12);\n'
                'static_assert(offsetof(im_event, dx) == 16);\n'
                'static_assert(offsetof(im_event, dy) == 20);\n'
                'static_assert(offsetof(im_event, codepoint) == 24);\n'
                'static_assert(offsetof(im_event, pointer_id) == 28);\n'
                'static_assert(offsetof(im_event, mods) == 32);\n'
                'static_assert(offsetof(im_event, dpi) == 36);\n'
                'static_assert(offsetof(im_event, scale) == 40);\n'
                'static_assert(offsetof(im_event, timestamp_ms) == 44);\n'
                'static_assert(offsetof(im_event, pointer_kind) == 48);\n'
                'static_assert(offsetof(im_event, pointer_valid_mask) == 52);\n'
                'static_assert(offsetof(im_event, pressure) == 56);\n'
                'static_assert(offsetof(im_event, tilt_x) == 60);\n'
                'static_assert(offsetof(im_event, tilt_y) == 64);\n'
                'static_assert(offsetof(im_event, pen_flags) == 68);\n'
                'static_assert(offsetof(im_event, wheel_is_precise) == 72);\n'
                'static_assert(offsetof(im_event, active) == 73);\n'
                'static_assert(offsetof(im_event, mouse_button) == 76);\n'
                'static_assert(offsetof(im_event, mouse_buttons) == 80);\n'
                'static_assert(offsetof(im_event, is_double_click) == 84);\n'
                'static_assert(offsetof(im_event, key_repeat) == 85);\n'
                'static_assert(offsetof(im_event, minimized) == 86);\n'
                'static_assert(offsetof(im_event, session_locked) == 87);\n'
                'static_assert(offsetof(im_event, keypad_digit) == 88);\n'
                'static_assert(offsetof(im_event, physical_shift) == 89);\n'
                'static_assert(sizeof(im_event) == 92);\n'
                'static_assert(alignof(im_event) == 4);\n'
                'static_assert(IM_MOUSE_BUTTON_NONE == 0);\n'
                'static_assert(IM_MOUSE_BUTTON_PRIMARY == 1);\n'
                'static_assert(IM_MOUSE_BUTTON_SECONDARY == 2);\n'
                'static_assert(IM_MOUSE_BUTTON_MIDDLE == 3);\n'
                'static_assert(IM_MOUSE_BUTTON_MASK_PRIMARY == 0x01u);\n'
                'static_assert(IM_MOUSE_BUTTON_MASK_SECONDARY == 0x02u);\n'
                'static_assert(IM_MOUSE_BUTTON_MASK_MIDDLE == 0x04u);\n'
                'static_assert(offsetof(im_window, title) == 0);\n'
                'static_assert(offsetof(im_window, state) == 64);\n'
                'static_assert(offsetof(im_window, cursor_kind) == 72);\n'
                'static_assert(offsetof(im_window, title_bar_height) == 388);\n'
                'static_assert(offsetof(im_window, last_error) == 392);\n'
                'static_assert(offsetof(im_window, active) == 396);\n'
                'static_assert(offsetof(im_window, on_close) == 400);\n'
                'static_assert(offsetof(im_window, theme_mode) == 408);\n'
                'static_assert(offsetof(im_window, has_initial_placement) == 412);\n'
                'static_assert(offsetof(im_window, initial_placement) == 416);\n'
                'static_assert(sizeof(im_window_placement) == 24);\n'
                'static_assert(sizeof(im_window) == 440);\n'
                'static_assert(IM_WINDOW_THEME_AUTO == 0);\n'
                'static_assert(IM_WINDOW_THEME_LIGHT == 1);\n'
                'static_assert(IM_WINDOW_THEME_DARK == 2);\n'
                'static void p(im_window *w, im_canvas *c) { (void)w; (void)c; }\n'
                'static bool oc(im_window *w) { (void)w; return false; }\n'
                'int main() {\n'
                '    im_window w = {.title = L"C++", .width = 0, .height = 0, .user = nullptr, .paint = p, .event = nullptr};\n'
                '    if (w.on_close != nullptr) return 8;\n'
                '    if (w.theme_mode != IM_WINDOW_THEME_AUTO) return 9;\n'
                '    if (!im_window_set_theme_mode(&w, IM_WINDOW_THEME_DARK) || w.theme_mode != IM_WINDOW_THEME_DARK) return 10;\n'
                '    if (im_window_set_theme_mode(&w, static_cast<im_window_theme_mode>(99))) return 11;\n'
                '    if (!im_window_set_theme_mode(&w, IM_WINDOW_THEME_AUTO)) return 12;\n'
                '    w.on_close = oc;\n'
                '    if (im_window_is_active(nullptr)) return 6;\n'
                '    if (im_window_is_active(&w) || w.active) return 7;\n'
                '    if (im_window_run(&w, true)) return 1;\n'
                '    if (im_window_last_error(&w) != IM_WINDOW_ERR_INVALID_SIZE) return 2;\n'
                '    if (!im_window_error_name(im_window_last_error(&w))) return 3;\n'
                '    if (im_window_open_count() != 0) return 4;\n'
                '    if (im_popup_is_open(0u)) return 5;\n'
                '    if (im_window_paint_now(&w)) return 13;\n'
                '    return 0;\n'
                '}\n',
                encoding="utf-8",
            )
            cpp_exe = tmp / "consumer_cpp.exe"
            r_cpp = _run_kill_tree([cxx, "-std=c++23", "-O2", f"-I{ROOT / 'include'}", str(cpp_ok), str(win_obj), str(app_obj), str(set_obj), str(ptr_obj), str(popup_obj), str(host_obj), str(ui_lib), str(ui_lib.with_name("libImpossibleParts.a")), "-lgdi32", "-luser32", "-o", str(cpp_exe)])
            self.assertEqual(r_cpp.returncode, 0, r_cpp.stderr + r_cpp.stdout)
            if _windows_host_available():
                r_run = _run_kill_tree([str(cpp_exe)], timeout=300)
                self.assertEqual(r_run.returncode, 0, r_run.stderr + r_run.stdout)

    def test_paint_now_in_each_language_at_tier_1(self):
        """A program in C11, C23 and C++23 that paints at once links with the SDK alone and needs nothing above tier 1."""
        cc = str(_pinned_cc())
        cxx = str(Path(cc).with_name(Path(cc).name.replace("clang", "clang++")))
        built = Path(os.environ.get("IMPOSSIBLE_BUILD") or (ROOT / "build" / bootstrap.host()))
        libs = [*(built / f"libImpossible{name}.a" for name in ("SDK", "UI", "Parts")), built / "generated/libim_win.a"]
        for lib in libs:
            self.assertTrue(lib.is_file(), f"missing {lib}")
        code = """#include <impossible/window.h>
#ifdef __cplusplus
extern "C" int im_main(void);
#endif
static void paint(im_window *w, im_canvas *c) { (void)w; if (c->width > 0 && c->height > 0) c->pixels[0] = 0u; }
static bool event(im_window *w, const im_event *e) {
    (void)e;
    return im_window_invalidate(w, 0, 0, 9, 9) && im_window_paint_now(w);
}
int im_main(void) {
    static im_window w;
    w.title = L"Now";
    w.width = w.height = 90;
    w.paint = paint;
    w.event = event;
    return im_window_run(&w, true) ? 0 : 1;
}
"""
        with tempfile.TemporaryDirectory(prefix="im_paint_now_") as folder:
            for compiler, standard, name in ((cc, "c11", "a.c"), (cc, "c23", "b.c"), (cxx, "c++23", "c.cpp")):
                with self.subTest(standard=standard):
                    source = Path(folder) / name
                    source.write_text(code, encoding="utf-8")
                    program = source.with_suffix(".exe")
                    done = _run_kill_tree([compiler, f"-std={standard}", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-builtin", "-nostdlib",
                                           f"-I{ROOT / 'include'}", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows", "-Wl,--gc-sections",
                                           "-Wl,--dynamicbase", "-Wl,--nxcompat", "-Wl,--high-entropy-va", str(source),
                                           "-Wl,--start-group", *map(str, libs), "-Wl,--end-group", "-o", str(program)])
                    self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
                    checked = _run_kill_tree([sys.executable, str(ROOT / "tools/check_imports.py"), "--tier", "1", str(program)], timeout=300)
                    self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_pointer_leave_planted_faults(self):
        """Planted faults in pointer-leave tracking, pen decode, and ABI layout must fail cleanly."""
        cc = str(_pinned_cc())
        cxx = str(Path(cc).with_name(Path(cc).name.replace("clang", "clang++")))
        with tempfile.TemporaryDirectory(prefix="im_pl_mut_") as tmp_str:
            tmp = Path(tmp_str)
            # 1. ABI layout drift mutation: inserting a field before `active` preserves order but breaks exact offsetof/sizeof.
            mut_inc = tmp / "inc" / "impossible"
            mut_inc.mkdir(parents=True)
            for hdr in (ROOT / "include/impossible").glob("*.h"):
                shutil.copy2(hdr, mut_inc / hdr.name)
            win_h = (mut_inc / "window.h").read_text(encoding="utf-8")
            mut_h = win_h.replace("    bool active;", "    int drift_pad;\n    bool active;", 1)
            self.assertNotEqual(win_h, mut_h)
            (mut_inc / "window.h").write_text(mut_h, encoding="utf-8")
            abi_cpp = tmp / "abi_check.cpp"
            abi_cpp.write_text(
                '#include <impossible/window.h>\n'
                '#include <cstddef>\n'
                'static_assert(offsetof(im_event, active) == 73);\n'
                'static_assert(offsetof(im_event, mouse_button) == 76);\n'
                'static_assert(offsetof(im_event, mouse_buttons) == 80);\n'
                'static_assert(offsetof(im_event, is_double_click) == 84);\n'
                'static_assert(offsetof(im_event, key_repeat) == 85);\n'
                'static_assert(offsetof(im_event, minimized) == 86);\n'
                'static_assert(offsetof(im_event, session_locked) == 87);\n'
                'static_assert(offsetof(im_event, keypad_digit) == 88);\n'
                'static_assert(offsetof(im_event, physical_shift) == 89);\n'
                'static_assert(sizeof(im_event) == 92);\n',
                encoding="utf-8",
            )
            r_abi_ok = _run_kill_tree([cxx, "-std=c++23", f"-I{ROOT / 'include'}", "-fsyntax-only", str(abi_cpp)], timeout=300)
            self.assertEqual(r_abi_ok.returncode, 0, f"unmodified ABI probe must compile: {r_abi_ok.stderr}{r_abi_ok.stdout}")
            r_abi = _run_kill_tree([cxx, "-std=c++23", f"-I{tmp / 'inc'}", "-fsyntax-only", str(abi_cpp)], timeout=300)
            self.assertNotEqual(r_abi.returncode, 0, "ABI layout drift mutation must fail static_assert")

            if not _windows_host_available():
                return

            # Build shared unmodified objects once for fast Windows mutation link+run.
            cflags = ["-std=c23", "-O2", "-fno-builtin", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00", "-DNTDDI_VERSION=0x0A000002",
                      f"-I{ROOT / 'include'}", f"-I{ROOT / 'src'}", f"-I{ROOT / 'ui'}"]
            base_srcs = [
                ("appearance", ROOT / "src/appearance.c"),
                ("settings", ROOT / "src/settings.c"),
                ("popup", ROOT / "src/popup.c"),
                ("host", ROOT / "src/host.c"),
                ("start", ROOT / "src/start.c"),
                ("mem", ROOT / "src/mem.c"),
                ("chkstk", ROOT / "src/chkstk.S"),
                ("file", ROOT / "src/file.c"),
                ("text", ROOT / "src/text.c"),
                ("fixture", ROOT / "tests/fixtures/test_windows.c"),
            ]
            base_objs = []
            for name, src in base_srcs:
                obj = tmp / f"{name}.o"
                rc = _run_kill_tree([cc, *cflags, "-c", str(src), "-o", str(obj)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {name}: {rc.stderr}{rc.stdout}")
                base_objs.append(str(obj))
            base_objs.extend(_ui_static_libs())

            orig_win = (ROOT / "src/window.c").read_text(encoding="utf-8")
            orig_ptr = (ROOT / "src/pointer.c").read_text(encoding="utf-8")
            ok_win_obj = tmp / "window_ok.o"
            ok_ptr_obj = tmp / "pointer_ok.o"
            for src_path, out_obj in ((ROOT / "src/window.c", ok_win_obj), (ROOT / "src/pointer.c", ok_ptr_obj)):
                rc = _run_kill_tree([cc, *cflags, "-c", str(src_path), "-o", str(out_obj)], timeout=300)
                self.assertEqual(rc.returncode, 0, rc.stderr + rc.stdout)

            # Verify unmodified baseline exits 0 so a broken baseline can never pass mutation exit-8 checks.
            base_exe = tmp / "baseline.exe"
            rl0 = _run_kill_tree([
                cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                str(ok_win_obj), str(ok_ptr_obj), *base_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(base_exe),
            ], timeout=300)
            self.assertEqual(rl0.returncode, 0, f"link baseline: {rl0.stderr}{rl0.stdout}")
            rr0 = _run_kill_tree([str(base_exe)], timeout=300)
            self.assertEqual(rr0.returncode, 0, f"unmodified baseline must exit 0, got {rr0.returncode}: {rr0.stdout}{rr0.stderr}")

            mutations = [
                ("suppress_mouseleave", "win",
                 "if (window_is_live(window) && !window->state->mouse_captured &&\n            window->state->drain_mouse_leave_depth == 0 && window->state->mouse_inside)",
                 "if (0 && window_is_live(window))"),
                ("no_rearm_reset", "win",
                 "case WM_MOUSELEAVE:\n        if (window->state) window->state->mouse_leave_armed = false;",
                 "case WM_MOUSELEAVE:\n        /* mutant: omit mouse_leave_armed reset */"),
                ("emit_while_captured", "win",
                 "if (window_is_live(window) && !window->state->mouse_captured &&\n            window->state->drain_mouse_leave_depth == 0 && window->state->mouse_inside)",
                 "if (window_is_live(window) && window->state->drain_mouse_leave_depth == 0 && window->state->mouse_inside)"),
                ("ignore_tme_fail", "win",
                 "if (call_track_mouse_event(&tme) && window_is_live(window)) {\n        window->state->mouse_leave_armed = true;",
                 "(void)call_track_mouse_event(&tme);\n    if (window_is_live(window)) {\n        window->state->mouse_leave_armed = true;"),
                ("contact_before_cancel", "ptr",
                 "        if (canceled) {",
                 "        if (in_contact) return false;\n        if (canceled) {"),
                ("duplicate_mouse_pointerleave", "ptr",
                 "        } else if (in_contact || sample.kind != IM_POINTER_KIND_PEN) {",
                 "        } else if (in_contact || sample.kind == IM_POINTER_KIND_TOUCH) {"),
                ("no_quit_repost", "win",
                 "        if (stale.message == WM_QUIT) {\n            PostQuitMessage((int)stale.wParam);\n            break;",
                 "        if (stale.message == WM_QUIT) {\n            break;"),
            ]
            for label, which, old, new in mutations:
                src_text = orig_win if which == "win" else orig_ptr
                mut_text = src_text.replace(old, new, 1)
                self.assertNotEqual(src_text, mut_text, f"mutation {label} did not match source")
                mut_c = tmp / f"{label}.c"
                mut_o = tmp / f"{label}.o"
                mut_exe = tmp / f"{label}.exe"
                mut_c.write_text(mut_text, encoding="utf-8")
                rc = _run_kill_tree([cc, *cflags, "-c", str(mut_c), "-o", str(mut_o)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {label}: {rc.stderr}{rc.stdout}")
                pair = [str(mut_o), str(ok_ptr_obj)] if which == "win" else [str(ok_win_obj), str(mut_o)]
                rl = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                    *pair, *base_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(mut_exe),
                ], timeout=300)
                self.assertEqual(rl.returncode, 0, f"link {label}: {rl.stderr}{rl.stdout}")
                rr = _run_kill_tree([str(mut_exe), "--only-pointer-leave"], timeout=300)
                self.assertEqual(rr.returncode, 8, f"mutation {label} must fail test_pointer_leave (exit 8), got {rr.returncode}: {rr.stdout}{rr.stderr}")

            dpi_mutations = [
                ("dpi_truncate",
                 "int64_t px = ((int64_t)dip * (int64_t)dpi + 48) / 96;",
                 "int64_t px = ((int64_t)dip * (int64_t)dpi) / 96;"),
                ("dpi_raw_suggested_rect",
                 "bool fitted = fit_client_for_dpi(window, handle, st->logical_width, st->logical_height, dpi, best, my_gen);",
                 "bool fitted = true; if (best) SetWindowPos(handle, NULL, best->left, best->top, best->right - best->left, best->bottom - best->top, SWP_NOZORDER | SWP_NOACTIVATE);"),
                ("dpi_single_pass",
                 "    for (int pass = 0; pass < 2; pass++) {",
                 "    for (int pass = 0; pass < 1; pass++) {"),
                ("dpi_px_to_dip_truncate",
                 "int64_t dip = ((int64_t)px * 96 + (int64_t)(dpi / 2)) / (int64_t)dpi;",
                 "int64_t dip = ((int64_t)px * 96) / (int64_t)dpi;"),
            ]
            for label, old, new in dpi_mutations:
                mut_text = orig_win.replace(old, new, 1)
                self.assertNotEqual(orig_win, mut_text, f"mutation {label} did not match src/window.c")
                mut_c = tmp / f"{label}.c"
                mut_o = tmp / f"{label}.o"
                mut_exe = tmp / f"{label}.exe"
                mut_c.write_text(mut_text, encoding="utf-8")
                rc = _run_kill_tree([cc, *cflags, "-c", str(mut_c), "-o", str(mut_o)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {label}: {rc.stderr}{rc.stdout}")
                rl = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                    str(mut_o), str(ok_ptr_obj), *base_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(mut_exe),
                ], timeout=300)
                self.assertEqual(rl.returncode, 0, f"link {label}: {rl.stderr}{rl.stdout}")
                rr = _run_kill_tree([str(mut_exe), "--only-dpi-logical-client-size"], timeout=300)
                self.assertEqual(rr.returncode, 9, f"mutation {label} must fail test_dpi_logical_client_size (exit 9), got {rr.returncode}: {rr.stdout}{rr.stderr}")

            resize_mutations = [
                ("resize_ignore_dpi",
                 "bool fitted = fit_client_for_dpi(window, handle, width_dip, height_dip, dpi, NULL, my_gen);",
                 "bool fitted = fit_client_for_dpi(window, handle, width_dip, height_dip, 96, NULL, my_gen);"),
                ("resize_skip_min_refusal",
                 "    if ((window->min_width > 0 && width_dip < window->min_width) ||\n        (window->min_height > 0 && height_dip < window->min_height) ||\n",
                 "    if (false && ((window->min_width > 0 && width_dip < window->min_width) ||\n        (window->min_height > 0 && height_dip < window->min_height)) ||\n"),
                ("resize_skip_max_refusal",
                 "    if ((GetWindowLongPtrW(handle, GWL_STYLE) & (WS_MAXIMIZE | WS_MINIMIZE)) != 0) {\n        window->last_error = IM_WINDOW_ERR_INVALID_SIZE;",
                 "    if (false && (GetWindowLongPtrW(handle, GWL_STYLE) & (WS_MAXIMIZE | WS_MINIMIZE)) != 0) {\n        window->last_error = IM_WINDOW_ERR_INVALID_SIZE;"),
                ("resize_skip_redraw",
                 "if (st->full_invalidate_count == inv_before && st->invalidate_fail_seq == fail_seq_before) {\n        (void)window_invalidate_full(window, handle);\n    }",
                 "if (false) {\n        (void)window_invalidate_full(window, handle);\n    }"),
            ]
            for label, old, new in resize_mutations:
                mut_text = orig_win.replace(old, new, 1)
                self.assertNotEqual(orig_win, mut_text, f"mutation {label} did not match src/window.c")
                mut_c = tmp / f"{label}.c"
                mut_o = tmp / f"{label}.o"
                mut_exe = tmp / f"{label}.exe"
                mut_c.write_text(mut_text, encoding="utf-8")
                rc = _run_kill_tree([cc, *cflags, "-c", str(mut_c), "-o", str(mut_o)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {label}: {rc.stderr}{rc.stdout}")
                rl = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                    str(mut_o), str(ok_ptr_obj), *base_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(mut_exe),
                ], timeout=300)
                self.assertEqual(rl.returncode, 0, f"link {label}: {rl.stderr}{rl.stdout}")
                rr = _run_kill_tree([str(mut_exe), "--only-live-client-resize"], timeout=300)
                self.assertEqual(rr.returncode, 10, f"mutation {label} must fail test_live_client_resize (exit 10), got {rr.returncode}: {rr.stdout}{rr.stderr}")

            close_mutations = [
                ("close_ignore_veto",
                 "            if (!allow) break;\n        }\n        im_window_close(window);",
                 "            (void)allow;\n        }\n        im_window_close(window);"),
                ("close_allow_reentrant_on_close",
                 "        if (!window_is_live(window) || st->in_on_close) break;",
                 "        if (!window_is_live(window)) break;"),
            ]
            for label, old, new in close_mutations:
                mut_text = orig_win.replace(old, new, 1)
                self.assertNotEqual(orig_win, mut_text, f"mutation {label} did not match src/window.c")
                mut_c = tmp / f"{label}.c"
                mut_o = tmp / f"{label}.o"
                mut_exe = tmp / f"{label}.exe"
                mut_c.write_text(mut_text, encoding="utf-8")
                rc = _run_kill_tree([cc, *cflags, "-c", str(mut_c), "-o", str(mut_o)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {label}: {rc.stderr}{rc.stdout}")
                rl = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                    str(mut_o), str(ok_ptr_obj), *base_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(mut_exe),
                ], timeout=300)
                self.assertEqual(rl.returncode, 0, f"link {label}: {rl.stderr}{rl.stdout}")
                rr = _run_kill_tree([str(mut_exe), "--only-on-close-callback"], timeout=300)
                self.assertEqual(rr.returncode, 11, f"mutation {label} must fail test_on_close_callback (exit 11), got {rr.returncode}: {rr.stdout}{rr.stderr}")

            cancel_capture_mutations = [
                ("cancel_capture_steal_other",
                 "    bool own_mouse = (st->mouse_captured && g_capture_owner == st && GetCapture() == handle);",
                 "    bool own_mouse = (GetCapture() != NULL);"),
                ("cancel_capture_skip_queue_drain",
                 "        if (!PeekMessageW(&peek, handle, WM_LBUTTONDOWN, WM_XBUTTONDBLCLK, PM_NOREMOVE)) break;",
                 "        if (1 || !PeekMessageW(&peek, handle, WM_LBUTTONDOWN, WM_XBUTTONDBLCLK, PM_NOREMOVE)) break;"),
                ("cancel_capture_drain_swallows_next_click",
                 "        if (peek.message != WM_LBUTTONUP && peek.message != WM_RBUTTONUP && peek.message != WM_MBUTTONUP &&\n            peek.message != WM_XBUTTONUP) break;",
                 "        if (0 && peek.message != WM_LBUTTONUP) break;"),
                ("cancel_capture_emit_spurious_cancel",
                 "    if (own_mouse) {\n        st->releasing_capture = true;",
                 "    if (own_mouse) {\n        st->releasing_capture = false;"),
                ("cancel_capture_skip_pointer_suppress",
                 "    if (had_pointers) {\n"
                 "        for (uint16_t i = 0u; i < st->active_pointer_count; i++) {\n"
                 "            pointer_id_list_add_fifo(st->suppressed_pointer_ids, &st->suppressed_pointer_count, st->active_pointer_ids[i]);\n"
                 "        }",
                 "    if (had_pointers) {\n"
                 "        for (uint16_t i = 0u; i < 0u; i++) {\n"
                 "            pointer_id_list_add_fifo(st->suppressed_pointer_ids, &st->suppressed_pointer_count, st->active_pointer_ids[i]);\n"
                 "        }"),
                ("cancel_capture_skip_pen_suppress",
                 "                (pev.pointer_kind == IM_POINTER_KIND_TOUCH || pev.pointer_kind == IM_POINTER_KIND_PEN)) {",
                 "                (pev.pointer_kind == IM_POINTER_KIND_TOUCH)) {"),
            ]
            for label, old, new in cancel_capture_mutations:
                mut_text = orig_win.replace(old, new, 1)
                self.assertNotEqual(orig_win, mut_text, f"mutation {label} did not match src/window.c")
                mut_c = tmp / f"{label}.c"
                mut_o = tmp / f"{label}.o"
                mut_exe = tmp / f"{label}.exe"
                mut_c.write_text(mut_text, encoding="utf-8")
                rc = _run_kill_tree([cc, *cflags, "-c", str(mut_c), "-o", str(mut_o)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {label}: {rc.stderr}{rc.stdout}")
                rl = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                    str(mut_o), str(ok_ptr_obj), *base_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(mut_exe),
                ], timeout=300)
                self.assertEqual(rl.returncode, 0, f"link {label}: {rl.stderr}{rl.stdout}")
                rr = _run_kill_tree([str(mut_exe), "--only-cancel-capture"], timeout=300)
                self.assertEqual(rr.returncode, 12, f"mutation {label} must fail test_cancel_capture (exit 12), got {rr.returncode}: {rr.stdout}{rr.stderr}")

    def test_native_frame_theme_mode_planted_faults(self):
        if not _windows_host_available():
            self.skipTest("needs Windows host")
        cc = str(_pinned_cc())
        with tempfile.TemporaryDirectory(prefix="im_tm_mut_") as tmp_str:
            tmp = Path(tmp_str)
            cflags = [
                "-std=c23", "-O2", "-fno-builtin", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00",
                "-DNTDDI_VERSION=0x0A000002", f"-I{ROOT / 'include'}", f"-I{ROOT / 'src'}",
                f"-I{ROOT / 'ui'}",
            ]
            base_srcs = [
                ROOT / "src/pointer.c",
                ROOT / "src/appearance.c",
                ROOT / "src/settings.c",
                ROOT / "src/popup.c",
                ROOT / "src/host.c",
                ROOT / "src/start.c",
                ROOT / "src/mem.c",
                ROOT / "src/chkstk.S",
                ROOT / "src/file.c",
                ROOT / "src/text.c",
                ROOT / "tests/fixtures/test_windows.c",
            ]
            base_objs = []
            for idx, src in enumerate(base_srcs):
                obj = tmp / f"base_{idx}_{src.stem}.o"
                rc = _run_kill_tree([cc, *cflags, "-c", str(src), "-o", str(obj)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {src.name}: {rc.stderr}{rc.stdout}")
                base_objs.append(str(obj))
            base_objs.extend(_ui_static_libs())

            orig_win = (ROOT / "src/window.c").read_text(encoding="utf-8")
            base_win_o = tmp / "window_ok.o"
            rc = _run_kill_tree([cc, *cflags, "-c", str(ROOT / "src/window.c"), "-o", str(base_win_o)], timeout=300)
            self.assertEqual(rc.returncode, 0, rc.stderr + rc.stdout)
            base_exe = tmp / "baseline.exe"
            rl = _run_kill_tree([
                cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                str(base_win_o), *base_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(base_exe),
            ], timeout=300)
            self.assertEqual(rl.returncode, 0, rl.stderr + rl.stdout)
            rr0 = _run_kill_tree([str(base_exe), "--only-theme-mode"], timeout=300)
            self.assertEqual(rr0.returncode, 0, f"baseline --only-theme-mode failed rc={rr0.returncode}: {rr0.stdout}{rr0.stderr}")

            # Move only the palette sync past ShowWindow, preserving the entire preparation path.
            sync = "    sync_window_palette(window, handle, false);\n"
            show = "    ShowWindow(handle, activate ? SW_SHOW : SW_SHOWNOACTIVATE);"
            start = orig_win.index(sync)
            before_show = orig_win[start:orig_win.index(show, start) + len(show)]
            theme_mode_mutations = [
                ("theme_mode_after_show", before_show, before_show[len(sync):] + "\n" + sync),
                ("theme_mode_omit_sync",
                 "    window->state->has_palette = true;\n"
                 "    if (handle) apply_native_frame_theme(window, handle, fresh.palette.theme);",
                 "    window->state->has_palette = true;"),
                ("theme_mode_omit_contrast_clear",
                 "    if (system_theme != IM_CONTRAST) {",
                 "    if (1) {"),
                ("theme_mode_stale_auto_restore",
                 "    window->theme_mode = mode;\n"
                 "    apply_native_frame_theme(window, handle, st->has_frame_system_theme ? st->last_frame_system_theme : IM_LIGHT);",
                 "    window->theme_mode = mode;\n"
                 "    if (mode != IM_WINDOW_THEME_AUTO) apply_native_frame_theme(window, handle, st->has_frame_system_theme ? st->last_frame_system_theme : IM_LIGHT);"),
            ]
            for label, old, new in theme_mode_mutations:
                mut_text = orig_win.replace(old, new, 1)
                self.assertNotEqual(orig_win, mut_text, f"mutation {label} did not match src/window.c")
                mut_c = tmp / f"{label}.c"
                mut_o = tmp / f"{label}.o"
                mut_exe = tmp / f"{label}.exe"
                mut_c.write_text(mut_text, encoding="utf-8")
                rc = _run_kill_tree([cc, *cflags, "-c", str(mut_c), "-o", str(mut_o)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {label}: {rc.stderr}{rc.stdout}")
                rl = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                    str(mut_o), *base_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(mut_exe),
                ], timeout=300)
                self.assertEqual(rl.returncode, 0, f"link {label}: {rl.stderr}{rl.stdout}")
                rr = _run_kill_tree([str(mut_exe), "--only-theme-mode"], timeout=300)
                self.assertEqual(rr.returncode, 13, f"mutation {label} must fail test_native_frame_theme_mode (exit 13), got {rr.returncode}: {rr.stdout}{rr.stderr}")

    def test_mouse_buttons_and_double_click_planted_faults(self):
        if not _windows_host_available():
            self.skipTest("needs Windows host")
        cc = str(_pinned_cc())
        with tempfile.TemporaryDirectory(prefix="im_mb_mut_") as tmp_str:
            tmp = Path(tmp_str)
            cflags = [
                "-std=c23", "-O2", "-fno-builtin", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00",
                "-DNTDDI_VERSION=0x0A000002", f"-I{ROOT / 'include'}", f"-I{ROOT / 'src'}",
                f"-I{ROOT / 'ui'}",
            ]
            shared_srcs = [
                ROOT / "src/pointer.c",
                ROOT / "src/appearance.c",
                ROOT / "src/settings.c",
                ROOT / "src/popup.c",
                ROOT / "src/start.c",
                ROOT / "src/mem.c",
                ROOT / "src/chkstk.S",
                ROOT / "src/file.c",
                ROOT / "src/text.c",
                ROOT / "tests/fixtures/test_windows.c",
            ]
            shared_objs = []
            for idx, src in enumerate(shared_srcs):
                obj = tmp / f"sh_{idx}_{src.stem}.o"
                rc = _run_kill_tree([cc, *cflags, "-c", str(src), "-o", str(obj)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {src.name}: {rc.stderr}{rc.stdout}")
                shared_objs.append(str(obj))
            shared_objs.extend(_ui_static_libs())

            ok_win_o = tmp / "window_ok.o"
            ok_host_o = tmp / "host_ok.o"
            for src, out_o in ((ROOT / "src/window.c", ok_win_o), (ROOT / "src/host.c", ok_host_o)):
                rc = _run_kill_tree([cc, *cflags, "-c", str(src), "-o", str(out_o)], timeout=300)
                self.assertEqual(rc.returncode, 0, rc.stderr + rc.stdout)

            base_exe = tmp / "baseline.exe"
            rl = _run_kill_tree([
                cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                str(ok_win_o), str(ok_host_o), *shared_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(base_exe),
            ], timeout=300)
            self.assertEqual(rl.returncode, 0, rl.stderr + rl.stdout)
            rr0 = _run_kill_tree([str(base_exe), "--only-mouse-buttons"], timeout=300)
            self.assertEqual(rr0.returncode, 0, f"baseline --only-mouse-buttons failed rc={rr0.returncode}: {rr0.stdout}{rr0.stderr}")

            orig_win = (ROOT / "src/window.c").read_text(encoding="utf-8")
            caption = _run_kill_tree([str(base_exe), "--only-caption"], timeout=300)
            self.assertEqual(caption.returncode, 0, caption.stdout + caption.stderr)
            win_mutations = [
                ("caption_drag_over_control", "case IM_CAPTION_CLIENT: return HTCLIENT;",
                 "case IM_CAPTION_CLIENT: return HTCAPTION;"),
                ("caption_icon_loses_system_menu", "case IM_CAPTION_ICON: return HTSYSMENU;",
                 "case IM_CAPTION_ICON: return HTCAPTION;"),
                ("mouse_buttons_premature_release",
                 "            st->capture_gen == saved_cap_gen && st->held_mouse_buttons == 0u) {",
                 "            st->capture_gen == saved_cap_gen) {"),
                ("mouse_buttons_missing_cs_dblclks",
                 "    WNDCLASSEXW type = {.cbSize = sizeof type, .style = CS_DBLCLKS,",
                 "    WNDCLASSEXW type = {.cbSize = sizeof type, .style = 0,"),
                ("mouse_buttons_omit_right_button",
                 "        } else if (message == WM_RBUTTONDOWN || message == WM_RBUTTONDBLCLK) {\n"
                 "            btn = IM_MOUSE_BUTTON_SECONDARY;\n"
                 "            btn_mask = IM_MOUSE_BUTTON_MASK_SECONDARY;",
                 "        } else if (0 && message == WM_RBUTTONDOWN) {\n"
                 "            btn = IM_MOUSE_BUTTON_SECONDARY;\n"
                 "            btn_mask = IM_MOUSE_BUTTON_MASK_SECONDARY;"),
                ("mouse_buttons_omit_middle_button",
                 "        } else if (message == WM_MBUTTONDOWN || message == WM_MBUTTONDBLCLK) {\n"
                 "            btn = IM_MOUSE_BUTTON_MIDDLE;\n"
                 "            btn_mask = IM_MOUSE_BUTTON_MASK_MIDDLE;",
                 "        } else if (0 && message == WM_MBUTTONDOWN) {\n"
                 "            btn = IM_MOUSE_BUTTON_MIDDLE;\n"
                 "            btn_mask = IM_MOUSE_BUTTON_MASK_MIDDLE;"),
                ("mouse_buttons_leak_dblclk",
                 "            event.is_double_click = false;\n"
                 "            event.mods = current_mods();",
                 "            event.is_double_click = true;\n"
                 "            event.mods = current_mods();"),
                ("mouse_buttons_omit_synth_filter",
                 "    return (((uintptr_t)extra) & 0xFFFFFF00u) == 0xFF515700u;",
                 "    return false;"),
            ]
            for label, old, new in win_mutations:
                mut_text = orig_win.replace(old, new, 1)
                self.assertNotEqual(orig_win, mut_text, f"mutation {label} did not match src/window.c")
                mut_c = tmp / f"{label}.c"
                mut_o = tmp / f"{label}.o"
                mut_exe = tmp / f"{label}.exe"
                mut_c.write_text(mut_text, encoding="utf-8")
                rc = _run_kill_tree([cc, *cflags, "-c", str(mut_c), "-o", str(mut_o)], timeout=300)
                self.assertEqual(rc.returncode, 0, f"compile {label}: {rc.stderr}{rc.stdout}")
                rl = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                    str(mut_o), str(ok_host_o), *shared_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(mut_exe),
                ], timeout=300)
                self.assertEqual(rl.returncode, 0, f"link {label}: {rl.stderr}{rl.stdout}")
                if label.startswith("caption_"):
                    rr = _run_kill_tree([str(mut_exe), "--only-caption"], timeout=300)
                    self.assertEqual(rr.returncode, 4, f"{label}: {rr.stdout}{rr.stderr}")
                    continue
                rr = _run_kill_tree([str(mut_exe), "--only-mouse-buttons"], timeout=300)
                self.assertEqual(rr.returncode, 14, f"mutation {label} must fail exit 14, got {rr.returncode}: {rr.stdout}{rr.stderr}")

            # Host adapter mutation: allowing secondary mouse down into im_win_event_to_input must fail exit 14.
            orig_host = (ROOT / "src/host.c").read_text(encoding="utf-8")
            mut_host = orig_host.replace(
                "        if (wev->mouse_button != IM_MOUSE_BUTTON_NONE && wev->mouse_button != IM_MOUSE_BUTTON_PRIMARY) {\n"
                "            return false;\n"
                "        }",
                "        if (0) { return false; }",
                1,
            )
            self.assertNotEqual(orig_host, mut_host)
            mut_hc = tmp / "host_mut.c"
            mut_ho = tmp / "host_mut.o"
            mut_hexe = tmp / "host_mut.exe"
            mut_hc.write_text(mut_host, encoding="utf-8")
            rc = _run_kill_tree([cc, *cflags, "-c", str(mut_hc), "-o", str(mut_ho)], timeout=300)
            self.assertEqual(rc.returncode, 0, rc.stderr + rc.stdout)
            rl = _run_kill_tree([
                cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                str(ok_win_o), str(mut_ho), *shared_objs, "-lkernel32", "-luser32", "-lgdi32", "-o", str(mut_hexe),
            ], timeout=300)
            self.assertEqual(rl.returncode, 0, rl.stderr + rl.stdout)
            rr = _run_kill_tree([str(mut_hexe), "--only-mouse-buttons"], timeout=300)
            self.assertEqual(rr.returncode, 14, f"host secondary-button mutation must fail exit 14, got {rr.returncode}: {rr.stdout}{rr.stderr}")

    def test_keypad_digits_and_held_shift_planted_faults(self):
        """Each rule for a keypad digit and a held Shift is taken out of src/window.c in turn, and the fixture tells of it."""
        if not _windows_host_available():
            self.skipTest("needs Windows host")
        cc = str(_pinned_cc())
        flags = ["-std=c23", "-O2", "-fno-builtin", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00", "-DNTDDI_VERSION=0x0A000002",
                 f"-I{ROOT / 'include'}", f"-I{ROOT / 'src'}", f"-I{ROOT / 'ui'}"]
        source = (ROOT / "src/window.c").read_text(encoding="utf-8")
        faults = {
            "as it is": None,
            "a separate key passes for the keypad": ("    if ((info & (1L << 24)) != 0) return 0;\n    for (unsigned i = 0; i < 9; ++i) {", "    for (unsigned i = 0; i < 9; ++i) {"),
            "any key at the place": ("if (scan == pad[i].scan && (key == VK_NUMPAD1 + i || key == pad[i].navigation))", "if (scan == pad[i].scan)"),
            "the translated Shift alone": ("        return logical || st->shift_held != 0;\n    }\n    if (logical) {", "        return logical;\n    }\n    return logical;\n    if (logical) {"),
            "a genuine release while the digit repeats": ("            st->shift_held &= (uint8_t)~(side | IM_SHIFT_UNSEEN);", "            (void)0;"),
            "one Shift let go is both": ("            st->shift_held &= (uint8_t)~(side | IM_SHIFT_UNSEEN);", "            st->shift_held = 0;"),
            "Num Lock off counts as on": ("st->shift_feigned = key < VK_NUMPAD0 && (GetKeyState(VK_NUMLOCK) & 1) != 0;", "st->shift_feigned = key < VK_NUMPAD0;"),
            "a Shift let go for good comes back": ("            st->shift_released = 0; /* what", "            /* what"),
            "Shift outlives its digit": ("        st->shift_feigned = false; /* Windows gives", "        /* Windows gives"),
            "a key goes up as another press": ("(im_event){.kind = IM_KEY_UP, ", "(im_event){.kind = IM_KEY_DOWN, "),
            "a release that comes first tells nothing": ("(down ? !repeat : first)", "down && !repeat"),
            "lost focus keeps Shift": ("    st->shift_held = st->shift_released = st->shift_digit = 0;\n    st->shift_feigned = st->shift_known = false;", "    (void)st;"),
        }
        with tempfile.TemporaryDirectory(prefix="im_keypad_mut_") as folder:
            tmp = Path(folder)
            shared = []
            for name in ("src/pointer.c", "src/appearance.c", "src/settings.c", "src/popup.c", "src/start.c", "src/mem.c", "src/chkstk.S",
                         "src/file.c", "src/text.c", "src/host.c", "tests/fixtures/test_windows.c"):
                shared.append(str(tmp / (Path(name).stem + ".o")))
                done = _run_kill_tree([cc, *flags, "-c", str(ROOT / name), "-o", shared[-1]], timeout=300)
                self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
            for n, (label, fault) in enumerate(faults.items()):
                with self.subTest(label):
                    text = source
                    if fault:
                        self.assertEqual(source.count(fault[0]), 1, "the place of the fault is not in src/window.c")
                        text = source.replace(*fault)
                    (tmp / f"window{n}.c").write_text(text, encoding="utf-8")
                    program = tmp / f"keypad{n}.exe"
                    done = _run_kill_tree([cc, *flags, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows", str(tmp / f"window{n}.c"),
                                           *shared, *_ui_static_libs(), "-lkernel32", "-luser32", "-lgdi32", "-o", str(program)], timeout=300)
                    self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
                    ran = _run_kill_tree([str(program), "--only-keypad"], timeout=300)
                    self.assertEqual(ran.returncode, 23 if fault else 0, ran.stdout + ran.stderr)
                    self.assertEqual("mismatch" in ran.stdout + ran.stderr, bool(fault))

    def test_a_program_reads_the_keypad_digit_and_shift(self):
        """A program outside the SDK, linked with its archives, gets both fields in its own callback as the key goes down and up."""
        if not _windows_host_available():
            self.skipTest("needs Windows host")
        cc = str(_pinned_cc())
        cxx = str(Path(cc).with_name(Path(cc).name.replace("clang", "clang++")))
        built = Path(os.environ.get("IMPOSSIBLE_BUILD") or (ROOT / "build" / bootstrap.host()))
        libs = [*(str(built / f"libImpossible{name}.a") for name in ("SDK", "UI", "Parts")), str(built / "generated/libim_win.a")]
        code = """#include <windows.h>
#include <impossible/window.h>
static im_event got;
static int count;
static void paint(im_window *w, im_canvas *c) { (void)w; (void)c; }
static bool event(im_window *w, const im_event *e) {
    (void)w;
    if (e->kind == IM_KEY_DOWN || e->kind == IM_KEY_UP) { got = *e; ++count; }
    return true;
}
static BOOL CALLBACK first(HWND h, LPARAM to) { *(HWND *)to = h; return FALSE; }
/* A shortcut as a program writes it: Shift and a keypad digit, whatever Windows made of the key. */
static int locked_digit(const im_event *e) { return e->physical_shift ? e->keypad_digit : 0; }
int main(void) {
    static const struct { WPARAM key; LPARAM info; BYTE num, shift; int digit; bool held; int shortcut; } steps[] = {
        {VK_NUMPAD7, 0x00470001, 1, 0, 7, false, 0}, {VK_NUMPAD7, 0xC0470001, 1, 0, 7, false, 0},
        {VK_SHIFT, 0x002A0001, 1, 0x80, 0, true, 0}, {VK_SHIFT, 0xC02A0001, 1, 0, 0, false, 0},
        {VK_HOME, 0x00470001, 1, 0, 7, true, 7}, {VK_HOME, 0xC0470001, 1, 0, 7, true, 7},
        {VK_SHIFT, 0x002A0001, 1, 0x80, 0, true, 0}, {VK_HOME, 0x01470001, 1, 0x80, 0, true, 0}, {VK_HOME, 0xC1470001, 1, 0x80, 0, true, 0},
        {VK_SHIFT, 0xC02A0001, 1, 0, 0, false, 0},
        {VK_HOME, 0x00470001, 0, 0x80, 7, true, 7}, {VK_HOME, 0xC0470001, 0, 0x80, 7, true, 7},
        {VK_HOME, 0x00470001, 0, 0, 7, false, 0}, {VK_HOME, 0xC0470001, 0, 0, 7, false, 0},
        {'7', 0x00080001, 1, 0, 0, false, 0}, {'7', 0xC0080001, 1, 0, 0, false, 0}
    };
    static im_window w;
    BYTE keys[256];
    HWND h = NULL;
    w.title = L"Keypad";
    w.width = w.height = 90;
    w.paint = paint;
    w.event = event;
    if (!im_window_open(&w, false)) return 100;
    EnumThreadWindows(GetCurrentThreadId(), first, (LPARAM)&h);
    if (!h || !GetKeyboardState(keys)) return 101;
    for (int i = 0; i < (int)(sizeof steps / sizeof steps[0]); ++i) {
        keys[VK_NUMLOCK] = steps[i].num;
        keys[VK_SHIFT] = steps[i].shift;
        keys[VK_CONTROL] = keys[VK_MENU] = 0;
        if (!SetKeyboardState(keys)) return 102;
        count = 0;
        SendMessageW(h, (steps[i].info & 0x80000000) ? WM_KEYUP : WM_KEYDOWN, steps[i].key, steps[i].info);
        if (count != 1 || got.kind != ((steps[i].info & 0x80000000) ? IM_KEY_UP : IM_KEY_DOWN) || got.keypad_digit != steps[i].digit || got.physical_shift != steps[i].held || locked_digit(&got) != steps[i].shortcut) return i + 1;
    }
    return im_window_close(&w) ? 0 : 103;
}
"""
        with tempfile.TemporaryDirectory(prefix="im_keypad_") as folder:
            for compiler, standard, name in ((cc, "c11", "a.c"), (cxx, "c++23", "b.cpp")):
                with self.subTest(standard=standard):
                    source = Path(folder) / name
                    source.write_text(code, encoding="utf-8")
                    program = source.with_suffix(".exe")
                    done = _run_kill_tree([compiler, f"-std={standard}", "-O2", "-Wall", "-Wextra", "-Werror", "-DWIN32_LEAN_AND_MEAN", f"-I{ROOT / 'include'}",
                                           str(source), "-Wl,--start-group", *libs, "-Wl,--end-group", "-luser32", "-lgdi32", "-o", str(program)])
                    self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
                    ran = _run_kill_tree([str(program)], timeout=300)
                    self.assertEqual(ran.returncode, 0, f"step {ran.returncode}")

    def test_window_reopen_1000_cycles_no_heap_or_gui_leak(self):
        if not _windows_host_available():
            self.skipTest("needs Windows host")
        cc = str(_pinned_cc())
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            # Compile src/window.c with exact allocation wrappers so every SDK HeapAlloc/HeapFree/VirtualAlloc/VirtualFree
            # is counted with zero tolerance (unaffected by Windows internal process-heap noise).
            wrap_hdr = tmp / "alloc_wrap.h"
            wrap_hdr.write_text(
                '#include <windows.h>\n'
                'LPVOID test_sdk_heap_alloc(HANDLE h, DWORD f, SIZE_T sz);\n'
                'BOOL test_sdk_heap_free(HANDLE h, DWORD f, LPVOID p);\n'
                'LPVOID test_sdk_virt_alloc(LPVOID a, SIZE_T sz, DWORD t, DWORD p);\n'
                'BOOL test_sdk_virt_free(LPVOID a, SIZE_T sz, DWORD t);\n'
                '#define HeapAlloc test_sdk_heap_alloc\n'
                '#define HeapFree test_sdk_heap_free\n'
                '#define VirtualAlloc test_sdk_virt_alloc\n'
                '#define VirtualFree test_sdk_virt_free\n',
                encoding="utf-8",
            )
            win_obj = tmp / "window_wrapped.o"
            r_w = _run_kill_tree([
                cc, "-std=c11", "-O2", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00", "-DNTDDI_VERSION=0x0A000002",
                f"-I{ROOT / 'include'}", "-include", str(wrap_hdr),
                "-c", str(ROOT / "src/window.c"), "-o", str(win_obj),
            ])
            self.assertEqual(r_w.returncode, 0, r_w.stderr + r_w.stdout)

            harness = tmp / "reopen_leak_1000.c"
            harness.write_text(
                '#include <impossible/window.h>\n'
                '#include <windows.h>\n'
                '#include <stdio.h>\n'
                'static long long g_heap_allocs = 0, g_heap_frees = 0, g_heap_live = 0;\n'
                'static long long g_virt_allocs = 0, g_virt_frees = 0, g_virt_live = 0;\n'
                'LPVOID test_sdk_heap_alloc(HANDLE h, DWORD f, SIZE_T sz) {\n'
                '    LPVOID p = HeapAlloc(h, f, sz);\n'
                '    if (p) { g_heap_allocs++; g_heap_live++; }\n'
                '    return p;\n'
                '}\n'
                'BOOL test_sdk_heap_free(HANDLE h, DWORD f, LPVOID p) {\n'
                '    BOOL ok = HeapFree(h, f, p);\n'
                '    if (p && ok) { g_heap_frees++; g_heap_live--; }\n'
                '    return ok;\n'
                '}\n'
                'LPVOID test_sdk_virt_alloc(LPVOID a, SIZE_T sz, DWORD t, DWORD p) {\n'
                '    LPVOID ptr = VirtualAlloc(a, sz, t, p);\n'
                '    if (ptr) { g_virt_allocs++; g_virt_live++; }\n'
                '    return ptr;\n'
                '}\n'
                'BOOL test_sdk_virt_free(LPVOID a, SIZE_T sz, DWORD t) {\n'
                '    BOOL ok = VirtualFree(a, sz, t);\n'
                '    if (a && ok) { g_virt_frees++; g_virt_live--; }\n'
                '    return ok;\n'
                '}\n'
                'static void paint(im_window *w, im_canvas *c) {\n'
                '    (void)c;\n'
                '    ++*(int *)w->user;\n'
                '}\n'
                'static HHOOK g_cbt_hook = NULL;\n'
                'static LRESULT CALLBACK deny_create_cbt(int code, WPARAM wp, LPARAM lp) {\n'
                '    if (code == HCBT_CREATEWND) return 1;\n'
                '    return CallNextHookEx(g_cbt_hook, code, wp, lp);\n'
                '}\n'
                'int main(void) {\n'
                '    int frames = 0;\n'
                '    im_window w = {.title = L"Leak1000", .width = 64, .height = 64, .user = &frames, .paint = paint};\n'
                '    /* Warmup: settle window class registration and one-time system caches. */\n'
                '    if (!im_window_run(&w, true) || w.state != NULL || frames != 1) return 10;\n'
                '    if (g_heap_live != 0 || g_virt_live != 0) return 11;\n'
                '    HANDLE proc = GetCurrentProcess();\n'
                '    /* Exercise CreateWindowExW failure AFTER HeapAlloc via WH_CBT hook: exact 0 live allocs and retry. */\n'
                '    long long allocs_before_fail = g_heap_allocs;\n'
                '    g_cbt_hook = SetWindowsHookExW(WH_CBT, deny_create_cbt, NULL, GetCurrentThreadId());\n'
                '    if (!g_cbt_hook) return 14;\n'
                '    for (int i = 0; i < 100; i++) {\n'
                '        if (im_window_run(&w, true)) { UnhookWindowsHookEx(g_cbt_hook); return 15; }\n'
                '        if (w.state != NULL || g_heap_live != 0 || g_virt_live != 0) { UnhookWindowsHookEx(g_cbt_hook); return 16; }\n'
                '    }\n'
                '    UnhookWindowsHookEx(g_cbt_hook);\n'
                '    g_cbt_hook = NULL;\n'
                '    if (g_heap_allocs - allocs_before_fail != 100 || g_heap_live != 0 || g_virt_live != 0) return 18;\n'
                '    if (!im_window_run(&w, true) || w.state != NULL || frames != 2 || g_heap_live != 0 || g_virt_live != 0) return 19;\n'
                '    /* 1,000 open/paint/close cycles: exact 0 live SDK heap/virtual allocs and exact 0 GDI/USER handle delta. */\n'
                '    long long allocs_before = g_heap_allocs;\n'
                '    DWORD gdi_before = GetGuiResources(proc, GR_GDIOBJECTS);\n'
                '    DWORD user_before = GetGuiResources(proc, GR_USEROBJECTS);\n'
                '    for (int i = 0; i < 1000; i++) {\n'
                '        int prev = frames;\n'
                '        if (!im_window_run(&w, true)) { printf("run fail at %d\\n", i); return 20; }\n'
                '        if (w.state != NULL) { printf("non-null state at %d\\n", i); return 21; }\n'
                '        if (frames <= prev) { printf("no paint at %d\\n", i); return 22; }\n'
                '        if (g_heap_live != 0 || g_virt_live != 0) { printf("live alloc at %d: heap=%lld virt=%lld\\n", i, g_heap_live, g_virt_live); return 23; }\n'
                '    }\n'
                '    DWORD gdi_after = GetGuiResources(proc, GR_GDIOBJECTS);\n'
                '    DWORD user_after = GetGuiResources(proc, GR_USEROBJECTS);\n'
                '    printf("cycles_allocs=%lld heap_live=%lld virt_live=%lld gdi=%lu->%lu user=%lu->%lu\\n", g_heap_allocs - allocs_before, g_heap_live, g_virt_live, (unsigned long)gdi_before, (unsigned long)gdi_after, (unsigned long)user_before, (unsigned long)user_after);\n'
                '    if (g_heap_allocs - allocs_before != 1000) return 29;\n'
                '    if (g_heap_live != 0 || g_virt_live != 0) return 30;\n'
                '    if (gdi_after != gdi_before) return 31;\n'
                '    if (user_after != user_before) return 32;\n'
                '    /* Warmup icon subsystem once, then 100 repeated per-window icon replacements + clear must leak 0 GDI/USER handles. */\n'
                '    if (!im_window_open(&w, false)) return 33;\n'
                '    uint32_t ipx[16 * 16];\n'
                '    for (int i = 0; i < 16 * 16; i++) ipx[i] = 0xFF224466u;\n'
                '    if (!im_window_set_icon_rgba(&w, ipx, 16, 16) || !im_window_set_icon_rgba(&w, NULL, 0, 0)) return 33;\n'
                '    DWORD gdi_icon_before = GetGuiResources(proc, GR_GDIOBJECTS);\n'
                '    DWORD user_icon_before = GetGuiResources(proc, GR_USEROBJECTS);\n'
                '    for (int i = 0; i < 100; i++) {\n'
                '        ipx[0] = 0xFF000000u | (uint32_t)(i * 17);\n'
                '        if (!im_window_set_icon_rgba(&w, ipx, 16, 16)) return 34;\n'
                '    }\n'
                '    if (!im_window_set_icon_rgba(&w, NULL, 0, 0)) return 35;\n'
                '    DWORD gdi_icon_after = GetGuiResources(proc, GR_GDIOBJECTS);\n'
                '    DWORD user_icon_after = GetGuiResources(proc, GR_USEROBJECTS);\n'
                '    if (!im_window_close(&w)) return 36;\n'
                '    if (gdi_icon_after != gdi_icon_before) return 37;\n'
                '    if (user_icon_after != user_icon_before) return 38;\n'
                '    if (g_heap_live != 0 || g_virt_live != 0) return 39;\n'
                '    return 0;\n'
                '}\n',
                encoding="utf-8",
            )
            exe = tmp / "reopen_leak_1000.exe"
            r_build = _run_kill_tree([
                cc, "-std=c11", "-O2", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00", "-DNTDDI_VERSION=0x0A000002",
                f"-I{ROOT / 'include'}", f"-I{ROOT / 'ui'}",
                str(harness), str(win_obj), str(ROOT / "src/appearance.c"), str(ROOT / "src/settings.c"), str(ROOT / "src/pointer.c"), str(ROOT / "src/popup.c"),
                str(ROOT / "src/host.c"), *_ui_static_libs(),
                "-lgdi32", "-luser32", "-o", str(exe),
            ])
            self.assertEqual(r_build.returncode, 0, r_build.stderr + r_build.stdout)
            r_run = _run_kill_tree([str(exe)], timeout=300)
            self.assertEqual(r_run.returncode, 0, f"1000-cycle leak check failed rc={r_run.returncode}: {r_run.stdout}{r_run.stderr}")

    def test_window_single_invalidate_call_site(self):
        """D07 T01 s22: src/window.c must route every owner InvalidateRect through window_invalidate_native."""
        src = (ROOT / "src" / "window.c").read_text(encoding="utf-8")
        # Strip C block/line comments so comments mentioning InvalidateRect do not false-positive.
        stripped = re.sub(r"/\*.*?\*/|//[^\n]*", "", src, flags=re.S)
        # The one that any thread may call knows only the handle: it cannot read the state that the owner's way checks.
        away = re.search(r"^void im_window_look_again\([^)]*\) \{\n.*?^\}", stripped, re.S | re.M).group(0)
        self.assertEqual(away.count("InvalidateRect("), 1)
        stripped = stripped.replace(away, "")
        matches = list(re.finditer(r"\bInvalidateRect\s*\(", stripped))
        self.assertEqual(len(matches), 1, f"expected exactly 1 InvalidateRect( call in src/window.c, found {len(matches)}")
        fn = re.search(r"static\s+bool\s+window_invalidate_native\s*\([^)]*\)\s*\{", stripped)
        self.assertIsNotNone(fn, "window_invalidate_native not found in src/window.c")
        # Walk braces from the opening '{' of window_invalidate_native to its matching '}'.
        depth = 0
        fn_end = fn.end()
        for idx in range(fn.end() - 1, len(stripped)):
            ch = stripped[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    fn_end = idx + 1
                    break
        self.assertGreaterEqual(matches[0].start(), fn.start(), "InvalidateRect( call is before window_invalidate_native")
        self.assertLess(matches[0].end(), fn_end, "InvalidateRect( call is outside window_invalidate_native")

    def test_multi_window_popups_errors_frame_and_icons(self):
        if not _windows_host_available():
            self.skipTest("needs Windows host")
        build_dir = Path(os.environ.get("IMPOSSIBLE_BUILD", ROOT / "build" / bootstrap.host()))
        exe = build_dir / "test" / "test-windows.exe"
        self.assertTrue(exe.is_file(), f"missing {exe}; build test-windows first")
        r_imp = _run_kill_tree([sys.executable, str(ROOT / "tools/check_imports.py"), "--allow-test-build", "--tier", "1", str(exe)], timeout=300)
        self.assertEqual(r_imp.returncode, 0, r_imp.stdout + r_imp.stderr)
        r_run = _run_kill_tree([str(exe)], timeout=300)
        self.assertEqual(r_run.returncode, 0, f"test-windows failed rc={r_run.returncode}: {r_run.stdout}{r_run.stderr}")
        self.assertIn("test-windows OK", r_run.stdout)
        self.assertTrue(
            "real-dpi-move: ran" in r_run.stdout or "real-dpi-move: skipped" in r_run.stdout,
            f"test-windows must explicitly report real-dpi-move status: {r_run.stdout}",
        )
        if os.environ.get("IMPOSSIBLE_REQUIRE_MIXED_DPI") == "1":
            self.assertIn("real-dpi-move: ran", r_run.stdout, "mixed-DPI proof host must run real-dpi-move")
        if sys.platform == "win32":
            for arg, show_cmd, marker in (
                ("--minimized-startup", 2, "test-windows minimized-startup OK"),
                ("--minimized-one-frame", 2, "test-windows minimized-one-frame OK"),
                ("--hidden-one-frame", 0, "test-windows hidden-one-frame OK"),
            ):
                si = subprocess.STARTUPINFO()
                si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = show_cmd
                r_mode = _run_kill_tree([str(exe), arg], timeout=300, startupinfo=si)
                self.assertEqual(
                    r_mode.returncode,
                    0,
                    f"test-windows {arg} failed rc={r_mode.returncode}: {r_mode.stdout}{r_mode.stderr}",
                )
                self.assertIn(marker, r_mode.stdout)


class UntypedPointerMarkers(unittest.TestCase):
    def test_markers_expand_to_nothing_and_headers_compile_standalone_and_both_orders(self):
        cc = str(_pinned_cc())
        cxx = str(Path(cc).with_name(Path(cc).name.replace("clang", "clang++")))
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            # 1. Both IM_MEMORY and IM_CONTEXT expand to nothing in C11 and C++23 (exact line equality).
            probe = tmp / "expand.c"
            probe.write_text("#include <impossible/base.h>\nIM_MEMORY int a;\nIM_CONTEXT int b;\n", encoding="utf-8")
            for lang, compiler, std in (("c", cc, "-std=c11"), ("c++", cxx, "-std=c++23")):
                r = _run_kill_tree([compiler, std, "-E", "-P", "-x", lang, f"-I{ROOT / 'include'}", str(probe)], timeout=300)
                self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
                non_empty = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
                self.assertEqual(non_empty[-2:], ["int a;", "int b;"], f"non-empty macro expansion in {lang}: {non_empty[-4:]}")

            # 2. Standalone and both include orders (base.h before part, part before base.h) compile warning-free.
            part_specs = [
                ("png", "png.h", [f"-I{ROOT / 'parts/png'}", f"-I{ROOT / 'parts/deflate'}", f"-I{ROOT / 'parts/image'}"]),
                ("host", "host.h", [f"-I{ROOT / 'ui'}"]),
                ("unicode", "unicode.h", [f"-I{ROOT / 'parts/unicode'}"]),
                ("calendar", "calendar.h", [f"-I{ROOT / 'parts/calendar'}"]),
            ]
            for pname, hdr, pflags in part_specs:
                arrangements = [
                    ("standalone", pflags, f'#include "{hdr}"\n'),
                    ("after_base", [f"-I{ROOT / 'include'}", *pflags], f'#include <impossible/base.h>\n#include "{hdr}"\n'),
                    ("before_base", [f"-I{ROOT / 'include'}", *pflags], f'#include "{hdr}"\n#include <impossible/base.h>\n'),
                ]
                for arr_name, inc_flags, src_text in arrangements:
                    f = tmp / f"{pname}_{arr_name}.c"
                    f.write_text(src_text + "int ok(void) { return 0; }\n", encoding="utf-8")
                    for lang, compiler, std in (("c", cc, "-std=c11"), ("c++", cxx, "-std=c++23")):
                        r = _run_kill_tree([compiler, std, "-Wall", "-Wextra", "-Werror", "-x", lang, *inc_flags, "-fsyntax-only", str(f)], timeout=300)
                        self.assertEqual(r.returncode, 0, f"{pname}_{arr_name} ({lang}) failed: {r.stderr}{r.stdout}")

    def test_exported_headers_marked_and_png_ctx_removal_fails_at_exact_line(self):
        # 1. Production repo passes check_untyped_pointer_markers.
        check_parts.check_untyped_pointer_markers(ROOT)

        # 2. Removing IM_CONTEXT from ctx in parts/png/png.h (while IM_MEMORY remains on the same line) fails at exact line.
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            png_dir = tmp / "parts/png"
            png_dir.mkdir(parents=True)
            orig = (ROOT / "parts/png/png.h").read_text(encoding="utf-8")
            mutated = orig.replace(
                "IM_MEMORY void *(*alloc)(IM_CONTEXT void *ctx, size_t size);",
                "IM_MEMORY void *(*alloc)(void *ctx, size_t size);",
                1,
            )
            self.assertNotEqual(orig, mutated)
            expected_line = next(i for i, ln in enumerate(mutated.splitlines(), 1) if "(*alloc)(void *ctx" in ln)
            (png_dir / "png.h").write_text(mutated, encoding="utf-8")
            with self.assertRaises(check_parts.PartsError) as ctx:
                check_parts.check_untyped_pointer_markers(tmp)
            self.assertIn(f"parts/png/png.h:{expected_line}:", str(ctx.exception))

            # 3. Qualifier-after-void (void const *), wrapped (void\n*), and nested ui/detail/*.h are rejected;
            #    wrapped marked (IM_CONTEXT\nvoid *) and string literal ("void *") are accepted.
            for label, rel, body, exp_line in (
                ("void_const_star", "parts/png/png.h", "void const *im_probe(void);\n", 1),
                ("void_newline_star", "parts/png/png.h", "void\n*im_probe(void);\n", 1),
                ("macro_unmarked_void_ptr", "parts/png/png.h", "#define IM_DECLARE_CONTEXT(name) void *name\n", 1),
                ("macro_no_space_after_paren", "parts/png/png.h", "#define DECL(n)void *n\n", 1),
                ("macro_marker_no_bleed", "parts/png/png.h", "#define CTX IM_CONTEXT\nvoid *opaque;\n", 2),
                ("ui_nested_subhdr", "ui/detail/alloc.h", "void *im_nested(void);\n", 1),
            ):
                case_dir = tmp / label
                p = case_dir / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body, encoding="utf-8")
                with self.assertRaises(check_parts.PartsError, msg=f"{label} should fail") as c2:
                    check_parts.check_untyped_pointer_markers(case_dir)
                self.assertIn(f"{rel}:{exp_line}:", str(c2.exception))

            ok_dir = tmp / "valid_multiline_and_literal"
            (ok_dir / "ui/detail").mkdir(parents=True)
            (ok_dir / "ui/detail/ok.h").write_text(
                '#define IM_NOTE "void *"\n'
                '#define IM_DECLARE_CONTEXT(name) IM_CONTEXT void *name\n'
                'IM_CONTEXT\nvoid *im_wrapped_ok(void);\n'
                'const char *im_note_str(void) { return "void const *"; }\n',
                encoding="utf-8",
            )
            check_parts.check_untyped_pointer_markers(ok_dir)

    def test_site_publishes_im_memory_and_im_context_headings_and_fresh_first_window(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("site_build_mod", ROOT / "tools/site/build.py")
        site_build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(site_build)
        built = Path(os.environ.get("IMPOSSIBLE_BUILD", ROOT / "build" / bootstrap.host())).resolve()
        site = site_build.Site(ROOT, built, run=False)
        # No work list: it takes minutes on Windows, and these two pages have nothing of it.
        site._plan, site.state = {"sections": [], "phases": {}}, lambda row: "Planned"
        site.assemble(build_examples=False)
        faults = [f for f in site.faults if not f.startswith("README.md: the status part")]  # it comes from the work list, and the Site job holds it
        self.assertEqual(faults, [], "\n".join(faults))
        base_html = site.files["docs/api-base.html"]
        for sym in ("IM_MEMORY", "IM_CONTEXT"):
            m = re.search(rf'<section class="fn"><h2 id="{sym}">.*?</section>', base_html, re.S)
            self.assertIsNotNone(m, f"missing dedicated {sym} section in api-base.html")
            self.assertIn("expands to nothing in C and C++", m.group(0))
        fw_html = site.files["docs/first-window.html"]
        self.assertIn("Up to date", fw_html)
        self.assertNotIn("Review needed", fw_html)


    def test_minimize_and_session_lock_planted_faults(self):
        """D07 T01 s36: baseline passes and planted faults in minimize, supersession, WTS delivery, and teardown fail."""
        if not _windows_host_available():
            self.skipTest("needs Windows host")
        cc = str(_pinned_cc())
        with tempfile.TemporaryDirectory(prefix="im_ms_mut_") as tmp_str:
            tmp = Path(tmp_str)
            cflags = ["-std=c23", "-O2", "-fno-builtin", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00", "-DNTDDI_VERSION=0x0A000002",
                      f"-I{ROOT / 'include'}", f"-I{ROOT / 'src'}", f"-I{ROOT / 'ui'}"]
            base_srcs = [
                ("appearance", ROOT / "src/appearance.c"),
                ("settings", ROOT / "src/settings.c"),
                ("pointer", ROOT / "src/pointer.c"),
                ("popup", ROOT / "src/popup.c"),
                ("host", ROOT / "src/host.c"),
                ("start", ROOT / "src/start.c"),
                ("mem", ROOT / "src/mem.c"),
                ("chkstk", ROOT / "src/chkstk.S"),
                ("file", ROOT / "src/file.c"),
                ("text", ROOT / "src/text.c"),
                ("fixture", ROOT / "tests/fixtures/test_windows.c"),
            ]
            base_objs = []
            for name, src in base_srcs:
                obj = tmp / f"{name}.o"
                cmd = [cc, "-c", str(src), "-o", str(obj)] if src.suffix == ".S" else [cc, *cflags, "-c", str(src), "-o", str(obj)]
                r = _run_kill_tree(cmd, timeout=300)
                self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
                base_objs.append(str(obj))
            ui_libs = _ui_static_libs()
            win_orig = (ROOT / "src/window.c").read_text(encoding="utf-8")

            def build_and_run(tag, src_text):
                c_path = tmp / f"window_{tag}.c"
                o_path = tmp / f"window_{tag}.o"
                exe_path = tmp / f"test_ms_{tag}.exe"
                c_path.write_text(src_text, encoding="utf-8")
                r_c = _run_kill_tree([cc, *cflags, "-c", str(c_path), "-o", str(o_path)], timeout=300)
                self.assertEqual(r_c.returncode, 0, f"{tag} compile failed: {r_c.stderr}{r_c.stdout}")
                r_l = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,console",
                    str(o_path), *base_objs, *ui_libs,
                    "-lkernel32", "-luser32", "-lgdi32", "-o", str(exe_path),
                ], timeout=300)
                self.assertEqual(r_l.returncode, 0, f"{tag} link failed: {r_l.stderr}{r_l.stdout}")
                return _run_kill_tree([str(exe_path), "--only-minimize-session"], timeout=300)

            r_base = build_and_run("base", win_orig)
            self.assertEqual(r_base.returncode, 0, f"baseline failed rc={r_base.returncode}: {r_base.stdout}{r_base.stderr}")

            mutations = [
                (
                    "gate_min_on_active",
                    "if (min_changed && !st->opening && st->minimize_epoch == m_epoch) {\n                send(window, handle, (im_event){.kind = IM_WINDOW_MINIMIZED_CHANGED, .minimized = true});",
                    "if (changed && min_changed && !st->opening && st->minimize_epoch == m_epoch) {\n                send(window, handle, (im_event){.kind = IM_WINDOW_MINIMIZED_CHANGED, .minimized = true});",
                ),
                (
                    "drop_min_epoch",
                    "if (min_changed && !st->opening && st->minimize_epoch == m_epoch) {\n                send(window, handle, (im_event){.kind = IM_WINDOW_MINIMIZED_CHANGED, .minimized = true});",
                    "if (min_changed && !st->opening) {\n                send(window, handle, (im_event){.kind = IM_WINDOW_MINIMIZED_CHANGED, .minimized = true});",
                ),
                (
                    "drop_wts_case",
                    "case IM_WM_WTSSESSION_CHANGE:\n        if (window_is_live(window) && !st->opening &&",
                    "case IM_WM_WTSSESSION_CHANGE:\n        if (false && window_is_live(window) && !st->opening &&",
                ),
                (
                    "drop_teardown_unregister",
                    "            wts_unregister_window(window, native);",
                    "            /* wts_unregister_window omitted */",
                ),
                (
                    "drop_minimized_startup_init",
                    "    st->is_minimized = (GetWindowLongPtrW(handle, GWL_STYLE) & WS_MINIMIZE) != 0;",
                    "    st->is_minimized = false;",
                ),
                (
                    "drop_wts_retry_bound",
                    "#define IM_WTS_MAX_RETRIES 8u",
                    "#define IM_WTS_MAX_RETRIES 30u",
                ),
                (
                    "drop_wts_dup_dedup",
                    "            if (st->has_session_lock_state && st->session_locked == locked) {\n                break;\n            }",
                    "            if (false && st->has_session_lock_state && st->session_locked == locked) {\n                break;\n            }",
                ),
                (
                    "drop_send_palette_min_epoch",
                    "        if (event.kind == IM_WINDOW_MINIMIZED_CHANGED && st->minimize_epoch != entry_min_epoch) {\n            return false;\n        }",
                    "        if (false && event.kind == IM_WINDOW_MINIMIZED_CHANGED && st->minimize_epoch != entry_min_epoch) {\n            return false;\n        }",
                ),
            ]
            for tag, old, new in mutations:
                mut = win_orig.replace(old, new, 1)
                self.assertNotEqual(mut, win_orig, f"mutation anchor not found for {tag}")
                r_mut = build_and_run(tag, mut)
                self.assertEqual(r_mut.returncode, 16, f"mutation {tag} must fail rc=16, got {r_mut.returncode}: {r_mut.stdout}{r_mut.stderr}")

    def test_placement_and_moved_planted_faults(self):
        """D07 T01 s37: baseline passes and planted faults in clamping, DPI scaling, initial open, normal-rect, and move suppression fail."""
        if not _windows_host_available():
            self.skipTest("needs Windows host")
        cc = str(_pinned_cc())
        with tempfile.TemporaryDirectory(prefix="im_pl37_mut_") as tmp_str:
            tmp = Path(tmp_str)
            cflags = ["-std=c23", "-O2", "-fno-builtin", "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00", "-DNTDDI_VERSION=0x0A000002",
                      f"-I{ROOT / 'include'}", f"-I{ROOT / 'src'}", f"-I{ROOT / 'ui'}"]
            base_srcs = [
                ("appearance", ROOT / "src/appearance.c"),
                ("settings", ROOT / "src/settings.c"),
                ("pointer", ROOT / "src/pointer.c"),
                ("popup", ROOT / "src/popup.c"),
                ("host", ROOT / "src/host.c"),
                ("start", ROOT / "src/start.c"),
                ("mem", ROOT / "src/mem.c"),
                ("chkstk", ROOT / "src/chkstk.S"),
                ("file", ROOT / "src/file.c"),
                ("text", ROOT / "src/text.c"),
                ("fixture", ROOT / "tests/fixtures/test_windows.c"),
            ]
            base_objs = []
            for name, src in base_srcs:
                obj = tmp / f"{name}.o"
                cmd = [cc, "-c", str(src), "-o", str(obj)] if src.suffix == ".S" else [cc, *cflags, "-c", str(src), "-o", str(obj)]
                r = _run_kill_tree(cmd, timeout=300)
                self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
                base_objs.append(str(obj))
            ui_libs = _ui_static_libs()
            win_orig = (ROOT / "src/window.c").read_text(encoding="utf-8")

            def build_and_run(tag, src_text):
                c_path = tmp / f"window_{tag}.c"
                o_path = tmp / f"window_{tag}.o"
                exe_path = tmp / f"test_pl37_{tag}.exe"
                c_path.write_text(src_text, encoding="utf-8")
                r_c = _run_kill_tree([cc, *cflags, "-c", str(c_path), "-o", str(o_path)], timeout=300)
                self.assertEqual(r_c.returncode, 0, f"{tag} compile failed: {r_c.stderr}{r_c.stdout}")
                r_l = _run_kill_tree([
                    cc, "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,console",
                    str(o_path), *base_objs, *ui_libs,
                    "-lkernel32", "-luser32", "-lgdi32", "-o", str(exe_path),
                ], timeout=300)
                self.assertEqual(r_l.returncode, 0, f"{tag} link failed: {r_l.stderr}{r_l.stdout}")
                return _run_kill_tree([str(exe_path), "--only-placement"], timeout=300)

            r_base = build_and_run("base", win_orig)
            self.assertEqual(r_base.returncode, 0, f"baseline failed rc={r_base.returncode}: {r_base.stdout}{r_base.stderr}")

            mutations = [
                (
                    "drop_initial_placement_open",
                    "    if (!monitor && !preview && window->has_initial_placement && placement_is_valid(&window->initial_placement)) {",
                    "    if (false && !monitor && !preview && window->has_initial_placement && placement_is_valid(&window->initial_placement)) {",
                ),
                (
                    "drop_dpi_scaling",
                    "    if (req->dpi > 0 && eff_dpi > 0 && req->dpi != eff_dpi) {",
                    "    if (false && req->dpi > 0 && eff_dpi > 0 && req->dpi != eff_dpi) {",
                ),
                (
                    "drop_right_edge_clamp",
                    "    if (left + w > (int64_t)work->right) left = (int64_t)work->right - w;",
                    "    /* right edge clamp omitted */",
                ),
                (
                    "drop_drag_suppression",
                    "    if (st->in_size_move || st->opening || st->settling ||",
                    "    if (st->opening || st->settling ||",
                ),
                (
                    "drop_minimized_state_normalize",
                    "    out->state = (req->state == IM_WINDOW_MINIMIZED) ? IM_WINDOW_NORMAL : req->state;",
                    "    out->state = req->state;",
                ),
                (
                    "drop_normal_rect_preserve_when_max",
                    "    if (cur_state == IM_WINDOW_NORMAL) {",
                    "    if (true || cur_state == IM_WINDOW_NORMAL) {",
                ),
            ]
            for tag, old, new in mutations:
                mut = win_orig.replace(old, new, 1)
                self.assertNotEqual(mut, win_orig, f"mutation anchor not found for {tag}")
                r_mut = build_and_run(tag, mut)
                self.assertEqual(r_mut.returncode, 17, f"mutation {tag} must fail rc=17, got {r_mut.returncode}: {r_mut.stdout}{r_mut.stderr}")


if __name__ == "__main__":
    unittest.main()
