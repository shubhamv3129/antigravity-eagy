#!/usr/bin/env python3
"""Shared storage, project hashing, secret detection, and session state for antigravity-eagy.

Uses Python 3 standard library only so hooks run fast (<50ms) with zero external deps.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

# Placeholder markers that indicate a synthetic/example token rather than a live secret.
_PLACEHOLDER_MARKERS = (
    "example",
    "dummy",
    "placeholder",
    "your_",
    "your-",
    "changeme",
    "redacted",
    "fake",
    "test_key",
    "xxxx",
    "000000",
    "123456",
    "abcdef",
)

# Compiled secret patterns: (label, regex).
# Kept intentionally high-precision to prevent false positives on normal code.
_PEM_HEADER = "-----BEGIN " + "(?:RSA |EC |DSA |OPENSSH |PGP )?" + "PRIVATE KEY-----"
_GCP_SA_HEADER = r'"private_key"\s*:\s*"-----BEGIN ' + r'PRIVATE KEY-----'

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Private Key Block",
        re.compile(_PEM_HEADER + r"(?:\\n|\r?\n)[A-Za-z0-9+/=]{16,}"),
    ),
    (
        "GCP Service Account Private Key",
        re.compile(_GCP_SA_HEADER + r"(?:\\n|\r?\n)[A-Za-z0-9+/=]{16,}"),
    ),
    (
        "AWS Access Key ID",
        re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ),
    (
        "GitHub Token",
        re.compile(
            r"\b(?:ghp_[A-Za-z0-9]{36}|gho_[A-Za-z0-9]{36}|ghs_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,})\b"
        ),
    ),
    (
        "Google API Key",
        re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    ),
    (
        "Slack Token",
        re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{20,}\b"),
    ),
    (
        "OpenAI / Anthropic API Key",
        re.compile(
            r"\b(?:sk-proj-[A-Za-z0-9_-]{24,}|sk-ant-[A-Za-z0-9_-]{24,})\b"
        ),
    ),
    (
        "Stripe Live Secret Key",
        re.compile(r"\b(?:sk_live_|rk_live_)[0-9A-Za-z]{20,}\b"),
    ),
]


def utc_now_iso() -> str:
    return (
        _dt.datetime.now(_dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def hooks_enabled() -> bool:
    val = os.environ.get("EAGY_HOOKS_ENABLED", "1").strip().lower()
    return val not in {"0", "false", "no", "off"}


def shield_mode() -> str:
    val = os.environ.get("EAGY_SHIELD_MODE", "enforce").strip().lower()
    return "warn" if val == "warn" else "enforce"


def get_data_root() -> Path:
    env_dir = os.environ.get("PLUGIN_DATA", "").strip()
    if env_dir:
        root = Path(env_dir)
    else:
        root = (
            Path.home()
            / ".gemini"
            / "antigravity"
            / "plugin_data"
            / "antigravity-eagy"
        )
    root.mkdir(parents=True, exist_ok=True)
    return root


def _is_placeholder(match_text: str) -> bool:
    low = match_text.lower()
    if any(marker in low for marker in _PLACEHOLDER_MARKERS):
        return True
    # Repeated single char like AAAAAAAAAAAAAAAAAAAA
    alnum = re.sub(r"[^A-Za-z0-9]", "", match_text)
    if len(alnum) >= 12 and len(set(alnum.lower())) <= 3:
        return True
    return False


def find_secrets(text: str) -> list[tuple[str, str]]:
    """Return list of (label, masked_snippet) for detected live-looking secrets."""
    if not text:
        return []
    findings: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for label, pattern in SECRET_PATTERNS:
        for match in pattern.finditer(text):
            val = match.group(0)
            if _is_placeholder(val):
                continue
            masked = (
                val[:6] + "..." + val[-4:]
                if len(val) > 14
                else val[:4] + "..."
            )
            key = (label, masked)
            if key not in seen:
                seen.add(key)
                findings.append(key)
    return findings


def redact_secrets(text: str) -> tuple[str, list[str]]:
    """Replace live-looking secrets in text with redacted markers.

    Returns (redacted_text, list_of_labels_redacted).
    """
    if not text:
        return text, []
    redacted_labels: list[str] = []
    out = text
    for label, pattern in SECRET_PATTERNS:
        def _repl(m: re.Match[str], _label: str = label) -> str:
            val = m.group(0)
            if _is_placeholder(val):
                return val
            if _label not in redacted_labels:
                redacted_labels.append(_label)
            return f"[REDACTED:{_label}]"

        out = pattern.sub(_repl, out)
    return out, redacted_labels


def resolve_workspace(payload: dict[str, Any]) -> Path:
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        return Path(cwd).expanduser()
    ws_paths = payload.get("workspacePaths")
    if isinstance(ws_paths, list) and ws_paths:
        first = ws_paths[0]
        if isinstance(first, str) and first.strip():
            return Path(first).expanduser()
    return Path.cwd()


def detect_git_info(start_path: Path) -> dict[str, Any]:
    """Fast, subprocess-free git repo detection by walking .git files."""
    try:
        cur = start_path.resolve()
    except OSError:
        cur = start_path
    if cur.is_file():
        cur = cur.parent

    git_dir: Path | None = None
    repo_root: Path | None = None
    for candidate in (cur, *cur.parents):
        dot_git = candidate / ".git"
        if dot_git.is_dir():
            git_dir = dot_git
            repo_root = candidate
            break
        if dot_git.is_file():
            try:
                content = dot_git.read_text(encoding="utf-8", errors="ignore").strip()
                if content.startswith("gitdir:"):
                    rel = content[len("gitdir:") :].strip()
                    resolved = (candidate / rel).resolve()
                    if resolved.is_dir():
                        git_dir = resolved
                        repo_root = candidate
                        break
            except OSError:
                pass

    if not git_dir or not repo_root:
        return {
            "is_git": False,
            "root": str(cur),
            "name": cur.name or "workspace",
            "branch": "",
            "remote_url": "",
        }

    branch = ""
    head_file = git_dir / "HEAD"
    if head_file.is_file():
        try:
            head_txt = head_file.read_text(encoding="utf-8", errors="ignore").strip()
            if head_txt.startswith("ref: refs/heads/"):
                branch = head_txt[len("ref: refs/heads/") :]
            elif head_txt:
                branch = head_txt[:10]
        except OSError:
            pass

    remote_url = ""
    # Handle worktrees via commondir if present
    config_dir = git_dir
    commondir = git_dir / "commondir"
    if commondir.is_file():
        try:
            rel_common = commondir.read_text(encoding="utf-8", errors="ignore").strip()
            resolved_common = (git_dir / rel_common).resolve()
            if resolved_common.is_dir():
                config_dir = resolved_common
        except OSError:
            pass

    cfg_file = config_dir / "config"
    if cfg_file.is_file():
        try:
            in_origin = False
            for line in cfg_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if stripped.startswith("["):
                    in_origin = stripped == '[remote "origin"]'
                elif in_origin and stripped.startswith("url"):
                    parts = stripped.split("=", 1)
                    if len(parts) == 2:
                        remote_url = parts[1].strip()
                        break
        except OSError:
            pass

    return {
        "is_git": True,
        "root": str(repo_root),
        "name": repo_root.name or "repo",
        "branch": branch,
        "remote_url": remote_url,
    }


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip().lower()).strip("-")
    return slug[:32] or "project"


def project_id_for(workspace: Path) -> tuple[str, dict[str, Any]]:
    info = detect_git_info(workspace)
    key_source = info["remote_url"] or info["root"]
    digest = hashlib.sha256(key_source.encode("utf-8")).hexdigest()[:12]
    pid = f"{_slugify(info['name'])}-{digest}"
    return pid, info


def _read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class ProjectStore:
    """Manages project-isolated instincts, checkpoints, observations, and global instincts."""

    MAX_OBSERVATIONS = 500
    MAX_CHECKPOINTS = 25

    def __init__(self, workspace: Path, data_root: Path | None = None) -> None:
        self.workspace = workspace
        self.data_root = data_root or get_data_root()
        self.project_id, self.git_info = project_id_for(workspace)
        self.project_dir = self.data_root / "projects" / self.project_id
        self.global_dir = self.data_root / "global"
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self.global_dir.mkdir(parents=True, exist_ok=True)
        self._save_meta()

    def _save_meta(self) -> None:
        meta_path = self.project_dir / "meta.json"
        if not meta_path.exists():
            _write_json_atomic(
                meta_path,
                {
                    "project_id": self.project_id,
                    "name": self.git_info["name"],
                    "root": self.git_info["root"],
                    "remote_url": self.git_info["remote_url"],
                    "created_at": utc_now_iso(),
                },
            )

    @property
    def instincts_path(self) -> Path:
        return self.project_dir / "instincts.json"

    @property
    def global_instincts_path(self) -> Path:
        return self.global_dir / "instincts.json"

    @property
    def checkpoints_path(self) -> Path:
        return self.project_dir / "checkpoints.json"

    @property
    def observations_path(self) -> Path:
        return self.project_dir / "observations.jsonl"

    @property
    def last_auto_session_path(self) -> Path:
        return self.project_dir / "last_auto_session.json"

    # --- Instincts ---

    def load_instincts(self, scope: str = "project") -> list[dict[str, Any]]:
        path = self.global_instincts_path if scope == "global" else self.instincts_path
        data = _read_json(path, [])
        return data if isinstance(data, list) else []

    def save_instincts(self, instincts: list[dict[str, Any]], scope: str = "project") -> None:
        path = self.global_instincts_path if scope == "global" else self.instincts_path
        _write_json_atomic(path, instincts)

    def add_or_update_instinct(
        self,
        title: str,
        trigger: str,
        guidance: str,
        domain: str = "general",
        confidence: float = 0.5,
        scope: str = "project",
        source: str = "manual",
    ) -> dict[str, Any]:
        instincts = self.load_instincts(scope)
        slug = _slugify(title)
        now = utc_now_iso()
        clamped = round(max(0.1, min(0.95, float(confidence))), 2)

        for item in instincts:
            if item.get("id") == slug or item.get("title", "").lower() == title.lower():
                item["trigger"] = trigger or item.get("trigger", "")
                item["guidance"] = guidance or item.get("guidance", "")
                item["domain"] = domain or item.get("domain", "general")
                item["confidence"] = round(min(0.95, max(item.get("confidence", 0.5), clamped) + 0.05), 2)
                item["evidence_count"] = int(item.get("evidence_count", 1)) + 1
                item["updated_at"] = now
                sources = list(item.get("sources", []))
                if source and source not in sources:
                    sources.append(source)
                item["sources"] = sources[-10:]
                self.save_instincts(instincts, scope)
                return item

        entry = {
            "id": slug,
            "title": title.strip(),
            "trigger": trigger.strip(),
            "guidance": guidance.strip(),
            "domain": domain.strip() or "general",
            "confidence": clamped,
            "scope": scope,
            "evidence_count": 1,
            "created_at": now,
            "updated_at": now,
            "sources": [source] if source else [],
        }
        instincts.append(entry)
        self.save_instincts(instincts, scope)
        return entry

    def adjust_instinct_confidence(
        self, instinct_id: str, delta: float, scope: str = "project"
    ) -> dict[str, Any] | None:
        instincts = self.load_instincts(scope)
        for item in instincts:
            if item.get("id") == instinct_id:
                new_conf = round(max(0.05, min(0.95, float(item.get("confidence", 0.5)) + delta)), 2)
                item["confidence"] = new_conf
                if delta > 0:
                    item["evidence_count"] = int(item.get("evidence_count", 1)) + 1
                item["updated_at"] = utc_now_iso()
                self.save_instincts(instincts, scope)
                return item
        return None

    def promote_instinct(self, instinct_id: str) -> dict[str, Any] | None:
        proj = self.load_instincts("project")
        target = next((i for i in proj if i.get("id") == instinct_id), None)
        if not target:
            return None
        return self.add_or_update_instinct(
            title=target["title"],
            trigger=target["trigger"],
            guidance=target["guidance"],
            domain=target.get("domain", "general"),
            confidence=max(0.7, float(target.get("confidence", 0.7))),
            scope="global",
            source=f"promoted:{self.project_id}",
        )

    def prune_instincts(self, min_confidence: float = 0.25, scope: str = "project") -> int:
        instincts = self.load_instincts(scope)
        kept = [i for i in instincts if float(i.get("confidence", 0.0)) >= min_confidence]
        removed = len(instincts) - len(kept)
        if removed:
            self.save_instincts(kept, scope)
        return removed

    def top_instincts(
        self, min_project_conf: float = 0.6, min_global_conf: float = 0.7, limit: int = 8
    ) -> list[dict[str, Any]]:
        proj = [
            i for i in self.load_instincts("project") if float(i.get("confidence", 0)) >= min_project_conf
        ]
        glob = [
            i for i in self.load_instincts("global") if float(i.get("confidence", 0)) >= min_global_conf
        ]
        proj.sort(key=lambda x: (-float(x.get("confidence", 0)), -int(x.get("evidence_count", 0))))
        glob.sort(key=lambda x: (-float(x.get("confidence", 0)), -int(x.get("evidence_count", 0))))
        seen: set[str] = set()
        merged: list[dict[str, Any]] = []
        for item in proj[:5] + glob[:3]:
            if item.get("id") not in seen:
                seen.add(item["id"])
                merged.append(item)
        return merged[:limit]

    # --- Checkpoints ---

    def load_checkpoints(self) -> list[dict[str, Any]]:
        data = _read_json(self.checkpoints_path, [])
        return data if isinstance(data, list) else []

    def save_checkpoint(
        self,
        summary: str,
        decisions: list[str] | None = None,
        next_steps: list[str] | None = None,
        modified_files: list[str] | None = None,
        conversation_id: str = "",
    ) -> dict[str, Any]:
        checkpoints = self.load_checkpoints()
        now = utc_now_iso()
        entry = {
            "id": f"cp-{now.replace(':', '').replace('-', '')}",
            "created_at": now,
            "branch": self.git_info.get("branch", ""),
            "summary": redact_secrets(summary.strip())[0],
            "decisions": [redact_secrets(d.strip())[0] for d in (decisions or []) if d.strip()],
            "next_steps": [redact_secrets(n.strip())[0] for n in (next_steps or []) if n.strip()],
            "modified_files": list(modified_files or [])[:30],
            "conversation_id": conversation_id,
        }
        checkpoints.append(entry)
        checkpoints = checkpoints[-self.MAX_CHECKPOINTS :]
        _write_json_atomic(self.checkpoints_path, checkpoints)
        return entry

    def latest_checkpoint(self) -> dict[str, Any] | None:
        cps = self.load_checkpoints()
        return cps[-1] if cps else None

    # --- Observations ---

    def append_observation(self, record: dict[str, Any]) -> None:
        clean = dict(record)
        clean.setdefault("ts", utc_now_iso())
        if "summary" in clean and isinstance(clean["summary"], str):
            clean["summary"] = redact_secrets(clean["summary"])[0][:300]
        self.observations_path.parent.mkdir(parents=True, exist_ok=True)
        with self.observations_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(clean, separators=(",", ":")) + "\n")
        # Lightweight cap check
        try:
            if self.observations_path.stat().st_size > 200_000:
                lines = self.observations_path.read_text(encoding="utf-8", errors="ignore").splitlines()
                trimmed = lines[-self.MAX_OBSERVATIONS :]
                tmp = self.observations_path.with_suffix(".jsonl.tmp")
                tmp.write_text("\n".join(trimmed) + "\n", encoding="utf-8")
                os.replace(tmp, self.observations_path)
        except OSError:
            pass

    def recent_observations(self, limit: int = 30) -> list[dict[str, Any]]:
        if not self.observations_path.is_file():
            return []
        lines = self.observations_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        out: list[dict[str, Any]] = []
        for line in lines[-limit:]:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    # --- Per-Conversation Ephemeral State ---

    def session_state_path(self, conversation_id: str, artifact_dir: str = "") -> Path:
        safe_id = re.sub(r"[^a-zA-Z0-9._-]+", "_", conversation_id or "default")
        if artifact_dir:
            p = Path(artifact_dir) / "scratch" / ".eagy_session_state.json"
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                return p
            except OSError:
                pass
        p = self.data_root / "sessions" / f"{safe_id}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def load_session_state(self, conversation_id: str, artifact_dir: str = "") -> dict[str, Any]:
        path = self.session_state_path(conversation_id, artifact_dir)
        default = {
            "conversation_id": conversation_id,
            "edited_source_files": [],
            "test_commands_run": 0,
            "last_test_ok": None,
            "edit_revision": 0,
            "nudged_revision": -1,
            "tool_calls": 0,
        }
        data = _read_json(path, default)
        if not isinstance(data, dict):
            return default
        for k, v in default.items():
            data.setdefault(k, v)
        return data

    def save_session_state(
        self, conversation_id: str, state: dict[str, Any], artifact_dir: str = ""
    ) -> None:
        path = self.session_state_path(conversation_id, artifact_dir)
        _write_json_atomic(path, state)
