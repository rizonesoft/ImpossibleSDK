"""Tests for tools/private_desktop.py: invisible private Windows desktop launcher,
atomic creation-time Job Object tree teardown, selection precedence, and capture parity."""
import ast
import concurrent.futures
import ctypes
import ctypes.wintypes
import io
import os
import platform
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import build
import pointer_rules
import private_desktop
import prove

ON_WINDOWS_OR_WSL = os.name == "nt" or "microsoft" in platform.release().lower()


def _build_dir() -> Path:
    env_b = os.environ.get("IMPOSSIBLE_BUILD")
    if env_b:
        return Path(env_b)
    return ROOT / "build" / ("windows" if os.name == "nt" else "linux")


def _win_python_available() -> bool:
    if os.name == "nt":
        return True
    if not ON_WINDOWS_OR_WSL:
        return False
    try:
        return bool(private_desktop.find_windows_python())  # the one that run() itself takes: PATH may not name it
    except FileNotFoundError:
        return False


class PrivateDesktopPrecedenceTests(unittest.TestCase):
    """Cross-platform selection precedence matrix and path/WSLENV helpers."""

    def test_precedence_matrix(self):
        # 1. force_private always wins even over CI, IMPOSSIBLE_DISPLAY, and IMPOSSIBLE_VISIBLE_DESKTOP.
        for env in (
            {"CI": "true"},
            {"GITHUB_ACTIONS": "true"},
            {"IMPOSSIBLE_VISIBLE_DESKTOP": "1"},
            {"IMPOSSIBLE_DISPLAY": "desktop"},
            {"IMPOSSIBLE_DISPLAY": "vm"},
            {"IMPOSSIBLE_PRIVATE_DESKTOP_ACTIVE": "1"},
        ):
            self.assertTrue(
                private_desktop.should_use_private_desktop(env, force_private=True),
                f"force_private must win over {env}",
            )

        # 2. Authorized IMPOSSIBLE_DISPLAY values (exact "desktop"/"vm") bypass; invalid/padded values do NOT.
        self.assertFalse(private_desktop.should_use_private_desktop({"IMPOSSIBLE_DISPLAY": "desktop"}))
        self.assertFalse(private_desktop.should_use_private_desktop({"IMPOSSIBLE_DISPLAY": "vm"}))
        for bad_disp in ("bogus", "1", " VM ", "DESKTOP", "vm "):
            self.assertTrue(
                private_desktop.should_use_private_desktop({"IMPOSSIBLE_DISPLAY": bad_disp}),
                f"unauthorized IMPOSSIBLE_DISPLAY={bad_disp!r} must NOT bypass",
            )

        # 3. Exact IMPOSSIBLE_VISIBLE_DESKTOP=="1" and CI bypass; "yes"/"true" do NOT bypass visible opt-out.
        self.assertFalse(private_desktop.should_use_private_desktop({"IMPOSSIBLE_VISIBLE_DESKTOP": "1"}))
        self.assertTrue(private_desktop.should_use_private_desktop({"IMPOSSIBLE_VISIBLE_DESKTOP": "yes"}))
        self.assertTrue(private_desktop.should_use_private_desktop({"IMPOSSIBLE_VISIBLE_DESKTOP": "true"}))
        self.assertFalse(private_desktop.should_use_private_desktop({"CI": "true"}))
        self.assertFalse(private_desktop.should_use_private_desktop({"GITHUB_ACTIONS": "true"}))

        # 4. Default local run enables private desktop; unvalidated active marker on WSL does NOT bypass.
        self.assertTrue(private_desktop.should_use_private_desktop({}))
        with mock.patch.object(private_desktop.os, "name", "posix"):
            self.assertTrue(
                private_desktop.should_use_private_desktop({"IMPOSSIBLE_PRIVATE_DESKTOP_ACTIVE": "1"}),
                "unvalidated active marker on WSL must NOT bypass Windows-side validation",
            )

    def test_stale_active_marker_rejected_on_input_desktop(self):
        with mock.patch.object(private_desktop.os, "name", "nt"), \
             mock.patch.object(private_desktop, "current_desktop_name", return_value="Default"), \
             mock.patch.object(private_desktop, "input_desktop_name", return_value="Default"):
            self.assertTrue(
                private_desktop.should_use_private_desktop({"IMPOSSIBLE_PRIVATE_DESKTOP_ACTIVE": "1"}),
                "stale active marker while on input desktop must NOT skip private isolation",
            )
        with mock.patch.object(private_desktop.os, "name", "nt"), \
             mock.patch.object(private_desktop, "current_desktop_name", return_value="im-test-123"), \
             mock.patch.object(private_desktop, "input_desktop_name", return_value=None):
            self.assertTrue(
                private_desktop.should_use_private_desktop({"IMPOSSIBLE_PRIVATE_DESKTOP_ACTIVE": "1"}),
                "failed OpenInputDesktop validation must NOT trust active marker",
            )
        with mock.patch.object(private_desktop.os, "name", "nt"), \
             mock.patch.object(private_desktop, "current_desktop_name", return_value="im-test-123"), \
             mock.patch.object(private_desktop, "input_desktop_name", return_value="Default"):
            self.assertFalse(
                private_desktop.should_use_private_desktop({"IMPOSSIBLE_PRIVATE_DESKTOP_ACTIVE": "1"}),
                "validated non-input desktop with active marker must reuse existing private desktop",
            )

    def test_broken_streaming_consumer_retains_zero_bytes(self):
        class _BrokenSink:
            def __init__(self):
                self.writes = 0

            def write(self, _data):
                self.writes += 1
                raise BrokenPipeError()

            def flush(self):
                pass

        reads_left = [16]

        def _fake_readfile(_handle, buf, _size, got_ptr, _ov):
            if reads_left[0] <= 0:
                got_ptr._obj.value = 0
                return 0
            reads_left[0] -= 1
            ctypes.memmove(buf, b"X" * 4096, 4096)
            got_ptr._obj.value = 4096
            return 1

        fake_k32 = types.SimpleNamespace(ReadFile=_fake_readfile)
        chunks: list[bytes] = []
        sink = _BrokenSink()
        with mock.patch.object(private_desktop, "_kernel32", fake_k32, create=True):
            private_desktop._read_pipe_all(1, chunks, sink, capture_output=False)
        self.assertEqual(sink.writes, 1)
        self.assertEqual(chunks, [], "broken streaming consumer must retain zero bytes")

    def test_wslenv_merge_preserves_existing_without_duplicates(self):
        merged = private_desktop._merge_wslenv(
            "IMPOSSIBLE_BUILD/p:FOO",
            ["IMPOSSIBLE_BUILD", "IMPOSSIBLE_SDK_DIR", "FOO", "PYTHONDONTWRITEBYTECODE"],
        )
        self.assertEqual(merged, "IMPOSSIBLE_BUILD/p:FOO:IMPOSSIBLE_SDK_DIR:PYTHONDONTWRITEBYTECODE")

    def test_windows_path_detection(self):
        self.assertTrue(private_desktop._is_windows_path(r"C:\Windows\Temp"))
        self.assertTrue(private_desktop._is_windows_path(r"\\server\share\x.exe"))
        self.assertFalse(private_desktop._is_windows_path("/home/user/test.exe"))

    def test_wsl_visible_and_ci_still_route_through_windows_job_wrapper(self):
        # On WSL, Windows executables must ALWAYS route through _run_wsl_windows (Windows Job Object)
        # even when IMPOSSIBLE_VISIBLE_DESKTOP=1, IMPOSSIBLE_DISPLAY=desktop, or CI=true.
        for env, want_private in (
            ({}, True),
            ({"IMPOSSIBLE_VISIBLE_DESKTOP": "1"}, False),
            ({"IMPOSSIBLE_DISPLAY": "desktop"}, False),
            ({"CI": "true"}, False),
            ({"CI": "true"}, True),
        ):
            force = (env == {"CI": "true"} and want_private)
            with mock.patch.object(private_desktop.os, "name", "posix"), \
                 mock.patch.object(private_desktop, "_is_wsl", return_value=True), \
                 mock.patch.object(private_desktop, "_run_wsl_windows", return_value=subprocess.CompletedProcess(["x.exe"], 0)) as m_wsl, \
                 mock.patch.object(private_desktop, "_run_direct_kill_tree_linux") as m_lin:
                private_desktop.run(["build/test/demo.exe"], env=env, force_private=force)
                m_wsl.assert_called_once()
                self.assertEqual(m_wsl.call_args.kwargs["use_private"], want_private, f"env={env} force={force}")
                m_lin.assert_not_called()

    def test_a_program_that_has_ended_is_waited_for_until_its_file_can_be_deleted(self):
        """Windows holds the file of a program for a moment after its end. On 2026-12-26 a folder could not be removed because of that."""
        answers = [True, True, False]
        with tempfile.TemporaryDirectory() as folder:
            program = str(Path(folder) / "ended.exe")
            self.assertTrue(private_desktop._wait_until_let_go(program, held=lambda _: answers.pop(0)))
            self.assertEqual(answers, [])
            self.assertFalse(private_desktop._wait_until_let_go(program, seconds=0, held=lambda _: True))
        self.assertTrue(private_desktop._wait_until_let_go(sys.executable, held=lambda _: self.fail("this one is not deleted")))

    @unittest.skipUnless(os.name == "nt", "it is Windows that holds the file")
    def test_a_file_that_is_held_is_seen(self):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "copy.exe"
            program.write_bytes(b"x")
            with open(program, "rb"):
                self.assertTrue(private_desktop._is_held(str(program)))
            self.assertFalse(private_desktop._is_held(str(program)))
            self.assertFalse(private_desktop._is_held(str(program) + ".gone"))

    def test_a_sidecar_that_ends_without_a_status_says_why(self):
        for err, want in (("Traceback\nOSError: no memory\n", "OSError: no memory"), (b"OSError: no memory", "OSError: no memory"), (None, "it said nothing"), ("x" * 9000, "x" * 2000)):
            message = private_desktop._sidecar_failure(1, err)
            self.assertTrue(message.endswith(want), message[-80:])
            self.assertLess(len(message), 2200)

    def test_an_owner_waits_for_a_wrapper_that_is_late_and_no_longer_than_its_process(self):
        import socket
        late, waits = [], []

        class Late(socket.socket):
            def accept(self):
                waits.append(self)
                if waits.count(self) <= 40:
                    raise TimeoutError
                return super().accept()

        with mock.patch.object(socket, "socket", Late):
            ports, token, held = private_desktop._start_owner_liveness_server()
        for port in ports.split(","):
            late.append(socket.create_connection(("127.0.0.1", int(port)), timeout=30))
            self.assertEqual(late[-1].recv(64), (token + "\n").encode("ascii"))
        private_desktop._close_owner_sockets(held)
        for wrapper in late:
            self.assertEqual(wrapper.recv(1), b"")  # and it ends with the owner
            wrapper.close()

    def test_a_wrapper_finds_the_one_port_of_its_owner_that_windows_can_reach(self):
        import socket
        real, tries = socket.create_connection, []
        ports, token, held = private_desktop._start_owner_liveness_server()
        self.addCleanup(private_desktop._close_owner_sockets, held)
        kept, taken, silent, good = map(int, ports.split(","))

        def of_windows(address, timeout):
            tries.append(address[1])
            if address[1] == good and tries.count(good) > 1:  # forwarded only after a moment
                return real(address, timeout=timeout)
            if address[1] in (kept, good):
                raise ConnectionRefusedError
            ours, theirs = socket.socketpair()
            if address[1] == taken:
                theirs.sendall(b"220 another program, ready to serve you with its own words\r\n")
            theirs.close()
            return ours

        with mock.patch.object(socket, "create_connection", of_windows):
            connection = private_desktop._connect_to_owner(ports, token)
        self.assertIsNotNone(connection)
        connection.close()
        self.assertEqual(tries, [kept, taken, silent, good] * 2)
        with mock.patch.object(socket, "create_connection", of_windows), mock.patch.object(sys, "stderr", io.StringIO()) as said:
            self.assertIsNone(private_desktop._connect_to_owner(f"{kept},{taken}", token, seconds=0.2))
        self.assertIn("another program", said.getvalue())

    def test_raw_child_refuses_unverified_driver(self):
        with mock.patch.dict(os.environ, {"IMPOSSIBLE_PRIVATE_DESKTOP_ACTIVE": "0"}), \
                mock.patch.object(subprocess, "Popen") as start:
            with self.assertRaisesRegex(RuntimeError, "verified private"):
                private_desktop.popen_private_child("unused.exe", " a")
            start.assert_not_called()

    def test_no_unisolated_standalone_exe_launches_in_tests(self):
        skip_toks = (
            "sys.executable", "cmake", "ninja", "clang", "cc", "git", "taskkill", "wslpath",
            "cmd.exe", "powershell.exe", "python", "TOOL", "PROBE", "cxx", "ar", "objdump",
            "llvm", "san_bin", "c_bin",
        )
        violations = []
        for p in sorted((ROOT / "tests").glob("test_*.py")):
            if p.name in ("test_live.py", "test_private_desktop.py"):
                continue
            tree = ast.parse(p.read_text(encoding="utf-8"), str(p))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if (isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess"
                            and node.func.attr in ("run", "Popen") and node.args):
                        first = ast.unparse(node.args[0])
                        if any(tok in first for tok in skip_toks):
                            continue
                        if any(tok in first.lower() for tok in ("exe", "build")):
                            violations.append(f"{p.name}:{node.lineno}: subprocess.{node.func.attr}({first})")
        self.assertEqual(violations, [], "Direct subprocess launches of built test executables bypass private_desktop:\n" + "\n".join(violations))


