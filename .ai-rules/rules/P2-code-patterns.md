# P2 — Code Patterns

**Priority:** Medium-high. Defines how code should be structured.

---

## Purpose

Code patterns show AI assistants the EXACT structure to follow. Without patterns:
- AI invents incompatible APIs
- Inconsistent error handling across files
- Different naming conventions in each module
- Impossible to review or maintain

---

## Pattern Documentation Template

For each pattern, document:

```markdown
### Pattern: {NAME}

**Used in:** {list of files/modules using this pattern}

**When to use:** {conditions that trigger this pattern}

**Directory structure:**
```
src/feature/
├── feature.c           // What this file contains
├── feature_internal.h  // What this file contains
└── feature_test.c      // What this file contains
```

**API shape:**
```{language}
// The exact function signatures to follow
```

**Example implementation:**
```{language}
// Minimal working example
```

**Anti-pattern:**
```{language}
// What NOT to do
```
```

---

## Common Patterns Library

### Pattern: Module with Opaque Type (C)

**When to use:** Any module that manages internal state

```c
// header.h - Public API
typedef struct my_module my_module_t;  // Opaque

my_module_t *my_module_create(const config_t *cfg);
void my_module_destroy(my_module_t *m);
int my_module_process(my_module_t *m, const input_t *in, output_t *out);

// source.c - Implementation
struct my_module {
    // Private fields
};
```

### Pattern: Factory Function (Python)

**When to use:** Creating objects with complex initialization

```python
def create_processor(config: Config) -> Processor:
    """Create and configure a Processor instance."""
    processor = Processor()
    processor.configure(config)
    processor.validate()
    return processor
```

### Pattern: Result Type (TypeScript)

**When to use:** Operations that can fail

```typescript
type Result<T, E = Error> = 
  | { ok: true; value: T }
  | { ok: false; error: E };

function processData(input: string): Result<Data> {
  if (!validate(input)) {
    return { ok: false, error: new ValidationError("Invalid input") };
  }
  return { ok: true, value: transform(input) };
}
```

### Pattern: Callback Registration (C)

**When to use:** Event-driven systems

```c
typedef void (*event_callback_fn)(const event_t *event, void *user_data);

void module_set_callback(module_t *m, event_callback_fn cb, void *user_data);

// Usage
void my_handler(const event_t *event, void *user_data) {
    MyContext *ctx = (MyContext *)user_data;
    // Handle event
}

module_set_callback(m, my_handler, &my_context);
```

### Pattern: Builder (Python/TypeScript)

**When to use:** Objects with many optional parameters

```python
class QueryBuilder:
    def __init__(self):
        self._filters = []
        self._limit = None
        
    def filter(self, field: str, value: Any) -> "QueryBuilder":
        self._filters.append((field, value))
        return self
        
    def limit(self, n: int) -> "QueryBuilder":
        self._limit = n
        return self
        
    def build(self) -> Query:
        return Query(filters=self._filters, limit=self._limit)

# Usage
query = QueryBuilder().filter("status", "active").limit(10).build()
```

### Pattern: Repository (Database Access)

**When to use:** Data persistence layer

```python
class UserRepository:
    def __init__(self, session: Session):
        self._session = session
    
    def get_by_id(self, user_id: int) -> User | None:
        return self._session.query(User).get(user_id)
    
    def save(self, user: User) -> User:
        self._session.add(user)
        self._session.commit()
        return user
```

### Pattern: Service Layer

**When to use:** Business logic that spans multiple repositories

```python
class OrderService:
    def __init__(self, orders: OrderRepository, inventory: InventoryRepository):
        self._orders = orders
        self._inventory = inventory
    
    def place_order(self, order: Order) -> Result[Order, str]:
        if not self._inventory.check_availability(order.items):
            return Err("Items not available")
        
        self._inventory.reserve(order.items)
        return Ok(self._orders.save(order))
```

---

## Documenting Your Patterns

1. **Start with what exists** — Document patterns already in your codebase
2. **Be specific** — Show exact function signatures, not abstractions
3. **Include anti-patterns** — Show what NOT to do
4. **Keep examples minimal** — Just enough to understand the pattern
5. **Reference real files** — "See `src/auth/auth_service.py` for example"

---

## Pattern Inheritance

For large projects, organize patterns hierarchically:

```
rules/
├── P2-patterns-core.md      # Patterns used everywhere
├── P2-patterns-api.md       # API-specific patterns
├── P2-patterns-data.md      # Database patterns
└── P2-patterns-ui.md        # Frontend patterns
```

---

*Greybeard AI Rules — P2 Code Patterns*
