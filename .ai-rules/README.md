# Greybeard AI Rules

**A battle-tested rule system for AI coding assistants.**

Works with: GitHub Copilot • Claude Code • Cursor • Cline • Windsurf • Amazon Q

---

## The Problem

AI coding assistants forget your rules. They make unauthorized changes. They violate the same instruction 5 times in one conversation. Context compaction wipes out constraints you added 30 seconds ago.

This repo provides a **standardized, white-label rule system** that:
- Survives context decay through strategic repetition
- Works across all major AI coding tools
- Separates universal rules from project-specific knowledge
- Includes enforcement patterns that actually work

---

## Quick Start: Submodule Workflow (Recommended)

The recommended approach is to **add this repo as a submodule, branch it, and customize for your project**.

### Step 1: Add as Submodule

```bash
cd your-project
git submodule add https://github.com/Alex-Pennington/greybeard-ai-rules.git .ai-rules
```

### Step 2: Create Your Branch

```bash
cd .ai-rules
git checkout -b project/your-project-name
```

### Step 3: Customize the Rules

Edit the files in `.ai-rules/` to match your project:

1. **Start with a template** — Copy from `templates/` to root if needed
2. **Edit `AGENTS.md`** — Add your architecture, directories, patterns
3. **Edit `.github/copilot-instructions.md`** — Project-specific rules
4. **Add frozen files** — List files that shouldn't be modified
5. **Add domain knowledge** — Constants, terminology, specs

### Step 4: Commit Your Customizations

```bash
git add -A
git commit -m "Customize rules for your-project-name"
git push -u origin project/your-project-name
```

### Step 5: Symlink to Project Root (Optional)

For tools that look in the project root:

```bash
cd ..  # Back to project root
ln -s .ai-rules/AGENTS.md AGENTS.md
ln -s .ai-rules/CLAUDE.md CLAUDE.md
ln -s .ai-rules/.cursorrules .cursorrules
```

Or on Windows:
```powershell
New-Item -ItemType SymbolicLink -Path "AGENTS.md" -Target ".ai-rules\AGENTS.md"
```

---

## Alternative: Copy Files Directly

If you don't want a submodule, copy what you need:

```bash
# Minimal — just AGENTS.md
curl -o AGENTS.md https://raw.githubusercontent.com/Alex-Pennington/greybeard-ai-rules/main/AGENTS.md

# GitHub Copilot
mkdir -p .github
curl -o .github/copilot-instructions.md https://raw.githubusercontent.com/Alex-Pennington/greybeard-ai-rules/main/.github/copilot-instructions.md

# Full rules directory
curl -L https://github.com/Alex-Pennington/greybeard-ai-rules/archive/main.zip -o rules.zip
unzip rules.zip "greybeard-ai-rules-main/rules/*" -d .
mv greybeard-ai-rules-main/rules .ai-rules
rm -rf greybeard-ai-rules-main rules.zip
```

---

## Repository Structure

```
greybeard-ai-rules/
├── AGENTS.md                    # Cross-tool standard (START HERE)
├── CLAUDE.md                    # Claude Code specific
├── .cursorrules                 # Cursor IDE specific
├── .clinerules                  # Cline specific
├── .github/
│   └── copilot-instructions.md  # GitHub Copilot specific
├── rules/
│   ├── P0-critical.md           # Universal rules (NEVER SKIP)
│   ├── P1-architecture.md       # Architecture patterns
│   ├── P2-code-patterns.md      # Code organization patterns
│   ├── P3-anti-patterns.md      # What NOT to do
│   └── P9-domain-template.md    # Project-specific template
├── templates/
│   ├── c-project.md             # C/C++ projects
│   ├── python-project.md        # Python projects
│   ├── flask-app.md             # Flask web apps
│   ├── odoo-module.md           # Odoo development
│   └── minimal.md               # Bare minimum
└── docs/
    ├── ENFORCEMENT.md           # How to make rules stick
    ├── SESSION-MANAGEMENT.md    # When to reset, how to recover
    └── TOOL-COMPARISON.md       # Differences between AI tools
```

