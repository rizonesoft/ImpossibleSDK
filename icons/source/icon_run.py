"""icon_run.py check|review <names...|all> [--cards] [--reviewer P] [--timeout S] [--out D] [--verdicts F]
check: the automated gates at 16 and 20 for each glyph; --cards also draws its review card.
review: the gates, the card, then one Astra review per glyph (4 at a time). Each verdict is stored as it arrives, with
the digest of the drawing it judged. A review that fails, times out or answers anything but a verdict is ERROR, is tried
once more, and never counts as a pass. The exit code is 0 only when every gate and every review passed."""
import argparse
import concurrent.futures as cf
import datetime
import json
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
from card import card
import workers
from checks import gate
from export import drawing_digest
from glyphs2 import GLYPHS
from more import MORE
from publish import PublishError, publish


ALL = {**GLYPHS, **MORE}


def gate_one(name, card_path=None):
    if card_path:
        card(name, ALL[name]["fn"], ALL[name]["styles"], card_path)
    return gate(name, ALL)


def stop_tree(proc):
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait()


def verdict_in(text):
    """The verdict in a reply, or ValueError saying what is wrong with it. The whole reply is the verdict: words around
    it may be the reason why there is none, and a piece of a longer answer is a reply that was cut off."""
    v = json.loads(text)
    if not isinstance(v, dict) or set(v) != {"verdict", "defects"}:
        raise ValueError("the reply is not one verdict with its defects")
    verdict, defects = v["verdict"], v["defects"]
    if verdict not in ("PASS", "FIX"):
        raise ValueError(f"the verdict is {verdict!r}")
    if not isinstance(defects, list) or not all(isinstance(d, str) and d.strip() for d in defects):
        raise ValueError("the defects are not a list of sentences")
    if bool(defects) != (verdict == "FIX"):
        raise ValueError(f"{verdict} with {len(defects)} defects")
    return {"verdict": verdict, "defects": defects}


def ask(name, reviewer, out_dir, timeout):
    """One review call. Anything but a fresh, whole verdict is ERROR."""
    reply = out_dir / f"{name}.review.json"
    try:
        reply.unlink(missing_ok=True)                           # never read the answer to an earlier drawing
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        proc = subprocess.Popen([*reviewer, name, str(out_dir / f"{name}.png"), str(reply), ALL[name]["meaning"]],
                                stdin=subprocess.DEVNULL, **kw)
        try:
            code = proc.wait(timeout)
        except subprocess.TimeoutExpired:
            raise ValueError(f"no answer in {timeout:g} s")
        finally:
            stop_tree(proc)                                     # also what the reviewer left running
        if code:
            raise ValueError(f"the reviewer exited {code}")
        return verdict_in(reply.read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError) as e:
        return {"verdict": "ERROR", "defects": [f"no review: {e}"]}


def review(name, reviewer, out_dir, timeout):
    res = ask(name, reviewer, out_dir, timeout)
    if res["verdict"] == "ERROR":
        res = ask(name, reviewer, out_dir, timeout)
    return {**res, "drawing": drawing_digest(name, ALL[name]),
            "reviewed": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("check", "review"))
    p.add_argument("names", nargs="*")
    p.add_argument("--cards", action="store_true")
    p.add_argument("--reviewer", type=Path, help="a Python program to ask in place of review.sh")
    p.add_argument("--timeout", type=float, default=900)
    p.add_argument("--out", type=Path, default=HERE / "out")
    p.add_argument("--verdicts", type=Path, help="one file for every verdict, in place of the file of each part")
    a = p.parse_args(argv)
    names = list(ALL) if a.names in ([], ["all"]) else a.names
    unknown = [n for n in names if n not in ALL]
    if unknown:
        p.error("no such glyph: " + ", ".join(unknown))
    a.out.mkdir(parents=True, exist_ok=True)
    cards = a.cards or a.mode == "review"

    failed = []
    with cf.ProcessPoolExecutor(max_workers=workers.count()) as ex:
        paths = [str(a.out / f"{n}.png") if cards else None for n in names]
        for name, defects in zip(names, ex.map(gate_one, names, paths, chunksize=4)):
            if defects:
                failed.append(name)
            print(f"{name:16} gates: {'; '.join(defects) or 'OK'}")

    if a.mode == "review":
        reviewer = [sys.executable, str(a.reviewer)] if a.reviewer else ["bash", str(HERE / "review.sh")]
        where = {n: a.verdicts or HERE.parent / ("more" if n in MORE else "review") / "astra-verdicts.json" for n in names}
        stores = {p: json.loads(p.read_text(encoding="utf-8")) if p.exists() else {} for p in set(where.values())}
        lock = threading.Lock()

        def one(name):
            res = review(name, reviewer, a.out, a.timeout)
            with lock:
                stores[where[name]][name] = res
                print(f"{name:16} Astra: {res['verdict']}" + "".join(f"\n    - {d}" for d in res["defects"]), flush=True)
                if res["verdict"] != "PASS":
                    failed.append(name)
                try:
                    publish({where[name]: json.dumps(stores[where[name]], indent=1, ensure_ascii=False) + "\n"})
                except PublishError as e:
                    failed.append(name)
                    print(f"{name:16} verdict not stored: {e}", file=sys.stderr, flush=True)

        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(one, [n for n in names if n not in failed]))
    if failed:
        print("not passed: " + ", ".join(dict.fromkeys(failed)), file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
