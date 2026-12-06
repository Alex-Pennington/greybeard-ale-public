# Session Context Files

**Purpose:** Focused context files that agents load at session start to maintain scope and prevent drift.

---

## The Problem

AI agents lose context in long conversations and across sessions. They:
- Read too many files, get confused
- Make changes outside their scope
- Create variant files (`thing_fixed.py`, `thing_new.py`) instead of editing in place
- Forget instructions from earlier in the conversation

**Real example:** An agent created 6 variants of `database.py`, none of which were imported, breaking the entire app.

---

## The Solution

Create small, focused session files that an agent loads **instead of** trying to understand the entire codebase.

Each session file contains:
- **Scope** - What you CAN touch
- **Off-limits** - What you CANNOT touch  
- **File map** - Exact paths for this module
- **Verification commands** - Prove changes didn't break anything
- **Critical rules** - Module-specific constraints

---

## How to Use

### Starting a Session

1. Identify what type of work you're doing
2. Tell the agent which session file to load:

```
Load `docs/context/SESSION_database.md` and follow its rules.
```

3. Agent gets tight scope, knows what's off-limits
4. Work proceeds with focused context

### Ending a Session

If decisions were made, update the session file:
- Add to "History" section
- Update "Current State"
- Note any new constraints discovered

---

## Creating Session Files

Use the template in `TEMPLATE_session.md` to create new session files.

### Naming Convention

```
SESSION_<module>.md
```

Examples:
- `SESSION_database.md`
- `SESSION_auth.md`
- `SESSION_scheduler.md`
- `SESSION_api.md`
- `SESSION_deployment.md`
- `SESSION_BUGFIX_PROTOCOL.md` — cross-module bug hunt workflow

### What Makes a Good Session File

1. **Focused scope** - One module or subsystem
2. **Explicit boundaries** - List what NOT to touch
3. **Verification steps** - Commands to prove it works
4. **Concise** - Under 200 lines ideally

---

## Example Session Files

The `examples/` folder contains session files from a real Flask project:
- `SESSION_database.md` - Database layer (SQLite, schema, queries)
- `SESSION_scheduler.md` - Delivery scheduling (slots, booking API)
- `SESSION_auth.md` - Authentication (login, decorators, sessions)
- `SESSION_sms_director.md` - SMS messaging (inbox, webhooks)
- `SESSION_deployment.md` - Server config (nginx, systemd, deploys)

---

## Integrating with Rule Files

Add session context as **P0 Rule #1** in your rule files:

```markdown
## P0 - Critical Rules

1. **Load a session file FIRST.** Before any work, load the appropriate file from `docs/context/SESSION_*.md`
```

Add a quick reference table:

```markdown
## Session Context Files (REQUIRED)

| Task Type | Load This File |
|-----------|----------------|
| Database work | `docs/context/SESSION_database.md` |
| API endpoints | `docs/context/SESSION_api.md` |
| Authentication | `docs/context/SESSION_auth.md` |
| Deployment | `docs/context/SESSION_deployment.md` |
| Bug hunt & fix | `docs/context/SESSION_BUGFIX_PROTOCOL.md` |
```

---

## Why This Works

1. **Limits cognitive load** - Agent focuses on one thing
2. **Prevents scope creep** - Explicit "do not touch" list
3. **Enables verification** - Clear success criteria
4. **Preserves decisions** - History section tracks what was tried

---

## When to Create a New Session File

Create a session file when:
- A module has clear boundaries (database, auth, API)
- Multiple agents will work on the same area
- You've had problems with agents going off-scope
- The module has frozen/sensitive files

Don't create session files for:
- One-off tasks
- Trivial changes
- Exploration/research work

---

*Greybeard AI Rules — Session Context System*
