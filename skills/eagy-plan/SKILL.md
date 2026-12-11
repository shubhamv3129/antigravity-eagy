---
name: eagy-plan
description: "Research-first, plan-before-code workflow. Use when starting a complex feature, multi-file refactor, migration, or architecture change so `eagy-planner` (and optionally `eagy-architect`) builds an implementation plan before editing code."
---

# EAGY Plan-Before-Code Workflow

Create a grounded, phased implementation plan before modifying code.

## Steps

1. **Delegate Read-Only Discovery & Planning:**
   - Invoke the `eagy-planner` subagent via `invoke_subagent` with the user's goal, workspace path, and any constraints.
   - If the change involves major API/data model decisions, new cloud services, or cross-service boundaries, also invoke `eagy-architect` in parallel for an ADR.
2. **Synthesize & Check Open Questions:**
   - Review the subagent's plan against actual files in the workspace.
   - Surface any ambiguous requirements or tradeoffs to the user via `ask_question` before proceeding.
3. **Confirm & Hand Off to Execution:**
   - Present the concise file-by-file plan, test commands, and risk list.
   - Once approved, execute phase-by-phase (preferring `eagy-tdd` for implementation, `eagy-review` for review, and `eagy-verify` before finishing).
