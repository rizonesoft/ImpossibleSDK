#!/usr/bin/env python3
"""Put the generated parts of a program's README right on its main branch, and say in one issue what a person has to do.

    python3 tools/program_repair.py <checkout> --repository OWNER/NAME --proof python3 ../SDK/tools/app_build.py .

.github/workflows/program-repair.yml runs it on a schedule. It commits README.md and nothing else, only when the parts
between the page marks changed, and only when the proof passes with them: the build of the program with its tests, which
holds its pages and pictures too. It exits 1 when somebody did not answer, because then nobody looked. It works on what main is at that moment, never on a pull request.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_sync
import program_pages

TITLE = "The pages of this program are not what the program says"
WHO = ("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com")


def _git(root, *arguments, check=True):
    return subprocess.run(["git", "-C", str(root), *arguments], check=check, capture_output=True, text=True, encoding="utf-8", timeout=300)


def must_be_clean(root):
    if _git(root, "status", "--porcelain", "--untracked-files=all").stdout.strip():
        raise RuntimeError("this checkout has changes that are not committed, and the repair would throw them away")


def publish(root, change, tries=3):
    """Commit what change(root) does on the newest main and push it. It returns (paths it may have changed, message, answer),
    or None as the message when there is nothing to do. None comes back when it changed no byte. Another push in between starts it again from the new main."""
    must_be_clean(root)
    try:
        for _ in range(tries):
            _git(root, "fetch", "-q", "origin", "main")
            _git(root, "checkout", "-q", "--force", "--detach", "origin/main")
            paths, message, answer = change(root)
            if not message:
                return answer
            _git(root, "add", "-A", "--", *paths)
            changed = [n for n in _git(root, "diff", "--cached", "--name-only", "-z").stdout.split("\0") if n]
            beside = _git(root, "diff", "--name-only").stdout.split("\n")[:-1]
            if beside or [n for n in changed if not any(n == p or n.startswith(p + "/") for p in paths)]:
                raise RuntimeError(f"more than {', '.join(paths)} changed: {beside or changed}")
            if not changed:
                return None
            _git(root, *WHO, "commit", "-qm", message)
            if _git(root, "push", "-q", "origin", "HEAD:refs/heads/main", check=False).returncode == 0:
                return answer
        raise RuntimeError("main could not be pushed to: it changed each time, or this token may not write to it")
    except BaseException:  # what the try wrote goes again: before it, there was nothing uncommitted
        _git(root, "checkout", "-q", "--force", "--detach", "origin/main", check=False)
        raise


def repair(root, proof=None):
    """The parts of README.md that were old, now committed on main."""
    pin = [None]

    def change(root):
        now = (Path(root) / "sdk.json").read_bytes() if (Path(root) / "sdk.json").is_file() else b""
        if pin[0] not in (None, now):
            raise RuntimeError("sdk.json moved in between: the next run does it with the new SDK")
        pin[0] = now
        parts = program_pages.readme(root, write=True)
        left = program_pages.check(root, pictures=False)[0] if parts else []
        if left:  # what a person has to put right first
            raise program_pages.PageError(left)
        if parts:
            if not proof:
                raise RuntimeError(f"README.md: old, and there is no proof to change it with: {', '.join(parts)}")
            family_sync.prove(proof, root, "the parts of README.md made again")
        return ["README.md"], f"docs: the generated parts of the README ({', '.join(parts)})" if parts else None, parts
    return publish(root, change)


def tell(repository, faults, run=subprocess.run, title=TITLE, sure=True):
    """One open issue with what is wrong; it is brought up to date, and closed when nothing is left."""
    def gh(*arguments, text=None):
        return run(["gh", *arguments, "--repo", repository], check=True, capture_output=True, text=True, encoding="utf-8", input=text, timeout=120).stdout
    ours = "A machine cannot put this right:"
    listed = json.loads(gh("issue", "list", "--state", "open", "--limit", "200", "--search", f'"{title}" in:title', "--json", "number,title,body"))
    issue = next((i for i in listed if i["title"] == title and i["body"].startswith(ours)), None)  # not one that a person wrote
    if not faults:
        if issue and sure:  # where somebody did not answer, what the issue says may still be so
            gh("issue", "close", str(issue["number"]), "--comment", "Nothing is left.")
        return
    # A fault may quote text of the program: in a code block it is no markup and calls nobody.
    said = "\n".join("    " + re.sub(r"[\x00-\x1f]", " ", fault)[:300] for fault in faults[:50])
    body = f"{ours}\n\n{said}\n\nThis issue closes itself when nothing is left.\n"
    if not issue:
        gh("issue", "create", "--title", title, "--body-file", "-", text=body)
    elif issue["body"].replace("\r\n", "\n").strip() != body.strip():
        gh("issue", "edit", str(issue["number"]), "--body-file", "-", text=body)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--repository", required=True, help="OWNER/NAME, for the issue")
    parser.add_argument("--proof", nargs=argparse.REMAINDER, help="the command that has to pass with the change; the last option")
    args = parser.parse_args()
    faults, unknown = [], []
    try:
        parts = repair(args.checkout, args.proof)
        print(f"written: {', '.join(parts)}" if parts else "README.md is as it should be")
        old, unknown = program_pages.check(args.checkout, pictures=False, online=True)
        faults += old
        for text in unknown:  # no answer is no proof of either
            print(f"::warning::not known: {text}")
    except program_pages.PageError as error:
        faults += error.faults
    except program_pages.NotLooked as error:
        unknown.append(str(error))
        print(f"::warning::not known: {error}")
    except (RuntimeError, subprocess.SubprocessError) as error:
        faults.append(str(error))
    for fault in faults:
        print(f"::warning::{fault}")
    tell(args.repository, faults, sure=not unknown)
    return int(bool(unknown))


if __name__ == "__main__":
    raise SystemExit(main())
