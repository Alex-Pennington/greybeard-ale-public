# Tool Comparison

Quick reference for AI coding assistant instruction file formats and features.

---

## Instruction File Formats

| Tool | Primary File | Location | Path-Specific | Global Level |
|------|--------------|----------|---------------|--------------|
| **GitHub Copilot** | `copilot-instructions.md` | `.github/` | ✅ `applyTo` frontmatter | ✅ JetBrains |
| **Claude Code** | `CLAUDE.md` | Root or `.claude/` | ✅ `paths` frontmatter | ✅ `~/.claude/` |
| **Cursor** | `.cursorrules` | Root | ✅ `.cursor/rules/*.mdc` | ✅ IDE Settings |
| **Cline** | `.clinerules` | Root or `.clinerules/` | ❌ | ✅ `~/Documents/Cline/` |
| **Windsurf** | `*.md` | `.windsurf/rules/` | ❌ | ✅ `global_rules.md` |
| **Amazon Q** | `*.md` | `.amazonq/rules/` | ❌ | ✅ `~/.aws/amazonq/` |
| **Aider** | `CONVENTIONS.md` | Root (via `--read`) | ❌ | ✅ `.aider.conf.yml` |
| **Continue** | `config.yaml` | `.continue/` | ❌ | ✅ `~/.continue/` |
| **AGENTS.md** | `AGENTS.md` | Any directory | ✅ Nearest wins | ✅ Override files |

---

## Cross-Tool Compatibility

**AGENTS.md** is emerging as the universal standard. Supported by:
- Cursor (fallback)
- Cline (fallback)
- GitHub Copilot
- Gemini CLI
- Zed

**Recommended approach:**
1. Use `AGENTS.md` as your canonical source
2. Symlink to tool-specific files:

```bash
# Create AGENTS.md as primary
# Then symlink for specific tools
ln -s AGENTS.md CLAUDE.md
ln -s AGENTS.md .cursorrules
```

---

## GitHub Copilot

### File Locations

```
.github/
├── copilot-instructions.md     # Main instructions
└── instructions/
    └── api.instructions.md     # Path-specific (applyTo)
```

### Path-Specific Rules

```markdown
---
applyTo: "src/api/**/*.ts"
---
# API Development Rules
- All endpoints require authentication
- Use the standard error format
```

### Tips

- Shorter files work better (< 200 lines)
- Use `@workspace` for project-wide search
- Use `@file:filename` to reference specific files
- Start messages with "Per copilot-instructions.md..." to reinforce

### Limitations

- No persistence between chat sessions
- No built-in memory system
- Context window relatively small

---

## Claude Code

### File Locations

```
project/
├── CLAUDE.md                   # Project-level
├── .claude/
│   ├── rules/
│   │   └── api.md              # Path-specific (paths frontmatter)
│   └── commands/
│       └── deploy.md           # Custom slash commands
~/.claude/
└── CLAUDE.md                   # Global rules
```

### Path-Specific Rules

```markdown
---
paths: src/api/**/*.py
---
# API Rules
- Use FastAPI conventions
```

### Tips

- Use `#` key to inject file content mid-conversation
- Use `/clear` to reset conversation
- Use `/compact` with guidance for controlled summarization
- Memory system persists decisions (when enabled)

### Limitations

- Context compaction may lose rules
- Needs recursive rules pattern for persistence

---

## Cursor

### File Locations

```
project/
├── .cursorrules                # Legacy (still works)
└── .cursor/
    └── rules/
        ├── core.mdc            # alwaysApply: true
        ├── api.mdc             # globs: ["src/api/**"]
        └── testing.mdc         # globs: ["**/*.test.*"]
```

### Rule Types (MDC Format)

```markdown
---
description: API development rules
globs: ["src/api/**/*.ts"]
alwaysApply: false
---

# API Rules
- Use REST conventions
```

**Rule Types:**
- `alwaysApply: true` — Always active
- `globs` — Active for matching files
- Manual — Requires `@ruleName` to activate

### Tips

- Composer and Chat have separate contexts
- Use `@filename` to bring files into context
- Use `@codebase` for project-wide search
- Rules auto-reload when files change

### Limitations

- Complex MDC frontmatter can be confusing
- Different modes (Agent, Normal) behave differently

---

## Cline

### File Locations

```
project/
├── .clinerules                 # Single file
└── .clinerules/                # Or directory
    ├── 01-universal.md
    └── 02-domain.md
~/Documents/Cline/Rules/        # Global
```

### Tips

- Number files for ordering (01-, 02-, etc.)
- Click "New Task" for fresh context
- Supports AGENTS.md as fallback
- Good for complex agentic tasks

### Limitations

- No path-specific rules
- Can be expensive (many API calls)

---

## Windsurf

### File Locations

```
project/
└── .windsurf/
    └── rules/
        └── my-rules.md
~/.windsurf/
└── global_rules.md
```

### Tips

- Multiple files in rules/ directory
- Good VS Code integration
- Cascade AI works well for refactoring

### Limitations

- No path-specific rules
- Newer tool, less community content

---

## Amazon Q

### File Locations

```
project/
└── .amazonq/
    └── rules/
        └── my-rules.md
~/.aws/amazonq/                 # Global
```

### Tips

- Integrates with AWS services
- Good for cloud-focused projects
- IAM-aware suggestions

### Limitations

- AWS-centric
- Smaller community

---

## Feature Comparison

| Feature | Copilot | Claude | Cursor | Cline | Windsurf |
|---------|---------|--------|--------|-------|----------|
| Path-specific rules | ✅ | ✅ | ✅ | ❌ | ❌ |
| Global rules | ✅ | ✅ | ✅ | ✅ | ✅ |
| Memory/persistence | ❌ | ✅ | ❌ | ❌ | ❌ |
| Custom commands | ❌ | ✅ | ❌ | ❌ | ❌ |
| Rule reload on change | ❌ | ❌ | ✅ | ❌ | ❌ |
| Agentic mode | ✅ | ✅ | ✅ | ✅ | ✅ |
| AGENTS.md support | ✅ | ❌ | ✅ | ✅ | ❌ |

---

## Migration Guide

### Moving from Copilot to Claude Code

1. Copy `.github/copilot-instructions.md` to `CLAUDE.md`
2. Add recursive rules pattern (Rule 5)
3. Add `.claude/` directory for path-specific rules
4. Update any `@workspace` references to file reads

### Moving from Cursor to Claude Code

1. Copy `.cursorrules` content to `CLAUDE.md`
2. Convert `.cursor/rules/*.mdc` to `.claude/rules/*.md`
3. Change `globs:` frontmatter to `paths:`
4. Update `@filename` to explicit file reads

### Using Multiple Tools

Maintain one canonical file, symlink to others:

```bash
# AGENTS.md is the source of truth
ln -s AGENTS.md CLAUDE.md
ln -s AGENTS.md .cursorrules
cp AGENTS.md .github/copilot-instructions.md
```

Or use a build step:
```bash
# sync-rules.sh
cp AGENTS.md CLAUDE.md
cp AGENTS.md .cursorrules
cp AGENTS.md .github/copilot-instructions.md
```

---

*Greybeard AI Rules — Tool Comparison*
