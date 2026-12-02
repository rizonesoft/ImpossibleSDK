#!/usr/bin/env python3
"""Check every exported header via the pinned Clang JSON AST for Windows types and unmarked void *.

    python3 tools/header_check.py [--root DIR] [--manifest parts.json] [--list]
"""
import argparse
import functools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import bootstrap
import check_parts

# Core Windows SDK scalar, struct, handle, and COM interface names that must never appear in exported headers.
_CORE_WIN_TYPES = frozenset({
    "BOOL", "BYTE", "WORD", "DWORD", "QWORD", "UINT", "ULONG", "LONG", "SHORT", "USHORT",
    "WPARAM", "LPARAM", "LRESULT", "HRESULT", "NTSTATUS", "LSTATUS", "ATOM", "COLORREF",
    "LPCWSTR", "LPWSTR", "LPCSTR", "LPSTR", "LPCTSTR", "LPTSTR", "LPCVOID", "LPVOID", "PVOID",
    "HANDLE", "HWND", "HCURSOR", "HDC", "HINSTANCE", "HMODULE", "HFONT", "HBITMAP", "HBRUSH",
    "HPEN", "HICON", "HRGN", "HMENU", "HPALETTE", "HGLOBAL", "HLOCAL", "HRSRC", "HKEY",
    "HMONITOR", "HHOOK", "HDWP", "HWINEVENTHOOK", "HGDIOBJ", "HTHEME", "HIMAGELIST", "HRAWINPUT",
    "HWND__", "HICON__", "HDC__", "HINSTANCE__", "HMENU__", "HBRUSH__", "HFONT__", "HBITMAP__",
    "HRGN__", "HPEN__", "HPALETTE__", "HMONITOR__", "HHOOK__", "HKEY__",
    "GUID", "IID", "CLSID", "UUID", "REFGUID", "REFIID", "REFCLSID", "LARGE_INTEGER", "ULARGE_INTEGER",
    "RECT", "POINT", "SIZE", "MSG", "PAINTSTRUCT", "WNDCLASSEXW", "WNDCLASSW", "CREATESTRUCTW",
    "BITMAPINFO", "BITMAPINFOHEADER", "CRITICAL_SECTION", "SRWLOCK", "CONDITION_VARIABLE",
    "SECURITY_ATTRIBUTES", "OVERLAPPED", "FILETIME", "SYSTEMTIME", "WIN32_FIND_DATAW",
    "IUnknown", "IDispatch", "IStream", "ISequentialStream", "IPersist", "IMoniker", "IBindCtx",
    "IEnumUnknown", "IClassFactory", "IMalloc", "IDataObject", "IDropTarget", "IDropSource",
})

_DECL_KINDS = frozenset({
    "FunctionDecl", "ParmVarDecl", "FieldDecl", "TypedefDecl", "TypeAliasDecl",
    "RecordDecl", "CXXRecordDecl", "CXXMethodDecl", "VarDecl",
})

_MARKER_ATTR_RE = re.compile(
    r"(?:\bIM_MEMORY\b|\bIM_CONTEXT\b|__attribute__\s*\(\(\s*address_space\s*\(\s*10[12]\s*\)\s*\)\))"
)
_QUAL_WORDS = frozenset({
    "const", "volatile", "restrict", "_Atomic", "__restrict", "__restrict__",
    "struct", "union", "enum", "class",
})
_BUILTIN_WORDS = frozenset({
    "void", "char", "short", "int", "long", "signed", "unsigned", "float", "double",
    "bool", "_Bool", "wchar_t", "char8_t", "char16_t", "char32_t", "va_list", "__gnuc_va_list",
    "size_t", "ssize_t", "ptrdiff_t", "intptr_t", "uintptr_t", "max_align_t",
    "int8_t", "int16_t", "int32_t", "int64_t", "uint8_t", "uint16_t", "uint32_t", "uint64_t",
    "int_least8_t", "int_least16_t", "int_least32_t", "int_least64_t",
    "uint_least8_t", "uint_least16_t", "uint_least32_t", "uint_least64_t",
    "int_fast8_t", "int_fast16_t", "int_fast32_t", "int_fast64_t",
    "uint_fast8_t", "uint_fast16_t", "uint_fast32_t", "uint_fast64_t",
    "intmax_t", "uintmax_t",
    "IM_MEMORY", "IM_CONTEXT", "__attribute__", "address_space",
})
_TYPE_TOK_RE = re.compile(r"__attribute__\s*\(\(\s*address_space\s*\(\s*10[12]\s*\)\s*\)\)|[A-Za-z_][A-Za-z0-9_]*|\*|[()\[\],;]")


