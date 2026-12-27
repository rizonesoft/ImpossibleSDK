"""Two programs add to the SDK at once, and what does not pass is not pushed."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / folder) for folder in ("tools", "scripts")]
import build_scope
import private_desktop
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
        self.refreshed = contribute.refreshed  # these repositories hold nothing to build
        without = mock.patch.object(contribute, "refreshed")
        without.start()
        self.addCleanup(without.stop)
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
        return subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True, check=True, timeout=300).stdout.strip()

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
            contribute.finish(folder, self.root / name, PASS)
            self.assertEqual(json.loads((self.root / name / "sdk.json").read_text()), {"sdk": "ImpossibleSDK", "commit": self.main()})
            self.assertFalse(folder.exists())
        self.assertEqual(self.git(self.root / "remote.git", "ls-tree", "--name-only", "main").split(), ["a", "b", "one"])
        self.assertEqual(self.git(self.root / "sdk", "status", "--porcelain"), "?? edited")
        self.git(self.root / "sdk", "cat-file", "-e", self.main())  # the pin can be built at once

    def test_a_prune_of_git_beside_it_stops_no_start(self):
        """git takes a worktree away that it only just lists, which ended a Build."""
        real, met = contribute.git, []
        def git(folder, *arguments, **more):
            if arguments[:2] == ("worktree", "add") and len(met) < 2:
                met.append(arguments)
                raise SystemExit("contribute: git worktree: fatal: could not open '.git/worktrees/sdk-bc9qm5am/locked' for writing: No such file or directory")
            return real(folder, *arguments, **more)
        with mock.patch.object(contribute, "git", git):
            self.assertTrue((self.started("a", "a") / "one").is_file())
        self.assertEqual(len(met), 2)
        for fault, tries in (("invalid reference: origin/main", 1), ("could not open '.git/worktrees/x/locked' for writing: No such file or directory", 5),
                             ("failed to read .git/worktrees/x/commondir: No such file or directory", 5)):
            with mock.patch.object(contribute, "git", side_effect=SystemExit(f"contribute: git worktree: fatal: {fault}")) as asked, self.assertRaises(SystemExit):
                contribute.checkout(self.root / "x", "origin/main")
            self.assertEqual(asked.call_count, tries)

    def test_a_worktree_that_comes_or_goes_beside_it_stops_nothing(self):
        """git reads the list of all worktrees first, and one that another command is just making has no files yet, which ended a Build."""
        real, met = contribute.git, []
        half = "contribute: git worktree: fatal: failed to read .git/worktrees/sdk-mtud7elo/commondir: No such file or directory"
        def git(folder, *arguments, **more):
            step = arguments[:2] if arguments[0] == "worktree" else arguments[:1]
            if step in (("fetch",), ("worktree", "add"), ("worktree", "remove")) and step not in met:
                met.append(step)
                raise SystemExit(half)
            return real(folder, *arguments, **more)
        with mock.patch.object(contribute, "git", git):
            folder = self.started("a", "a")
            contribute.finish(folder, self.root / "A", PASS)
        self.assertEqual(sorted(met), [("fetch",), ("worktree", "add"), ("worktree", "remove")])
        self.assertFalse(folder.exists())

    def test_two_at_once_both_arrive(self):
        """Both are proven and built side by side: only the push takes turns, and whoever comes second builds once more."""
        folders = [self.started("a", "x"), self.started("b", "y")]
        both, faults = threading.Barrier(2, timeout=60), []

        def run(folder, name):
            try:
                contribute.finish(folder, self.root / name, lambda *_: both.wait())
            except BaseException as error:
                faults.append(error)

        threads = [threading.Thread(target=run, args=pair) for pair in zip(folders, ("A", "B"))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(faults, [])
        self.assertEqual(self.git(self.root / "remote.git", "ls-tree", "--name-only", "main").split(), ["a", "b", "one"])

    def test_no_test_runs_on_this_machine_and_a_slow_step_holds_nobody_up(self):
        """Two healthy contributions were stopped by a limit of 30 minutes while the machine was busy with a third."""
        import fcntl
        self.with_size()
        (self.root / "sdk/tests").mkdir()
        (self.root / "sdk/tests/test_text.py").write_text(f"open({str(self.root / 'ran')!r}, 'w')  # mine.c, theirs.d, README.md")
        self.git(self.root / "sdk", "add", "-A")
        self.git(self.root / "sdk", "commit", "-qm", "test")
        self.git(self.root / "sdk", "push", "-q", "origin", "HEAD:main")
        import prove
        real, steps, held = prove._run_tree, [], []

        def step(command, **more):
            steps.append(command)
            self.assertGreaterEqual(more["timeout"], 6 * 60 * 60)
            with open(self.root / "sdk/.git/contribute.lock", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # refused if this step ran at the landing's turn
            return real(command, **more)

        with mock.patch.object(prove, "_run_tree", step):
            contribute.finish(self.started("mine.c", "1"), self.root / "A", lambda *_: held or held.append(self.moved("theirs.c")))
        self.assertFalse((self.root / "ran").exists())
        self.assertEqual([c for c in steps if "unittest" in c or "tests" in " ".join(c)], [])
        self.assertEqual(len([c for c in steps if "--no-test" in c]), 2)  # before GitHub is asked, and with the newer code

    def test_the_commits_that_a_review_names_stay_on_main(self):
        folder = self.started("two", "two")
        seen = self.git(folder, "rev-parse", "HEAD")
        (folder / "docs/reviews").mkdir(parents=True)
        (folder / "docs/reviews/a.md").write_text(f"- Candidate: {seen}\n")
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "-qm", "a review")
        main = [self.main()]

        def move(name):  # main gets a commit of somebody else
            (self.root / "sdk" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / "sdk" / name).write_text(name)
            self.git(self.root / "sdk", "fetch", "-q")
            self.git(self.root / "sdk", "checkout", "-q", "-B", "main", "origin/main")
            self.git(self.root / "sdk", "add", "-A")
            self.git(self.root / "sdk", "commit", "-qm", name)
            self.git(self.root / "sdk", "push", "-q", "origin", "HEAD:main")
            main.append(self.main())
        move("three")
        proven = []

        def prove(commit, branch):
            proven.append(commit)
            move("docs/reviews/of-another.md")  # a record: this one is not proven again
        contribute.finish(folder, self.root / "A", prove=prove)
        self.assertEqual(len(proven), 1)
        for commit in (seen, *main):
            self.git(self.root / "remote.git", "merge-base", "--is-ancestor", commit, "main")
        self.assertEqual(self.git(self.root / "remote.git", "ls-tree", "-r", "--name-only", "main").split(), ["docs/reviews/a.md", "docs/reviews/of-another.md", "one", "three", "two"])
        self.assertEqual(self.git(self.root / "remote.git", "log", "-1", "--format=%s", "main"), contribute.KEPT)
        self.assertEqual(self.git(self.root / "remote.git", "rev-list", "--count", "--merges", "main"), "1")

    def test_a_finish_that_stopped_after_the_push_goes_on(self):
        folder = self.started("a", "a")
        real, seen = contribute.git, []

        def stops(where, *arguments, **more):
            seen.append(arguments[0])
            if arguments[0] == "fetch" and seen.count("push") == 2:  # its own branch, then main
                raise SystemExit("contribute: git fetch: no network")
            return real(where, *arguments, **more)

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
        self.assertEqual(self.git(self.root / "remote.git", "log", "-1", "--format=%s", "main^2"), "late")

    def test_a_rebase_that_is_not_over_never_counts_as_landed(self):
        folder = self.started("one", "mine")
        self.moved("one", "theirs")
        self.git(folder, "fetch", "-q", "origin")
        subprocess.run(["git", "-C", str(folder), "rebase", "-q", "origin/main"], capture_output=True, timeout=300)
        self.git(folder, "checkout", "-q", "--ours", "one")
        self.git(folder, "add", "one")
        self.assertEqual(self.git(folder, "rev-parse", "HEAD"), self.main())  # clean, and on main's own commit
        self.assertEqual(self.git(folder, "status", "--porcelain"), "")
        self.refused(folder, PASS, "is not over")
        subprocess.run(["git", "-C", str(folder), "rebase", "--skip"], capture_output=True, timeout=300)
        self.refused(folder, PASS, "main holds all of it already")  # nothing of its own is left: no pin to another's commit

    def test_a_merge_of_the_author_keeps_what_it_holds(self):
        """What does not fit is solved in the folder with a merge, so that no reviewed commit gets another hash."""
        folder = self.started("one", "mine")
        mine = self.git(folder, "rev-parse", "HEAD")
        self.moved("one", "theirs")
        self.refused(folder, PASS, "git merge origin/main")
        self.git(folder, "fetch", "-q", "origin")
        subprocess.run(["git", "-C", str(folder), "merge", "-q", "origin/main"], capture_output=True, timeout=300)
        (folder / "one").write_text("both")
        self.git(folder, "add", "one")
        self.git(folder, "commit", "-qm", "solved")
        self.moved("newer.c")
        contribute.finish(folder, self.root / "A", PASS)
        self.assertEqual(self.git(self.root / "remote.git", "show", "main:one"), "both")
        self.git(self.root / "remote.git", "merge-base", "--is-ancestor", mine, "main")

    PLAN = """import pathlib, subprocess, sys
