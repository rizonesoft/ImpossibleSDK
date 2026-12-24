#!/usr/bin/env python3
"""Build the SDK and its samples with the pinned toolchain, then run the tests.

The same command works on Windows and in WSL; output goes to build/windows or
build/linux. Both build Windows programs.
"""
import argparse
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
import bootstrap
import private_desktop
import run_tests
import workers

ROOT = Path(__file__).resolve().parents[1]


def _is_sdk_root(path):
    p = Path(path).resolve()
    return p == ROOT.resolve() or (
        (p / "parts.json").is_file()
        and (p / "abi/tiers.json").is_file()
        and (p / "include/impossible/base.h").is_file()
    )


HOSTED = 4  # how many parts go side by side on a hosted runner
_NEW = 10  # seconds of a module that tests/times.json does not know yet: it still is in exactly one shard


def alone_in(path):
    """The classes of a test module that run with nothing beside them, as tools/run_tests.py takes it."""
    found, name = set(), None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("class "):
            name = re.match(r"class (\w+)", line)[1]
        elif line.startswith("    alone = "):
            found.add(name)
    return found


def seconds_of(path, took):
    """What a test module costs its shard: what runs alone its whole time, and the rest is done several at a time."""
    own, alone = {name.split(".")[1]: seconds for name, seconds in took.items() if name.split(".")[0] == path.stem}, alone_in(path)
    return sum(seconds if name in alone else seconds / HOSTED for name, seconds in own.items()) if own else _NEW


def _shard_modules(tests_dir, shard):
    """Return sorted test module names belonging to 1-based shard 'K/N', balanced by the seconds that tests/times.json holds."""
    parts = shard.split("/")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"invalid --shard {shard!r}; expected K/N (e.g. 1/4)")
    idx, total = int(parts[0]), int(parts[1])
    if total < 1 or idx < 1 or idx > total:
        raise ValueError(f"invalid --shard {shard!r}; K must be in 1..N")
    took = run_tests.times()
    load = {path.stem: seconds_of(path, took) for path in Path(tests_dir).glob("test_*.py")}
    bins, loads = [[] for _ in range(total)], [0] * total
    for name in sorted(load, key=lambda name: (-load[name], name)):
        target = min(range(total), key=lambda i: (loads[i], len(bins[i]), i))
        bins[target].append(name)
        loads[target] += load[name]
    return sorted(bins[idx - 1])


