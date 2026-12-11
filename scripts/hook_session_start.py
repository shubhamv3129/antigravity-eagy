#!/usr/bin/env python3
"""Antigravity SessionStart hook: injects compact project memory & top instincts."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eagy_store  # noqa: E402


def build_brief(store: eagy_store.ProjectStore) -> str:
    cp = store.latest_checkpoint()
    instincts = store.top_instincts()
    always_brief = os.environ.get("EAGY_ALWAYS_BRIEF", "0").strip().lower() in {
        "1",
        "true",
        "yes",
    }

    if not cp and not instincts and not always_brief:
        return ""

    lines: list[str] = [
        f"<eagy_context project=\"{store.git_info['name']}\" id=\"{store.project_id}\">"
    ]
    branch = store.git_info.get("branch", "")
    if branch:
        lines.append(f"Git branch: {branch}")

    if cp:
        lines.append(f"Last checkpoint ({cp.get('created_at', '')}): {cp.get('summary', '')}")
        decisions = cp.get("decisions") or []
        if decisions:
            lines.append("Key decisions: " + "; ".join(decisions[:4]))
        next_steps = cp.get("next_steps") or []
        if next_steps:
            lines.append("Planned next steps: " + "; ".join(next_steps[:4]))

    if instincts:
        lines.append("Active learned instincts:")
        for inst in instincts:
            scope_tag = "global" if inst.get("scope") == "global" else "project"
            conf = inst.get("confidence", 0.5)
            lines.append(
                f"- [{scope_tag} {conf:.2f}] {inst.get('title')}: "
                f"when {inst.get('trigger')} -> {inst.get('guidance')}"
            )

    lines.append("</eagy_context>")
    return "\n".join(lines)


def main() -> int:
    if not eagy_store.hooks_enabled():
        sys.stdout.write("{}\n")
        return 0

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except Exception:
        sys.stdout.write("{}\n")
        return 0

    try:
        workspace = eagy_store.resolve_workspace(payload)
        store = eagy_store.ProjectStore(workspace)
        brief = build_brief(store)
        if not brief:
            sys.stdout.write("{}\n")
            return 0
        out = {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": brief,
                    }
                }
            ]
        }
        sys.stdout.write(json.dumps(out) + "\n")
    except Exception:
        # Fail open on SessionStart errors.
        sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
