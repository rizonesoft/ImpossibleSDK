"""The samples run on Windows, and the import check refuses what it must."""
import hashlib
import json
import os
import platform
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("IMPOSSIBLE_BUILD", ROOT / "build" / ("windows" if os.name == "nt" else "linux")))
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap
import check_imports

ON_WINDOWS = os.name == "nt" or "microsoft" in platform.release().lower()


def program(name):
    return (BUILD / f"{name}.exe").read_bytes()


class ImportCheck(unittest.TestCase):
    def test_samples_fit_their_tier(self):
        self.assertEqual(check_imports.problems(program("hello-console"), 0), [])
        self.assertEqual(check_imports.problems(program("hello-window"), 1), [])

    def test_a_function_outside_the_list_is_refused(self):
        self.assertEqual(check_imports.problems(program("forbidden"), 4), ["user32.dll: MessageBoxW is not in tier 4"])

    def test_a_higher_tier_is_refused(self):
        self.assertIn("user32.dll: CreateWindowExW is not in tier 0", check_imports.problems(program("hello-window"), 0))

    def test_an_import_by_ordinal_is_refused(self):
        data = bytearray(program("hello-console"))
        image = check_imports.Image(data)
        table = image.rva(check_imports.IMPORT)
        lookup = struct.unpack_from("<I", image.memory, table)[0]
        struct.pack_into("<Q", data, self.in_file(data, lookup), 1 << 63 | 7)
        self.assertIn("kernel32.dll: imported by ordinal", check_imports.problems(bytes(data), 0))

    def test_a_dll_that_is_loaded_for_nothing_is_refused(self):
        data = bytearray(program("hello-console"))
        image = check_imports.Image(data)
        table = image.rva(check_imports.IMPORT)
        for field in (0, 4):  # the lookup table and the address table
            start = struct.unpack_from("<I", image.memory, table + 4 * field)[0]
            struct.pack_into("<Q", data, self.in_file(data, start), 0)
        self.assertEqual(check_imports.problems(bytes(data), 0), ["kernel32.dll: is loaded for nothing"])

    def test_bound_imports_are_refused(self):
        data = bytearray(program("hello-console"))
        table = check_imports.Image(data).rva(check_imports.IMPORT)
        struct.pack_into("<I", data, self.in_file(data, table) + 4, 0xFFFFFFFF)
        self.assertIn("kernel32.dll: has bound imports", check_imports.problems(bytes(data), 0))

    def test_a_section_outside_the_image_is_refused(self):
        data = bytearray(program("hello-console"))
        struct.pack_into("<I", data, struct.unpack_from("<I", data, 0x3C)[0] + 24 + 56, 0x1000)
        with self.assertRaisesRegex(ValueError, "outside the image"):
            check_imports.problems(bytes(data), 0)

    def test_a_truncated_program_is_refused(self):
        with self.assertRaisesRegex(ValueError, "shorter than its sections"):
            check_imports.problems(program("hello-console")[:0x500], 0)

    @staticmethod
    def in_file(data, rva):
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        count, size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
        for i in range(count):
            _, address, raw_size, raw = struct.unpack_from("<IIII", data, pe + 24 + size + 40 * i + 8)
            if address <= rva < address + raw_size:
                return raw + rva - address
        raise ValueError(hex(rva))

    def test_delay_loading_and_thread_local_storage_are_refused(self):
        for index, words in ((check_imports.DELAY_IMPORT, "uses delay-loaded DLLs"), (check_imports.TLS, "uses thread-local storage"),
                             (check_imports.BOUND_IMPORT, "has bound imports")):
            data = bytearray(program("hello-console"))
            optional = struct.unpack_from("<I", data, 0x3C)[0] + 24
            struct.pack_into("<I", data, optional + 112 + 8 * index, 0x1000)
            self.assertEqual(check_imports.problems(bytes(data), 0), [words])


