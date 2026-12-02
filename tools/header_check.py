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
    "DWORD_PTR", "ULONG_PTR", "UINT_PTR", "INT_PTR", "LONG_PTR", "SIZE_T", "SSIZE_T",
    "LPCWSTR", "LPWSTR", "LPCSTR", "LPSTR", "LPCTSTR", "LPTSTR", "LPCVOID", "LPVOID", "PVOID",
    "HANDLE", "HWND", "HCURSOR", "HDC", "HINSTANCE", "HMODULE", "HFONT", "HBITMAP", "HBRUSH",
    "HPEN", "HICON", "HRGN", "HMENU", "HPALETTE", "HGLOBAL", "HLOCAL", "HRSRC", "HKEY",
    "HMONITOR", "HHOOK", "HDWP", "HWINEVENTHOOK", "HGDIOBJ", "HTHEME", "HIMAGELIST", "HRAWINPUT",
    "HWND__", "HICON__", "HDC__", "HINSTANCE__", "HMENU__", "HBRUSH__", "HFONT__", "HBITMAP__",
    "HRGN__", "HPEN__", "HPALETTE__", "HMONITOR__", "HHOOK__", "HKEY__",
    "GUID", "IID", "CLSID", "UUID", "REFGUID", "REFIID", "REFCLSID", "LARGE_INTEGER", "ULARGE_INTEGER",
    "RECT", "tagRECT", "POINT", "tagPOINT", "SIZE", "tagSIZE", "MSG", "tagMSG", "PAINTSTRUCT",
    "WNDCLASSEXW", "WNDCLASSW", "CREATESTRUCTW",
    "BITMAPINFO", "BITMAPINFOHEADER", "CRITICAL_SECTION", "SRWLOCK", "CONDITION_VARIABLE",
    "SECURITY_ATTRIBUTES", "OVERLAPPED", "FILETIME", "SYSTEMTIME", "WIN32_FIND_DATAW",
    "IUnknown", "IDispatch", "IStream", "ISequentialStream", "IPersist", "IMoniker", "IBindCtx",
    "IEnumUnknown", "IClassFactory", "IMalloc", "IDataObject", "IDropTarget", "IDropSource",
})

_DECL_KINDS = frozenset({
    "FunctionDecl", "ParmVarDecl", "FieldDecl", "TypedefDecl", "TypeAliasDecl",
    "RecordDecl", "CXXRecordDecl", "CXXMethodDecl", "CXXConversionDecl",
    "TemplateTypeParmDecl", "NonTypeTemplateParmDecl", "VarDecl",
})

_FUNC_DECL_KINDS = frozenset({"FunctionDecl", "CXXMethodDecl", "CXXConversionDecl"})

# Only accept the SDK's own IM_MEMORY / IM_CONTEXT markers preserved by Clang's macro-attributed type.
_MARKER_ATTR_RE = re.compile(r"\b(?:IM_MEMORY|IM_CONTEXT)\b")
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
    "intmax_t", "uintmax_t", "nullptr_t", "FILE", "fpos_t", "time_t", "clock_t", "div_t", "ldiv_t", "lldiv_t",
    "IM_MEMORY", "IM_CONTEXT",
})
_TYPE_TOK_RE = re.compile(r"(?:::)?[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*|\*|[()\[\],;]")

# Shipping compile definitions from cmake/ImpossibleSDK.cmake so #ifdef UNICODE etc. branches are checked.
_SHIPPING_DEFINES = (
    "-DUNICODE",
    "-D_UNICODE",
    "-DWIN32_LEAN_AND_MEAN",
    "-DNOMINMAX",
    "-DWINVER=0x0A00",
    "-D_WIN32_WINNT=0x0A00",
)


class HeaderCheckError(Exception):
    """Raised when an exported header violates the Windows-type or untyped-pointer contract."""