for path in sorted(pathlib.Path("todo").glob("T*.md")):
    for commit in path.read_text().split("stamp ")[1:]:
        subprocess.run(["git", "merge-base", "--is-ancestor", commit.split()[0], "HEAD"], check=True)
made = "".join(f"{path.name} {path.read_text().count('[x]')}\\n" for path in sorted(pathlib.Path("todo").glob("T*.md")))
plan = pathlib.Path("todo/implementation-plan.md")
if "--sync" in sys.argv:
    plan.write_text("Progress\\n" + made)
elif plan.read_text() != "Progress\\n" + made:
    sys.exit("stale")
"""

    def test_a_stamped_section_lands_though_main_changed_the_plan_meanwhile(self):
        """The plan is generated: main and the contribution both changed it, and a stamp names a commit by its hash."""
        self.lands_with_its_plan("todo/implementation-plan.md", {})

    def test_the_plan_is_where_the_project_has_it(self):
        self.lands_with_its_plan("todo/made/plan.md", {"todo/plan.json": '{"layout": {"plan": "todo/made/plan.md"}}'})

    def lands_with_its_plan(self, plan, more):
        sdk = self.root / "sdk"
        for name, text in {"scripts/todo-graph.py": self.PLAN.replace("todo/implementation-plan.md", plan), "todo/T1.md": "[ ]", plan: "Progress\nT1.md 0\n", **more}.items():
            (sdk / name).parent.mkdir(parents=True, exist_ok=True)
            (sdk / name).write_text(text)
        self.git(sdk, "add", "-A")
        self.git(sdk, "commit", "-qm", "a plan")
        self.git(sdk, "push", "-q", "origin", "HEAD:main")
        folder = self.started("a.c", "a")
        built = self.git(folder, "rev-parse", "HEAD")

        def planned(where, name, text):
            (where / "todo" / name).write_text(text)
            private_desktop.run([sys.executable, "scripts/todo-graph.py", "plan", "--sync"], cwd=where, check=True, timeout=300)
            self.git(where, "add", "-A")
            self.git(where, "commit", "-qm", f"todo: {name}")
        planned(folder, "T2.md", f"[x] stamp {built}")
        for number in (3, 4):  # before the finish, and while GitHub proves
            self.git(sdk, "fetch", "-q")
            self.git(sdk, "checkout", "-q", "-B", "main", "origin/main")
            planned(sdk, f"T{number}.md", "[x]")
            if number == 3:
                self.git(sdk, "push", "-q", "origin", "HEAD:main")
        asked = []

        def proves(commit, branch):
            asked.append(commit)
            if len(asked) == 1:
                self.git(sdk, "push", "-q", "origin", "HEAD:main")
        contribute.finish(folder, self.root / "A", proves)
        remote = self.root / "remote.git"
        self.assertEqual(self.git(remote, "show", f"main:{plan}"), "Progress\nT1.md 0\nT2.md 1\nT3.md 1\nT4.md 1")
        for commit in self.git(remote, "rev-list", "main", "--", "todo").split():  # as the hook asks of each commit
            with tempfile.TemporaryDirectory(dir=self.root) as temp:
                self.git(self.root, "clone", "-q", "remote.git", temp)
                self.git(temp, "checkout", "-q", commit)
                private_desktop.run([sys.executable, "scripts/todo-graph.py", "plan", "--check"], cwd=temp, check=True, timeout=300)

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

        def slow(where, *arguments, **more):
            if "--delete" in arguments:
                self.git(folder, "commit", "-q", "--allow-empty", "-m", "late")
            return real(where, *arguments, **more)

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

    BUILD = """import pathlib
pathlib.Path("made").write_text(str(sum(len(p.read_text()) for p in pathlib.Path(".").glob("*.c"))))
"""
    SITE = """import pathlib, re, sys
part = r"(<!-- site:small -->\\n\\n).*?(\\n<!-- /site:small -->)"
readme, size = pathlib.Path("README.md"), pathlib.Path("made").read_text()
text = readme.read_text()
want = re.sub(part, lambda m: f"{m[1]}The sample is {size} KB.{m[2]}", text, flags=re.S)
if "--sync" in sys.argv:
    readme.write_text(want)
elif text != want or pathlib.Path("drifted.c").exists():
    sys.exit("README.md: the small part is not what the code says")
