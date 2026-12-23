"""A proof is of a commit."""
import contextlib
import errno
import importlib.util
import io
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build as sdk_build
import private_desktop
import prove


@unittest.skipIf(os.name == "nt", "process groups are POSIX")
class KillTree(unittest.TestCase):
    """On 2026-12-22 a test's made-up pid 1 reached the pipe, and killpg(1) ended every process of the user."""

    def setUp(self):
        # Both are replaced in every test here: a failing one must not signal anything real.
        self.sent = []
        for name in ("kill", "killpg"):
            patch = mock.patch.object(prove.os, name, side_effect=lambda target, sig: self.sent.append(target))
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(prove, "_descendants_linux", return_value=[])
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_made_up_pid_in_the_pipe_is_dropped(self):
        r_fd, w_fd = os.pipe()
        self.addCleanup(os.close, r_fd)
        os.set_blocking(r_fd, False)
        os.write(w_fd, b"1\n0\n-1\n4242\n")
        os.close(w_fd)
        self.assertEqual(prove._drain_pgid_pipe(r_fd), {4242})

    def test_no_group_that_means_everybody_is_signalled(self):
        with mock.patch.object(prove.os, "getpgid", return_value=1):
            prove._kill_tree_linux(999999999, extra_pgids={-1, 0, 1, 4242})
        self.assertIn(4242, self.sent)
        self.assertEqual([target for target in self.sent if target <= 1], [])

    def test_a_root_that_is_not_ours_is_refused(self):
        for root in (-1, 0, 1):
            with self.assertRaises(ValueError):
                prove._kill_tree_linux(root)
        self.assertEqual(self.sent, [])

    def test_a_made_up_child_is_never_signalled(self):
        """Not even one with the pid of a live process: this process' parent, or another child that leads its own group."""
        other = subprocess.Popen([sys.executable, "-c", ""], stdin=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(other.wait, 30)
        for made_up in (-1, 0, 1, os.getppid(), other.pid, mock.MagicMock()):
            child = mock.Mock(spec=subprocess.Popen, pid=made_up, stdin=None, stdout=None, stderr=None)
            child.wait.side_effect = subprocess.TimeoutExpired("x", 1)
            child.poll.return_value = None
            before = len(os.listdir("/proc/self/fd")) if os.path.isdir("/proc/self/fd") else None
            with self.subTest(made_up), mock.patch.object(subprocess, "Popen", return_value=child), \
                    mock.patch.object(private_desktop, "_wsl_to_win", side_effect=str), \
                    mock.patch.object(private_desktop, "find_windows_python", return_value=["py.exe"]):
                with self.assertRaises(ValueError):
                    prove._run_tree(["x"], timeout=1)
                with self.assertRaises(ValueError):
                    private_desktop._run_direct_kill_tree_linux(["x"], timeout=1)
                with self.assertRaises(ValueError):
                    private_desktop._run_wsl_windows(["x.exe"], timeout=1)
                with self.assertRaises(ValueError), mock.patch.object(private_desktop.signal, "signal"), \
                        mock.patch.object(private_desktop.signal, "pthread_sigmask"), mock.patch.object(private_desktop.ctypes, "CDLL"):
                    private_desktop._run_linux_pgid_exec(os.getppid(), -1, ["x"])
                if before is not None:
                    self.assertEqual(len(os.listdir("/proc/self/fd")), before, "a refused child leaves a pipe open")
        self.assertEqual(self.sent, [])

    def test_only_a_started_child_is_written_to_the_pipe(self):
        """As it was on 2026-12-22: a test of popen with a made-up child, while prove.py runs the suite."""
        real = subprocess.Popen([sys.executable, "-c", ""], stdin=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(real.wait, 30)
        for child, written in ((mock.Mock(pid=4242), b""), (real, f"{real.pid}\n".encode())):
            r_fd, w_fd = os.pipe()
            try:
                with mock.patch.dict(os.environ, {"IMPOSSIBLE_TREE_PGID_FD": str(w_fd)}), \
                        mock.patch.object(private_desktop, "is_windows_exe", return_value=True), \
                        mock.patch.object(private_desktop, "_is_wsl", return_value=True), \
                        mock.patch.object(private_desktop, "_wsl_to_win", side_effect=str), \
                        mock.patch.object(private_desktop, "find_windows_python", return_value=["py.exe"]), \
                        mock.patch.object(private_desktop, "_start_owner_liveness_server", return_value=(1, "token", [])), \
                        mock.patch.object(subprocess, "Popen", return_value=child):
                    private_desktop.popen(["/mnt/c/program.exe"])
                os.close(w_fd)
                w_fd = None
                self.assertEqual(os.read(r_fd, 100), written)
            finally:
                os.close(r_fd)
                if w_fd is not None:
                    os.close(w_fd)

    def test_a_started_child_is_known_when_the_module_was_imported_under_a_mock(self):
        """Many tests import private_desktop inside a function, which may be the first import and run while Popen is replaced."""
        child = subprocess.Popen([sys.executable, "-c", ""], stdin=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(child.wait, 30)
        for stand_in in (mock.MagicMock(), type("Popen", (), {})):
            spec = importlib.util.spec_from_file_location("private_desktop_under_a_mock", private_desktop.__file__)
            fresh = importlib.util.module_from_spec(spec)
            with self.subTest(stand_in), mock.patch.object(subprocess, "Popen", stand_in), \
                    mock.patch.dict(sys.modules, {spec.name: fresh}):
                spec.loader.exec_module(fresh)
                made_up = stand_in()
            self.assertIs(fresh.own_child(child), child)
            with self.assertRaises(ValueError):
                fresh.own_child(made_up)

    def test_a_group_that_means_everybody_is_refused(self):
        for made_up in (-1, 0, 1, mock.MagicMock()):
            with self.assertRaises(ValueError):
                private_desktop.kill_group(made_up, 9)
        self.assertEqual(self.sent, [])


class Committed(unittest.TestCase):
    def test_uncommitted_work_is_refused(self):
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        with mock.patch.dict(os.environ, clean, clear=True), tempfile.TemporaryDirectory() as folder:
            def git(*arguments):
                subprocess.run(["git", "-C", folder, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=", *arguments],
                               check=True, capture_output=True, timeout=60)
            git("init", "-q")
            Path(folder, "file").write_text("one")
            self.assertRaisesRegex(SystemExit, "uncommitted", prove.committed, folder)
            git("add", "-A")
            git("commit", "-qm", "one")
            self.assertRegex(prove.committed(folder), r"^[0-9a-f]{7,}$")
            Path(folder, "file").write_text("half")
            self.assertRaisesRegex(SystemExit, "uncommitted", prove.committed, folder)


class WindowsLocalStage(unittest.TestCase):
    def test_stage_copies_tree_and_built_programs_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "sample-repo"
            (repo / "build/linux/bin").mkdir(parents=True)
            (repo / "build/linux/bin/demo.exe").write_bytes(b"MZdemo")
            (repo / "tests").mkdir()
            (repo / "tests/test_ok.py").write_text("ok = True\n", encoding="utf-8")
            (repo / "__pycache__").mkdir()
            (repo / "__pycache__/junk.pyc").write_bytes(b"pyc")
            ro_dir = repo / ".git/objects/00"
            ro_dir.mkdir(parents=True)
            ro_file = ro_dir / "deadbeef"
            ro_file.write_bytes(b"obj")
            os.chmod(ro_file, 0o444)

            scratch = root / "scratch"
            stage, local_repo, local_sdk = prove.stage_for_windows(repo, repo, scratch, "abc1234")
            try:
                self.assertEqual(stage.parent, scratch)
                self.assertEqual(local_repo, local_sdk)
                self.assertEqual((local_repo / "build/linux/bin/demo.exe").read_bytes(), b"MZdemo")
                self.assertTrue((local_repo / "tests/test_ok.py").is_file())
                self.assertFalse((local_repo / "__pycache__").exists())
            finally:
                os.chmod(ro_file, 0o644)
                prove.cleanup_stage(stage)
            self.assertFalse(stage.exists())

    def test_windows_scratch_root_reads_local_toml(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            (repo / ".conclave").mkdir(parents=True)
            custom_scratch = root / "custom-scratch"
            (repo / ".conclave/local.toml").write_text(
                f'[paths]\nscratch = "{custom_scratch.as_posix()}"\n',
                encoding="utf-8",
            )
            with mock.patch("windows_capture._is_local_windows_drive_dir", return_value=True):
                resolved = prove.windows_scratch_root(repo)
            self.assertEqual(resolved, custom_scratch)
            self.assertTrue(resolved.is_dir())
            # A folder that is on no disk of Windows is not used: the files would be read over the network again.
            with mock.patch("windows_capture._is_local_windows_drive_dir", return_value=False), contextlib.redirect_stdout(io.StringIO()) as said, \
                    mock.patch("windows_capture._scratch_base_dir", side_effect=[root / "disk", None]):
                self.assertEqual(prove.windows_scratch_root(repo), root / "disk")
                self.assertIn("is on no disk of Windows", said.getvalue())
                with self.assertRaisesRegex(SystemExit, "no folder on a disk of Windows"):
                    prove.windows_scratch_root(repo)
            for fault in (PermissionError("no"), subprocess.CalledProcessError(1, "wslpath")):  # its drive is not there
                with mock.patch.object(prove, "_from_windows_path", side_effect=fault), contextlib.redirect_stdout(io.StringIO()), \
                        mock.patch("windows_capture._scratch_base_dir", return_value=root / "disk"):
                    self.assertEqual(prove.windows_scratch_root(repo), root / "disk")

    def test_from_windows_path_skips_wslpath_on_native_windows(self):
        with mock.patch.object(prove.os, "name", "nt"), mock.patch.object(
            prove.subprocess, "run", side_effect=AssertionError("wslpath must not run on Windows")
        ):
            self.assertEqual(prove._from_windows_path(r"C:\Users\runneradmin\scratch"), Path(r"C:\Users\runneradmin\scratch"))
            self.assertEqual(prove._from_windows_path("C:/Users/runneradmin/scratch"), Path("C:/Users/runneradmin/scratch"))
            self.assertEqual(prove._from_windows_path(r"\\server\share\scratch"), Path(r"\\server\share\scratch"))

    def test_git_safe_dir_prefixes_only_unc_paths(self):
        self.assertEqual(prove._git_safe_dir(r"R:\scratch\demo"), "R:/scratch/demo")
        self.assertEqual(prove._git_safe_dir(r"\\wsl.localhost\Ubuntu\home\u\SDK"), "%(prefix)///wsl.localhost/Ubuntu/home/u/SDK")


class CiSharding(unittest.TestCase):
    def test_build_sharding_partitions_every_module_once_and_matches_workflow(self):
        root = Path(__file__).resolve().parents[1]
        tests_dir = root / "tests"
        all_mods = sorted(p.stem for p in tests_dir.glob("test_*.py"))
        self.assertGreater(len(all_mods), 0)

        # Parse .github/workflows/build.yml matrix shards per OS.
        wf_text = (root / ".github/workflows/build.yml").read_text(encoding="utf-8")
        entries = re.findall(
            r"-\s+os:\s+(\S+)\s*\n\s+tools:\s+\S+\s*\n\s+shard:\s+\"(\d+/\d+)\"",
            wf_text,
        )
        by_os = {}
        for os_name, shard_spec in entries:
            by_os.setdefault(os_name, []).append(shard_spec)
        self.assertIn("windows-latest", by_os)
        self.assertIn("ubuntu-latest", by_os)
        win_shards = by_os["windows-latest"]
        self.assertGreaterEqual(len(win_shards), 4, f"windows-latest needs >=4 shards, got {win_shards}")

        # Every OS matrix must cover 1/N .. N/N completely with zero duplicates or gaps.
        totals_seen = {1, 2, 4, 5}
        for os_name, specs in by_os.items():
            totals = {int(s.split("/")[1]) for s in specs}
            self.assertEqual(len(totals), 1, f"{os_name} mixes shard denominators: {specs}")
            n = next(iter(totals))
            self.assertEqual(specs, [f"{k}/{n}" for k in range(1, n + 1)], f"{os_name} shards incomplete: {specs}")
            totals_seen.add(n)

        # Every test_*.py module runs in exactly one shard for every denominator.
        for n in sorted(totals_seen):
            seen = []
            for k in range(1, n + 1):
                part = sdk_build._shard_modules(tests_dir, f"{k}/{n}")
                self.assertEqual(part, sorted(part))
                seen.extend(part)
            self.assertEqual(len(seen), len(set(seen)), f"duplicate module in {n}-way sharding: {seen}")
            self.assertEqual(sorted(seen), all_mods, f"module coverage mismatch in {n}-way sharding")

        # 4-way Windows sharding balances by measured time (heaviest 4 modules land in distinct shards).
        shards_4 = [sdk_build._shard_modules(tests_dir, f"{k}/4") for k in range(1, 5)]
        heavy_4 = ("test_apps", "test_site", "test_parts", "test_seed")
        heavy_bins = [next(i for i, s in enumerate(shards_4) if m in s) for m in heavy_4]
        self.assertEqual(len(set(heavy_bins)), 4, f"heaviest 4 modules should occupy distinct shards: {shards_4}")

        # An unlisted new test_*.py module still lands in exactly one shard.
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            for name in ("test_apps", "test_site", "test_parts", "test_seed", "test_brand_new_future"):
                (td / f"{name}.py").write_text("", encoding="utf-8")
            got = [m for k in range(1, 5) for m in sdk_build._shard_modules(td, f"{k}/4")]
            self.assertEqual(sorted(got), ["test_apps", "test_brand_new_future", "test_parts", "test_seed", "test_site"])

        # Invalid shard specs are refused.
        for bad in ("0/4", "5/4", "1/0", "bad", "1/2/3"):
            with self.assertRaises(ValueError):
                sdk_build._shard_modules(tests_dir, bad)


@unittest.skipIf(os.name == "nt", "the marks are read from /proc")
class NothingOutlivesTheLimit(unittest.TestCase):
    @staticmethod
    def lives(pid):
        try:
            return ") Z" not in Path(f"/proc/{pid}/stat").read_text()
        except OSError:  # reaped, perhaps just now
            return False

    def test_a_process_that_two_looks_miss_is_killed(self):
        look, found, mark = prove._kill_marked_once_linux, [], f"<{uuid.uuid4().hex}>"

        def blind_at_first(mark):
            found.append(0 if len(found) < 2 else look(mark))
            return found[-1]

        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], env={**os.environ, "MARKS": mark})
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        with mock.patch.object(prove, "_kill_marked_once_linux", blind_at_first):
            prove._kill_marked_linux(mark)
        self.assertEqual(child.wait(timeout=10), -9)
        self.assertGreater(found[-4], 0)  # after the last find, three looks in a row
        self.assertEqual(found[-3:], [0, 0, 0])

    def end(self, pid, told):
        """Kill the process that has told in its command line. The number alone can be another run's by now."""
        try:
            handle = os.pidfd_open(pid)
        except ProcessLookupError:
            return
        try:
            if told.encode() in Path(f"/proc/{pid}/cmdline").read_bytes():
                signal.pidfd_send_signal(handle, signal.SIGKILL)
        except (FileNotFoundError, ProcessLookupError):
            pass
        finally:
            os.close(handle)

    def test_the_end_of_a_test_spares_a_number_that_is_another_ones(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        until = time.monotonic() + 10
        while b"sleep(120)" not in Path(f"/proc/{child.pid}/cmdline").read_bytes() and time.monotonic() < until:
            time.sleep(0.01)  # Popen can return a moment before the new program has its command line
        self.end(child.pid, "<not told>")
        self.assertIsNone(child.poll())
        self.end(child.pid, "sleep(120)")
        self.assertEqual(child.wait(timeout=10), -9)

    def test_a_look_that_fails_is_not_an_empty_one(self):
        with mock.patch.object(os, "pidfd_open", side_effect=OSError(errno.ENFILE, "no handle is left")), self.assertRaises(RuntimeError) as told:
            prove._kill_marked_linux(f"<{uuid.uuid4().hex}>", limit=0.1)
        self.assertEqual(told.exception.__cause__.errno, errno.ENFILE)

    def test_a_process_that_cannot_be_looked_at_spares_no_other(self):
        """Every process but the marked one refuses: it goes all the same, and the failure is told."""
        mark, look = f"<{uuid.uuid4().hex}>", os.pidfd_open
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], env={**os.environ, "MARKS": mark})
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)

        def refuse(pid):
            if pid != child.pid:
                raise OSError(errno.EMFILE, "no handle is left")
            return look(pid)

        with mock.patch.object(os, "pidfd_open", refuse), self.assertRaises(RuntimeError):
            prove._kill_marked_linux(mark, limit=2)
        self.assertEqual(child.wait(timeout=10), -9)

    def test_an_environment_that_cannot_be_read_spares_no_other(self):
        mark, read = f"<{uuid.uuid4().hex}>", Path.read_bytes
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], env={**os.environ, "MARKS": mark})
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)

        def refuse(path):
            if path != Path(f"/proc/{child.pid}/environ"):
                raise OSError(errno.EMFILE, "no handle is left")
            return read(path)

        with mock.patch.object(Path, "read_bytes", refuse), self.assertRaises(RuntimeError):
            prove._kill_marked_linux(mark, limit=2)
        self.assertEqual(child.wait(timeout=10), -9)

    def test_without_a_list_of_processes_the_groups_are_enough(self):
        """The tree's own groups are killed before the marks are looked for, and it is told that this was all."""
        told = io.StringIO()
        with mock.patch.object(os, "listdir", side_effect=OSError(errno.ENFILE, "no handle is left")), contextlib.redirect_stderr(told):
            prove._kill_marked_linux(f"<{uuid.uuid4().hex}>", unlisted=0.1)
        self.assertIn("only the groups", told.getvalue())

    def test_a_list_that_fails_a_few_times_is_asked_for_again(self):
        mark, names, fails = f"<{uuid.uuid4().hex}>", os.listdir, iter(range(5))
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], env={**os.environ, "MARKS": mark})
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)

        def listdir(path):
            if next(fails, None) is not None:
                raise OSError(errno.ENFILE, "no handle is left")
            return names(path)

        with mock.patch.object(os, "listdir", listdir):
            prove._kill_marked_linux(mark)
        self.assertEqual(child.wait(timeout=10), -9)

    def test_a_helper_in_a_session_of_its_own_goes_too(self):
        """Also one that starts while its parent is being stopped."""
        with tempfile.TemporaryDirectory() as folder:
            mark = Path(folder) / "mark"
            ready = f"open({str(mark) + '.new'!r}, 'w').write(str(os.getpid())); os.replace({str(mark) + '.new'!r}, {str(mark)!r})"
            helper = f"import os, time; {ready}; time.sleep(120)"
            start = f"subprocess.Popen([sys.executable, '-c', {helper!r}], start_new_session=True)"
            wait = f"\nwhile not os.path.exists({str(mark)!r}): time.sleep(0.01)"
            late = f"\ndef stop(*_):\n    {start}{wait.replace(chr(10), chr(10) + '    ')}\n    os._exit(1)\nsignal.signal(signal.SIGTERM, stop)"
            for name, child in (("early", "\n" + start), ("late", late)):
                with self.subTest(name):
                    pid = None
                    try:
                        for limit in (1, 5, 25):  # a busy machine can take longer to start it
                            with self.assertRaises(subprocess.TimeoutExpired):
                                prove._run_tree([sys.executable, "-c", f"import os, signal, subprocess, sys, time{child}\ntime.sleep(120)"], timeout=limit)
                            if mark.exists():
                                break
                        pid = int(mark.read_text())
                        mark.unlink()
                        deadline = time.monotonic() + 10
                        while self.lives(pid):
                            self.assertLess(time.monotonic(), deadline, "the helper outlives the limit")
                            time.sleep(0.05)
                    finally:  # whatever failed, the helper does not outlive its test
                        pid = pid or (int(mark.read_text()) if mark.exists() else None)
                        if pid:
                            self.end(pid, str(mark))


if __name__ == "__main__":
    unittest.main()
