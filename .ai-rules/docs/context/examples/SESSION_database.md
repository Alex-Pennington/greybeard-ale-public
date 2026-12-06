# SESSION: Database Layer

**Load this file when working on database-related tasks.**

> Example session file from Phoenix Nest Communications Hub (Flask + SQLite)

---

## Scope

This session covers ONLY:
- `app/services/database.py` - Database manager class
- Database schema changes
- New table additions
- Query methods

This session does NOT cover:
- Service layer logic (use SESSION_services.md)
- Routes or blueprints
- Templates or UI
- External API clients (Odoo, Quo)

---

## Current State: WORKING

As of 2026-01-04:
- `database.py` exists and is the canonical version
- 78KB, complete with all tables and methods
- Imports correctly in `app/services/__init__.py`

---

## File Map

```
app/services/
  database.py          <- THE ONLY database file. Do not create variants.
  
archive/database_variants/   <- Graveyard of failed attempts. Do not resurrect.
```

---

## Critical Rules

1. **NEVER rename database.py** - no .bak, no _new, no _fixed, no _final
2. **NEVER create variant files** - edit in place or don't edit
3. **Test after every change** - `flask run --debug` must start
4. **Small changes only** - one method at a time, verify import works

If you break it:
- `git checkout app/services/database.py`
- Do NOT create database_fixed.py

---

## Database Files (SQLite)

Located in `data/` directory:

| File | Purpose |
|------|---------|
| scheduler.db | Delivery slots, scheduled deliveries, blocked slots |
| sms.db | Messages, consent, templates |
| manufacturing.db | Production tracking |
| errors.db | Error logging |

---

## Key Classes

```python
class DatabaseManager:
    def get_connection(db_name: str) -> Connection
    def init_databases() -> None
    
    # Scheduler methods
    def get_scheduled_deliveries(slot_date: str) -> list
    def schedule_delivery(...) -> dict
    def unschedule_delivery(delivery_id: int) -> bool
    
    # Slot methods  
    def get_slot_availability(slot_date: str) -> dict
    def block_slot(...) -> None
    def unblock_slot(...) -> None
    
    # SMS methods
    def log_message(...) -> int
    def get_consent(phone: str) -> dict
    def set_consent(...) -> None

# Singleton
db = DatabaseManager()
```

---

## Adding a New Method

1. Read existing database.py first
2. Find the relevant section (scheduler, sms, etc.)
3. Add method following existing patterns
4. Test: `flask shell` then `from app.services import db`
5. Verify no import errors

---

## Schema Changes

If you need to add a table:
1. Add CREATE TABLE in `init_databases()`
2. Add any seed data
3. Run `flask init-db`
4. Add query methods
5. Test

DO NOT modify existing table schemas without migration plan.

---

## Off-Limits

Do not touch these files in a database session:
- `app/__init__.py`
- `app/services/__init__.py` (unless adding new export)
- Any blueprint routes
- Any templates

---

## History

| Date | Change | Result |
|------|--------|--------|
| 2026-01-02 | Multiple agents created database_*.py variants | Broken imports |
| 2026-01-04 | Renamed database_final.py to database.py | Fixed |

---

## Verification Command

After any change:
```bash
cd phoenix-nest-refactor-plan
python -c "from app.services import db; print('OK')"
```

If this fails, you broke it. Revert immediately.
