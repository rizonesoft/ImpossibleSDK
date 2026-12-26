"""Keep records-only SDK pins verifiable against the last full main Build."""
import json
import os
from pathlib import Path
import re
import subprocess
import time

# The jobs of a full Build, as .github/workflows/build.yml starts them. Tests and messages read them here.
LIVE = 4
SHARDS = {"ubuntu-latest": 3, "windows-latest": 6}
WAIT = 45 * 60  # seconds for the Build of the code to end: its jobs take up to 25 minutes, and it may first wait for machines


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def candidates(event, before, read=git):
    """Return possible full Build tips, or require the entire matrix on this push."""
    if event != "push" or not before or before == "0"*40:
        return []
    code = read("log", "-1", "--first-parent", "--format=%H", "HEAD", "--", ".",
                ":(exclude)todo/**", ":(exclude)docs/reviews/**")
    if not code:
        return []
    # A push can end in a review commit. Only the first push containing code
    # can prove it, and only when the rest of that push changed records alone.
    chain = [code, *read("rev-list", "--first-parent", "--reverse", code+"..HEAD").splitlines()]
    if before not in chain[:-1]:
        return []
    return chain[:chain.index(before)+1]


def github(path):
    return json.loads(subprocess.check_output(["gh", "api", "repos/{owner}/{repo}/actions/" + path]))


def missing(jobs):
    """What a full Build has to run and these green jobs do not hold."""
    required = {f"live ({i}/{LIVE})" for i in range(1, LIVE+1)}
    for system, count in SHARDS.items():
        required.update(f"{system} {i}/{count}" for i in range(1, count+1))
    for job in jobs:
        if job["conclusion"] != "success":
            continue
        match = re.fullmatch(r"build \(([^,]+), .+, (\d+/\d+)\)", job["name"])
        required.discard(" ".join(match.groups()) if match else job["name"])
    return sorted(required)


def proof(chain, api=github, clock=time.monotonic, sleep=time.sleep):
    """The green full Build of the code, waited for while it runs. None: it did not end in time, so nothing is known about the code yet."""
    until = clock() + WAIT
    for sha in chain:
        def newest():
            return next(iter(api("workflows/build.yml/runs?branch=main&event=push&head_sha=" + sha)["workflow_runs"]), None)
        run = newest()
        if run is None:
            continue
        while run["status"] != "completed":
            if clock() >= until:
                return None
            sleep(60)
            run = newest() or run
        if (run["head_sha"] != sha or run["head_branch"] != "main" or run["event"] != "push"
                or run["conclusion"] != "success"):
            raise RuntimeError(f"Expected a green main Build for {sha}, got {run['html_url']}")
        jobs = api(f"runs/{run['id']}/jobs")["jobs"]
        for job in jobs:
            if job["conclusion"] != "success":
                raise RuntimeError(f"{run['html_url']} did not pass {job['name']}")
        if missing(jobs):
            raise RuntimeError(f"{run['html_url']} lacks {missing(jobs)}")
        return run
    raise RuntimeError(f"No full main Build for {chain[0]}")


def main():
    chain = candidates(os.environ["GITHUB_EVENT_NAME"], os.environ.get("BEFORE"))
    run = proof(chain) if chain else None
    if run:
        message = f"Code {chain[0]} passed all {sum(SHARDS.values())} shards and all {LIVE} live jobs in [Build {run['head_sha']}]({run['html_url']})."
    else:
        message = f"Run all {sum(SHARDS.values())} build shards and all {LIVE} live jobs on this revision."
    print(message)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        print(message, file=summary)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        print("full=" + ("false" if run else "true"), file=output)


if __name__ == "__main__":
    main()