@functools.lru_cache(maxsize=4096)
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
    """Extract Windows handle, tag, typedef, and COM interface names from pinned MinGW SDK headers."""
    names = set(_CORE_WIN_TYPES)
    pat_handle = re.compile(r"\bDECLARE_HANDLE\s*\(\s*(H[A-Z][A-Za-z0-9_]*)\s*\)")
    pat_iface = re.compile(
        r"\b(?:DECLARE_INTERFACE_?|MIDL_INTERFACE)\s*\(\s*(?:\"[^\"]*\"\s*\)\s*(?:struct|class)\s+)?(I[A-Z][A-Za-z0-9_]*)"
    )
    pat_struct_iface = re.compile(r"\b(?:interface|struct)\s+(I[A-Z][A-Za-z0-9_]{2,}|tag[A-Z][A-Za-z0-9_]+|_[A-Z][A-Z0-9_]{2,})\b")
    pat_typedef = re.compile(r"\btypedef\b[^;{}]*?\b([A-Za-z_][A-Za-z0-9_]{2,})\s*;")
    for inc_dir in _mingw_include_dirs():
        base = Path(inc_dir)
        for hdr in sorted(base.glob("*.h")):
            lname = hdr.name.lower()
            if lname in check_parts.FREESTANDING_HEADERS:
                continue
            try:
                text = hdr.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            names.update(pat_handle.findall(text))
            names.update(pat_iface.findall(text))
            names.update(pat_struct_iface.findall(text))
            # Collect Windows/Win32/COM/CRT typedefs from Windows SDK headers (uppercase or leading-underscore names).
            for nm in pat_typedef.findall(text):
                if nm in _BUILTIN_WORDS or nm in _QUAL_WORDS or nm.startswith(("im_", "IM_")):
                    continue
                if nm.isupper() or nm.startswith(("_", "LP", "PC", "PFN", "ID3D", "IDXGI", "ID2D", "IDWrite", "IWIC")):
                    names.add(nm)
    names -= _BUILTIN_WORDS
    names -= _QUAL_WORDS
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


def _resolve_include_like_clang(cur, kind, inc, inc_dirs, root):
    """Resolve an #include directive using only Clang's search path (cur.parent for quoted, inc_dirs for both)."""
    search = ([cur.parent] if kind == '"' else []) + [Path(d) for d in inc_dirs]
    for d in search:
        cand = (d / inc).resolve()
        if cand.is_file() and check_parts.is_within(cand, root):
            return cand
    return None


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
        try:
            includes = check_parts._scan_file_includes(cur, root, check_parts.INCLUDE_DIRECTIVE_RE)
        except check_parts.PartsError as err:
            raise HeaderCheckError(str(err)) from err
        for lineno, kind, inc, _ in includes:
            target = _resolve_include_like_clang(cur, kind, inc, inc_dirs, root)
            if target is not None:
                if target not in seen:
                    stack.append(target)
                continue
            if kind == "<" and inc in check_parts.FREESTANDING_HEADERS:
                continue
            raise HeaderCheckError(
                f"{rel}:{lineno}: exported header must not include non-freestanding external header <{inc}>"
            )
    return sorted(seen)


def _lookup_scoped_alias(tok, scope, typedef_map):
    """Resolve a C/C++ typedef or using-alias token with namespace/record scope awareness."""
    if "::" in tok:
        key = tuple(p for p in tok.split("::") if p)
        return typedef_map.get(key)
    for i in range(len(scope), -1, -1):
        val = typedef_map.get(scope[:i] + (tok,))
        if val is not None:
            return val
    return None


def _expand_type_aliases(type_str, typedef_map, scope=(), depth=0, seen=None):
    """Recursively expand scoped typedef/using aliases in a Clang qualType string while preserving markers."""
    if not type_str or depth > 12:
        return type_str
    seen = seen or set()
    toks = _TYPE_TOK_RE.findall(type_str)
    out = []
    changed = False
    for tok in toks:
        if tok in _BUILTIN_WORDS or tok in _QUAL_WORDS or tok in seen:
            out.append(tok)
            continue
        target = _lookup_scoped_alias(tok, scope, typedef_map)
        if target is not None:
            target_qt, target_scope = target
            expanded = _expand_type_aliases(target_qt, typedef_map, target_scope, depth + 1, seen | {tok})
            out.append(expanded)
            changed = True
        else:
            out.append(tok)
    if not changed:
        return type_str
    return " ".join(out)


def _find_unmarked_void_ptr(type_str):
    """Return True if type_str contains any 'void ... *' lacking IM_MEMORY or IM_CONTEXT."""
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
        leaf = tok.rsplit("::", 1)[-1]
        if leaf in win_names:
            return leaf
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


