# {PROJECT_NAME} — AI Coding Instructions

> **Version:** 1.0  
> **Updated:** {DATE}  
> **Maintainer:** {NAME}  
> **Language:** Python 3.10+

---

## P0 — Critical Rules

1. **No unauthorized additions.** Do not add features, files, or dependencies not explicitly requested. ASK FIRST.
2. **Minimal scope.** Fix only what's requested. One change at a time.
3. **Suggest before acting.** Explain your plan, wait for confirmation.
4. **Verify before modifying.** Read files before editing. Run tests after changes.
5. **Describe problems, don't fix them.** Report issues outside current task. Don't fix.

⚠️ **State these rules at the start of complex responses.**

---

## Architecture Overview

```
{Replace with your project's architecture}

┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   CLI/API   │────▶│   Services  │────▶│    Data     │
│   Layer     │     │   Layer     │     │    Layer    │
└─────────────┘     └─────────────┘     └─────────────┘
```

**Key principle:** {STATE YOUR MAIN ARCHITECTURAL CONSTRAINT}

---

## Key Directories

| Path | Purpose |
|------|---------|
| `src/{package}/` | Main package source |
| `src/{package}/api/` | API endpoints/CLI |
| `src/{package}/services/` | Business logic |
| `src/{package}/models/` | Data models |
| `tests/` | Test files |
| `docs/` | Documentation |

---

## Build & Verify

```bash
# Install dependencies
pip install -e ".[dev]"
# or: poetry install

# Run tests
pytest
# or: python -m pytest tests/

# Type checking
mypy src/

# Linting
ruff check src/
# or: flake8 src/

# Format check
black --check src/
```

**Rule 4 requires:** After ANY code change, verify tests pass before reporting success.

---

## Code Patterns

### Pattern: Service Layer

```python
from typing import Optional
from dataclasses import dataclass

@dataclass
class UserService:
    """Handles user business logic."""
    
    repository: UserRepository
    
    def get_user(self, user_id: int) -> Optional[User]:
        """Get user by ID."""
        return self.repository.get_by_id(user_id)
    
    def create_user(self, name: str, email: str) -> User:
        """Create a new user."""
        user = User(name=name, email=email)
        return self.repository.save(user)
```

### Pattern: Result Type

```python
from dataclasses import dataclass
from typing import TypeVar, Generic

T = TypeVar('T')
E = TypeVar('E')

@dataclass
class Ok(Generic[T]):
    value: T

@dataclass  
class Err(Generic[E]):
    error: E

Result = Ok[T] | Err[E]

def process_data(input: str) -> Result[Data, str]:
    if not validate(input):
        return Err("Invalid input")
    return Ok(transform(input))
```

### Pattern: Repository

```python
from abc import ABC, abstractmethod
from typing import Optional, List

class UserRepository(ABC):
    """Abstract repository for user persistence."""
    
    @abstractmethod
    def get_by_id(self, user_id: int) -> Optional[User]:
        pass
    
    @abstractmethod
    def save(self, user: User) -> User:
        pass
    
    @abstractmethod
    def find_by_email(self, email: str) -> Optional[User]:
        pass
```

### Pattern: Configuration

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    """Application settings from environment."""
    
    database_url: str
    api_key: str
    debug: bool = False
    
    class Config:
        env_file = ".env"

settings = Settings()
```

---

## Type Hints

This project uses strict type hints. All functions must have:
- Parameter type annotations
- Return type annotations
- `Optional[]` for nullable values
- `list[]` over `List[]` (Python 3.9+)

```python
# ✅ Correct
def process(data: str, count: int = 10) -> list[Result]:
    ...

# ❌ Wrong
def process(data, count=10):
    ...
```

---

## Anti-Patterns (DO NOT)

| ❌ Don't | Why |
|----------|-----|
| Use bare `except:` | Catches too much, hides bugs |
| Use `from x import *` | Pollutes namespace |
| Modify mutable default arguments | Shared state bug |
| Skip type hints | Inconsistent with codebase |
| Add `print()` for debugging | Use logging |
| Catch and ignore exceptions | Silent failures |
| Use `assert` for validation | Disabled in production |

---

## Error Handling

```python
# ✅ Correct: Specific exceptions
try:
    result = risky_operation()
except SpecificError as e:
    logger.error("Operation failed: %s", e)
    raise ServiceError("Failed to process") from e

# ❌ Wrong: Bare except
try:
    result = risky_operation()
except:
    pass
```

---

## Logging

```python
import logging

logger = logging.getLogger(__name__)

# Use appropriate levels
logger.debug("Detailed info for debugging")
logger.info("Normal operation info")
logger.warning("Something unexpected but handled")
logger.error("Error that needs attention")
logger.exception("Error with traceback")
```

---

## Frozen Files

| File | Status | Reason |
|------|--------|--------|
| `src/{package}/__init__.py` | FROZEN | Package exports |
| `src/{package}/config.py` | FROZEN | Configuration |

---

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| pydantic | ^2.0 | Data validation |
| pytest | ^7.0 | Testing |

**Rule:** Do not add dependencies without explicit approval. Update `pyproject.toml` only when asked.

---

## Testing

```python
import pytest
from mypackage.services import UserService

class TestUserService:
    def test_get_user_returns_user(self):
        # Arrange
        service = UserService(repository=FakeRepository())
        
        # Act
        result = service.get_user(1)
        
        # Assert
        assert result is not None
        assert result.id == 1
    
    def test_get_user_returns_none_for_missing(self):
        service = UserService(repository=FakeRepository())
        assert service.get_user(999) is None
```

---

## Session Health

If you find yourself:
- Adding `# type: ignore` comments
- Skipping tests to make changes faster
- Using `Any` type to avoid errors

Stop and say: "I should understand the types before proceeding."

---

*Greybeard AI Rules — Python Project Template*