class PointerRules(unittest.TestCase):
    """No test may move the real pointer of the person at the computer."""

    def test_the_move_and_size_loop_is_refused_in_each_spelling_unless_the_line_is_marked(self):
        send = "user.PostMessageW(window, 0x112, %s, 0)"
        for code in ("0xf010", "0xF012", "0xf000", "0xF008", "61456", "61460", "61471", "0xF010u", "0XF010UL", "win32con.SC" + "_MOVE", "SC" + "_SIZE"):  # real pointer: hosted
            line = send % code
            self.assertEqual(pointer_rules.faults(line), [1], code)
            for place in ("hosted", "guest"):
                self.assertEqual(pointer_rules.faults(f"{line}  # real pointer: {place}"), [], code)
                self.assertEqual(pointer_rules.faults(f"# real pointer: {place}\n{line}"), [], code)
            self.assertEqual(pointer_rules.faults(f"# real pointer: hosted\n\n{line}"), [3], code)
            self.assertEqual(pointer_rules.faults(f"{line}  # real pointer: here"), [1], code)
        self.assertEqual(pointer_rules.faults("def choose(code):\n    GetSystemMenu(w)\nchoose(0xf010)"), [3])  # real pointer: hosted
        for sends in ("274, 61456, 0", "0x0112, 61447, 0", "WM_SYSCOMMAND, 0xF010, 0"):  # real pointer: hosted
            self.assertEqual(pointer_rules.faults(f"PostMessageW(h, {sends})"), [1], sends)
        # A mark behind another statement is that statement's own, and a number that no message gets is only a number.
        self.assertEqual(pointer_rules.faults(f"{send % '0xf010'}  # real pointer: hosted\n{send % '0xf010'}"), [2])
        self.assertEqual(pointer_rules.faults(f"{send % '0xf020'}\nmask = x & 0xf000"), [])
        for harmless in (send % "0xf020", send % "0xf060", send % "0xf120", "mask = value & 0xf000", "SC_MOVED = 1", "0x112, 0xf0100"):  # real pointer: hosted
            self.assertEqual(pointer_rules.faults(harmless), [], harmless)

    def test_a_build_and_a_proof_stop_at_such_a_line_and_this_repository_has_none(self):
        self.assertEqual(pointer_rules.check(ROOT), [])
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "tests").mkdir()
            Path(folder, "tests/test_it.py").write_text("post(0x112, 0xf010)\n", encoding="utf-8")  # real pointer: hosted
            found = pointer_rules.check(folder)
            self.assertEqual(len(found), 1)
            self.assertTrue(found[0].startswith("tests/test_it.py:1: "), found)
            with mock.patch.object(build.subprocess, "run") as ran, self.assertRaisesRegex(SystemExit, "error: tests/test_it.py:1: "):
                build.build(Path(folder), Path(folder, "out"))
            ran.assert_not_called()
            with mock.patch.object(prove, "committed", return_value="0"), mock.patch.object(prove, "_run_tree") as ran, \
                    mock.patch.object(sys, "argv", ["prove.py", folder]), self.assertRaisesRegex(SystemExit, "error: tests/test_it.py:1: "):
                prove.main()
            ran.assert_not_called()

    def test_the_pointer_goes_back_only_from_the_window_that_took_it(self):
        places = [(100, 5, 6), (120, 7, 8), (140, 60, 60)]
        box = (50, 50, 350, 250)
        self.assertEqual(private_desktop._place_before(places, 140, (200, 60), box), (7, 8))
        self.assertIsNone(private_desktop._place_before(places, 140, (900, 60), box), "the person has moved it since")
        self.assertIsNone(private_desktop._place_before(places, 100, (200, 60), box), "no place from before is known")
        self.assertEqual(private_desktop._place_before([(0xFFFFFFF0, 1, 2)], 5, (200, 60), box), (1, 2))  # the tick count starts again