class HeaderCheckError(Exception):
    """Raised when an exported header violates the Windows-type or untyped-pointer contract."""


def _norm_path(p):
    return os.path.normcase(os.path.realpath(str(p)))


def _pinned_llvm():
    part = next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")
    return bootstrap.home(part)


def _pinned_compilers():
    llvm = _pinned_llvm()
    suf = ".exe" if os.name == "nt" else ""
    return (
        llvm / f"bin/x86_64-w64-mingw32-clang{suf}",
        llvm / f"bin/x86_64-w64-mingw32-clang++{suf}",
    )


def _mingw_include_dirs():
    llvm = _pinned_llvm()
    dirs = []
    for rel in ("x86_64-w64-mingw32/include", "include"):
        d = llvm / rel
        if d.is_dir():
            dirs.append(_norm_path(d))
    return tuple(dirs)


@functools.lru_cache(maxsize=1)
def _mingw_windows_type_names():
    """Extract Windows handle and COM interface names from the pinned MinGW SDK headers."""
    names = set(_CORE_WIN_TYPES)
    pat_handle = re.compile(r"\bDECLARE_HANDLE\s*\(\s*(H[A-Z][A-Za-z0-9_]*)\s*\)")
    pat_iface = re.compile(r"\b(?:DECLARE_INTERFACE_?|MIDL_INTERFACE)\s*\(\s*(?:\"[^\"]*\"\s*\)\s*(?:struct|class)\s+)?(I[A-Z][A-Za-z0-9_]*)")
    pat_struct_iface = re.compile(r"\b(?:interface|struct)\s+(I[A-Z][A-Za-z0-9_]{2,})\b")
    for inc_dir in _mingw_include_dirs():
        base = Path(inc_dir)
        for hdr in sorted(base.glob("*.h")):
            if hdr.name.lower() in check_parts.FREESTANDING_HEADERS:
                continue
            try:
                text = hdr.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            names.update(pat_handle.findall(text))
            names.update(pat_iface.findall(text))
            if hdr.name.lower().startswith(("d3d", "dxgi", "d2d", "dwrite", "dcomp", "objidl", "unknwn", "wincodec", "shobj", "combase", "ocidl", "oleidl")):
                names.update(pat_struct_iface.findall(text))
    return frozenset(names)


def _is_mingw_non_freestanding(norm_file, mingw_dirs):
    if not norm_file:
        return False
    for d in mingw_dirs:
        if norm_file == d or norm_file.startswith(d + os.sep):
            name = os.path.basename(norm_file).lower()
            if name in check_parts.FREESTANDING_HEADERS:
                return False
            return True
    return False


def _check_header_includes(header_path, root, inc_dirs):
    """Reject any non-freestanding external header included directly or transitively by an exported header."""
    root = Path(root).resolve()
    seen = set()
    stack = [Path(header_path).resolve()]
    while stack:
        cur = stack.pop()
        if cur in seen or not cur.is_file():
            continue
        seen.add(cur)
        rel = cur.relative_to(root).as_posix()
        for lineno, kind, inc, target in check_parts._scan_file_includes(cur, root, check_parts.INCLUDE_DIRECTIVE_RE):
            if target is None:
                for d in inc_dirs:
                    cand = (Path(d) / inc).resolve()
                    if cand.is_file() and check_parts.is_within(cand, root):
                        target = cand
                        break
            if target is not None:
                if target not in seen:
                    stack.append(target)
                continue
            if kind == "<" and inc in check_parts.FREESTANDING_HEADERS:
                continue
            raise HeaderCheckError(
                f"{rel}:{lineno}: exported header must not include non-freestanding external header <{inc}>"
            )