def build(source, out, test=True, definitions=None, check_headers=None, shard=None, visual_dump=False, targets=None, modules=None):
    """Configure, build and test one source folder with the pinned toolchain."""
    src_path = Path(source).resolve()
    if test:
        import pointer_rules
        moves = pointer_rules.check(src_path)
        if moves:
            raise SystemExit("\n".join(f"error: {line}" for line in moves))
    is_sdk = src_path == ROOT.resolve()
    is_sdk_tree = _is_sdk_root(src_path)
    consumed_sdk = None
    if not is_sdk_tree and definitions and definitions.get("IMPOSSIBLE_SDK_DIR"):
        cand = Path(definitions["IMPOSSIBLE_SDK_DIR"]).resolve()
        if _is_sdk_root(cand):
            consumed_sdk = cand
    boot_flags = ["--no-checkout"] if not is_sdk else []
    subprocess.run([sys.executable, str(ROOT / "tools/bootstrap.py"), *boot_flags], check=True)
    if is_sdk:  # for a program the line above has verified the same trees: it installs what does not match its pin
        subprocess.run([sys.executable, str(ROOT / "tools/bootstrap.py"), "--check", *boot_flags], check=True)
    hdr_root = src_path if is_sdk_tree else consumed_sdk
    should_check = (hdr_root is not None) if check_headers is None else bool(check_headers)
    if should_check:
        subprocess.run(
            [sys.executable, str(ROOT / "tools/header_check.py"), "--root", str(hdr_root or src_path)],
            check=True,
        )
    if is_sdk:
        subprocess.run([sys.executable, str(ROOT / "tools/source_check.py")], check=True)
    part = {p["name"]: p for p in bootstrap.components()}
    src_part = {p["name"]: p for p in bootstrap.sources()}
    exe = {name: str(bootstrap.home(p) / p["probe"]) for name, p in part.items()}
    clean_env = {k: v for k, v in os.environ.items()
                 if k.upper() not in ("CC", "CXX", "CFLAGS", "CXXFLAGS", "LDFLAGS",
                                      "CMAKE_TOOLCHAIN_FILE", "CMAKE_C_COMPILER", "CMAKE_CXX_COMPILER")}
    subprocess.run([exe["cmake"], "-S", str(source), "-B", str(out), "-G", "Ninja",
                    f"-DCMAKE_MAKE_PROGRAM={exe['ninja']}",
                    f"-DCMAKE_TOOLCHAIN_FILE={ROOT / 'cmake/toolchain.cmake'}",
                    f"-DIMPOSSIBLE_LLVM={bootstrap.home(part['llvm-mingw'])}",
                    f"-DIMPOSSIBLE_LLVM_RUNTIMES={bootstrap.home(src_part['llvm-runtimes'])}",
                    f"-DPython3_EXECUTABLE={sys.executable}",
                    "-DCMAKE_BUILD_TYPE=Release",
                    "-DCMAKE_C_FLAGS=",
                    "-DCMAKE_CXX_FLAGS=",
                    "-DCMAKE_EXE_LINKER_FLAGS=",
                    "-DCMAKE_MODULE_LINKER_FLAGS=",
                    "-DCMAKE_SHARED_LINKER_FLAGS=",
                    "-DCMAKE_STATIC_LINKER_FLAGS=",
                    "-DCMAKE_C_FLAGS_RELEASE=-O3 -DNDEBUG",
                    "-DCMAKE_CXX_FLAGS_RELEASE=-O3 -DNDEBUG",
                    "-DCMAKE_EXE_LINKER_FLAGS_RELEASE=",
                    "-DCMAKE_MODULE_LINKER_FLAGS_RELEASE=",
                    "-DCMAKE_SHARED_LINKER_FLAGS_RELEASE=",
                    "-DCMAKE_STATIC_LINKER_FLAGS_RELEASE=",
                    *(f"-D{name}={value}" for name, value in (definitions or {}).items())],
                   check=True, env=clean_env)
    build_cmd = [exe["cmake"], "--build", str(out), "--parallel", str(workers.count())]
    if targets:
        for t in targets:
            build_cmd.extend(["--target", str(t)])
    subprocess.run(build_cmd, check=True)
    if is_sdk and not visual_dump:
        try:
            import visual_page
            visual_page.restore_link_if_available(ROOT, Path(out))
        except ImportError:
            pass
    if test:
        test_env = {**os.environ, "IMPOSSIBLE_BUILD": str(out), "IMPOSSIBLE_SDK_DIR": str(ROOT)}
        test_env.pop("IMPOSSIBLE_TREE_PGID_FD", None)  # the pipe does not reach the tests: the number would name another file
        if visual_dump:
            test_env["IMPOSSIBLE_VISUAL_DUMP"] = "1"
        want_visual = visual_dump or str(test_env.get("IMPOSSIBLE_VISUAL_DUMP", "")).strip().lower() in ("1", "true", "yes", "on")
        if want_visual:
            test_env.setdefault("IMPOSSIBLE_VISUAL_DUMP_RUN_ID", uuid.uuid4().hex)
            vdefault = Path(out) / "visual"
            if not test_env.get("IMPOSSIBLE_VISUAL_DIR") and (
                vdefault.is_symlink() or (vdefault / ".impossible-visual-published").is_file()
            ):
                test_env["IMPOSSIBLE_VISUAL_DIR"] = str(Path(out) / "visual-manual")
        tests = Path(source) / "tests"
        mods = modules or (_shard_modules(tests, shard) if shard else [])
        if is_sdk_tree and not mods and not shard:
            mods = sorted(path.stem for path in tests.glob("test_*.py"))
        if mods:
            print(f"{'shard ' + shard if shard else 'modules'}: {', '.join(mods)}", flush=True)
        # Side by side go only the SDK's own tests, whose classes say what they share, and not while they fill one list of pictures.
        if is_sdk_tree and not want_visual:
            ut_cmd = [sys.executable, "-B", str(ROOT / "tools/run_tests.py"), *mods]
        else:
            ut_cmd = [sys.executable, "-B", "-m", "unittest", "-v", *mods] if mods else [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(tests), "-v"]
        if mods or not shard:
            where = {"cwd": str(tests)} if mods else {}
            if os.name == "nt" and private_desktop.should_use_private_desktop(test_env):
                private_desktop.run(ut_cmd, check=True, env=test_env, timeout=None, **where)
            else:
                subprocess.run(ut_cmd, check=True, env=test_env, **where)
        if want_visual:
            vroot = Path(test_env["IMPOSSIBLE_VISUAL_DIR"]) if test_env.get("IMPOSSIBLE_VISUAL_DIR") else (Path(out) / "visual")
            index_path = vroot / "index.html"
            if index_path.is_file():
                print(f"visual dump index: {index_path}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-test", action="store_true")
    parser.add_argument("--out", type=Path, help="build folder (default build/<host>)")
    some = parser.add_mutually_exclusive_group()
    some.add_argument("--shard", help="run 1-based test shard K/N (e.g. 1/2)")
    some.add_argument("--modules", nargs="+", help="run only these test modules (e.g. test_text test_ui)")
    parser.add_argument("--visual-dump", action="store_true", help="dump compared visual-test PNGs and index.html into <out>/visual/")
    args = parser.parse_args()
    workers.take_a_place()
    build(
        ROOT,
        (args.out or ROOT / "build" / bootstrap.host()).resolve(),
        test=not args.no_test,
        shard=args.shard,
        visual_dump=args.visual_dump,
        modules=args.modules,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