@unittest.skipUnless(os.name == "nt", "the refusals are Windows'")
class FileWait(unittest.TestCase):
    """src/file.c with a controlled clock and Sleep: each try of a wait is counted, with no real time passing."""

    OK, EXISTS, MISSING, FAILED = 0, 1, 2, 4

    def case(self, name):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "f.txt"
            r = subprocess.run([str(BUILD / "file-wait.exe"), name, str(path)], capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r)
            result, opens, sleeps, refused_reads, odd_sleeps = map(int, r.stdout.split())
            self.assertEqual(odd_sleeps, 0, "every sleep of a wait is 4 ms")
            files = {p.name: p.read_bytes() for p in Path(folder).iterdir()}
            return result, opens, sleeps, refused_reads, files

    def test_a_hold_through_the_wait_is_tried_for_2_s_and_no_longer(self):
        result, opens, sleeps, _, _ = self.case("read-held")
        self.assertEqual((result, sleeps, opens), (self.FAILED, 500, 500), "a try every 4 ms for 2 s, none after")

    def test_a_hold_released_during_the_wait_is_read_after_refusals(self):
        result, opens, sleeps, _, _ = self.case("read-released")
        self.assertEqual(result, self.OK, "and the bytes are the file's")
        self.assertEqual((opens, sleeps), (251, 250), "refused until the release at 1 s, read on the next try")

    def test_no_try_after_the_wait_ran_out_while_asleep(self):
        result, opens, sleeps, _, _ = self.case("read-released-past-the-wait")
        self.assertEqual(result, self.FAILED, "the hold ended during the last sleep: a try after waking would succeed")
        self.assertEqual((opens, sleeps), (286, 286))

    def test_a_locked_range_is_read_whole_after_its_refusals(self):
        result, opens, sleeps, refused_reads, _ = self.case("read-locked")
        self.assertEqual(result, self.OK, "every byte once, in order (99: the bytes differ)")
        self.assertEqual((opens, refused_reads, sleeps), (1, 250, 250), "the prefix read, the locked part refused until 1 s")
        result, opens, sleeps, refused_reads, _ = self.case("read-locked-past-the-wait")
        self.assertEqual((result, refused_reads, sleeps), (self.FAILED, 500, 500))

    def test_one_wait_covers_the_open_and_the_read(self):
        result, opens, sleeps, refused_reads, _ = self.case("read-held-then-locked")
        self.assertEqual((result, opens, refused_reads, sleeps), (self.FAILED, 251, 250, 500), "2 s from the first refusal of the open")

    def test_what_is_no_hold_is_not_waited_for(self):
        self.assertEqual(self.case("read-missing")[:3], (self.MISSING, 1, 0), "one open, no retry")
        result, opens, sleeps, _, files = self.case("create-taken")
        self.assertEqual((result, sleeps, files), (self.EXISTS, 0, {"f.txt": b"old bytes"}))

    def test_a_replace_released_during_the_wait_publishes(self):
        result, opens, sleeps, _, files = self.case("replace-released")
        self.assertEqual((result, sleeps, files), (self.OK, 250, {"f.txt": b"new bytes"}))


@unittest.skipUnless(os.name == "nt", "a file held against another open needs a Windows disk")
class HeldFiles(unittest.TestCase):
    """A file another program holds or locks for a moment is waited out for up to 2 s from the first refusal."""

    OK, EXISTS, MISSING, FAILED = 0, 1, 2, 4

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file = self.folder / "f.txt"
        self.file.write_bytes(b"old bytes")

    def held(self, op, hold_ms, payload=None, path=None):
        r = subprocess.run([str(BUILD / "held-file.exe"), op, str(path or self.file), str(hold_ms), *([payload] if payload is not None else [])],
                           capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r)
        result, ms, released, digest = map(int, r.stdout.split())
        return result, ms, released, digest

    @staticmethod
    def fnv(data):
        h = 14695981039346656037
        for b in data:
            h = ((h ^ b) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
        return h

    def no_part(self):
        self.assertEqual([p.name for p in self.folder.iterdir() if p.name.endswith(".part")], [])

    def test_a_short_hold_is_waited_out(self):
        # The hold is released 1 s after the call began, past what the old 50 tries waited on a busy host (about 750 ms).
        # FileWait proves the refusals and the tries; here a real hold of another open is waited out end to end.
        result, ms, _, digest = self.held("read", 1000)
        self.assertEqual((result, digest), (self.OK, self.fnv(b"old bytes")))
        result, ms, _, _ = self.held("replace", 1000, "new bytes")
        self.assertEqual(result, self.OK)
        self.assertEqual(self.file.read_bytes(), b"new bytes")
        self.no_part()

    def test_a_long_hold_fails_after_the_wait_and_keeps_the_file(self):
        for op in ("read", "replace"):
            with self.subTest(op=op):
                result, ms, released, _ = self.held(op, 3000, "new bytes" if op == "replace" else None)
                self.assertEqual((result, released), (self.FAILED, 0), "failed while still held")
                self.assertGreaterEqual(ms, 2000)
                self.assertLessEqual(ms, 4000, "no gross overrun; FileWait proves no try after 2 s")
                self.assertEqual(self.file.read_bytes(), b"old bytes")
                self.no_part()
        result, _, _, digest = self.held("read", 0)
        self.assertEqual((result, digest), (self.OK, self.fnv(b"old bytes")), "a read retried after the release succeeds")
        self.assertEqual(self.held("replace", 0, "new bytes")[0], self.OK, "a write retried after the release succeeds")
        self.assertEqual(self.file.read_bytes(), b"new bytes")

    def test_a_locked_range_is_waited_out_and_read_whole(self):
        import msvcrt
        import threading
        data = b"".join(i.to_bytes(4, "little") for i in range(262144))  # 1 MiB, every 4 bytes distinct, past a read's first part
        self.file.write_bytes(data)
        for hold, want in ((1.5, self.OK), (None, self.FAILED)):
            with self.subTest(hold=hold):
                fd = os.open(self.file, os.O_RDWR | os.O_BINARY)
                unlocked = threading.Event()

                def unlock():
                    if not unlocked.is_set():
                        os.lseek(fd, 600_000, 0)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 4096)
                        unlocked.set()
                try:
                    os.lseek(fd, 600_000, 0)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 4096)
                    # FileWait proves the refused reads; here a real lock of another process is waited out end to end.
                    # The reader is started first and the unlock timed from then, so it starts while the lock is there.
                    reader = subprocess.Popen([str(BUILD / "held-file.exe"), "read", str(self.file), "0"], stdout=subprocess.PIPE,
                                              stderr=subprocess.PIPE)
                    timer = None
                    try:
                        timer = threading.Timer(hold, unlock) if hold else None
                        if timer:
                            timer.start()
                        out, err = reader.communicate(timeout=60)
                        self.assertEqual(reader.returncode, 0, err)
                        result, ms, _, digest = map(int, out.split())
                    finally:
                        if reader.poll() is None:  # never outlives the test: killed and reaped before the lock goes
                            reader.kill()
                        reader.wait(timeout=30)
                        if timer:
                            timer.cancel()
                            timer.join()  # before the descriptor it unlocks is closed
                        unlock()
                finally:
                    os.close(fd)
                self.assertEqual(result, want)
                if want == self.OK:
                    self.assertEqual(digest, self.fnv(data), "every byte once, in order")
                else:
                    self.assertGreaterEqual(ms, 2000)
                    self.assertLessEqual(ms, 4000, "no gross overrun; FileWait proves no try after 2 s")

    def test_what_is_no_hold_is_answered_at_once(self):
        free = self.folder / "free.txt"
        self.assertEqual(self.held("create", 0, "first", path=free)[0], self.OK)
        result, ms, _, _ = self.held("create", 0, "second", path=free)
        self.assertEqual(result, self.EXISTS)
        self.assertEqual(free.read_bytes(), b"first", "the winner is kept")
        result, ms, _, _ = self.held("create", 3000, "third")  # a taken name, even held, is no hold
        self.assertEqual(result, self.EXISTS)  # not waited for: FileWait counts its sleeps, none
        self.no_part()
        self.assertEqual(self.held("read", 0, path=self.folder / "missing.txt")[0], self.MISSING)
        os.chmod(self.file, 0o444)  # read-only: replacing it is access denied, which a permission also gives
        self.addCleanup(os.chmod, self.file, 0o666)
        result, ms, _, _ = self.held("replace", 0, "new bytes")
        self.assertEqual(result, self.FAILED)
        self.assertGreaterEqual(ms, 2000)
        self.assertLessEqual(ms, 4000, "no gross overrun; FileWait proves no try after 2 s")
        self.assertEqual(self.file.read_bytes(), b"old bytes")
        self.no_part()