def _rel_if_in_repo(raw_file, norm_file, root, root_norm):
    """Return POSIX relative path if norm_file is inside root_norm (and not exempt libc++), else None."""
    if not norm_file or not (norm_file == root_norm or norm_file.startswith(root_norm + os.sep)):
        return None
    try:
        rel = Path(raw_file).resolve().relative_to(root).as_posix()
    except ValueError:
        return None
    if check_parts._is_exempt_cxx_header(rel):
        return None
    return rel


def _check_ast_for_header(ast_root, target_norm, target_rel, root, root_norm, mingw_dirs, win_names):
    """Walk the Clang JSON AST in dump order and validate all repo declarations exposed by target_norm."""
    loc_state = {"file": None, "line": 0}
    typedef_map = {}
    win_decl_ids = set()
    ast_win_names = set()
    target_decls = []
    rel_cache = {}

    def collect(node, scope=()):
        if not isinstance(node, dict):
            return
        raw_file, line = _resolve_node_loc(node, loc_state)
        norm_file = _norm_path(raw_file) if raw_file and not raw_file.startswith("<") else None
        kind = node.get("kind", "")
        nid = node.get("id")
        name = node.get("name") or ""
        if _is_mingw_non_freestanding(norm_file, mingw_dirs) and name not in _BUILTIN_WORDS:
            if nid:
                win_decl_ids.add(nid)
            if name and kind in ("TypedefDecl", "TypeAliasDecl", "RecordDecl", "CXXRecordDecl", "EnumDecl"):
                ast_win_names.add(name)
        if kind in ("TypedefDecl", "TypeAliasDecl"):
            tinfo = node.get("type") or {}
            qt = tinfo.get("qualType", "")
            if name and qt and name not in _BUILTIN_WORDS:
                typedef_map[scope + (name,)] = (qt, scope)

        rel = None
        if norm_file is not None:
            if norm_file not in rel_cache:
                rel_cache[norm_file] = _rel_if_in_repo(raw_file, norm_file, root, root_norm)
            rel = rel_cache[norm_file]

        child_scope = scope + (name,) if kind in ("NamespaceDecl", "RecordDecl", "CXXRecordDecl") and name else scope

        # For function declarations, visit ParmVarDecl children before the enclosing FunctionDecl so a
        # bad parameter on a later line reports the parameter's exact file:line rather than the prototype's line 1.
        is_func = kind in _FUNC_DECL_KINDS
        if rel is not None and kind in _DECL_KINDS and not is_func:
            target_decls.append((kind, name, line, node, rel, scope))
        for child in node.get("inner", ()):
            collect(child, child_scope)
        if rel is not None and is_func:
            target_decls.append((kind, name, line, node, rel, scope))

    collect(ast_root)

    eff_win_names = win_names | ast_win_names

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

    def check_type_info(tinfo, rel, line, decl_name, scope):
        raw_qt = tinfo.get("qualType", "")
        desug_qt = tinfo.get("desugaredQualType", "")
        exp_qt = _expand_type_aliases(raw_qt, typedef_map, scope)
        exp_desug = _expand_type_aliases(desug_qt, typedef_map, scope) if desug_qt else ""

        for ts in (raw_qt, desug_qt, exp_qt, exp_desug):
            win_tok = _find_windows_type_token(ts, eff_win_names)
            if win_tok:
                raise HeaderCheckError(
                    f"{rel}:{line}: declaration {decl_name!r} exposes Windows/COM type {win_tok!r} in {raw_qt!r}"
                )

        if _find_unmarked_void_ptr(raw_qt) or _find_unmarked_void_ptr(exp_qt) or (
            exp_desug and _find_unmarked_void_ptr(exp_desug)
        ):
            raise HeaderCheckError(
                f"{rel}:{line}: declaration {decl_name!r} exposes unmarked 'void *' in {raw_qt!r} "
                f"(mark with IM_MEMORY or IM_CONTEXT)"
            )

    for kind, name, line, node, rel, scope in target_decls:
        if kind in ("RecordDecl", "CXXRecordDecl"):
            if name in eff_win_names:
                raise HeaderCheckError(
                    f"{rel}:{line}: exported header must not declare Windows/COM type {name!r}"
                )
            continue
        if kind in ("TypedefDecl", "TypeAliasDecl") and name in eff_win_names:
            raise HeaderCheckError(
                f"{rel}:{line}: exported header must not declare Windows/COM type {name!r}"
            )
        if kind == "TemplateTypeParmDecl":
            default_arg = node.get("defaultArg")
            if isinstance(default_arg, dict) and isinstance(default_arg.get("type"), dict):
                check_type_info(default_arg["type"], rel, line, name or "template parameter", scope)
            continue

        tinfo = node.get("type") or {}
        check_type_info(tinfo, rel, line, name, scope)
        check_referenced_win_ids(node, rel, line, name)

    return sum(1 for _, _, _, _, rel, _ in target_decls if rel == target_rel)


