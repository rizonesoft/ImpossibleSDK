#!/usr/bin/env python3
"""Put the generated parts of a program's README and approved screenshots right on its main branch, and say in one issue what a person has to do.

    python3 tools/program_repair.py <checkout> --repository OWNER/NAME [--expected-sdk SHA] [--screenshots --build-cmd CMD ...] [--check CMD ...] [--proof CMD ...]

.github/workflows/program-repair.yml runs it on a schedule. It isolates every write inside a disposable clone of origin/main
so the caller's checkout is never modified, reset, or cleaned. Generated README changes are verified byte-for-byte outside
<!-- page:NAME --> ... <!-- /page:NAME --> marks, and --check runs inside a disposable git archive checkout with tracked
file metadata passed through IMPOSSIBLE_TRACKED_FILES. Operational or safety failures exit 1 without closing open issues.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import io
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_sync
import program_pages

TITLE = "The pages of this program are not what the program says"
WHO = ("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com")
BOT_AUTHORS = frozenset({"app/github-actions", "github-actions[bot]"})
_SHA = re.compile(r"[0-9a-f]{40}")
_PAGE_BLOCK = re.compile(rb"(<!-- page:(\w+) -->).*?(<!-- /page:\2 -->)", re.S)
_PATH_HINT = re.compile(r"((?:README\.md|app\.json|sdk\.json|LICENSE|(?:docs|identity|tests|tools)/[A-Za-z0-9_./-]+))")
_RUN_LINK_PREFIX = "First seen in run: "


class OperationalError(RuntimeError):
    """A repair, isolation, pin, filesystem, or push failure that must halt deployment without closing open issues."""


def _safe_env(extra=None):
    env = {k: v for k, v in os.environ.items() if not re.search("TOKEN|SECRET|PASSWORD|KEY", k.upper())}
    if extra:
        env.update(extra)
    return env


def _git(root, *arguments, check=True, timeout=300):
    command = ["git", *(["-C", str(root)] if root is not None else []), *arguments]
    return subprocess.run(command, check=check, capture_output=True, text=True, encoding="utf-8", timeout=timeout)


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


def _temp_work(root, prefix=".im-repair-"):
    parent = Path(root).resolve().parent
    try:
        return Path(tempfile.mkdtemp(dir=parent, prefix=prefix))
    except OSError:
        return Path(tempfile.mkdtemp(prefix=prefix))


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


def publish(root, change, tries=3, expected_sdk=None):
    """Commit what change(work) does on the newest main inside a disposable clone so root is never modified.
    Returns (paths, message, answer), or answer when message is falsy, or None when nothing staged changed.
    Another push in between retries from the new main. Operational failures raise OperationalError."""
    root = Path(root).resolve()
    must_be_clean(root)
    if expected_sdk is not None and not _SHA.fullmatch(expected_sdk):
        raise OperationalError(f"expected SDK commit is not a 40-character hexadecimal SHA: {expected_sdk!r}")
    origin = _git(root, "remote", "get-url", "origin").stdout.strip()
    if not origin:
        raise OperationalError("this checkout has no origin remote")
    work = _temp_work(root)
    repo = work
    try:
        _git(None, "clone", "-q", "--branch", "main", origin, str(repo))
        first_bytes = None
        for _ in range(tries):
            _git(repo, "fetch", "-q", "origin", "main")
            _git(repo, "checkout", "-q", "--force", "--detach", "origin/main")
            if expected_sdk is not None:
                now_pin = _pin_commit(repo)
                if now_pin != expected_sdk:
                    raise OperationalError(f"sdk.json moved in between ({now_pin[:8] or 'missing'} != {expected_sdk[:8]})")
            else:
                now_bytes = _pin_bytes(repo)
                if first_bytes is None:
                    first_bytes = now_bytes
                elif now_bytes != first_bytes:
                    raise OperationalError("sdk.json moved in between: the next run does it with the new SDK")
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
            if _git(repo, "push", "-q", "origin", "HEAD:refs/heads/main", check=False).returncode == 0:
                return answer
        raise OperationalError("main could not be pushed to: it changed each time, or this token may not write to it")
    except program_pages.PageError:
        raise
    except OperationalError:
        raise
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise OperationalError(str(error)) from None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def repair(root, proof=None, expected_sdk=None):
    """The parts of README.md that were old, now committed on main. Preserves every byte outside page marks."""
    def change(work):
        readme_path = Path(work) / "README.md"
        before_raw = readme_path.read_bytes() if readme_path.is_file() else None
        parts = program_pages.readme(work, write=True)
        if parts and before_raw is not None:
            after_raw = readme_path.read_bytes()
            if _outside_page_marks(before_raw) != _outside_page_marks(after_raw):
                raise OperationalError("README.md changed outside its generated page marks")
        left = program_pages.check(work, pictures=False)[0] if parts else []
        if left:  # what a person has to put right first
            raise program_pages.PageError(left)
        if parts:
            if not proof:
                raise OperationalError(f"README.md: old, and there is no proof to change it with: {', '.join(parts)}")
            family_sync.prove(proof, work, "the parts of README.md made again")
        return ["README.md"], f"docs: the generated parts of the README ({', '.join(parts)})" if parts else None, parts
    return publish(root, change, expected_sdk=expected_sdk)


def repair_screenshots(root, build_cmd=None, proof=None, expected_sdk=None):
    """Regenerate stale screenshots from the capture build in a disposable folder, prove, and commit only docs/screenshots."""
    root = Path(root).resolve()
    app = Path(root) / "app.json"
    if not app.is_file():
        return []
    try:
        shots = json.loads(app.read_text(encoding="utf-8")).get("page", {}).get("screenshots", [])
    except (OSError, ValueError, AttributeError):
        return []
    if not shots:
        return []
    if not build_cmd:
        raise OperationalError("screenshots repair needs --build-cmd")
    build_tmp = _temp_work(root, prefix=".im-repair-build-")
    try:
        built_dir = build_tmp / "out"

        def change(work):
            resolved_cmd = [str(built_dir) if arg == "{out}" else arg for arg in build_cmd]
            code, stdout, stderr = _run_tree(resolved_cmd, work, _safe_env(), timeout=1800)
            if code != 0:
                lines = (stdout + "\n" + stderr).splitlines()
                tail = next((ln for ln in reversed(lines) if ln.strip()), f"exit {code}")
                raise OperationalError(f"screenshot capture build failed: {tail[:200]}")
            stale = program_pages.screenshots(work, built=built_dir, write=False, look=True)
            if not stale:
                return [], None, []
            written = program_pages.screenshots(work, built=built_dir, write=True, look=True)
            if not proof:
                raise OperationalError(f"docs/screenshots: stale, and there is no proof to change them with: {', '.join(written)}")
            family_sync.prove(proof, work, "screenshots regenerated")
            return ["docs/screenshots"], f"docs: regenerate screenshots ({', '.join(written)})", written

        return publish(root, change, expected_sdk=expected_sdk)
    finally:
        shutil.rmtree(build_tmp, ignore_errors=True)


def extra_check(command, root, ref="HEAD"):
    """Run an optional read-only drift check in a disposable git archive checkout with tracked paths passed via IMPOSSIBLE_TRACKED_FILES."""
    root = Path(root).resolve()
    tmp = _temp_work(root, prefix=".im-repair-check-")
    checkout = tmp / "checkout"
    checkout.mkdir()
    try:
        archive = _git_bytes(root, "-c", "core.autocrlf=false", "archive", "--format=tar", ref)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(checkout, filter="data")
        tracked = _git_bytes(root, "ls-tree", "-r", "--name-only", "-z", ref)
        tracked_file = tmp / "tracked.lst"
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
        lines = [line.strip() for line in (stdout + "\n" + stderr).splitlines() if line.strip()]
        return lines[:20] if lines else [f"drift check exited with code {code}"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _fix_hint(fault):
    lower = fault.lower()
    if "docs/screenshots" in lower or "screenshot" in lower:
        return "python3 tools/readme_kit.py screenshots"
    if "readme.md: the part " in lower:
        return "python3 tools/readme_kit.py readme"
    if "keys.md" in lower or "guide" in lower or "docs/guide/" in lower:
        return "python3 tools/readme_kit.py guide"
    return "python3 tools/readme_kit.py check --live"


def _format_fault(fault, repository):
    clean_fault = re.sub(r"[\x00-\x1f]", " ", fault)[:300]
    lines = [clean_fault]
    match = _PATH_HINT.search(clean_fault)
    if match:
        path = match.group(1).rstrip(".,:;")
        lines.append(f"Source: https://github.com/{repository}/blob/main/{path}")
    lines.append(f"Fix: {_fix_hint(clean_fault)}")
    lines.append("Verify: python3 tools/readme_kit.py check --live")
    return "\n".join("    " + line for line in lines)


def _comparable_body(body):
    lines = [ln for ln in body.replace("\r\n", "\n").split("\n") if not ln.startswith(_RUN_LINK_PREFIX)]
    return "\n".join(lines).strip()


def _is_bot_issue(issue, title, ours):
    author = issue.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    return issue.get("title") == title and str(issue.get("body") or "").startswith(ours) and login in BOT_AUTHORS


def tell(repository, faults, run=subprocess.run, title=TITLE, sure=True, run_url=None):
    """One open bot-authored issue with what is wrong; brought up to date, and closed when nothing is left."""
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
    said = "\n\n".join(_format_fault(fault, repository) for fault in faults[:50])
    footer = f"\n{_RUN_LINK_PREFIX}{run_url}\n" if run_url else "\n"
    body = f"{ours}\n\n{said}\n\nThis issue closes itself when nothing is left.{footer}"
    if not issue:
        gh("issue", "create", "--title", title, "--body-file", "-", text=body)
    elif _comparable_body(issue["body"]) != _comparable_body(body):
        gh("issue", "edit", str(issue["number"]), "--body-file", "-", text=body)


def _run_url():
    server = os.environ.get("GITHUB_SERVER_URL")
    repo = os.environ.get("GITHUB_REPOSITORY")
    run_id = os.environ.get("GITHUB_RUN_ID")
    if server and repo and run_id:
        return f"{server.rstrip('/')}/{repo}/actions/runs/{run_id}"
    return None


def _clone_origin_main(root):
    """Return (temp_parent, repo_path) containing a fresh disposable clone of root's origin/main (or root when no remote exists)."""
    root = Path(root).resolve()
    work = _temp_work(root, prefix=".im-repair-read-")
    repo = work / "repo"
    try:
        origin = _git(root, "remote", "get-url", "origin", check=False).stdout.strip()
        source = origin or str(root)
        _git(None, "clone", "-q", "--branch", "main", source, str(repo))
        return work, repo
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--repository", required=True, help="OWNER/NAME, for the issue")
    parser.add_argument("--expected-sdk", help="40-hex SDK commit that sdk.json must match before writing and on every retry")
    parser.add_argument("--screenshots", action="store_true", help="compare and regenerate stale screenshots from --build-cmd")
    parser.add_argument("--build-cmd", nargs="+", help="command that builds the capture program into {out}")
    parser.add_argument("--check", nargs="+", help="optional read-only drift check run in an isolated archive checkout")
    parser.add_argument("--proof", nargs=argparse.REMAINDER, help="the command that has to pass with the change; the last option")
    args = parser.parse_args()
    faults, unknown, operational_error, repaired = [], [], False, False
    read_tmp = None
    try:
        if args.expected_sdk is not None and not _SHA.fullmatch(args.expected_sdk):
            raise OperationalError(f"expected SDK commit is not a 40-character hexadecimal SHA: {args.expected_sdk!r}")
        parts = repair(args.checkout, args.proof, expected_sdk=args.expected_sdk)
        print(f"written: {', '.join(parts)}" if parts else "README.md is as it should be")
        shots = repair_screenshots(args.checkout, args.build_cmd, args.proof, expected_sdk=args.expected_sdk) if args.screenshots else []
        if args.screenshots:
            print(f"screenshots written: {', '.join(shots)}" if shots else "docs/screenshots are as they should be")
        repaired = bool(parts or shots)
        read_tmp, read_repo = _clone_origin_main(args.checkout)
        old, unknown = program_pages.check(read_repo, pictures=False, online=True, live_site=not repaired)
        faults += old
        if args.check:
            faults += extra_check(args.check, read_repo)
        for text in unknown:  # no answer is no proof of either
            print(f"::warning::not known: {text}")
    except program_pages.PageError as error:
        faults += error.faults
    except program_pages.NotLooked as error:
        unknown.append(str(error))
        print(f"::warning::not known: {error}")
    except (OperationalError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        operational_error = True
        print(f"::error::{error}")
    finally:
        if read_tmp is not None:
            shutil.rmtree(read_tmp, ignore_errors=True)
    for fault in faults:
        print(f"::warning::{fault}")
    tell(args.repository, faults, sure=not (unknown or operational_error or repaired), run_url=_run_url())
    return int(bool(unknown or operational_error))


if __name__ == "__main__":
    raise SystemExit(main())
