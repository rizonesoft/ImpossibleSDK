"""Push proof for work records and the Build that covers their code."""
import contextlib
import io
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools")]
import build_scope
import private_desktop


class BuildScope(unittest.TestCase):
    def test_every_push_has_a_build_and_only_records_reuse_proof(self):
        build = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
        self.assertNotIn("paths-ignore", build)
        self.assertRegex(build, r'(?m)^  push:\n    branches: \[main, "contribute/\*\*"\].*\n  pull_request:')
        self.assertIn("actions: read", build)
        self.assertIn("python3 scripts/build_scope.py", build)
        for job in ("build", "live"):
            self.assertIn(f"  {job}:\n    needs: scope\n    if: needs.scope.outputs.full != 'false'", build)

    @unittest.skipIf(os.name == "nt", "the workflow runs on Linux")
    def test_a_new_branch_is_checked_for_what_it_adds(self):
        text = (ROOT / ".github/workflows/pre-commit-commits.yml").read_text(encoding="utf-8")
        script = "set -eu\n" + "\n".join(line.strip() for line in text.split("set -euo pipefail")[-1].splitlines())
        with tempfile.TemporaryDirectory() as temp:
            def git(*args):
                return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args], cwd=temp, check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q", "-b", "main")
            for name in ("old", "base", "new"):
                git("commit", "-q", "--allow-empty", "-m", name)
            base, tip = git("rev-parse", "HEAD~1"), git("rev-parse", "HEAD")
            git("update-ref", "refs/remotes/origin/main", base)
            Path(temp, "hook").write_text('echo "$@"\n', encoding="utf-8")
            for before, name, start in (("0" * 40, "refs/heads/contribute/x", base), (tip, "refs/heads/contribute/x", tip), ("0" * 40, "refs/heads/main", "0" * 40)):
                env = {**os.environ, "HOOK": "hook", "EVENT_NAME": "push", "PUSH_BEFORE": before, "PUSH_AFTER": tip, "GITHUB_REF": name, "DEFAULT_BRANCH": "main"}
                said = private_desktop.run(["sh", "-c", script], cwd=temp, env=env, check=True, capture_output=True, text=True, timeout=300).stdout.split()
                self.assertEqual(said, ["--commit-range", start, tip])

    def test_requires_green_full_build_on_the_exact_code(self):
        code = "a"*40
        tip = "b"*40
        run = dict(head_sha=code, head_branch="main", event="push", status="completed",
                   conclusion="success", id=10, html_url="https://example.invalid/10")
        jobs = [dict(name=f"live ({part}/4)", conclusion="success") for part in (1, 2, 3, 4)]
        self.assertIn('part: ["1/4", "2/4", "3/4", "4/4"]', (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8"))
        matrix = re.findall(r'- os: (\S+)\n\s+tools: .*\n\s+shard: "(\d+/\d+)"', (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8"))
        self.assertEqual(len(matrix), 9)  # the jobs that the workflow starts are those that a proof asks for, each shard of each system once
        for os_name in ("windows-latest", "ubuntu-latest"):
            shards = [shard for name, shard in matrix if name == os_name]
            self.assertEqual(shards, [f"{i + 1}/{len(shards)}" for i in range(len(shards))])
        jobs.extend(dict(name=f"build ({name}, cache, {shard})", conclusion="success") for name, shard in matrix)
        def prove(runs, checks=jobs):
            def api(path):
                if path.endswith("/jobs"):
                    return {"jobs": checks}
                return {"workflow_runs": runs.get(path.split("head_sha=")[-1], [])}
            return build_scope.proof([code, tip], api, sleep=self.fail)
        self.assertEqual(prove({code: [run]}), run)
        equivalent = dict(run, head_sha=tip)
        self.assertEqual(prove({tip: [equivalent]}), equivalent)
        for change in (dict(conclusion="failure"), dict(event="pull_request"),
                       dict(head_sha=tip), dict(head_branch="other"), dict(conclusion="cancelled")):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                prove({code: [dict(run, **change)], tip: [equivalent]})
        with self.assertRaises(RuntimeError):
            prove({})
        for checks in (jobs[1:], jobs[:-1], [dict(jobs[0], conclusion="skipped"), *jobs[1:]]):
            with self.assertRaises(RuntimeError):
                prove({code: [run]}, checks)

        # A Build that still runs is neither green nor red.
        def follow(*states):
            now, left = [0], list(states)
            def api(path):
                if path.endswith("/jobs"):
                    return {"jobs": jobs}
                status, conclusion = left.pop(0) if len(left) > 1 else left[0]
                return {"workflow_runs": [dict(run, status=status, conclusion=conclusion)]}
            def sleep(seconds):
                now[0] += seconds
            return build_scope.proof([code], api, lambda: now[0], sleep), now[0]
        self.assertEqual(follow(("queued", None), ("in_progress", None), ("completed", "success")), (run, 120))
        for end in ("failure", "cancelled"):
            with self.assertRaises(RuntimeError):
                follow(("in_progress", None), ("completed", end))
        self.assertEqual(follow(("in_progress", None)), (None, build_scope.WAIT))

    def test_a_push_whose_code_is_not_proven_in_time_gets_a_full_build(self):
        for run, full in ((None, "true"), (dict(head_sha="a" * 40, html_url="https://example.invalid/10"), "false")):
            with tempfile.TemporaryDirectory() as temp:
                env = {"GITHUB_EVENT_NAME": "push", "BEFORE": "b" * 40, "GITHUB_STEP_SUMMARY": f"{temp}/summary", "GITHUB_OUTPUT": f"{temp}/output"}
                with mock.patch.dict(os.environ, env), mock.patch.object(build_scope, "candidates", return_value=["a" * 40]), \
                        mock.patch.object(build_scope, "proof", return_value=run), contextlib.redirect_stdout(io.StringIO()):
                    build_scope.main()
                self.assertEqual(Path(temp, "output").read_text(encoding="utf-8"), f"full={full}\n")

    def test_site_checks_work_records_before_publication(self):
        site = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
        self.assertNotIn("paths-ignore", site)
        self.assertIn("needs: [audit, work-list]", site)
        before_deploy = site.split("  deploy:", 1)[0]
        for check in ("scripts/todo-graph.py validate --all", "scripts/todo-graph.py plan --check",
                      "tools/inventory.py --check", "tools/check_roadmap.py", "tools/check_control.py --todo-refs",
                      "tests.test_windows_host.Plan", "tests.test_ui.GuideDocs.test_guide_documents_verified_limits"):
            self.assertIn(check, before_deploy)

    def test_site_rejects_missing_control_sections_without_winui(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "todo").mkdir()
            (root / "docs/winui-coverage.json").write_text(json.dumps({
                "controls_dev": {"sample": {"section": "D01 T01 §1"}},
                "generic_xaml_templates": {"sample": {"section": "D01 T01 §2"}},
            }), encoding="utf-8")
            result = private_desktop.run([sys.executable, str(ROOT / "tools/check_control.py"), "--todo-refs",
                                     "--root", directory], text=True, capture_output=True, timeout=300)
            self.assertEqual(result.returncode, 1)
            for source in ("PHASE1_DEFERRED_OBLIGATIONS", "controls_dev:sample", "generic_xaml_templates:sample"):
                self.assertIn(source, result.stderr)

    def test_record_chain_uses_last_code_change_including_merge(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                                                "-c", "core.hooksPath=", *args], cwd=root, env=env, text=True).strip()

            def commit(path):
                file = root / path
                file.parent.mkdir(exist_ok=True, parents=True)
                file.write_text(path, encoding="utf-8")
                git("add", path)
                git("commit", "-qm", path)
                return git("rev-parse", "HEAD")

            def proof():
                args = ["log", "-1", "--first-parent", "--format=%H", "HEAD", "--", ".",
                        ":(exclude)todo/**", ":(exclude)docs/reviews/**"]
                brief = (ROOT / "docs/codex-runner-prompt.md").read_text(encoding="utf-8")
                self.assertIn("git " + " ".join(args[:-2]) + " ':(exclude)todo/**' ':(exclude)docs/reviews/**'", brief)
                return git(*args)

            git("init", "-q", "-b", "main")
            first = commit("src/clock.c")
            record = commit("todo/plan.json")
            nxt = commit("docs/reviews/a.md")
            self.assertEqual(build_scope.candidates("push", record, git), [first, record])
            self.assertFalse(build_scope.candidates("pull_request", record, git))
            self.assertFalse(build_scope.candidates("push", "0"*40, git))
            for path in ("docs/reviews-old/a.md", "todo.md", "README.md", ".github/workflows/build.yml"):
                before = git("rev-parse", "HEAD")
                commit(path)
                commit("todo/" + before)
                self.assertFalse(build_scope.candidates("push", before, git))
            before = git("rev-parse", "HEAD")
            git("mv", "README.md", "todo/moved")
            git("commit", "-qm", "move into records")
            self.assertFalse(build_scope.candidates("push", before, git))
            first = git("rev-parse", "HEAD")
            commit("docs/reviews/second.md")
            self.assertEqual(proof(), first)
            git("switch", "-qc", "pending")
            commit("tests/test_clock.py")
            git("switch", "-q", "main")
            commit("todo/other.md")
            git("merge", "--no-ff", "-qm", "merge", "pending")
            merged = git("rev-parse", "HEAD")
            commit("docs/reviews/b.json")
            self.assertEqual(proof(), merged)
            self.assertFalse(build_scope.candidates("push", nxt, git))
            self.assertEqual(build_scope.candidates("push", merged, git), [merged])