def _expand_type_aliases(type_str, typedef_map, depth=0, seen=None):
    """Recursively expand typedef/using aliases in a Clang qualType string while preserving markers."""
    if not type_str or depth > 12:
        return type_str
    seen = seen or set()
    toks = _TYPE_TOK_RE.findall(type_str)
    out = []
    changed = False
    for tok in toks:
        if tok in typedef_map and tok not in seen and tok not in _BUILTIN_WORDS:
            target = typedef_map[tok]
            expanded = _expand_type_aliases(target, typedef_map, depth + 1, seen | {tok})
            out.append(expanded)
            changed = True
        else:
            out.append(tok)
    if not changed:
        return type_str
    return " ".join(out)


def _find_unmarked_void_ptr(type_str):
    """Return True if type_str contains any 'void ... *' lacking IM_MEMORY/IM_CONTEXT/address_space(101/102)."""
    if "void" not in type_str or "*" not in type_str:
        return False
    toks = _TYPE_TOK_RE.findall(type_str)
    n = len(toks)
    for i, tok in enumerate(toks):
        if tok != "void":
            continue
        j = i + 1
        marked = False
        while j < n and (toks[j] in _QUAL_WORDS or _MARKER_ATTR_RE.fullmatch(toks[j])):
            if _MARKER_ATTR_RE.fullmatch(toks[j]):
                marked = True
            j += 1
        if j >= n or toks[j] != "*":
            continue
        k = i - 1
        while k >= 0 and (toks[k] in _QUAL_WORDS or _MARKER_ATTR_RE.fullmatch(toks[k])):
            if _MARKER_ATTR_RE.fullmatch(toks[k]):
                marked = True
            k -= 1
        if not marked:
            return True
    return False


def _find_windows_type_token(type_str, win_names):
    """Return the first forbidden Windows/COM type name in type_str, or None."""
    if not type_str:
        return None
    for tok in _TYPE_TOK_RE.findall(type_str):
        if tok in win_names:
            return tok
    return None


def _advance_loc_obj(obj, loc_state):
    """Advance loc_state in Clang JSONNodeDumper order (spellingLoc then expansionLoc, or plain loc)."""
    if not isinstance(obj, dict) or not obj:
        return loc_state["file"], loc_state["line"]
    if "spellingLoc" in obj or "expansionLoc" in obj:
        sp = obj.get("spellingLoc")
        if isinstance(sp, dict):
            if sp.get("file"):
                loc_state["file"] = sp["file"]
            if isinstance(sp.get("line"), int):
                loc_state["line"] = sp["line"]
        ex = obj.get("expansionLoc")
        if isinstance(ex, dict):
            if ex.get("file"):
                loc_state["file"] = ex["file"]
            if isinstance(ex.get("line"), int):
                loc_state["line"] = ex["line"]
        return loc_state["file"], loc_state["line"]
    if obj.get("file"):
        loc_state["file"] = obj["file"]
    if isinstance(obj.get("line"), int):
        loc_state["line"] = obj["line"]
    return loc_state["file"], loc_state["line"]


def _resolve_node_loc(node, loc_state):
    """Return (file, line) for an AST node and advance loc_state through loc and range in Clang dump order."""
    # Clang JSONNodeDumper emits loc, then range.begin, then range.end, updating a single
    # (LastLocFilename, LastLocLine) cursor across every SourceLocation in dump order.
    file_path, line = _advance_loc_obj(node.get("loc"), loc_state)
    rng = node.get("range")
    if isinstance(rng, dict):
        _advance_loc_obj(rng.get("begin"), loc_state)
        _advance_loc_obj(rng.get("end"), loc_state)
    return file_path, line


