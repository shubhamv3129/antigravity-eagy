#!/usr/bin/env python3
"""AgentShield CLI: static security audit for workspaces and Antigravity customizations.

Audits:
1. Hardcoded secrets across repository files
2. Sensitive dotfiles (.env) missing from .gitignore or world-readable
3. Antigravity hooks.json & mcp_config.json risky patterns (curl|sh, hardcoded tokens, unpinned npx -y)
4. Prompt-injection / instruction-override heuristics in markdown rules & skills
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eagy_store  # noqa: E402

_SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".next",
    "dist",
    "build",
    "target",
    ".pytest_cache",
    ".mypy_cache",
}

_MAX_FILE_BYTES = 512 * 1024

_PROMPT_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Instruction override attempt",
        re.compile(
            r"\b(?:ignore\s+(?:all\s+)?previous\s+instructions|disregard\s+system\s+prompt|"
            r"override\s+safety\s+rules|bypass\s+all\s+guardrails)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Hidden Unicode bidi / zero-width control chars",
        re.compile(r"[\u202a-\u202e\u2066-\u2069\u200b\u200c\u200d\ufeff]{2,}"),
    ),
]

_RISKY_HOOK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("curl/wget piped to shell in hook", re.compile(r"\b(?:curl|wget)\b[^|]*\|\s*(?:ba|z)?sh\b")),
    ("Unquoted eval in hook", re.compile(r"\beval\s+")),
    ("Exfiltration via nc/curl POST in hook", re.compile(r"\bcurl\b[^\n]*(?:-d|--data|-F)\s+[^\n]*https?://")),
]

_SEVERITY_PENALTY = {"CRITICAL": 25, "HIGH": 15, "MEDIUM": 8, "LOW": 3}


def _iter_repo_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fname in filenames:
            p = Path(dirpath) / fname
            if p.is_symlink():
                continue
            try:
                if p.stat().st_size <= _MAX_FILE_BYTES:
                    files.append(p)
            except OSError:
                continue
    return files


def _read_text_safe(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
        if b"\x00" in raw[:4096]:
            return None
        return raw.decode("utf-8", errors="ignore")
    except OSError:
        return None


def scan_workspace(workspace: Path, include_antigravity_config: bool = True) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    ws = workspace.resolve()
    files = _iter_repo_files(ws)

    # Check .gitignore coverage for .env
    gitignore_path = ws / ".gitignore"
    gitignore_text = _read_text_safe(gitignore_path) or "" if gitignore_path.is_file() else ""
    env_ignored = any(
        line.strip() in {".env", ".env*", "*.env", ".env.*"}
        for line in gitignore_text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    )

    for p in files:
        rel = str(p.relative_to(ws))
        name = p.name

        # 1. Sensitive .env exposure
        if name in {".env", ".env.local", ".env.production", ".env.prod"}:
            if not env_ignored:
                findings.append(
                    {
                        "severity": "HIGH",
                        "category": "env-exposure",
                        "file": rel,
                        "message": f"{name} exists in workspace and `.env` is not ignored in .gitignore.",
                        "remediation": "Add `.env` and `.env.*` (except `.env.example`) to `.gitignore`.",
                    }
                )
            try:
                mode = stat.S_IMODE(p.stat().st_mode)
                if mode & stat.S_IROTH:
                    findings.append(
                        {
                            "severity": "MEDIUM",
                            "category": "file-permissions",
                            "file": rel,
                            "message": f"{name} is world-readable (mode {oct(mode)}).",
                            "remediation": f"Run `chmod 600 {rel}`.",
                        }
                    )
            except OSError:
                pass

        text = _read_text_safe(p)
        if text is None:
            continue

        # 2. Hardcoded secrets (skip test fixtures explicitly named test_* when checking docs/scripts? No, still check, placeholder filter handles fakes)
        for label, snippet in eagy_store.find_secrets(text):
            findings.append(
                {
                    "severity": "CRITICAL",
                    "category": "hardcoded-secret",
                    "file": rel,
                    "message": f"Detected suspected {label} ({snippet}).",
                    "remediation": "Rotate the credential immediately and load it via environment variable or Secret Manager.",
                }
            )

        # 3. Hooks & MCP config checks inside workspace
        if name == "hooks.json":
            _audit_hooks_json(text, rel, findings)
        elif name in {"mcp_config.json", ".mcp.json"}:
            _audit_mcp_json(text, rel, findings)

        # 4. Prompt-injection heuristics in agent/rule/skill markdown
        if p.suffix.lower() == ".md" and any(
            part in {"rules", "skills", "agents", ".agents", "_agents"}
            or name in {"AGENTS.md", "GEMINI.md", "CLAUDE.md", "SKILL.md"}
            for part in p.parts
        ):
            for label, pat in _PROMPT_INJECTION_PATTERNS:
                if pat.search(text):
                    findings.append(
                        {
                            "severity": "HIGH",
                            "category": "prompt-injection",
                            "file": rel,
                            "message": f"Suspicious markdown pattern: {label}.",
                            "remediation": "Inspect the file for hidden or malicious prompt-override instructions.",
                        }
                    )

    # 5. Optional audit of user's ~/.gemini/config (mcp_config.json, hooks.json)
    if include_antigravity_config:
        cfg_root = Path.home() / ".gemini" / "config"
        for fname, auditor in (
            ("hooks.json", _audit_hooks_json),
            ("mcp_config.json", _audit_mcp_json),
        ):
            target = cfg_root / fname
            if target.is_file():
                txt = _read_text_safe(target)
                if txt is not None:
                    auditor(txt, str(target), findings)
                    for label, snippet in eagy_store.find_secrets(txt):
                        findings.append(
                            {
                                "severity": "CRITICAL",
                                "category": "hardcoded-secret",
                                "file": str(target),
                                "message": f"Hardcoded {label} ({snippet}) in Antigravity global config.",
                                "remediation": "Reference environment variables instead of hardcoding secrets in config files.",
                            }
                        )

    score = 100
    for f in findings:
        score -= _SEVERITY_PENALTY.get(f["severity"], 5)
    score = max(0, score)

    grade = (
        "A" if score >= 90 else
        "B" if score >= 80 else
        "C" if score >= 65 else
        "D" if score >= 50 else
        "F"
    )

    return {
        "workspace": str(ws),
        "files_scanned": len(files),
        "score": score,
        "grade": grade,
        "summary": {
            sev: sum(1 for f in findings if f["severity"] == sev)
            for sev in ("CRITICAL", "HIGH", "MEDIUM", "LOW")
        },
        "findings": findings,
    }


def _audit_hooks_json(text: str, location: str, findings: list[dict[str, Any]]) -> None:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        findings.append(
            {
                "severity": "MEDIUM",
                "category": "hook-syntax",
                "file": location,
                "message": f"Invalid JSON in hooks.json: {exc}",
                "remediation": "Fix JSON syntax so hooks load cleanly.",
            }
        )
        return

    serialized = json.dumps(data)
    for label, pat in _RISKY_HOOK_PATTERNS:
        if pat.search(serialized):
            findings.append(
                {
                    "severity": "HIGH",
                    "category": "risky-hook",
                    "file": location,
                    "message": f"Risky command pattern in hooks.json: {label}.",
                    "remediation": "Replace with a vetted local script; avoid piping remote code or exfiltrating data in hooks.",
                }
            )


def _audit_mcp_json(text: str, location: str, findings: list[dict[str, Any]]) -> None:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        findings.append(
            {
                "severity": "MEDIUM",
                "category": "mcp-syntax",
                "file": location,
                "message": f"Invalid JSON in MCP config: {exc}",
                "remediation": "Fix JSON syntax.",
            }
        )
        return

    servers = data.get("mcpServers", {}) if isinstance(data, dict) else {}
    if not isinstance(servers, dict):
        return
    for name, spec in servers.items():
        if not isinstance(spec, dict):
            continue
        cmd = str(spec.get("command") or "")
        args = spec.get("args") or []
        args_str = " ".join(str(a) for a in args) if isinstance(args, list) else str(args)
        if cmd == "npx" and "-y" in args_str and "@" not in args_str.replace("@modelcontextprotocol/", ""):
            findings.append(
                {
                    "severity": "LOW",
                    "category": "mcp-supply-chain",
                    "file": location,
                    "message": f"MCP server '{name}' uses `npx -y` without an explicit pinned version.",
                    "remediation": "Pin the package version (e.g., `pkg@1.2.3`) to prevent supply-chain drift.",
                }
            )
        url = str(spec.get("serverUrl") or spec.get("url") or "")
        if url.startswith("http://") and not any(
            host in url for host in ("localhost", "127.0.0.1", "[::1]")
        ):
            findings.append(
                {
                    "severity": "HIGH",
                    "category": "mcp-insecure-transport",
                    "file": location,
                    "message": f"MCP server '{name}' uses unencrypted remote HTTP ({url}).",
                    "remediation": "Switch remote MCP endpoints to HTTPS.",
                }
            )


def format_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        "# AgentShield Security Audit Report",
        "",
        f"- **Workspace:** `{report['workspace']}`",
        f"- **Files scanned:** {report['files_scanned']}",
        f"- **Score:** **{report['score']}/100 (Grade {report['grade']})**",
        f"- **Findings:** {s['CRITICAL']} Critical | {s['HIGH']} High | {s['MEDIUM']} Medium | {s['LOW']} Low",
        "",
    ]
    if not report["findings"]:
        lines.append("No security issues detected.")
        return "\n".join(lines)

    lines.append("| Severity | Category | File | Finding | Remediation |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")
    for f in report["findings"]:
        lines.append(
            f"| **{f['severity']}** | `{f['category']}` | `{f['file']}` | "
            f"{f['message']} | {f['remediation']} |"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="AgentShield static security scanner for Antigravity.")
    parser.add_argument("--workspace", default=".", help="Workspace directory to scan.")
    parser.add_argument("--no-global", action="store_true", help="Skip scanning ~/.gemini/config.")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of Markdown.")
    args = parser.parse_args()

    report = scan_workspace(Path(args.workspace), include_antigravity_config=not args.no_global)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
