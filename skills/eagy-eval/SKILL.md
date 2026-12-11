---
name: eagy-eval
description: "Eval-Driven Development (EDD) workflow for AI agents, prompts, skills, and complex software features. Use when defining pass/fail capability & regression graders, measuring pass@k reliability, or verifying changes against an evaluation suite."
---

# EAGY Eval-Driven Development (EDD)

Treat prompts, agents, skills, and critical algorithms like production software: define measurable evals before iterating and track regressions empirically.

## Steps

1. **Define the Eval Spec (Before Tuning):**
   - **Capability Evals (3–5 cases):** New behaviors that should succeed after the change (positive cases + hard edge cases).
   - **Regression Evals (3–5 cases):** Existing behaviors that must NOT break.
   - **Grading Method:** Prefer deterministic code/assertion graders (exit codes, JSON schema, exact invariants, regex/AST checks) over subjective grading; use an independent subagent grader (`eagy-code-reviewer`) only for open-ended criteria with a strict rubric.
2. **Capture Baseline:**
   - Run the eval suite *before* editing and record exact baseline pass rate (`pass@1` and `pass@k` for non-deterministic LLM outputs).
3. **Iterate & Re-Measure:**
   - Apply one cohesive change at a time, re-run the exact same eval suite, and compare delta against baseline.
4. **Report Empirical Eval Table:**
   - Present a Markdown table of `Eval Case`, `Type (Capability/Regression)`, `Baseline`, `After`, and `Notes`.
   - Never claim an improvement without an observed pass-rate delta.