def _check_ast_for_header(ast_root, target_norm, target_rel, root, root_norm, mingw_dirs, win_names):
    """Walk the Clang JSON AST in dump order and validate all declarations belonging to target_norm."""
    loc_state = {"file": None, "line": 0}
    typedef_map = {}
    win_decl_ids = set()
    target_decls = []

    def collect(node):
        if not isinstance(node, dict):
            return
        raw_file, line = _resolve_node_loc(node, loc_state)
        norm_file = _norm_path(raw_file) if raw_file and not raw_file.startswith("<") else None
        kind = node.get("kind", "")
        nid = node.get("id")
        if _is_mingw_non_freestanding(norm_file, mingw_dirs) and nid and (node.get("name") or "") not in _BUILTIN_WORDS:
            win_decl_ids.add(nid)
        if kind in ("TypedefDecl", "TypeAliasDecl"):
            name = node.get("name")
            tinfo = node.get("type") or {}
            qt = tinfo.get("qualType", "")
            if name and qt and name not in _BUILTIN_WORDS:
                typedef_map[name] = qt
        if norm_file == target_norm and kind in _DECL_KINDS:
            target_decls.append((kind, node.get("name") or "", line, node))
        for child in node.get("inner", ()):
            collect(child)

    collect(ast_root)

    def check_referenced_win_ids(node, rel, line, decl_name):
        if not isinstance(node, dict):
            return
        for key in ("decl", "ownedTagDecl"):
            ref = node.get(key)
            if isinstance(ref, dict) and ref.get("id") in win_decl_ids:
                raise HeaderCheckError(
                    f"{rel}:{line}: declaration {decl_name!r} uses Windows-header type {ref.get('name', '?')!r}"
                )
        for child in node.get("inner", ()):
            if isinstance(child, dict) and child.get("kind") not in _DECL_KINDS:
                check_referenced_win_ids(child, rel, line, decl_name)

    for kind, name, line, node in target_decls:
        if kind in ("RecordDecl", "CXXRecordDecl"):
            # Reject forward/complete declarations of Windows/COM types such as 'struct IStream;' or 'struct HWND__;'.
            if name in win_names:
                raise HeaderCheckError(
                    f"{target_rel}:{line}: exported header must not declare Windows/COM type {name!r}"
                )
            continue
        if kind in ("TypedefDecl", "TypeAliasDecl") and name in win_names:
            raise HeaderCheckError(
                f"{target_rel}:{line}: exported header must not declare Windows/COM type {name!r}"
            )
        tinfo = node.get("type") or {}
        raw_qt = tinfo.get("qualType", "")
        desug_qt = tinfo.get("desugaredQualType", "")
        exp_qt = _expand_type_aliases(raw_qt, typedef_map)
        exp_desug = _expand_type_aliases(desug_qt, typedef_map) if desug_qt else ""

        for ts in (raw_qt, desug_qt, exp_qt, exp_desug):
            win_tok = _find_windows_type_token(ts, win_names)
            if win_tok:
                raise HeaderCheckError(
                    f"{target_rel}:{line}: declaration {name!r} exposes Windows/COM type {win_tok!r} in {raw_qt!r}"
                )
        check_referenced_win_ids(node, target_rel, line, name)

        # Check unmarked void * across both raw qualType and recursively alias-expanded type.
        if _find_unmarked_void_ptr(raw_qt) or _find_unmarked_void_ptr(exp_qt) or (
            exp_desug and _find_unmarked_void_ptr(exp_desug)
        ):
            raise HeaderCheckError(
                f"{target_rel}:{line}: declaration {name!r} exposes unmarked 'void *' in {raw_qt!r} "
                f"(mark with IM_MEMORY or IM_CONTEXT)"
            )

    return len(target_decls)


