---
name: eagy-tdd
description: "Strict Test-Driven Development (RED -> GREEN -> REFACTOR) workflow. Use when implementing new features, fixing bugs, or building critical logic test-first."
---

# EAGY TDD Workflow

Enforce empirical test-first engineering so every behavior is specified and verified.

## Steps

1. **Identify the Test Harness:**
   - Inspect the repo for its native test runner (`pytest`, `python3 -m unittest`, `vitest`, `jest`, `go test`, `cargo test`) and conventions.
2. **RED — Write Failing Tests First:**
   - Add focused tests covering normal behavior, boundary inputs, and error handling.
   - Run the test runner and **confirm the new test fails for the expected reason** (missing function, wrong return value, etc.—not a syntax/import typo).
3. **GREEN — Minimal Implementation:**
   - Implement the smallest clean change to make the tests pass.
   - Never hardcode fake outputs or weaken assertions.
   - For isolated feature modules, you may delegate the loop to the `eagy-tdd-guide` subagent via `invoke_subagent`.
4. **REFACTOR — Clean Up While Green:**
   - Simplify logic, remove duplication, and tighten types.
   - Re-run the full relevant test suite and report exact commands and counts.
5. **Handle Failures Surgically:**
   - If unexpected build/type/test failures arise, delegate root-cause repair to `eagy-build-resolver`.
