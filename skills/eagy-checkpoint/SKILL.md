---
name: eagy-checkpoint
description: "Save or restore compact per-project session memory checkpoints. Use before ending a long coding session, switching branches/tasks, or compacting context so the next session automatically resumes via the `SessionStart` hook."
---

# EAGY Session Memory Checkpoints

Persist concise, high-signal session state per repository (isolated by git remote/workspace hash) so fresh sessions pick up immediately without re-explaining context.

## Save a Checkpoint

Gather the current summary, key architectural decisions, next steps, and modified files (`git status --short`), then run:

```bash
python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py" --workspace . checkpoint-save \
  --summary "Implemented OAuth callback handler and unit tests; integration tests pending" \
  --decision "Use PKCE flow with short-lived state cookie" \
  --decision "Store refresh tokens in Secret Manager, not SQLite" \
  --next-step "Add integration test for expired state token" \
  --next-step "Wire Cloud Run env vars in deploy.yaml" \
  --file "src/auth/callback.py" \
  --file "tests/test_callback.py"
```

## View Recent Checkpoints

```bash
python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py" --workspace . checkpoint-list --limit 5
```

## Guidelines

- Keep summaries under 3 sentences and decisions/next steps crisp and verifiable.
- Never store secrets, tokens, or raw credentials in checkpoints (the CLI automatically redacts detected secrets as defense-in-depth).
- The latest checkpoint is automatically injected into `<eagy_context>` on your next `SessionStart` in this repository.
