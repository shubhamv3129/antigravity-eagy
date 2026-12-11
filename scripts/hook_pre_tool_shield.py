#!/usr/bin/env python3
"""Antigravity PreToolUse hook (AgentShield): deterministic safety & secret guardrails.

Strictly emits valid Antigravity PreToolUse protojson:
  {"decision": "allow" | "deny" | "ask" | "force_ask", "reason"?: "..."}
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eagy_store  # noqa: E402

# Catastrophic shell command patterns: (label, compiled regex)
_DANGEROUS_COMMANDS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Recursive deletion of root or home directory",
        re.compile(
            r"(?:^|[;&|]\s*)rm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(?:/(?:\s|$|\*)|~(?:/|\s|$)|\$HOME(?:/|\s|$))"
            r"|(?:^|[;&|]\s*)rm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s+(?:/(?:\s|$|\*)|~(?:/|\s|$)|\$HOME(?:/|\s|$))"
        ),
    ),
    (
        "Raw disk wipe / filesystem format",
        re.compile(r"\b(?:mkfs(?:\.[a-z0-9]+)?|wipefs)\b|\bdd\b[^\n]*\bof=/dev/(?:sd|nvme|hd|disk)"),
    ),
    (
        "Fork bomb",
        re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"),
    ),
    (
        "Remote script piped directly to shell",
        re.compile(r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"),
    ),
    (
        "Force-pushing to protected main/master branch",
        re.compile(
            r"\bgit\s+push\b[^\n]*(?:--force(?:-with-lease)?|\s-f\b)[^\n]*\b(?:main|master)\b"
            r"|\bgit\s+push\b[^\n]*\b(?:main|master)\b[^\n]*(?:--force(?:-with-lease)?|\s-f\b)"
        ),
    ),
    (
        "World-writable recursive chmod on root",
        re.compile(r"\bchmod\s+-R\s+777\s+/(?:\s|$)"),
    ),
]

_WRITE_TOOLS = {
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}

_SENSITIVE_FILENAMES = {
    "hooks.json",
    "mcp_config.json",
    ".mcp.json",
    ".env",
    ".env.local",
    ".env.production",
    ".env.prod",
    "id_rsa",
    "id_ed25519",
    "authorized_keys",
}


def _extract_target_path(args: dict[str, Any]) -> str:
    for key in ("Path", "TargetFile", "path", "file_path", "target_file"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _extract_written_text(args: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("Content", "Replacement", "CodeContent", "ReplacementContent", "content"):
        val = args.get(key)
        if isinstance(val, str):
            parts.append(val)
    for list_key in ("Edits", "ReplacementChunks"):
        items = args.get(list_key)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    for k in ("Replacement", "ReplacementContent"):
                        v = item.get(k)
                        if isinstance(v, str):
                            parts.append(v)
    return "\n".join(parts)


def _is_sensitive_config_path(path_str: str) -> bool:
    if not path_str:
        return False
    p = Path(path_str)
    name = p.name
    norm = path_str.replace("\\", "/")

    # Allow benign example templates without friction
    if name in {".env.example", ".env.template", ".env.sample"}:
        return False

    if name in _SENSITIVE_FILENAMES:
        return True
    if "/.github/workflows/" in norm and p.suffix in {".yml", ".yaml"}:
        return True
    if "/.ssh/" in norm:
        return True
    if norm.endswith("/.gemini/config/config.json"):
        return True
    return False


def evaluate(payload: dict[str, Any]) -> dict[str, Any]:
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}

    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args")
    if not isinstance(args, dict):
        args = {}

    block_decision = "force_ask" if eagy_store.shield_mode() == "warn" else "deny"

    # 1. Inspect shell commands
    if tool_name == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        for label, pattern in _DANGEROUS_COMMANDS:
            if pattern.search(cmd):
                return {
                    "decision": block_decision,
                    "reason": f"AgentShield blocked dangerous command ({label}). Review or set EAGY_SHIELD_MODE=warn to confirm manually.",
                }
        return {"decision": "allow"}

    # 2. Inspect file writes / edits
    if tool_name in _WRITE_TOOLS:
        target_path = _extract_target_path(args)
        content = _extract_written_text(args)

        # Check for live-looking hardcoded secrets
        findings = eagy_store.find_secrets(content)
        if findings:
            labels = ", ".join(sorted({lbl for lbl, _ in findings}))
            return {
                "decision": block_decision,
                "reason": (
                    f"AgentShield blocked writing suspected secret ({labels}) to "
                    f"{target_path or 'file'}. Use environment variables or a secret manager."
                ),
            }

        # Require explicit confirmation on sensitive config/workflow edits
        if _is_sensitive_config_path(target_path):
            return {
                "decision": "force_ask",
                "reason": f"AgentShield: modifying sensitive config file ({target_path}) requires explicit approval.",
            }

    return {"decision": "allow"}


def main() -> int:
    if not eagy_store.hooks_enabled():
        sys.stdout.write('{"decision":"allow"}\n')
        return 0

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        result = evaluate(payload)
        sys.stdout.write(json.dumps(result) + "\n")
    except Exception:
        # Fail open for user-installed hook errors so broken hooks never brick the session.
        sys.stdout.write('{"decision":"allow"}\n')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
