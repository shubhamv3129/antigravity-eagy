---
name: eagy-shield
description: "AgentShield security audit for repositories and Antigravity configurations. Use when auditing a project or `~/.gemini/config` for hardcoded secrets, exposed `.env` files, risky `hooks.json` commands, insecure `mcp_config.json` servers, or prompt-injection patterns."
---

# EAGY AgentShield Security Audit

Run deterministic static security checks across the active workspace and Antigravity plugin/MCP configurations, then layer expert threat analysis on any findings.

## Steps

1. **Run the Deterministic Scanner:**
   ```bash
   python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/shield_scan.py" --workspace .
   ```
   *(Pass `--no-global` to scan only the current repository, or `--json` for machine-readable output.)*
2. **Deep-Dive High/Critical Findings:**
   - If any `CRITICAL` or `HIGH` findings appear—or if the user asked for a full security audit—invoke `eagy-security-reviewer` via `invoke_subagent` with the scanner output to validate exploitability and produce exact remediation patches.
3. **Remediate Safely:**
   - Never print raw leaked credentials in chat output.
   - Offer concrete remediation steps (rotate keys, add `.env` to `.gitignore`, `chmod 600`, pin `npx` MCP versions, replace remote HTTP with HTTPS).
4. **Verify Remediation:**
   - Re-run `shield_scan.py` after fixes and report the updated score and grade.
