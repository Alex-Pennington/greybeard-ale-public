# SESSION: Authentication

**Load this file when working on login, session management, or access control.**

> Example session file from Phoenix Nest Communications Hub (Flask + SQLite)

---

## Scope

This session covers ONLY:
- `app/auth/` - Authentication blueprint
- `app/auth/decorators.py` - @login_required, @admin_required, etc.
- `app/auth/services.py` - AuthService class
- `app/templates/auth/` - Login page template
- Session management

This session does NOT cover:
- Route business logic (use module-specific sessions)
- Database layer (use SESSION_database.md)
- Odoo client internals (unless auth-specific)

---

## Current State: WORKING

As of 2026-01-04:
- Odoo-based authentication via `auth_service.authenticate()`
- Session stored in Flask session
- Decorators protect all internal routes
- API key auth for external integrations
- Webhook signature verification for Quo

---

## File Map

```
app/auth/
  __init__.py        # Blueprint definition (auth_bp)
  routes.py          # /login, /logout, /session-status
  services.py        # AuthService class - Odoo auth
  decorators.py      # @login_required, @admin_required, @api_key_required
  
app/templates/auth/
  login.html         # Login form
```

---

## Authentication Flow

```
1. User visits protected route
2. @login_required checks session['user']
3. If missing -> redirect to /auth/login
4. User submits credentials
5. auth_service.authenticate() calls Odoo
6. If valid -> auth_service.login(user) sets session
7. Redirect to original URL or dashboard
```

---

## Available Decorators

| Decorator | Purpose | Usage |
|-----------|---------|-------|
| `@login_required` | Require authenticated session | Most routes |
| `@admin_required` | Require admin permission | After @login_required |
| `@permission_required('X')` | Require specific permission | After @login_required |
| `@api_key_required` | Bearer token auth | External API calls |
| `@webhook_auth_required` | Quo signature verification | Webhook endpoints |

### Usage Pattern
```python
from ..auth.decorators import login_required, admin_required

@scheduler_bp.route('/admin/')
@login_required
@admin_required
def admin_page():
    ...
```

---

## Session Structure

```python
session['user'] = {
    'id': 123,           # Odoo user ID
    'name': 'John Doe',
    'email': 'john@example.com',
    'is_admin': True,
    'permissions': ['admin', 'manager']
}
```

Access in routes via:
- `session.get('user')` 
- `g.user` (set by @login_required)

---

## Critical Rules

1. **All internal routes need @login_required** - No exceptions
2. **Admin routes stack decorators** - @login_required THEN @admin_required
3. **Don't store passwords** - Odoo handles credential storage
4. **Session timeout** - Configured in Flask config
5. **Safe redirects only** - `is_safe_url()` validates return URLs

---

## Testing Checklist

After auth changes:
- [ ] `/auth/login` renders form
- [ ] Valid credentials redirect to dashboard
- [ ] Invalid credentials show error
- [ ] Protected route redirects when not logged in
- [ ] `/auth/logout` clears session
- [ ] API key auth works for `/quoapi/*` endpoints

---

## Off-Limits

Do not touch in an auth session:
- `app/services/database.py`
- Business logic in other blueprints
- Template content (except auth templates)

---

## Verification Command

```bash
python -c "from app.auth.decorators import login_required; print('Decorators OK')"
python -c "from app.auth.services import auth_service; print('AuthService OK')"
```
