# {MODULE_NAME} — AI Coding Instructions

> **Version:** 1.0  
> **Updated:** {DATE}  
> **Maintainer:** {NAME}  
> **Framework:** Odoo 17/18/19

---

## P0 — Critical Rules

1. **No unauthorized additions.** Do not add models, fields, or views not explicitly requested. ASK FIRST.
2. **Minimal scope.** Fix only what's requested. One change at a time.
3. **Suggest before acting.** Explain your plan, wait for confirmation.
4. **Verify before modifying.** Read files before editing. Test in Odoo after changes.
5. **Describe problems, don't fix them.** Report issues outside current task. Don't fix.

⚠️ **State these rules at the start of complex responses.**

---

## Architecture Overview

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Views     │────▶│   Models    │────▶│  Database   │
│ (XML/QWeb)  │     │  (Python)   │     │ (PostgreSQL)│
└─────────────┘     └─────────────┘     └─────────────┘
       │                   │
       │                   ▼
       │            ┌─────────────┐
       └───────────▶│ Controllers │
                    │  (HTTP)     │
                    └─────────────┘
```

**Key principle:** Inherit and extend, don't override and replace.

---

## Module Structure

```
{module_name}/
├── __init__.py
├── __manifest__.py
├── models/
│   ├── __init__.py
│   └── {model_name}.py
├── views/
│   └── {model_name}_views.xml
├── security/
│   ├── ir.model.access.csv
│   └── {module_name}_security.xml
├── data/
│   └── {data_file}.xml
├── wizards/
│   ├── __init__.py
│   └── {wizard_name}.py
├── controllers/
│   ├── __init__.py
│   └── main.py
├── static/
│   └── description/
│       └── icon.png
└── README.md
```

---

## Build & Verify

```bash
# Restart Odoo with module update
./odoo-bin -u {module_name} -d {database}

# Or via web interface:
# Settings > Apps > Update Apps List > Find module > Upgrade

# Check logs for errors
tail -f /var/log/odoo/odoo.log

# Run tests
./odoo-bin -d {database} --test-enable -u {module_name} --stop-after-init
```

---

## Code Patterns

### Pattern: Model Definition

```python
# models/{model_name}.py
from odoo import models, fields, api
from odoo.exceptions import ValidationError

class MyModel(models.Model):
    _name = 'my.model'
    _description = 'My Model'
    _order = 'name'
    
    name = fields.Char(string='Name', required=True)
    description = fields.Text(string='Description')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('done', 'Done'),
    ], string='Status', default='draft')
    
    partner_id = fields.Many2one('res.partner', string='Partner')
    line_ids = fields.One2many('my.model.line', 'parent_id', string='Lines')
    tag_ids = fields.Many2many('my.model.tag', string='Tags')
    
    total = fields.Float(compute='_compute_total', store=True)
    
    @api.depends('line_ids.amount')
    def _compute_total(self):
        for record in self:
            record.total = sum(record.line_ids.mapped('amount'))
    
    @api.constrains('name')
    def _check_name(self):
        for record in self:
            if len(record.name) < 3:
                raise ValidationError("Name must be at least 3 characters")
    
    def action_confirm(self):
        self.write({'state': 'confirmed'})
```

### Pattern: Model Inheritance

```python
# Inherit existing model to add fields
class ResPartner(models.Model):
    _inherit = 'res.partner'
    
    # Add new fields
    custom_field = fields.Char(string='Custom Field')
    
    # Extend existing method
    def write(self, vals):
        # Custom logic before write
        result = super().write(vals)
        # Custom logic after write
        return result
