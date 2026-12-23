#!/usr/bin/env python3
"""Compare the published site with a build of it, or follow the links that leave it.

    python tools/site/live.py same _site            every file, byte for byte
    python tools/site/live.py links outward.txt     links to GitHub, Impossible OS and others

`same` waits for a fresh publish with --wait seconds, and exits with 3 where the site answers and is another one. A link fails when its
server says it is not there; a server that does not answer, or refuses robots,
is only reported, unless not one of them answers.
"""
import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web import UNTRUSTED, get, there  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PROJECT = json.loads((ROOT / "project.json").read_text(encoding="utf-8"))
SITE, REPO = PROJECT["site_url"], PROJECT["repo_url"]


def differ(folder, base, mark):
    names = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
    for needed in ("index.html", "404.html", *(["docs/search.json"] if (folder / "docs").is_dir() or base == SITE.rstrip("/") else [])):
        if needed not in names:
            raise SystemExit(f"{folder} holds no built site: {needed} is missing")
    names.remove("CNAME")  # GitHub keeps it

    def look(name):
        missing = name == "404.html"
        status, body = get(f"{base}/{f'nothing-is-here-{mark}' if missing else name.removesuffix('index.html')}?at={mark}")
        right, same = status == (404 if missing else 200), body == (folder / name).read_bytes()
        return None if right and same else (status in (200, 404), f"{name}: {status or 'no answer'}{', other content' if right else ''}")
    with ThreadPoolExecutor(8) as pool:
        wrong = [one for one in pool.map(look, names) if one]
    return [said for _, said in wrong], len(names), all(answered for answered, _ in wrong)


def same(args):
    until = time.monotonic() + args.wait
    while True:
        wrong, count, answered = differ(args.what, args.base, int(time.time()))
        if not wrong or time.monotonic() > until:
            break
        time.sleep(15)
    if wrong:
        print(f"the site is not this build: {len(wrong)} of {count} files\n" + "\n".join(wrong[:40]), file=sys.stderr)
        return 3 if answered else 1
    print(f"{count} files are live as built")
    return 0


def links(args):
    urls = [u for u in args.what.read_text(encoding="utf-8").split() if not u.startswith(("mailto:", SITE))]
    skip = ("https://fonts.googleapis.com", "https://fonts.gstatic.com")
    # A page to edit needs a signed-in reader, and this commit may not be pushed yet.
    urls = [u for u in urls if not u.startswith(skip) and "/edit/" not in u and "/commit/" not in u]
    # The build already knows that files of this repository are there; those of others are asked for as plain files.
    own = re.compile(re.escape(REPO) + "/(blob|tree)/main/")
    urls = [re.sub(r"^https://github\.com/([^/]+/[^/]+)/blob/", r"https://raw.githubusercontent.com/\1/", u) for u in urls if not own.match(u)]
    with ThreadPoolExecutor(6) as pool:
        answers = list(zip(urls, pool.map(lambda u: there(u), urls)))
    for url, status in answers:
        if status not in (200, 404, 410, UNTRUSTED):
            print(f"not judged ({status or 'no answer'}): {url}")
    gone = [url for url, status in answers if status in (404, 410)]
    untrusted = [url for url, status in answers if status == UNTRUSTED]
    for says, urls_so in (("not there any more", gone), ("its certificate is not good", untrusted)):
        if urls_so:
            print(f"{says}:\n" + "\n".join(urls_so), file=sys.stderr)
    if gone or untrusted:
        return 1
    judged = sum(bool(status) for _, status in answers)
    print(f"{judged} of {len(urls)} links were judged, and none leads nowhere")
    return int(bool(urls) and not judged)  # nobody answered, so nothing was looked at


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", choices=["same", "links"])
    parser.add_argument("what", type=Path)
    parser.add_argument("--base", default=SITE)
    parser.add_argument("--wait", type=int, default=0)
    args = parser.parse_args()
    args.base = args.base.rstrip("/")
    return (same if args.job == "same" else links)(args)


if __name__ == "__main__":
    raise SystemExit(main())
