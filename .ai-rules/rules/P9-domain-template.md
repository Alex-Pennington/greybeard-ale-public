# P9 — Domain Knowledge Template

**Priority:** Project-specific. Contains information unique to your domain.

---

## Purpose

P9 is where project-specific knowledge lives — the stuff that's NOT reusable across other projects. This separation keeps universal rules (P0-P3) clean and white-label ready.

---

## What Belongs in P9

| Include | Don't Include |
|---------|---------------|
| Domain constants | Generic coding rules |
| Industry terminology | Language conventions |
| Specification references | Error handling patterns |
| Business rules | Architecture (that's P1) |
| Protocol details | Code patterns (that's P2) |
| External API quirks | Anti-patterns (that's P3) |

---

## Template

```markdown
# P9 — Domain Knowledge: {PROJECT_NAME}

> **Domain:** {industry/field}
> **Standards:** {list relevant specs}
> **Updated:** {date}

---

## Terminology

| Term | Definition |
|------|------------|
| {term} | {definition in plain language} |
| {term} | {definition in plain language} |

---

## Constants

```{language}
// {Category}
#define {NAME} {VALUE}  // {explanation}

// {Category}
{NAME} = {VALUE}  # {explanation}
```

---

## Business Rules

1. **{Rule name}**
   {Explanation of when/how this applies}

2. **{Rule name}**
   {Explanation}

---

## External Specifications

| Spec | Version | Relevant Sections |
|------|---------|-------------------|
| {name} | {version} | {sections we implement} |

Key requirements from specs:
- {requirement 1}
- {requirement 2}

---

## Protocol Details

### {Protocol Name}

**Format:**
```
{show message format}
```

**Example:**
```
{show example message}
```

**Quirks:**
- {edge case or gotcha}
- {edge case or gotcha}

---

## External API Notes

### {Service Name}

**Endpoint:** `{base_url}`
**Auth:** {auth method}

**Quirks:**
- {Rate limit details}
- {Known bugs or workarounds}
- {Undocumented behavior}

---

## Domain-Specific Validation

### {Data Type}

**Valid values:** {range or enum}
**Edge cases:**
- {edge case 1}
- {edge case 2}

---

## Historical Context

{Why certain decisions were made}
{Legacy constraints we must work around}
{Things that look wrong but are intentional}
```

---

## Examples by Domain

### Example: Radio Communications (WWV)

```markdown
## Constants

```c
#define WWV_TICK_FREQ_HZ        1000    // WWV tick tone frequency
#define WWVH_TICK_FREQ_HZ       1200    // WWVH tick tone frequency
#define WWV_TICK_DURATION_MS    5       // Standard tick pulse width
#define WWV_MARKER_DURATION_MS  800     // Minute marker width
```

## Business Rules

1. **No tick at seconds 29 and 59**
   The tick is suppressed to make room for station ID

2. **800ms marker at second 0**
   Longer pulse marks the top of each minute
```

### Example: E-commerce

```markdown
## Terminology

| Term | Definition |
|------|------------|
| SKU | Stock Keeping Unit - unique product identifier |
| Fulfillment | Process of picking, packing, shipping |
| Drop ship | Ship direct from vendor to customer |

## Business Rules

1. **Free shipping threshold**
   Orders over $75 get free shipping (configurable)

2. **Inventory reserve**
   Items reserved for 15 minutes during checkout
```

### Example: Financial

```markdown
## Constants

```python
SETTLEMENT_DAYS = 2  # T+2 settlement
MAX_TRADE_SIZE = 100000  # Per-trade limit
MARKET_OPEN = time(9, 30)  # EST
MARKET_CLOSE = time(16, 0)  # EST
```

## External API Notes

### Bloomberg API

**Quirk:** Rate limit is per-symbol, not per-request
**Workaround:** Batch requests by symbol, not by time
```

---

## Keeping P9 Current

P9 needs more frequent updates than P0-P3:

- [ ] Review when adding new integrations
- [ ] Update when external APIs change
- [ ] Add terminology as team grows
- [ ] Document "why" for non-obvious decisions

---

*Greybeard AI Rules — P9 Domain Knowledge Template*
