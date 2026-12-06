# SESSION: SMS Director

**Load this file when working on messaging, inbox, deliveries tracking, or quotes.**

> Example session file from Phoenix Nest Communications Hub (Flask + SQLite)

---

## Scope

This session covers ONLY:
- `app/director/` - Main application blueprint
- `app/services/sms_service.py` - SMS sending
- `app/services/consent_service.py` - Opt-in/opt-out tracking
- `app/services/message_router.py` - Inbound message handling
- `app/webhooks/` - Quo/OpenPhone webhook handlers

This session does NOT cover:
- Scheduler calendar (use SESSION_scheduler.md)
- Authentication (use SESSION_auth.md)
- Database internals (use SESSION_database.md)

---

## File Map

```
app/director/
  __init__.py         # Blueprint (director_bp)
  routes.py           # All page routes + API endpoints

app/services/
  sms_service.py      # SMSService - send via Quo API
  consent_service.py  # ConsentService - opt-in/out tracking
  message_router.py   # MessageRouter - inbound handling

app/webhooks/
  __init__.py         # Blueprint (webhooks_bp)
  routes.py           # /webhook/quo endpoints
  handlers/
    quo_handler.py    # Process Quo events
    signature.py      # Verify webhook signatures
```

---

## Webhook Flow

```
1. Quo sends POST to /webhook/quo/sms or /webhook/quo/call
2. @webhook_auth_required verifies X-Openphone-Signature
3. quo_handler.py processes event type
4. Message logged to database
5. Auto-responses sent if configured
6. STOP/START handled automatically
```

---

## Consent Categories

| Category | Requires Opt-in | Auto Stop |
|----------|-----------------|-----------|
| transactional | No | No |
| delivery_updates | Yes | Yes |
| marketing | Yes (double) | Yes |

---

## Critical Rules

1. **Always check consent before marketing** - Use `consent_service.can_send()`
2. **STOP must work** - Never ignore opt-out requests
3. **Phone normalization** - Use `normalize_phone()` helper
4. **Log all messages** - Every send/receive goes to database

---

## Off-Limits

Do not touch in an SMS Director session:
- `app/scheduler/*` (use SESSION_scheduler.md)
- `app/services/database.py` (use SESSION_database.md)
- `app/auth/*` (use SESSION_auth.md)

---

## Verification Command

```bash
python -c "from app.services import sms_service, consent_service; print('SMS Services OK')"
python -c "from app.director import director_bp; print('Director Blueprint OK')"
```
