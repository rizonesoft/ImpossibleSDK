#!/usr/bin/env python3
"""Put the generated parts of a program's README and approved screenshots right on its main branch, and say in one issue what a person has to do.

    python3 tools/program_repair.py <checkout> --repository OWNER/NAME [--expected-sdk SHA] [--screenshots --build-cmd CMD ...] [--check CMD ...] [--proof CMD ...]

.github/workflows/program-repair.yml runs it on a schedule. It isolates every write inside a disposable sibling clone of
origin/main so the caller's checkout is never modified, reset, or cleaned. Options inside --build-cmd and --check pass
through verbatim until another top-level flag; --proof is always the last option and consumes the remaining arguments.
Generated README changes are verified byte-for-byte outside the SDK-owned <!-- page:NAME --> ... <!-- /page:NAME --> marks
both before the capture build and after the proof runs, and --check runs inside a disposable git archive checkout with
tracked file metadata passed through IMPOSSIBLE_TRACKED_FILES. Operational or safety failures exit 1 without closing open
issues.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_sync
import program_pages

TITLE = "The pages of this program are not what the program says"
WHO = ("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com")
BOT_AUTHORS = frozenset({"app/github-actions", "github-actions[bot]"})
TOP_FLAGS = frozenset({"--repository", "--expected-sdk", "--screenshots", "--build-cmd", "--check", "--proof"})
_SHA = re.compile(r"[0-9a-f]{40}")
_OWNED_PARTS = b"|".join(name.encode("ascii") for name in program_pages.PARTS)
_PAGE_BLOCK = re.compile(rb"(<!-- page:(" + _OWNED_PARTS + rb") -->).*?(<!-- /page:\2 -->)", re.S)
_CHECK_CRASH = re.compile(r"(Traceback \(most recent call last\):|ModuleNotFoundError:|ImportError:|SyntaxError:|FileNotFoundError:|PermissionError:)")
_PATH_HINT = re.compile(r"((?:README\.md|app\.json|sdk\.json|LICENSE|(?:docs|identity|tests|tools)/[A-Za-z0-9_./-]+))")
_RUN_LINK_PREFIX = "First seen in run: "


class OperationalError(RuntimeError):
    """A repair, isolation, pin, filesystem, or push failure that must halt deployment without closing open issues."""


def _safe_env(extra=None):
    env = {k: v for k, v in os.environ.items() if not re.search("TOKEN|SECRET|PASSWORD|KEY|GIT_CONFIG_", k.upper())}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra:
        env.update(extra)
    return env


def _git_auth_env(root):
    """Propagate local http.*.extraheader entries (including includeIf files) via GIT_CONFIG_* env vars only for git subprocesses."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), "config", "--local", "--includes", "--get-regexp", r"^http\..*\.extraheader$"],
            capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if done.returncode != 0 or not done.stdout.strip():
        return {}
    env = {}
    entries = []
    for line in done.stdout.splitlines():
        key, sep, value = line.partition(" ")
        if sep and key:
            entries.append((key, value))
    if not entries:
        return {}
    env["GIT_CONFIG_COUNT"] = str(len(entries))
    for i, (key, value) in enumerate(entries):
        env[f"GIT_CONFIG_KEY_{i}"] = key
        env[f"GIT_CONFIG_VALUE_{i}"] = value
    return env


def _git(root, *arguments, check=True, timeout=300, env=None):
    command = ["git", *(["-C", str(root)] if root is not None else []), *arguments]
    run_env = {**os.environ, **env} if env else None
    return subprocess.run(command, check=check, capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=run_env)


def _git_bytes(root, *arguments, timeout=300):
    command = ["git", "-C", str(root), *arguments]
    return subprocess.run(command, check=True, capture_output=True, timeout=timeout).stdout


def must_be_clean(root):
    if _git(root, "status", "--porcelain", "--untracked-files=all").stdout.strip():
        raise OperationalError("this checkout has changes that are not committed, and the repair would throw them away")


def _pin_bytes(root):
    pin = Path(root) / "sdk.json"
    return pin.read_bytes() if pin.is_file() else b""