@unittest.skipUnless(_win_python_available(), "needs Windows or WSL with python.exe")
class PrivateDesktopWindowsExecutionTests(unittest.TestCase):
    """Real Windows execution proving private desktop identity, Job Object teardown,
    quoting, large binary streams, fail-closed negative paths, and pixel readback."""
    alone = "it moves the mouse, and it is about the desktop itself"

    def _win_py(self) -> str:
        return sys.executable if os.name == "nt" else "python.exe"

    def _win_script_path(self) -> str:
        return str(TOOLS / "private_desktop.py") if os.name == "nt" else private_desktop._wsl_to_win(TOOLS / "private_desktop.py")

    def _win_tools_dir(self) -> str:
        return str(TOOLS) if os.name == "nt" else private_desktop._wsl_to_win(TOOLS)

    def test_private_desktop_identity_grandchild_and_nested_reuse(self):
        tools_dir = self._win_tools_dir()
        gc_code = "import sys; sys.path.insert(0, sys.argv[1]); import private_desktop as pd; print(pd.current_desktop_name())"
        code = (
            "import os, sys, subprocess; "
            "td = sys.argv[1]; gc = sys.argv[2]; "
            "sys.path.insert(0, td); "
            "import private_desktop as pd; "
            "d1 = pd.current_desktop_name(); "
            "inp = pd.input_desktop_name(); "
            "exp = os.environ.get('IMPOSSIBLE_PRIVATE_DESKTOP_NAME', ''); "
            "r_gc = subprocess.run([sys.executable, '-c', gc, td], capture_output=True, text=True, check=True); "
            "d2 = r_gc.stdout.strip(); "
            "r_nest = pd.run([sys.executable, '-c', gc, td], capture_output=True, text=True, check=True); "
            "d3 = r_nest.stdout.strip(); "
            "print(f'D1={d1}|D2={d2}|D3={d3}|EXP={exp}|INP={inp}')"
        )
        res = private_desktop.run(
            [self._win_py(), "-c", code, tools_dir, gc_code],
            capture_output=True,
            text=True,
            timeout=300,
            force_private=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        parts = dict(item.split("=", 1) for item in res.stdout.strip().split("|"))
        self.assertTrue(parts["D1"].startswith("im-test-"), f"expected private desktop name, got {parts}")
        self.assertEqual(parts["D1"], parts["EXP"])
        self.assertEqual(parts["D1"], parts["D2"], "grandchild must inherit the same private desktop")
        self.assertEqual(parts["D1"], parts["D3"], "nested private_desktop.run must reuse the same private desktop")
        self.assertNotEqual(parts["D1"].lower(), "default")
        if parts["INP"] != "None":
            self.assertNotEqual(parts["D1"].lower(), parts["INP"].lower())

    # The priority class of a program that a program starts, which is what the person at the PC feels.
    GRANDCHILD = ("import subprocess, sys; print(subprocess.run([sys.executable, '-c', \"import ctypes as c; k = c.WinDLL('kernel32'); "
                  "k.GetCurrentProcess.restype = c.c_void_p; k.GetPriorityClass.argtypes = [c.c_void_p]; print(k.GetPriorityClass(k.GetCurrentProcess()))\"], "
                  "capture_output=True, text=True, check=True).stdout.strip())")

    def test_what_a_test_starts_gives_way_and_what_measures_time_does_not(self):
        import windows_capture
        command = [self._win_py(), "-c", self.GRANDCHILD]
        said = dict(capture_output=True, text=True, timeout=60)

        def popen(command, **more):
            proc = private_desktop.popen(command, stdout=subprocess.PIPE, text=True, **more)
            return subprocess.CompletedProcess(command, proc.wait(60), proc.communicate()[0])
        ways = {"run": lambda **more: private_desktop.run(command, **said, **more), "popen": lambda **more: popen(command, **more),
                "run_windows_capture": lambda **more: windows_capture.run_windows_capture(command[0], command[1:], **said, **more),
                "run_tree": lambda **more: windows_capture.run_tree(command, **said, **more)}
        for name, way in ways.items():
            for more, want in ({}, "16384"), ({"normal_priority": True}, "32"):
                with self.subTest(name, **more):
                    done = way(**more)
                    self.assertEqual((done.returncode, done.stdout.strip()), (0, want), done.stderr)
        inside = "import sys; sys.path.insert(0, sys.argv[1]); import private_desktop as pd; print(pd.run([sys.executable, '-c', sys.argv[2]], capture_output=True, text=True, normal_priority=True).stdout)"
        nested = private_desktop.run([self._win_py(), "-c", inside, self._win_tools_dir(), self.GRANDCHILD], **said)
        self.assertEqual(nested.stdout.strip(), "32", nested.stderr)  # a measure inside a suite, as on Windows

    def test_the_tools_that_measure_time_ask_for_normal_priority(self):
        import bench
        import program_limits
        for ask in (lambda: bench.run_bench(Path("bench.exe"), []), lambda: program_limits.measure(Path("a.exe"))):
            with mock.patch.object(private_desktop, "run", side_effect=ZeroDivisionError) as run, mock.patch.object(private_desktop, "find_windows_python", return_value=["python.exe"]), \
                    self.assertRaises(ZeroDivisionError):
                ask()
            self.assertIs(run.call_args.kwargs["normal_priority"], True)

    # A window that waits, then either says itself that the move loop started, or starts it.
    MOVER = (
        "import ctypes as c, sys, time; from ctypes import wintypes as w; u = c.WinDLL('user32'); "
        "u.CreateWindowExW.restype = w.HWND; u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [c.c_int] * 4 + [c.c_void_p] * 4; "
        "h = w.HWND(u.CreateWindowExW(0, 'STATIC', 'Moved', 0x10CF0000, 50, 50, 300, 200, None, None, None, None)); "
        "print('window', bool(h), flush=True); time.sleep(0.5); "
        "u.NotifyWinEvent(10, h, 0, 0) if sys.argv[1] in ('say', 'end') else u.PostMessageW(h, 0x112, 0xf010, 0) if sys.argv[1] == 'move' else None; "  # real pointer: hosted
        "c.WinDLL('kernel32').TerminateProcess(w.HANDLE(-1), 0) if sys.argv[1] == 'end' else None; "
        "m = w.MSG(); end = time.time() + (20 if sys.argv[1] != 'rest' else 1)\n"
        "while time.time() < end:\n"
        "    while u.PeekMessageW(c.byref(m), None, 0, 0, 1): u.DispatchMessageW(c.byref(m))\n"
        "    time.sleep(0.01)\n"
        "print('unharmed', flush=True)"
    )

    def _mover(self, what):
        return private_desktop.run([self._win_py(), "-c", self.MOVER, what], capture_output=True, text=True, timeout=300, force_private=True)

    def test_a_window_that_starts_to_move_ends_the_run_with_the_reason(self):
        ended = self._mover("say")  # Windows' event alone: the real pointer is not touched
        self.assertEqual(ended.returncode, private_desktop.MOVE_LOOP_EXIT, ended.stdout + ended.stderr)
        self.assertIn("refused: the window 'Moved' started to be moved or sized", ended.stderr)
        self.assertNotIn("unharmed", ended.stdout)
        for _ in range(5):  # a program that ends well at that very moment does not get away with it
            ended = self._mover("end")
            self.assertEqual(ended.returncode, private_desktop.MOVE_LOOP_EXIT, ended.stdout + ended.stderr)
        rests = self._mover("rest")
        self.assertEqual((rests.returncode, rests.stderr), (0, ""), rests.stdout)
        self.assertIn("unharmed", rests.stdout)

    @unittest.skipUnless(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and os.name == "nt",
                         "moves the real pointer: a hosted runner only")
    def test_the_real_move_loop_is_ended_and_the_pointer_is_put_back(self):
        place = ctypes.wintypes.POINT()
        user32 = ctypes.WinDLL("user32")
        self.assertTrue(user32.SetCursorPos(640, 410))
        ended = self._mover("move")
        self.assertEqual(ended.returncode, private_desktop.MOVE_LOOP_EXIT, ended.stdout + ended.stderr)
        user32.GetCursorPos(ctypes.byref(place))
        self.assertEqual((place.x, place.y), (640, 410))

    def test_quoting_exit_code_and_large_binary_streams(self):
        code = (
            "import sys; "
            "sys.stdout.buffer.write(b'ARGS=' + repr(sys.argv[1:]).encode() + b'\\n'); "
            "sys.stdout.buffer.write(b'O' * 200000); "
            "sys.stderr.buffer.write(b'E' * 200000); "
            "sys.exit(37)"
        )
        args = ["", 'a"b', "tail\\", "two words"]
        res = private_desktop.run(
            [self._win_py(), "-c", code, *args],
            capture_output=True,
            text=False,
            timeout=300,
            force_private=True,
        )
        self.assertEqual(res.returncode, 37)
        first_line, rest_out = res.stdout.split(b"\n", 1)
        self.assertEqual(first_line.decode("utf-8"), f"ARGS={args!r}")
        self.assertEqual(len(rest_out), 200000)
        self.assertEqual(len(res.stderr), 200000)

        # 1b. Dedicated child stdin round-trip and legitimate exit code 124 (not misclassified as TimeoutExpired).
        r_in = private_desktop.run(
            [self._win_py(), "-c", "import sys; data = sys.stdin.read(); sys.stdout.write('GOT:' + data); sys.exit(124)"],
            input="hello-private-stdin\n",
            capture_output=True,
            text=True,
            timeout=300,
            force_private=True,
        )
        self.assertEqual(r_in.returncode, 124, "legitimate exit 124 must not raise TimeoutExpired")
        self.assertEqual(r_in.stdout, "GOT:hello-private-stdin\n")

        # 1c. Parallel private desktop launches get distinct isolated desktop names without handle interference.
        def _launch_one(idx: int) -> str:
            r = private_desktop.run(
                [self._win_py(), "-c", "import os; print(os.environ.get('IMPOSSIBLE_PRIVATE_DESKTOP_NAME', ''))"],
                capture_output=True,
                text=True,
                timeout=300,
                force_private=True,
            )
            self.assertEqual(r.returncode, 0, f"parallel launch {idx}: {r.stderr}")
            return r.stdout.strip()

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            names = list(pool.map(_launch_one, range(3)))
        self.assertEqual(len(set(names)), 3, f"parallel launches must get distinct desktops: {names}")

    def test_surviving_grandchild_and_timeout_terminate_entire_tree(self):
        # Child spawns a sleeping grandchild that inherits stdout, prints its PID, and exits immediately.
        # Job Object termination on exit must kill the grandchild so pipe EOF does not hang.
        spawn_code = (
            "import subprocess, sys; "
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
            "print(p.pid, flush=True)"
        )
        t0 = time.monotonic()
        res = private_desktop.run(
            [self._win_py(), "-c", spawn_code],
            capture_output=True,
            text=True,
            timeout=300,
            force_private=True,
        )
        elapsed = time.monotonic() - t0
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertLess(elapsed, 15.0, "surviving grandchild holding stdout must not hang launcher")
        gc_pid = int(res.stdout.strip().splitlines()[0])
        # Verify the grandchild PID is actually gone on Windows.
        check_code = (
            f"import ctypes; h = ctypes.windll.kernel32.OpenProcess(0x1000, False, {gc_pid}); "
            "ec = ctypes.c_ulong(0); "
            "alive = bool(h) and bool(ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(ec))) and ec.value == 259; "
            "h and ctypes.windll.kernel32.CloseHandle(h); "
            "print('ALIVE' if alive else 'DEAD')"
        )
        chk = subprocess.run([*private_desktop.find_windows_python(), "-c", check_code], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        self.assertEqual(chk.stdout.strip(), "DEAD", f"grandchild PID {gc_pid} survived private_desktop exit")

        # Timeout test with sleeping grandchild: must raise TimeoutExpired (even via WSL wrapper),
        # MUST deliver the grandchild PID on stdout, AND terminate the grandchild PID cleanly.
        t1 = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired) as ctx:
            private_desktop.run(
                [self._win_py(), "-c",
                 "import subprocess, sys, time; "
                 "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                 "print(p.pid, flush=True); time.sleep(60)"],
                capture_output=True,
                text=True,
                timeout=3,
                force_private=True,
            )
        self.assertLess(time.monotonic() - t1, 15.0, "timeout must terminate child tree promptly")
        to_out = (ctx.exception.output or "").strip().splitlines()
        self.assertTrue(to_out and to_out[0].strip().isdigit(), f"timeout proof must capture grandchild PID, got: {ctx.exception.output!r}")
        to_gc_pid = int(to_out[0].strip())
        chk_to = subprocess.run(
            [*private_desktop.find_windows_python(), "-c",
             f"import ctypes; h = ctypes.windll.kernel32.OpenProcess(0x1000, False, {to_gc_pid}); "
             "ec = ctypes.c_ulong(0); "
             "alive = bool(h) and bool(ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(ec))) and ec.value == 259; "
             "h and ctypes.windll.kernel32.CloseHandle(h); "
             "print('ALIVE' if alive else 'DEAD')"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
        )
        self.assertEqual(chk_to.stdout.strip(), "DEAD", f"timeout grandchild PID {to_gc_pid} survived")

        # Visible-mode tree-containment proof: IMPOSSIBLE_VISIBLE_DESKTOP=1 still runs inside a Windows Job Object
        # and terminates surviving descendants on timeout.
        vis_env = dict(os.environ)
        vis_env["IMPOSSIBLE_VISIBLE_DESKTOP"] = "1"
        vis_env.pop("IMPOSSIBLE_DISPLAY", None)
        with self.assertRaises(subprocess.TimeoutExpired) as ctx_vis:
            private_desktop.run(
                [self._win_py(), "-c",
                 "import subprocess, sys, time; "
                 "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                 "print(p.pid, flush=True); time.sleep(60)"],
                env=vis_env,
                capture_output=True,
                text=True,
                timeout=3,
            )
        vis_out = (ctx_vis.exception.output or "").strip().splitlines()
        self.assertTrue(vis_out and vis_out[0].strip().isdigit(), f"visible-mode timeout must capture grandchild PID, got: {ctx_vis.exception.output!r}")
        vis_gc_pid = int(vis_out[0].strip())
        chk_vis = subprocess.run(
            [*private_desktop.find_windows_python(), "-c",
             f"import ctypes; h = ctypes.windll.kernel32.OpenProcess(0x1000, False, {vis_gc_pid}); "
             "ec = ctypes.c_ulong(0); "
             "alive = bool(h) and bool(ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(ec))) and ec.value == 259; "
             "h and ctypes.windll.kernel32.CloseHandle(h); "
             "print('ALIVE' if alive else 'DEAD')"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
        )
        self.assertEqual(chk_vis.stdout.strip(), "DEAD", f"visible-mode timeout grandchild PID {vis_gc_pid} survived")

        # Ctrl-C / interrupt cancellation test: interrupting the launcher while child+grandchild sleep
        # must terminate the entire descendant tree promptly.
        if os.name == "nt":
            import _thread
            import threading as _threading
            with tempfile.TemporaryDirectory(prefix="im_pd_ctrlc_") as td_c:
                pid_file = Path(td_c) / "gc.pid"

                def _trigger_interrupt():
                    deadline = time.monotonic() + 10.0
                    while not pid_file.is_file() and time.monotonic() < deadline:
                        time.sleep(0.05)
                    time.sleep(0.1)
                    _thread.interrupt_main()

                t_int = _threading.Thread(target=_trigger_interrupt, daemon=True)
                t_int.start()
                t_ctrl = time.monotonic()
                with self.assertRaises(KeyboardInterrupt):
                    private_desktop.run(
                        [self._win_py(), "-c",
                         "import pathlib, subprocess, sys, time; "
                         "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                         "pathlib.Path(sys.argv[1]).write_text(str(p.pid), encoding='utf-8'); "
                         "time.sleep(60)",
                         str(pid_file)],
                        capture_output=True, text=True, timeout=60, force_private=True,
                    )
                t_int.join(timeout=5)
                self.assertLess(time.monotonic() - t_ctrl, 15.0, "Ctrl-C KeyboardInterrupt must terminate job promptly")
                self.assertTrue(pid_file.is_file(), "Ctrl-C test must record grandchild PID before interrupt")
                gc_pid_ctrl = int(pid_file.read_text(encoding="utf-8").strip())
                chk_ctrl = subprocess.run(
                    [*private_desktop.find_windows_python(), "-c",
                     f"import ctypes; h = ctypes.windll.kernel32.OpenProcess(0x1000, False, {gc_pid_ctrl}); "
                     "ec = ctypes.c_ulong(0); "
                     "alive = bool(h) and bool(ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(ec))) and ec.value == 259; "
                     "h and ctypes.windll.kernel32.CloseHandle(h); "
                     "print('ALIVE' if alive else 'DEAD')"],
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
                )
                self.assertEqual(chk_ctrl.stdout.strip(), "DEAD", f"grandchild PID {gc_pid_ctrl} survived Ctrl-C cancellation")
        else:
            ctrl_cmd = [
                sys.executable, "-B", str(ROOT / "tools" / "private_desktop.py"),
                "--force-private", "--timeout", "60", "--",
                self._win_py(), "-c",
                "import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                "print(p.pid, flush=True); time.sleep(60)",
            ]
            ctrl_proc = subprocess.Popen(
                ctrl_cmd,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                start_new_session=True,
            )
            try:
                gc_line = ctrl_proc.stdout.readline().strip()
                self.assertTrue(gc_line.isdigit(), f"Ctrl-C test must capture grandchild PID, got: {gc_line!r}")
                gc_pid_ctrl = int(gc_line)
                t_ctrl = time.monotonic()
                ctrl_proc.send_signal(signal.SIGINT)
                ctrl_proc.wait(timeout=15)
                self.assertLess(time.monotonic() - t_ctrl, 10.0, "Ctrl-C cancellation must terminate launcher promptly")
                chk_ctrl = subprocess.run(
                    [*private_desktop.find_windows_python(), "-c",
                     f"import ctypes; h = ctypes.windll.kernel32.OpenProcess(0x1000, False, {gc_pid_ctrl}); "
                     "ec = ctypes.c_ulong(0); "
                     "alive = bool(h) and bool(ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(ec))) and ec.value == 259; "
                     "h and ctypes.windll.kernel32.CloseHandle(h); "
                     "print('ALIVE' if alive else 'DEAD')"],
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
                )
                self.assertEqual(chk_ctrl.stdout.strip(), "DEAD", f"grandchild PID {gc_pid_ctrl} survived Ctrl-C cancellation")
            finally:
                if ctrl_proc.poll() is None:
                    ctrl_proc.kill()
                    ctrl_proc.wait(timeout=10)
                if ctrl_proc.stdout:
                    ctrl_proc.stdout.close()
                if ctrl_proc.stderr:
                    ctrl_proc.stderr.close()

        # Async popen proof: interactive stdin/stdout + private desktop + kill terminates descendant tree.
        aproc = private_desktop.popen(
            [self._win_py(), "-c",
             "import os, subprocess, sys, time; "
             "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
             "line = sys.stdin.readline().strip(); "
             "print(f\"{p.pid}|{os.environ.get('IMPOSSIBLE_PRIVATE_DESKTOP_NAME', '')}|{line}\", flush=True); "
             "time.sleep(60)"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, force_private=True,
        )
        try:
            aproc.stdin.write("ping-popen\n")
            aproc.stdin.flush()
            aline = aproc.stdout.readline().strip()
            parts = aline.split("|")
            self.assertEqual(len(parts), 3, f"unexpected popen line: {aline!r}")
            self.assertTrue(parts[0].isdigit(), f"expected grandchild PID: {aline!r}")
            self.assertTrue(parts[1].startswith("im-test-"), f"popen must run on private desktop: {aline!r}")
            self.assertEqual(parts[2], "ping-popen")
            aproc.kill()
            aproc.wait(timeout=15)
            chk_pop = subprocess.run(
                [*private_desktop.find_windows_python(), "-c",
                 f"import ctypes; h = ctypes.windll.kernel32.OpenProcess(0x1000, False, {int(parts[0])}); "
                 "ec = ctypes.c_ulong(0); "
                 "alive = bool(h) and bool(ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(ec))) and ec.value == 259; "
                 "h and ctypes.windll.kernel32.CloseHandle(h); "
                 "print('ALIVE' if alive else 'DEAD')"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
            )
            self.assertEqual(chk_pop.stdout.strip(), "DEAD", f"popen grandchild PID {parts[0]} survived kill()")
        finally:
            if aproc.poll() is None:
                aproc.kill()
                aproc.wait(timeout=10)
            for s in (aproc.stdin, aproc.stdout, aproc.stderr):
                if s:
                    s.close()

        # Abrupt owner death through public private_desktop.popen(..., stdin=PIPE):
        # killing the Python owner subprocess (NOT the wrapper) must terminate both child and grandchild promptly.
        owner_script = (
            "import subprocess, sys, time\n"
            f"sys.path.insert(0, {str(ROOT / 'tools')!r})\n"
            "import private_desktop\n"
            f"win_py = {self._win_py()!r}\n"
            "p = private_desktop.popen(\n"
            "    [win_py, '-c',\n"
            "     'import os, subprocess, sys, time; '\n"
            "     'gc = subprocess.Popen([sys.executable, \"-c\", \"import time; time.sleep(60)\"]); '\n"
            "     'msg = sys.stdin.readline().strip(); '\n"
            "     'print(f\"{os.getpid()}|{gc.pid}|{msg}\", flush=True); '\n"
            "     'time.sleep(60)'],\n"
            "    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, force_private=True,\n"
            ")\n"
            "p.stdin.write('alive-popen\\n')\n"
            "p.stdin.flush()\n"
            "print(p.stdout.readline().strip(), flush=True)\n"
            "time.sleep(60)\n"
        )
        # Also verify a popen() child survives past the 5s connect timeout (regression for owner_sock.settimeout(None)).
        long_proc = private_desktop.popen(
            [self._win_py(), "-c", "import time; time.sleep(6); print('SURVIVED_6S', flush=True)"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, force_private=True,
        )
        try:
            lout, lerr = long_proc.communicate(timeout=20)
            self.assertEqual(long_proc.returncode, 0, f"popen child killed before 6s: rc={long_proc.returncode} err={lerr}")
            self.assertEqual(lout.strip(), "SURVIVED_6S")
        finally:
            if long_proc.poll() is None:
                long_proc.kill()
                long_proc.wait(timeout=10)
        # Owner-channel identity check: an unrelated loopback server that sends the wrong token
        # must cause the wrapper to fail closed without resuming the child.
        import socket as _socket
        import threading as _threading

        dummy_srv = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        dummy_srv.bind(("127.0.0.1", 0))
        dummy_srv.listen(1)
        dummy_srv.settimeout(10.0)
        dummy_port = dummy_srv.getsockname()[1]
        dummy_conns: list = []

        def _dummy_accept():
            try:
                c, _ = dummy_srv.accept()
                dummy_conns.append(c)
                c.sendall(b"wrong-token\n")
            except OSError:
                pass

        _threading.Thread(target=_dummy_accept, daemon=True).start()
        try:
            bad_tok = subprocess.run(
                [*private_desktop.find_windows_python(), "-B", self._win_script_path(), "--force-private",
                 "--owner-port", str(dummy_port), "--owner-token", "expected-secret-token",
                 "--timeout", "15", "--", self._win_py(), "-c", "print('SHOULD_NOT_RUN', flush=True)"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
            )
            self.assertNotEqual(bad_tok.returncode, 0, "wrapper resumed child despite wrong owner token")
            self.assertNotIn("SHOULD_NOT_RUN", bad_tok.stdout)
        finally:
            for c in dummy_conns:
                try:
                    c.close()
                except OSError:
                    pass
            dummy_srv.close()
        owner_sub = subprocess.Popen(
            [sys.executable, "-B", "-c", owner_script],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            oline = owner_sub.stdout.readline().strip()
            oparts = oline.split("|")
            self.assertEqual(len(oparts), 3, f"unexpected popen owner line: {oline!r}" if oline else owner_sub.communicate(timeout=30)[1])
            self.assertEqual(oparts[2], "alive-popen")
            child_pid, gc_pid_pub = int(oparts[0]), int(oparts[1])
            t_owner = time.monotonic()
            owner_sub.kill()
            owner_sub.wait(timeout=10)
            deadline_pub = time.monotonic() + 10.0
            both_dead = False
            while time.monotonic() < deadline_pub:
                chk_pub = subprocess.run(
                    [*private_desktop.find_windows_python(), "-c",
                     f"import ctypes; "
                     f"pids = [{child_pid}, {gc_pid_pub}]; "
                     "alive = []\n"
                     "for pid in pids:\n"
                     "    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)\n"
                     "    ec = ctypes.c_ulong(0)\n"
                     "    is_a = bool(h) and bool(ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(ec))) and ec.value == 259\n"
                     "    if h: ctypes.windll.kernel32.CloseHandle(h)\n"
                     "    if is_a: alive.append(pid)\n"
                     "print('DEAD' if not alive else f'ALIVE:{alive}')"],
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
                )
                if chk_pub.stdout.strip() == "DEAD":
                    both_dead = True
                    break
                time.sleep(0.2)
            self.assertTrue(both_dead, f"public popen() child/grandchild ({child_pid}, {gc_pid_pub}) survived abrupt owner death")
            self.assertLess(time.monotonic() - t_owner, 10.0)
        finally:
            if owner_sub.poll() is None:
                owner_sub.kill()
                owner_sub.wait(timeout=10)
            if owner_sub.stdout:
                owner_sub.stdout.close()
            if owner_sub.stderr:
                owner_sub.stderr.close()

        # Abrupt owner-loss test: close wrapper stdin pipe while child+grandchild sleep -> job terminates promptly.
        owner_proc = subprocess.Popen(
            [*private_desktop.find_windows_python(), "-B", self._win_script_path(), "--force-private", "--watch-stdin-eof", "--timeout", "60",
             "--", self._win_py(), "-c",
             "import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
             "print(p.pid, flush=True); time.sleep(60)"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            gc_pid2 = int(owner_proc.stdout.readline().strip())
            t2 = time.monotonic()
            owner_proc.stdin.close()
            owner_proc.wait(timeout=15)
            self.assertLess(time.monotonic() - t2, 10.0, "owner-loss stdin EOF must terminate job promptly")
            chk2 = subprocess.run(
                [*private_desktop.find_windows_python(), "-c",
                 f"import ctypes; h = ctypes.windll.kernel32.OpenProcess(0x1000, False, {gc_pid2}); "
                 "ec = ctypes.c_ulong(0); "
                 "alive = bool(h) and bool(ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(ec))) and ec.value == 259; "
                 "h and ctypes.windll.kernel32.CloseHandle(h); "
                 "print('ALIVE' if alive else 'DEAD')"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
            )
            self.assertEqual(chk2.stdout.strip(), "DEAD", f"grandchild PID {gc_pid2} survived abrupt owner loss")
        finally:
            if owner_proc.poll() is None:
                owner_proc.kill()
                owner_proc.wait(timeout=10)
            if owner_proc.stdout:
                owner_proc.stdout.close()
            if owner_proc.stderr:
                owner_proc.stderr.close()

    @unittest.skipUnless(os.name == "nt", "in-process Win32 failure injection runs on Windows")
    def test_fail_closed_resource_and_resume_injections(self):
        # 1. Window-station discovery failure fails closed (no WinSta0 fallback).
        with mock.patch.object(private_desktop, "current_window_station_name", return_value=None) as m_ws:
            with self.assertRaises(OSError):
                private_desktop._run_windows_private([sys.executable, "-c", "pass"], capture_output=True)
            m_ws.assert_called()

        # 2. Each Win32 resource acquisition and ResumeThread boundary fails closed and is actually reached.
        for obj, attr, ret in (
            (private_desktop._user32, "CreateDesktopW", 0),
            (private_desktop._kernel32, "CreateJobObjectW", 0),
            (private_desktop._kernel32, "SetInformationJobObject", 0),
            (private_desktop._kernel32, "CreatePipe", 0),
            (private_desktop._kernel32, "UpdateProcThreadAttribute", 0),
            (private_desktop._kernel32, "CreateProcessW", 0),
            (private_desktop._kernel32, "ResumeThread", 0xFFFFFFFF),
        ):
            with mock.patch.object(obj, attr, return_value=ret) as m_fn:
                with self.assertRaises(OSError):
                    private_desktop._run_windows_private([sys.executable, "-c", "pass"], capture_output=True)
                self.assertGreaterEqual(m_fn.call_count, 1, f"injected failure {attr} was never reached")

        # 3. Verify atomic creation-time job membership BEFORE ResumeThread runs.
        orig_resume = private_desktop._kernel32.ResumeThread
        orig_create = private_desktop._kernel32.CreateProcessW
        captured_proc = []

        def _spy_create(*args):
            ok = orig_create(*args)
            if ok:
                pi_ptr = args[-1]
                captured_proc.append(pi_ptr._obj.hProcess)
            return ok

        saw_in_job = []

        def _spy_resume(h_thread):
            in_job = ctypes.wintypes.BOOL(0)
            ok = private_desktop._kernel32.IsProcessInJob(captured_proc[-1], None, ctypes.byref(in_job))
            saw_in_job.append(bool(ok and in_job.value))
            return orig_resume(h_thread)

        with mock.patch.object(private_desktop._kernel32, "CreateProcessW", side_effect=_spy_create), \
             mock.patch.object(private_desktop._kernel32, "ResumeThread", side_effect=_spy_resume):
            r = private_desktop._run_windows_private([sys.executable, "-c", "print('ok')"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
        self.assertEqual(saw_in_job, [True], "suspended child must already be inside a Job Object before ResumeThread")

    def test_test_dirty_exact_pixels_and_test_windows_on_private_desktop(self):
        build = _build_dir()
        dirty_exe = build / "test" / "test-dirty.exe"
        win_exe = build / "test" / "test-windows.exe"
        if not dirty_exe.is_file() or not win_exe.is_file():
            self.skipTest(f"test binaries not built under {build / 'test'}")

        # 1. test-dirty.exe renders a real window on a private desktop and reads back presented pixels
        # via GetDC+BitBlt, asserting exact pixel parity against its independent expected pixel oracle.
        # Verify the capture desktop identity via the same private-desktop launcher path.
        r_desk_id = private_desktop.run(
            [self._win_py(), "-c",
             "import os, subprocess, sys; "
             "desk = os.environ.get('IMPOSSIBLE_PRIVATE_DESKTOP_NAME', ''); "
             "r = subprocess.run([sys.argv[1]], capture_output=True, text=True, timeout=60); "
             "print(f'CAPTURE_DESKTOP={desk}'); "
             "sys.stdout.write(r.stdout); sys.stderr.write(r.stderr); sys.exit(r.returncode)",
             private_desktop._wsl_to_win(dirty_exe)],
            capture_output=True,
            text=True,
            timeout=300,
            force_private=True,
        )
        self.assertEqual(r_desk_id.returncode, 0, r_desk_id.stdout + r_desk_id.stderr)
        self.assertIn("CAPTURE_DESKTOP=im-test-", r_desk_id.stdout)
        self.assertIn("ALL PASSED", r_desk_id.stdout)

        # 2. Real planted SINGLE-PIXEL mismatch in test_dirty.c's actual presented-pixel comparator:
        # flipping 1 bit at exactly one sampled coordinate (x==11, y==7) must cause the compiled comparator
        # to fail with the exact resize-screen verification failure on the private desktop.
        import bootstrap as _boot
        llvm = _boot.home(next(p for p in _boot.components() if p["name"] == "llvm-mingw"))
        cc = llvm / ("bin/x86_64-w64-mingw32-clang.exe" if os.name == "nt" else "bin/x86_64-w64-mingw32-clang")
        sdk_a = build / "libImpossibleSDK.a"
        ui_a = build / "libImpossibleUI.a"
        parts_a = build / "libImpossibleParts.a"
        win_a = build / "generated" / "libim_win.a"
        priv_h = build / "generated" / "im_private.h"
        for req in (cc, sdk_a, ui_a, parts_a, win_a, priv_h):
            self.assertTrue(req.is_file(), f"required single-pixel mutation prerequisite missing: {req}")
        orig_dirty = (ROOT / "tests/fixtures/test_dirty.c").read_text(encoding="utf-8")
        mut_dirty = (
            orig_dirty.replace('../../src/', '').replace('../../ui/', '').replace(
                "if (scr[y * lw + x] != asym_pixel(x, y)) {",
                "if (scr[y * lw + x] != (asym_pixel(x, y) ^ ((x == 11 && y == 7) ? 1u : 0u))) {",
                1,
            )
        )
        self.assertNotEqual(orig_dirty, mut_dirty)
        with tempfile.TemporaryDirectory(prefix="im_dirty_mut_") as td:
            mut_c = Path(td) / "test_dirty_mut.c"
            mut_exe = Path(td) / "test_dirty_mut.exe"
            mut_c.write_text(mut_dirty, encoding="utf-8")
            rc_c = private_desktop.run(
                [
                    str(cc), "-std=gnu23", "-O2", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
                    "-DWIN32_LEAN_AND_MEAN", "-D_WIN32_WINNT=0x0A00", "-DUNICODE", "-D_UNICODE",
                    "-include", str(priv_h),
                    f"-I{ROOT / 'include'}", f"-I{ROOT / 'src'}", f"-I{ROOT / 'ui'}",
                    str(mut_c), str(ui_a), str(parts_a), str(sdk_a), str(win_a),
                    "-lkernel32", "-luser32", "-lgdi32", "-ldwmapi",
                    "-nostdlib", "-Wl,--entry=impossible_start", "-Wl,--subsystem,windows",
                    "-o", str(mut_exe),
                ],
                capture_output=True, text=True, timeout=300,
            )
            self.assertEqual(rc_c.returncode, 0, rc_c.stderr + rc_c.stdout)
            r_mut = private_desktop.run([str(mut_exe)], capture_output=True, text=True, timeout=300, force_private=True)
            self.assertEqual(r_mut.returncode, 1, f"planted 1-pixel mismatch must exit 1, got {r_mut.returncode}")
            self.assertIn(
                "stride-changing resize triggers full_redraw == true and presented DC pixels match",
                r_mut.stderr,
                f"expected exact resize pixel comparator failure in stderr, got: {r_mut.stderr!r}",
            )
            self.assertIn("test_dirty: FAILED", r_mut.stderr)

        # 3. Run test-windows.exe on the private desktop and verify foreground preservation on Windows.
        fg_before = None
        if os.name == "nt":
            fg_before = ctypes.windll.user32.GetForegroundWindow()
        r_win = private_desktop.run(
            [str(win_exe)],
            capture_output=True,
            text=True,
            timeout=300,
            force_private=True,
        )
        self.assertEqual(r_win.returncode, 0, r_win.stdout + r_win.stderr)
        self.assertIn("test-windows OK", r_win.stdout)
        self.assertTrue(
            "real-dpi-move: ran" in r_win.stdout or "real-dpi-move: skipped" in r_win.stdout,
            f"test-windows.exe must explicitly report real-dpi-move execution or skip: {r_win.stdout}",
        )
        if os.name == "nt" and fg_before:
            self.assertEqual(
                ctypes.windll.user32.GetForegroundWindow(),
                fg_before,
                "private desktop test run must not steal foreground focus",
            )


if __name__ == "__main__":
    unittest.main()
