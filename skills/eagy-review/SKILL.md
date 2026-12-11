---
name: eagy-review
description: "Independent fresh-context dual review combining `eagy-code-reviewer` and `eagy-security-reviewer`. Use before committing, opening a PR, or finishing any non-trivial code change."
---

# EAGY Fresh-Context Dual Review

Avoid confirmation bias by reviewing changes from clean, isolated subagent contexts.

## Steps

1. **Gather Diff Scope:**
   - Run `git status` and `git diff --stat` (or `git diff main...HEAD --stat`) to determine the exact changed files.
2. **Spawn Independent Reviewers in Parallel:**
   - Invoke `eagy-code-reviewer` via `invoke_subagent` (Role: `Code Reviewer`) to inspect the diff for correctness, edge cases, API contracts, and test coverage.
   - Invoke `eagy-security-reviewer` via `invoke_subagent` (Role: `Security Auditor`) to audit the same diff for secrets, injection, auth/IAM flaws, and unsafe dependencies.
3. **Triage & Consolidate Findings:**
   - Deduplicate findings and present a unified severity table (`CRITICAL`, `HIGH`, `MEDIUM`, `NIT`).
   - Fix all `CRITICAL` and `HIGH` issues before declaring work complete, then re-run `eagy-verify`.
