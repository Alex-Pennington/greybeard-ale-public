# P3 — Anti-Patterns

**Priority:** Medium-high. Explicit "DO NOT" list prevents common AI mistakes.

---

## Purpose

AI assistants are trained to be helpful. This leads them to:
- Add "improvements" you didn't ask for
- "Clean up" code while fixing bugs
- Add error handling everywhere
- Refactor for "better practices"

An explicit anti-patterns list gives permission to NOT do these things.

---

## Universal Anti-Patterns

These apply to virtually every project:

| ❌ Don't | Why | Instead |
|----------|-----|---------|
| Add features unrequested | Untested, changes scope | ASK FIRST |
| Refactor while fixing bugs | Scope creep, hard to review | Separate PR |
| Add error handling "improvements" | Changes behavior | Note it, don't fix |
| "Clean up" formatting | Noisy diffs | Leave it alone |
| Add logging without asking | Clutter, performance | ASK FIRST |
| Add comments for obvious code | Noise, maintenance burden | Skip it |
| Make multiple changes at once | Hard to verify, hard to revert | One at a time |
| Assume you know the fix | Leads to wrong solutions | Read first |
| Try same fix repeatedly | Context decay signal | Reset session |
| Invent APIs that don't exist | Hallucination, breaks builds | Check docs first |

---

## Language-Specific Anti-Patterns

### C/C++

| ❌ Don't | Why |
|----------|-----|
| Add `malloc` without matching `free` | Memory leak |
| Change pointer ownership without documenting | Use-after-free |
| Add global variables | Hidden state, thread safety |
| Skip bounds checking in new code | Buffer overflow |
| Mix `malloc`/`free` with `new`/`delete` | Undefined behavior |

### Python

| ❌ Don't | Why |
|----------|-----|
| Use bare `except:` | Catches too much |
| Add `import *` | Namespace pollution |
| Modify function arguments | Surprising side effects |
| Use mutable default arguments | Shared state bug |
| Ignore type hints in typed codebase | Inconsistency |

### JavaScript/TypeScript

| ❌ Don't | Why |
|----------|-----|
| Use `any` type | Defeats type safety |
| Add `console.log` for debugging | Clutter in production |
| Mix async patterns (callbacks + promises + await) | Confusing flow |
| Modify objects you don't own | Side effects |
| Use `==` instead of `===` | Type coercion bugs |

### SQL

| ❌ Don't | Why |
|----------|-----|
| Write raw SQL with string concatenation | SQL injection |
| Add indexes without asking | Performance impact |
| Change column types in migrations | Data loss risk |
| Drop tables/columns without explicit approval | Irreversible |

---

## Framework-Specific Anti-Patterns

### React

| ❌ Don't | Why |
|----------|-----|
| Add state that could be derived | Sync bugs |
| Put side effects outside useEffect | Race conditions |
| Create new component files unrequested | Scope creep |
| Add CSS-in-JS if project uses CSS modules | Inconsistency |

### Flask/FastAPI

| ❌ Don't | Why |
|----------|-----|
| Add new routes unrequested | API surface creep |
| Change response format | Breaking change |
| Add middleware without asking | Performance impact |
| Skip input validation | Security risk |

### Odoo

| ❌ Don't | Why |
|----------|-----|
| Override core methods without `super()` | Breaks inheritance |
| Add fields without migration | Database errors |
| Modify other modules' views | Coupling |
| Use raw SQL in ORM context | Bypasses security |

---

## Project Anti-Patterns

Add your project-specific "never do" list:

```markdown
## {Project Name} Anti-Patterns

| ❌ Don't | Why |
|----------|-----|
| {action} | {reason} |
| {action} | {reason} |
```

---

## How to Document Anti-Patterns

1. **Be specific** — "Don't add logging" not "Be careful with logging"
2. **Explain why** — Helps AI understand the rule
3. **Provide alternative** — What to do instead
4. **Reference real examples** — "See incident #123"

---

## Anti-Pattern Template

```markdown
### Anti-Pattern: {NAME}

**What it looks like:**
```{language}
// Bad code example
```

**Why it's bad:**
{Explanation}

**What to do instead:**
```{language}
// Good code example
```

**If you see this:**
Report it. Don't fix it without asking.
```

---

*Greybeard AI Rules — P3 Anti-Patterns*