def _pin_commit(root):
    pin = Path(root) / "sdk.json"
    if not pin.is_file():
        return ""
    try:
        commit = json.loads(pin.read_text(encoding="utf-8"))["commit"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise OperationalError(f"sdk.json could not be read: {error}") from None
    if not isinstance(commit, str) or not _SHA.fullmatch(commit):
        raise OperationalError("sdk.json: commit is not a 40-character hexadecimal SHA")
    return commit


def _verify_pin(repo, expected_sdk=None, expected_bytes=None):
    if expected_sdk is not None:
        now_pin = _pin_commit(repo)
        if now_pin != expected_sdk:
            raise OperationalError(f"sdk.json moved in between ({now_pin[:8] or 'missing'} != {expected_sdk[:8]})")
    elif expected_bytes is not None:
        if _pin_bytes(repo) != expected_bytes:
            raise OperationalError("sdk.json moved in between: the next run does it with the new SDK")


def _temp_work(root, prefix=".im-repair-"):
    parent = Path(root).resolve().parent
    try:
        return Path(tempfile.mkdtemp(dir=parent, prefix=prefix))
    except OSError as error:
        raise OperationalError(f"could not create isolated working directory beside {root}: {error}") from None


def _outside_page_marks(raw):
    """Bytes outside every <!-- page:NAME -->...<!-- /page:NAME --> block, preserving line endings and markers."""
    return _PAGE_BLOCK.sub(rb"\1\3", raw)


def _run_tree(command, cwd, env, timeout=300):
    """Run a command and stop its whole process tree on timeout."""
    kwargs = {"cwd": str(cwd), "env": env, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
              "text": True, "encoding": "utf-8", "errors": "replace"}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    proc = subprocess.Popen(command, **kwargs)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return proc.returncode, stdout, stderr
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:  # process group already exited before teardown
                pass
        proc.communicate()
        raise


def _snapshot_tree(folder):
    folder = Path(folder)
    out = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            out[path.relative_to(folder).as_posix()] = f"symlink:{os.readlink(path)}"
        elif path.is_file():
            out[path.relative_to(folder).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def publish(root, change, tries=3, expected_sdk=None, expected_bytes=None):
    """Commit what change(work) does on the newest main inside a disposable sibling clone so root is never modified.
    Returns (paths, message, answer), or answer when message is falsy, or None when nothing staged changed.
    Another push in between retries from the new main. Operational failures raise OperationalError."""
    root = Path(root).resolve()
    must_be_clean(root)
    if expected_sdk is not None and not _SHA.fullmatch(expected_sdk):
        raise OperationalError(f"expected SDK commit is not a 40-character hexadecimal SHA: {expected_sdk!r}")
    origin = _git(root, "remote", "get-url", "origin").stdout.strip()
    if not origin:
        raise OperationalError("this checkout has no origin remote")
    auth_env = _git_auth_env(root)
    work = _temp_work(root)
    repo = work
    try:
        _git(None, "clone", "-q", "--branch", "main", origin, str(repo), env=auth_env)
        first_bytes = expected_bytes
        for _ in range(tries):
            _git(repo, "fetch", "-q", "origin", "main", env=auth_env)
            _git(repo, "checkout", "-q", "--force", "--detach", "origin/main")
            if expected_sdk is not None:
                _verify_pin(repo, expected_sdk=expected_sdk)
            else:
                if first_bytes is None:
                    first_bytes = _pin_bytes(repo)
                else:
                    _verify_pin(repo, expected_bytes=first_bytes)
            paths, message, answer = change(repo)
            if not message:
                return answer
            _git(repo, "add", "-A", "--", *paths)
            changed = [n for n in _git(repo, "diff", "--cached", "--name-only", "-z").stdout.split("\0") if n]
            beside = [n for n in _git(repo, "diff", "--name-only", "-z").stdout.split("\0") if n]
            untracked = [n for n in _git(repo, "ls-files", "--others", "--exclude-standard", "-z").stdout.split("\0") if n]
            if beside or untracked or [n for n in changed if not any(n == p or n.startswith(p + "/") for p in paths)]:
                raise OperationalError(f"more than {', '.join(paths)} changed: {beside or untracked or changed}")
            if not changed:
                return None
            _git(repo, *WHO, "commit", "-qm", message)
            if _git(repo, "push", "-q", "origin", "HEAD:refs/heads/main", check=False, env=auth_env).returncode == 0:
                return answer
        raise OperationalError("main could not be pushed to: it changed each time, or this token may not write to it")
    except (program_pages.PageError, OperationalError):
        raise
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise OperationalError(str(error)) from None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _check_readme_preserved(readme_path, before_raw):
    if before_raw is not None:
        after_raw = readme_path.read_bytes()
        if _outside_page_marks(before_raw) != _outside_page_marks(after_raw):
            raise OperationalError("README.md changed outside its generated page marks")


def _app_has_screenshots(root):
    app = Path(root) / "app.json"
    if not app.is_file():
        return False
    try:
        return bool(json.loads(app.read_text(encoding="utf-8")).get("page", {}).get("screenshots", []))
    except (OSError, ValueError, AttributeError):
        return False


def _regenerate_screenshots(work, built_dir, build_cmd):
    resolved_cmd = [str(built_dir) if arg == "{out}" else arg for arg in build_cmd]
    try:
        code, stdout, stderr = _run_tree(resolved_cmd, work, _safe_env(), timeout=1800)
    except subprocess.TimeoutExpired:
        raise OperationalError("screenshot capture build timed out") from None
    if code != 0:
        lines = (stdout + "\n" + stderr).splitlines()
        tail = next((ln for ln in reversed(lines) if ln.strip()), f"exit {code}")
        raise OperationalError(f"screenshot capture build failed: {tail[:200]}")
    try:
        stale = program_pages.screenshots(work, built=built_dir, write=False, look=True)
        if not stale:
            return []
        return program_pages.screenshots(work, built=built_dir, write=True, look=True)
    except program_pages.PageError as error:
        raise OperationalError("; ".join(error.faults)) from None


def repair_pages(root, proof=None, build_cmd=None, expected_sdk=None, expected_bytes=None):
    """Repair stale README generated parts and (when build_cmd is given and app.json has screenshots) stale screenshots in one transaction.
    Returns (readme_parts, screenshot_names)."""
    root = Path(root).resolve()
    build_tmp = _temp_work(root, prefix=".im-repair-build-") if build_cmd is not None else None
    try:
        built_dir = (build_tmp / "out") if build_tmp is not None else None

        def change(work):
            readme_path = Path(work) / "README.md"
            # Capture the preservation baseline before the capture build or any generator runs.
            before_raw = readme_path.read_bytes() if readme_path.is_file() else None
            shots = _regenerate_screenshots(work, built_dir, build_cmd) if (build_cmd is not None and _app_has_screenshots(work)) else []
            _check_readme_preserved(readme_path, before_raw)
            parts = program_pages.readme(work, write=True)
            if parts:
                _check_readme_preserved(readme_path, before_raw)
            left = program_pages.check(work, pictures=False)[0] if parts else []
            if left:  # what a person has to put right first
                raise program_pages.PageError(left)
            if not parts and not shots:
                return [], None, ([], [])
            if not proof:
                missing_proof = []
                if parts:
                    missing_proof.append(f"README.md: old, and there is no proof to change it with: {', '.join(parts)}")
                if shots:
                    missing_proof.append(f"docs/screenshots: stale, and there is no proof to change them with: {', '.join(shots)}")
                raise OperationalError("; ".join(missing_proof))
            summary = ", ".join([*(["README"] if parts else []), *(["screenshots"] if shots else [])])
            family_sync.prove(proof, work, f"{summary} made again")
            # Re-verify byte preservation after proof so a proof cannot silently alter human README prose.
            _check_readme_preserved(readme_path, before_raw)
            paths = []
            labels = []
            if parts:
                paths.append("README.md")
                labels.append(f"the generated parts of the README ({', '.join(parts)})")
            if shots:
                paths.append("docs/screenshots")
                labels.append(f"screenshots ({', '.join(shots)})")
            return paths, f"docs: {'; '.join(labels)}", (parts, shots)

        result = publish(root, change, expected_sdk=expected_sdk, expected_bytes=expected_bytes)
        return result if result is not None else ([], [])
    finally:
        if build_tmp is not None:
            shutil.rmtree(build_tmp, ignore_errors=True)


def repair(root, proof=None, expected_sdk=None, expected_bytes=None):
    """The parts of README.md that were old, now committed on main. Preserves every byte outside page marks."""
    parts, _ = repair_pages(root, proof=proof, build_cmd=None, expected_sdk=expected_sdk, expected_bytes=expected_bytes)
    return parts


def repair_screenshots(root, build_cmd=None, proof=None, expected_sdk=None, expected_bytes=None):
    """Regenerate stale screenshots from the capture build in a disposable sibling clone, prove, and commit only docs/screenshots."""
    root = Path(root).resolve()
    if not _app_has_screenshots(root):
        return []
    if not build_cmd:
        raise OperationalError("screenshots repair needs --build-cmd")
    build_tmp = _temp_work(root, prefix=".im-repair-build-")
    try:
        built_dir = build_tmp / "out"

        def change(work):
            written = _regenerate_screenshots(work, built_dir, build_cmd)
            if not written:
                return [], None, []
            if not proof:
                raise OperationalError(f"docs/screenshots: stale, and there is no proof to change them with: {', '.join(written)}")
            family_sync.prove(proof, work, "screenshots regenerated")
            return ["docs/screenshots"], f"docs: regenerate screenshots ({', '.join(written)})", written

        result = publish(root, change, expected_sdk=expected_sdk, expected_bytes=expected_bytes)
        return result if result is not None else []
    finally:
        shutil.rmtree(build_tmp, ignore_errors=True)


def extra_check(command, root, ref="HEAD"):
    """Run an optional read-only drift check in a disposable sibling git archive checkout with tracked paths in IMPOSSIBLE_TRACKED_FILES."""
    root = Path(root).resolve()
    checkout = _temp_work(root, prefix=".im-repair-check-")
    fd, tracked_name = tempfile.mkstemp(prefix="im-repair-tracked-")
    os.close(fd)
    tracked_file = Path(tracked_name)
    try:
        archive = _git_bytes(root, "-c", "core.autocrlf=false", "archive", "--format=tar", ref)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(checkout, filter="data")
        tracked = _git_bytes(root, "ls-tree", "-r", "--name-only", "-z", ref)
        tracked_file.write_bytes(tracked)
        before = _snapshot_tree(checkout)
        env = _safe_env({"IMPOSSIBLE_TRACKED_FILES": str(tracked_file)})
        try:
            code, stdout, stderr = _run_tree(list(command), checkout, env, timeout=300)
        except subprocess.TimeoutExpired:
            raise OperationalError("the drift check timed out") from None
        after = _snapshot_tree(checkout)
        if after != before:
            raise OperationalError("the drift check modified its checkout, and it may only read")
        if code == 0:
            return []
        combined = stdout + "\n" + stderr
        lines = [line.strip() for line in combined.splitlines() if line.strip()]
        if code != 1 or _CHECK_CRASH.search(combined):
            tail = lines[-1][:200] if lines else f"exit {code}"
            raise OperationalError(f"the drift check failed operationally (exit {code}): {tail}")
        not_known = [ln for ln in lines if ln.startswith("not known:") or "::warning::not known:" in ln]
        if not_known:
            raise program_pages.NotLooked("; ".join(not_known)[:300])
        return lines[:20] if lines else [f"drift check exited with code {code}"]
    finally:
        tracked_file.unlink(missing_ok=True)
        shutil.rmtree(checkout, ignore_errors=True)


def _fix_hint(fault, has_readme_kit=False):
    lower = fault.lower()
    if has_readme_kit:
        if "docs/screenshots" in lower or "screenshot" in lower:
            return "python3 tools/readme_kit.py screenshots"
        if "readme.md: the part " in lower:
            return "python3 tools/readme_kit.py readme"
        if "keys.md" in lower or "guide" in lower or "docs/guide/" in lower:
            return "python3 tools/readme_kit.py guide"
        return "python3 tools/readme_kit.py check --live"
    if "docs/screenshots" in lower or "screenshot" in lower:
        return "python3 ../SDK/tools/program_pages.py screenshots ."
    if "readme.md: the part " in lower:
        return "python3 ../SDK/tools/program_pages.py readme ."
    return "python3 ../SDK/tools/program_pages.py check ."


def _verify_hint(has_readme_kit=False):
    return "python3 tools/readme_kit.py check --live" if has_readme_kit else "python3 ../SDK/tools/program_pages.py check . --live"


def _format_fault(fault, repository, has_readme_kit=False):
    clean_fault = re.sub(r"[\x00-\x1f]", " ", fault)[:300]
    lines = [clean_fault]
    match = _PATH_HINT.search(clean_fault)
    if match:
        path = match.group(1).rstrip(".,:;")
        lines.append(f"Source: https://github.com/{repository}/blob/main/{path}")
    lines.append(f"Fix: {_fix_hint(clean_fault, has_readme_kit=has_readme_kit)}")
    lines.append(f"Verify: {_verify_hint(has_readme_kit=has_readme_kit)}")
    return "\n".join("    " + line for line in lines)


def _comparable_body(body):
    lines = [ln for ln in body.replace("\r\n", "\n").split("\n") if not ln.startswith(_RUN_LINK_PREFIX)]
    return "\n".join(lines).strip()


def _is_bot_issue(issue, title, ours):
    author = issue.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    return issue.get("title") == title and str(issue.get("body") or "").startswith(ours) and login in BOT_AUTHORS


def tell(repository, faults, run=subprocess.run, title=TITLE, sure=True, run_url=None, has_readme_kit=False):
    """One open bot-authored issue with what is wrong; brought up to date, and closed when nothing is left.
    Callers validate snapshot freshness before invoking tell(); GitHub Issues offers no cross-service compare-and-swap against a push arriving during the gh HTTP calls themselves, and any such race self-heals on the next scheduled run."""
    def gh(*arguments, text=None):
        return run(["gh", *arguments, "--repo", repository], check=True, capture_output=True, text=True, encoding="utf-8", input=text, timeout=120).stdout
    ours = "A machine cannot put this right:"
    listed = json.loads(gh("issue", "list", "--state", "open", "--limit", "200", "--search", f'"{title}" in:title', "--json", "number,title,body,author"))
    issue = next((i for i in listed if _is_bot_issue(i, title, ours)), None)
    if not faults:
        if issue and sure:  # where somebody did not answer, an operational fault occurred, or deploy has not run yet
            gh("issue", "close", str(issue["number"]), "--comment", "Nothing is left.")
        return
    # Every line is indented inside a code block so text from the program is never markup and calls nobody.
    said = "\n\n".join(_format_fault(fault, repository, has_readme_kit=has_readme_kit) for fault in faults[:50])
    footer = f"\n{_RUN_LINK_PREFIX}{run_url}\n" if run_url else "\n"
    body = f"{ours}\n\n{said}\n\nThis issue closes itself when nothing is left.{footer}"
    if not issue:
        gh("issue", "create", "--title", title, "--body-file", "-", text=body)
    elif sure and _comparable_body(issue["body"]) != _comparable_body(body):
        gh("issue", "edit", str(issue["number"]), "--body-file", "-", text=body)


def _run_url():
    server = os.environ.get("GITHUB_SERVER_URL")
    repo = os.environ.get("GITHUB_REPOSITORY")
    run_id = os.environ.get("GITHUB_RUN_ID")
    if server and repo and run_id:
        return f"{server.rstrip('/')}/{repo}/actions/runs/{run_id}"
    return None


def _clone_origin_main(root):
    """Return disposable sibling clone path of root's origin/main (or root when no remote exists)."""
    root = Path(root).resolve()
    work = _temp_work(root, prefix=".im-repair-read-")
    try:
        origin = _git(root, "remote", "get-url", "origin", check=False).stdout.strip()
        auth_env = _git_auth_env(root) if origin else {}
        source = origin or str(root)
        _git(None, "clone", "-q", "--branch", "main", source, str(work), env=auth_env)
        return work
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def _parse_args(argv):
    """Parse CLI args while passing options inside --build-cmd, --check, and --proof through verbatim."""
    argv = list(argv)
    if "-h" in argv or "--help" in argv:
        raise SystemExit(__doc__.strip())
    checkout = None
    repository = None
    expected_sdk = None
    screenshots = False
    build_cmd = None
    check_cmd = None
    proof_cmd = None
    i = 0
    while i < len(argv):
        token = argv[i]
        if token == "--repository":
            if i + 1 >= len(argv):
                raise SystemExit("error: --repository requires a value")
            repository = argv[i + 1]
            i += 2
        elif token == "--expected-sdk":
            if i + 1 >= len(argv):
                raise SystemExit("error: --expected-sdk requires a value")
            expected_sdk = argv[i + 1]
            i += 2
        elif token == "--screenshots":
            screenshots = True
            i += 1
        elif token in ("--build-cmd", "--check", "--proof"):
            i += 1
            start = i
            if token != "--proof":
                stop_flags = TOP_FLAGS - {token}
                while i < len(argv) and argv[i] not in stop_flags:
                    i += 1
            else:
                i = len(argv)
            collected = argv[start:i]
            if not collected:
                raise SystemExit(f"error: {token} requires a command")
            if token == "--build-cmd":
                build_cmd = collected
            elif token == "--check":
                check_cmd = collected
            else:
                proof_cmd = collected
        elif token.startswith("-"):
            raise SystemExit(f"error: unrecognized arguments: {token}")
        elif checkout is None:
            checkout = Path(token)
            i += 1
        else:
            raise SystemExit(f"error: unrecognized arguments: {token}")
    if checkout is None or not repository:
        raise SystemExit("error: checkout and --repository OWNER/NAME are required")
    return argparse.Namespace(
        checkout=checkout,
        repository=repository,
        expected_sdk=expected_sdk,
        screenshots=screenshots,
        build_cmd=build_cmd,
        check=check_cmd,
        proof=proof_cmd,
    )


def main(argv=None):
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    faults, unknown, operational_error, repaired = [], [], False, False
    check_incomplete = []
    read_repo = None
    has_readme_kit = (args.checkout / "tools/readme_kit.py").is_file()
    try:
        if args.expected_sdk is not None and not _SHA.fullmatch(args.expected_sdk):
            raise OperationalError(f"expected SDK commit is not a 40-character hexadecimal SHA: {args.expected_sdk!r}")
        if args.screenshots and _app_has_screenshots(args.checkout) and not args.build_cmd:
            raise OperationalError("screenshots repair needs --build-cmd")
        baseline_pin_bytes = _pin_bytes(args.checkout) if args.expected_sdk is None else None
        page_error = False
        try:
            parts, shots = repair_pages(
                args.checkout,
                proof=args.proof,
                build_cmd=args.build_cmd if args.screenshots else None,
                expected_sdk=args.expected_sdk,
                expected_bytes=baseline_pin_bytes,
            )
            print(f"written: {', '.join(parts)}" if parts else "README.md is as it should be")
            if args.screenshots:
                print(f"screenshots written: {', '.join(shots)}" if shots else "docs/screenshots are as they should be")
            repaired = bool(parts or shots)
        except program_pages.PageError as error:
            page_error = True
            faults += error.faults
        read_repo = _clone_origin_main(args.checkout)
        scanned_commit = _git(read_repo, "rev-parse", "HEAD").stdout.strip()
        _verify_pin(read_repo, expected_sdk=args.expected_sdk, expected_bytes=baseline_pin_bytes)
        has_readme_kit = (read_repo / "tools/readme_kit.py").is_file()
        if not page_error:
            try:
                old, unknown = program_pages.check(read_repo, pictures=False, online=True, live_site=not repaired, incomplete=check_incomplete)
                faults += old
            except program_pages.PageError as error:
                page_error = True
                faults += error.faults
        if args.check:
            faults += extra_check(args.check, read_repo)
        if not repaired:
            origin = _git(args.checkout, "remote", "get-url", "origin", check=False).stdout.strip()
            source = origin or str(Path(args.checkout).resolve())
            auth_env = _git_auth_env(args.checkout) if origin else {}
            ref = _git(None, "ls-remote", "--exit-code", source, "refs/heads/main", check=False, env=auth_env)
            tip = ref.stdout.split("\t")[0] if ref.returncode == 0 and ref.stdout else ""
            if tip != scanned_commit:
                unknown.append("main moved during scan" if tip else "could not confirm main stayed still")
        for text in unknown:  # no answer is no proof of either
            print(f"::warning::not known: {text}")
    except program_pages.PageError as error:
        page_error = True
        faults += error.faults
    except program_pages.NotLooked as error:
        unknown.append(str(error))
        print(f"::warning::not known: {error}")
    except (OperationalError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        operational_error = True
        print(f"::error::{error}")
    finally:
        if read_repo is not None:
            shutil.rmtree(read_repo, ignore_errors=True)
    for fault in faults:
        print(f"::warning::{fault}")
    if not operational_error:
        tell(
            args.repository,
            faults,
            sure=not (unknown or repaired or page_error or check_incomplete),
            run_url=_run_url(),
            has_readme_kit=has_readme_kit,
        )
    return int(bool(unknown or operational_error))


if __name__ == "__main__":
    raise SystemExit(main())
