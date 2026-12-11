---
name: eagy-learn
description: "Continuous learning and instinct management for `antigravity-eagy`. Use when capturing a learned convention or user correction as a weighted atomic instinct, inspecting recent tool observations, promoting project instincts to global scope, pruning stale instincts, or evolving mature instincts into a reusable Antigravity `SKILL.md`."
---

# EAGY Continuous Learning & Instincts

Turn repeated engineering wins and corrections into project-isolated, confidence-scored atomic instincts (`0.1`–`0.95`) that load automatically at `SessionStart` and evolve into reusable skills.

All commands use the bundled CLI:
```bash
EAGY_CLI="${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py"
```

## Common Workflows

### 1. Inspect Status, Instincts & Observations
```bash
python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py" --workspace . status
python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py" --workspace . list --scope all
python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py" --workspace . observations --limit 25
```

### 2. Record or Reinforce an Atomic Instinct
Keep each instinct atomic (one clear trigger -> one clear action):
```bash
python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py" --workspace . add \
  --title "Use uv run for Python tests" \
  --trigger "running pytest or python scripts in this repo" \
  --guidance "Always execute via uv run pytest rather than system python3" \
  --domain testing \
  --confidence 0.65 \
  --scope project \
  --source session
```
- Reinforce when confirmed again: `reinforce --id <id> --delta 0.1`
- Decay when contradicted: `decay --id <id> --delta 0.15`
- Prune low-confidence noise: `prune --min-confidence 0.25`

### 3. Promote to Global Scope
When a pattern proves universally valuable across projects:
```bash
python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py" --workspace . promote --id <id>
```

### 4. Evolve Mature Instincts into a Reusable Skill
When 3+ high-confidence instincts (`>= 0.7`) cluster in a domain, draft a `SKILL.md`:
```bash
python3 -I "${HOME}/.gemini/config/plugins/antigravity-eagy/scripts/instinct_cli.py" --workspace . evolve \
  --domain testing \
  --min-confidence 0.7 \
  --skill-name my-project-testing
```
Review the generated draft with the user before saving it into `.agents/skills/<name>/SKILL.md` or `~/.gemini/config/skills/<name>/SKILL.md`.