def _extract_clang_error_loc(stderr, rel):
    """Extract the first compiler error's line number (if in stderr) for accurate parse diagnostics."""
    for ln in stderr.splitlines():
        if "error:" in ln:
            m = re.search(r":(\d+):\d+:\s*error:\s*(.+)$", ln)
            if m:
                return int(m.group(1)), m.group(2).strip()
            return 1, ln.strip()
    first = (stderr.strip().splitlines() or ["clang failed"])[0]
    return 1, first


def _run_clang_ast(compiler, lang, std_flag, extra_flags, header_path, inc_dirs, rel):
    """Compile an include-wrapper TU for header_path and return the parsed Clang JSON AST."""
    wrapper = f'#include "{Path(header_path).resolve().as_posix()}"\n'
    cmd = [
        str(compiler),
        std_flag,
        *extra_flags,
        *_SHIPPING_DEFINES,
        "-DIM_MEMORY=__attribute__((noderef))",
        "-DIM_CONTEXT=__attribute__((noderef))",
        "-Wno-noderef",
        "-Wno-incompatible-library-redeclaration",
        "-Wno-unused-function",
        "-Xclang", "-ast-dump=json",
        "-fsyntax-only",
        "-x", lang,
        *(f"-I{d}" for d in inc_dirs),
        "-",
    ]
    res = subprocess.run(cmd, input=wrapper, text=True, encoding="utf-8", errors="replace", capture_output=True)
    if res.returncode != 0:
        err_line, msg = _extract_clang_error_loc(res.stderr, rel)
        raise HeaderCheckError(f"{rel}:{err_line}: failed {lang} header parse: {msg}")
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError as err:
        raise HeaderCheckError(f"{rel}:1: invalid Clang JSON AST output: {err}") from err


def check_one_header(header_path, root, inc_dirs=None, *, check_cxx=True):
    """Check a single exported header in C23 freestanding (for .h) and C++23, returning declaration count."""
    root = Path(root).resolve()
    root_norm = _norm_path(root)
    hp = Path(header_path).resolve()
    rel = hp.relative_to(root).as_posix()
    target_norm = _norm_path(hp)
    inc_dirs = list(inc_dirs) if inc_dirs is not None else [d for d in (root / "include", hp.parent) if d.is_dir()]

    win_names = _mingw_windows_type_names()

    # 1. Static include-edge check using Clang's exact include search rules.
    included_repo_headers = _check_header_includes(hp, root, inc_dirs)

    # 2. Unused #define macro body check across the header and every repo header it includes.
    accum_void_aliases = set()
    try:
        for hdr in included_repo_headers:
            hrel = hdr.relative_to(root).as_posix()
            if check_parts._is_exempt_cxx_header(hrel):
                continue
            accum_void_aliases |= check_parts.check_header_macro_markers(
                hdr, root, extra_void_aliases=accum_void_aliases, win_names=win_names
            )
    except check_parts.PartsError as err:
        raise HeaderCheckError(str(err)) from err

    cc, cxx = _pinned_compilers()
    mingw_dirs = _mingw_include_dirs()
    total_decls = 0

    # 3. C23 freestanding AST check (matching shipping build) for .h headers.
    if hp.suffix.lower() == ".h":
        ast_c = _run_clang_ast(cc, "c", "-std=c23", ["-ffreestanding"], hp, inc_dirs, rel)
        total_decls += _check_ast_for_header(ast_c, target_norm, rel, root, root_norm, mingw_dirs, win_names)

    # 4. C++23 AST check for shared .h, .hpp, .hh, .hxx, and extensionless headers.
    if check_cxx or hp.suffix.lower() != ".h":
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
    if not items:
        raise HeaderCheckError(f"{root}: no exported headers discovered")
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
