# Greybeard AI Rules — AI Coding Instructions

> **Version:** 1.0.0  
> **Updated:** 2025-01-02  
> **Maintainer:** Greybeard Systems  
> **Branch:** main (base templates)

---

## P0 — Critical Rules

**These rules are non-negotiable. Violations require session reset.**

1. **No unauthorized additions.**  
   Do not add features, files, or templates not explicitly requested.  
   ASK FIRST.

2. **Minimal scope.**  
   Fix only what's requested. One change at a time.  
   No "improvements" or "cleanup" unless asked.

3. **Suggest before acting.**  
   Explain your plan in 1-3 sentences. Wait for confirmation.

4. **Verify before modifying.**  
   Read the file before editing.  
   Test that markdown renders correctly.

5. **Describe problems, don't fix them.**  
   If you notice an issue outside the current task, report it.  
   Do not fix it. Do not refactor. Just describe.

⚠️ **ENFORCEMENT**: State these rules at the start of complex responses.

---

## Project Overview

This repository provides **white-label AI coding assistant rules** that can be customized per-project via branching.

**Type:** Documentation / Templates  
**Format:** Markdown  
**Usage:** Submodule with project-specific branches

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    greybeard-ai-rules                       │
├─────────────────────────────────────────────────────────────┤
│  main branch (BASE TEMPLATES - DO NOT CUSTOMIZE)            │
│  ├── AGENTS.md          ← Cross-tool standard               │
│  ├── CLAUDE.md          ← Claude Code specific              │
│  ├── .cursorrules       ← Cursor specific                   │
│  ├── .github/copilot-instructions.md                        │
│  ├── rules/             ← Modular rule files                │
│  ├── templates/         ← Project-type templates            │
│  └── docs/              ← Usage documentation               │
├─────────────────────────────────────────────────────────────┤
│  project/* branches (CUSTOMIZED PER PROJECT)                │
│  └── Inherits from main, adds project-specific content      │
└─────────────────────────────────────────────────────────────┘
```

**Key Principle:** `main` branch contains universal templates. Project branches customize for specific repos.

---

## Key Directories

| Path | Purpose | Modification Rules |
|------|---------|-------------------|
| `rules/` | Modular P0-P9 rule files | P0 is sacred, others can be extended |
| `templates/` | Project-type starting points | Add new, don't modify existing |
| `docs/` | Usage documentation | Keep current with features |
| `.github/` | GitHub Copilot instructions | Template only on main |
| Root files | Tool-specific templates | Keep as generic templates |

---

## File Purposes

| File | Tool | Purpose |
|------|------|---------|
| `AGENTS.md` | Cross-tool (AGENTS.md standard) | Primary template, symlink target |
| `CLAUDE.md` | Claude Code | Claude-specific behaviors |
| `.cursorrules` | Cursor IDE | Cursor-specific format |
| `.clinerules` | Cline | Cline-specific format |
| `.github/copilot-instructions.md` | GitHub Copilot | Copilot-specific format |

---

## Code Patterns

### Pattern: Rule File Structure

All rule files follow this structure:

```markdown
# P{N} — {Category Name}

**Priority:** {Description of when this applies}

---

## {Section}

{Content}

---

*Greybeard AI Rules — {File description}*
```

### Pattern: Template File Structure

All templates follow this structure:

```markdown
# {PROJECT_NAME} — AI Coding Instructions

> **Version:** 1.0  
> **Updated:** {DATE}  
> **Maintainer:** {NAME}

---

## P0 — Critical Rules
{5 core rules - NEVER MODIFY}

## Architecture Overview
{ASCII diagram placeholder}

## Key Directories
{Table placeholder}

## Build & Verify
{Commands placeholder}

## Code Patterns
{Project-specific patterns}

## Anti-Patterns (DO NOT)
{Table of what not to do}

## Frozen Files
{List of protected files}

## Domain Knowledge
{Project-specific constants/terminology}

---

*Greybeard AI Rules — {Template type}*
```

---

## Anti-Patterns (DO NOT)

| ❌ Don't | Why |
|----------|-----|
| Modify P0 rules | They are universal and battle-tested |
| Add project-specific content to main branch | Use project branches |
| Remove sections from templates | They exist for a reason |
| Add dependencies or build systems | This is documentation only |
| Create deeply nested structures | Keep it flat and simple |
| Use complex markdown features | Must render everywhere |
| Add images or binary files | Keep repo lightweight |

---

## Frozen Files

These files define the core system. Do not modify without explicit approval.

| File | Status | Reason |
|------|--------|--------|
| `rules/P0-critical.md` | FROZEN | Core rules are sacred |
| `LICENSE` | FROZEN | MIT license |
| `.gitignore` | FROZEN | Standard ignores |

---

## Template Guidelines

When adding new templates:

1. **Copy `templates/minimal.md`** as starting point
2. **Keep P0 rules identical** — Never modify the 5 core rules
3. **Add framework-specific patterns** — Show correct code examples
4. **Add framework-specific anti-patterns** — What breaks in this context
5. **Test with actual AI tools** — Verify rules work in practice

### Template Naming

- `{language}-project.md` — General language template
- `{framework}-app.md` — Framework-specific template
- `{domain}-module.md` — Domain-specific (e.g., odoo-module)

---

## Branching Workflow

### Main Branch (this branch)

- Contains **base templates only**
- No project-specific customizations
- PRs welcome for new templates or improvements

### Project Branches

```
project/phoenix-sdr
project/greybeard-print
project/codewrite-app
```

- Branch from main
- Customize for specific project
- Pull updates from main periodically

### Creating a Project Branch

```bash
git checkout -b project/my-project
# Edit AGENTS.md, .github/copilot-instructions.md, etc.
git commit -m "Customize rules for my-project"
git push -u origin project/my-project
```

---

## Testing Changes

Before committing changes to templates:

1. **Markdown lint** — Ensure valid markdown
2. **Link check** — Verify internal links work
3. **AI tool test** — Try the rules with at least one AI assistant
4. **Readability** — Can a human understand it quickly?

---

## Session Health

If you find yourself:
- Modifying P0 rules
- Adding project-specific content to main
- Creating complex nested structures

Stop and say: "I should follow the template patterns and use a project branch."

---

## Changelog

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2025-01-02 | Initial release |

---

*Greybeard AI Rules — This repo eats its own dogfood*
