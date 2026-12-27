"""A program in its own folder is built only with the SDK it pins."""
import contextlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import app_build
import app_json
import bootstrap
import check_imports
import private_desktop
import source_check
import workers


def git(folder, *arguments):
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
    return subprocess.run(["git", "-C", str(folder), *identity, *arguments], capture_output=True, text=True, check=True).stdout.strip()


class Pin(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(app_build.give_back)
        self.sdk, self.program = Path(self.temp.name, "sdk"), Path(self.temp.name, "program")
        self.sdk.mkdir(), self.program.mkdir()
        git(self.sdk, "init", "-q")
        git(self.sdk, "config", "core.hooksPath", os.devnull)
        (self.sdk / "file").write_text("one")
        git(self.sdk, "add", "file")
        git(self.sdk, "commit", "-qm", "one")
        self.pin(git(self.sdk, "rev-parse", "HEAD"))

    def pin(self, commit):
        (self.program / "sdk.json").write_text(json.dumps({"commit": commit}))

    def sdk_used(self):
        return app_build.sdk_at(app_build.pinned(self.program), self.sdk, Path(self.temp.name, "cache"))

    def test_an_edit_git_was_told_not_to_see_is_not_used(self):
        git(self.sdk, "update-index", "--assume-unchanged", "file")
        (self.sdk / "file").write_text("two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")

    def test_the_pinned_commit_is_used_after_the_sdk_moves_on_or_is_edited(self):
        (self.sdk / "file").write_text("two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")
        git(self.sdk, "commit", "-qam", "two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")

    def test_a_copy_that_was_changed_is_refused(self):
        (self.sdk / "file").write_text("two")
        for name in ("file", "extra"):
            copy = self.sdk_used()
            (copy / name).write_text("changed")
            self.assertRaisesRegex(SystemExit, "is not the SDK at that commit", self.sdk_used)
            (copy / name).write_text("one") if name == "file" else (copy / name).unlink()
        (copy / "file").unlink()
        self.assertRaisesRegex(SystemExit, "is not the SDK at that commit", self.sdk_used)

    def test_what_python_keeps_beside_a_tool_that_was_imported_from_the_copy_is_taken_away(self):
        copy = self.sdk_used()
        for folder in (copy / "__pycache__", copy / "tools/__pycache__"):
            folder.mkdir(parents=True)
            (folder / "app_json.cpython-314.pyc").write_bytes(b"old")
        self.assertEqual(self.sdk_used(), copy)
        self.assertEqual([p for p in copy.rglob("*") if p.name == "__pycache__" or p.suffix == ".pyc"], [])
        (copy / "tools/more.py").write_text("changed")  # and nothing else is
        self.assertRaisesRegex(SystemExit, "is not the SDK at that commit", self.sdk_used)

    def test_a_git_that_does_not_answer_is_not_a_commit_that_is_missing(self):
        no = subprocess.CalledProcessError(128, "git", stderr=b"a hint\nfatal: detected dubious ownership in repository\n")
        for error, says in ((FileNotFoundError(2, "No such file or directory", "git"), "git could not be started, so the pinned commit"),
                            (no, "git could not read the pinned commit .*: fatal: detected dubious ownership"), (subprocess.CalledProcessError(9, "git", stderr=b""), "it ended with 9")):
            with self.subTest(says), mock.patch.object(app_build.subprocess, "run", side_effect=error), self.assertRaisesRegex(SystemExit, says) as said:
                self.sdk_used()
            self.assertNotIn("fetch it first", str(said.exception))

    def commits(self, count):
        """New commits of the SDK, oldest first."""
        made = []
        for number in range(count):
            (self.sdk / "file").write_text(f"commit {number}")
            git(self.sdk, "commit", "--allow-empty", "-qam", f"commit {number} after {git(self.sdk, 'rev-parse', 'HEAD')}")
            made.append(git(self.sdk, "rev-parse", "HEAD"))
        return made

    def take(self, commit, days=None):
        """What a build of a program that is over did, that many days ago."""
        code = "import sys; sys.path.insert(0, sys.argv[1]); import app_build; from pathlib import Path; print(app_build.sdk_at(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])))"
        done = private_desktop.run([sys.executable, "-B", "-c", code, str(ROOT / "tools"), commit, str(self.sdk), str(self.cache)], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr)
        copy = Path(done.stdout.strip())
        if days is not None:
            self.age(copy, days)
        return copy, done.stderr

    def age(self, copy, days):
        os.utime(app_build._note(copy), (time.time() - days * 86400,) * 2)

    @property
    def cache(self):
        return Path(self.temp.name, "cache")

    def start(self, code, *more, **pipes):
        """A process with app_build, the SDK as argv[2] and the cache as argv[3], that ends with this test and takes all that it started with it."""
        group = {} if os.name == "nt" else {"start_new_session": True}
        running = subprocess.Popen([sys.executable, "-B", "-c", "import sys, os, subprocess; sys.path.insert(0, sys.argv[1]); import app_build; from pathlib import Path; sdk, cache = map(Path, sys.argv[2:4])\n" + code,
                                    str(ROOT / "tools"), str(self.sdk), str(self.cache), *map(str, more)], text=True, **pipes, **group)
        self.addCleanup(self.stop, running)
        return running

    def stop(self, running):
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(running.pid)], capture_output=True, timeout=300)
        else:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(running.pid, signal.SIGKILL)
        running.wait(300)
        for pipe in (running.stdin, running.stdout, running.stderr):
            if pipe:
                pipe.close()

    def link(self, at, to):
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(to), str(at))  # needs no right of an administrator
        else:
            at.symlink_to(to)

    def test_a_copy_that_no_build_took_for_seven_days_goes_and_comes_back(self):
        old, young, edited, noticed, unnoted, held, linked, future, last, new = self.commits(10)
        copies = {name: self.take(commit)[0] for name, commit in (("old", old), ("young", young), ("edited", edited), ("noticed", noticed), ("unnoted", unnoted), ("held", held), ("future", future), ("last", last))}
        (copies["edited"] / "mine").write_text("not of the SDK")
        (copies["noticed"] / "tools/__pycache__").mkdir(parents=True)
        (copies["noticed"] / "tools/__pycache__/mine").write_text("nor is this")
        (copies["old"] / "__pycache__").mkdir()
        (copies["old"] / "__pycache__/app_json.cpython-314.pyc").write_bytes(b"compiled")
        others = [self.cache / "llvm-1", self.cache / "sdk-notes", self.cache / ".gone-sdk-notes", self.cache / f".gone-sdk-{'1' * 40}", self.cache / f"sdk-{'0' * 40}"]
        for folder in others:
            folder.mkdir()
            (folder / "file").write_text("something else")
            app_build._note(folder).touch()
            self.age(folder, 90)
        elsewhere = Path(self.temp.name, "elsewhere")
        elsewhere.mkdir()
        (elsewhere / "file").write_text("commit 6")
        self.link(self.cache / f"sdk-{linked}", elsewhere)
        app_build._note(self.cache / f"sdk-{linked}").touch()
        self.age(self.cache / f"sdk-{linked}", 90)
        (self.cache / "sdk-file").write_text("a file")
        holder = self.start("app_build.sdk_at(sys.argv[4], sdk, cache); print('held', flush=True); sys.stdin.read()", held, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        for name, days in (("old", 7.01), ("young", 6.9), ("edited", 30), ("noticed", 30), ("held", 30), ("future", -400)):
            self.age(copies[name], days)
        app_build._note(copies["unnoted"]).unlink()
        made, said = self.take(new)
        self.stop(holder)
        self.assertEqual({name for name, copy in copies.items() if not copy.is_dir()}, {"old"})
        self.assertEqual([p for p in (*(o / "file" for o in others), elsewhere / "file", self.cache / "sdk-file", copies["noticed"] / "tools/__pycache__/mine", made) if not p.exists()], [])
        self.assertEqual({p for p in self.cache.glob(".gone-*") if p.is_dir()}, {*others[2:4]})
        self.assertIn(copies["edited"].name, said)
        self.assertIn("its files are not those of its commit", said)
        self.assertEqual((self.take(old)[0] / "file").read_text(), "commit 0")  # it comes back, and by then nobody holds the other
        self.assertFalse(copies["held"].is_dir())

    def let_go(self, now=None):
        """A cleaning in this process, at a time of this test."""
        with mock.patch.object(app_build.time, "time", return_value=now or time.time()), contextlib.redirect_stderr(io.StringIO()) as said:
            app_build._let_go(self.cache, self.sdk)
        return said.getvalue()

    def test_a_copy_of_exactly_seven_days_stays(self):
        old, new = (self.take(commit)[0] for commit in self.commits(2))
        os.utime(app_build._note(old), (1_000_000, 1_000_000))
        self.let_go(1_000_000 + 7 * 86400)
        self.assertTrue(old.is_dir())
        self.let_go(1_000_001 + 7 * 86400)
        self.assertEqual([old.is_dir(), new.is_dir()], [False, True])

    def test_ten_go_at_a_time_and_what_cannot_go_takes_no_ones_turn(self):
        commits = self.commits(16)
        copies = [self.take(commit)[0] for commit in commits]
        for number, copy in enumerate(copies):
            self.age(copy, 60 - number)
        for copy in copies[:3]:
            (copy / "mine").write_text("changed")
        (self.cache / f"sdk-{'0' * 40}").mkdir()  # newer than all of them, and no copy: it is not the newest one, and gets no note
        self.let_go()
        self.assertEqual([copy.is_dir() for copy in copies], [True] * 3 + [False] * 10 + [True] * 3)
        self.assertFalse(app_build._note(self.cache / f"sdk-{'0' * 40}").exists())
        self.let_go()
        self.assertEqual([copy.is_dir() for copy in copies], [True] * 3 + [False] * 12 + [True])
        (copies[15] / "mine").write_text("changed")
        self.age(copies[15], 20)
        whole = self.take(commits[4], 30)[0]
        self.let_go()
        self.assertTrue(whole.is_dir(), "the newest that is whole")

    def test_a_deletion_that_was_killed_is_ended_by_the_next_one_and_nothing_else_is_deleted(self):
        first, second, third, last = self.commits(4)
        copies = [self.take(commit)[0] for commit in (first, second, third, last)]
        gone = self.cache / app_build.OWN / "gone"

        def stops(folder):  # after a part of it
            Path(folder, "file").unlink()
            raise KeyboardInterrupt

        for copy in copies[:3]:
            with mock.patch.object(app_build.shutil, "rmtree", stops), self.assertRaises(KeyboardInterrupt):
                app_build._delete(copy)
        self.assertEqual([copy.exists() for copy in copies], [False, False, False, True])
        self.assertEqual({p.name for p in gone.iterdir()}, {copy.name for copy in copies[:3]})
        (gone / copies[1].name / "file").write_text("mine")  # what is not of the commit, a name that is none, a link and a note of somebody else
        stays = {gone / copies[1].name, gone / f"sdk-{'1' * 40}", gone / "mine"}
        for folder in stays:
            (folder / "sub").mkdir(parents=True, exist_ok=True)
            (folder / "sub/file").write_text("mine")
        if os.name != "nt":
            elsewhere = Path(self.temp.name, "elsewhere")
            app_build.shutil.move(gone / copies[2].name, elsewhere)
            (gone / copies[2].name).symlink_to(elsewhere)
            stays.add(gone / copies[2].name)
        self.let_go()
        self.assertEqual(set(gone.iterdir()), stays)
        self.assertEqual([(folder / "sub/file").read_text() for folder in stays if not folder.is_symlink()], ["mine"] * 3)
        self.assertTrue(copies[3].is_dir())
        self.assertFalse(app_build._note(copies[0]).exists())

    def test_a_copy_that_cannot_move_keeps_its_time_and_is_read_whole_meanwhile(self):
        old, _ = (self.take(commit)[0] for commit in self.commits(2))
        self.age(old, 30)
        was = app_build._note(old).stat().st_mtime
        with mock.patch.object(Path, "rename", side_effect=PermissionError("open")), mock.patch.object(app_build, "_in_use", return_value=False):
            self.assertIn("open", self.let_go())
        self.assertEqual([(old / "file").read_text(), app_build._note(old).stat().st_mtime, list((self.cache / app_build.OWN / "gone").iterdir())], ["commit 0", was, []])

    @unittest.skipIf(os.name == "nt", "a link needs a right on Windows")
    def test_nothing_is_kept_or_deleted_through_a_link(self):
        old, new = self.commits(2)
        copy = self.take(old)[0]
        elsewhere = Path(self.temp.name, "elsewhere")
        elsewhere.mkdir()
        (elsewhere / "note").write_text("mine")
        os.utime(elsewhere / "note", (1, 1))
        own, note = self.cache / app_build.OWN, app_build._note(copy)
        for what, link, to in (("the folder", own, elsewhere), ("what is deleted", own / "gone", self.cache), ("a note", note, elsewhere / "note")):
            with self.subTest(what), contextlib.redirect_stderr(io.StringIO()):
                if link == note:
                    note.unlink()
                else:
                    app_build.shutil.rmtree(link)
                link.symlink_to(to)
                one = app_build.sdk_at(old, self.sdk, self.cache)
                app_build.atexit.unregister(app_build.shutil.rmtree)
                self.addCleanup(app_build.shutil.rmtree, one.parent)
                self.assertNotEqual(one.parent, self.cache)
                self.let_go() if link == note else None
                self.assertEqual([p.name for p in elsewhere.iterdir()], ["note"])
                self.assertEqual([(copy / "file").read_text(), (elsewhere / "note").read_text(), (elsewhere / "note").stat().st_mtime], ["commit 0", "mine", 1])
                link.unlink()
                (own / "gone").mkdir(parents=True, exist_ok=True)

    @unittest.skipIf(os.name == "nt", "a link needs a right on Windows")
    def test_the_time_of_the_last_cleaning_is_not_written_through_a_link(self):
        old, new = self.commits(2)
        self.take(old)
        foreign, mark = Path(self.temp.name, "foreign"), self.cache / app_build.OWN / "cleaned"
        foreign.write_text("mine")
        os.utime(foreign, (1, 1))
        mark.unlink(missing_ok=True)
        mark.symlink_to(foreign)
        self.assertFalse(app_build._is_due(self.cache))  # the link is new, whatever it points to
        self.take(new)
        self.assertEqual((foreign.read_text(), foreign.stat().st_mtime, mark.is_symlink()), ("mine", 1, False))

    def test_a_copy_that_another_version_of_this_tool_uses_stays(self):
        """Programs with other versions of the SDK share the cache. Since 380a0a480 they lock and note at these places."""
        old, new = self.commits(2)
        copy = self.take(old)[0]
        self.take(new)
        self.age(copy, 30)
        with open(self.cache / f"sdk-{old}.used", "ab") as note:
            if os.name != "nt":
                import fcntl
                fcntl.flock(note, fcntl.LOCK_SH)
            self.let_go()
            self.assertTrue(copy.is_dir())
        self.let_go()
        self.assertFalse(copy.is_dir())
        self.assertTrue((self.cache / ".sdk-copies.lock").is_file())

    def test_a_cache_is_cleaned_once_a_day_without_a_new_copy(self):
        old, new = self.commits(2)
        copy = self.take(old)[0]
        self.take(new)
        self.age(copy, 30)
        self.take(new)
        self.assertTrue(copy.is_dir(), "cleaned today")
        os.utime(self.cache / app_build.OWN / "cleaned", (time.time() - 1.01 * 86400,) * 2)
        self.take(new)
        self.assertFalse(copy.is_dir())
        self.age(self.cache / f"sdk-{new}", 30)
        os.utime(self.cache / app_build.OWN / "cleaned", (1, 1))
        with mock.patch.object(app_build, "_unpack") as made:  # what the build itself takes does not go first
            app_build.sdk_at(new, self.sdk, self.cache)
        made.assert_not_called()

    def test_what_a_build_started_holds_the_copy_after_the_build_was_killed(self):
        old, _ = (self.take(commit)[0] for commit in self.commits(2))
        builder = self.start("app_build._take(cache / sys.argv[4]); child = subprocess.Popen([sys.executable, '-c', 'import time; print(1, flush=True); time.sleep(300)'], close_fds=False); print(child.pid, flush=True); child.wait()",
                             old.name, stdout=subprocess.PIPE)
        self.addCleanup(os.kill, max(int(builder.stdout.readline()) for _ in range(2)), signal.SIGTERM)
        builder.kill()  # it alone
        builder.wait(300)
        self.age(old, 30)
        self.let_go()
        self.assertTrue(old.is_dir())
        (self.program / "build" / app_build.bootstrap.host()).mkdir(parents=True)  # what the build that is not run here would leave
        with mock.patch.object(app_build, "sdk_at", return_value=old), mock.patch.object(app_build.workers, "take_a_place"), mock.patch.object(app_build, "refuse_test_builds"), \
                mock.patch.object(app_build.subprocess, "run") as handed, mock.patch.object(sys, "argv", ["app_build.py", str(self.program), "--no-test"]), contextlib.redirect_stdout(io.StringIO()):
            app_build.main()
        self.assertIs(handed.call_args.kwargs["close_fds"], False)

    def test_the_guide_says_where_the_copies_are_and_how_long(self):
        page = (ROOT / "docs/guide/own-program.md").read_text(encoding="utf-8")
        self.assertIn(f"no build took for {app_build.KEEP // 86400} days", page)
        self.assertEqual(app_build.AT_ONCE, 10)
        self.assertIn("ten at a time", page)
        self.assertEqual(app_build.DAY, 24 * 3600)
        self.assertIn("or once a day", page)
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": "%LOCALAPPDATA%"}):
            os.environ.pop("IMPOSSIBLE_TOOLS", None)
            for system in ("windows", "linux"):
                with mock.patch.object(bootstrap, "host", return_value=system):
                    folder = bootstrap.tools_root()
                said = str(folder).replace("/", "\\") if system == "windows" else folder.relative_to(Path.home()).as_posix()
                self.assertIn(f"`{said}`" if system == "windows" else f"`~/{said}`", page)
            with mock.patch.dict(os.environ, {"IMPOSSIBLE_TOOLS": "elsewhere"}):
                self.assertEqual(bootstrap.tools_root(), Path("elsewhere"))
        self.assertIn("the folder that `IMPOSSIBLE_TOOLS` names", page)

    def test_a_build_of_a_copy_that_is_there_renews_its_time_and_the_newest_of_all_stays(self):
        first, second, third, fourth = self.commits(4)
        a, b = self.take(first, 40)[0], self.take(second, 40)[0]
        self.take(first)
        self.take(third, 0)
        self.assertEqual([a.is_dir(), b.is_dir()], [True, False])
        self.age(a, 30), self.age(self.cache / f"sdk-{third}", 20)
        self.take(fourth)
        self.assertEqual([a.is_dir(), (self.cache / f"sdk-{third}").is_dir()], [False, True])

    def test_no_build_fails_for_a_copy_that_cannot_go(self):
        first, second, third = self.commits(3)
        old = self.take(first, 40)[0]
        self.take(second)
        cache = self.cache
        locked, delete = ValueError("timed out waiting for lock"), bootstrap.shutil.rmtree

        def refuse(folder, **more):
            if "gone" in str(folder) and not more:
                raise PermissionError("in use")
            return delete(folder, **more)
        for what, broken in (("no lock", mock.patch.object(bootstrap._DirLock, "__enter__", side_effect=locked)), ("no lock may be written", mock.patch.object(bootstrap._DirLock, "__enter__", lambda lock: lock)),
                             ("no note", mock.patch.object(app_build, "_note", return_value=cache / "none/there")), ("no time", mock.patch.object(app_build.os, "utime", side_effect=OSError(28, "no space")))):
            for there in (False, True):  # a copy that nobody can hold is not used: the build gets one of its own
                with self.subTest(what, there=there), contextlib.redirect_stderr(io.StringIO()):
                    if there:
                        self.take(third)
                    with broken:
                        copy = app_build.sdk_at(third, self.sdk, cache)
                    self.assertEqual([(copy / "file").read_text(), copy.name, copy.parent == cache, app_build._held], ["commit 2", f"sdk-{third}", False, []])
                    app_build.atexit.unregister(delete)
                    delete(copy.parent)
            for left in cache.glob(f"sdk-{third}*"):
                delete(left) if left.is_dir() else left.unlink()
        for what, broken in (("held", mock.patch.object(app_build, "_in_use", side_effect=PermissionError("no"))), ("files", mock.patch.object(app_build.shutil, "rmtree", side_effect=refuse))):
            with self.subTest(what), broken, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(app_build.sdk_at(third, self.sdk, cache).parent, cache)
            app_build.give_back()
            delete(cache / f"sdk-{third}")
        self.take(third)
        self.assertEqual([p.name for p in (old, *(cache / app_build.OWN / "gone").iterdir()) if p.exists()], [])

    def test_the_copy_of_its_own_goes_with_the_process(self):
        commit = self.commits(1)[0]
        done = self.start("app_build._take = lambda copy: False; copy = app_build.sdk_at(sys.argv[4], sdk, cache); print(copy, (copy / 'file').is_file())", commit, stdout=subprocess.PIPE)
        copy, there = done.communicate(timeout=300)[0].split()
        self.assertEqual([there, Path(copy).parent.exists(), done.returncode], ["True", False, 0])

    def test_builds_that_make_and_take_copies_at_once_all_get_theirs(self):
        commits = self.commits(4)
        for commit in commits:
            self.take(commit, 40)
        code = ("for _ in range(4):\n"
                "    for commit in sys.argv[4:]:\n"
                "        copy = app_build.sdk_at(commit, sdk, cache)\n"
                "        os.utime(app_build._note(copy), (1, 1))\n"
                "        assert (copy / 'file').is_file()\n"
                "        app_build.give_back()\n")
        for each in [self.start(code, *commits[n:], *commits[:n], stderr=subprocess.PIPE) for n in range(4)]:
            said = each.communicate(timeout=300)[1]
            self.assertEqual(each.returncode, 0, said)

    def test_an_unknown_commit_a_short_or_a_missing_pin_is_refused(self):
        self.pin("0" * 40)
        self.assertRaisesRegex(SystemExit, "does not have the pinned commit 0{40}: fetch it first", self.sdk_used)
        self.pin("abc")
        self.assertRaisesRegex(SystemExit, "not a full hash", self.sdk_used)
        (self.program / "sdk.json").unlink()
        self.assertRaisesRegex(SystemExit, "does not name a commit", self.sdk_used)

    def test_two_consecutive_pinned_snapshot_builds_keep_snapshot_immutable(self):
        # Running tools/app_build.py twice consecutively against a pinned SDK commit must
        # pass both times and leave zero generated files inside the immutable sdk-<commit> directory.
        import shutil
        sys.path.insert(0, str(ROOT / "tools"))
        import bootstrap as boot

        for part in boot.components() + boot.sources():
            if not boot.home(part).is_dir():
                self.skipTest(f"needs bootstrapped {part['name']} in {boot.tools_root()}")

        skip = shutil.ignore_patterns("__pycache__", "node_modules", "build")
        for folder in ("tools", "cmake", "abi", "include", "src", "ui", "parts", "fonts", "licenses"):
            shutil.copytree(ROOT / folder, self.sdk / folder, ignore=skip, dirs_exist_ok=True)
        for rel in ("toolchain.json", "parts.json"):
            shutil.copy2(ROOT / rel, self.sdk / rel)
        git(self.sdk, "add", "tools", "cmake", "abi", "include", "src", "ui", "parts", "fonts", "licenses", "toolchain.json", "parts.json")
        git(self.sdk, "commit", "-qm", "add sdk build tools and cxx part")
        commit = git(self.sdk, "rev-parse", "HEAD")
        self.pin(commit)
        (self.program / "main.cpp").write_text(
            '#include <impossible/base.h>\n#include <vector>\n'
            'extern "C" int im_main(void) { std::vector<int> v{1, 2, 3}; return v.size() == 3 ? 0 : 1; }\n',
            encoding="utf-8",
            newline="\n",
        )
        (self.program / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.28)\n"
            "project(pin_smoke LANGUAGES C CXX)\n"
            'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
            "add_executable(pin_smoke main.cpp)\n"
            "target_link_libraries(pin_smoke PRIVATE ImpossibleCxx)\n"
            "target_link_options(pin_smoke PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)\n",
            encoding="utf-8",
            newline="\n",
        )
        snap = boot.tools_root() / f"sdk-{commit}"
        self.addCleanup(shutil.rmtree, snap, True)
        out = Path(self.temp.name, "app_out")
        def run_kill_tree(cmd, timeout):
            sys.path.insert(0, str(self.sdk / "tools"))
            import private_desktop as _pd
            if cmd and _pd._is_windows_exe(cmd[0]):
                res = _pd.run(cmd, timeout=timeout, capture_output=True, text=True)
                return res.returncode, res.stdout or "", res.stderr or ""
            cmd, timeout = workers.limited(cmd, timeout)
            kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True}
            if os.name == "nt":
                kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            else:
                kw["start_new_session"] = True
            proc = subprocess.Popen(cmd, **kw)
            try:
                out_s, err_s = proc.communicate(timeout=timeout)
                return proc.returncode, out_s, err_s
            except BaseException:
                workers.end(proc)
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stderr is not None:
                    proc.stderr.close()
                raise

        import hashlib

        def snap_digest(root_dir):
            return {
                p.relative_to(root_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root_dir.rglob("*")) if p.is_file()
            }

        expected_snap = None
        for _ in range(2):
            rc, out_s, err_s = run_kill_tree(
                [sys.executable, str(self.sdk / "tools/app_build.py"), str(self.program), "--no-test", "--out", str(out)],
                timeout=CxxProgramBuild.BUILD,
            )
            self.assertEqual(rc, 0, err_s + out_s)
            self.assertTrue(snap.is_dir(), f"expected snapshot {snap}")
            self.assertTrue((out / "pin_smoke.exe").is_file(), "expected pin_smoke.exe built against ImpossibleCxx")
            self.assertFalse((snap / "build").exists(), "app_build must never write into immutable sdk-<commit> snapshot")
            # Verify the entire snapshot tree matches the pinned commit byte-for-byte after every build.
            app_build.sdk_at(commit, self.sdk, boot.tools_root())
            cur_snap = snap_digest(snap)
            if expected_snap is None:
                expected_snap = cur_snap
            else:
                self.assertEqual(cur_snap, expected_snap, "pinned snapshot files changed between consecutive builds")


