# Enforcement Strategies

**Problem:** AI assistants forget rules. Context compaction erases instructions. Compliance drops from 95% to 20% over a conversation.

**Solution:** Multiple layers of enforcement that don't rely solely on the instruction file.

---

## The Compliance Decay Problem

Research shows rule adherence degrades predictably:

| Conversation Stage | Compliance Rate |
|-------------------|-----------------|
| Messages 1-2 | ~95% |
| Messages 3-5 | 60-80% |
| Messages 6-10 | 20-60% |
| Messages 10+ | Original instructions mostly forgotten |

**Why this happens:**
- LLMs weight recent text more heavily
- Context compaction summarizes away rules
- Long conversations dilute instruction signal

---

## Strategy 1: Recursive Rules Pattern

Make rules self-reinforcing by requiring the AI to restate them:

```xml
<critical-rules>
Rule 1: No unauthorized additions — ASK FIRST
Rule 2: Minimal scope — one change at a time
Rule 3: Suggest before acting — explain plan, wait for confirmation
Rule 4: Verify before modifying — read files first
Rule 5: Display these rules at the start of complex responses
</critical-rules>
```

**Rule 5 is the key.** Every response becomes an attention anchor for the rules.

**Simplified version:**
```markdown
⚠️ **CRITICAL**: State P0 rules at the start of complex responses.
```

---

## Strategy 2: Inline Code Protection

For truly frozen files, add protection directly in the source:

```c
// ========================================
// FROZEN - DO NOT MODIFY WITHOUT PERMISSION
// This file is stable. Changes require explicit approval.
// Last verified: 2025-01-02
// ========================================
```

```python
# ╔════════════════════════════════════════╗
# ║  FROZEN - DO NOT MODIFY               ║
# ║  This module is stable and tested.    ║
# ║  Ask before making ANY changes.       ║
# ╚════════════════════════════════════════╝
```

**Why it works:** The AI reads the file before editing and sees the warning in context.

---

## Strategy 3: Session Management

Don't fight context decay — work with it:

### Reset Triggers

Reset the session when:
- Context reaches 80% capacity
- You're switching to an unrelated task
- The AI tries the same fix 3+ times
- The AI makes changes to files you didn't mention
- Context compaction occurs during complex work

### How to Reset

**Claude Code:**
```
/clear
```
Then re-state your current goal.

**Cursor:**
Start a new chat. Reference the instruction file:
```
Per .cursorrules, I need to...
```

**GitHub Copilot:**
Start new chat. Begin with:
```
Per copilot-instructions.md, I need to...
```

### Proactive Resets

Don't wait for problems. Reset:
- After completing each major task
- Before starting unrelated work
- Every 2-3 hours of continuous use

---

## Strategy 4: Pre-Commit Hooks

Catch violations before they reach the repository:

### Check Frozen Files

```bash
#!/bin/bash
# .git/hooks/pre-commit or scripts/check-frozen.sh

FROZEN_FILES=(
    "src/core/security.py"
    "src/core/auth.py"
    "config/production.yaml"
)

for file in "${FROZEN_FILES[@]}"; do
    if git diff --cached --name-only | grep -q "^$file$"; then
        echo "ERROR: Attempting to modify frozen file: $file"
        echo "Remove from commit or get explicit approval."
        exit 1
    fi
done
```

### Using pre-commit framework

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: check-frozen-files
        name: Check frozen files unchanged
        entry: scripts/check-frozen.sh
        language: script
        pass_filenames: false
        
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      
  - repo: https://github.com/charliermarsh/ruff-pre-commit
    rev: v0.1.6
    hooks:
      - id: ruff
```

---

## Strategy 5: CI/CD Enforcement

### GitHub Actions Example

```yaml
# .github/workflows/ai-rules-check.yml
name: AI Rules Compliance

on: [pull_request]

jobs:
  check-frozen:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
          
      - name: Check frozen files
        run: |
          FROZEN="src/core/security.py src/core/auth.py"
          CHANGED=$(git diff --name-only origin/main...HEAD)
          
          for file in $FROZEN; do
            if echo "$CHANGED" | grep -q "^$file$"; then
              echo "::error::Frozen file modified: $file"
              exit 1
            fi
          done
          
      - name: Check for scope creep
        run: |
          # Count files changed
          FILE_COUNT=$(git diff --name-only origin/main...HEAD | wc -l)
          
          if [ "$FILE_COUNT" -gt 10 ]; then
            echo "::warning::Large change set ($FILE_COUNT files). Consider splitting."
          fi
```

### AI-as-Judge Pattern

Use AI to validate AI-generated code:

```yaml
- name: AI Security Review
  run: |
    # Send diff to AI for review
    # If response contains "CRITICAL" → fail
    # This catches semantic issues linters miss
```

---

## Strategy 6: Redundant Rule Placement

Put critical rules in multiple places:

1. **Instruction file** — `.github/copilot-instructions.md`
2. **Inline comments** — In frozen files themselves
3. **README** — For human context
4. **Memory/settings** — Tool-specific (Claude memory, Cursor settings)

The AI encounters rules multiple times during a session.

---

## Strategy 7: Trigger Phrases

Start messages with phrases that re-activate rules:

- "Per copilot-instructions.md..."
- "Following our P0 rules..."
- "Remember: suggest before acting..."
- "Before you make changes, verify by reading..."

These prime the AI to recall the instruction context.

---

## Strategy 8: Linting and Type Checking

Technical enforcement catches many violations:

```bash
# Python
ruff check .
mypy --strict .

# TypeScript
tsc --noEmit
eslint .

# C
cppcheck --enable=all src/
```

If AI-generated code fails lint, it fails review.

---

## Enforcement Checklist

Use this checklist for new projects:

- [ ] Instruction file created (AGENTS.md or tool-specific)
- [ ] Recursive rules pattern enabled (Rule 5)
- [ ] Frozen files marked in instruction file
- [ ] Frozen files have inline comments
- [ ] Pre-commit hooks installed
- [ ] CI/CD checks frozen files
- [ ] Linting configured
- [ ] Type checking enabled
- [ ] Team knows reset triggers

---

## Quick Reference: Recovery Steps

When rules are being violated:

1. **Stop the current task**
2. **Say explicitly:** "Let's pause. Re-read the instruction file."
3. **Re-state the goal** in one sentence
4. **Ask for a plan** before any code changes
5. **Proceed one step at a time**

If violations continue:
- Reset the session
- Start fresh with explicit rule mention

---

*Greybeard AI Rules — Enforcement Strategies*
