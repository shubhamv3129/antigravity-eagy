# `antigravity-eagy` — Native Engineering Harness for Antigravity

A native Antigravity plugin inspired by [`affaan-m/ECC`](https://github.com/affaan-m/ecc), built from the ground up for Antigravity's plugin, Markdown subagent, progressive-disclosure skill, and protojson lifecycle hook architecture.

```text
plan -> test -> implement -> review -> verify -> remember -> improve
```

> Optimize the context window. Persist everything else.

## What's Included

### 1. Core Engineering Loop (7 Subagents + 8 Skills + Lean Rules)
- **Rules (`rules/AGENTS.md`):** Lean (<4 KB) always-on invariants for research-first engineering, test-first development, security hygiene, and context discipline.
- **7 Native Markdown Subagents (`agents/`):**
  | Subagent | Model | Access | Role |
  | :--- | :--- | :--- | :--- |
  | `eagy-planner` | `pro` | Read-only | File-by-file phased implementation plans |
  | `eagy-architect` | `pro` | Read-only | System design, API/data contracts, ADRs |
  | `eagy-tdd-guide` | `flash` | Read/Write/Run | Strict RED -> GREEN -> REFACTOR builder |
  | `eagy-code-reviewer` | `pro` | Read-only | Independent fresh-context diff & quality review |
  | `eagy-security-reviewer` | `pro` | Read-only | OWASP, secrets, injection, IAM/GCP security audit |
  | `eagy-build-resolver` | `flash` | Read/Write/Run | Surgical root-cause build/type/test fixer |
  | `eagy-refactor-cleaner` | `flash` | Read/Write/Run | Behavior-preserving cleanup & dead-code removal |
- **8 Progressive-Disclosure Skills (`skills/` — `0` tokens at rest):**
  - `eagy-plan` — Plan-before-code workflow (`eagy-planner` / `eagy-architect`)
  - `eagy-tdd` — Strict Red -> Green -> Refactor TDD loop
  - `eagy-review` — Parallel code + security dual review
  - `eagy-verify` — Pre-commit / pre-PR verification gate (diff, tests, linters, secret scan)
  - `eagy-shield` — AgentShield security audit (`shield_scan.py` + `eagy-security-reviewer`)
  - `eagy-learn` — Continuous learning: inspect observations, manage instincts, evolve skills
  - `eagy-checkpoint` — Save & restore compact per-project session checkpoints
  - `eagy-eval` — Eval-driven development (capability + regression grading)

### 2. Deterministic Hooks & AgentShield (`hooks.json` + zero-dependency Python 3)
All hooks run with `python3 -I` (stdlib only, no external dependencies, ~20–40ms per call):
- **`SessionStart` (`hook_session_start.py`):** Injects a compact `<eagy_context>` brief (git branch, latest checkpoint, top instincts) when present; emits `{}` with zero token overhead on untouched repos.
- **`PreToolUse` (`hook_pre_tool_shield.py`):**
  - Blocks (`deny`) catastrophic shell commands (`rm -rf /`, `curl | bash`, `git push --force main`, raw disk wipes, fork bombs).
  - Blocks (`deny`) writing live-looking secrets/private keys into files.
  - Prompts (`force_ask`) on edits to sensitive configs (`.env`, `hooks.json`, `mcp_config.json`, `.github/workflows/*.yml`).
- **`PostToolUse` (`hook_post_tool.py`):**
  - Redacts accidentally printed secrets from `run_command` output via `overwriteResult`.
  - Tracks modified source files and test runs per session.
  - Logs compact sanitized observations to `$PLUGIN_DATA/projects/<project-hash>/observations.jsonl`.
- **`Stop` (`hook_stop_verify.py`):**
  - Writes a lightweight `last_auto_session.json` snapshot.
  - Nudges once (`decision: "continue"`) if source files were modified without running tests, strictly guarded by `continuationActive` and edit revision so it never loops.

### 3. Continuous Learning & Session Memory (`scripts/instinct_cli.py`)
State lives in `$PLUGIN_DATA` (defaulting to `~/.gemini/antigravity/plugin_data/antigravity-eagy`) and is isolated per project via a SHA-256 hash of `git remote origin` (or workspace path):

```bash
# View project memory & instinct status
python3 -I ~/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py --workspace . status

# Add an atomic project instinct
python3 -I ~/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py --workspace . add \
  --title "Use uv run pytest" \
  --trigger "running Python tests" \
  --guidance "Run tests via uv run pytest instead of global pytest" \
  --domain testing --confidence 0.65

# Promote a proven project instinct to global scope
python3 -I ~/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py --workspace . promote --id use-uv-run-pytest

# Evolve high-confidence instincts into a draft SKILL.md
python3 -I ~/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py --workspace . evolve --domain testing

# Run AgentShield security scan
python3 -I ~/.gemini/config/plugins/antigravity-eagy/scripts/shield_scan.py --workspace .
```

## Runtime Controls (Environment Variables)

| Variable | Values | Default | Effect |
| :--- | :--- | :--- | :--- |
| `EAGY_HOOKS_ENABLED` | `1` / `0` | `1` | Master kill switch for all `antigravity-eagy` hooks |
| `EAGY_SHIELD_MODE` | `enforce` / `warn` | `enforce` | `enforce` denies critical blocks; `warn` downgrades to `force_ask` |
| `EAGY_STOP_VERIFY` | `1` / `0` | `1` | Enables/disables the one-time Stop verification nudge |
| `EAGY_ALWAYS_BRIEF` | `1` / `0` | `0` | Force-inject `<eagy_context>` even on brand-new projects |

## Installation & Testing

Symlink this repository into your Antigravity plugins directory:
```bash
ln -s /path/to/antigravity-eagy ~/.gemini/config/plugins/antigravity-eagy
agy plugin validate ~/.gemini/config/plugins/antigravity-eagy
```

Run the automated test suite:
```bash
python3 -m unittest discover -s tests -v
```
