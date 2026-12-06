# {PROJECT_NAME} — AI Coding Instructions

> **Version:** 1.0  
> **Updated:** {DATE}  
> **Maintainer:** {NAME}  
> **Language:** C (C11 or later)

---

## P0 — Critical Rules

1. **No unauthorized additions.** Do not add features, flags, modes, or files without explicit instruction. ASK FIRST.
2. **Minimal scope.** Fix only what's requested. One change at a time.
3. **Suggest before acting.** Explain your plan, wait for confirmation.
4. **Verify before modifying.** Run `git status`, read files before editing. Never run destructive commands blindly.
5. **Describe problems, don't fix them.** If you see an issue outside the current task, report it — don't fix it.

⚠️ **State these rules at the start of complex responses.**

---

## Architecture Overview

```
{Replace with your project's architecture}

┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Input     │────▶│  Processing │────▶│   Output    │
│             │     │             │     │             │
└─────────────┘     └─────────────┘     └─────────────┘
```

**Key principle:** {STATE YOUR MAIN ARCHITECTURAL CONSTRAINT}

---

## Key Directories

| Path | Purpose |
|------|---------|
| `src/` | Source files (.c) |
| `include/` | Public headers (.h) |
| `lib/` | Third-party libraries |
| `test/` | Unit tests |
| `tools/` | Utility programs |
| `docs/` | Documentation |

---

## Build & Verify

```bash
# Debug build
make debug
# or: cmake -DCMAKE_BUILD_TYPE=Debug .. && make

# Release build
make release
# or: cmake -DCMAKE_BUILD_TYPE=Release .. && make

# Run tests
make test

# Clean
make clean
```

**Rule 4 requires:** After ANY code change, verify it compiles before reporting success.

---

## Code Patterns

### Pattern: Module with Opaque Type

**Used in:** Any module with internal state

```c
// header.h - Public API
typedef struct my_module my_module_t;

my_module_t *my_module_create(const config_t *cfg);
void my_module_destroy(my_module_t *m);
int my_module_process(my_module_t *m, const input_t *in, output_t *out);

// source.c - Implementation
struct my_module {
    // Private fields here
    float internal_state;
    buffer_t *buffer;
};

my_module_t *my_module_create(const config_t *cfg) {
    my_module_t *m = calloc(1, sizeof(*m));
    if (!m) return NULL;
    // Initialize...
    return m;
}

void my_module_destroy(my_module_t *m) {
    if (!m) return;
    // Cleanup...
    free(m);
}
```

### Pattern: Callback Registration

```c
typedef void (*event_callback_fn)(const event_t *event, void *user_data);

void module_set_callback(module_t *m, event_callback_fn cb, void *user_data);
```

### Pattern: Error Handling

```c
// Return error codes, not exceptions
typedef enum {
    RESULT_OK = 0,
    RESULT_ERR_INVALID_PARAM,
    RESULT_ERR_NO_MEMORY,
    RESULT_ERR_IO
} result_t;

result_t do_operation(input_t *in, output_t *out);

// Usage:
result_t res = do_operation(&input, &output);
if (res != RESULT_OK) {
    log_error("Operation failed: %d", res);
    return res;
}
```

---

## Anti-Patterns (DO NOT)

| ❌ Don't | Why |
|----------|-----|
| Add `malloc` without matching `free` | Memory leak |
| Use global variables for module state | Hidden state, thread-unsafe |
| Cast away `const` | Breaks contracts |
| Use `sprintf` (use `snprintf`) | Buffer overflow risk |
| Add error handling "improvements" unrequested | Changes behavior |
| Refactor while fixing bugs | Scope creep |
| Assume struct layout | Alignment/padding issues |

---

## Memory Rules

- Every `malloc`/`calloc` needs a documented owner and free path
- Use `calloc` over `malloc` + `memset` for zero-initialized memory
- Check return values of memory allocations
- Document ownership transfer in function comments

---

## Frozen Files

| File | Status | Reason |
|------|--------|--------|
| `src/core/main.c` | FROZEN | Stable entry point |
| `include/api.h` | FROZEN | Public API, breaking changes |

---

## Dependencies

| Library | Version | Purpose |
|---------|---------|---------|
| {lib} | {version} | {purpose} |

**Rule:** Do not add dependencies without explicit approval.

---

## Compiler Warnings

Treat warnings as errors. Code must compile cleanly with:

```bash
-Wall -Wextra -Werror -pedantic
```

---

## Platform Considerations

```c
#ifdef _WIN32
    // Windows-specific code
#else
    // POSIX code
#endif
```

Document any platform-specific code clearly.

---

## Session Health

If you find yourself:
- Trying the same fix repeatedly
- Adding casts to silence warnings
- Unable to track memory ownership

Stop and say: "I need to re-read the code and understand the ownership model."

---

*Greybeard AI Rules — C Project Template*
