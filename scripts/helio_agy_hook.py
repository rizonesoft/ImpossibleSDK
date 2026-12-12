#!/usr/bin/env python3
"""Antigravity SessionStart / PreInvocation hook for Heliograph inbox messages.

Mirrors `.claude/settings.json`'s `helio hook claude` wiring while emitting
Antigravity's strict `injectSteps` -> `systemMessage` schema and injecting each
message ID at most once per conversation.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

MSG_LINE_RE = re.compile(r"^\|\s+([0-9]+-[0-9a-fA-F]+)\b")


def _safe_id(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value or "default")
    return cleaned[:80] or "default"


def _state_path(payload: dict) -> Path:
    conv = _safe_id(str(payload.get("conversationId") or os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "default"))
    art = payload.get("artifactDirectoryPath")
    if isinstance(art, str) and art.strip():
        base = Path(art) / "scratch"
    else:
        cwd = payload.get("cwd")
        base = (Path(cwd) if isinstance(cwd, str) and cwd.strip() else Path.cwd()) / "build"
    return base / f"helio_seen_{conv}.json"


def _load_seen(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return {str(x) for x in data}
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"helio_agy_hook: could not read {path}: {exc}\n")
    return set()


def _save_seen(path: Path, seen: set[str]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(sorted(seen)), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        sys.stderr.write(f"helio_agy_hook: could not write {path}: {exc}\n")


def _filter_unseen(raw_text: str, seen: set[str]) -> tuple[str, set[str]]:
    lines = raw_text.splitlines()
    if not lines:
        return "", set()
    kept_header: list[str] = []
    new_msgs: list[str] = []
    new_ids: set[str] = set()
    footer: list[str] = []
    in_msgs = False
    for line in lines:
        m = MSG_LINE_RE.match(line)
        if m:
            in_msgs = True
            mid = m.group(1)
            if mid not in seen:
                new_msgs.append(line)
                new_ids.add(mid)
            continue
        if not in_msgs:
            kept_header.append(line)
        else:
            footer.append(line)
    if new_msgs:
        return "\n".join(kept_header + new_msgs + footer).strip(), new_ids
    # If helio returned text without `| <id>` rows, surface it once if non-empty and not seen.
    if not in_msgs and raw_text.strip() and raw_text.strip() not in seen:
        return raw_text.strip(), {raw_text.strip()}
    return "", set()


def run_hook(payload: dict) -> dict:
    event = str(payload.get("hookEventName") or "")
    if event == "PreInvocation":
        inv = payload.get("invocationNum")
        if isinstance(inv, int) and inv != 0:
            return {}

    helio_bin = os.environ.get("HELIO_BIN") or shutil.which("helio")
    if not helio_bin:
        return {}

    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not cwd.strip():
        cwd = str(Path(__file__).resolve().parent.parent)
    conv_id = str(payload.get("conversationId") or os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "")
    claude_event = "SessionStart" if event == "SessionStart" else "UserPromptSubmit"
    hook_in = json.dumps({"session_id": conv_id, "cwd": cwd, "hook_event_name": claude_event}) + "\n"

    try:
        proc = subprocess.run(
            [helio_bin, "hook", "claude"],
            input=hook_in,
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return {}

    if proc.returncode != 0 or not proc.stdout.strip():
        return {}

    text = proc.stdout.strip()
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                hso = parsed.get("hookSpecificOutput")
                if isinstance(hso, dict) and isinstance(hso.get("additionalContext"), str):
                    text = hso["additionalContext"].strip()
        except ValueError as exc:
            sys.stderr.write(f"helio_agy_hook: non-JSON helio output: {exc}\n")

    state_file = _state_path(payload)
    seen = _load_seen(state_file)
    fresh, new_ids = _filter_unseen(text, seen)
    if not fresh:
        return {}
    _save_seen(state_file, seen | new_ids)
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": fresh,
                }
            }
        ]
    }


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except ValueError:
        payload = {}
    out = run_hook(payload)
    sys.stdout.write(json.dumps(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
