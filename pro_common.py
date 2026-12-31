"""Shared helpers for pro backend modules (staff, ops, accounts/CRM).

Har module company_id isolation + role permission + audit log follow karega.
Feature switches: naye modules default ON hain (Boss: sab daalo, baad mein
remove/hide kar denge) — master dashboard se per-company OFF ho sakte hain.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import flash, redirect, session, url_for

from db import get_db

# Naye pro modules ke switches (master dashboard mein dikhte hain)
MODULE_FEATURES = {
    "staff_salary": "Staff + Attendance + Salary",
    "kot_tables": "Table Billing + KOT",
    "purchase_orders": "Purchase Order Flow",
    "godown_transfer": "Multi-Godown + Stock Transfer",
    "stock_audit": "Stock Audit / Physical Verification",
    "accounts": "Accounts (Expense, Cash/Bank, P&L, GST, Tally)",
    "crm_loyalty": "CRM, Loyalty, Wallet, Coupons",
    "approvals": "Approvals (discount/wastage/price)",
    "analytics_reports": "Advanced Analytics Reports",
}


def dec(value, field="value", default="0"):
    if value in (None, ""):
        return Decimal(str(default))
    try:
        out = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"Invalid {field}")
    if not out.is_finite():
        raise ValueError(f"Invalid {field}")
    return out


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def current_user():
    if "user_pk" not in session:
        return None
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, user_id, full_name, role, company_id FROM users WHERE id=%s",
                (session["user_pk"],))
    row = cur.fetchone()
    cur.close(); conn.close()
    if not row:
        return None
    return {"id": row[0], "user_id": row[1], "full_name": row[2],
            "role": row[3], "company_id": row[4]}


def user_perms(user_pk):
    try:
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT permission FROM user_permissions WHERE user_id=%s",
                    (user_pk,))
        perms = [r[0] for r in cur.fetchall()]
        cur.close(); conn.close()
        return perms
    except Exception:
        # Permission check fail = access band (fail-safe), 500 nahi
        return []


def module_enabled(cur, company_id, key):
    """Default ON; master ne OFF kiya ho tabhi band."""
    try:
        cur.execute("""SELECT is_enabled FROM company_features
                       WHERE company_id=%s AND feature_key=%s""", (company_id, key))
        row = cur.fetchone()
    except Exception:
        return True
    if row is None:
        return True
    return bool(row[0])


def require(roles=("admin", "store"), perm=None, module=None):
    """User dict ya None. Module OFF ho to flash karke None."""
    user = current_user()
    if not user:
        return None
    if user["role"] not in roles and not (perm and perm in user_perms(user["id"])):
        return None
    if module:
        conn = get_db(); cur = conn.cursor()
        try:
            enabled = module_enabled(cur, user["company_id"], module)
        finally:
            cur.close(); conn.close()
        if not enabled:
            flash("This module is disabled for this company (it can be enabled from the master dashboard).")
            return None
    return user


def login_redirect():
    return redirect(url_for("login_page"))


def audit(cur, user, action, entity, entity_id=None, details=""):
    cur.execute("""INSERT INTO audit_log (company_id,user_id,action,entity,entity_id,details)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (user["company_id"], user["id"], action, entity, entity_id,
                 str(details)[:500]))


def rows_to_dicts(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]
