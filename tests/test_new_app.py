"""A refused start leaves nothing behind, so it can be repeated."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/new_app.py"
sys.path.insert(0, str(ROOT / "tools"))
import new_app
import private_desktop
import program_pages
import tiers as tiers_mod
import workers
sys.path.insert(0, str(ROOT / "tests/fixtures"))
import sample_program


@unittest.skipIf(os.name == "nt", "the run's shell is bash on Linux")
class OnCall(unittest.TestCase):
    """Only the window the on-call service opened takes the on-call brief."""

    def test_the_command_in_the_brief_tells_the_service_window_from_its_neighbour(self):
        command = new_app.ON_CALL.split("run `", 1)[1].split("`. Only", 1)[0]
        with tempfile.TemporaryDirectory() as folder:
            tmux = Path(folder, "tmux")
            tmux.write_text("#!/bin/sh\necho '$7 1797900000'\n")
            tmux.chmod(0o755)
            Path(folder, ".git").mkdir()
            env = {**os.environ, "PATH": folder + os.pathsep + os.environ["PATH"], "TMUX_PANE": "%1"}
            for started, own, answer in ((False, None, "not on call"), (True, "$7 1797900000", "on call"), (True, "$8 1797900000", "not on call")):
                with self.subTest(own=own):
                    if started:
                        Path(folder, ".git/on-call").write_text("")
                        Path(folder, ".git/on-call-session").write_text(own + "\n")
                    done = private_desktop.run(["bash", "-c", command], cwd=folder, env=env, capture_output=True, text=True, timeout=300)
                    self.assertEqual(done.stdout.strip(), answer, done.stderr)

    def test_the_brief_of_this_repository_has_the_same_section(self):
        self.assertTrue((ROOT / "docs/unattended-prompt.md").read_text(encoding="utf-8").endswith(new_app.ON_CALL))
        for rule in (new_app.PUSH, new_app.QUEUE):
            for brief in ("docs/unattended-prompt.md", "AGENTS.md"):
                self.assertIn(rule[2:].strip(), (ROOT / brief).read_text(encoding="utf-8"))


class Art(unittest.TestCase):
    def test_the_rules_of_a_new_program_name_the_owner_of_each_kind_of_art(self):
        members = {m["name"]: m["repository"] for m in program_pages.family()}
        for name in ("Impossible Icons", "Impossible Cursors", "Impossible Wallpapers", "Impossible Sounds"):
            self.assertIn(f"{name} ({members[name]})", new_app.ART)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for path, text in ((".claude/settings.json", "{}"), ("docs/unattended-prompt.md", "Work.\n"), (".conclave/unattended.json", "{}"), ("AGENTS.md", "Not stated yet: x\n")):
                (root / path).parent.mkdir(exist_ok=True)
                (root / path).write_text(text)
            with mock.patch.object(new_app.subprocess, "run"):
                new_app.kits(root, "Demo", "A goal.", root)
            for rules in ("AGENTS.md", "docs/unattended-prompt.md"):  # every agent reads the first, and an unattended run the second too
                written = (root / rules).read_text(encoding="utf-8")
                for kind, name in (("icon", "Icons"), ("pointers", "Cursors"), ("pictures of the desktop", "Wallpapers"), ("sounds", "Sounds")):
                    self.assertRegex(written, rf"{kind} (comes )?from Impossible {name} \({re.escape(members[f'Impossible {name}'])}\)")


class Stopped(unittest.TestCase):
    def test_a_program_that_is_half_written_is_taken_away_and_the_next_run_makes_it(self):
        who = {f"GIT_{role}_{part}": said for role in ("AUTHOR", "COMMITTER") for part, said in (("NAME", "ImpossibleSDK Test"), ("EMAIL", "test@impossibleos.co"))}
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, who):
            licence, root = Path(folder, "LICENSE"), Path(folder, "Demo")
            licence.write_bytes(sample_program.LICENSE)
            argv = ["new_app.py", str(root), "--label", "Demo", "--tier", "1", "--license", str(licence)]
            real = new_app.write
            for error, says in ((OSError(28, "No space left on device"), "No space left on device.*run this again"), (KeyboardInterrupt("stopped"), "stopped")):
                def full(path, text):
                    if path.name == "main.c":
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(text[:5])
                        raise error
                    real(path, text)
                with self.subTest(says), mock.patch.object(sys, "argv", argv), mock.patch.object(new_app, "write", full):
                    with self.assertRaises((SystemExit, KeyboardInterrupt)) as ended:
                        new_app.main()
                    self.assertRegex(str(ended.exception), says)
                    self.assertEqual([p.name for p in Path(folder).iterdir()], ["LICENSE"])
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as said:
                new_app.main()
            self.assertIn("is ready", said.getvalue())
            (root / "mine.txt").write_text("mine")
            with mock.patch.object(sys, "argv", argv), self.assertRaisesRegex(SystemExit, "already exists: choose another name"):
                new_app.main()
            self.assertEqual((root / "mine.txt").read_text(), "mine")


    def test_a_folder_that_somebody_else_made_meanwhile_is_theirs(self):
        with tempfile.TemporaryDirectory() as folder:
            licence, root = Path(folder, "LICENSE"), Path(folder, "Demo")
            licence.write_bytes(sample_program.LICENSE)
            real = subprocess.run

            def other(*args, **more):  # another run makes the folder while this one asks for the commit
                root.mkdir(exist_ok=True)
                (root / "theirs.txt").write_text("theirs")
                return real(*args, **more)
            argv = ["new_app.py", str(root), "--label", "Demo", "--tier", "1", "--license", str(licence)]
            with mock.patch.object(sys, "argv", argv), mock.patch.object(new_app.subprocess, "run", other), self.assertRaisesRegex(SystemExit, "already exists"):
                new_app.main()
            self.assertEqual([p.name for p in root.iterdir()], ["theirs.txt"])

    def test_what_could_not_be_deleted_is_said(self):
        with tempfile.TemporaryDirectory() as folder:
            licence, root = Path(folder, "LICENSE"), Path(folder, "Demo")
            licence.write_bytes(sample_program.LICENSE)
            argv = ["new_app.py", str(root), "--label", "Demo", "--tier", "1", "--license", str(licence)]
            with mock.patch.object(sys, "argv", argv), mock.patch.object(new_app, "write", side_effect=OSError(28, "No space left on device")), \
                    mock.patch.object(new_app.shutil, "rmtree"), self.assertRaisesRegex(SystemExit, "could not be deleted whole: delete it"):
                new_app.main()

    def test_a_label_that_no_line_may_begin_with_still_makes_a_program(self):
        who = {f"GIT_{role}_{part}": said for role in ("AUTHOR", "COMMITTER") for part, said in (("NAME", "ImpossibleSDK Test"), ("EMAIL", "test@impossibleos.co"))}
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, who), contextlib.redirect_stdout(io.StringIO()):
            licence, root = Path(folder, "LICENSE"), Path(folder, "NetViewer")
            licence.write_bytes(sample_program.LICENSE)
            with mock.patch.object(sys, "argv", ["new_app.py", str(root), "--label", ".NET Viewer", "--tier", "1", "--license", str(licence)]):
                new_app.main()
            self.assertTrue(json.loads((root / "app.json").read_text(encoding="utf-8"))["page"]["line"].startswith("NetViewer, a program"))


class Refused(unittest.TestCase):
    alone = "it measures the time of a real program"

    def test_nothing_is_created(self):
        invalid_tier = str(max(tiers_mod.tier_numbers()) + 1)
        with tempfile.TemporaryDirectory() as folder:
            licence = Path(folder, "LICENSE")
            licence.write_text("text")
            given = ["--license", str(licence)]
            for extra, reason in ((given + ["--kits", folder, "--goal", "A goal."], "not a Conclave-SDK checkout"),
                                  (given + ["--kits", folder], "go together"), (given + ["--goal", "A goal."], "go together"),
                                  (["--license", str(licence) + "x"], "is not a file"), (given + ["--tier", invalid_tier], "the tier is one of")):
                done = private_desktop.run([sys.executable, str(TOOL), str(Path(folder, "Demo")), "--label", "Demo", "--tier", "1", *extra],
                                      capture_output=True, text=True, timeout=300)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(reason, done.stderr)
                self.assertFalse(Path(folder, "Demo").exists(), extra)

    def test_gpu_tier_app_is_generated_with_tier_6(self):
        with tempfile.TemporaryDirectory() as folder:
            licence = Path(folder, "LICENSE")
            licence.write_bytes(sample_program.LICENSE)
            dest = Path(folder, "GpuDemo")
            env = dict(os.environ)
            env.setdefault("GIT_AUTHOR_NAME", "ImpossibleSDK Test")
            env.setdefault("GIT_AUTHOR_EMAIL", "test@impossibleos.co")
            env.setdefault("GIT_COMMITTER_NAME", "ImpossibleSDK Test")
            env.setdefault("GIT_COMMITTER_EMAIL", "test@impossibleos.co")
            done = private_desktop.run(
                [sys.executable, str(TOOL), str(dest), "--label", "GpuDemo", "--tier", "6", "--license", str(licence)],
                capture_output=True, text=True, timeout=300, env=env,
            )
            self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
            cmake_text = (dest / "CMakeLists.txt").read_text(encoding="utf-8")
            app_json = json.loads((dest / "app.json").read_text(encoding="utf-8"))
            self.assertIn("TIER 6", cmake_text)
            self.assertEqual(app_json["tier"], 0)

    def test_invalid_label_is_refused_before_writing_anything(self):
        with tempfile.TemporaryDirectory() as folder:
            licence = Path(folder, "LICENSE")
            licence.write_bytes(sample_program.LICENSE)
            dest = Path(folder, "BadLabel")
            done = private_desktop.run(
                [sys.executable, str(TOOL), str(dest), "--label", "  bad  ", "--tier", "1", "--license", str(licence)],
                capture_output=True, text=True, timeout=300,
            )
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("label", done.stderr)
            self.assertFalse(dest.exists())

    def test_generated_window_starter_passes_first_app_build(self):

        def run_kill_tree(cmd, timeout, env):
            cmd, timeout = workers.limited(cmd, timeout)
            kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True, "env": env}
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
                raise

        with tempfile.TemporaryDirectory() as folder:
            licence = Path(folder, "LICENSE")
            licence.write_bytes(sample_program.LICENSE)
            dest = Path(folder, "HelloStarter")
            env = dict(os.environ)
            env.setdefault("GIT_AUTHOR_NAME", "ImpossibleSDK Test")
            env.setdefault("GIT_AUTHOR_EMAIL", "test@impossibleos.co")
            env.setdefault("GIT_COMMITTER_NAME", "ImpossibleSDK Test")
            env.setdefault("GIT_COMMITTER_EMAIL", "test@impossibleos.co")
            rc, out_s, err_s = run_kill_tree(
                [sys.executable, str(TOOL), str(dest), "--label", "Hello Starter", "--window", "--tier", "1", "--license", str(licence)],
                timeout=300, env=env,
            )
            self.assertEqual(rc, 0, err_s + out_s)
            rc, out_s, err_s = run_kill_tree([sys.executable, str(ROOT / "tools/program_pages.py"), "readme", str(dest), "--check"], timeout=300, env=env)
            self.assertEqual(rc, 0, err_s + out_s)  # its README is what its app.json says
            out = Path(folder, "out")
            brc, bout, berr = run_kill_tree(
                [sys.executable, str(ROOT / "tools/app_build.py"), str(dest), "--out", str(out)],
                timeout=1800, env=env,  # only against a hang: a first build has no fixed length on a busy machine
            )
            self.assertEqual(brc, 0, berr + bout)
            self.assertTrue((out / "HelloStarter.exe").is_file())
            if os.name == "nt" or private_desktop._is_wsl():
                self.assertRegex(bout, "HelloStarter: hover_ms.*first_picture_ms [0-9.]+, .*private_kb [0-9]+")  # its window was measured against the limits it starts with
                facts = json.loads((dest / "app.json").read_text(encoding="utf-8"))
                facts["limits"]["file_kb"] = 1
                (dest / "app.json").write_text(json.dumps(facts), encoding="utf-8")
                for more in ([], ["--only-limits"]):  # a build, and the last step of tools/prove.py
                    brc, bout, berr = run_kill_tree(
                        [sys.executable, str(ROOT / "tools/app_build.py"), str(dest), "--out", str(out), *more], timeout=1800, env=env)
                    self.assertNotEqual(brc, 0, more)
                    self.assertRegex(berr, "HelloStarter: size of the program file: [0-9]+ KB, the limit is 1 KB")
            else:
                self.assertIn("not measured, this computer runs no Windows programs", bout)


if __name__ == "__main__":
    unittest.main()