def _run_clang_ast(compiler, lang, std_flag, extra_flags, header_path, inc_dirs, rel):
    """Compile an include-wrapper TU for header_path and return the parsed Clang JSON AST."""
    wrapper = f'#include "{Path(header_path).resolve().as_posix()}"\n'
    cmd = [
        str(compiler),
        std_flag,
        *extra_flags,
        "-DIM_MEMORY=__attribute__((address_space(101)))",
        "-DIM_CONTEXT=__attribute__((address_space(102)))",
        "-Wno-incompatible-library-redeclaration",
        "-Wno-unused-function",
        "-Xclang", "-ast-dump=json",
        "-fsyntax-only",
        "-x", lang,
        *(f"-I{d}" for d in inc_dirs),
        "-",
    ]
    res = subprocess.run(cmd, input=wrapper, text=True, capture_output=True)
    if res.returncode != 0:
        first_err = next(
            (ln.strip() for ln in res.stderr.splitlines() if "error:" in ln),
            (res.stderr.strip().splitlines() or ["clang failed"])[0],
        )
        raise HeaderCheckError(f"{rel}:1: failed {lang} header parse: {first_err}")
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError as err:
        raise HeaderCheckError(f"{rel}:1: invalid Clang JSON AST output: {err}") from err


def check_one_header(header_path, root, inc_dirs=None, *, check_cxx=True):
    """Check a single exported header in C11 (for .h) and C++23, returning declaration count."""
    root = Path(root).resolve()
    root_norm = _norm_path(root)
    hp = Path(header_path).resolve()
    rel = hp.relative_to(root).as_posix()
    target_norm = _norm_path(hp)
    inc_dirs = list(inc_dirs) if inc_dirs is not None else [d for d in (root / "include", hp.parent) if d.is_dir()]

    # 1. Static include-edge check (catches <windows.h> etc. even if header emits no declarations).
    _check_header_includes(hp, root, inc_dirs)
    # 2. Unused #define macro body marker check (macros not instantiated in the header itself).
    try:
        check_parts.check_header_macro_markers(hp, root)
    except check_parts.PartsError as err:
        raise HeaderCheckError(str(err)) from err

    cc, cxx = _pinned_compilers()
    mingw_dirs = _mingw_include_dirs()
    win_names = _mingw_windows_type_names()
    total_decls = 0

    # 3. C11 freestanding AST check for .h headers.
    if hp.suffix.lower() == ".h":
        ast_c = _run_clang_ast(cc, "c", "-std=c11", ["-ffreestanding"], hp, inc_dirs, rel)
        total_decls += _check_ast_for_header(ast_c, target_norm, rel, root, root_norm, mingw_dirs, win_names)

    # 4. C++23 AST check for shared .h and .hpp headers (catches C++-only branches, TypeAliasDecl, CXXMethodDecl).
    if check_cxx or hp.suffix.lower() == ".hpp":
        ast_cxx = _run_clang_ast(cxx, "c++", "-std=c++23", [], hp, inc_dirs, rel)
        total_decls += _check_ast_for_header(ast_cxx, target_norm, rel, root, root_norm, mingw_dirs, win_names)

    return total_decls


def check_exported_headers(root, manifest_path=None, *, list_decls=False):
    """Check every exported header discovered from include/ and parts.json."""
    root = Path(root).resolve()
    try:
        items = check_parts.exported_headers(root, manifest_path)
    except check_parts.PartsError as err:
        raise HeaderCheckError(str(err)) from err
    summary = []
    for hp, inc_dirs, owner in items:
        rel = hp.relative_to(root).as_posix()
        decls = check_one_header(hp, root, inc_dirs)
        summary.append((rel, owner, decls))
        if list_decls:
            print(f"  {rel} ({owner}): {decls} declarations ok")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root (default: SDK root)")
    parser.add_argument("--manifest", type=Path, default=None, help="parts.json path (default: <root>/parts.json)")
    parser.add_argument("--list", action="store_true", help="print each checked header and declaration count")
    args = parser.parse_args()
    try:
        summary = check_exported_headers(args.root, args.manifest, list_decls=args.list)
    except HeaderCheckError as err:
        print(f"header_check: FAIL: {err}", file=sys.stderr)
        return 1
    print(f"header_check: {len(summary)} exported headers ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
