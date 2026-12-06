# P1 — Architecture Documentation

**Priority:** High. Defines system structure that all code must respect.

---

## Purpose

The P1 section provides AI assistants with a mental model of your system. Without this, AI will:
- Put code in wrong locations
- Break architectural boundaries
- Create coupling where isolation is required
- Duplicate functionality that exists elsewhere

---

## What to Include

### 1. ASCII Architecture Diagram

Keep it under 20 lines. Show data/signal flow, not every file.

**Example — Web Application:**
```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Browser   │────▶│   API       │────▶│  Database   │
│  (React)    │     │  (FastAPI)  │     │ (Postgres)  │
└─────────────┘     └─────────────┘     └─────────────┘
       │                   │
       │                   ▼
       │            ┌─────────────┐
       └───────────▶│   Cache     │
                    │  (Redis)    │
                    └─────────────┘
```

**Example — Signal Processing:**
```
Audio Input (48 kHz)
       │
       ▼
┌──────────────────────────────────────┐
│         Channel Filters              │
│  ┌────────────┐  ┌────────────┐     │
│  │ Detection  │  │  Display   │     │
│  │ Path (50k) │  │ Path (12k) │     │
│  └─────┬──────┘  └─────┬──────┘     │
└────────┼───────────────┼────────────┘
         │               │
         ▼               ▼
    Detectors        Waterfall
```

**Example — Microservices:**
```
                    ┌─────────────┐
                    │   Gateway   │
                    └──────┬──────┘
         ┌─────────────────┼─────────────────┐
         ▼                 ▼                 ▼
   ┌──────────┐     ┌──────────┐     ┌──────────┐
   │  Users   │     │  Orders  │     │ Inventory│
   │ Service  │     │ Service  │     │ Service  │
   └────┬─────┘     └────┬─────┘     └────┬─────┘
        │                │                │
        └────────────────┴────────────────┘
                         │
                    ┌────▼────┐
                    │  Queue  │
                    │ (Kafka) │
                    └─────────┘
```

### 2. Key Architectural Principle

State the ONE rule that governs your architecture:

- "All data flows through the API layer — no direct database access from frontend"
- "Detection path and display path NEVER share state"
- "Each microservice owns its data — no shared databases"
- "All external calls go through the adapter layer"

### 3. Boundary Rules

Explicitly state what CANNOT cross boundaries:

```markdown
## Boundaries

| From | To | Allowed |
|------|-----|---------|
| Frontend | API | HTTP only |
| API | Database | Via ORM only |
| Service A | Service B | Via message queue |
| Detection | Display | NEVER |
```

### 4. Dependency Direction

Show which components can depend on which:

```
         Core (no dependencies)
              ▲
              │
         Domain Logic
              ▲
              │
         Application Services
              ▲
              │
         Infrastructure/UI
```

Rule: Dependencies point INWARD. Core never imports from outer layers.

---

## Template

```markdown
## Architecture Overview

{ASCII diagram - max 20 lines}

**Key Principle:** {One sentence rule}

### Boundaries

| Component | Can Access | Cannot Access |
|-----------|------------|---------------|
| {name} | {list} | {list} |

### Dependency Direction

{Diagram or description}

### Data Flow

1. {Step 1}
2. {Step 2}
3. {Step 3}
```

---

## Common Mistakes

| Mistake | Why It's Bad |
|---------|--------------|
| Diagram too detailed | AI gets lost, misses the point |
| No stated principle | AI doesn't know what to preserve |
| Missing boundaries | AI creates coupling |
| Outdated diagram | AI follows wrong structure |

---

## When to Update

Update P1 documentation when:
- Adding a new major component
- Changing data flow direction
- Adding a new integration
- Splitting or merging services

---

*Greybeard AI Rules — P1 Architecture Documentation*
