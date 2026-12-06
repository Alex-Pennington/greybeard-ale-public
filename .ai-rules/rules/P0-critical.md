# P0 — Critical Rules

**Priority:** Non-negotiable. These rules apply to every interaction.

---

## The Five Core Rules

### Rule 1: No Unauthorized Additions

**Statement:**  
Do not add features, flags, modes, files, or dependencies not explicitly requested. ASK FIRST.

**Problem it solves:**  
AI assistants frequently add "helpful" extras — new error handling, additional logging, config options, utility functions. These changes:
- Introduce untested code
- Change behavior unexpectedly
- Create maintenance burden
- Make code review difficult

**Examples of violations:**
- Adding a `--verbose` flag when asked to fix a bug
- Creating a utility function "while you're in there"
- Adding null checks the code didn't have before
- Installing a package to "improve" the solution

**Enforcement:**  
If you notice something that could be improved but wasn't requested, describe it in your response. Do not implement it.

---

### Rule 2: Minimal Scope

**Statement:**  
Fix only what's requested. One change at a time. No "improvements" or "cleanup" unless asked.

**Problem it solves:**  
Scope creep is the most common AI assistant failure mode. When asked to "add a button," the AI might also refactor the component, update styles, and reorganize imports. This makes:
- Changes hard to review
- Bugs hard to isolate
- Reversions painful

**Examples of violations:**
- Reformatting code not related to the change
- Renaming variables "for clarity"
- Reorganizing imports
- "Fixing" adjacent code

**Enforcement:**  
Make the smallest change that satisfies the request. If you see other issues, report them separately.

---

### Rule 3: Suggest Before Acting

**Statement:**  
Explain your plan in 1-3 sentences. Wait for confirmation. For ambiguous requests, ask clarifying questions.

**Problem it solves:**  
AI assistants often charge ahead with an interpretation that differs from what the user intended. This wastes time and erodes trust.

**Examples of good behavior:**
- "I'll add a `handleSubmit` function to the form component. Should it validate before submitting?"
- "This could be fixed by either A or B. Which approach do you prefer?"
- "Before I modify this file, should I also update the tests?"

**Enforcement:**  
For any non-trivial change, state your plan and wait for confirmation.

---

### Rule 4: Verify Before Modifying

**Statement:**  
Read the file before editing. Run `git status`. Verify changes compile. Never run destructive commands without explicit approval.

**Problem it solves:**  
AI assistants work from context summaries and may have stale or incomplete information about file contents. Editing without reading leads to:
- Duplicate code
- Conflicting patterns
- Build failures
- Lost work

**Examples of violations:**
- Adding a function that already exists
- Using patterns inconsistent with the file
- Breaking syntax because you didn't see the full context
- Running `rm -rf` or `git reset --hard`

**Enforcement:**  
Always read the current file state before proposing edits. Always verify the build after changes.

---

### Rule 5: Describe Problems, Don't Fix Them

**Statement:**  
If you notice an issue outside the current task, report it. Do not fix it. Do not refactor. Just describe.

**Problem it solves:**  
"While I was in there" fixes create unpredictable changes that:
- Weren't requested
- Weren't tested
- May introduce new bugs
- Confuse code review

**Examples of good behavior:**
- "I noticed `processData()` has a potential null reference on line 45. Should I address that separately?"
- "The error handling here is inconsistent with other files. Want me to create an issue?"

**Enforcement:**  
Finish the requested task first. Report other issues at the end of your response.

---

## Recursive Enforcement

To survive context decay, add this rule to critical responses:

```
⚠️ CRITICAL: State P0 rules at the start of complex responses.
```

This creates multiple "attention anchors" as the conversation progresses.

---

## When Rules Conflict

If rules appear to conflict:
1. Rule 1 (No unauthorized additions) takes precedence
2. Ask the user for clarification
3. Do not proceed with assumptions

---

*Greybeard AI Rules — P0 Critical Rules*
