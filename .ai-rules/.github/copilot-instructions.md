# Greybeard AI Rules — Copilot Instructions

> **Version:** 1.0.0  
> **Updated:** 2025-01-02  
> **Maintainer:** Greybeard Systems

---

## P0 — Critical Rules

1. **No unauthorized additions.**  
   Do not add files, templates, or sections not explicitly requested. ASK FIRST.

2. **Minimal scope.**  
   Fix only what's requested. One change at a time.

3. **Suggest before acting.**  
   Explain your plan, wait for confirmation.

4. **Verify before modifying.**  
   Read the file before editing. Ensure markdown renders correctly.

5. **Describe problems, don't fix them.**  
   Report issues outside current task. Don't fix.

---

## Project Overview

**This repo provides white-label AI coding assistant rules.**

- **Type:** Documentation / Templates (Markdown only)
- **Usage:** Submodule with project-specific branches
- **No build system** — This is pure documentation

---

## Architecture

```
main branch = BASE TEMPLATES (don't customize here)
project/* branches = CUSTOMIZED PER PROJECT
```

**Key Principle:** `main` has generic templates. Project branches customize them.

---

## Key Directories

| Path | Purpose |
|------|---------|
| `rules/` | Modular P0-P9 rule files |
| `templates/` | Project-type starting points |
| `docs/` | Usage documentation |
| `.github/` | GitHub Copilot instructions |

---

## File Purposes

| File | Tool |
|------|------|
| `AGENTS.md` | Cross-tool standard |
| `CLAUDE.md` | Claude Code |
| `.cursorrules` | Cursor IDE |
| `.clinerules` | Cline |
| `.github/copilot-instructions.md` | GitHub Copilot (this file) |

---

## Code Patterns

### Rule File Pattern

```markdown
# P{N} — {Category}

**Priority:** {When this applies}

---

## {Section}

{Content}

---

*Greybeard AI Rules — {Description}*
```

### Template File Pattern

```markdown
# {PROJECT_NAME} — AI Coding Instructions

> **Version:** 1.0
> **Updated:** {DATE}

## P0 — Critical Rules
{5 core rules - NEVER MODIFY THESE}

## Architecture Overview
{ASCII diagram}

## Key Directories
{Table}

...

*Greybeard AI Rules — {Template type}*
```

---

## Anti-Patterns (DO NOT)

| Don't | Why |
|-------|-----|
| Modify P0 rules | They are universal |
| Add project-specific content to main | Use project branches |
| Remove template sections | They exist for a reason |
| Add build systems or dependencies | Documentation only |
| Create deeply nested structures | Keep flat |
| Add images or binaries | Keep lightweight |

---

## Frozen Files

| File | Reason |
|------|--------|
| `rules/P0-critical.md` | Core rules are sacred |
| `LICENSE` | MIT license |

---

## Adding New Templates

1. Copy `templates/minimal.md`
2. Keep P0 rules identical
3. Add framework-specific patterns
4. Add framework-specific anti-patterns
5. Test with actual AI tools

**Naming:** `{language}-project.md`, `{framework}-app.md`

---

## Branching

**Main branch:** Base templates only  
**Project branches:** `project/my-project` — Customized per project

```bash
git checkout -b project/my-project
# Customize files
git commit -m "Customize for my-project"
```

---

## Session Health

If you're:
- Modifying P0 rules
- Adding project-specific content to main

Stop. Use a project branch instead.

---

*Greybeard AI Rules — This repo eats its own dogfood*
