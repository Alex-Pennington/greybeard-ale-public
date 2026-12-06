# Session Management

**Core insight:** AI assistant sessions have a lifecycle. Understanding when to continue vs reset is more important than perfect rules.

---

## The Session Lifecycle

```
Fresh Session → Productive Work → Context Growth → Decay → Degraded Output
     ↑                                                           │
     └───────────────────── RESET ──────────────────────────────┘
```

**Fresh Session:** Rules are clear, context is clean, output is good.
**Productive Work:** AI follows rules, makes useful contributions.
**Context Growth:** Conversation accumulates, approaches limits.
**Decay:** Rules fade, AI starts drifting.
**Degraded Output:** Repeated fixes, scope creep, hallucinations.

---

## Signs of a Healthy Session

✅ AI asks clarifying questions before acting
✅ Changes are minimal and focused
✅ AI mentions reading files before editing
✅ Suggestions come before implementations
✅ Output compiles/runs successfully
✅ AI stays within requested scope

---

## Signs of Session Decay

| Symptom | What's Happening | Action |
|---------|-----------------|--------|
| Same fix attempted 2-3 times | Lost track of what was tried | Reset |
| Changes to files you didn't mention | Scope drift | Reset |
| Inventing APIs that don't exist | Hallucination | Provide explicit references |
| Forgetting instructions from 5 minutes ago | Context overflow | Reset |
| "I've already done that" (but hasn't) | Confused state | Reset |
| Adding unrequested features | Rules forgotten | Remind or reset |
| Making assumptions instead of asking | Helpfulness override | Explicit correction |
| Circular reasoning in explanations | Context corruption | Reset |

---

## When to Reset

### Reset Immediately

- After 3 failed fix attempts for the same issue
- When context compaction occurs during complex work
- When AI modifies frozen files without permission
- When AI makes changes outside requested scope
- When output quality suddenly drops

### Proactive Reset Points

- After completing a major task
- Before switching to unrelated work
- At 80% context capacity (if visible)
- Every 2-3 hours of continuous use
- After significant external changes to codebase

### Don't Reset

- After a single mistake (correct and continue)
- When AI asks a clarifying question
- During iterative refinement of working code
- When the issue is your unclear instructions

---

## How to Reset

### Claude Code

```
/clear
```

Then immediately:
1. Re-state your current goal
2. Reference the files you're working on
3. Mention any constraints from the session

### Cursor

1. Start a new chat (Cmd/Ctrl + L)
2. Begin with: "Per .cursorrules, I need to..."
3. Include `@filename` references for context

### GitHub Copilot Chat

1. Start a new chat session
2. Begin with: "Following copilot-instructions.md..."
3. Use `@workspace` to re-establish context

### Cline

1. Click "New Task"
2. Reference `.clinerules` explicitly
3. Re-state the current objective

---

## Context Compaction

### What It Is

When conversation history exceeds context limits, AI assistants summarize older content to make room. This "compaction" may not preserve your rules.

### Warning Signs

- AI mentions "summarizing" or "compacting"
- Sudden loss of context about earlier decisions
- Rules that worked suddenly stop working
- AI asks about things you already discussed

### Mitigation

**Manual compaction (Claude Code):**
```
/compact Keep: P0 rules, architecture decisions, current task goals
```

**Checkpoint pattern:**
Before compaction, have AI write a summary to a file:
```
Write current decisions and remaining tasks to CHECKPOINT.md
```

After compaction:
```
Read CHECKPOINT.md and continue from where we left off
```

---

## Recovery Techniques

### Technique 1: Full Stop

```
Stop. Let's pause here.

Before continuing:
1. Re-read the instruction file
2. Re-read the current file we're working on
3. State your understanding of the goal
4. Propose your plan
5. Wait for my approval
```

### Technique 2: Explicit Correction

```
That's not what I need. Here's the correction:

- The actual issue is: [X]
- The fix should be: [Y]  
- Don't change anything else
```

### Technique 3: Reference Refocus

```
Let's refocus. Look at @filename.

The goal is: [one sentence]
The constraint is: [one sentence]

What's your plan?
```

### Technique 4: Debug Handoff

When the AI is hunting blindly:

```
Stop hunting. I'll debug this manually.

[You investigate and find the root cause]

The bug is in line 45: the variable is uninitialized.
Fix only that specific line.
```

---

## Session Journaling

For complex multi-day work, maintain a session journal:

```markdown
# Session Journal: {Project}

## 2025-01-02 Morning

**Goal:** Implement user authentication
**Files touched:** auth.py, routes.py, tests/test_auth.py
**Decisions made:**
- Using JWT tokens, not sessions
- Refresh tokens expire in 7 days
**Blocked on:** Need to decide token storage approach

## 2025-01-02 Afternoon

**Continued from:** Morning session
**Decision:** Tokens stored in httpOnly cookies
**Completed:** Basic auth flow working
**Next:** Add password reset
```

This journal:
- Helps you restart sessions quickly
- Provides context for AI assistants
- Documents decisions for future reference

---

## Tool-Specific Notes

### Claude Code

- Use `#` key to inject file content mid-conversation
- `/clear` resets conversation but keeps settings
- `/compact` with guidance for controlled summarization
- Memory persists decisions across sessions (when enabled)

### Cursor

- Composer maintains separate context from Chat
- Rules auto-reload when `.cursorrules` changes
- Long conversations can be continued via Chat History
- `@codebase` provides broader context

### GitHub Copilot

- Chat context is per-conversation only
- No persistence between sessions
- `@workspace` provides project-wide search
- Shorter sessions tend to work better

---

## The 80% Rule

Don't wait for problems. Reset proactively at ~80% of your productive limit.

For most developers this means:
- **5-10 messages** in a complex task → Consider reset
- **2-3 hours** continuous work → Definitely reset
- **Task completed** → Reset before starting next

Fresh contexts produce better output than stretched ones.

---

*Greybeard AI Rules — Session Management*