class CxxProgramBuild(unittest.TestCase):
    """D09 T01 §8: impossible_add_program(... CXX ...), pinned compiler enforcement, tier checks, and app_build isolation."""

    # How long a child may take before it counts as hung. These are no measure of speed: on a machine with a load of 28 a build
    # of the C++ runtime took more than 300 seconds and a build of two files more than 60, and both were sound.
    RUN, STEP, BUILD = 300, 600, 1800

    @staticmethod
    def _run_kill_tree(cmd, timeout=600, env=None, cwd=None):
        tools_dir = str(Path(__file__).resolve().parents[1] / "tools")
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        import private_desktop as _pd
        if cmd and _pd._is_windows_exe(cmd[0]):
            res = _pd.run(cmd, cwd=cwd, env=env, timeout=timeout, capture_output=True, text=True)
            return res.returncode, res.stdout or "", res.stderr or ""
        cmd, timeout = workers.limited(cmd, timeout)
        kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True, "env": env, "cwd": cwd}
        if os.name == "nt":
            kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            kw["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kw)
        try:
            out_s, err_s = proc.communicate(timeout=timeout)
            return proc.returncode, out_s, err_s
        except BaseException:
            workers.end(proc)
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.stderr is not None:
                proc.stderr.close()
            raise

    @classmethod
    def _tools(cls):
        import bootstrap as boot
        exe = ".exe" if os.name == "nt" else ""
        parts = {p["name"]: boot.home(p) for p in boot.components()}
        srcs = {p["name"]: boot.home(p) for p in boot.sources()}
        return {
            "cmake": parts["cmake"] / "bin" / f"cmake{exe}",
            "ninja": parts["ninja"] / f"ninja{exe}",
            "llvm": parts["llvm-mingw"],
            "runtimes": srcs["llvm-runtimes"],
            "exe": exe,
        }

    def _require_tools(self):
        t = self._tools()
        for k in ("cmake", "ninja"):
            if not t[k].is_file():
                self.skipTest(f"needs bootstrapped {k}")
        if not t["llvm"].is_dir() or not t["runtimes"].is_dir():
            self.skipTest("needs bootstrapped llvm-mingw and llvm-runtimes")
        return t

    @staticmethod
    def _can_run_windows_pe():
        if os.name == "nt":
            return True
        return Path("/proc/sys/fs/binfmt_misc/WSLInterop").exists() or Path("/mnt/c/Windows/System32/cmd.exe").exists()

    def test_cxx_program_flags_prefix_maps_link_order_env_isolation_and_windows_run(self):
        t = self._require_tools()
        with tempfile.TemporaryDirectory() as td:
            # Directory with a space in its path to verify quoted -ffile-prefix-map arguments.
            app_dir = Path(td) / "my cxx app"
            app_dir.mkdir(parents=True)
            (app_dir / "main.cpp").write_text(
                "#if __cplusplus < 202302L\n"
                "#error expected C++23\n"
                "#endif\n"
                "#include <impossible/base.h>\n"
                "#include <charconv>\n"
                "#include <stdexcept>\n"
                "#include <string>\n"
                "static int check_runtime(void) {\n"
                "    char buf[32];\n"
                "    auto res = std::to_chars(buf, buf + sizeof(buf), 12345);\n"
                "    if (res.ec != std::errc{}) return 1;\n"
                "    std::string s(buf, res.ptr);\n"
                "    try { throw std::runtime_error(s); } catch (const std::runtime_error &e) {\n"
                "        return std::string(e.what()) == \"12345\" ? 0 : 2;\n"
                "    }\n"
                "}\n"
                "extern \"C\" int im_main(void) {\n"
                "    int rc = check_runtime();\n"
                "    if (rc == 0) (void)im_print(\"CXX_CMAKE_OK\\n\");\n"
                "    return rc;\n"
                "}\n",
                encoding="utf-8",
                newline="\n",
            )
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(CxxApp LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(CxxApp CONSOLE CXX TIER 0 SOURCES main.cpp)\n",
                encoding="utf-8",
                newline="\n",
            )
            # Distinguish shipping SDK artifact from a sibling MSVC developer-tools build.
            msvc_dir = app_dir / "build" / "msvc"
            msvc_dir.mkdir(parents=True)
            msvc_dummy = b"MSVC_DEV_TOOLS_NOT_SHIPPING"
            (msvc_dir / "CxxApp.exe").write_bytes(msvc_dummy)

            # Pre-seed --out with stale generic AND Release shell flags in CMakeCache.txt and pass hostile env.
            out_dir = Path(td) / "reused_out"
            out_dir.mkdir()
            (out_dir / "CMakeCache.txt").write_text(
                "CMAKE_CXX_FLAGS:STRING=-DOLD_SEEDED_CXX_FLAG=1\n"
                "CMAKE_EXE_LINKER_FLAGS:STRING=-Wl,--old-seeded-ld-flag\n"
                "CMAKE_STATIC_LINKER_FLAGS:STRING=--old-seeded-ar-flag\n"
                "CMAKE_CXX_FLAGS_RELEASE:STRING=-O3 -DNDEBUG -DOLD_RELEASE_CXX_FLAG=1\n"
                "CMAKE_EXE_LINKER_FLAGS_RELEASE:STRING=-Wl,--old-release-ld-flag\n"
                "CMAKE_STATIC_LINKER_FLAGS_RELEASE:STRING=--old-release-ar-flag\n",
                encoding="utf-8",
                newline="\n",
            )
            hostile_env = {
                **os.environ,
                "CC": "/nonexistent/hostile-cc",
                "CXX": "/nonexistent/hostile-cxx",
                "CFLAGS": "-DHOSTILE_ENV_C=1",
                "CXXFLAGS": "-DHOSTILE_ENV_CXX=1",
                "LDFLAGS": "-Wl,--hostile-env-ld",
            }
            rc, out_s, err_s = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(app_dir), "--any-sdk", "--no-test", "--out", str(out_dir)],
                timeout=CxxProgramBuild.BUILD,
                env=hostile_env,
            )
            self.assertEqual(rc, 0, err_s + out_s)

            # Inspect build.ninja for all 10 public_cxx_flags, both -ffile-prefix-map args,
            # absence of seeded/hostile flags, and ImpossibleCxx first on the LINK_LIBRARIES line.
            ninja_text = (out_dir / "build.ninja").read_text(encoding="utf-8")
            self.assertNotIn("OLD_SEEDED_CXX_FLAG", ninja_text)
            self.assertNotIn("old-seeded-ld-flag", ninja_text)
            self.assertNotIn("old-seeded-ar-flag", ninja_text)
            self.assertNotIn("OLD_RELEASE_CXX_FLAG", ninja_text)
            self.assertNotIn("old-release-ld-flag", ninja_text)
            self.assertNotIn("old-release-ar-flag", ninja_text)
            self.assertNotIn("HOSTILE_ENV_CXX", ninja_text)
            self.assertNotIn("hostile-env-ld", ninja_text)

            rt_spec = json.loads((ROOT / "parts/cxx/runtime_sources.json").read_text(encoding="utf-8"))
            cxx_obj_idx = ninja_text.find("CMakeFiles/CxxApp.dir/main.cpp.obj")
            self.assertNotEqual(cxx_obj_idx, -1, "missing main.cpp.obj rule in build.ninja")
            cxx_block = ninja_text[cxx_obj_idx:cxx_obj_idx + 4000]
            for flag in rt_spec["public_cxx_flags"]:
                self.assertIn(flag, cxx_block, f"missing public_cxx_flag {flag} in CxxApp compile rule")
            src_posix = app_dir.resolve().as_posix()
            sdk_posix = ROOT.resolve().as_posix()
            self.assertIn(f"-ffile-prefix-map={src_posix}=.", cxx_block)
            self.assertIn(f"-ffile-prefix-map={sdk_posix}=sdk", cxx_block)

            link_idx = ninja_text.find("build CxxApp.exe:")
            self.assertNotEqual(link_idx, -1, "missing CxxApp.exe link rule in build.ninja")
            link_lines = ninja_text[link_idx:].splitlines()[1:]
            edge_bindings = []
            for ln in link_lines:
                if not ln.startswith("  "):
                    break
                edge_bindings.append(ln.strip())
            link_lib_lines = [ln for ln in edge_bindings if ln.startswith("LINK_LIBRARIES =")]
            self.assertTrue(link_lib_lines, f"missing LINK_LIBRARIES binding in CxxApp.exe edge: {edge_bindings}")
            link_libs = link_lib_lines[0]
            pos_cxx = link_libs.find("libImpossibleCxx.a")
            pos_parts = link_libs.find("libImpossibleParts.a")
            pos_ui = link_libs.find("libImpossibleUI.a")
            pos_sdk = link_libs.find("libImpossibleSDK.a")
            self.assertTrue(0 <= pos_cxx < pos_parts < pos_ui < pos_sdk,
                            f"expected ImpossibleCxx before Parts/UI/SDK in LINK_LIBRARIES: {link_libs}")

            exe_path = out_dir / "CxxApp.exe"
            self.assertTrue(exe_path.is_file())
            self.assertNotEqual(exe_path.read_bytes(), msvc_dummy)
            self.assertEqual((msvc_dir / "CxxApp.exe").read_bytes(), msvc_dummy)

            # Verify import check explicitly and execute on Windows when on a Windows host.
            rc_imp, out_imp, err_imp = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/check_imports.py"), str(exe_path), "--tier", "0"],
                timeout=CxxProgramBuild.RUN,
            )
            self.assertEqual(rc_imp, 0, err_imp + out_imp)
            if self._can_run_windows_pe():
                os.chmod(exe_path, 0o755)
                rc_run, out_run, err_run = self._run_kill_tree([str(exe_path)], timeout=CxxProgramBuild.RUN)
                self.assertEqual(rc_run, 0, err_run + out_run)
                self.assertIn("CXX_CMAKE_OK", out_run)

    def test_cxx_tier_checkpoint_window_run_passes_tier1_fails_tier0_and_plain_win32_fails_link(self):
        self._require_tools()
        with tempfile.TemporaryDirectory() as td:
            app_dir = Path(td) / "tier_app"
            app_dir.mkdir()
            (app_dir / "main.cpp").write_text(
                "#include <impossible/base.h>\n"
                "#include <impossible/window.h>\n"
                "extern \"C\" int im_main(void) {\n"
                "    im_window w = {.title = L\"Tier\", .width = 160, .height = 120};\n"
                "    return im_window_run(&w, true) ? 0 : 1;\n"
                "}\n",
                encoding="utf-8",
                newline="\n",
            )
            cmake_tpl = (
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(TierApp LANGUAGES C CXX)\n"
                'include("${{IMPOSSIBLE_SDK_DIR}}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(TierApp CONSOLE CXX TIER {tier} SOURCES main.cpp)\n"
            )
            # Same source succeeds at Tier 1.
            (app_dir / "CMakeLists.txt").write_text(cmake_tpl.format(tier=1), encoding="utf-8", newline="\n")
            out1 = Path(td) / "out_t1"
            rc1, o1, e1 = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(app_dir), "--any-sdk", "--no-test", "--out", str(out1)],
                timeout=CxxProgramBuild.BUILD,
            )
            self.assertEqual(rc1, 0, e1 + o1)
            self.assertTrue((out1 / "TierApp.exe").is_file())

            # Same source fails at Tier 0 with the exact tier-0 diagnostic.
            (app_dir / "CMakeLists.txt").write_text(cmake_tpl.format(tier=0), encoding="utf-8", newline="\n")
            out0 = Path(td) / "out_t0"
            rc0, o0, e0 = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(app_dir), "--any-sdk", "--no-test", "--out", str(out0)],
                timeout=CxxProgramBuild.BUILD,
            )
            self.assertNotEqual(rc0, 0, "expected Tier 0 build with im_window_run to fail")
            self.assertIn("user32.dll: CreateWindowExW is not in tier 0", o0 + e0)

            # A shipping C++ target calling plain GetSystemMetrics directly fails to link (no system import libs).
            raw_dir = Path(td) / "raw_win32_app"
            raw_dir.mkdir()
            (raw_dir / "main.cpp").write_text(
                "#include <impossible/base.h>\n"
                'extern "C" __declspec(dllimport) int GetSystemMetrics(int);\n'
                'extern "C" int im_main(void) { return GetSystemMetrics(0) > 0 ? 0 : 1; }\n',
                encoding="utf-8",
                newline="\n",
            )
            (raw_dir / "CMakeLists.txt").write_text(cmake_tpl.format(tier=1), encoding="utf-8", newline="\n")
            out_raw = Path(td) / "out_raw"
            rc_raw, o_raw, e_raw = self._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(raw_dir), "--any-sdk", "--no-test", "--out", str(out_raw)],
                timeout=CxxProgramBuild.BUILD,
            )
            self.assertNotEqual(rc_raw, 0, "shipping target calling plain GetSystemMetrics must fail to link")
            self.assertIn("GetSystemMetrics", o_raw + e_raw)
            self.assertIn("undefined symbol", (o_raw + e_raw).lower())

    def test_compiler_pin_payload_and_public_helper_refusals(self):
        import shutil
        t = self._require_tools()
        sdk_posix = ROOT.resolve().as_posix()

        def configure(proj_dir, build_dir, extra_args, use_toolchain=True, llvm_dir=None, runtimes_dir=None):
            cmd = [str(t["cmake"]), "-S", str(proj_dir), "-B", str(build_dir), "-G", "Ninja",
                   f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                   f"-DPython3_EXECUTABLE={sys.executable}",
                   f"-DIMPOSSIBLE_SDK_DIR={sdk_posix}",
                   "-DCMAKE_BUILD_TYPE=Release"]
            if use_toolchain:
                cmd.append(f"-DCMAKE_TOOLCHAIN_FILE={ROOT / 'cmake/toolchain.cmake'}")
                cmd.append(f"-DIMPOSSIBLE_LLVM={llvm_dir if llvm_dir is not None else t['llvm']}")
            if runtimes_dir is not None:
                cmd.append(f"-DIMPOSSIBLE_LLVM_RUNTIMES={runtimes_dir}")
            cmd.extend(extra_args)
            return self._run_kill_tree(cmd, timeout=CxxProgramBuild.STEP)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            # 1) Fake IMPOSSIBLE_LLVM root with runnable marker driver: prove driver writes marker
            #    when invoked directly, then assert configure refuses BEFORE invoking it.
            fake_llvm = td_path / "fake_llvm"
            (fake_llvm / "bin").mkdir(parents=True)
            marker = td_path / "driver_invoked.txt"
            if os.name == "nt":
                marker_src = td_path / "marker_drv.c"
                marker_src.write_text(
                    "#include <stdio.h>\n"
                    "int main(void) {\n"
                    f'    FILE *f = fopen("{marker.as_posix()}", "wb");\n'
                    '    if (f) { fputs("RAN\\n", f); fclose(f); }\n'
                    "    return 0;\n"
                    "}\n",
                    encoding="utf-8",
                    newline="\n",
                )
                marker_bin = td_path / "marker_drv.exe"
                rc_m, om, em = self._run_kill_tree(
                    [str(t["llvm"] / "bin/x86_64-w64-mingw32-clang.exe"), str(marker_src), "-o", str(marker_bin)],
                    timeout=CxxProgramBuild.STEP,
                )
                self.assertEqual(rc_m, 0, em + om)
                for name in ("clang", "x86_64-w64-mingw32-clang", "x86_64-w64-mingw32-clang++"):
                    shutil.copy2(marker_bin, fake_llvm / "bin" / f"{name}.exe")
            else:
                for name in ("clang", "x86_64-w64-mingw32-clang", "x86_64-w64-mingw32-clang++"):
                    drv = fake_llvm / "bin" / name
                    drv.write_text(f"#!/bin/sh\necho RAN > '{marker}'\nexit 0\n", encoding="utf-8", newline="\n")
                    os.chmod(drv, 0o755)
            probe_drv = fake_llvm / "bin" / f"x86_64-w64-mingw32-clang{t['exe']}"
            rc_p, op, ep = self._run_kill_tree([str(probe_drv)], timeout=CxxProgramBuild.RUN)
            self.assertEqual(rc_p, 0, ep + op)
            self.assertTrue(marker.is_file(), "marker driver self-check failed to create marker")
            marker.unlink()

            p1 = td_path / "p_fake_llvm"
            p1.mkdir()
            (p1 / "main.c").write_text("int im_main(void) { return 0; }\n", encoding="utf-8")
            (p1 / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(P1 LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(P1 CONSOLE TIER 0 SOURCES main.c)\n",
                encoding="utf-8",
            )
            rc, o, e = configure(p1, td_path / "b_fake_llvm", [], llvm_dir=fake_llvm)
            self.assertNotEqual(rc, 0)
            self.assertIn("IMPOSSIBLE_LLVM is not the pinned llvm-mingw toolchain", o + e)
            self.assertFalse(marker.exists(), "unpinned driver must never be invoked before pin verification")

            # 2) Tampered compiler/linker payloads while receipt + wrappers match -> --verify-llvm refuses.
            import bootstrap as boot
            tc_data = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
            host_key = "windows" if os.name == "nt" else "linux"
            llvm_runs = next(p for p in tc_data[host_key] if p["name"] == "llvm-mingw")["runs"]
            payload_rels = (
                ("bin/clang-23.exe", "bin/libc++.dll", "bin/libLLVM-23.dll")
                if os.name == "nt"
                else ("bin/ld.lld", "lib/libLLVM.so.23.1")
            )
            for idx_p, payload_rel in enumerate(payload_rels):
                tamper_llvm = td_path / f"tamper_llvm_{idx_p}"
                (tamper_llvm / "bin").mkdir(parents=True)
                (tamper_llvm / "lib").mkdir(parents=True)
                shutil.copy2(t["llvm"] / boot.PIN_RECEIPT, tamper_llvm / boot.PIN_RECEIPT)
                for rel in llvm_runs:
                    dst = tamper_llvm / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if rel == payload_rel:
                        dst.write_bytes(b"TAMPERED_LLVM_PAYLOAD")
                    else:
                        os.symlink(t["llvm"] / rel, dst) if os.name != "nt" else shutil.copy2(t["llvm"] / rel, dst)
                rc_v, o_v, e_v = self._run_kill_tree(
                    [sys.executable, str(ROOT / "tools/bootstrap.py"), "--verify-llvm", str(tamper_llvm)],
                    timeout=CxxProgramBuild.RUN,
                )
                self.assertNotEqual(rc_v, 0, f"expected --verify-llvm to reject tampered {payload_rel}")
                self.assertIn(payload_rel.split("/")[-1], o_v + e_v)

            # 3) Installed i686-w64-mingw32-clang++ override -> refused (driver filename preserved).
            i686_cxx = t["llvm"] / "bin" / f"i686-w64-mingw32-clang++{t['exe']}"
            self.assertTrue(i686_cxx.is_file(), f"expected {i686_cxx} in pinned llvm-mingw")
            rc, o, e = configure(p1, td_path / "b_i686_cxx", [f"-DCMAKE_CXX_COMPILER={i686_cxx}"])
            self.assertNotEqual(rc, 0)
            self.assertIn("shipping targets require the pinned llvm-mingw compiler", o + e)

            # 4) C compiler override -> refused.
            i686_c = t["llvm"] / "bin" / f"i686-w64-mingw32-clang{t['exe']}"
            rc, o, e = configure(p1, td_path / "b_i686_c", [f"-DCMAKE_C_COMPILER={i686_c}"])
            self.assertNotEqual(rc, 0)
            self.assertIn("shipping targets require the pinned llvm-mingw compiler", o + e)

            # 5) Missing toolchain file -> refused with SDK diagnostic (before enable_language(RC)).
            rc, o, e = configure(p1, td_path / "b_no_tc", [], use_toolchain=False)
            self.assertNotEqual(rc, 0)
            self.assertIn("configure with -DCMAKE_TOOLCHAIN_FILE=", " ".join((o + e).split()))

            # 6) Shipping UNCHECKED (without CXX and with CXX) and external impossible_add_test_program -> refused.
            for idx, kw in enumerate(("", "CXX ")):
                pu = td_path / f"p_unchecked_{idx}"
                pu.mkdir()
                src_name = "main.cpp" if kw else "main.c"
                (pu / src_name).write_text('extern "C" int im_main(void) { return 0; }\n' if kw else "int im_main(void) { return 0; }\n", encoding="utf-8")
                (pu / "CMakeLists.txt").write_text(
                    "cmake_minimum_required(VERSION 4.0)\nproject(PU LANGUAGES C CXX)\n"
                    'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                    f"impossible_add_program(PU CONSOLE {kw}UNCHECKED SOURCES {src_name})\n",
                    encoding="utf-8",
                )
                rc, o, e = configure(pu, td_path / f"b_unchecked_{idx}", [], runtimes_dir=t["runtimes"])
                self.assertNotEqual(rc, 0)
                self.assertIn("UNCHECKED is not allowed on impossible_add_program", o + e)

            pt = td_path / "p_ext_test"
            pt.mkdir()
            (pt / "main.c").write_text("int im_main(void) { return 0; }\n", encoding="utf-8")
            (pt / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PT LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_test_program(PT CONSOLE TIER 0 SOURCES main.c)\n",
                encoding="utf-8",
            )
            rc, o, e = configure(pt, td_path / "b_ext_test", [], runtimes_dir=t["runtimes"])
            self.assertNotEqual(rc, 0)
            self.assertIn("impossible_add_test_program is reserved for internal SDK test fixtures", o + e)

            # 7) C++ sources without CXX keyword: uncommon suffix (main.c++) AND explicit LANGUAGE CXX property.
            p_ext = td_path / "p_no_cxx_ext"
            p_ext.mkdir()
            (p_ext / "main.c++").write_text('extern "C" int im_main(void) { return 0; }\n', encoding="utf-8")
            (p_ext / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PExt LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PExt CONSOLE TIER 0 SOURCES main.c++)\n",
                encoding="utf-8",
            )
            rc, o, e = configure(p_ext, td_path / "b_no_cxx_ext", [], runtimes_dir=t["runtimes"])
            self.assertNotEqual(rc, 0)
            self.assertIn("C++ sources require the CXX keyword", o + e)

            p_prop = td_path / "p_no_cxx_prop"
            p_prop.mkdir()
            (p_prop / "main.c").write_text('extern "C" int im_main(void) { return 0; }\n', encoding="utf-8")
            (p_prop / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PProp LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "set_source_files_properties(main.c PROPERTIES LANGUAGE CXX)\n"
                "impossible_add_program(PProp CONSOLE TIER 0 SOURCES main.c)\n",
                encoding="utf-8",
            )
            rc, o, e = configure(p_prop, td_path / "b_no_cxx_prop", [], runtimes_dir=t["runtimes"])
            self.assertNotEqual(rc, 0)
            self.assertIn("C++ sources require the CXX keyword", o + e)

            # 7b) Late target_sources() .cpp added after impossible_add_program without CXX -> build fails.
            p_late = td_path / "p_late_cxx"
            p_late.mkdir()
            (p_late / "main.c").write_text("extern int extra_fn(void); int im_main(void) { return extra_fn(); }\n", encoding="utf-8")
            (p_late / "extra.cpp").write_text('extern "C" int extra_fn(void) { return 0; }\n', encoding="utf-8")
            (p_late / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PLate LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PLate CONSOLE TIER 0 SOURCES main.c)\n"
                "target_sources(PLate PRIVATE extra.cpp)\n",
                encoding="utf-8",
            )
            b_late = td_path / "b_late_cxx"
            rc_lc, o_lc, e_lc = configure(p_late, b_late, [], runtimes_dir=t["runtimes"])
            self.assertEqual(rc_lc, 0, e_lc + o_lc)
            rc_lb, o_lb, e_lb = self._run_kill_tree([str(t["cmake"]), "--build", str(b_late)], timeout=CxxProgramBuild.STEP)
            self.assertNotEqual(rc_lb, 0, "late target_sources() .cpp without CXX must fail build")
            self.assertIn("C++ sources require the CXX keyword in impossible_add_program", o_lb + e_lb)

            # 8) CXX without materialized runtime -> refused; supplying IMPOSSIBLE_LLVM_RUNTIMES -> configures cleanly.
            iso_sdk = td_path / "iso_sdk"
            skip = shutil.ignore_patterns("__pycache__", "node_modules", "build")
            for folder in ("cmake", "abi", "include", "src", "ui", "parts", "tools"):
                shutil.copytree(ROOT / folder, iso_sdk / folder, ignore=skip)
            shutil.copy2(ROOT / "toolchain.json", iso_sdk / "toolchain.json")
            shutil.copy2(ROOT / "parts.json", iso_sdk / "parts.json")
            p_rt = td_path / "p_no_rt"
            p_rt.mkdir()
            (p_rt / "main.cpp").write_text('extern "C" int im_main(void) { return 0; }\n', encoding="utf-8")
            (p_rt / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\nproject(PRt LANGUAGES C CXX)\n"
                f'include("{iso_sdk.as_posix()}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PRt CONSOLE CXX TIER 0 SOURCES main.cpp)\n",
                encoding="utf-8",
            )
            rc_no_rt, o_nr, e_nr = self._run_kill_tree(
                [str(t["cmake"]), "-S", str(p_rt), "-B", str(td_path / "b_no_rt"), "-G", "Ninja",
                 f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                 f"-DCMAKE_TOOLCHAIN_FILE={iso_sdk / 'cmake/toolchain.cmake'}",
                 f"-DIMPOSSIBLE_LLVM={t['llvm']}",
                 f"-DPython3_EXECUTABLE={sys.executable}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                timeout=CxxProgramBuild.STEP,
            )
            self.assertNotEqual(rc_no_rt, 0)
            self.assertIn("CXX requires ImpossibleCxx", o_nr + e_nr)

            rc_ok_rt, o_or, e_or = self._run_kill_tree(
                [str(t["cmake"]), "-S", str(p_rt), "-B", str(td_path / "b_ok_rt"), "-G", "Ninja",
                 f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                 f"-DCMAKE_TOOLCHAIN_FILE={iso_sdk / 'cmake/toolchain.cmake'}",
                 f"-DIMPOSSIBLE_LLVM={t['llvm']}",
                 f"-DIMPOSSIBLE_LLVM_RUNTIMES={t['runtimes']}",
                 f"-DPython3_EXECUTABLE={sys.executable}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                timeout=CxxProgramBuild.STEP,
            )
            self.assertEqual(rc_ok_rt, 0, e_or + o_or)


class CxxProofSample(unittest.TestCase):
    """D09 T01 §9: C++23 proof sample (module, 2-frame unwind, 2-thread TLS, static ctor/dtor, tier 0, negative mutants)."""

    EXPECTED_LINES = [
        "STATIC_CTOR_BEFORE_MAIN",
        "MODULE:49",
        "DTOR_BEFORE_CATCH",
        "CATCH_AFTER_DTOR",
        "TLS:t1=101,t2=202",
        "IM_MAIN_DONE",
        "STATIC_DTOR_AFTER_MAIN",
    ]

    @staticmethod
    def _assert_ddi_module_contract(obj_dir):
        mod_ddi_files = list(obj_dir.rglob("module.cppm.obj.ddi"))
        main_ddi_files = list(obj_dir.rglob("main.cpp.obj.ddi"))
        if not mod_ddi_files or not main_ddi_files:
            raise AssertionError(f"missing P1689 .ddi files under {obj_dir}: mod={mod_ddi_files} main={main_ddi_files}")
        mod_data = json.loads(mod_ddi_files[0].read_text(encoding="utf-8"))
        main_data = json.loads(main_ddi_files[0].read_text(encoding="utf-8"))
        provides = [p.get("logical-name") for r in mod_data.get("rules", []) for p in r.get("provides", [])]
        requires = [q.get("logical-name") for r in main_data.get("rules", []) for q in r.get("requires", [])]
        if "impossible.sample" not in provides:
            raise AssertionError(f"module.cppm does not provide impossible.sample: {mod_data}")
        if "impossible.sample" not in requires:
            raise AssertionError(f"main.cpp does not require impossible.sample: {main_data}")

    @staticmethod
    def _assert_tier0_and_no_ms_crt(exe_path):
        import check_imports
        rc, out_s, err_s = CxxProgramBuild._run_kill_tree(
            [sys.executable, str(ROOT / "tools/check_imports.py"), str(exe_path), "--tier", "0"],
            timeout=CxxProgramBuild.RUN,
        )
        if rc != 0:
            raise AssertionError(f"check_imports --tier 0 failed on {exe_path}: {err_s}{out_s}")
        imports = list(check_imports.Image(exe_path.read_bytes()).imports())
        dlls = sorted({dll.lower() for dll, _ in imports})
        bad_prefixes = ("vcruntime", "msvcp", "ucrtbase", "msvcrt", "api-ms-win-crt")
        bad = [d for d in dlls if d.startswith(bad_prefixes)]
        if bad:
            raise AssertionError(f"{exe_path} imports Microsoft runtime DLLs: {bad}")

    def test_sdk_built_hello_cxx_artifact_imports_modules_and_windows_run(self):
        # Must NOT require bootstrapped build tools in IMPOSSIBLE_TOOLS so tools/prove.py .
        # on a fresh Windows account always verifies and executes the WSL-built artifact.
        import bootstrap as boot
        sdk_build = Path(os.environ.get("IMPOSSIBLE_BUILD", ROOT / "build" / boot.host()))
        sdk_exe = sdk_build / "hello-cxx.exe"
        self.assertTrue(sdk_exe.is_file(), f"expected {sdk_exe} from SDK build")
        self._assert_ddi_module_contract(sdk_build / "CMakeFiles/hello-cxx.dir")
        self._assert_tier0_and_no_ms_crt(sdk_exe)
        if CxxProgramBuild._can_run_windows_pe():
            os.chmod(sdk_exe, 0o755)
            rc, out_s, err_s = CxxProgramBuild._run_kill_tree([str(sdk_exe)], timeout=CxxProgramBuild.RUN)
            self.assertEqual(rc, 0, f"SDK hello-cxx.exe failed (rc={rc}): {err_s}{out_s}")
            self.assertEqual(out_s.splitlines(), self.EXPECTED_LINES)

    def test_external_app_out_of_tree_module_scanner_pin_and_negative_checkpoints(self):
        import shutil
        t = CxxProgramBuild._tools()
        for k in ("cmake", "ninja"):
            if not t[k].is_file():
                self.skipTest(f"needs bootstrapped {k}")
        if not t["llvm"].is_dir() or not t["runtimes"].is_dir():
            self.skipTest("needs bootstrapped llvm-mingw and llvm-runtimes")

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            # 1) Build samples/cxx/ like an external app with nested out-of-tree modules
            #    (../shared/module.cppm and ../shared/detail/helper.cppm) via tools/app_build.py.
            shared_dir = td_path / "shared"
            detail_dir = shared_dir / "detail"
            detail_dir.mkdir(parents=True)
            shutil.copy2(ROOT / "samples/cxx/module.cppm", shared_dir / "module.cppm")
            (detail_dir / "helper.cppm").write_text(
                "export module impossible.sample.detail;\nexport int sample_detail_zero() { return 0; }\n",
                encoding="utf-8",
                newline="\n",
            )
            app_dir = td_path / "cxx_sample_app"
            app_dir.mkdir()
            shutil.copy2(ROOT / "samples/cxx/main.cpp", app_dir / "main.cpp")
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(HelloCxxApp LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(hello-cxx CONSOLE CXX TIER 0 SOURCES main.cpp ../shared/module.cppm ../shared/detail/helper.cppm)\n",
                encoding="utf-8",
                newline="\n",
            )
            app_out = td_path / "app_out"
            rc, o, e = CxxProgramBuild._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(app_dir), "--any-sdk", "--no-test", "--out", str(app_out)],
                timeout=CxxProgramBuild.BUILD,
            )
            self.assertEqual(rc, 0, e + o)
            app_exe = app_out / "hello-cxx.exe"
            self.assertTrue(app_exe.is_file())
            self._assert_ddi_module_contract(app_out / "CMakeFiles/hello-cxx.dir")
            self._assert_tier0_and_no_ms_crt(app_exe)
            rules_text = (app_out / "CMakeFiles/rules.ninja").read_text(encoding="utf-8")
            self.assertIn(f"clang-scan-deps{t['exe']}", rules_text)
            self.assertNotIn("x86_64-w64-mingw32-clang-scan-deps", rules_text)
            if CxxProgramBuild._can_run_windows_pe():
                os.chmod(app_exe, 0o755)
                rc_r, out_r, err_r = CxxProgramBuild._run_kill_tree([str(app_exe)], timeout=CxxProgramBuild.RUN)
                self.assertEqual(rc_r, 0, f"app hello-cxx.exe failed (rc={rc_r}): {err_r}{out_r}")
                self.assertEqual(out_r.splitlines(), self.EXPECTED_LINES)

            # 2) Scanner override refusal: overriding CMAKE_CXX_COMPILER_CLANG_SCAN_DEPS is refused.
            rc_so, o_so, e_so = CxxProgramBuild._run_kill_tree(
                [str(t["cmake"]), "-S", str(app_dir), "-B", str(td_path / "b_scan_override"), "-G", "Ninja",
                 f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                 f"-DCMAKE_TOOLCHAIN_FILE={ROOT / 'cmake/toolchain.cmake'}",
                 f"-DIMPOSSIBLE_SDK_DIR={ROOT.resolve().as_posix()}",
                 f"-DIMPOSSIBLE_LLVM={t['llvm']}",
                 f"-DIMPOSSIBLE_LLVM_RUNTIMES={t['runtimes']}",
                 f"-DPython3_EXECUTABLE={sys.executable}",
                 f"-DCMAKE_CXX_COMPILER_CLANG_SCAN_DEPS={t['llvm'] / 'bin' / ('x86_64-w64-mingw32-clang-scan-deps' + t['exe'])}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                timeout=CxxProgramBuild.STEP,
            )
            self.assertNotEqual(rc_so, 0, "overriding CMAKE_CXX_COMPILER_CLANG_SCAN_DEPS must be refused")
            self.assertIn("shipping targets require the pinned llvm-mingw compiler", o_so + e_so)

            # 3) Negative checkpoint 1: narrow single-token catch mutation (runtime_error -> logic_error)
            #    so the thrown std::runtime_error escapes uncaught after printing pre-throw markers.
            mut_catch_dir = td_path / "mut_nocatch"
            mut_catch_dir.mkdir()
            shutil.copy2(ROOT / "samples/cxx/module.cppm", mut_catch_dir / "module.cppm")
            orig_src = (ROOT / "samples/cxx/main.cpp").read_text(encoding="utf-8")
            target_catch = "catch (const std::runtime_error &e)"
            self.assertIn(target_catch, orig_src)
            (mut_catch_dir / "main.cpp").write_text(
                orig_src.replace(target_catch, "catch (const std::logic_error &e)", 1),
                encoding="utf-8",
                newline="\n",
            )
            (mut_catch_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(MutNoCatch LANGUAGES C CXX)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(mut-nocatch CONSOLE CXX TIER 0 SOURCES main.cpp module.cppm)\n",
                encoding="utf-8",
                newline="\n",
            )
            mut_catch_out = td_path / "mut_nocatch_out"
            rc_mc, o_mc, e_mc = CxxProgramBuild._run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(mut_catch_dir), "--any-sdk", "--no-test", "--out", str(mut_catch_out)],
                timeout=CxxProgramBuild.BUILD,
            )
            self.assertEqual(rc_mc, 0, e_mc + o_mc)
            if CxxProgramBuild._can_run_windows_pe():
                mut_exe = mut_catch_out / "mut-nocatch.exe"
                os.chmod(mut_exe, 0o755)
                rc_mr, out_mr, _err_mr = CxxProgramBuild._run_kill_tree([str(mut_exe)], timeout=CxxProgramBuild.RUN)
                self.assertNotEqual(rc_mr, 0, "uncaught exception mutant must exit non-zero")
                lines_mr = out_mr.splitlines()
                self.assertIn("STATIC_CTOR_BEFORE_MAIN", lines_mr)
                self.assertIn("MODULE:49", lines_mr)
                self.assertNotIn("CATCH_AFTER_DTOR", lines_mr)

            # 4) Negative checkpoint 2: drop -femulated-tls from parts/cxx/runtime_sources.json in a
            #    disposable SDK copy -> verify -femulated-tls absent from sample compile command and build fails on TLS.
            mut_sdk = td_path / "mut_sdk"
            skip = shutil.ignore_patterns("__pycache__", "node_modules", "build")
            for folder in ("cmake", "abi", "include", "src", "ui", "parts", "tools"):
                shutil.copytree(ROOT / folder, mut_sdk / folder, ignore=skip)
            shutil.copy2(ROOT / "toolchain.json", mut_sdk / "toolchain.json")
            shutil.copy2(ROOT / "parts.json", mut_sdk / "parts.json")
            rt_path = mut_sdk / "parts/cxx/runtime_sources.json"
            rt_data = json.loads(rt_path.read_text(encoding="utf-8"))
            self.assertIn("-femulated-tls", rt_data["public_cxx_flags"])
            rt_data["public_cxx_flags"] = [f for f in rt_data["public_cxx_flags"] if f != "-femulated-tls"]
            rt_path.write_text(json.dumps(rt_data, indent=2) + "\n", encoding="utf-8", newline="\n")

            mut_tls_out = td_path / "mut_tls_out"
            rc_tc, o_tc, e_tc = CxxProgramBuild._run_kill_tree(
                [str(t["cmake"]), "-S", str(app_dir), "-B", str(mut_tls_out), "-G", "Ninja",
                 f"-DCMAKE_MAKE_PROGRAM={t['ninja']}",
                 f"-DCMAKE_TOOLCHAIN_FILE={mut_sdk / 'cmake/toolchain.cmake'}",
                 f"-DIMPOSSIBLE_SDK_DIR={mut_sdk.as_posix()}",
                 f"-DIMPOSSIBLE_LLVM={t['llvm']}",
                 f"-DIMPOSSIBLE_LLVM_RUNTIMES={t['runtimes']}",
                 f"-DPython3_EXECUTABLE={sys.executable}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                timeout=CxxProgramBuild.STEP,
            )
            self.assertEqual(rc_tc, 0, e_tc + o_tc)
            ninja_tls = (mut_tls_out / "build.ninja").read_text(encoding="utf-8")
            main_idx = ninja_tls.find("CMakeFiles/hello-cxx.dir/main.cpp.obj:")
            self.assertNotEqual(main_idx, -1)
            main_bindings = []
            for ln in ninja_tls[main_idx:].splitlines()[1:]:
                if not ln.startswith("  "):
                    break
                main_bindings.append(ln)
            self.assertNotIn("-femulated-tls", "\n".join(main_bindings))

            rc_tb, o_tb, e_tb = CxxProgramBuild._run_kill_tree(
                [str(t["cmake"]), "--build", str(mut_tls_out), "--target", "hello-cxx"],
                timeout=CxxProgramBuild.BUILD,
            )
            self.assertNotEqual(rc_tb, 0, "dropping -femulated-tls must fail the sample build")
            combined_tb = o_tb + e_tb
            self.assertTrue(
                ("_tls_index" in combined_tb) or ("uses thread-local storage" in combined_tb),
                f"expected TLS-specific failure when -femulated-tls is dropped, got:\n{combined_tb}",
            )


class AppJsonFormat(unittest.TestCase):
    """D08 T01 §2: app.json schema, fixtures, needs, multi-program associations, and --all reporting."""

    def test_60_case_table_in_fixtures_is_judged_right(self):
        cases = json.loads((ROOT / "tests/fixtures/apps/cases.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 60)
        for case in cases:
            with self.subTest(case=case["id"]):
                faults = app_json.validate_data(case["data"])
                if case["expect"] == "pass":
                    self.assertEqual(faults, [], f"{case['id']} unexpectedly failed: {faults}")
                else:
                    self.assertTrue(faults, f"{case['id']} unexpectedly passed")
                    fields = [field for field, _ in faults]
                    self.assertIn(case["expect_field"], fields, f"{case['id']} faults: {faults}")

    def test_fixed_good_and_bad_fixture_files_in_clone(self):
        good_dir = ROOT / "tests/fixtures/apps/good"
        bad_dir = ROOT / "tests/fixtures/apps/bad"
        good_files = sorted(good_dir.glob("*.json"))
        bad_files = sorted(bad_dir.glob("*.json"))
        self.assertGreaterEqual(len(good_files), 4)
        self.assertGreaterEqual(len(bad_files), 5)

        for path in good_files:
            with self.subTest(good=path.name):
                loaded = app_json.load_file(path)
                self.assertIsInstance(loaded, dict)

        for path in bad_files:
            with self.subTest(bad=path.name):
                data, faults = app_json.validate_file(path)
                self.assertIsNone(data)
                self.assertTrue(faults, f"{path.name} should have failed")

        # Duplicate JSON keys must be caught from raw bytes, not lost by json.loads.
        _, dup_faults = app_json.validate_file(bad_dir / "duplicate-key.json")
        self.assertTrue(any(f == "$" and "duplicate JSON key" in m for f, m in dup_faults), dup_faults)

        # Heliograph's exact needs declaration passes unchanged through the public loader.
        helio = app_json.load_file(good_dir / "heliograph.json")
        self.assertEqual(
            helio["needs"],
            [{
                "id": "heliograph-queue",
                "what": "The OS Neon driver takes its next job with helio take --kind request --lane neon-a --json, not a queue folder.",
            }],
        )

        # Unpaired surrogate in parsed dict must be refused as non-UTF-8 printable text.
        surrogate_faults = app_json.validate_data({
            "name": "Demo", "label": "A\ud800B", "version": "0.1.0", "tier": 0, "opens": [], "needs": [],
        })
        self.assertTrue(any(f == "label" for f, _ in surrogate_faults), surrogate_faults)

        # Multi-program fixture assigns each file association to its owning executable.
        recto = app_json.load_file(good_dir / "recto-multi.json")
        entries = app_json.program_entries(recto)
        self.assertEqual([(e["name"], e["entry"], e["tier"]) for e in entries], [("Recto", "Recto.exe", 1), ("recto-cli", "recto-cli.exe", 0)])
        assocs = app_json.file_associations(recto)
        self.assertEqual(len(assocs), 1)
        self.assertEqual(assocs[0]["ext"], ".pdf")
        self.assertEqual(assocs[0]["owner"], "Recto.exe")
        self.assertEqual(assocs[0]["program"], "Recto")

    def test_all_folder_reporter_names_file_and_field_and_skips_nested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Good app
            (root / "GoodApp").mkdir()
            (root / "GoodApp/app.json").write_text(
                (ROOT / "tests/fixtures/apps/good/minimal.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            # Unrelated directory without app.json
            (root / "OtherDir").mkdir()
            # Nested intentionally bad fixture (must NOT be scanned by --all)
            (root / "SDK/tests/fixtures/apps/bad").mkdir(parents=True)
            (root / "SDK/tests/fixtures/apps/bad/app.json").write_text("{not json", encoding="utf-8")

            # Clean folder with only GoodApp passes
            ok_run = private_desktop.run(
                [sys.executable, str(ROOT / "tools/app_json.py"), "--all", str(root)],
                capture_output=True, text=True, timeout=300,
            )
            self.assertEqual(ok_run.returncode, 0, ok_run.stdout + ok_run.stderr)
            self.assertIn("checked 1 files, 0 faults", ok_run.stdout)

            # Add one app with multiple schema faults and one with malformed JSON
            (root / "MultiFault").mkdir()
            (root / "MultiFault/app.json").write_text(
                json.dumps({"name": "bad", "label": "", "version": "1.0", "tier": True, "opens": ["png"], "needs": []}),
                encoding="utf-8",
            )
            (root / "Malformed").mkdir()
            (root / "Malformed/app.json").write_text('{"name": "A", "name": "B"}', encoding="utf-8")

            bad_run = private_desktop.run(
                [sys.executable, str(ROOT / "tools/app_json.py"), "--all", str(root)],
                capture_output=True, text=True, timeout=300,
            )
            self.assertEqual(bad_run.returncode, 1)
            multi_path = str(root / "MultiFault" / "app.json")
            malformed_path = str(root / "Malformed" / "app.json")
            self.assertIn(f"{multi_path}: name:", bad_run.stdout)
            self.assertIn(f"{multi_path}: version:", bad_run.stdout)
            self.assertIn(f"{multi_path}: tier:", bad_run.stdout)
            self.assertIn(f"{malformed_path}: $: duplicate JSON key 'name'", bad_run.stdout)
            self.assertNotIn("fixtures", bad_run.stdout)
            self.assertIn("checked 3 files,", bad_run.stdout)

            # Escaped unpaired surrogate in an unknown JSON key must exit 1 cleanly without UnicodeEncodeError.
            surr_file = root / "SurrKey.json"
            surr_file.write_text('{"\\ud800": 0}', encoding="utf-8")
            surr_run = private_desktop.run(
                [sys.executable, str(ROOT / "tools/app_json.py"), str(surr_file)],
                capture_output=True, text=True, timeout=300,
            )
            self.assertEqual(surr_run.returncode, 1)
            self.assertIn("unknown top-level key", surr_run.stdout)
            self.assertNotIn("UnicodeEncodeError", surr_run.stderr)

            # Metadata lookup failure on a visible child entry must record a $ fault and continue.
            orig_stat = os.stat
            broken_child = root / "OtherDir"

            def flaky_stat(path, *a, **kw):
                if Path(path) == broken_child:
                    raise PermissionError(13, "Permission denied", str(path))
                return orig_stat(path, *a, **kw)

            os.stat = flaky_stat
            try:
                _, disc_faults = app_json.check_folder(root)
            finally:
                os.stat = orig_stat
            self.assertTrue(
                any(p == broken_child and f == "$" and "cannot inspect directory" in m for p, f, m in disc_faults),
                disc_faults,
            )

            # Inaccessible sibling directory records a $ fault without aborting readable siblings.
            if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() != 0:
                locked = root / "LockedDir"
                locked.mkdir()
                (locked / "app.json").write_text("{}", encoding="utf-8")
                locked.chmod(0o000)
                try:
                    locked_run = private_desktop.run(
                        [sys.executable, str(ROOT / "tools/app_json.py"), "--all", str(root)],
                        capture_output=True, text=True, timeout=300,
                    )
                finally:
                    locked.chmod(0o755)
                self.assertEqual(locked_run.returncode, 1)
                self.assertIn(f"{locked}: $: cannot inspect directory", locked_run.stdout)
                self.assertIn(f"{multi_path}: name:", locked_run.stdout)


class AppBuildTierMeasurement(unittest.TestCase):
    """D08 T01 §2: app_build.py measures per-executable tier, rejects stale/missing/forbidden executables, and honors SDK pin."""

    _TIER0_SRC = "#include <impossible/base.h>\nint im_main(void) { return 0; }\n"
    _TIER1_SRC = (
        "#include <impossible/base.h>\n"
        "#include <impossible/window.h>\n"
        "static void paint(im_window *w, im_canvas *c) { (void)w; (void)c; }\n"
        "int im_main(void) {\n"
        "    im_window w = {0};\n"
        "    w.title = L\"Tier1\";\n"
        "    w.width = 100;\n"
        "    w.height = 100;\n"
        "    w.paint = paint;\n"
        "    return im_window_run(&w, true) ? 0 : 1;\n"
        "}\n"
    )

    def _run_app_build(self, app_dir, out_dir, *, any_sdk=True, sdk_root=ROOT):
        cmd = [sys.executable, str(sdk_root / "tools/app_build.py"), str(app_dir), "--no-test", "--out", str(out_dir)]
        if any_sdk:
            cmd.append("--any-sdk")
        rc, out_s, err_s = CxxProgramBuild._run_kill_tree(cmd, timeout=CxxProgramBuild.BUILD)
        return subprocess.CompletedProcess(cmd, rc, out_s, err_s)

    def test_norm_graph_path_preserves_case_across_separators(self):
        self.assertEqual(app_build._norm_graph_path(r"bin\recto-cli.exe"), "bin/recto-cli.exe")
        self.assertEqual(app_build._norm_graph_path(r".\Bin\Recto-Cli.exe"), "Bin/Recto-Cli.exe")
        self.assertNotEqual(
            app_build._norm_graph_path(r"bin\recto-cli.exe"),
            app_build._norm_graph_path("Bin/Recto-Cli.exe"),
        )

    def test_single_and_multi_program_tier_measurement_and_refusals(self):
        """Reuse one build directory across single-program and multi-program tier checks to avoid rebuilding SDK libraries."""
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp, "TierApp")
            app_dir.mkdir()
            (app_dir / "gui.c").write_text(self._TIER1_SRC, encoding="utf-8", newline="\n")
            (app_dir / "cli.c").write_text(self._TIER0_SRC, encoding="utf-8", newline="\n")
            # CMake ceiling is TIER 2 so CMake itself passes and app_build.py's manifest check is reached for 0, 1, and 2.
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(TierApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(TierApp WINDOW TIER 2 SOURCES gui.c)\n",
                encoding="utf-8", newline="\n",
            )
            out = Path(tmp, "out")

            def write_manifest(tier):
                (app_dir / "app.json").write_text(
                    json.dumps({"name": "TierApp", "label": "Tier App", "version": "0.1.0", "tier": tier, "opens": [], "needs": []}),
                    encoding="utf-8", newline="\n",
                )

            # Exact match (declared 1 == measured 1) passes.
            write_manifest(1)
            ok = self._run_app_build(app_dir, out)
            self.assertEqual(ok.returncode, 0, ok.stderr + ok.stdout)

            # Above declared tier (declared 0 < measured 1) fails naming program, exe, tiers, and offending DLL+function.
            write_manifest(0)
            above = self._run_app_build(app_dir, out)
            self.assertNotEqual(above.returncode, 0)
            self.assertIn("TierApp: TierApp.exe: measured tier 1 is above declared tier 0", above.stderr)
            self.assertIn("user32.dll:", above.stderr)
            self.assertIn("is not in tier 0", above.stderr)

            # Single tiers.load per measure_tier call and call-time TIERS override in check_imports.
            import tiers as tiers_mod
            exe_bytes = (out / "TierApp.exe").read_bytes()
            orig_load = tiers_mod.load
            load_calls = []

            def counted_load(path=tiers_mod.DEFAULT_PATH):
                load_calls.append(path)
                return orig_load(path)

            tiers_mod.load = counted_load
            try:
                measured_t, reasons_t = check_imports.measure_tier(exe_bytes)
            finally:
                tiers_mod.load = orig_load
            self.assertEqual((measured_t, reasons_t), (1, []))
            self.assertEqual(len(load_calls), 1, f"expected 1 tiers.load call, got {len(load_calls)}")

            orig_tiers = check_imports.TIERS
            check_imports.TIERS = Path(tmp, "missing-tiers.json")
            try:
                with self.assertRaises(tiers_mod.TiersError):
                    check_imports.problems(exe_bytes, 0)
            finally:
                check_imports.TIERS = orig_tiers

            # Below declared tier (declared 2 > measured 1) fails naming program, exe, and tiers.
            write_manifest(2)
            below = self._run_app_build(app_dir, out)
            self.assertNotEqual(below.returncode, 0)
            self.assertIn("TierApp: TierApp.exe: measured tier 1 is below declared tier 2", below.stderr)

            # Multi-program (Recto=1, recto-cli=0) in the SAME out directory reuses all compiled SDK libraries.
            cmake_two = (
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(TierApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(Recto WINDOW TIER 1 SOURCES gui.c)\n"
                "impossible_add_program(recto-cli CONSOLE TIER 1 SOURCES cli.c)\n"
            )
            (app_dir / "CMakeLists.txt").write_text(cmake_two, encoding="utf-8", newline="\n")
            manifest = {
                "name": "Recto",
                "label": "Recto",
                "version": "0.1.0",
                "opens": [],
                "needs": [],
                "programs": [
                    {"name": "Recto", "entry": "Recto.exe", "tier": 1, "opens": [{"ext": ".pdf", "label": "PDF"}]},
                    {"name": "recto-cli", "entry": "recto-cli.exe", "tier": 0, "opens": []},
                ],
            }
            (app_dir / "app.json").write_text(json.dumps(manifest), encoding="utf-8", newline="\n")

            # Both match their own tiers (Recto=1, recto-cli=0), including case-insensitive entry lookup.
            ok_multi = self._run_app_build(app_dir, out)
            self.assertEqual(ok_multi.returncode, 0, ok_multi.stderr + ok_multi.stdout)
            self.assertTrue((out / "Recto.exe").is_file())
            self.assertTrue((out / "recto-cli.exe").is_file())

            case_manifest = json.loads(json.dumps(manifest))
            case_manifest["programs"][0]["entry"] = "recto.exe"
            (app_dir / "app.json").write_text(json.dumps(case_manifest), encoding="utf-8", newline="\n")
            case_ok = self._run_app_build(app_dir, out)
            self.assertEqual(case_ok.returncode, 0, case_ok.stderr + case_ok.stdout)

            # Declaring recto-cli at tier 1 fails (proves each executable is measured separately).
            bad_cli = json.loads(json.dumps(manifest))
            bad_cli["programs"][1]["tier"] = 1
            (app_dir / "app.json").write_text(json.dumps(bad_cli), encoding="utf-8", newline="\n")
            mismatch = self._run_app_build(app_dir, out)
            self.assertNotEqual(mismatch.returncode, 0)
            self.assertIn("recto-cli: recto-cli.exe: measured tier 0 is below declared tier 1", mismatch.stderr)

            # Making recto-cli EXCLUDE_FROM_ALL while stale recto-cli.exe stays on disk MUST be refused!
            (app_dir / "app.json").write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
            cmake_excluded = (
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(TierApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(Recto WINDOW TIER 1 SOURCES gui.c)\n"
                "impossible_add_program(recto-cli CONSOLE TIER 1 SOURCES cli.c)\n"
                "set_target_properties(recto-cli PROPERTIES EXCLUDE_FROM_ALL TRUE)\n"
            )
            (app_dir / "CMakeLists.txt").write_text(cmake_excluded, encoding="utf-8", newline="\n")
            self.assertTrue((out / "recto-cli.exe").is_file(), "precondition: stale exe still exists in out")
            excluded = self._run_app_build(app_dir, out)
            self.assertNotEqual(excluded.returncode, 0)
            self.assertIn("recto-cli: declared executable recto-cli.exe was not produced by the current build", excluded.stderr)

            # Unrelated duplicate executable basenames in subdirectories must NOT block a valid manifest.
            (app_dir / "helper.c").write_text("int main(void) { return 0; }\n", encoding="utf-8", newline="\n")
            cmake_unrelated = (
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(TierApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(Recto WINDOW TIER 1 SOURCES gui.c)\n"
                "impossible_add_program(recto-cli CONSOLE TIER 1 SOURCES cli.c)\n"
                "add_executable(tool_a helper.c)\n"
                "set_target_properties(tool_a PROPERTIES OUTPUT_NAME helper RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/a)\n"
                "add_executable(tool_b helper.c)\n"
                "set_target_properties(tool_b PROPERTIES OUTPUT_NAME helper RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/b)\n"
            )
            (app_dir / "CMakeLists.txt").write_text(cmake_unrelated, encoding="utf-8", newline="\n")
            unrelated_ok = self._run_app_build(app_dir, out)
            self.assertEqual(unrelated_ok.returncode, 0, unrelated_ok.stderr + unrelated_ok.stdout)

            # Symlink-escaped executable and symlinked File API query path are refused without truncating outside files.
            if os.name != "nt":
                outside = Path(tmp, "outside.txt")
                outside.write_text("precious", encoding="utf-8")
                bad_out = Path(tmp, "bad_out")
                qdir = bad_out / ".cmake/api/v1/query/client-im-app-build"
                qdir.mkdir(parents=True)
                (qdir / "codemodel-v2").symlink_to(outside)
                with self.assertRaisesRegex(SystemExit, "must not be a symlink"):
                    app_build._prepare_cmake_file_api(bad_out)
                self.assertEqual(outside.read_text(encoding="utf-8"), "precious")

                saved_exe = Path(tmp, "saved-recto-cli.exe")
                saved_exe.write_bytes((out / "recto-cli.exe").read_bytes())
                (out / "recto-cli.exe").unlink()
                (out / "recto-cli.exe").symlink_to(saved_exe)
                try:
                    with self.assertRaisesRegex(SystemExit, "resolves outside output directory"):
                        app_build.verify_app_manifest(app_dir, out, sdk=ROOT)
                finally:
                    (out / "recto-cli.exe").unlink()
                    (out / "recto-cli.exe").write_bytes(saved_exe.read_bytes())

            # Output directory with a space AND (on POSIX) a case-distinct excluded target at Bin/Recto-Cli.exe.
            cmake_space_and_case = (
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(TierApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(Recto WINDOW TIER 1 SOURCES gui.c)\n"
                "set_target_properties(Recto PROPERTIES RUNTIME_OUTPUT_DIRECTORY \"${CMAKE_BINARY_DIR}/my folder\")\n"
                "impossible_add_program(recto-cli CONSOLE TIER 1 SOURCES cli.c)\n"
                "set_target_properties(recto-cli PROPERTIES RUNTIME_OUTPUT_DIRECTORY \"${CMAKE_BINARY_DIR}/bin\")\n"
                "impossible_add_program(recto-cli-stale CONSOLE TIER 1 SOURCES cli.c)\n"
                "set_target_properties(recto-cli-stale PROPERTIES OUTPUT_NAME Recto-Cli RUNTIME_OUTPUT_DIRECTORY \"${CMAKE_BINARY_DIR}/Bin\" EXCLUDE_FROM_ALL TRUE)\n"
            )
            (app_dir / "CMakeLists.txt").write_text(cmake_space_and_case, encoding="utf-8", newline="\n")
            space_ok = self._run_app_build(app_dir, out)
            self.assertEqual(space_ok.returncode, 0, space_ok.stderr + space_ok.stdout)
            self.assertTrue((out / "my folder" / "Recto.exe").is_file())
            self.assertTrue((out / "bin" / "recto-cli.exe").is_file())

            # Malformed CMake File API reply (truncated JSON and wrong root type []) produces a clean SystemExit.
            reply_dir = out / ".cmake/api/v1/reply"
            indices = sorted(reply_dir.glob("index-*.json"))
            self.assertTrue(indices)
            orig_index = indices[-1].read_text(encoding="utf-8")
            for bad_payload, expected_msg in (("{corrupt", "cannot read CMake File API reply"), ("[]", "must be a JSON object")):
                indices[-1].write_text(bad_payload, encoding="utf-8")
                try:
                    with self.assertRaisesRegex(SystemExit, expected_msg):
                        app_build.verify_app_manifest(app_dir, out, sdk=ROOT)
                finally:
                    indices[-1].write_text(orig_index, encoding="utf-8")

            # Unmeasurable/forbidden PE (e.g. TLS-using binary from plain add_executable) fails with its specific reason.
            tls_dir = Path(tmp, "TlsApp")
            tls_dir.mkdir()
            (tls_dir / "main.c").write_text(
                "__thread int tls_slot = 7;\n"
                "int main(void) { return tls_slot; }\n",
                encoding="utf-8", newline="\n",
            )
            (tls_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(TlsApp LANGUAGES C)\n"
                "add_executable(TlsApp main.c)\n",
                encoding="utf-8", newline="\n",
            )
            (tls_dir / "app.json").write_text(
                json.dumps({"name": "TlsApp", "label": "TLS App", "version": "0.1.0", "tier": 0, "opens": [], "needs": []}),
                encoding="utf-8", newline="\n",
            )
            tls_res = self._run_app_build(tls_dir, Path(tmp, "tls_out"))
            self.assertNotEqual(tls_res.returncode, 0)
            self.assertIn("not measurable", tls_res.stderr)
            self.assertIn("uses thread-local storage", tls_res.stderr)

    def test_pinned_sdk_uses_pinned_tiers_not_launcher_tiers(self):
        import shutil
        sys.path.insert(0, str(ROOT / "tools"))
        import bootstrap as boot

        for part in boot.components() + boot.sources():
            if not boot.home(part).is_dir():
                self.skipTest(f"needs bootstrapped {part['name']} in {boot.tools_root()}")

        with tempfile.TemporaryDirectory() as tmp:
            sdk_copy = Path(tmp, "sdk")
            skip = shutil.ignore_patterns("__pycache__", "node_modules", "build")
            for folder in ("tools", "cmake", "abi", "include", "src", "ui", "parts", "fonts", "licenses"):
                shutil.copytree(ROOT / folder, sdk_copy / folder, ignore=skip, dirs_exist_ok=True)
            for rel in ("toolchain.json", "parts.json"):
                shutil.copy2(ROOT / rel, sdk_copy / rel)
            git(sdk_copy, "init", "-q")
            git(sdk_copy, "config", "core.hooksPath", os.devnull)
            git(sdk_copy, "add", ".")
            git(sdk_copy, "commit", "-qm", "pinned sdk with standard tiers")
            pin_commit = git(sdk_copy, "rev-parse", "HEAD")

            # Mutate the launcher working tree's abi/tiers.json so ExitProcess moves from tier 0 to tier 1.
            tiers_file = sdk_copy / "abi/tiers.json"
            tdata = json.loads(tiers_file.read_text(encoding="utf-8"))
            t0_k32 = tdata["tiers"][0]["functions"]["kernel32.dll"]
            self.assertIn("ExitProcess", t0_k32)
            t0_k32.remove("ExitProcess")
            tdata["tiers"][1]["functions"].setdefault("kernel32.dll", []).append("ExitProcess")
            tiers_file.write_text(json.dumps(tdata, indent=2) + "\n", encoding="utf-8", newline="\n")

            app_dir = Path(tmp, "PinnedApp")
            app_dir.mkdir()
            (app_dir / "main.c").write_text(self._TIER0_SRC, encoding="utf-8", newline="\n")
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(PinnedApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PinnedApp CONSOLE TIER 1 SOURCES main.c)\n",
                encoding="utf-8", newline="\n",
            )
            (app_dir / "sdk.json").write_text(json.dumps({"commit": pin_commit}), encoding="utf-8", newline="\n")
            (app_dir / "app.json").write_text(
                json.dumps({"name": "PinnedApp", "label": "Pinned App", "version": "0.1.0", "tier": 0, "opens": [], "needs": []}),
                encoding="utf-8", newline="\n",
            )
            snap = boot.tools_root() / f"sdk-{pin_commit}"
            self.addCleanup(shutil.rmtree, snap, True)

            # Pinned build (without --any-sdk) uses the pinned SDK's tiers.json -> ExitProcess is tier 0 -> PASS.
            pinned_res = self._run_app_build(app_dir, Path(tmp, "out_pinned"), any_sdk=False, sdk_root=sdk_copy)
            self.assertEqual(pinned_res.returncode, 0, pinned_res.stderr + pinned_res.stdout)

            # --any-sdk uses the mutated launcher checkout's tiers.json -> ExitProcess is tier 1 -> FAIL (above declared 0).
            any_res = self._run_app_build(app_dir, Path(tmp, "out_any"), any_sdk=True, sdk_root=sdk_copy)
            self.assertNotEqual(any_res.returncode, 0)
            self.assertIn("measured tier 1 is above declared tier 0", any_res.stderr)


BUILT = Path(os.environ.get("IMPOSSIBLE_BUILD") or ROOT / "build" / ("windows" if os.name == "nt" else "linux"))
FIXTURE = BUILT / "test" / "test-input-time.exe"
RUNS_WINDOWS = os.name == "nt" or private_desktop._is_wsl()
LIMITS = {**app_json.SHARED_LIMITS, "file_kb": 512, "private_kb": 8192}
WINDOW = b"MZ" + bytes(58) + b"\x40\0\0\0" + bytes(92) + b"\2\0" + b"\0CreateWindowExW\0"  # a PE header with a window subsystem


class SourceCheck(unittest.TestCase):
    """No Windows header outside the Windows layer of the SDK, in the SDK, in a program and in what it takes from others."""

    def test_the_headers_are_found_where_the_toolchain_of_each_system_has_them(self):
        for where in ("x86_64-w64-mingw32/include", "include"):  # the one for Linux, and the one for Windows
            with self.subTest(where), tempfile.TemporaryDirectory() as folder:
                for name in ("windows.h", "ddk/wdm.h", "stdio.h", "c++/v1/vector"):
                    (Path(folder) / where / name).parent.mkdir(parents=True, exist_ok=True)
                    (Path(folder) / where / name).touch()
                self.assertEqual(source_check.windows_headers(Path(folder)), {"windows.h", "ddk/wdm.h"})
        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(SystemExit, "no Windows headers in"):
            source_check.windows_headers(Path(folder))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def tree(self, files):
        for name, text in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode())

    def run_on(self, *folders):
        done = private_desktop.run([sys.executable, "-B", str(ROOT / "tools/source_check.py"), *(str(self.root / f) for f in folders)],
                              capture_output=True, text=True, timeout=300)
        return done.returncode, done.stdout.replace(self.root.as_posix() + "/", ""), done.stderr

    def test_forty_headers_are_judged(self):
        headers = source_check.windows_headers()
        windows = """windows.h winsock2.h ws2tcpip.h d3d11.h d3d12.h dxgi.h dxgi1_2.h unknwn.h objbase.h shlobj.h commctrl.h winuser.h wingdi.h winnt.h
            windowsx.h mmsystem.h oleauto.h uiautomation.h psdk_inc/_socket_types.h gdiplus/gdiplus.h"""
        portable = """stdint.h stddef.h stdbool.h stdio.h stdlib.h string.h math.h time.h errno.h limits.h stdatomic.h threads.h uchar.h
            complex.h tgmath.h fenv.h pthread.h unistd.h sys/types.h stdckdint.h"""
        self.assertEqual((len(windows.split()), len(portable.split())), (20, 20))
        self.assertEqual([name for name in windows.split() if name not in headers], [])
        self.assertEqual([name for name in portable.split() if name in headers], [])

    def test_a_header_without_an_ending_is_code_and_another_file_without_one_is_not(self):
        self.tree({"include/__config_site": "#pragma once\n#include <windows.h>\n", "include/vector": " # include_next <vector>\n%:  include <objbase.h>\n",
                   "include/masked": "/* a word */ #/**/include \\\n <windows.h>\n",
                   "LICENSE": "Copyright. #include <windows.h> is a line of C.\n", "Makefile": "# include the rules\nall:\n", "one.c": "int one;\n"})
        code, said, _ = self.run_on(".")
        self.assertEqual(code, 1)
        self.assertEqual([line.split(" is a header")[0] for line in said.splitlines() if "is a header of Windows" in line],
                         ["include/__config_site:2: <windows.h>", "include/masked:1: <windows.h>", "include/vector:2: <objbase.h>"], said)
        self.assertNotIn("LICENSE", said)
        self.assertNotIn("Makefile", said)

    def test_each_way_to_name_a_windows_header_is_found_with_its_line(self):
        self.tree({"src/type.c": "#include <stdint.h>\n#include <windows.h>\nHANDLE kept;\n",
                   "src/ways.cpp": '#include <Windows.h>\n#  include\\\n <d3d11.h>\n#include "shlobj.h"\nimport <objbase.h>;\nexport import <winsock2.h>;\n'
                                   "#if 0\n#include <dxgi.h>\n#endif\n#include <./unknwn.h>\n#include HEADER\n",
                   "vendor/lib/deep.inl": "#ifdef _WIN32\n#include <winuser.h>\n#endif\n", "src/none.txt": "#include <windows.h>\n"})
        code, said, _ = self.run_on("src", "vendor")
        self.assertEqual(code, 1)
        self.assertEqual(re.findall(r"^(\S+:\d+): (?:<(.+?)> is a header of Windows|'HEADER' is worked out)", said, re.M),
                         [("src/type.c:2", "windows.h"), ("src/ways.cpp:1", "Windows.h"), ("src/ways.cpp:2", "d3d11.h"), ("src/ways.cpp:4", "shlobj.h"),
                          ("src/ways.cpp:5", "objbase.h"), ("src/ways.cpp:6", "winsock2.h"), ("src/ways.cpp:8", "dxgi.h"), ("src/ways.cpp:10", "./unknwn.h"),
                          ("src/ways.cpp:11", ""), ("vendor/lib/deep.inl:2", "winuser.h")])
        self.assertIn("3 files, 10 faults", said)

    def test_what_only_looks_like_one_passes(self):
        self.tree({"src/a.c": '// #include <windows.h>\n/*\n#include <windows.h>\n*/\nconst char *t = "\\\n#include <windows.h>";\n#include "reason.h"\n#include "../data.x"\n',
                   "src/reason.h": "#include <stdint.h>\n", "data.x": "1\n", "readme.txt": "#include <windows.h>\n"})
        self.assertEqual(self.run_on(".")[0], 0, self.run_on("."))
        self.tree({"data.x": "#include <windows.h>\n"})  # read under any ending, once a file includes it
        self.assertIn("data.x:1", self.run_on(".")[1])

    def test_a_program_has_no_layer_of_its_own_and_an_empty_folder_is_no_pass(self):
        self.tree({"parts.json": '{"windows_layer": ["src/a.c"]}', "src/a.c": "#include <windows.h>\n", "empty/readme.txt": "", "bad/x.c": b"\xff\xfe"})
        self.assertEqual(self.run_on("src")[0], 1)
        self.assertEqual(self.run_on("empty")[0], 2)
        self.assertEqual(self.run_on("missing")[0], 2)
        self.assertIn("bad/x.c:1: cannot be read", self.run_on("bad")[1])

    def test_what_cannot_be_looked_into_is_a_fault(self):
        self.tree({"src/ok.c": "int a;\n", "src/cut.c": "int a;\n#include <windows.h\n", "away/b.c": "#include <windows.h>\n"})
        try:
            (self.root / "src/more").symlink_to(self.root / "away", target_is_directory=True)
        except OSError:
            self.assertEqual(os.name, "nt")  # a link needs a right there
        else:
            self.assertIn("src/more:1: is a link, which is not followed", self.run_on("src")[1])
        self.assertIn("src/cut.c:2: '<windows.h' is worked out by the compiler", self.run_on("src")[1])
        headers = source_check.windows_headers()
        with mock.patch.object(source_check, "other_headers", set), \
                mock.patch.object(source_check.os, "walk", lambda folder, onerror: onerror(PermissionError(13, "Permission denied", str(self.root / "shut"))) or iter(())):
            faults, count = source_check.check([self.root], read=[], headers=headers)
        self.assertEqual((count, faults), (0, [f"{(self.root / 'shut').as_posix()}:1: cannot be read: Permission denied"]))

    def test_the_build_of_a_program_reads_what_its_compiler_read(self):
        self.tree({
            "app/app.json": json.dumps({"name": "Peek", "label": "Peek", "version": "0.0.0", "tier": 0, "opens": [], "needs": []}),
            "app/CMakeLists.txt": 'cmake_minimum_required(VERSION 4.0)\nproject(Peek LANGUAGES C)\ninclude("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                                  "impossible_add_program(Peek CONSOLE TIER 0 SOURCES src/main.c)\ntarget_include_directories(Peek PRIVATE ../vendor/include)\n"
                                  "impossible_add_program(PeekTest CONSOLE NOT_SHIPPED TIER 0 SOURCES src/test.c)\n",
            "app/src/main.c": '#include <impossible/base.h>\n#include <kind.h>\nint im_main(void) {\n    static const unsigned char data[] = {\n#embed "data.bin"\n    };\n    return data[0] + (int)sizeof(kind) * 0;\n}\n',
            "app/src/data.bin": b"\0\1#include <windows.h>\n", "app/src/test.c": "#include <impossible/base.h>\n#include <windows.h>\nint im_main(void) { return 0; }\n",
            "vendor/include/kind.h": "typedef void *kind;\n"})

        def build():
            code, out, err = CxxProgramBuild._run_kill_tree([sys.executable, str(ROOT / "tools/app_build.py"), str(self.root / "app"), "--no-test", "--any-sdk", "--out", str(self.root / "out")], timeout=CxxProgramBuild.BUILD)
            return code, out + err
        code, said = build()
        self.assertEqual(code, 0, said[-3000:])  # the program for tests may name one, and data is no code
        self.tree({"vendor/include/kind.h": "#define WHICH <windows.h>\n#include WHICH\ntypedef HANDLE kind;\n"})
        code, said = build()
        self.assertNotEqual(code, 0)
        self.assertIn("vendor/include/kind.h:2: 'WHICH' is worked out by the compiler", said)
        self.tree({"vendor/include/kind.h": "#include <windows.h>\ntypedef HANDLE kind;\n"})
        code, said = build()
        self.assertNotEqual(code, 0)
        self.assertIn("vendor/include/kind.h:1: <windows.h> is a header of Windows", said)
        self.tree({"vendor/include/kind.h": "#ifdef __APPLE__\n#include <apple.h>\n#endif\ntypedef void *kind;\n"})
        code, said = build()
        self.assertEqual(code, 0, said[-3000:])  # the compiler never read apple.h, so nothing came of it
        self.tree({"app/src/first": b"// a header that the command takes in\n#include <windows.h>\n", "app/src/main.c":
                   '#include <impossible/base.h>\n#if 0\n#embed "first"\n#endif\nint im_main(void) { return 0; }\n'})
        listed = self.root / "app/CMakeLists.txt"
        listed.write_text(listed.read_text(encoding="utf-8") + 'target_compile_options(Peek PRIVATE "-include${CMAKE_CURRENT_SOURCE_DIR}/src/first")\n', encoding="utf-8")
        code, said = build()
        self.assertNotEqual(code, 0)
        self.assertIn("app/src/first:2: <windows.h> is a header of Windows", said)
        listed.write_text(re.sub(r'"-include[^"]*"', '"SHELL:-include windows.h"', listed.read_text(encoding="utf-8")), encoding="utf-8")
        code, said = build()
        self.assertNotEqual(code, 0)
        self.assertIn("its command takes in <windows.h>, a header of Windows", said)  # no line of any file names it

    def test_only_a_file_that_is_named_is_the_layer_and_nobody_else_takes_it_in(self):
        self.tree({"layer.c": '#include "inner.h"\n', "inner.h": "#include <windows.h>\n"})
        layer = [self.root / "layer.c"]
        self.assertIn("inner.h:1: <windows.h> is a header", "\n".join(source_check.check([self.root], layer)[0]))
        layer.append(self.root / "inner.h")
        self.assertEqual(source_check.check([self.root], layer)[0], [])
        self.tree({"other.c": '#include "inner.h"\n'})
        self.assertIn("other.c:1: 'inner.h' belongs to the Windows layer", "\n".join(source_check.check([self.root], layer)[0]))
        self.tree({"other.c": "", "layer.c": b"int a;\n\n\xff\n"})  # the layer may name Windows, but it has to be readable
        self.assertIn("layer.c:3: cannot be read", "\n".join(source_check.check([self.root], layer)[0]))

    def test_a_name_that_leads_nowhere_or_out_of_the_folders_is_a_fault(self):
        self.tree({"src/a.cpp": '#include "missing.h"\n#include <kind/away.h>\n#include "../out.h"\n#include <C:/sdk/include/windows.h>\n#include "/usr/include/x.h"\n'
                                "import HEADER;\nimport\nimport <objbase.h\nimport std;\n#include <vector>\n#include <immintrin.h>\n#include <impossible/base.h>\n"
                                "import own;\nimport :part;\n#include <../include/windows.h>\n",
                   "src/own.cppm": "export module own;\n", "src/part.cppm": "module own:part;\n", "out.h": "", "unused/windows.h": "", "src/hidden.c": '#include "windows.h"\n'})
        _, said, _ = self.run_on("src")
        self.assertEqual(re.findall(r"^src/a.cpp:(\d+): ", said, re.M), ["1", "2", "3", "4", "5", "7", "8", "15", "6"])
        self.assertIn("src/a.cpp:3: '../out.h' leads out of the folders", said)
        self.assertIn("src/hidden.c:1: <windows.h> is a header", self.run_on("src", "unused")[1])  # a file of that name elsewhere proves nothing
        self.assertEqual(source_check.check([self.root / "src/hidden.c"], read=[self.root / "unused/windows.h"])[0], [])  # the compiler took that one
        self.tree({"src/a.cpp": "#include <sys/mman.h>\n"})
        faults = source_check.check([self.root / "src/a.cpp"], absent=["sys/mman.h"])[0]
        self.assertEqual(faults, [])

    def test_each_folder_has_code_and_no_file_is_a_link_or_endless(self):
        self.tree({"src/a.c": "int a;\n", "empty/readme.txt": "", "away.h": "int b;\n"})
        code, said, _ = self.run_on("src", "empty")
        self.assertEqual((code, "empty:1: has no C or C++ file" in said), (2, True))
        with mock.patch.object(source_check, "LONGEST", 3):
            self.assertIn("is longer than", source_check.check([self.root / "src"])[0][0])
        try:
            (self.root / "src/foreign.h").symlink_to(self.root / "away.h")
            (self.root / "linked").symlink_to(self.root / "empty", target_is_directory=True)
        except OSError:
            self.assertEqual(os.name, "nt")
        else:
            self.assertIn("src/foreign.h:1: is a link, which is not followed", self.run_on("src")[1])
            for given in ("src/foreign.h", "linked"):  # the name that was given may be one itself
                self.assertIn(f"{given}:1: is a link, which is not followed", self.run_on(given)[1])

    def test_no_folder_is_left_out_for_its_name(self):
        names = [".vendor/a.c", "build/b.c", "node_modules/c/c.h", "__pycache__/d.c"]
        self.tree({"src/ok.c": "int a;\n", **{f"src/{name}": "#include <windows.h>\n" for name in names}})
        code, said, _ = self.run_on("src")
        self.assertEqual((code, sorted(re.findall(r"^src/(\S+):1: <windows.h> is a header", said, re.M))), (1, sorted(names)))

    def test_the_name_of_a_module_may_be_a_macro(self):
        self.tree({"src/a.cpp": "import std;\nimport std.compat;\n"})
        self.assertEqual(self.run_on("src")[0], 0)
        for name in ("std", "compat"):
            self.tree({"src/kind.h": f"#define {name} <windows.h>\n"})
            self.assertIn("a macro may stand for a header here", self.run_on("src")[1])
        for ways in ("%:define std <windows.h>\nimport std;\n", "??=define std <windows.h>\nimport std;\n", "#def\\\nine std <windows.h>\nimport std;\n",
                     "/* */ # /* */ define std <windows.h>\nimport std;\n"):
            self.tree({"src/kind.h": "", "src/a.cpp": ways})
            with self.subTest(ways):  # C++23 has no trigraphs, and the option -trigraphs brings them back
                self.assertIn("a macro may stand for a header here", self.run_on("src")[1])
        self.tree({"src/a.cpp": "import std;\n"})
        faults = source_check.check([self.root / "src/a.cpp"], read=[], said={"code": {"a.cpp"}, "macros": {"std"}})[0]
        self.assertIn("a macro may stand for a header here", "".join(faults))  # the command may define it

    def test_a_trigraph_that_may_or_may_not_count_hides_nothing(self):
        for name in ("a.c", "a.cpp", "a.h"):
            self.tree({f"src{name[1:]}/{name}": "// what is this??/\n#include <windows.h>\n??=include <d3d11.h>\n"})
            with self.subTest(name):
                self.assertEqual(re.findall(r"a\.\w+:(\d): <", self.run_on(f"src{name[1:]}")[1]), ["2", "3"])

    def test_a_line_in_a_raw_string_is_no_directive(self):
        for name in ("a.cpp", "a.ixx", "a.hh"):
            self.tree({f"raw{name[1:]}/{name}": 'auto example = R"doc(\n#include HEADER\n#include <windows.h>\n)doc";\n'})
            with self.subTest(name):
                self.assertEqual(self.run_on(f"raw{name[1:]}")[0], 0)

    def test_a_header_of_windows_that_only_the_command_names_is_a_fault(self):
        clang = (bootstrap.home({one["name"]: one for one in bootstrap.components()}["llvm-mingw"])).resolve() / "x86_64-w64-mingw32/include/windows.h"
        self.tree({"a.c": "int a;\n", "own/windows.h": "int b;\n"})
        for name, read, faults in (("windows.h", [clang], 1), (clang.as_posix(), [clang], 1), ("windows.h", [], 0), ((self.root / "own/windows.h").as_posix(), [], 0), ("Windows.h", [clang], 1)):
            with self.subTest(name=name, read=bool(read)):
                said, _ = source_check.check([self.root / "a.c", self.root / "own/windows.h"], read=read, said={"code": {"a.c", "windows.h"}, "macros": set(), "forced": {("src/a.c", name)}})
                self.assertEqual(said, [f"src/a.c:1: its command takes in <{name}>, a header of Windows, and only the Windows layer of the SDK may name one"] * faults)

    def test_every_way_to_write_the_sign_of_a_directive_is_read(self):
        self.tree({"src/a.cpp": '%:include <windows.h>\n  %: include <d3d11.h>\n%:include HEADER\n'})
        self.assertEqual(re.findall(r"^src/a.cpp:(\d): ", self.run_on("src")[1], re.M), ["1", "2", "3"])

    def test_the_line_of_the_first_byte_that_is_wrong_is_named(self):
        for wrong in (b"//ok\n\0", b"//ok\r\n//\0\n\0", b"\xef\xbb\xbf//ok\n\xff", b"//ok\r\0", b"//ok\r//\xff\r\0", b"//ok\n//\0\n\xff", b"//ok\n//\xc3\0"):
            self.tree({"src/a.c": wrong})
            self.assertIn("src/a.c:2: cannot be read", self.run_on("src")[1])

    def test_only_what_an_embed_names_is_data(self):
        self.tree({"src/a.c": '#embed "picture"\n#include "kind"\n#include "both"\n#embed "both"\n', "src/picture": b"\0#include <windows.h>\n",
                   "src/kind": b"int a;\n\0#include <windows.h>\n", "src/both": b"\0", "src/forced": b"\0", "src/text": "#include <windows.h>\n"})
        files = [self.root / "src" / name for name in ("a.c", "picture", "kind", "both", "forced", "text")]
        said = "\n".join(source_check.check(files, read=[ROOT / "x/include/windows.h"])[0]).replace(self.root.as_posix() + "/src/", "")
        self.assertEqual(re.findall(r"^(\w+(?:\.c)?:\d+): ", said, re.M), ["kind:2", "both:1", "forced:1", "text:1"])
        self.tree({"src/a.c": '#if 0\n#embed "forced"\n#endif\n#embed "picture"\n'})  # an #embed proves nothing for a file that a command takes in
        said = "\n".join(source_check.check([self.root / "src" / name for name in ("a.c", "picture", "forced")], read=[], said={"code": {"forced"}, "macros": ()})[0])
        self.assertEqual(re.findall(r"src/(\w+):1: ", said), ["forced"])

    def test_a_file_without_an_ending_that_is_endless_or_too_long_stops_nothing(self):
        self.tree({"src/a.c": "int a;\n"})
        with (self.root / "src/data").open("wb") as data:
            data.truncate(source_check.LONGEST + 1)
        if hasattr(os, "mkfifo"):
            os.mkfifo(self.root / "src/pipe")
        code, said, _ = self.run_on("src")
        self.assertEqual(code, 0, said)

    def test_what_a_command_takes_in_and_defines_is_asked_of_the_compiler(self):
        part = {one["name"]: one for one in bootstrap.components()}["llvm-mingw"]
        clang = (bootstrap.home(part) / "bin/x86_64-w64-mingw32-clang").as_posix()
        self.tree({"a.cpp": "", "first": "", "options": "-includefirst -Dstd=1"})
        for options, taken in (("-includefirst", True), ("-include first", True), ("-Xclang -includefirst", True), ("-Xclang -include -Xclang first", True),
                               ("--include=first", True), ("-imacros first", True), ('"-Wp,-Dstd=<windows.h>"', False), ("-D std=1", False), ("-Xclang -Dstd", False),
                               ("-Xpreprocessor -Dstd", False), ("--define-macro=std=2", False), ('-D "std(x)=x"', False), ("@options", None)):
            with self.subTest(options):
                code, macros, forced = source_check.understood({"command": f"python link_check.py compile -- {clang} {options} -o a.obj -c a.cpp", "file": "a.cpp", "output": "a.obj"}, self.root)
                self.assertEqual((code, "std" in macros), ({"a.cpp"} if taken is False else {"a.cpp", "first"}, not taken))
                self.assertEqual(forced, set() if taken is False else {("a.cpp", "first")})
        ran = self.root / "ran"
        for program in (f'"{Path(sys.executable).as_posix()}" -c "open({ran.as_posix()!r}, chr(119))"', "clang", "./clang"):
            with self.subTest(program), self.assertRaisesRegex(SystemExit, "a.obj is not compiled by the pinned compiler"):
                source_check.understood({"command": f"{program} -c a.cpp", "file": "a.cpp", "output": "a.obj"}, self.root)
        self.assertFalse(ran.exists())
        with self.assertRaisesRegex(SystemExit, "what the compiler makes of its options is not known for a.obj"):
            source_check.understood({"command": f"{clang} --no-such-option -c a.cpp", "file": "a.cpp", "output": "a.obj"}, self.root)

    def test_a_file_that_calls_itself_a_compiled_module_is_read_like_any_other(self):
        """The compiler does not say that it read a compiled module, so one that it names was taken in as text."""
        self.tree({"vendor.pcm": b"CPCH\n#include <windows.h>\n\0", "a.cpp": ""})
        answers = {"inputs": "a.obj\0", "compdb-targets": json.dumps([{"command": "clang", "file": "a.cpp", "output": "a.obj"}]),
                   "deps": "a.obj: #deps 2, deps mtime 1 (VALID)\n    a.cpp\n    vendor.pcm\n"}

        def ninja(command, **_):
            return subprocess.CompletedProcess(command, 0, stdout=answers[command[4]], stderr="")
        with mock.patch.object(source_check.subprocess, "run", side_effect=ninja), mock.patch.object(source_check, "understood", return_value=({"a.cpp"}, set(), set())):
            files, _, said = source_check.compiled(self.root, ["app"])
        faults, _ = source_check.check(files, read=[], said=said)
        self.assertEqual([Path(fault.split(": ")[0]).name for fault in faults], ["vendor.pcm:3"])

    def test_a_toolchain_that_cannot_be_read_whole_gives_no_list(self):
        def shut(folder, onerror):
            onerror(PermissionError(13, "Permission denied", str(folder)))
        with mock.patch.object(source_check.os, "walk", shut), self.assertRaisesRegex(SystemExit, "cannot be read: Permission denied"):
            source_check.windows_headers()

    def test_the_sdk_itself_holds_it_and_its_build_asks(self):
        code, said, _ = self.run_on()
        self.assertEqual(code, 0, said)
        layer = [ROOT / path for path in json.loads((ROOT / "parts.json").read_text(encoding="utf-8"))["windows_layer"]]
        self.assertGreater(len(source_check.check([ROOT / "src"], layer[1:])[0]), 0)  # and it does read the layer
        self.assertIn('ROOT / "tools/source_check.py"', (ROOT / "tools/build.py").read_text(encoding="utf-8"))


class ProgramLimits(unittest.TestCase):
    """D01 T01 s25: the build of a program stops when it is above a limit of its app.json."""
    alone = "it measures the time of real programs"

    def hold(self, limits, *arguments, data=WINDOW):
        import program_limits
        real = program_limits.hold
        with mock.patch("program_limits.hold", side_effect=lambda exe, limits: real(exe, limits, arguments)):
            with tempfile.TemporaryDirectory() as out:
                app_build.hold_limits([({"name": "Demo", **({"limits": limits} if limits else {})}, FIXTURE, data)], out)

    def test_a_window_without_limits_is_refused_by_name_and_a_console_needs_none(self):
        with self.assertRaisesRegex(SystemExit, "Demo: app.json: limits: missing hover_ms.*file_kb.*--suggest"):
            self.hold(None)
        with self.assertRaisesRegex(SystemExit, "missing key_ms\\."):
            self.hold({name: value for name, value in LIMITS.items() if name != "key_ms"})
        self.assertIsNone(self.hold(None, data=WINDOW.replace(b"\2\0", b"\3\0")))
        self.assertIsNone(self.hold(None, data=WINDOW.replace(b"CreateWindowExW", b"MessageBoxW")))
        with self.assertRaisesRegex(SystemExit, "missing hover_ms"):  # the number before the name of an import may be anything
            self.hold(None, data=WINDOW.replace(b"\0CreateWindowExW", b"\1CreateWindowExW"))

    def test_a_program_that_says_no_window_is_started_whatever_its_file_looks_like(self):
        for data in (WINDOW, WINDOW.replace(b"CreateWindowExW", b"MessageBoxW")):
            with mock.patch("program_limits.measure", return_value={"file_kb": 100, "opened": False, "ended": 3}), \
                    mock.patch("program_limits.on_windows", side_effect=lambda package, _: contextlib.nullcontext(package)), \
                    mock.patch("private_desktop._is_wsl", return_value=True), tempfile.TemporaryDirectory() as out, \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(SystemExit, "Demo: a plain start opens no window and ends with 3"):
                app_build.hold_limits([({"name": "Demo", "limits": {"no_window": "Windows starts it", "file_kb": 110}}, Path("Demo.exe"), data)], out)

    def test_a_window_without_limits_beside_others_is_refused_unless_it_is_marked_as_not_shipped(self):
        with tempfile.TemporaryDirectory() as out:
            app_build.hold_limits([], out)
            Path(out, "bin").mkdir()
            Path(out, "bin/Aid.exe").write_bytes(WINDOW)
            with self.assertRaisesRegex(SystemExit, "Aid.exe: a program with a window needs its limits in app.json, or NOT_SHIPPED"):
                app_build.hold_limits([], out)
            declared = [({"name": "cli"}, Path(out, "cli.exe"), b"")]
            with self.assertRaisesRegex(SystemExit, "Aid.exe: .* or NOT_SHIPPED"):
                app_build.hold_limits(declared, out)
            Path(out, ".im-parts").mkdir()
            Path(out, ".im-parts/not-shipped.txt").write_text("Other.exe\nAid.exe\n", encoding="utf-8")
            app_build.hold_limits(declared, out)

    def test_in_a_package_each_window_has_its_own_limits_and_the_configured_number_is_the_one_that_counts(self):
        package = [({"name": name, **({"limits": limits} if limits else {})}, Path(f"{name}.exe"), data) for name, limits, data in (
            ("First", LIMITS, WINDOW), ("Second", {**LIMITS, "file_kb": 90}, WINDOW), ("cli", None, b""))]
        numbers = {name: 0 for name in LIMITS} | {"file_kb": 100}
        package[0][0]["entry"] = "Named.exe"  # the build may write it under another name, and another program starts it by this one
        there = {"Named.exe": Path("there/Named.exe"), "Second.exe": Path("there/Second.exe"), "cli.exe": Path("there/cli.exe")}
        ways = mock.Mock(side_effect=lambda *_: contextlib.nullcontext(there))
        with mock.patch("program_limits.measure", return_value=numbers) as measure, mock.patch("program_limits.on_windows", ways), \
                mock.patch("private_desktop._is_wsl", return_value=True), \
                tempfile.TemporaryDirectory() as out, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stop:
                app_build.hold_limits(package, out, Path("repository"))
            self.assertEqual(str(stop.exception), "error: Second: size of the program file: 100 KB, the limit is 90 KB")
            ways.assert_called_once_with({"Named.exe": Path("First.exe"), "Second.exe": Path("Second.exe"), "cli.exe": Path("cli.exe")}, Path("repository"))
            self.assertEqual([call.args[0] for call in measure.call_args_list], [there["Named.exe"], there["Second.exe"]])
            package[1][0]["limits"]["file_kb"] = 110
            app_build.hold_limits(package, out)

    def test_a_package_that_cannot_be_copied_is_not_measured_and_stops_the_build(self):
        import program_limits
        with mock.patch("program_limits.on_windows", side_effect=program_limits.NotMeasured("no copy: the disk is full")), \
                mock.patch("private_desktop._is_wsl", return_value=True), tempfile.TemporaryDirectory() as out, \
                self.assertRaisesRegex(SystemExit, "error: not measured: no copy: the disk is full"):
            app_build.hold_limits([({"name": "Demo", "limits": LIMITS}, Path("Demo.exe"), WINDOW)], out)

    @unittest.skipUnless(FIXTURE.exists(), "needs the built fixture")
    def test_a_real_window_program_is_known_by_its_file(self):
        self.assertTrue(app_build.opens_window(FIXTURE.read_bytes()))
        self.assertFalse(app_build.opens_window(FIXTURE.with_name("bench.exe").read_bytes()))

    def test_the_line_of_a_build_says_the_slowest_time_and_what_was_never_answered(self):
        import program_limits
        numbers = {name: 0 for name in LIMITS} | {"file_kb": 1, "hover_answers": 0, "press_ms": 2.5, "press_answers": 40, "press_slowest_ms": 200}
        with mock.patch("program_limits.hold", return_value=([], numbers)), mock.patch("private_desktop._is_wsl", return_value=True), \
                mock.patch("program_limits.on_windows", side_effect=lambda package, _: contextlib.nullcontext(package)), \
                tempfile.TemporaryDirectory() as out, contextlib.redirect_stdout(io.StringIO()) as said:
            app_build.hold_limits([({"name": "Demo", "limits": LIMITS}, Path("Demo.exe"), WINDOW)], out)
        self.assertIn("hover_ms: never answered with a picture, press_ms 2.5 (slowest 200)", said.getvalue())
        self.assertEqual(program_limits.said({"key_ms": 2, "key_answers": 3, "key_slowest_ms": 4}, "key_ms"), "key_ms 2 (slowest 4, of 3)")
        self.assertEqual(program_limits.said({"idle_ms": 3}, "idle_ms"), "idle_ms 3")

    @unittest.skipUnless(FIXTURE.exists() and RUNS_WINDOWS, "needs the built samples and Windows")
    def test_every_window_sample_of_the_sdk_holds_its_limits(self):
        held = {entry["entry"]: {**app_json.SHARED_LIMITS, **{name: app_json.limit_number(value) for name, value in entry["limits"].items()}}
                for entry in json.loads((ROOT / "tests/program-limits.json").read_text(encoding="utf-8"))}
        built = {path.name for path in BUILT.glob("*.exe") if app_build.opens_window(path.read_bytes())} - {"reopen.exe"}  # a fixture that closes itself
        self.assertEqual(built, set(held), "each window sample has its limits in tests/program-limits.json, and only those")
        app_build.hold_limits([({"name": name, "limits": limits}, BUILT / name, (BUILT / name).read_bytes()) for name, limits in held.items()],
                              BUILT / "test/none")

    @unittest.skipUnless(FIXTURE.exists() and RUNS_WINDOWS, "needs the built fixture and Windows")
    def test_each_planted_fault_stops_the_build_with_its_number_and_its_limit(self):
        self.assertIsNone(self.hold(LIMITS))
        for arguments, said in ((("--wait", "60"), "from a hover to the picture: [0-9.]+ ms, the limit is 50 ms"),
                                (("--start-wait", "600"), "first picture: [0-9.]+ ms, the limit is 500 ms"),
                                (("--timer",), "10 idle seconds: [0-9.]+ ms, the limit is 10 ms"),
                                (("--lose-memory",), "memory kept .*: [0-9]+ KB, the limit is 256 KB"),
                                (("--lose-handle",), "handles kept .*: [0-9]+, the limit is 4"),
                                (("--lose-bitmap",), "drawing objects kept .*: [0-9]+, the limit is 0"),
                                (("--hang", "10"), "Demo: not measured: ")):
            with self.subTest(arguments), self.assertRaisesRegex(SystemExit, said):
                self.hold(LIMITS, *arguments)
        with self.assertRaisesRegex(SystemExit, "size of the program file: [0-9]+ KB, the limit is 10 KB"):
            self.hold({**LIMITS, "file_kb": 10})
        with self.assertRaisesRegex(SystemExit, "private memory after the first picture: [0-9]+ KB, the limit is 10 KB"):
            self.hold({**LIMITS, "private_kb": 10})  # more memory at the start, and none lost after it


class EffectiveTier(unittest.TestCase):
    """D09 T02 §13: one effective_tier(imports, parts) calculation shared by check_imports.py and app_build.py."""

    _TIER0_SRC = "#include <impossible/base.h>\nint im_main(void) { return 0; }\n"
    _TIER1_SRC = AppBuildTierMeasurement._TIER1_SRC
    _GPU_SRC = (
        "#include <impossible/base.h>\n"
        "#include <impossible/gpu.h>\n"
        "int im_main(void) {\n"
        "    im_gpu *g = 0;\n"
        "    im_gpu_status st = im_gpu_open(&g);\n"
        "    if (g) im_gpu_close(g);\n"
        "    return st == IM_GPU_OK ? 0 : 0;\n"
        "}\n"
    )

    def _run_app_build(self, app_dir, out_dir, *, any_sdk=True, sdk_root=ROOT):
        cmd = [sys.executable, str(sdk_root / "tools/app_build.py"), str(app_dir), "--no-test", "--out", str(out_dir)]
        if any_sdk:
            cmd.append("--any-sdk")
        rc, out_s, err_s = CxxProgramBuild._run_kill_tree(cmd, timeout=CxxProgramBuild.BUILD)
        return subprocess.CompletedProcess(cmd, rc, out_s, err_s)

    def test_effective_tier_20_case_table_and_errors(self):
        import tiers as tiers_mod

        with tempfile.TemporaryDirectory() as tmp:
            custom_parts = Path(tmp, "parts.json")
            custom_parts.write_text(
                json.dumps({
                    "windows_layer": [],
                    "parts": [
                        {"name": "p0", "folder": "parts/p0", "depends": ["base"], "tier": 0, "sources": []},
                        {"name": "p1", "folder": "parts/p1", "depends": ["base"], "tier": 1, "sources": []},
                        {"name": "p2", "folder": "parts/p2", "depends": ["p1"], "tier": 2, "sources": []},
                        {"name": "p4", "folder": "parts/p4", "depends": ["base"], "tier": 4, "sources": []},
                        {"name": "gpu", "folder": "parts/gpu", "depends": ["base"], "tier": 6, "sources": []},
                        {"name": "wrap_gpu", "folder": "parts/wrap_gpu", "depends": ["gpu"], "sources": []},
                        {"name": "plain", "folder": "parts/plain", "depends": ["base"], "sources": []},
                    ],
                }),
                encoding="utf-8",
            )
            t0 = [("kernel32.dll", "ExitProcess")]
            t0_dup = [("kernel32.dll", "LoadLibraryW"), ("kernel32.dll", "GetProcAddress")]
            t1 = [("kernel32.dll", "ExitProcess"), ("user32.dll", "CreateWindowExW")]
            t2 = [("kernel32.dll", "ExitProcess"), ("user32.dll", "CloseClipboard")]
            t3 = [("kernel32.dll", "ExitProcess"), ("winmm.dll", "waveInAddBuffer")]
            t4 = [("kernel32.dll", "ExitProcess"), ("ws2_32.dll", "WSACleanup")]

            # 20 cases: imports lower, equal, and higher than parts' tiers, plus duplicates and transitive deps.
            cases = [
                ("empty-no-parts", [], (), 0),
                ("t0-no-parts", t0, (), 0),
                ("t0-dup-no-parts", t0_dup, (), 0),
                ("t0-dup-with-gpu", t0_dup, ("gpu",), 6),
                ("t0-lower-than-p1", t0, ("p1",), 1),
                ("t0-lower-than-p2", t0, ("p2",), 2),
                ("t0-lower-than-gpu", t0, ("gpu",), 6),
                ("t0-transitive-gpu", t0, ("wrap_gpu",), 6),
                ("t0-equal-p0", t0, ("p0",), 0),
                ("t1-equal-p1", t1, ("p1",), 1),
                ("t2-equal-p2", t2, ("p2",), 2),
                ("t4-equal-p4", t4, ("p4",), 4),
                ("t1-higher-than-p0", t1, ("p0",), 1),
                ("t1-higher-than-plain", t1, ("plain",), 1),
                ("t2-higher-than-p1", t2, ("p1",), 2),
                ("t3-higher-than-p2", t3, ("p2",), 3),
                ("t4-higher-than-p2", t4, ("p2",), 4),
                ("t4-lower-than-gpu", t4, ("gpu",), 6),
                ("int-0-lower-than-gpu", 0, ("gpu",), 6),
                ("int-6-equal-gpu", 6, ("gpu",), 6),
            ]
            self.assertEqual(len(cases), 20)
            for label, imports, parts, expected in cases:
                with self.subTest(case=label):
                    got = tiers_mod.effective_tier(imports, parts, parts_path=custom_parts)
                    self.assertEqual(got, expected, f"{label}: got {got}, want {expected}")

            # Resolved-only GPU entry point must NEVER pass as a static import.
            with self.assertRaises(tiers_mod.UnknownImportsError):
                tiers_mod.effective_tier([("d3d11.dll", "D3D11CreateDevice")], ("gpu",), parts_path=custom_parts)

            # Unknown part and boolean import tier must fail closed with TiersError.
            with self.assertRaises(tiers_mod.TiersError):
                tiers_mod.effective_tier(t0, ("no-such-part",), parts_path=custom_parts)
            with self.assertRaises(tiers_mod.TiersError):
                tiers_mod.effective_tier(True, (), parts_path=custom_parts)

            # Explicit "tier": null in parts.json must fail closed in tiers.load_parts.
            null_parts = Path(tmp, "null-parts.json")
            null_parts.write_text(
                json.dumps({"parts": [{"name": "gpu", "depends": [], "tier": None}]}),
                encoding="utf-8",
            )
            with self.assertRaises(tiers_mod.TiersError):
                tiers_mod.load_parts(null_parts)

            # Malformed string 'sources' in parts.json must fail closed in link_check._sdk_parts_from_staged.
            import link_check
            bad_sdk = Path(tmp, "bad_sdk")
            bad_sdk.mkdir()
            (bad_sdk / "parts.json").write_text(
                json.dumps({"parts": [{"name": "png", "sources": "parts/png/png.c"}]}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(link_check.LinkCheckError, "'sources' must be a list of strings"):
                link_check._sdk_parts_from_staged(
                    [(None, "png.c.obj", {"source_origin": "sdk", "source_rel": "parts/png/png.c"})],
                    bad_sdk,
                )

            # Legacy # im-parts-v1 record without # verified: metadata line must fail closed.
            legacy_parts = Path(tmp, "legacy-targets.txt")
            legacy_parts.write_text("# im-parts-v1\nFilePathGpu=\n# end\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing # verified: metadata line"):
                check_imports.read_target_parts_info(legacy_parts, "FilePathGpu")

    def test_effective_tier_end_to_end_reused_build_dir(self):
        import shutil
        import tiers as tiers_mod

        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp, "EffApp")
            sub_dir = app_dir / "child"
            sub_dir.mkdir(parents=True)
            (app_dir / "gpu.c").write_text(self._GPU_SRC, encoding="utf-8", newline="\n")
            (app_dir / "cpu.c").write_text(self._TIER0_SRC, encoding="utf-8", newline="\n")
            (app_dir / "win.c").write_text(self._TIER1_SRC, encoding="utf-8", newline="\n")
            (app_dir / "helper.c").write_text("int helper_fn(void) { return 0; }\n", encoding="utf-8", newline="\n")
            (app_dir / "plain.c").write_text("#include <impossible/base.h>\nint im_main(void) { return 0; }\n", encoding="utf-8", newline="\n")
            (sub_dir / "child.c").write_text(self._TIER0_SRC, encoding="utf-8", newline="\n")
            (sub_dir / "CMakeLists.txt").write_text(
                "impossible_add_program(ChildGpu CONSOLE TIER 6 SOURCES child.c)\n",
                encoding="utf-8", newline="\n",
            )
            out = Path(tmp, "out")

            # 1) GPU target with CMake TIER 5 fails at build time in check_imports.py naming gpu and tier 6.
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(EffApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(GpuApp CONSOLE GPU TIER 5 SOURCES gpu.c)\n",
                encoding="utf-8", newline="\n",
            )
            (app_dir / "app.json").write_text(
                json.dumps({"name": "GpuApp", "label": "GPU App", "version": "0.1.0", "tier": 5, "opens": [], "needs": []}),
                encoding="utf-8", newline="\n",
            )
            t5_fail = self._run_app_build(app_dir, out)
            self.assertNotEqual(t5_fail.returncode, 0)
            combined_t5 = t5_fail.stderr + t5_fail.stdout
            self.assertIn("part 'gpu' requires tier 6, which is above tier 5", combined_t5)

            # 2) Direct link AND file-path ($<TARGET_FILE:ImpossibleGpu>) link without GPU keyword at TIER 5 both fail in check_imports.py.
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(EffApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(GpuApp CONSOLE TIER 5 SOURCES gpu.c)\n"
                "target_link_libraries(GpuApp PRIVATE ImpossibleGpu)\n",
                encoding="utf-8", newline="\n",
            )
            direct_t5_fail = self._run_app_build(app_dir, out)
            self.assertNotEqual(direct_t5_fail.returncode, 0)
            self.assertIn("part 'gpu' requires tier 6, which is above tier 5", direct_t5_fail.stderr + direct_t5_fail.stdout)

            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(EffApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(GpuApp CONSOLE TIER 5 SOURCES gpu.c)\n"
                "add_dependencies(GpuApp ImpossibleGpu)\n"
                "target_link_libraries(GpuApp PRIVATE $<TARGET_FILE:ImpossibleGpu>)\n",
                encoding="utf-8", newline="\n",
            )
            filepath_t5_fail = self._run_app_build(app_dir, out)
            self.assertNotEqual(filepath_t5_fail.returncode, 0)
            self.assertIn("part 'gpu' requires tier 6, which is above tier 5", filepath_t5_fail.stderr + filepath_t5_fail.stdout)

            # 3) Multi-target build in the SAME out dir:
            #    - GpuApp (GPU keyword, tier 6)
            #    - CpuApp (CPU only, tier 0)
            #    - WinApp (Tier 1 window imports, tier 1)
            #    - DirectGpu (direct target_link_libraries without GPU keyword, tier 6)
            #    - TransGpu (transitive via HelperLib -> $<$<CONFIG:Release>:ImpossibleGpu>, tier 6)
            #    - ChildGpu (created in child/ subdir, parent adds ImpossibleGpu, tier 6)
            #    - DebugOnlyGpu ($<$<CONFIG:Debug>:ImpossibleGpu> inactive in Release -> tier 0)
            #    - PlainOrder (plain add_executable with order-only add_dependencies on ImpossibleGpu -> tier 0)
            #    - PlainGpu (plain add_executable with real target_link_libraries ImpossibleGpu -> tier 6)
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(EffApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "add_library(HelperLib STATIC helper.c)\n"
                'target_link_libraries(HelperLib PRIVATE "$<$<CONFIG:Release>:ImpossibleGpu>")\n'
                "impossible_add_program(GpuApp CONSOLE GPU TIER 6 SOURCES gpu.c)\n"
                "impossible_add_program(CpuApp CONSOLE TIER 0 SOURCES cpu.c)\n"
                "impossible_add_program(WinApp WINDOW TIER 1 SOURCES win.c)\n"
                "impossible_add_program(DirectGpu CONSOLE TIER 6 SOURCES gpu.c)\n"
                "target_link_libraries(DirectGpu PRIVATE ImpossibleGpu)\n"
                "impossible_add_program(FilePathGpu CONSOLE TIER 6 SOURCES gpu.c)\n"
                "add_dependencies(FilePathGpu ImpossibleGpu)\n"
                "target_link_libraries(FilePathGpu PRIVATE $<TARGET_FILE:ImpossibleGpu>)\n"
                "impossible_add_program(TransGpu CONSOLE TIER 6 SOURCES cpu.c)\n"
                "target_link_libraries(TransGpu PRIVATE HelperLib)\n"
                "add_subdirectory(child)\n"
                "target_link_libraries(ChildGpu PRIVATE ImpossibleGpu)\n"
                "impossible_add_program(DebugOnlyGpu CONSOLE TIER 0 SOURCES cpu.c)\n"
                'target_link_libraries(DebugOnlyGpu PRIVATE "$<$<CONFIG:Debug>:ImpossibleGpu>")\n'
                "add_executable(PlainOrder plain.c)\n"
                "target_link_libraries(PlainOrder PRIVATE ImpossibleSDK)\n"
                "target_link_options(PlainOrder PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)\n"
                "add_dependencies(PlainOrder ImpossibleGpu)\n"
                "add_executable(PlainGpu plain.c)\n"
                "target_link_libraries(PlainGpu PRIVATE ImpossibleGpu)\n"
                "target_link_options(PlainGpu PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)\n",
                encoding="utf-8", newline="\n",
            )
            full_manifest = {
                "name": "EffApp",
                "label": "Effective Tier App",
                "version": "0.1.0",
                "opens": [],
                "needs": [],
                "programs": [
                    {"name": "GpuApp", "entry": "GpuApp.exe", "tier": 6},
                    {"name": "CpuApp", "entry": "CpuApp.exe", "tier": 0},
                    {"name": "WinApp", "entry": "WinApp.exe", "tier": 1},
                    {"name": "DirectGpu", "entry": "DirectGpu.exe", "tier": 6},
                    {"name": "FilePathGpu", "entry": "FilePathGpu.exe", "tier": 6},
                    {"name": "TransGpu", "entry": "TransGpu.exe", "tier": 6},
                    {"name": "ChildGpu", "entry": "ChildGpu.exe", "tier": 6},
                    {"name": "DebugOnlyGpu", "entry": "DebugOnlyGpu.exe", "tier": 0},
                    {"name": "PlainOrder", "entry": "PlainOrder.exe", "tier": 0},
                    {"name": "PlainGpu", "entry": "PlainGpu.exe", "tier": 6},
                ],
            }
            (app_dir / "app.json").write_text(json.dumps(full_manifest), encoding="utf-8", newline="\n")
            ok_all = self._run_app_build(app_dir, out)
            self.assertEqual(ok_all.returncode, 0, ok_all.stderr + ok_all.stdout)

            # Packaging tier-5 mismatch on GpuApp names measured tier 6 and gpu, from the command and from the function alike.
            bad_m = json.loads(json.dumps(full_manifest))
            bad_m["programs"][0]["tier"] = 5
            (app_dir / "app.json").write_text(json.dumps(bad_m), encoding="utf-8", newline="\n")
            too_low = self._run_app_build(app_dir, out)
            self.assertNotEqual(too_low.returncode, 0)
            self.assertRegex(too_low.stderr + too_low.stdout, r"GpuApp: GpuApp\.exe: measured tier 6 is above declared tier 5 \(.*part 'gpu' requires tier 6, which is above tier 5.*write \"tier\": 6 for it in app\.json")
            with self.assertRaises(SystemExit) as ctx:
                app_build.verify_app_manifest(app_dir, out, sdk=ROOT)
            self.assertIn("GpuApp: GpuApp.exe: measured tier 6 is above declared tier 5", str(ctx.exception))
            self.assertIn("part 'gpu' requires tier 6, which is above tier 5", str(ctx.exception))
            (app_dir / "app.json").write_text(json.dumps(full_manifest), encoding="utf-8", newline="\n")

            # Same PE bytes: 0 with no parts, 6 with gpu (and single tiers.load call!).
            gpu_bytes = (out / "GpuApp.exe").read_bytes()
            orig_load = tiers_mod.load
            calls = []

            def counted_load(path=tiers_mod.DEFAULT_PATH):
                calls.append(path)
                return orig_load(path)

            tiers_mod.load = counted_load
            try:
                self.assertEqual(check_imports.measure_tier(gpu_bytes, parts=()), (0, []))
                self.assertEqual(len(calls), 1)
                calls.clear()
                self.assertEqual(check_imports.measure_tier(gpu_bytes, parts=("gpu",)), (6, []))
                self.assertEqual(len(calls), 1)
                calls.clear()
                self.assertEqual(check_imports.problems(gpu_bytes, 6, parts=("gpu",)), [])
                self.assertEqual(len(calls), 1)
                calls.clear()
                refused_gpu = check_imports.problems(gpu_bytes, 5, parts=("gpu",))
                self.assertTrue(any("part 'gpu' requires tier 6, which is above tier 5" in m for m in refused_gpu), refused_gpu)
                self.assertEqual(len(calls), 1)
            finally:
                tiers_mod.load = orig_load

            # Mixed violations: Tier-1 WinApp checked at tier 0 with part gpu reports BOTH import and part.
            win_bytes = (out / "WinApp.exe").read_bytes()
            mixed = check_imports.problems(win_bytes, 0, parts=("gpu",))
            self.assertTrue(any("user32.dll:" in m and "is not in tier 0" in m for m in mixed), mixed)
            self.assertTrue(any("part 'gpu' requires tier 6, which is above tier 0" in m for m in mixed), mixed)

            # Mutation check: BOTH check_imports.problems and app_build.verify_app_manifest consume tiers.effective_tier.
            orig_eff = tiers_mod.effective_tier
            eff_calls = []

            def spy_eff(imports, parts=(), **kw):
                eff_calls.append((tuple(parts),))
                return orig_eff(imports, parts, **kw)

            tiers_mod.effective_tier = spy_eff
            try:
                app_build.verify_app_manifest(app_dir, out, sdk=ROOT)
                self.assertGreaterEqual(len(eff_calls), 10)
            finally:
                tiers_mod.effective_tier = orig_eff

            # If effective_tier is bypassed/stubbed to return 0, verify_app_manifest FAILS on tier-6 GpuApp
            # AND check_imports.problems returns [] on WinApp (proving problems() delegates its verdict to effective_tier).
            cpu_bytes = (out / "CpuApp.exe").read_bytes()
            tiers_mod.effective_tier = lambda imports, parts=(), **kw: 0
            try:
                with self.assertRaisesRegex(SystemExit, "measured tier 0 is below declared tier 6"):
                    app_build.verify_app_manifest(app_dir, out, sdk=ROOT)
                self.assertEqual(check_imports.problems(win_bytes, 0), [])
            finally:
                tiers_mod.effective_tier = orig_eff

            tiers_mod.effective_tier = lambda imports, parts=(), **kw: 6
            try:
                forced = check_imports.problems(cpu_bytes, 0)
                self.assertTrue(any("effective tier 6 is above tier 0" in m for m in forced), forced)
            finally:
                tiers_mod.effective_tier = orig_eff

            # Truncated/malformed/missing .im-parts/targets.txt all fail closed cleanly on an SDK build.
            targets_txt = out / ".im-parts/targets.txt"
            orig_txt = targets_txt.read_text(encoding="utf-8")
            for bad_txt, expected_msg in (
                ("malformed line without equals\n", "missing header/end sentinel"),
                ("# im-parts-v1\nGpuApp=", "truncated target parts record"),
                ("# im-parts-v1\nGpuApp=\n", "missing header/end sentinel"),
            ):
                targets_txt.write_text(bad_txt, encoding="utf-8")
                try:
                    with self.assertRaisesRegex(SystemExit, expected_msg):
                        app_build.verify_app_manifest(app_dir, out, sdk=ROOT)
                finally:
                    targets_txt.write_text(orig_txt, encoding="utf-8")

            targets_txt.unlink()
            try:
                with self.assertRaisesRegex(SystemExit, "missing required target parts record"):
                    app_build.verify_app_manifest(app_dir, out, sdk=ROOT)
            finally:
                targets_txt.write_text(orig_txt, encoding="utf-8")

            # Missing link_check receipt for a shipping target (e.g. FilePathGpu during concurrent relink) MUST fail closed.
            import hashlib
            fp_rel = (out / "FilePathGpu.exe").resolve().relative_to(out.resolve()).as_posix()
            fp_receipt = out / ".objects" / ".link-verified" / f"{hashlib.sha256(fp_rel.encode('utf-8')).hexdigest()[:24]}.json"
            self.assertTrue(fp_receipt.is_file(), f"expected receipt {fp_receipt}")
            orig_fp_receipt = fp_receipt.read_text(encoding="utf-8")
            fp_receipt.unlink()
            try:
                with self.assertRaisesRegex(SystemExit, "missing link_check verification receipt"):
                    app_build.verify_app_manifest(app_dir, out, sdk=ROOT)
            finally:
                fp_receipt.write_text(orig_fp_receipt, encoding="utf-8")

            # 4) Remove GPU from GpuApp AND convert CpuApp from impossible_add_program to plain add_executable linking GPU
            #    in the SAME out dir -> verifies zero stale part attribution and helper-to-plain transition!
            (app_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(EffApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(GpuApp CONSOLE TIER 0 SOURCES cpu.c)\n"
                "add_executable(CpuApp plain.c)\n"
                "target_link_libraries(CpuApp PRIVATE ImpossibleGpu)\n"
                "target_link_options(CpuApp PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)\n",
                encoding="utf-8", newline="\n",
            )
            swapped_manifest = {
                "name": "EffApp",
                "label": "Effective Tier App",
                "version": "0.1.0",
                "opens": [],
                "needs": [],
                "programs": [
                    {"name": "GpuApp", "entry": "GpuApp.exe", "tier": 0},
                    {"name": "CpuApp", "entry": "CpuApp.exe", "tier": 6},
                ],
            }
            (app_dir / "app.json").write_text(json.dumps(swapped_manifest), encoding="utf-8", newline="\n")
            swapped_ok = self._run_app_build(app_dir, out)
            self.assertEqual(swapped_ok.returncode, 0, swapped_ok.stderr + swapped_ok.stdout)

            # 5) Disposable SDK copy: raise bundled 'png' tier to 3 and 'cxx' tier to 4 (direct ImpossibleCxxLibc link),
            #    verify both check_imports and app_build follow the raised tier and then the removed tier.
            sdk_copy = Path(tmp, "sdk_copy")
            skip = shutil.ignore_patterns("__pycache__", "node_modules", "build")
            for folder in ("tools", "cmake", "abi", "include", "src", "ui", "parts", "fonts", "licenses"):
                shutil.copytree(ROOT / folder, sdk_copy / folder, ignore=skip, dirs_exist_ok=True)
            for rel in ("toolchain.json", "parts.json"):
                shutil.copy2(ROOT / rel, sdk_copy / rel)
            p_path = sdk_copy / "parts.json"
            p_doc = json.loads(p_path.read_text(encoding="utf-8"))
            for part in p_doc["parts"]:
                if part["name"] == "png":
                    part["tier"] = 3
                elif part["name"] == "cxx":
                    part["tier"] = 4
            p_path.write_text(json.dumps(p_doc, indent=2) + "\n", encoding="utf-8", newline="\n")

            mut_app = Path(tmp, "MutPartsApp")
            mut_app.mkdir()
            (mut_app / "main.c").write_text(self._TIER0_SRC, encoding="utf-8", newline="\n")
            (mut_app / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(MutPartsApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PngUser CONSOLE TIER 3 SOURCES main.c)\n"
                "add_executable(CxxLibcUser main.c)\n"
                "target_link_libraries(CxxLibcUser PRIVATE ImpossibleCxxLibc ImpossibleSDK)\n"
                "target_link_options(CxxLibcUser PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)\n",
                encoding="utf-8", newline="\n",
            )
            mut_manifest = {
                "name": "MutPartsApp",
                "label": "Mut Parts App",
                "version": "0.1.0",
                "opens": [],
                "needs": [],
                "programs": [
                    {"name": "PngUser", "entry": "PngUser.exe", "tier": 3},
                    {"name": "CxxLibcUser", "entry": "CxxLibcUser.exe", "tier": 4},
                ],
            }
            (mut_app / "app.json").write_text(json.dumps(mut_manifest), encoding="utf-8", newline="\n")
            mut_out = Path(tmp, "mut_out")
            raised_ok = self._run_app_build(mut_app, mut_out, sdk_root=sdk_copy)
            self.assertEqual(raised_ok.returncode, 0, raised_ok.stderr + raised_ok.stdout)

            # Remove raised tiers from sdk_copy/parts.json and rebuild in the same mut_out -> both drop back to tier 0!
            for part in p_doc["parts"]:
                if part["name"] in ("png", "cxx"):
                    part.pop("tier", None)
            p_path.write_text(json.dumps(p_doc, indent=2) + "\n", encoding="utf-8", newline="\n")
            (mut_app / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 4.0)\n"
                "project(MutPartsApp LANGUAGES C)\n"
                'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
                "impossible_add_program(PngUser CONSOLE TIER 0 SOURCES main.c)\n"
                "add_executable(CxxLibcUser main.c)\n"
                "target_link_libraries(CxxLibcUser PRIVATE ImpossibleCxxLibc ImpossibleSDK)\n"
                "target_link_options(CxxLibcUser PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)\n",
                encoding="utf-8", newline="\n",
            )
            mut_manifest["programs"][0]["tier"] = 0
            mut_manifest["programs"][1]["tier"] = 0
            (mut_app / "app.json").write_text(json.dumps(mut_manifest), encoding="utf-8", newline="\n")
            lowered_ok = self._run_app_build(mut_app, mut_out, sdk_root=sdk_copy)
            self.assertEqual(lowered_ok.returncode, 0, lowered_ok.stderr + lowered_ok.stdout)

            # Direct incremental cmake --build (NO reconfigure!) after raising png.tier=3 MUST relink and fail TIER 0!
            import bootstrap as boot
            cmake_bin = str(boot.home(next(p for p in boot.components() if p["name"] == "cmake")) / "bin/cmake")
            for part in p_doc["parts"]:
                if part["name"] == "png":
                    part["tier"] = 3
            p_path.write_text(json.dumps(p_doc, indent=2) + "\n", encoding="utf-8", newline="\n")
            inc_rc, inc_out, inc_err = CxxProgramBuild._run_kill_tree([cmake_bin, "--build", str(mut_out)], timeout=CxxProgramBuild.STEP)
            self.assertNotEqual(inc_rc, 0, "raising png.tier must invalidate LINK_DEPENDS and fail TIER 0 build")
            self.assertIn("part 'png' requires tier 3, which is above tier 0", inc_err + inc_out)


if __name__ == "__main__":
    unittest.main()
