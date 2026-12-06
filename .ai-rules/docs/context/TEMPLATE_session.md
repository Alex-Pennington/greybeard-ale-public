# SESSION: [Module Name]

**Load this file when working on [specific task type].**

---

## Scope

This session covers ONLY:
- `path/to/module/` - Description
- `path/to/related/` - Description
- Specific files or patterns

This session does NOT cover:
- Other modules (use SESSION_other.md)
- Unrelated systems
- Infrastructure unless specified

---

## Current State

As of [date]:
- [What works]
- [What's broken]
- [What's in progress]

---

## File Map

```
path/to/module/
  file1.py          # Description
  file2.py          # Description
  subdir/
    file3.py        # Description
```

---

## Key Concepts

### [Concept 1]
Brief explanation of how this works.

### [Concept 2]
Brief explanation of dependencies or patterns.

---

## Critical Rules

1. **[Most important constraint]** - Why this matters
2. **[Second most important]** - Consequence of violation
3. **[Testing requirement]** - What to verify after changes

---

## Testing Checklist

After changes to this module:
- [ ] Verification command 1
- [ ] Verification command 2
- [ ] Manual test if applicable

---

## Off-Limits

Do not touch in this session:
- `path/to/frozen/` (reason)
- `path/to/unrelated/` (use SESSION_other.md)
- Configuration files (unless explicitly requested)

---

## Common Tasks

### Task 1: [Description]
```bash
# Commands or code pattern
```

### Task 2: [Description]
```bash
# Commands or code pattern
```

---

## History

| Date | Change | Result |
|------|--------|--------|
| YYYY-MM-DD | What was done | Outcome |

---

## Verification Commands

After any change, run:

```bash
# Quick smoke test
command_to_verify_imports

# Full verification
command_to_run_tests
```

If these fail, you broke something. Revert immediately.

---

*Session file for [Project Name]*
