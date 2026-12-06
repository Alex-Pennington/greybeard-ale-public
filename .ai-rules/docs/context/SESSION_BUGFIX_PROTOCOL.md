# SESSION: Bug Hunt & Fix Protocol

**Load this file when investigating a bug, regression, or unexpected behaviour.**

---

## Scope

This session covers ONLY:
- The reported bug and its root cause
- The minimal change that fixes it
- Regression proof and follow-up logging

This session does NOT cover:
- Refactoring or cleanup (log under Follow-up Items)
- Feature additions (open a separate task)
- Unrelated bugs you notice along the way (log under Follow-up Items)

---

## Phase 1 — Before You Touch Anything

### 1.1 Open a Bug Journal Entry

Create a dated entry in your session notes using this template:

```markdown
## Bug Journal: <slug>

**Date:** YYYY-MM-DD
**Reporter:** <name or "self">
**Symptoms:** <what the user/test sees>
**Reproduction steps:**
1. ...
2. ...
3. ...
**Initial hypothesis:** <your first guess — one sentence>
```

### 1.2 Branch First

```bash
git checkout main
git pull
git checkout -b <your-project-branch-prefix>/<slug>
```

Never fix on `main`. Follow your project's branch naming convention (e.g. `bugfix/login-timeout`, `fix/login-timeout`, or `project/login-timeout-fix` for submodule-style repos). If your project has no convention, `bugfix/<slug>` is a safe default.

### 1.3 Read Before Writing

Before editing any file:

1. **Trace the call path** — follow the code from the entry point to where the failure occurs.
2. **Check git history** on the affected files:
   ```bash
   git log --oneline -20 -- path/to/affected/file
   ```
3. **Find the last known-good commit** — when did this start breaking?
4. **Read related tests** — do they describe the expected behaviour?

---

## Phase 2 — During the Hunt

### 2.1 Investigation Log

Document every hypothesis as you go. Add one row per hypothesis:

```markdown
| Hypothesis | Checked via | Result | Evidence |
|------------|-------------|--------|----------|
| Cache not invalidated | Added log, reproduced | ❌ Wrong | Cache miss confirmed in logs |
| Off-by-one in date range | Read query, added assertion | ✅ Root cause | Range excludes today's records |
```

### 2.2 Root Cause vs. Symptom

Before writing a single line of fix code, state the distinction clearly:

```markdown
**Symptom:** <what the user sees>
**Root cause:** <the underlying code defect>
```

If you cannot state the root cause in one sentence, you are not ready to fix.

### 2.3 Scope Discipline

| Allowed | Not Allowed |
|---------|-------------|
| Fix the specific defect | Refactor surrounding code |
| Update the affected test | Rewrite unrelated tests |
| Add a targeted assertion | Add unrelated validation |
| Document the fix | Reorganise files |

Any issue you notice outside the bug: add it to **Follow-up Items** (see Phase 4). Do not fix it now.

---

## Phase 3 — The Fix

### 3.1 Minimal, Targeted Change

- Change the **fewest lines necessary**.
- Do not alter method signatures, variable names, or formatting beyond what the fix requires.
- If the fix requires more than ~20 lines, pause and verify you are fixing root cause, not symptom.

### 3.2 Prove It Is Fixed

Work through this sequence before committing:

- [ ] Reproduce the original bug on the unfixed code (confirm you can trigger it)
- [ ] Apply the fix
- [ ] Confirm the bug no longer reproduces
- [ ] Test at least one adjacent code path that the fix could affect
- [ ] Run the existing test suite (or the relevant subset)

### 3.3 Commit Message Convention

```
fix(<scope>): <short description of what was wrong>

Root cause: <one sentence — the actual defect>
Symptom: <one sentence — what users or tests observed>
Fix: <one sentence — what you changed and why>

Closes #<issue-number>
```

**Example:**

```
fix(scheduler): off-by-one excludes today's available slots

Root cause: date range query used < instead of <= for end date.
Symptom: slots for the current day never appeared in availability API.
Fix: changed `slot_date < :end` to `slot_date <= :end` in get_slot_availability().

Closes #42
```

---

## Phase 4 — Close Out

### 4.1 Update the Changelog

For any user-facing fix, add an entry under `Unreleased` in `CHANGELOG.md` (or the project equivalent):

```markdown
### Fixed
- <Component>: <one-line description of the fix> (#<issue-number>)
```

### 4.2 Regression Test

Add a test that fails on the unfixed code and passes after the fix, OR log it as a follow-up:

```markdown
## Follow-up Items

- [ ] Add regression test for <bug slug>: <brief description of the case to cover>
```

Do not skip this step entirely — either add the test or explicitly log it.

### 4.3 Close the Bug Journal

Complete the journal entry you opened in Phase 1:

```markdown
**Root cause confirmed:** <one sentence>
**Fix applied:** <commit SHA or PR link>
**Regression test:** <test name or "follow-up logged">
**Closed:** YYYY-MM-DD
```

---

## Critical Rules

1. **Branch before touching anything** — follow your project's branch naming convention, never fix on `main`
2. **State root cause before writing fix code** — symptom ≠ root cause
3. **Minimal change only** — if it isn't needed to fix this bug, don't change it
4. **Prove it is fixed** — reproduce → fix → re-test → adjacent test
5. **Log follow-ups, don't fix them now** — scope creep breaks bug hunts

---

## Off-Limits During a Bug Hunt

Do not do the following in a bugfix session:

- Refactoring (rename variables, extract methods, reformat code)
- Dependency upgrades
- Adding unrelated features or improvements
- Reorganising files or directories
- Fixing other bugs you notice (log them instead)

---

## Quick Reference: Investigation Checklist

```markdown
- [ ] Bug journal entry opened
- [ ] Branch created per project convention (e.g. `bugfix/<slug>`)
- [ ] Call path traced
- [ ] git log reviewed on affected files
- [ ] Root cause vs. symptom stated
- [ ] Fix written (minimal)
- [ ] Original bug reproduced then fixed
- [ ] Adjacent functionality tested
- [ ] Test suite passes
- [ ] Commit message follows convention
- [ ] Changelog updated (if user-facing)
- [ ] Regression test added or follow-up logged
- [ ] Bug journal entry closed
```

---

*Greybeard AI Rules — Bug Hunt & Fix Protocol*
