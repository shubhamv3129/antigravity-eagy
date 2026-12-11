---
name: eagy-verify
description: "Pre-commit and pre-PR verification gate. Use before claiming a task is done, committing, or opening a pull request to verify git diff hygiene, linters, typecheckers, tests, and secret scans."
---

# EAGY Verification Gate

Verify empirically—never assume a change is clean without running the checks.

## Verification Checklist

1. **Diff & Workspace Hygiene:**
   - Run `git status` and `git diff --stat`. Confirm no unintended files, debug leftovers (`print`/`console.log`), or untracked artifacts.
2. **Auto-Detect & Run Project Checks:**
   - **Python:** `pytest` / `python3 -m unittest`, plus `ruff check .` / `mypy .` if configured.
   - **TypeScript / JavaScript:** `npm test` (or `pnpm`/`yarn`), `tsc --noEmit`, and `eslint` / `lint` script if defined in `package.json`.
   - **Go:** `go test ./...` and `go vet ./...`.
   - **Rust:** `cargo test` and `cargo clippy`.
3. **Quick Secret & Config Sanity Check:**
   - Run AgentShield on the workspace:
     ```bash
     python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/shield_scan.py" --workspace . --no-global
     ```
4. **Report Empirical Results:**
   - Summarize every command executed, its exit code, pass/fail counts, and any blockers.
   - If any check fails, fix the root cause (or delegate to `eagy-build-resolver`) and re-run until green.