---

## The Core Rules (P0)

These five rules appear in every template and solve the most common AI agent problems:

| # | Rule | Problem It Solves |
|---|------|-------------------|
| 1 | **No unauthorized additions** | AI adds unrequested features/files |
| 2 | **Minimal scope** | AI makes sweeping changes |
| 3 | **Suggest before acting** | AI acts without confirmation |
| 4 | **Verify before modifying** | AI edits blind without reading first |
| 5 | **Describe problems, don't fix** | AI "fixes" unrelated issues |

These rules must be **repeated** to survive context decay. The templates include a self-reinforcing pattern where the AI states the rules at the start of each response.

---

## Tool Compatibility

| Tool | Primary File | Location |
|------|--------------|----------|
| **AGENTS.md** | `AGENTS.md` | Project root (cross-tool standard) |
| **GitHub Copilot** | `copilot-instructions.md` | `.github/` |
| **Claude Code** | `CLAUDE.md` | Project root or `.claude/` |
| **Cursor** | `.cursorrules` | Project root |
| **Cline** | `.clinerules` | Project root |
| **Windsurf** | `*.md` | `.windsurf/rules/` |
| **Amazon Q** | `*.md` | `.amazonq/rules/` |

**Recommendation:** Use `AGENTS.md` as your canonical source. Symlink or copy to tool-specific locations.

---

## Customization Workflow

### What to Customize

| Section | Keep or Customize |
|---------|-------------------|
| P0 Critical Rules | **KEEP AS-IS** — These are universal |
| Architecture Overview | **CUSTOMIZE** — Your project's structure |
| Key Directories | **CUSTOMIZE** — Your paths |
| Build & Verify | **CUSTOMIZE** — Your build commands |
| Code Patterns | **CUSTOMIZE** — Your patterns |
| Anti-Patterns | **ADD TO** — Keep defaults, add project-specific |
| Frozen Files | **CUSTOMIZE** — Your stable files |
| Domain Knowledge | **CUSTOMIZE** — Your constants, terminology |

### Branching Strategy

```
main                    # Base templates (don't modify)
  └── project/phoenix-sdr     # Phoenix SDR customizations
  └── project/greybeard-print # Greybeard Print customizations
  └── project/codewrite-app   # CodeWrite customizations
```

Pull updates from `main` into your project branch:
```bash
git fetch origin main
git merge origin/main
```

---

## Enforcement Strategies

Rules alone aren't enough. The AI will forget them.

### 1. Recursive Rules Pattern
```markdown
⚠️ **CRITICAL**: State P0 rules at the start of complex responses.
```

### 2. Inline Code Comments
```c
// ========================================
// FROZEN - DO NOT MODIFY WITHOUT PERMISSION
// ========================================
```

### 3. Session Management
- Reset at **80% context usage**
- New session for each major task

### 4. Pre-commit Hooks
```yaml
- repo: local
  hooks:
    - id: check-frozen-files
      entry: scripts/check-frozen.sh
```

See `docs/ENFORCEMENT.md` for complete strategies.

---

## Research Basis

- **Arize AI Research**: Rule organization improves accuracy 10-15%
- **AGENTS.md Standard**: 60,000+ repos, Linux Foundation backing
- **Context Decay Studies**: Compliance drops from 95% to 20-60% over conversation length
- **Phoenix Nest MARS Suite**: 10+ repos, 3 months production use

Key finding: **Rule persistence is harder than rule content.**

---

## Contributing

1. Fork this repo
2. Add your template or improvement
3. Test with at least 2 different AI tools
4. Submit PR with evidence it works

---

## License

MIT — Use freely, attribution appreciated.

---

## Credits

Developed by **Greybeard Systems** based on patterns from:
- Phoenix Nest MARS Suite (KY4OLB/AAM402)
- steipete/agent-rules
- awesome-cursorrules community
- AGENTS.md specification

---

*"The AI types the code; you ensure it's right."*