"""

    def with_size(self):
        """An SDK whose README.md names a size that the build measures."""
        sdk = self.root / "sdk"
        for name, text in {"tools/build.py": self.BUILD, "tools/site/build.py": self.SITE, "scripts/hooks/pre-commit": "[ ! -e refused.c ] || { echo stale; exit 1; }\n", ".gitignore": "made\n",
                           "README.md": "# SDK\n\n<!-- site:small -->\n\nThe sample is 0 KB.\n<!-- /site:small -->\n\nBy hand.\n"}.items():
            (sdk / name).parent.mkdir(parents=True, exist_ok=True)
            (sdk / name).write_text(text)
        self.git(sdk, "add", "-A")
        self.git(sdk, "commit", "-qm", "size")
        self.git(sdk, "push", "-q", "origin", "HEAD:main")
        real = mock.patch.object(contribute, "refreshed", self.refreshed)
        real.start()
        self.addCleanup(real.stop)

    def size_is_right(self, commit):
        """The site's check, on that commit by itself."""
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            self.git(self.root, "clone", "-q", "remote.git", temp)
            self.git(temp, "checkout", "-q", commit)
            for command in (["tools/build.py"], ["tools/site/build.py", "--check"]):
                private_desktop.run([sys.executable, *command], cwd=temp, check=True, timeout=300)
            return Path(temp, "README.md").read_text()

    def test_two_that_both_change_the_size_land_one_after_the_other(self):
        """The size in README.md is made again before GitHub is asked and on every newer main, whether or not its author did."""
        self.with_size()
        first, second = self.started("a.c", "1234567"), self.started("b.c", "12345")
        (second / "README.md").write_text((second / "README.md").read_text().replace("is 0 KB", "is 5 KB").replace("By hand.", "By hand, and more."))
        self.git(second, "commit", "-qam", "its own size")
        asked = []

        def proves(commit, branch):
            asked.append(self.size_is_right(commit))
            if len(asked) == 1:
                contribute.finish(first, self.root / "A", lambda commit, _: self.size_is_right(commit))
                self.assertIn("is 7 KB", self.size_is_right("main"))

        contribute.finish(second, self.root / "B", proves)
        self.assertIn("is 5 KB", asked[0])
        text = self.size_is_right("main")
        self.assertIn("is 12 KB", text)
        self.assertIn("By hand, and more.", text)

    def test_what_a_quick_check_refuses_is_not_sent_to_github(self):
        """The hook and the site's check each stop it."""
        self.with_size()
        for name in ("refused.c", "drifted.c"):
            with self.subTest(name):
                folder = self.started(name, "1")
                with self.assertRaises(subprocess.CalledProcessError):
                    contribute.finish(folder, self.root / "A", lambda *_: self.fail("GitHub was asked"))
                self.assertEqual(self.git(self.root / "remote.git", "branch", "--list", "contribute/*"), "")

    def test_no_branch_of_the_author_moves(self):
        """Git can take the branches along that point into a rebase: here they are the author's own."""
        self.git(self.root / "sdk", "config", "rebase.updateRefs", "true")
        folder = self.started("a", "a")
        self.git(folder, "branch", "keep")
        (folder / "b").write_text("b")
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "-qm", "b")
        before = self.git(folder, "rev-parse", "keep")
        self.moved("newer.c")
        contribute.finish(folder, self.root / "A", PASS)
        self.assertEqual(self.git(self.root / "sdk", "rev-parse", "keep"), before)

    def test_the_figure_is_of_its_own_build(self):
        """Whoever finishes may work with another build, which the site's tool would take the sizes from."""
        self.with_size()
        site = self.root / "sdk/tools/site/build.py"
        site.write_text("import os\nassert os.environ['IMPOSSIBLE_BUILD'].startswith(os.getcwd()), os.environ['IMPOSSIBLE_BUILD']\n" + site.read_text())
        self.git(self.root / "sdk", "commit", "-qam", "which build")
        self.git(self.root / "sdk", "push", "-q", "origin", "HEAD:main")
        with mock.patch.dict(os.environ, {"IMPOSSIBLE_BUILD": str(self.root)}):
            contribute.finish(self.started("a.c", "1"), self.root / "A", PASS)

    def test_new_records_count_for_a_change_of_the_plan_or_the_site(self):
        for name, times in (("a.c", 1), ("site/status.json", 2)):
            with self.subTest(name):
                seen = []
                (self.root / "sdk/site").mkdir(exist_ok=True)
                with mock.patch("builtins.print") as said:
                    contribute.start()
                folder = Path(said.call_args[0][0])
                (folder / name).parent.mkdir(exist_ok=True)
                (folder / name).write_text(name)
                self.git(folder, "add", "-A")
                self.git(folder, "commit", "-qm", name)
                with mock.patch.object(contribute, "refreshed", lambda *_: seen.append(1)):
                    contribute.finish(folder, self.root / "A", lambda *_: self.moved("todo/T.md", name))
                self.assertEqual(len(seen), times)

    def test_the_readme_that_github_proved_is_the_one_that_lands(self):
        """main moves before the finish, so that it is a merge, and gets a record while GitHub proves: nothing is built again then."""
        self.with_size()
        folder = self.started("a.c", "1234567")
        self.moved("b.c", "12")
        contribute.finish(folder, self.root / "A", lambda *_: self.moved("docs/reviews/another.md"))
        self.assertIn("is 9 KB", self.size_is_right("main"))
        self.git(self.root / "remote.git", "show", "main:docs/reviews/another.md")

    def test_a_merge_of_the_author_with_the_words_of_the_tool_keeps_what_it_holds(self):
        folder = self.started("a", "a")
        self.moved("b", "b")
        self.git(folder, "fetch", "-q", "origin")
        self.git(folder, "merge", "-q", "--no-commit", "origin/main")
        (folder / "of-the-merge").write_text("mine")
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "-qm", contribute.KEPT)
        self.moved("c", "c")
        contribute.finish(folder, self.root / "A", PASS)
        self.assertEqual(self.git(self.root / "remote.git", "show", "main:of-the-merge"), "mine")

    def test_only_generated_parts_of_the_readme_are_merged_that_way(self):
        import readme_merge
        import re as regex
        source = (Path(__file__).resolve().parents[1] / "tools/site/build.py").read_text(encoding="utf-8")
        made = source[source.index("def regions(self)"):source.index("def readme(self")]
        given = regex.findall(r'"([\w-]+)": ', made[made.rindex("return {"):])
        self.assertIn("small", given)
        self.assertEqual(sorted(given), sorted(readme_merge.PARTS))
        part = "<!-- site:{0} -->\n\n{{}}\n<!-- /site:{0} -->\n"
        page = part.format("small") + "\nbetween\n\n" + part.format("small") + "\nand\n\n" + part.format("example")
        paths = [self.root / name for name in ("base", "ours", "theirs")]
        for path, text in zip(paths, (page.format(1, "old", "old"), page.format(2, "old", "old"), page.format(3, "new", "newer"))):
            path.write_text(text)
        done = private_desktop.run([sys.executable, readme_merge.__file__, *map(str, paths)], timeout=300)
        self.assertEqual((done.returncode, paths[1].read_text()), (0, page.format(2, "new", "newer")))

    def test_the_lock_is_free_while_github_proves(self):
        import fcntl

        def proves(commit, branch):
            with open(self.root / "sdk/.git/contribute.lock", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            raise SystemExit("contribute: Build failed")

        self.refused(self.started("a", "a"), proves, "Build failed")

    def test_what_has_to_do_with_code_that_reached_main_is_proven_with_it(self):
        """The same file, a file that names one of this, one that this names: GitHub sees both together. Other code is built with it here."""
        for ours, theirs, proofs in ((("a.c", "1"), ("b.c", "2"), 1), (("a.c", "1"), ("tests/test_a.py", "reads a.c"), 2), (("user.c", "#include <list.h>"), ("list.h", "2"), 2), (("user.c", "#include <café.h>"), ("café.h", "2"), 2), ((" user.c", "#include <list.h>"), ("list.h", "2"), 2),
                                     (("a.c", "1"), ("README.md", "a.c"), 1), (("a.c", "1"), ("todo/T.md", "a.c"), 1)):
            with self.subTest(ours=ours, theirs=theirs):
                folder, seen = self.started(*ours), []

                def proves(commit, branch):
                    seen.append(self.git(self.root / "remote.git", "ls-tree", "-rz", "--name-only", branch).split("\0"))
                    if len(seen) == 1:
                        self.moved(theirs[0], theirs[1] + str(time.monotonic_ns()))

                contribute.finish(folder, self.root / "A", proves)
                self.assertEqual(len(seen), proofs)
                self.assertIn(theirs[0], self.git(self.root / "remote.git", "ls-tree", "-rz", "--name-only", "main").split("\0"))
                if proofs == 2:
                    self.assertIn(theirs[0], seen[1])
                self.git(self.root / "other-run", "pull", "-q", "origin", "main")
                self.git(self.root / "other-run", "rm", "-q", ours[0], theirs[0])
                self.git(self.root / "other-run", "commit", "-qm", "clear")
                self.git(self.root / "other-run", "push", "-q", "origin", "HEAD:main")

    def test_a_file_that_both_changed_is_proven_again(self):
        (self.root / "sdk/both").write_text("".join(f"{i}\n" for i in range(30)))
        self.git(self.root / "sdk", "add", "-A")
        self.git(self.root / "sdk", "commit", "-qm", "both")
        self.git(self.root / "sdk", "push", "-q", "origin", "HEAD:main")
        text, seen = (self.root / "sdk/both").read_text(), []

        def proves(commit, branch):
            seen.append(self.git(self.root / "remote.git", "show", f"{branch}:both"))
            if len(seen) == 1:
                self.moved("both", text + "theirs\n")

        contribute.finish(self.started("both", "mine\n" + text), self.root / "A", proves)
        self.assertEqual([("mine" in s, "theirs" in s) for s in seen], [(True, False), (True, True)])
        self.assertEqual(self.git(self.root / "remote.git", "branch", "--format=%(refname:short)"), "main")  # no branch is left

    def two(self, first, second, texts=(("a.c", "1"), ("user.py", "reads a.c")), said=None):
        """Finish two contributions that have to do with each other, the second once the first is being proven: how each ended, and what GitHub saw."""
        folders, seen, taken, ended = [self.started(*text) for text in texts], {"A": [], "B": []}, threading.Event(), {}

        def run(name, folder, proves):
            def prove(commit, branch):
                seen[name].append(self.git(self.root / "remote.git", "ls-tree", "-r", "--name-only", branch).split())
                taken.set()
                proves(len(seen[name]))
            try:
                contribute.finish(folder, self.root / name, prove)
            except BaseException as error:
                ended[name] = error
            taken.set()
        with mock.patch.object(contribute.wait_for, "__defaults__", (0.05,)), mock.patch("builtins.print", lambda *words, **_: said is None or said.append(" ".join(map(str, words)))):
            one = threading.Thread(target=run, args=("A", folders[0], lambda n: first(n, seen)))
            one.start()
            taken.wait(60)
            two = threading.Thread(target=run, args=("B", folders[1], lambda n: second(n, seen)))
            two.start()
            for thread in (one, two):
                thread.join(100)
                self.assertFalse(thread.is_alive())
        return ended, seen

    def holds(self):
        return self.git(self.root / "remote.git", "ls-tree", "-r", "--name-only", "main").split()

    @staticmethod
    def until(what):
        end = time.monotonic() + 60
        while not what():
            if time.monotonic() > end:
                raise AssertionError("it did not come")
            time.sleep(0.02)

    def test_two_that_have_to_do_with_each_other_land_in_order_from_one_proof_each(self):
        ended, seen = self.two(lambda n, seen: self.until(lambda: seen["B"]), lambda n, seen: self.assertNotIn("a.c", self.holds()))
        self.assertEqual(ended, {})
        self.assertEqual(seen, {"A": [["a.c", "one"]], "B": [["a.c", "one", "user.py"]]})
        self.assertEqual(self.holds(), ["a.c", "one", "user.py"])
        self.assertEqual(json.loads((self.root / "B/sdk.json").read_text())["commit"], self.main())
        self.assertNotEqual(json.loads((self.root / "A/sdk.json").read_text())["commit"], self.main())

    def test_a_failure_below_brings_a_proof_without_it_and_nothing_of_it_to_main(self):
        for second_fails in (False, True):  # what fails together is not told as the fault of the second
            with self.subTest(second_fails=second_fails):
                def first(n, seen):
                    self.until(lambda: seen["B"])
                    time.sleep(0.3)
                    self.assertEqual(self.holds(), ["one"])
                    raise contribute.Failed("contribute: Build failed")

                def second(n, seen):
                    if second_fails and n == 1:
                        raise contribute.Failed("contribute: Build failed too")
                ended, seen = self.two(first, second)
                self.assertEqual({name: str(error) for name, error in ended.items()}, {"A": "contribute: Build failed"})
                self.assertEqual(seen["B"], [["a.c", "one", "user.py"], ["one", "user.py"]])
                self.assertEqual(self.holds(), ["one", "user.py"])
                self.moved("clear")
                for name in ("user.py", "clear"):
                    self.git(self.root / "other-run", "rm", "-q", name)
                self.git(self.root / "other-run", "commit", "-qm", "clear")
                self.git(self.root / "other-run", "push", "-q", "origin", "HEAD:main")

    def test_a_failure_on_top_of_one_that_landed_is_told(self):
        def second(n, seen):
            raise contribute.Failed("contribute: Build failed")
        said = []
        ended, seen = self.two(lambda n, seen: self.until(lambda: any("GitHub is done with" in line for line in said)), second, said=said)
        self.assertEqual({name: str(error) for name, error in ended.items()}, {"B": "contribute: Build failed"})
        self.assertFalse([line for line in said if "fail" in line or "not pass" in line], said)  # not before it is known whose fault it is
        self.assertEqual((len(seen["B"]), self.holds()), (1, ["a.c", "one"]))

    def test_one_that_was_stopped_is_waited_for_and_then_left_out(self):
        for gone, together in ((60, True), (0.2, False)):
            with self.subTest(gone=gone), mock.patch.object(contribute, "GONE", gone):
                name = f"n{gone}.c"
                first = self.started(name, "1")
                stopped = []

                def leaves(commit, branch):
                    stopped.append(commit)
                    raise KeyboardInterrupt  # its process ends; its place stays
                # the second takes its place while the first still runs
                hold, seen = threading.Event(), []

                def waits(commit, branch):
                    hold.wait(60)
                    leaves(commit, branch)

                def run():
                    try:
                        contribute.finish(first, self.root / "A", waits)
                    except KeyboardInterrupt:
                        pass

                def proves(commit, branch):
                    seen.append(name in self.git(self.root / "remote.git", "ls-tree", "-r", "--name-only", branch).split())
                    if len(seen) == 1:
                        hold.set()
                        thread.join(60)
                        if together:
                            again = threading.Timer(0.5, contribute.finish, (first, self.root / "A", lambda commit, branch: stopped.append(commit)))
                            again.start()
                            self.addCleanup(again.join)
                thread = threading.Thread(target=run)
                with mock.patch.object(contribute.wait_for, "__defaults__", (0.05,)), mock.patch("builtins.print"):
                    thread.start()
                    self.until(lambda: any(place["head"] == self.git(first, "rev-parse", "HEAD") for place in contribute.line()))
                    contribute.finish(self.started(f"t{gone}.py", f"reads {name}"), self.root / "B", proves)
                self.assertEqual(seen, [True] if together else [True, False])
                self.assertEqual(name in self.holds(), together)
                if together:
                    self.assertEqual(stopped[0], stopped[1])  # it went on with the same proof

    def test_one_that_does_not_fit_on_the_one_before_it_waits_for_it(self):
        said = []
        ended, seen = self.two(lambda n, seen: self.until(lambda: any("does not go together" in line for line in said)), lambda n, seen: None, texts=(("one", "first"), ("one", "second")), said=said)
        self.assertFalse([line for line in said if "does not fit" in line or "git merge" in line], said)  # not before it is known whose fault it is
        self.assertEqual(list(ended), ["B"])
        self.assertRegex(str(ended["B"]), "does not fit on the newest main")
        self.assertEqual((len(seen["A"]), seen["B"], self.git(self.root / "remote.git", "show", "main:one")), (1, [], "first"))

    def test_one_finish_of_a_folder_runs_at_a_time(self):
        folder = self.started("a", "a")

        def proves(commit, branch):
            with self.assertRaisesRegex(SystemExit, "another finish"):
                contribute.finish(folder, self.root / "A", PASS)
        contribute.finish(folder, self.root / "A", proves)

    def test_a_name_that_many_files_have_relates_nothing_and_one_of_its_own_does(self):
        for path in ("docs/index.json", "icons/index.json", "docs/README.md", "README.md"):
            self.moved(path)
        for ours, theirs, answer in ((("user.py", "index.json README.md"), "icons/index.json", False), (("user.py", "icons/index.json"), "icons/index.json", True),
                                     (("user.py", "README.md"), "docs/README.md", False), (("user.py", "list.h"), "src/list.h", True)):
            with self.subTest(ours=ours, theirs=theirs):
                contribute.git(self.root / "sdk", "fetch", "-q", "origin", "main")
                folder = self.started(*ours)
                self.moved(theirs, str(time.monotonic_ns()))
                contribute.git(self.root / "sdk", "fetch", "-q", "origin", "main")
                self.assertEqual(contribute.related(self.git(folder, "rev-parse", "HEAD"), self.main()), answer)

    def test_the_line_says_when_a_push_would_send_one_back(self):
        sdk, said = self.root / "sdk", []
        self.git(sdk, "pull", "-q", "origin", "main")

        def proves(commit, branch):
            for name, text in (("other.c", "1"), ("tests/test_a.py", "a.c")):
                (sdk / name).parent.mkdir(exist_ok=True)
                (sdk / name).write_text(text)
                self.git(sdk, "add", "-A")
                self.git(sdk, "commit", "-qm", name)
                with mock.patch("builtins.print") as printed:
                    said.append((contribute.waiting(), printed.call_args[0][0]))
        contribute.finish(self.started("a.c", "1"), self.root / "A", proves)
        self.assertEqual([code for code, _ in said], [0, 1])
        self.assertIn("has to do with your commits", said[1][1])
        with mock.patch("builtins.print") as printed:
            self.assertEqual((contribute.waiting(), printed.call_count), (0, 0))
        with mock.patch.object(sys, "argv", ["contribute.py", "waiting"]), mock.patch("builtins.print"):
            for answer, code in ((0, 0), (1, 1), (SystemExit("contribute: git fetch: no answer"), 2), (subprocess.TimeoutExpired("git", 1), 2)):
                with self.subTest(answer=answer), mock.patch.object(contribute, "waiting", side_effect=[answer]), self.assertRaises(SystemExit) as ended:
                    contribute.main()
                self.assertEqual(ended.exception.code, code)

    def test_a_lost_place_never_goes_on_with_a_proof_that_stands_on_another_one(self):
        first, second, seen = self.started("a.c", "1"), self.started("user.py", "reads a.c"), []

        def stops(commit, branch):
            seen.append(self.git(self.root / "remote.git", "ls-tree", "--name-only", branch).split())
            raise KeyboardInterrupt

        def proves(commit, branch):
            with self.assertRaises(KeyboardInterrupt):
                contribute.finish(second, self.root / "B", stops)
            contribute.inside(second, contribute.PLACE).write_text("{")  # a disk that was full
            raise contribute.Failed("contribute: Build failed")
        with mock.patch("builtins.print"):
            with self.assertRaisesRegex(SystemExit, "Build failed"):
                contribute.finish(first, self.root / "A", proves)
            contribute.finish(second, self.root / "B", lambda commit, branch: seen.append(self.git(self.root / "remote.git", "ls-tree", "--name-only", branch).split()))
        self.assertEqual(seen, [["a.c", "one", "user.py"], ["one", "user.py"]])
        self.assertEqual(self.holds(), ["one", "user.py"])

    def test_what_a_step_says_about_two_together_is_not_shown(self):
        for told in (True, False):
            with self.subTest(told=told):
                code = f"import sys; sys.path.insert(0, 'tools'); import contribute\ntry:\n    contribute.stage(sys.argv[1], 'sh', '-c', 'echo SEEN; echo SEEN >&2; exit 3', told={told})\nexcept contribute.subprocess.CalledProcessError as error:\n    print(error.returncode)"
                done = private_desktop.run([sys.executable, "-c", code, str(self.root)], cwd=Path(contribute.__file__).parents[1], capture_output=True, text=True, timeout=300)
                self.assertEqual(((done.stdout + done.stderr).count("SEEN"), done.stdout.split()[-1:]), (2 if told else 0, ["3"]), done.stderr)

    def test_a_failure_together_is_no_answer_once_the_one_below_landed_on_another_base(self):
        """A, B and C stand in line. All three fail together, and C is stopped. A does not come, B lands without it, and C goes on: it is proven again."""
        tree = lambda branch: self.git(self.root / "remote.git", "ls-tree", "--name-only", branch).split()
        folders, seen = [self.started("a.c", "1"), self.started("b.py", "reads a.c"), self.started("c.py", "reads b.py")], []

        def fails(commit, branch):
            raise contribute.Failed("contribute: Build failed")

        def third(commit, branch):
            seen.append(tree(branch))
            if len(seen) == 1:
                raise KeyboardInterrupt

        def third_again(commit, branch):
            seen.append(tree(branch))
            if "a.c" in seen[-1]:
                fails(commit, branch)

        def second(commit, branch):
            contribute.finish(folders[2], self.root / "A", third)

        def second_again(commit, branch):
            if "a.c" in tree(branch):
                raise contribute.Gone

        def first(commit, branch):
            with self.assertRaises(KeyboardInterrupt):
                contribute.finish(folders[1], self.root / "B", second)
            fails(commit, branch)
        with mock.patch("builtins.print"), mock.patch.object(contribute, "wait_for", lambda place, every=0: False if place["below"] and not contribute.on_main(place["below"]["head"]) else True):
            with self.assertRaisesRegex(SystemExit, "Build failed"):
                contribute.finish(folders[0], self.root / "A", first)
            contribute.finish(folders[1], self.root / "B", second_again)
            self.assertEqual(self.holds(), ["b.py", "one"])
            contribute.finish(folders[2], self.root / "A", third_again)
        self.assertEqual(seen, [["a.c", "b.py", "c.py", "one"]] * 2 + [["b.py", "c.py", "one"]])
        self.assertEqual(self.holds(), ["b.py", "c.py", "one"])

    def test_a_place_that_cannot_be_read_is_no_clear_line(self):
        folder, codes = self.started("a.c", "1"), []

        def proves(commit, branch):
            file = contribute.inside(folder, contribute.PLACE)
            kept = file.read_text()
            file.write_text("{")
            with self.assertRaisesRegex(SystemExit, "cannot be read"):
                contribute.waiting()
            codes.append(1)
            file.write_text(kept)
        with mock.patch("builtins.print"):
            contribute.finish(folder, self.root / "A", proves)
        self.assertEqual(codes, [1])

    def test_a_folder_is_held_until_its_program_is_pinned_and_all_is_cleared_away(self):
        folder, real, held = self.started("a", "a"), contribute.git, []

        def looks(where, *arguments, **more):
            if arguments[:3] == ("push", "-q", "origin") and "--delete" in arguments or arguments[:2] == ("worktree", "remove") and arguments[2] == str(folder):
                held.append(contribute.runs_now(contribute.inside(folder, contribute.PLACE)))
            return real(where, *arguments, **more)
        with mock.patch.object(contribute, "git", looks), mock.patch("builtins.print"):
            contribute.finish(folder, self.root / "A", PASS)
        self.assertEqual(held, [True, True])

    def test_a_name_inside_the_name_of_another_file_relates_nothing(self):
        bare = {"index.json": {"ui/index.json", "other/ui/index.json", "a folder/ui/index.json"}, "a.c": {"a.c"}, "a.cpp": {"a.cpp"}, "data.c": {"src/data.c"}, "my file.c": {"src/my file.c"}, "not my file.c": {"not my file.c"},
                "the file.c": {"ui/the file.c", "other/ui/the file.c"}}
        for text, names, related in (("see other/ui/index.json", {"ui/index.json"}, False), ("see ui/index.json.", {"ui/index.json"}, True), ("../ui/index.json", {"ui/index.json"}, True),
                                     ("SDK/ui/index.json", {"ui/index.json"}, True), ("SDK/other/ui/index.json", {"ui/index.json"}, False), ("/home/x/SDK/other/ui/index.json", {"ui/index.json"}, False),
                                     ("SDK/other/ui/index.json", {"other/ui/index.json"}, True), ("index.json", {"ui/index.json"}, False), ("SDK/src/data.c", {"data.c"}, True), ("data.c", {"a.c"}, False), ("src/data.c", {"a.c"}, False), ("src/data.c", {"data.c"}, True),
                                     ("(a.c)", {"a.c"}, True), ("-Ia.c", {"a.c"}, True), ("in my file.c", {"my file.c"}, True), ("src/my file.c", {"my file.c"}, True), ("not my file.c", {"my file.c"}, False),
                                     ("SDK/other/ui/the file.c", {"ui/the file.c"}, False), ("SDK/a folder/ui/index.json", {"ui/index.json"}, False), ("a folder/ui/index.json", {"a folder/ui/index.json"}, True),
                                     ("a.cpp", {"a.c"}, False), ("a.cpp a.c", {"a.c"}, True), ("SDK/ui/the file.c", {"ui/the file.c"}, True), ("SDK/other/ui/the file.c", {"other/ui/the file.c"}, True), ("other/ui/index.json ui/index.json", {"ui/index.json"}, True)):
            with self.subTest(text=text, names=names):
                self.assertEqual(contribute.mentions(text, names, bare), related)
        for name in ("ui/index.json", "other/ui/index.json", "notes"):
            self.moved(name, "one")
        theirs = self.started("notes", "reads other/ui/index.json")
        self.git(theirs, "fetch", "-q", "origin", "main")
        base = self.git(theirs, "merge-base", "HEAD", "origin/main")
        self.moved("ui/index.json", "two")
        self.git(self.root / "sdk", "fetch", "-q", "origin", "main")
        self.assertFalse(contribute.related(self.git(theirs, "rev-parse", "HEAD"), self.main(), base))
        self.moved("other/ui/index.json", "two")
        self.git(self.root / "sdk", "fetch", "-q", "origin", "main")
        self.assertTrue(contribute.related(self.git(theirs, "rev-parse", "HEAD"), self.main(), base))

    def test_a_lock_that_cannot_be_opened_is_no_finish_that_stopped(self):
        place = self.root / "place"
        self.assertFalse(contribute.runs_now(place))
        (self.root / "place.lock").mkdir()  # an error of the system whoever runs the test, also as root
        self.assertRaisesRegex(SystemExit, "cannot be told", contribute.runs_now, place)

    def test_two_fetches_in_one_moment_are_no_fault_and_any_other_refusal_is(self):
        said = "contribute: git fetch: error: fetching ref refs/remotes/origin/main failed: incorrect old value provided"
        for answers, asked, ends in (([SystemExit(said), SystemExit("error: cannot lock ref 'refs/remotes/origin/main'"), ""], 3, None), ([SystemExit(said)] * 5, 5, "incorrect"), ([SystemExit("no route")], 1, "no route")):
            with self.subTest(ends=ends), mock.patch.object(contribute, "git", side_effect=answers) as git, mock.patch.object(contribute.time, "sleep"):
                if ends:
                    self.assertRaisesRegex(SystemExit, ends, contribute.newest)
                else:
                    contribute.newest()
                self.assertEqual(git.call_count, asked)

    def test_no_fetch_holds_the_others_up(self):
        import fcntl
        real, fetched = contribute.git, []

        def looks(where, *arguments, **more):
            if arguments[0] == "fetch":
                with open(self.root / "sdk/.git/contribute.lock", "w") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fetched.append(1)
            if arguments[0] == "push" and arguments[-1].endswith(":refs/heads/main") and not moved:
                moved.append(self.moved("theirs"))  # main moves in the last moment, so the push is refused
            return real(where, *arguments, **more)
        moved, folder = [], self.started("a", "a")
        with mock.patch.object(contribute, "git", looks), mock.patch("builtins.print"):
            contribute.finish(folder, self.root / "A", PASS)
        self.assertTrue(fetched)
        self.assertEqual((moved, self.holds()), ([None], ["a", "one", "theirs"]))

    def test_three_processes_in_a_line_and_the_first_is_killed(self):
        """The second is placed again without the first, so the third is too; its ten minutes count on through a new start of the one that waits."""
        code = """if True:
            import sys, time; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import contribute
            contribute.refreshed = lambda *_: None; contribute.GONE = float(sys.argv[5]); contribute.wait_for.__defaults__ = (0.05,)
            def prove(commit, branch):
                seen = Path(sys.argv[4]); names = contribute.git(contribute.SDK, "ls-tree", "--name-only", commit).split()
                with open(seen, "a") as out: out.write(" ".join(names) + chr(10))
                while seen.name == "seen-a.c": time.sleep(0.05)
            contribute.finish(Path(sys.argv[2]), Path(sys.argv[3]), prove)
        """
        (self.root / "C").mkdir()
        (self.root / "C/sdk.json").write_text((self.root / "A/sdk.json").read_text())
        folders = {"a.c": self.started("a.c", "1"), "b.py": self.started("b.py", "reads a.c"), "c.py": self.started("c.py", "reads b.py")}
        env = {**os.environ, "IMPOSSIBLE_SDK_REPO": str(self.root / "sdk"), "IMPOSSIBLE_TOOLS": str(self.root)}
        running = []

        def go(name, program, gone):
            running.append(subprocess.Popen([sys.executable, "-c", code, str(Path(contribute.__file__).parent), folders[name], self.root / program, self.root / f"seen-{name}", str(gone)],
                                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True))
            self.addCleanup(running[-1].stderr.close)
            self.addCleanup(running[-1].wait)
            self.addCleanup(running[-1].kill)
            return running[-1]

        def saw(name):
            file = self.root / f"seen-{name}"
            return [line.split() for line in file.read_text().splitlines()] if file.is_file() else []
        first = go("a.c", "A", 600)
        self.until(lambda: saw("a.c"))
        second = go("b.py", "B", 600)
        self.until(lambda: saw("b.py"))
        go("c.py", "C", 600)
        self.until(lambda: saw("c.py"))
        first.kill()
        first.wait(10)
        time.sleep(0.5)
        self.assertEqual([p.poll() for p in running[1:]], [None, None])  # it may be started again
        second.kill()
        second.wait(10)
        os.utime(contribute.inside(folders["a.c"], contribute.PLACE + ".lock"), (0, time.time() - 500))
        again = go("b.py", "B", 500)
        for process in (again, running[2]):
            self.assertEqual(process.wait(60), 0, process.stderr.read())
        self.assertEqual((saw("b.py")[:2], saw("c.py")[0]), ([["a.c", "b.py", "one"]] * 2, ["a.c", "b.py", "c.py", "one"]))  # started again, it went on with the same proof
        last = [saw("b.py")[-1], saw("c.py")[-1]]  # both without the first, one on top of the other: whichever came first
        self.assertIn(["b.py", "c.py", "one"], last)
        self.assertNotIn("a.c", sum(last, []))
        self.assertEqual(self.holds(), ["b.py", "c.py", "one"])
        lost = self.git(folders["a.c"], "rev-parse", "HEAD")
        self.assertNotIn(lost, self.git(self.root / "remote.git", "rev-list", "main").split())

    def test_a_search_that_was_killed_is_no_answer(self):
        folder, real = self.started("a.c", "1"), subprocess.run

        def killed(command, **more):
            return subprocess.CompletedProcess(command, -9, "", "") if "grep" in command else real(command, **more)

        with mock.patch.object(subprocess, "run", killed), self.assertRaisesRegex(SystemExit, "git grep: -9"):
            contribute.finish(folder, self.root / "A", lambda *_: self.moved("b.c"))
        self.assertNotIn("a.c", self.git(self.root / "remote.git", "ls-tree", "--name-only", "main").split())

    def test_the_last_build_gets_its_turn_too(self):
        builds = []
        for moves, lands in ((5, True), (6, False)):
            with self.subTest(moves):
                builds.clear()

                def built(*_):
                    builds.append(1)
                    if 1 < len(builds) <= moves:  # the first is before GitHub is asked
                        self.moved(f"z{moves}{len(builds)}", "new")

                with mock.patch.object(contribute, "refreshed", built):
                    folder = self.started(f"own{moves}", "own")
                    proves = lambda *_: self.moved(f"first{moves}", "new")
                    if lands:
                        contribute.finish(folder, self.root / "A", proves)
                    else:
                        with self.assertRaisesRegex(SystemExit, "main moves faster"):
                            contribute.finish(folder, self.root / "A", proves)
                self.assertEqual(len(builds), 6)

    def test_what_fails_together_stays_off_main(self):
        folder, seen = self.started("a.c", "1"), []

        def proves(commit, branch):
            seen.append(commit)
            if len(seen) == 2:
                raise SystemExit("contribute: Build failed")
            self.moved("tests/test_a.py", "a.c")

        with self.assertRaisesRegex(SystemExit, "Build failed"):
            contribute.finish(folder, self.root / "A", proves)
        self.assertNotIn("a.c", self.git(self.root / "remote.git", "ls-tree", "--name-only", "main").split())

    def test_a_newer_commit_ends_what_github_runs_for_the_older_one(self):
        folder, asked, seen = self.started("a.c", "1"), [], []

        def github(path, *options):
            asked.append((path, *options))
            return json.dumps({"workflow_runs": [{"id": 5, "name": "Build", "status": "in_progress"}, {"id": 6, "name": "pre-commit commits", "status": "completed"}, {"id": 7, "name": "Build", "status": "queued"}]})

        def proves(commit, branch):
            seen.append(branch)
            if len(seen) == 1:
                self.moved("tests/test_a.py", "a.c")  # it has to do with this one, which so is built and proven again
            else:
                self.assertEqual(contribute.branches(folder), [branch])

        with mock.patch.object(contribute, "github", github):
            contribute.finish(folder, self.root / "A", proves)
        self.assertEqual(asked, [(f"runs?branch={seen[0]}&per_page=100",), ("runs/5/cancel", "--method", "POST"), ("runs/7/cancel", "--method", "POST")])

    def test_a_run_that_cannot_be_ended_keeps_no_other_alive_and_a_finish_that_stopped_there_ends_them_later(self):
        folder, ended = self.started("a.c", "1"), []
        old = f"contribute/{folder.name}/{'0' * 12}"
        self.git(folder, "push", "-q", "origin", f"HEAD:refs/heads/{old}")

        def github(path, *options):
            if path.endswith("/cancel"):
                ended.append(path)
                if path == "runs/5/cancel" and len(ended) < 3:
                    raise subprocess.CalledProcessError(1, "gh")
            return json.dumps({"workflow_runs": [{"id": 5, "name": "Build", "status": "in_progress"}, {"id": 6, "name": "pre-commit commits", "status": "queued"}] if old in path else []})

        def stops(*_):
            raise KeyboardInterrupt

        with mock.patch.object(contribute, "github", github):
            with self.assertRaises(KeyboardInterrupt), mock.patch.object(contribute, "replaced", stops):
                contribute.finish(folder, self.root / "A", PASS)  # after its push, before it ended anything
            contribute.replaced(folder, "contribute/none")
            self.assertEqual((ended, old in contribute.branches(folder)), (["runs/5/cancel", "runs/6/cancel"], True))
            contribute.finish(folder, self.root / "A", PASS)
        self.assertEqual(ended[2:], ["runs/5/cancel", "runs/6/cancel"])
        self.assertNotIn(old, self.git(self.root / "remote.git", "branch", "--list"))

    def test_a_run_that_github_lists_late_is_ended_and_its_branch_stays_until_then(self):
        for late, ends_first in ((2, True), (6, False)):  # after a few seconds, and only when the proof of the newer commit is there
            with self.subTest(late):
                folder, looks, ended = self.started(f"a{late}.c", "1"), [], []
                old = f"contribute/{folder.name}/{'0' * 12}"
                self.git(folder, "push", "-q", "origin", f"HEAD:refs/heads/{old}")

                def github(path, *options):
                    if path.endswith("/cancel"):
                        ended.append(path)
                    elif old in path:
                        looks.append(path)
                    return json.dumps({"workflow_runs": [{"id": 4, "name": "pre-commit commits", "status": "completed"},  # listed before the Build
                                                         *([{"id": 5, "name": "Build", "status": "queued"}] if len(looks) > late else [])]})

                def proves(*_):
                    self.assertEqual((bool(ended), old in contribute.branches(folder)), (ends_first, not ends_first))

                with mock.patch.object(contribute, "github", github), mock.patch.object(contribute.time, "sleep"):
                    contribute.finish(folder, self.root / "A", proves)
                self.assertEqual(ended, ["runs/5/cancel"])

    def test_a_run_that_nobody_could_end_is_named_when_the_folder_goes(self):
        for listed, says in ((True, "gh run cancel 5"), (False, "gh run list --branch contribute/")):
            with self.subTest(says):
                folder = self.started(f"a{listed}.c", "1")
                self.git(folder, "push", "-q", "origin", f"HEAD:refs/heads/contribute/{folder.name}/{'0' * 12}")

                def github(path, *options):
                    if path.endswith("/cancel"):
                        raise subprocess.CalledProcessError(1, "gh")
                    return json.dumps({"workflow_runs": [{"id": 5, "name": "Build", "status": "in_progress"}, {"id": 6, "name": "pre-commit commits", "status": "completed"}] if listed else []})

                with mock.patch.object(contribute, "github", github), mock.patch.object(contribute.time, "sleep"), contextlib.redirect_stdout(io.StringIO()) as said:
                    contribute.finish(folder, self.root / "A", PASS)
                self.assertIn(says, said.getvalue())
                self.assertFalse(folder.exists())
                self.assertNotIn("0" * 12, self.git(self.root / "remote.git", "branch", "--list"))

    def test_a_commit_that_comes_back_is_judged_by_its_new_runs(self):
        folder, looks = self.started("a.c", "1"), []
        old = [{**run, "id": run["id"] + 90} for run in self.look(("completed", "cancelled"))[0]]
        now, jobs = self.look()

        def github(path, *options):
            if path.startswith("runs?head_sha="):
                return json.dumps({"workflow_runs": old})
            if path.startswith("runs?event="):
                looks.append(path)
                return json.dumps({"workflow_runs": old if len(looks) == 1 else [*now, *old]})
            number = int(path.split("/")[1])
            return json.dumps({"jobs": jobs[number] if number in jobs else [{"name": "x", "status": "completed", "conclusion": "cancelled"}]})

        with mock.patch.object(contribute, "github", github), mock.patch.object(contribute.time, "sleep"):
            contribute.finish(folder, self.root / "A", contribute.proven)
        self.assertEqual(len(looks), 2)

    ALL = [*(f"live ({i}/{build_scope.LIVE})" for i in range(1, build_scope.LIVE + 1)),
           *(f"build ({system}, ~/x, {i}/{count})" for system, count in build_scope.SHARDS.items() for i in range(1, count + 1))]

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
        self.proven(None, self.look(build=None), self.look(going, jobs={self.ALL[0]: None}), None,
                    self.look(hook=None),  # one that is not listed yet
                    self.look(hook=going), self.look())
        with mock.patch.object(contribute, "PROOF_LIMIT", -1), self.assertRaisesRegex(SystemExit, "finish again"):
            self.proven(self.look(going, jobs={self.ALL[0]: None}))

    def test_the_first_job_that_fails_ends_the_wait_and_is_told(self):
        going = ("in_progress", None)
        with self.assertRaisesRegex(SystemExit, rf"(?s)example.invalid/7.*{re.escape(self.ALL[0])}: failure.*FAIL: test_b \(test_x.X\)"):
            self.proven(self.look(going, jobs={self.ALL[0]: None}), self.look(going, jobs={self.ALL[0]: "failure", self.ALL[1]: None}))
        with self.assertRaisesRegex(SystemExit, "pre-commit commits failed"):
            self.proven(self.look(going, ("completed", "failure"), jobs={self.ALL[0]: None}))
        with self.assertRaisesRegex(SystemExit, "Build failed"):
            self.proven(self.look(("completed", "cancelled")))

    def test_a_green_build_that_left_something_out_proves_nothing(self):
        for name in (self.ALL[0], self.ALL[-1]):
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