@unittest.skipUnless(ON_WINDOWS, "needs Windows, directly or through WSL")
class Samples(unittest.TestCase):
    def run_sample(self, name, *arguments):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run([str(BUILD / f"{name}.exe"), *arguments], capture_output=True, timeout=60, cwd=folder)

    def test_console(self):
        result = self.run_sample("hello-console")
        self.assertEqual((result.returncode, result.stdout.decode("utf-8")), (0, "Hello from Impossible SDK: café 🚀\n"))

    def test_base(self):
        self.assertEqual(self.run_sample("selftest", "--first", "not inside quotes", 'a"b', "tail\\", "--last").returncode, 0)

    def test_a_window_can_be_opened_again(self):
        self.assertEqual(self.run_sample("reopen").returncode, 0)

    def test_window_draws_a_frame(self):
        self.assertEqual(self.run_sample("hello-window", "--one-frame").returncode, 0)


class Tools(unittest.TestCase):
    def test_another_program_in_a_tools_place_is_refused(self):
        part = {"name": "demo", "version": "1", "sha256": "0" * 64, "probe": "demo", "runs": {n: hashlib.sha256(b"pinned").hexdigest() for n in ("demo", "wrapper")}}
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"IMPOSSIBLE_TOOLS": folder}):
            self.assertFalse(bootstrap.installed(part))
            home = bootstrap.home(part)
            home.mkdir()
            for name in part["runs"]:
                (home / name).write_bytes(b"pinned")
            (home / bootstrap.PIN_RECEIPT).write_text(
                json.dumps({"name": part["name"], "version": part["version"], "sha256": part["sha256"]}),
                encoding="utf-8",
            )
            self.assertTrue(bootstrap.installed(part))
            for name in part["runs"]:
                (home / name).write_bytes(b"other")
                self.assertRaisesRegex(ValueError, "is not the pinned demo", bootstrap.installed, part)
                (home / name).write_bytes(b"pinned")

    def test_every_compiler_program_the_build_names_is_pinned(self):
        text = (ROOT / "cmake/toolchain.cmake").read_text(encoding="utf-8")
        named = set(re.findall(r"/bin/([a-z0-9_-]+)", text))
        self.assertGreater(len(named), 3)
        for part in json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))["linux"]:
            if part["name"] == "llvm-mingw":
                self.assertEqual(named - {Path(n).name for n in part["runs"]}, set())


if __name__ == "__main__":
    unittest.main()
