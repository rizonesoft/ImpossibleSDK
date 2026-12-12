"""Tests for Heliograph Antigravity hook wiring and process-plan inbox rules."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HOOK_SCRIPT = ROOT / "scripts" / "helio_agy_hook.py"


class HelioAgyHookTests(unittest.TestCase):
    def test_hooks_json_and_process_plan_skills(self) -> None:
        hooks = json.loads((ROOT / ".agents" / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("campaign-guard", hooks)
        self.assertIn("helio-inbox", hooks)
        hi = hooks["helio-inbox"]
        self.assertIn("SessionStart", hi)
        self.assertIn("PreInvocation", hi)
        for ev in ("SessionStart", "PreInvocation"):
            self.assertTrue(any("helio_agy_hook.py" in h.get("command", "") for h in hi[ev]))

        for agent_dir in (".agents", ".claude", ".codex"):
            skill = (ROOT / agent_dir / "skills" / "process-plan" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("every open request or handoff addressed to `impossible/apps`", skill)
            self.assertIn("Subjects are labels, never filters.", skill)
            self.assertNotIn("whose subject starts with `SDK need:`", skill)

    def test_hook_injects_new_messages_once_and_skips_mid_turn_invocations(self) -> None:
        with tempfile.TemporaryDirectory(prefix="helio_hook_test_") as td:
            tdp = Path(td)
            state_file = tdp / "inbox.txt"
            state_file.write_text(
                "Heliograph, messages for impossible/apps.\n"
                "=== BEGIN HELIOGRAPH MESSAGES ===\n"
                "| 1797086525122353-2c5e35  2026-12-12T14:42:05Z  impossible/main to impossible/apps  request open: First request\n"
                "=== END HELIOGRAPH MESSAGES ===\n",
                encoding="utf-8",
            )
            fake_helio = tdp / "fake_helio.sh"
            fake_helio.write_text(
                "#!/bin/sh\n"
                f'cat "{state_file}"\n',
                encoding="utf-8",
            )
            fake_helio.chmod(fake_helio.stat().st_mode | stat.S_IXUSR)

            env = dict(os.environ)
            env["HELIO_BIN"] = str(fake_helio)
            art_dir = str(tdp / "art")

            def invoke(payload: dict) -> dict:
                r = subprocess.run(
                    [sys.executable, str(HOOK_SCRIPT)],
                    input=json.dumps(payload),
                    capture_output=True,
                    text=True,
                    env=env,
                    timeout=10,
                )
                self.assertEqual(r.returncode, 0, r.stderr)
                return json.loads(r.stdout)

            # 1. SessionStart injects the first message in strict Antigravity schema.
            out1 = invoke({
                "conversationId": "conv-1",
                "hookEventName": "SessionStart",
                "cwd": str(ROOT),
                "artifactDirectoryPath": art_dir,
            })
            self.assertIn("injectSteps", out1)
            msg1 = out1["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("1797086525122353-2c5e35", msg1)

            # 2. PreInvocation with invocationNum=0 and no new messages returns {}.
            out2 = invoke({
                "conversationId": "conv-1",
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "cwd": str(ROOT),
                "artifactDirectoryPath": art_dir,
            })
            self.assertEqual(out2, {})

            # 3. A new message arrives: PreInvocation invocationNum=1 skips it, invocationNum=0 injects ONLY the new one.
            state_file.write_text(
                "Heliograph, messages for impossible/apps.\n"
                "=== BEGIN HELIOGRAPH MESSAGES ===\n"
                "| 1797086525122353-2c5e35  2026-12-12T14:42:05Z  impossible/main to impossible/apps  request open: First request\n"
                "| 1797092107109368-812330  2026-12-12T16:15:07Z  impossible/main to impossible/apps  request open: Second request\n"
                "=== END HELIOGRAPH MESSAGES ===\n",
                encoding="utf-8",
            )
            out_mid = invoke({
                "conversationId": "conv-1",
                "hookEventName": "PreInvocation",
                "invocationNum": 1,
                "cwd": str(ROOT),
                "artifactDirectoryPath": art_dir,
            })
            self.assertEqual(out_mid, {})

            out3 = invoke({
                "conversationId": "conv-1",
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "cwd": str(ROOT),
                "artifactDirectoryPath": art_dir,
            })
            msg3 = out3["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertNotIn("1797086525122353-2c5e35", msg3)
            self.assertIn("1797092107109368-812330", msg3)


if __name__ == "__main__":
    unittest.main()