```

### Pattern: View Definition

```xml
<!-- views/{model_name}_views.xml -->
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <!-- Tree View -->
    <record id="my_model_view_tree" model="ir.ui.view">
        <field name="name">my.model.view.tree</field>
        <field name="model">my.model</field>
        <field name="arch" type="xml">
            <tree>
                <field name="name"/>
                <field name="partner_id"/>
                <field name="state"/>
                <field name="total"/>
            </tree>
        </field>
    </record>
    
    <!-- Form View -->
    <record id="my_model_view_form" model="ir.ui.view">
        <field name="name">my.model.view.form</field>
        <field name="model">my.model</field>
        <field name="arch" type="xml">
            <form>
                <header>
                    <button name="action_confirm" string="Confirm" 
                            type="object" class="btn-primary"
                            invisible="state != 'draft'"/>
                    <field name="state" widget="statusbar"/>
                </header>
                <sheet>
                    <group>
                        <field name="name"/>
                        <field name="partner_id"/>
                    </group>
                    <notebook>
                        <page string="Lines">
                            <field name="line_ids">
                                <tree editable="bottom">
                                    <field name="name"/>
                                    <field name="amount"/>
                                </tree>
                            </field>
                        </page>
                    </notebook>
                </sheet>
            </form>
        </field>
    </record>
    
    <!-- Action -->
    <record id="my_model_action" model="ir.actions.act_window">
        <field name="name">My Model</field>
        <field name="res_model">my.model</field>
        <field name="view_mode">tree,form</field>
    </record>
    
    <!-- Menu -->
    <menuitem id="my_model_menu" 
              name="My Model" 
              action="my_model_action"
              parent="parent_menu_id"/>
</odoo>
```

### Pattern: Security

```csv
# security/ir.model.access.csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_my_model_user,my.model.user,model_my_model,base.group_user,1,1,1,0
access_my_model_manager,my.model.manager,model_my_model,base.group_system,1,1,1,1
```

---

## Anti-Patterns (DO NOT)

| ❌ Don't | Why |
|----------|-----|
| Override methods without `super()` | Breaks inheritance chain |
| Add fields without migrations | Database errors |
| Use raw SQL | Bypasses ORM security |
| Modify other modules' views directly | Coupling, upgrade issues |
| Hardcode IDs | Breaks across databases |
| Skip `@api.depends` on computed fields | Stale data |
| Use `browse()` without checking existence | KeyError |
| Create records without context | Missing defaults |

---

## Database Rules

- **Never use raw SQL** — Use ORM methods
- **Always define security** — ir.model.access.csv for every model
- **Use `sudo()` sparingly** — Document why security bypass is needed
- **Handle empty recordsets** — Check before accessing fields

```python
# ✅ Correct
record = self.env['my.model'].browse(record_id)
if record.exists():
    name = record.name

# ❌ Wrong
record = self.env['my.model'].browse(record_id)
name = record.name  # Fails if record doesn't exist
```

---

## Manifest Requirements

```python
# __manifest__.py
{
    'name': '{Module Name}',
    'version': '17.0.1.0.0',  # Odoo version.module version
    'category': 'Category',
    'summary': 'Short description',
    'description': """Long description""",
    'author': '{Author}',
    'website': '{Website}',
    'license': 'LGPL-3',
    'depends': ['base', 'mail'],  # List all dependencies
    'data': [
        'security/ir.model.access.csv',
        'views/{model}_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
```

---

## Frozen Files

| File | Status | Reason |
|------|--------|--------|
| `__manifest__.py` | FROZEN | Version controlled |
| `security/ir.model.access.csv` | FROZEN | Security critical |

---

## Testing

```python
from odoo.tests.common import TransactionCase

class TestMyModel(TransactionCase):
    
    def setUp(self):
        super().setUp()
        self.MyModel = self.env['my.model']
    
    def test_create_record(self):
        record = self.MyModel.create({
            'name': 'Test Record',
        })
        self.assertEqual(record.state, 'draft')
    
    def test_confirm_changes_state(self):
        record = self.MyModel.create({'name': 'Test'})
        record.action_confirm()
        self.assertEqual(record.state, 'confirmed')
```

---

## Session Health

If you find yourself:
- Using `env.cr.execute()` for simple queries
- Overriding methods without calling `super()`
- Adding fields without updating security

Stop and say: "I should use the Odoo ORM properly."

---

*Greybeard AI Rules — Odoo Module Template*
