"""icon_run.py check|review <names...|all> [--cards] [--group N] [--again] [--reviewer P] [--timeout S] [--out D] [--verdicts F]
check: the automated gates at 16 and 20 for each glyph; --cards also draws its review card.
review: the gates, the card, then one Astra call for up to --group glyphs (4 calls at a time), one verdict for each. A
glyph whose stored review judged its present drawing is not judged again unless --again is given. A call for several
glyphs may only find faults: a PASS from one is asked once more in a call for that glyph alone, and only that answer is
stored; --group 1 asks each glyph alone from the start. Each verdict is stored as it arrives, with the digest of the drawing it judged. A glyph for which a call fails, times out or gives no verdict of
its own is ERROR, is tried once more, and never counts as a pass. The exit code is 0 only when every gate and every
review passed."""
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
    return _verdict(json.loads(text))


def _verdict(v):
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


def _error(why):
    return {"verdict": "ERROR", "defects": [f"no review: {why}"]}


def verdicts_in(text, names):
    """{name: verdict or ERROR} from the reply to a call for several names, held to the same rule as a single reply: the
    whole reply is the answer. A name gets a verdict only from exactly one well formed object that names it; an object
    for a name that was not asked for counts for nothing."""
    reply = json.loads(text)
    if not isinstance(reply, dict) or set(reply) != {"reviews"} or not isinstance(reply["reviews"], list):
        raise ValueError("the reply is not one list of reviews")
    said = {}
    for entry in reply["reviews"]:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            said.setdefault(entry["name"], []).append({k: v for k, v in entry.items() if k != "name"})
    found = {}
    for name in names:
        entries = said.get(name, [])
        try:
            if len(entries) != 1:
                raise ValueError(f"the reply names it {len(entries)} times")
            found[name] = _verdict(entries[0])
        except ValueError as e:
            found[name] = _error(e)
    return found


def ask(names, reviewer, out_dir, timeout):
    """One review call for these names. A name without a fresh, whole verdict of its own is ERROR."""
    reply = out_dir / f"{names[0]}.review.json"
    try:
        reply.unlink(missing_ok=True)                           # never read the answer to an earlier drawing
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        cards = [a for n in names for a in (n, str(out_dir / f"{n}.png"), ALL[n]["meaning"])]
        proc = subprocess.Popen([*reviewer, str(reply), *cards], stdin=subprocess.DEVNULL, **kw)
        try:
            code = proc.wait(timeout)
        except subprocess.TimeoutExpired:
            raise ValueError(f"no answer in {timeout:g} s")
        finally:
            stop_tree(proc)                                     # also what the reviewer left running
        if code:
            raise ValueError(f"the reviewer exited {code}")
        text = reply.read_text(encoding="utf-8")
        return {names[0]: verdict_in(text)} if len(names) == 1 else verdicts_in(text, names)
    except (OSError, ValueError, AttributeError) as e:
        return {n: _error(e) for n in names}


def review(names, reviewer, out_dir, timeout):
    """{name: stored form of its verdict}. The names left without a verdict are asked once more, together. A PASS from a
    call that held other names too is not taken: that name is asked alone, and that answer stands in its place."""
    res = ask(names, reviewer, out_dir, timeout)
    shared = set(names) if len(names) > 1 else set()           # answered by a call for more than this name
    failed = [n for n in names if res[n]["verdict"] == "ERROR"]
    if failed:
        res.update(ask(failed, reviewer, out_dir, timeout))
        if len(failed) == 1:
            shared -= set(failed)
    for n in names:
        if n in shared and res[n]["verdict"] == "PASS":
            res.update(review([n], reviewer, out_dir, timeout))
    day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    return {n: {**res[n], "drawing": drawing_digest(n, ALL[n]), "reviewed": day} for n in names}


def judged(name, stored):
    """Whether a stored review is a verdict on the drawing as it is now."""
    return bool(stored) and stored.get("verdict") in ("PASS", "FIX") and stored.get("drawing") == drawing_digest(name, ALL[name])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("check", "review"))
    p.add_argument("names", nargs="*")
    p.add_argument("--cards", action="store_true")
    p.add_argument("--group", type=int, default=6, help="the most cards in one review call")
    p.add_argument("--again", action="store_true", help="also judge a drawing that its stored review already judged")
    p.add_argument("--reviewer", type=Path, help="a Python program to ask in place of review.sh")
    p.add_argument("--timeout", type=float, default=900)
    p.add_argument("--out", type=Path, default=HERE / "out")
    p.add_argument("--verdicts", type=Path, help="one file for every verdict, in place of the file of each part")
    a = p.parse_args(argv)
    if a.group < 1:
        p.error("--group is at least 1")
    names = list(ALL) if a.names in ([], ["all"]) else list(dict.fromkeys(a.names))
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

        def show(name, res, note=""):
            print(f"{name:16} Astra: {res['verdict']}{note}" + "".join(f"\n    - {d}" for d in res["defects"]), flush=True)
            if res["verdict"] != "PASS":
                failed.append(name)

        def one(group):
            results = review(group, reviewer, a.out, a.timeout)
            with lock:
                for name, res in results.items():
                    stores[where[name]][name] = res
                    show(name, res)
                touched = {where[n] for n in group}
                try:
                    publish({p: json.dumps(stores[p], indent=1, ensure_ascii=False) + "\n" for p in touched})
                except PublishError as e:
                    failed.extend(group)
                    print(f"{', '.join(group)}: verdicts not stored: {e}", file=sys.stderr, flush=True)

        pending = []
        for name in [n for n in names if n not in failed]:
            stored = stores[where[name]].get(name)
            if not a.again and judged(name, stored):
                show(name, stored, f" (stored review of {stored.get('reviewed')}, the drawing is unchanged; --again asks anew)")
            else:
                pending.append(name)
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(one, [pending[i:i + a.group] for i in range(0, len(pending), a.group)]))
    if failed:
        print("not passed: " + ", ".join(dict.fromkeys(failed)), file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
