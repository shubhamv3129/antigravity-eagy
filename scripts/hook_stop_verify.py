#!/usr/bin/env python3
"""Antigravity Stop hook: lightweight session snapshot & anti-loop verification gate.

Strictly emits valid Antigravity Stop protojson: {} or {"decision": "continue", "reason": "..."}.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eagy_store  # noqa: E402


def _stop_verify_enabled() -> bool:
    val = os.environ.get("EAGY_STOP_VERIFY", "1").strip().lower()
    return val not in {"0", "false", "no", "off"}


def evaluate(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "default")
    artifact_dir = str(payload.get("artifactDirectoryPath") or "")
    term_reason = str(payload.get("terminationReason") or "")
    continuation_active = bool(payload.get("continuationActive", False))

    workspace = eagy_store.resolve_workspace(payload)
    store = eagy_store.ProjectStore(workspace)
    state = store.load_session_state(conv_id, artifact_dir)

    edited = list(state.get("edited_source_files") or [])
    tests_run = int(state.get("test_commands_run", 0))
    edit_rev = int(state.get("edit_revision", 0))
    nudged_rev = int(state.get("nudged_revision", -1))

    # Always write a lightweight auto-session snapshot if any work happened
    if edited or int(state.get("tool_calls", 0)) > 0:
        eagy_store._write_json_atomic(
            store.last_auto_session_path,
            {
                "updated_at": eagy_store.utc_now_iso(),
                "conversation_id": conv_id,
                "branch": store.git_info.get("branch", ""),
                "edited_source_files": edited,
                "test_commands_run": tests_run,
                "last_test_ok": state.get("last_test_ok"),
                "termination_reason": term_reason,
            },
        )

    # Anti-loop guards: never continue if disabled, not a normal finish,
    # already inside a Stop continuation, no source edits, tests already ran,
    # or already nudged for this edit revision.
    if not _stop_verify_enabled():
        return {}
    if term_reason != "NO_TOOL_CALL":
        return {}
    if continuation_active:
        return {}
    if not edited or tests_run > 0:
        return {}
    if nudged_rev >= edit_rev:
        return {}

    state["nudged_revision"] = edit_rev
    store.save_session_state(conv_id, state, artifact_dir)

    sample = ", ".join(Path(f).name for f in edited[:5])
    if len(edited) > 5:
        sample += f" (+{len(edited) - 5} more)"

    return {
        "decision": "continue",
        "reason": (
            f"EAGY Verification Gate: You modified {len(edited)} source file(s) "
            f"({sample}) without running tests in this session. Please run the "
            "relevant test/verification command (or briefly explain why tests are "
            "not applicable) before concluding."
        ),
    }


def main() -> int:
    if not eagy_store.hooks_enabled():
        sys.stdout.write("{}\n")
        return 0

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        out = evaluate(payload)
        sys.stdout.write(json.dumps(out) + "\n")
    except Exception:
        sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
