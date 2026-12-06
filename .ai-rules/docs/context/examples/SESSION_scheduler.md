# SESSION: Scheduler Module

**Load this file when working on delivery scheduling features.**

> Example session file from Phoenix Nest Communications Hub (Flask + SQLite)

---

## Scope

This session covers ONLY:
- `app/scheduler/` - Routes and API blueprint
- `app/services/slot_service.py` - Slot availability logic
- `app/services/scheduler_config.py` - Slot definitions, trucks, drivers
- `app/templates/scheduler/` - Calendar UI templates
- `app/public/routes.py` - Public booking API (scheduler endpoints only)

This session does NOT cover:
- SMS/messaging (use SESSION_sms_director.md)
- Authentication logic (use SESSION_auth.md)
- Database layer internals (use SESSION_database.md)
- Driver mobile interface (separate module)

---

## Current State: WORKING

As of 2026-01-04:
- Calendar view renders at `/scheduler/`
- Admin view at `/scheduler/admin/`
- Internal API at `/scheduler/api/*` (13 endpoints)
- Public API at `/scheduler/public/api/*` (4 endpoints)
- Web booking flow complete with payment verification

---

## File Map

```
app/scheduler/
  __init__.py          # Blueprint definitions (scheduler_bp, scheduler_api_bp)
  routes.py            # Page routes: /, /admin/, /delivery/<id>
  api.py               # Internal API: /api/slots, /api/assign, etc.

app/services/
  slot_service.py      # SlotService class - availability calculations
  scheduler_config.py  # DELIVERY_SLOTS, DELIVERY_DAYS, trucks, drivers

app/public/
  routes.py            # Public endpoints (search for "scheduler/public")

app/templates/scheduler/
  calendar.html        # Main week view
  admin.html           # Configuration page
```

---

## Key Data Structures

### DELIVERY_SLOTS (scheduler_config.py)
```python
DELIVERY_SLOTS = {
    'early_morning': {'label': 'Early Morning', 'start': '06:00', 'end': '09:00', 'capacity': 2},
    'mid_morning':   {'label': 'Mid Morning',   'start': '09:00', 'end': '11:00', 'capacity': 2},
    'noon':          {'label': 'Noon',          'start': '11:00', 'end': '13:00', 'capacity': 2},
    'afternoon':     {'label': 'Afternoon',     'start': '13:00', 'end': '16:00', 'capacity': 2},
}
```

### Database Tables (scheduler.db)
- `scheduled_deliveries` - Assigned deliveries (picking_id, slot_date, slot_key, truck_id)
- `web_slots` - Which slots allow online booking
- `blocked_slots` - Weather/holiday blocks
- `placeholder_deliveries` - Ghost bookings for planning

---

## Internal API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/scheduler/api/slots` | GET | Week data with all deliveries |
| `/scheduler/api/slot-availability` | GET | Single date availability |
| `/scheduler/api/assign` | POST | Assign delivery to slot |
| `/scheduler/api/unassign` | POST | Remove delivery from slot |
| `/scheduler/api/update-status` | POST | Change delivery status |
| `/scheduler/api/web-slots` | GET | Get web-enabled slots |
| `/scheduler/api/web-slots/toggle` | POST | Enable/disable web booking |
| `/scheduler/api/blocked-slots` | GET | Get blocked slots |
| `/scheduler/api/blocked-slots/toggle` | POST | Block/unblock slot |
| `/scheduler/api/placeholders` | GET/POST | Manage placeholders |
| `/scheduler/api/unassigned` | GET | Odoo deliveries not yet scheduled |
| `/scheduler/api/calendar/sync` | POST | Google Calendar sync |

---

## Public API Endpoints (CORS-enabled, no auth)

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/scheduler/public/api/next-available` | GET | Next open slot + next web-bookable |
| `/scheduler/public/api/week-availability` | GET | 7-day schedule with status |
| `/scheduler/public/api/available-slots` | GET | Web-bookable slots only |
| `/scheduler/public/api/validate-order` | POST | Verify order for self-scheduling |
| `/scheduler/public/api/book` | POST | Customer self-booking |

---

## Critical Rules

1. **Capacity = slots * trucks** - Each slot's capacity multiplied by active truck count
2. **Web slots must be explicitly enabled** - Default is NOT web-bookable
3. **Blocked slots override everything** - Weather/holidays block all bookings
4. **Public endpoints have CORS** - Use `cors_response()` helper
5. **Odoo is source of truth** for order/picking data

---

## Testing Checklist

After scheduler changes:
- [ ] `/scheduler/` loads without error
- [ ] `/scheduler/api/slots?week=YYYY-Www` returns JSON
- [ ] `/scheduler/api/assign` creates record in scheduled_deliveries
- [ ] `/scheduler/public/api/next-available` returns correct slot
- [ ] Web booking respects capacity limits

---

## Off-Limits

Do not touch in a scheduler session:
- `app/services/database.py` (use SESSION_database.md)
- `app/auth/*` (use SESSION_auth.md)
- `app/director/*` (use SESSION_sms_director.md)
- `app/driver/*` (separate module)

---

## Verification Command

```bash
python -c "from app.services.slot_service import slot_service; print('SlotService OK')"
python -c "from app.scheduler import scheduler_bp, scheduler_api_bp; print('Blueprints OK')"
```
