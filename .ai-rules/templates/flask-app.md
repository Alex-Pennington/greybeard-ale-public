# {PROJECT_NAME} — AI Coding Instructions

> **Version:** 1.0  
> **Updated:** {DATE}  
> **Maintainer:** {NAME}  
> **Framework:** Flask with SQLAlchemy

---

## P0 — Critical Rules

1. **No unauthorized additions.** Do not add routes, models, or dependencies not explicitly requested. ASK FIRST.
2. **Minimal scope.** Fix only what's requested. One change at a time.
3. **Suggest before acting.** Explain your plan, wait for confirmation.
4. **Verify before modifying.** Read files before editing. Test endpoints after changes.
5. **Describe problems, don't fix them.** Report issues outside current task. Don't fix.

⚠️ **State these rules at the start of complex responses.**

---

## Architecture Overview

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Routes    │────▶│  Services   │────▶│   Models    │
│ (Blueprints)│     │  (Logic)    │     │ (SQLAlchemy)│
└─────────────┘     └─────────────┘     └─────────────┘
       │                                       │
       │                                       ▼
       │                               ┌─────────────┐
       └──────────────────────────────▶│  Templates  │
                                       │  (Jinja2)   │
                                       └─────────────┘
```

**Key principle:** Routes handle HTTP, Services handle logic, Models handle data.

---

## Key Directories

| Path | Purpose |
|------|---------|
| `app/` | Main application package |
| `app/routes/` | Blueprint route handlers |
| `app/services/` | Business logic |
| `app/models/` | SQLAlchemy models |
| `app/templates/` | Jinja2 templates |
| `app/static/` | CSS, JS, images |
| `migrations/` | Alembic migrations |
| `tests/` | Test files |

---

## Build & Verify

```bash
# Install dependencies
pip install -e ".[dev]"

# Run development server
flask run --debug

# Run tests
pytest

# Database migrations
flask db migrate -m "Description"
flask db upgrade

# Lint
ruff check app/
```

---

## Code Patterns

### Pattern: Blueprint Route

```python
# app/routes/users.py
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.services.user_service import UserService

bp = Blueprint('users', __name__, url_prefix='/users')

@bp.route('/')
def index():
    """List all users."""
    users = UserService.get_all()
    return render_template('users/index.html', users=users)

@bp.route('/<int:user_id>')
def show(user_id: int):
    """Show single user."""
    user = UserService.get_by_id(user_id)
    if not user:
        flash('User not found', 'error')
        return redirect(url_for('users.index'))
    return render_template('users/show.html', user=user)

@bp.route('/create', methods=['GET', 'POST'])
def create():
    """Create new user."""
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        
        user, error = UserService.create(name=name, email=email)
        if error:
            flash(error, 'error')
            return render_template('users/create.html')
        
        flash('User created', 'success')
        return redirect(url_for('users.show', user_id=user.id))
    
    return render_template('users/create.html')
```

### Pattern: Service Layer

```python
# app/services/user_service.py
from typing import Optional, Tuple
from app.models import User, db

class UserService:
    """Business logic for users."""
    
    @staticmethod
    def get_all() -> list[User]:
        return User.query.all()
    
    @staticmethod
    def get_by_id(user_id: int) -> Optional[User]:
        return User.query.get(user_id)
    
    @staticmethod
    def create(name: str, email: str) -> Tuple[Optional[User], Optional[str]]:
        """Create user. Returns (user, None) or (None, error_message)."""
        if not name or not email:
            return None, "Name and email required"
        
        if User.query.filter_by(email=email).first():
            return None, "Email already exists"
        
        user = User(name=name, email=email)
        db.session.add(user)
        db.session.commit()
        return user, None
```

### Pattern: SQLAlchemy Model

```python
# app/models/user.py
from datetime import datetime
from app import db

class User(db.Model):
    """User model."""
    
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    orders = db.relationship('Order', backref='user', lazy='dynamic')
    
    def __repr__(self):
        return f'<User {self.email}>'
```

### Pattern: Form Handling

```python
# For simple forms, use request.form directly
name = request.form.get('name', '').strip()

# For complex forms, use WTForms
from flask_wtf import FlaskForm
from wtforms import StringField, validators

class UserForm(FlaskForm):
    name = StringField('Name', validators=[validators.DataRequired()])
    email = StringField('Email', validators=[validators.Email()])
```

---

## Template Patterns

### Base Template

```html
<!-- app/templates/base.html -->
<!DOCTYPE html>
<html>
<head>
    <title>{% block title %}{% endblock %} - {PROJECT}</title>
    <link rel="stylesheet" href="{{ url_for('static', filename='css/style.css') }}">
</head>
<body>
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="flash flash-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}
    
    {% block content %}{% endblock %}
    
    <script src="{{ url_for('static', filename='js/app.js') }}"></script>
</body>
</html>
```

### Page Template

```html
<!-- app/templates/users/index.html -->
{% extends "base.html" %}

{% block title %}Users{% endblock %}

{% block content %}
<h1>Users</h1>
<ul>
{% for user in users %}
    <li><a href="{{ url_for('users.show', user_id=user.id) }}">{{ user.name }}</a></li>
{% endfor %}
</ul>
{% endblock %}
```

---

## Anti-Patterns (DO NOT)

| ❌ Don't | Why |
|----------|-----|
| Put business logic in routes | Untestable, violates separation |
| Use raw SQL without parameterization | SQL injection |
| Commit in routes (use service layer) | Transaction management |
| Add routes without blueprints | Organization |
| Store secrets in code | Security |
| Skip CSRF protection | Security |
| Modify migrations after they're run | Database corruption |

---

## Database Rules

- **Never modify migrations** that have been run in production
- **Always use service layer** for database operations
- **Use db.session.commit()** only in service layer
- **Handle IntegrityError** for unique constraints
- **Use lazy='dynamic'** for large relationships

---

## Frozen Files

| File | Status | Reason |
|------|--------|--------|
| `app/__init__.py` | FROZEN | App factory |
| `app/config.py` | FROZEN | Configuration |
| `migrations/` | FROZEN | Never modify run migrations |

---

## Dependencies

| Package | Purpose |
|---------|---------|
| Flask | Web framework |
| Flask-SQLAlchemy | Database ORM |
| Flask-Migrate | Database migrations |
| Flask-WTF | Form handling |

**Rule:** Do not add dependencies without explicit approval.

---

## Testing

```python
import pytest
from app import create_app, db

@pytest.fixture
def app():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        yield app
        db.drop_all()

@pytest.fixture
def client(app):
    return app.test_client()

def test_user_index(client):
    response = client.get('/users/')
    assert response.status_code == 200
```

---

## Session Health

If you find yourself:
- Adding db.session.commit() in routes
- Writing SQL strings instead of using ORM
- Creating routes outside blueprints

Stop and say: "I should follow the service layer pattern."

---

*Greybeard AI Rules — Flask Application Template*
