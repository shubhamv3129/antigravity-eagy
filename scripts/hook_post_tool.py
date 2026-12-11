#!/usr/bin/env python3
"""Antigravity PostToolUse hook: secret redaction, edit/test tracking, and observation capture.

Strictly emits valid Antigravity PostToolUse protojson: {} or {"overwriteResult": "..."}.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eagy_store  # noqa: E402

_WRITE_TOOLS = {
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}

_SOURCE_EXTS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".rb",
    ".c",
    ".cc",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".swift",
    ".sh",
    ".sql",
    ".tf",
}

_TEST_CMD_RE = re.compile(
    r"\b(?:pytest|py\.test|unittest|npm\s+(?:run\s+)?test|pnpm\s+(?:run\s+)?test|"
    r"yarn\s+test|vitest|jest|mocha|go\s+test|cargo\s+test|mvn\s+test|gradle\s+test|"
    r"rspec|dotnet\s+test|tox|nox|ctest|playwright\s+test)\b",
    re.IGNORECASE,
)


def _extract_target_path(args: dict[str, Any]) -> str:
    for key in ("Path", "TargetFile", "path", "file_path", "target_file"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def process(payload: dict[str, Any]) -> dict[str, Any]:
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {}

    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args")
    if not isinstance(args, dict):
        args = {}

    conv_id = str(payload.get("conversationId") or "default")
    artifact_dir = str(payload.get("artifactDirectoryPath") or "")
    error_str = str(payload.get("error") or "")
    result_str = payload.get("result")

    workspace = eagy_store.resolve_workspace(payload)
    store = eagy_store.ProjectStore(workspace)
    state = store.load_session_state(conv_id, artifact_dir)
    state["tool_calls"] = int(state.get("tool_calls", 0)) + 1

    obs_target = ""
    obs_summary = ""

    if tool_name in _WRITE_TOOLS:
        target = _extract_target_path(args)
        obs_target = target
        ext = Path(target).suffix.lower() if target else ""
        if target and ext in _SOURCE_EXTS:
            edited = list(state.get("edited_source_files", []))
            if target not in edited:
                edited.append(target)
            state["edited_source_files"] = edited[-50:]
            state["edit_revision"] = int(state.get("edit_revision", 0)) + 1
            # Reset test counter for this fresh edit batch if needed only via edit_revision
        obs_summary = f"{tool_name} {Path(target).name}" if target else tool_name

    elif tool_name == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "").strip()
        obs_target = cmd[:160]
        if _TEST_CMD_RE.search(cmd):
            state["test_commands_run"] = int(state.get("test_commands_run", 0)) + 1
            state["last_test_ok"] = not bool(error_str)
            obs_summary = f"test: {cmd[:120]} ({'FAIL' if error_str else 'PASS'})"
        else:
            obs_summary = f"cmd: {cmd[:120]}"

    store.save_session_state(conv_id, state, artifact_dir)
    store.append_observation(
        {
            "conversation_id": conv_id,
            "event": "PostToolUse",
            "tool": tool_name,
            "target": eagy_store.redact_secrets(obs_target)[0][:200],
            "ok": not bool(error_str),
            "summary": obs_summary,
        }
    )

    # Redact secrets accidentally printed to stdout by run_command
    if tool_name == "run_command" and isinstance(result_str, str) and result_str:
        redacted, labels = eagy_store.redact_secrets(result_str)
        if labels:
            notice = (
                "\n[AgentShield: redacted suspected secret(s) from tool output: "
                + ", ".join(labels)
                + "]"
            )
            return {"overwriteResult": redacted + notice}

    return {}


def main() -> int:
    if not eagy_store.hooks_enabled():
        sys.stdout.write("{}\n")
        return 0

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        out = process(payload)
        sys.stdout.write(json.dumps(out) + "\n")
    except Exception:
        sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
