"""Two programs add to the SDK at once, and what does not pass is not pushed."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
if os.name != "nt":
    import contribute



def PASS(commit, branch):
    pass


def FAIL(commit, branch):
    raise SystemExit("contribute: Build failed")


@unittest.skipIf(os.name == "nt", "the repositories are written in WSL only")
class Contribute(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        (self.root / "home").mkdir()
        (self.root / "home/.gitconfig").write_text("[user]\nname = T\nemail = t@example.invalid\n[core]\nhooksPath = /dev/null\n")
        for patch in (mock.patch.dict(os.environ, {**clean, "HOME": str(self.root / "home")}, clear=True),
                      mock.patch.object(contribute, "SDK", self.root / "sdk"), mock.patch.object(contribute, "WORK", self.root / "work")):
            patch.start()
            self.addCleanup(patch.stop)
        self.git(self.root, "init", "-q", "--bare", "-b", "main", "remote.git")
        self.git(self.root, "clone", "-q", "remote.git", "sdk")
        (self.root / "sdk/one").write_text("one")
        self.git(self.root / "sdk", "add", "-A")
        self.git(self.root / "sdk", "commit", "-qm", "one")
        self.git(self.root / "sdk", "push", "-q", "origin", "HEAD:main")
        for name in ("A", "B"):
            (self.root / name).mkdir()
            (self.root / name / "sdk.json").write_text(json.dumps({"sdk": "ImpossibleSDK", "commit": "0" * 40}))

    def git(self, folder, *arguments):
        return subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True, check=True, timeout=60).stdout.strip()

    def started(self, name, text):
        with mock.patch("builtins.print") as said:
            contribute.start()
        folder = Path(said.call_args[0][0])
        (folder / name).write_text(text)
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "-qm", name)
        return folder

    def main(self):
        return self.git(self.root / "remote.git", "rev-parse", "main")

    def test_both_arrive_and_each_program_is_pinned_to_its_own(self):
        (self.root / "sdk/edited").write_text("the SDK's own run is working here")
        first, second = self.started("a", "a"), self.started("b", "b")
        for name, folder in (("A", first), ("B", second)):
            contribute.finish(folder, self.root / name, PASS, check=lambda *_: None)
            self.assertEqual(json.loads((self.root / name / "sdk.json").read_text()), {"sdk": "ImpossibleSDK", "commit": self.main()})
            self.assertFalse(folder.exists())
        self.assertEqual(self.git(self.root / "remote.git", "ls-tree", "--name-only", "main").split(), ["a", "b", "one"])
        self.assertEqual(self.git(self.root / "sdk", "status", "--porcelain"), "?? edited")
        self.git(self.root / "sdk", "cat-file", "-e", self.main())  # the pin can be built at once

    def test_two_at_once_take_turns(self):
        """Both are proven side by side; then the check with a newer main, which both need, is one at a time."""
        folders = [self.started("a", "a"), self.started("b", "b")]
        both, inside, most, faults = threading.Barrier(2, timeout=60), [], [], []

        def proves(commit, branch):
            if both.wait() == 0:
                self.moved("newer.c")
            both.wait()

        def check(folder, modules):
            inside.append(1)
            most.append(len(inside))
            time.sleep(1)
            inside.pop()

        def run(folder, name):
            try:
                contribute.finish(folder, self.root / name, proves, check)
            except BaseException as error:
                faults.append(error)

        threads = [threading.Thread(target=run, args=pair) for pair in zip(folders, ("A", "B"))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(faults, [])
        self.assertEqual(most, [1, 1])
        self.assertEqual(self.git(self.root / "remote.git", "ls-tree", "--name-only", "main").split(), ["a", "b", "newer.c", "one"])

    def test_a_finish_that_stopped_after_the_push_goes_on(self):
        folder = self.started("a", "a")
        real, seen = contribute.git, []

        def stops(where, *arguments):
            seen.append(arguments[0])
            if arguments[0] == "fetch" and seen.count("push") == 2:  # its own branch, then main
                raise SystemExit("contribute: git fetch: no network")
            return real(where, *arguments)

        with mock.patch.object(contribute, "git", stops):
            with self.assertRaisesRegex(SystemExit, "no network"):
                contribute.finish(folder, self.root / "A", PASS)
        contribute.finish(folder, self.root / "A", FAIL)  # tested and pushed already
        self.assertEqual(json.loads((self.root / "A/sdk.json").read_text())["commit"], self.main())

    def test_a_commit_made_meanwhile_is_neither_pushed_nor_lost(self):
        for newer in (False, True):  # with a main that stands still, and with one that moved
            folder = self.started(f"a{newer}", "a")

            def late(commit, branch):
                if newer:
                    self.moved("todo/T.md")
                (folder / "late").write_text(str(newer))
                self.git(folder, "add", "-A")
                self.git(folder, "commit", "-q", "-m", "late")

            with self.assertRaisesRegex(SystemExit, "is pushed and pinned, and .* has newer work"):
                contribute.finish(folder, self.root / "A", late)
            self.assertEqual(json.loads((self.root / "A/sdk.json").read_text())["commit"], self.main())
            self.assertNotIn("late", self.git(self.root / "remote.git", "log", "--format=%s", "main"))
            self.assertIn("late", self.git(folder, "log", "--format=%s"))
        contribute.finish(folder, self.root / "A", PASS)  # and it goes in on its own proof
        self.assertEqual(self.git(self.root / "remote.git", "log", "-1", "--format=%s", "main"), "late")

    def test_a_rebase_that_is_not_over_never_counts_as_landed(self):
        folder = self.started("one", "mine")
        self.moved("one", "theirs")
        self.git(folder, "fetch", "-q", "origin")
        subprocess.run(["git", "-C", str(folder), "rebase", "-q", "origin/main"], capture_output=True, timeout=60)
        self.git(folder, "checkout", "-q", "--ours", "one")
        self.git(folder, "add", "one")
        self.assertEqual(self.git(folder, "rev-parse", "HEAD"), self.main())  # clean, and on main's own commit
        self.assertEqual(self.git(folder, "status", "--porcelain"), "")
        self.refused(folder, PASS, "is not over")
        subprocess.run(["git", "-C", str(folder), "rebase", "--skip"], capture_output=True, timeout=60)
        self.refused(folder, PASS, "main holds all of it already")  # nothing of its own is left: no pin to another's commit

    def test_a_merge_is_refused(self):
        folder = self.started("a", "a")
        mine = self.git(folder, "rev-parse", "HEAD")
        self.git(folder, "checkout", "-q", "--detach", "HEAD~1")
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "b")
        self.git(folder, "merge", "-q", "--no-ff", "-m", "merge", mine)
        self.refused(folder, PASS, "make it plain commits")

    def test_a_finish_that_stopped_while_it_waited_goes_on_with_the_same_build(self):
        folder, seen = self.started("a", "a"), []

        def stopped(commit, branch):
            seen.append((commit, branch))
            if len(seen) == 1:
                self.moved("todo/T.md")
                raise SystemExit("contribute: stopped")

        self.refused_after_move(folder, stopped)
        contribute.finish(folder, self.root / "A", stopped)
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(self.git(self.root / "remote.git", "branch", "--format=%(refname:short)"), "main")  # its branch is gone

    def test_a_receipt_counts_only_for_the_head_that_landed(self):
        """The first head lands while a second is made; the proof of the second stops: the next finish still owes it."""
        folder, seen = self.started("a", "a"), []

        def proves(commit, branch):
            seen.append(self.git(self.root / "remote.git", "log", "-1", "--format=%s", branch))
            if len(seen) == 1:
                (folder / "late").write_text("late")
                self.git(folder, "add", "-A")
                self.git(folder, "commit", "-qm", "late")
            if len(seen) == 2:
                raise SystemExit("contribute: stopped")

        for words in ("has newer work", "stopped"):
            with self.assertRaisesRegex(SystemExit, words):
                contribute.finish(folder, self.root / "A", proves)
        contribute.finish(folder, self.root / "A", proves)
        self.assertEqual(seen, ["a", "late", "late"])
        self.assertEqual(self.git(self.root / "remote.git", "ls-tree", "--name-only", "main").split(), ["a", "late", "one"])
        self.assertEqual(json.loads((self.root / "A/sdk.json").read_text())["commit"], self.main())

    def test_a_commit_made_during_the_cleanup_is_kept(self):
        folder, real = self.started("a", "a"), contribute.git

        def slow(where, *arguments):
            if "--delete" in arguments:
                self.git(folder, "commit", "-q", "--allow-empty", "-m", "late")
            return real(where, *arguments)

        with mock.patch.object(contribute, "git", slow), self.assertRaisesRegex(SystemExit, "has newer work"):
            contribute.finish(folder, self.root / "A", PASS)
        self.assertEqual(self.git(folder, "log", "-1", "--format=%s"), "late")

    def test_only_the_program_that_started_it_gets_the_pin(self):
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        os.chdir(self.root / "A")
        folder = self.started("a", "a")
        os.chdir(before)
        with self.assertRaisesRegex(SystemExit, "belongs to .*/A"):
            contribute.finish(folder, self.root / "B", PASS)
        contribute.finish(folder, self.root / "A", PASS)
        (self.root / "B/sdk.json").write_text(json.dumps({"sdk": "Other", "commit": "0"}))
        with self.assertRaisesRegex(SystemExit, "pins another SDK"):
            contribute.finish(self.started("b", "b"), self.root / "B", PASS)

    def refused_after_move(self, folder, proves):
        with self.assertRaisesRegex(SystemExit, "stopped"):
            contribute.finish(folder, self.root / "A", proves)

    def moved(self, name, text="new"):
        """Another run pushes a file to main."""
        other = self.root / "other-run"
        if not other.exists():
            self.git(self.root, "clone", "-q", "remote.git", "other-run")
        self.git(other, "pull", "-q", "origin", "main")
        (other / name).parent.mkdir(parents=True, exist_ok=True)
        (other / name).write_text(text)
        self.git(other, "add", "-A")
        self.git(other, "commit", "-qm", name)
        self.git(other, "push", "-q", "origin", "HEAD:main")

    def test_the_lock_is_free_while_github_proves(self):
        import fcntl

        def proves(commit, branch):
            with open(self.root / "sdk/.git/contribute.lock", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            raise SystemExit("contribute: Build failed")

        self.refused(self.started("a", "a"), proves, "Build failed")

    def test_code_that_reached_main_meanwhile_is_checked_with_it(self):
        (self.root / "sdk/tests").mkdir()
        for module, names in {"test_text": "text.c", "test_thread": "thread.c", "test_apps": "text.c thread.c"}.items():
            (self.root / f"sdk/tests/{module}.py").write_text(names)
        self.git(self.root / "sdk", "add", "-A")
        self.git(self.root / "sdk", "commit", "-qm", "tests")
        self.git(self.root / "sdk", "push", "-q", "origin", "HEAD:main")
        seen = []

        def check(folder, modules):
            seen.append((sorted(p.name for p in folder.iterdir() if p.suffix == ".c"), modules))
            if len(seen) == 1:
                self.moved("worker.c")  # main moves during the check too: both are looked at again
            if len(seen) == 3:
                raise subprocess.CalledProcessError(1, "build")

        folder = self.started("text.c", "a")
        contribute.finish(folder, self.root / "A", lambda *_: (self.moved("thread.c"), self.moved("tests/test_worker.py", "text.c")), check)
        self.assertEqual(seen, [(["text.c", "thread.c"], ["test_text", "test_thread", "test_worker"]), (["text.c", "thread.c", "worker.c"], ["test_text", "test_thread", "test_worker"])])
        folder, before = self.started("b.c", "b"), []
        with self.assertRaises(subprocess.CalledProcessError):
            contribute.finish(folder, self.root / "B", lambda *_: (self.moved("thread.c", "newer"), before.append(self.main())), check)
        self.assertEqual(self.main(), before[0])
        contribute.finish(self.started("d.c", "d"), self.root / "B", lambda *_: self.moved("todo/T.md"), None)  # only a record is new: nothing to check

    ALL = ["live", *(f"build ({system}, ~/x, {i}/{count})" for system, count in (("ubuntu-latest", 2), ("windows-latest", 4)) for i in range(1, count + 1))]

    def look(self, build=("completed", "success"), hook=("completed", "success"), jobs=(), names=None):
        """One reply of GitHub: its two runs, and how those jobs of Build stand that are not green."""
        runs = [{"id": i, "name": name, "status": at[0], "conclusion": at[1], "html_url": f"https://example.invalid/{i}"} for i, name, at in ((7, "Build", build), (8, "pre-commit commits", hook)) if at]
        jobs = dict(jobs)
        return runs, {7: [{"id": i, "name": name, "status": "completed" if jobs.get(name, "success") else "in_progress", "conclusion": jobs.get(name, "success")} for i, name in enumerate(names or self.ALL)],
                      8: [{"id": 99, "name": "hooks", "status": hook[0], "conclusion": hook[1]}] if hook else []}

    def proven(self, *looks):
        left, state = iter(looks), {}

        def github(path, *options):
            if path.startswith("runs?"):
                state["now"] = next(left)
                if state["now"] is None:
                    raise subprocess.CalledProcessError(1, "gh")
                return json.dumps({"workflow_runs": state["now"][0]})
            if path.endswith("/logs"):
                self.assertIn("--allow-escape-sequences", options)  # gh refuses a log with colours otherwise
                return "2026-12-22T00:00:00.1Z test_a ... ok\n2026-12-22T00:00:00.1Z \x1b[31mFAIL: test_b (test_x.X)\n"
            return json.dumps({"jobs": state["now"][1][int(path.split("/")[1])]})

        with mock.patch.object(contribute, "github", github), mock.patch("builtins.print"):
            contribute.proven("c" * 40, "contribute/x", every=0)
        self.assertEqual(list(left), [])  # it did not stop before the last look

    def test_github_is_waited_for_until_all_is_green(self):
        going = ("in_progress", None)
        self.proven(None, self.look(build=None), self.look(going, jobs={"live": None}), None,
                    self.look(hook=None),  # one that is not listed yet
                    self.look(hook=going), self.look())
        with mock.patch.object(contribute, "PROOF_LIMIT", -1), self.assertRaisesRegex(SystemExit, "finish again"):
            self.proven(self.look(going, jobs={"live": None}))

    def test_the_first_job_that_fails_ends_the_wait_and_is_told(self):
        going = ("in_progress", None)
        with self.assertRaisesRegex(SystemExit, r"(?s)example.invalid/7.*live: failure.*FAIL: test_b \(test_x.X\)"):
            self.proven(self.look(going, jobs={"live": None}), self.look(going, jobs={"live": "failure", self.ALL[1]: None}))
        with self.assertRaisesRegex(SystemExit, "pre-commit commits failed"):
            self.proven(self.look(going, ("completed", "failure"), jobs={"live": None}))
        with self.assertRaisesRegex(SystemExit, "Build failed"):
            self.proven(self.look(("completed", "cancelled")))

    def test_a_green_build_that_left_something_out_proves_nothing(self):
        for name in ("live", self.ALL[-1]):
            with self.assertRaisesRegex(SystemExit, "did not run"):
                self.proven(self.look(jobs={name: "skipped"}))
            with self.assertRaisesRegex(SystemExit, "did not run"):
                self.proven(self.look(names=[other for other in self.ALL if other != name]))
        runs, jobs = self.look()
        for hook in ([], [{**jobs[8][0], "conclusion": "skipped"}]):
            with self.assertRaisesRegex(SystemExit, "did not run pre-commit commits"):
                self.proven((runs, {**jobs, 8: hook}))

    def refused(self, folder, test, words, program="A"):
        before, pin = self.main(), (self.root / "A/sdk.json").read_text()
        with self.assertRaisesRegex((SystemExit, subprocess.CalledProcessError), words):
            contribute.finish(folder, self.root / program, test)
        self.assertEqual((self.main(), (self.root / "A/sdk.json").read_text()), (before, pin))

    def test_nothing_is_pushed_that_fails_conflicts_or_is_not_committed(self):
        self.refused(self.started("a", "a"), FAIL, "Build failed")
        first, second = self.started("one", "mine"), self.started("one", "theirs")
        contribute.finish(second, self.root / "B", PASS)
        head = self.git(first, "rev-parse", "HEAD")
        self.refused(first, PASS, "does not fit on the newest main")
        self.assertEqual(self.git(first, "rev-parse", "HEAD"), head)  # the program's folder is as it was
        self.assertEqual(self.git(first, "status", "--porcelain"), "")
        third = self.started("c", "c")
        (third / "c").write_text("changed")
        self.refused(third, PASS, "not committed")
        self.git(third, "checkout", "-q", "c")
        self.git(third, "update-index", "--assume-unchanged", "c")
        (third / "c").write_text("good")  # what is committed is what is tested

        def committed(commit, branch):
            self.assertEqual(self.git(self.root / "remote.git", "show", f"{branch}:c"), "c")
            raise SystemExit("contribute: Build failed")

        self.refused(third, committed, "Build failed")
        other = self.root / "work/foreign"
        self.git(self.root, "init", "-q", "other")
        self.git(self.root / "other", "commit", "-q", "--allow-empty", "-m", "x")
        self.git(self.root / "other", "worktree", "add", "-q", "--detach", str(other))
        self.refused(other, PASS, "not a folder that start made")
        self.refused(self.root / "sdk", PASS, "not a folder that start made")
        by_hand = self.root / "work/by-hand"
        self.git(self.root / "sdk", "worktree", "add", "-q", "--detach", str(by_hand))
        self.git(by_hand, "commit", "-q", "--allow-empty", "-m", "x")
        self.refused(by_hand, PASS, "not a folder that start made")
        self.refused(third, PASS, "is not a program's folder", program="home")


if __name__ == "__main__":
    unittest.main()
