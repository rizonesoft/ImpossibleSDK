"""A refused start leaves nothing behind, so it can be repeated."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/new_app.py"
sys.path.insert(0, str(ROOT / "tools"))
import new_app
import private_desktop
import program_pages
import tiers as tiers_mod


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
                    done = subprocess.run(["bash", "-c", command], cwd=folder, env=env, capture_output=True, text=True, timeout=30)
                    self.assertEqual(done.stdout.strip(), answer, done.stderr)

    def test_the_brief_of_this_repository_has_the_same_section(self):
        self.assertTrue((ROOT / "docs/unattended-prompt.md").read_text(encoding="utf-8").endswith(new_app.ON_CALL))
        for rule in (new_app.PUSH, new_app.QUEUE):
            for brief in ("docs/unattended-prompt.md", "AGENTS.md"):
                self.assertIn(rule[2:].strip(), (ROOT / brief).read_text(encoding="utf-8"))


class Refused(unittest.TestCase):
    def test_nothing_is_created(self):
        invalid_tier = str(max(tiers_mod.tier_numbers()) + 1)
        with tempfile.TemporaryDirectory() as folder:
            licence = Path(folder, "LICENSE")
            licence.write_text("text")
            given = ["--license", str(licence)]
            for extra, reason in ((given + ["--kits", folder, "--goal", "A goal."], "not a Conclave-SDK checkout"),
                                  (given + ["--kits", folder], "go together"), (given + ["--goal", "A goal."], "go together"),
                                  (["--license", str(licence) + "x"], "is not a file"), (given + ["--tier", invalid_tier], "the tier is one of")):
                done = subprocess.run([sys.executable, str(TOOL), str(Path(folder, "Demo")), "--label", "Demo", "--tier", "1", *extra],
                                      capture_output=True, text=True, timeout=60)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(reason, done.stderr)
                self.assertFalse(Path(folder, "Demo").exists(), extra)

    def test_gpu_tier_app_is_generated_with_tier_6(self):
        with tempfile.TemporaryDirectory() as folder:
            licence = Path(folder, "LICENSE")
            licence.write_text("MIT License\n", encoding="utf-8")
            dest = Path(folder, "GpuDemo")
            env = dict(os.environ)
            env.setdefault("GIT_AUTHOR_NAME", "ImpossibleSDK Test")
            env.setdefault("GIT_AUTHOR_EMAIL", "test@impossibleos.co")
            env.setdefault("GIT_COMMITTER_NAME", "ImpossibleSDK Test")
            env.setdefault("GIT_COMMITTER_EMAIL", "test@impossibleos.co")
            done = subprocess.run(
                [sys.executable, str(TOOL), str(dest), "--label", "GpuDemo", "--tier", "6", "--license", str(licence)],
                capture_output=True, text=True, timeout=60, env=env,
            )
            self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
            cmake_text = (dest / "CMakeLists.txt").read_text(encoding="utf-8")
            app_json = json.loads((dest / "app.json").read_text(encoding="utf-8"))
            self.assertIn("TIER 6", cmake_text)
            self.assertEqual(app_json["tier"], 0)

    def test_invalid_label_is_refused_before_writing_anything(self):
        with tempfile.TemporaryDirectory() as folder:
            licence = Path(folder, "LICENSE")
            licence.write_text("MIT License\n", encoding="utf-8")
            dest = Path(folder, "BadLabel")
            done = subprocess.run(
                [sys.executable, str(TOOL), str(dest), "--label", "  bad  ", "--tier", "1", "--license", str(licence)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("label", done.stderr)
            self.assertFalse(dest.exists())

    def test_generated_window_starter_passes_first_app_build(self):
        import errno as _errno
        import signal

        def run_kill_tree(cmd, timeout, env):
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
                if os.name == "nt":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError as err:
                        if err.errno != _errno.ESRCH:
                            raise
                proc.wait()
                raise

        with tempfile.TemporaryDirectory() as folder:
            licence = Path(folder, "LICENSE")
            licence.write_text("MIT License\n", encoding="utf-8")
            dest = Path(folder, "HelloStarter")
            env = dict(os.environ)
            env.setdefault("GIT_AUTHOR_NAME", "ImpossibleSDK Test")
            env.setdefault("GIT_AUTHOR_EMAIL", "test@impossibleos.co")
            env.setdefault("GIT_COMMITTER_NAME", "ImpossibleSDK Test")
            env.setdefault("GIT_COMMITTER_EMAIL", "test@impossibleos.co")
            rc, out_s, err_s = run_kill_tree(
                [sys.executable, str(TOOL), str(dest), "--label", "Hello Starter", "--window", "--tier", "1", "--license", str(licence)],
                timeout=60, env=env,
            )
            self.assertEqual(rc, 0, err_s + out_s)
            self.assertEqual(program_pages.readme(dest), [])  # its README is what its app.json says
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
