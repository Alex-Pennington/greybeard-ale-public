# Setup Guide

Step-by-step instructions for adding Greybeard AI Rules to your project.

---

## Method 1: Submodule with Project Branch (Recommended)

This method lets you customize rules while still pulling updates from the base templates.

### Step 1: Add Submodule

```bash
cd your-project
git submodule add https://github.com/Alex-Pennington/greybeard-ai-rules.git .ai-rules
```

### Step 2: Create Project Branch

```bash
cd .ai-rules
git checkout -b project/your-project-name
```

### Step 3: Choose Your Starting Template

Pick a template that matches your project type:

| Template | Use For |
|----------|---------|
| `templates/minimal.md` | Any project (bare minimum) |
| `templates/c-project.md` | C/C++ projects |
| `templates/python-project.md` | Python projects |
| `templates/flask-app.md` | Flask web applications |
| `templates/odoo-module.md` | Odoo modules |

Copy your chosen template to the root files:

```bash
# Example: Using Flask template
cp templates/flask-app.md AGENTS.md
cp templates/flask-app.md .github/copilot-instructions.md
```

Or start fresh by editing the existing root files.

### Step 4: Customize for Your Project

Edit these files:

1. **`AGENTS.md`** — Main rules file
   - Update project name and version
   - Add your architecture diagram
   - List your key directories
   - Add your build commands
   - Define your code patterns
   - List your frozen files
   - Add domain knowledge

2. **`.github/copilot-instructions.md`** — GitHub Copilot specific
   - Same content, formatted for Copilot

3. **`CLAUDE.md`** — Claude Code specific (if using Claude)

4. **`.cursorrules`** — Cursor specific (if using Cursor)

### Step 5: Commit Your Customizations

```bash
git add -A
git commit -m "Customize rules for your-project-name"
git push -u origin project/your-project-name
```

### Step 6: Update Parent Project

```bash
cd ..  # Back to your main project
git add .ai-rules
git commit -m "Add AI rules submodule (project branch)"
```

### Step 7: Create Symlinks (Optional)

Some tools look for files in the project root:

**Linux/Mac:**
```bash
ln -s .ai-rules/AGENTS.md AGENTS.md
ln -s .ai-rules/CLAUDE.md CLAUDE.md
ln -s .ai-rules/.cursorrules .cursorrules
ln -s .ai-rules/.clinerules .clinerules
```

**Windows (PowerShell as Admin):**
```powershell
New-Item -ItemType SymbolicLink -Path "AGENTS.md" -Target ".ai-rules\AGENTS.md"
New-Item -ItemType SymbolicLink -Path "CLAUDE.md" -Target ".ai-rules\CLAUDE.md"
New-Item -ItemType SymbolicLink -Path ".cursorrules" -Target ".ai-rules\.cursorrules"
```

**Windows (without symlinks):**
```powershell
Copy-Item .ai-rules\AGENTS.md AGENTS.md
Copy-Item .ai-rules\CLAUDE.md CLAUDE.md
Copy-Item .ai-rules\.cursorrules .cursorrules
```

---

## Method 2: Copy Files Directly

If you don't want a submodule, just copy what you need.

### Minimal Setup

```bash
# Just AGENTS.md
curl -o AGENTS.md https://raw.githubusercontent.com/Alex-Pennington/greybeard-ai-rules/main/AGENTS.md
```

### GitHub Copilot Setup

```bash
mkdir -p .github
curl -o .github/copilot-instructions.md https://raw.githubusercontent.com/Alex-Pennington/greybeard-ai-rules/main/.github/copilot-instructions.md
```

### Full Setup

```bash
# Download all templates
curl -o AGENTS.md https://raw.githubusercontent.com/Alex-Pennington/greybeard-ai-rules/main/templates/minimal.md
curl -o CLAUDE.md https://raw.githubusercontent.com/Alex-Pennington/greybeard-ai-rules/main/CLAUDE.md
curl -o .cursorrules https://raw.githubusercontent.com/Alex-Pennington/greybeard-ai-rules/main/.cursorrules

mkdir -p .github
curl -o .github/copilot-instructions.md https://raw.githubusercontent.com/Alex-Pennington/greybeard-ai-rules/main/.github/copilot-instructions.md
```

---

## Pulling Updates from Main

When base templates are updated, pull changes into your project branch:

```bash
cd .ai-rules
git fetch origin main
git merge origin/main
# Resolve any conflicts (your customizations vs template updates)
git push
```

---

## Cloning a Project with AI Rules Submodule

When cloning a project that uses this submodule:

```bash
# Clone with submodules
git clone --recurse-submodules https://github.com/your/project.git

# Or if already cloned without submodules
git submodule update --init --recursive
```

To get your project branch:

```bash
cd .ai-rules
git checkout project/your-project-name
```

---

## Customization Checklist

Use this checklist when setting up rules for a new project:

### Required Changes

- [ ] Update project name in header
- [ ] Update version and date
- [ ] Add architecture diagram (ASCII)
- [ ] List key directories
- [ ] Add build/test commands
- [ ] List frozen files

### Recommended Changes

- [ ] Add project-specific code patterns
- [ ] Add project-specific anti-patterns
- [ ] Add domain knowledge (constants, terminology)
- [ ] Add dependency list

### Keep Unchanged

- [ ] P0 Critical Rules (the 5 core rules)
- [ ] Session health section
- [ ] Basic document structure

---

## Troubleshooting

### Symlinks Not Working on Windows

Windows requires elevated permissions for symlinks. Either:
1. Run PowerShell as Administrator
2. Enable Developer Mode in Windows Settings
3. Use file copies instead of symlinks

### Submodule Shows Wrong Branch

```bash
cd .ai-rules
git checkout project/your-project-name
cd ..
git add .ai-rules
git commit -m "Point submodule to project branch"
```

### AI Tool Not Reading Rules

1. Check file is in correct location for the tool
2. Verify markdown syntax is valid
3. Try starting a new chat session
4. Explicitly reference the rules file in your prompt

---

## Support

- **Issues:** https://github.com/Alex-Pennington/greybeard-ai-rules/issues
- **Discussions:** https://github.com/Alex-Pennington/greybeard-ai-rules/discussions

---

*Greybeard AI Rules — Setup Guide*
