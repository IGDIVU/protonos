"""Multi-company platform: Master (Super Admin) login + company management.

Master admin is separate from company users. First master is created either
with create_master.py, or automatically at app start when env vars
MASTER_ADMIN_USER / MASTER_ADMIN_PASSWORD are set (Render free plan par Shell
nahi milta, isliye ye raasta) — no password is hardcoded anywhere. Companies carry membership, block flag,
branding, announcement and per-company hidden-feature switches.
"""
import os
import re
from datetime import date

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db
from ui_helpers import friendly_error

bp = Blueprint("platform", __name__)


def ensure_master_from_env(get_db_fn=None):
    """Render-friendly first-master creation.

    Agar MASTER_ADMIN_USER + MASTER_ADMIN_PASSWORD env set hain aur abhi tak
    koi master admin bana nahi hai, to ek master account khud ban jata hai.
    Dobara start par duplicate nahi banta, maujooda master ka password kabhi
    overwrite nahi hota, aur password kabhi log/print nahi hota.
    Returns True agar naya master bana, warna False.
    """
    user_id = (os.getenv("MASTER_ADMIN_USER") or "").strip()
    password = os.getenv("MASTER_ADMIN_PASSWORD") or ""
    if not user_id or len(password) < 8:
        return False
    conn = (get_db_fn or get_db)()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM master_admins")
        if cur.fetchone()[0]:
            cur.close()
            return False
        cur.execute(
            """INSERT INTO master_admins (user_id,password_hash,full_name)
               VALUES (%s,%s,%s) ON CONFLICT (user_id) DO NOTHING""",
            (user_id, generate_password_hash(password),
             os.getenv("MASTER_ADMIN_NAME", "Master Admin")))
        created = cur.rowcount == 1
        conn.commit(); cur.close()
        return created
    finally:
        conn.close()

# Hidden features: code ready, OFF by default, master switch per company.
HIDDEN_FEATURES = {
    "recipe_costing": "Recipe Costing (plate cost + auto deduct)",
    "whatsapp_reports": "WhatsApp Reports Queue",
    "qr_menu": "QR Digital Menu",
    "loyalty": "Customer Loyalty Points",
    "aggregator_orders": "Aggregator Orders (Swiggy/Zomato manual)",
    "ai_invoice_scan": "AI Invoice Scan Drafts",
    "expiry_alerts": "Expiry / FEFO Alerts",
    "smart_reorder": "Smart Reorder Suggestions",
    "e_invoice": "E-Invoice / E-Way Ready Export",
    "multi_outlet": "Multi-Outlet Overview",
}
PLANS = ("TRIAL", "BASIC", "PRO", "ENTERPRISE", "LIFETIME")

# Pro modules default ON hain (Boss: sab daalo, baad mein hide/remove karenge).
# Master dashboard se per-company OFF ho sakte hain.
from pro_common import MODULE_FEATURES
ALL_FEATURES = {**MODULE_FEATURES, **HIDDEN_FEATURES}


def company_access_error(company):
    """Pure check: returns block reason or None. company is a dict."""
    if not company:
        return "Company not found"
    if company.get("is_blocked"):
        return "Company account blocked hai. Admin se sampark karein."
    end = company.get("membership_end")
    if end:
        if isinstance(end, str):
            try:
                end = date.fromisoformat(end)
            except ValueError:
                end = None
        if end and end < date.today():
            return "Membership khatm ho gayi hai. Renew karne ke liye admin se sampark karein."
    return None


def feature_enabled(cur, company_id, key):
    cur.execute("""SELECT is_enabled FROM company_features
                   WHERE company_id=%s AND feature_key=%s""", (company_id, key))
    row = cur.fetchone()
    return bool(row and row[0])


def current_master():
    if "master_pk" not in session:
        return None
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT id,user_id,full_name FROM master_admins WHERE id=%s AND is_active=TRUE",
                (session["master_pk"],))
    row = cur.fetchone(); cur.close(); conn.close()
    if not row:
        return None
    return {"id": row[0], "user_id": row[1], "full_name": row[2]}


def _audit_master(cur, action, entity, entity_id, details=""):
    cur.execute("""INSERT INTO audit_log (company_id,user_id,action,entity,entity_id,details)
                   VALUES (NULL,NULL,%s,%s,%s,%s)""",
                (action, entity, entity_id, f"[MASTER] {details}"[:500]))


@bp.route("/master/login", methods=["GET", "POST"])
def master_login():
    if request.method == "POST":
        uid = request.form.get("user_id", "").strip()
        pwd = request.form.get("password", "")
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT id,password_hash FROM master_admins WHERE user_id=%s AND is_active=TRUE", (uid,))
        row = cur.fetchone()
        if row and check_password_hash(row[1], pwd):
            cur.execute("UPDATE master_admins SET last_login=NOW() WHERE id=%s", (row[0],))
            conn.commit(); cur.close(); conn.close()
            session.clear(); session["master_pk"] = row[0]
            return redirect(url_for("platform.master_dashboard"))
        cur.close(); conn.close()
        flash("Invalid master user id / password")
    return render_template("master_login.html")


@bp.route("/master/logout")
def master_logout():
    session.pop("master_pk", None)
    return redirect(url_for("platform.master_login"))


def _company_rows(cur):
    cur.execute("""SELECT c.id,c.code,c.name,c.is_blocked,c.membership_plan,
                          c.membership_start,c.membership_end,c.user_limit,
                          c.brand_name,c.brand_color,c.city,c.contact_email,
                          (SELECT COUNT(*) FROM users u WHERE u.company_id=c.id AND u.is_active=TRUE),
                          (SELECT COUNT(*) FROM items i WHERE i.company_id=c.id AND i.is_active=TRUE),
                          (SELECT COUNT(*) FROM items i WHERE i.company_id=c.id AND i.is_active=TRUE AND i.item_type='VEG')
                   FROM companies c ORDER BY c.id""")
    keys = ["id", "code", "name", "is_blocked", "plan", "start", "end", "user_limit",
            "brand_name", "brand_color", "city", "email", "users", "items", "veg_items"]
    return [dict(zip(keys, r)) for r in cur.fetchall()]


@bp.route("/master")
def master_dashboard():
    master = current_master()
    if not master:
        return redirect(url_for("platform.master_login"))
    conn = get_db(); cur = conn.cursor()
    companies = _company_rows(cur)
    for c in companies:
        c["access_error"] = company_access_error(
            {"is_blocked": c["is_blocked"], "membership_end": c["end"]})
    cur.execute("""SELECT key,value FROM system_settings ORDER BY key""")
    settings = {r[0]: r[1] for r in cur.fetchall()}
    cur.execute("""SELECT al.created_at,COALESCE(c.name,'SYSTEM'),al.action,al.entity,al.details
                   FROM audit_log al LEFT JOIN companies c ON c.id=al.company_id
                   ORDER BY al.id DESC LIMIT 30""")
    audit_rows = [{"at": str(r[0]), "company": r[1], "action": r[2],
                   "entity": r[3], "details": r[4] or ""} for r in cur.fetchall()]
    cur.execute("""SELECT u.id,u.user_id,u.full_name,u.role,u.is_active,c.name
                   FROM users u JOIN companies c ON c.id=u.company_id
                   ORDER BY c.name,u.id LIMIT 200""")
    users = [{"id": r[0], "user_id": r[1], "name": r[2], "role": r[3],
              "active": r[4], "company": r[5]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("master_dashboard.html", master=master,
                           companies=companies, settings=settings,
                           audit_rows=audit_rows, users=users, plans=PLANS,
                           today=date.today().isoformat())


@bp.route("/master/companies", methods=["POST"])
def company_create():
    master = current_master()
    if not master:
        return redirect(url_for("platform.master_login"))
    code = re.sub(r"[^A-Z0-9]", "", request.form.get("code", "").strip().upper())
    name = request.form.get("name", "").strip()
    admin_uid = request.form.get("admin_user_id", "").strip() or "admin"
    admin_pwd = request.form.get("admin_password", "")
    if not code or not name or len(admin_pwd) < 6:
        flash("Company code, name aur admin password (min 6) zaroori hai")
        return redirect(url_for("platform.master_dashboard"))
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""INSERT INTO companies (code,name,membership_plan,membership_start,
                       membership_end,user_limit,brand_name,brand_color,city,contact_email,contact_phone)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (code, name, request.form.get("plan", "TRIAL"),
                     request.form.get("membership_start") or date.today().isoformat(),
                     request.form.get("membership_end") or None,
                     int(request.form.get("user_limit") or 0),
                     request.form.get("brand_name", "").strip() or name,
                     request.form.get("brand_color", "#6366f1"),
                     request.form.get("city", "").strip() or None,
                     request.form.get("contact_email", "").strip() or None,
                     request.form.get("contact_phone", "").strip() or None))
        cid = cur.fetchone()[0]
        # Company ka apna setup: departments, admin user, tender modes.
        # Item/Veg list bilkul alag rahegi (company_id isolation).
        for dept in ("Store", "Main Kitchen", "Tandoor", "Chinese", "Bakery"):
            cur.execute("INSERT INTO departments (company_id,name) VALUES (%s,%s)", (cid, dept))
        cur.execute("""INSERT INTO users (company_id,user_id,password_hash,full_name,role)
                       VALUES (%s,%s,%s,%s,'admin') RETURNING id""",
                    (cid, admin_uid, generate_password_hash(admin_pwd),
                     request.form.get("admin_name", "").strip() or "Admin"))
        admin_id = cur.fetchone()[0]
        for perm in ("user_manage", "dept_manage", "indent_punch", "indent_authorize",
                     "item_manage", "stock_manage", "veg_issue", "billing", "master_manage"):
            cur.execute("INSERT INTO user_permissions (user_id,permission) VALUES (%s,%s)",
                        (admin_id, perm))
        for tender in ("CASH", "UPI", "CARD", "CREDIT"):
            cur.execute("INSERT INTO tender_modes (company_id,name) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                        (cid, tender))
        for key in HIDDEN_FEATURES:
            cur.execute("""INSERT INTO company_features (company_id,feature_key,is_enabled)
                           VALUES (%s,%s,FALSE) ON CONFLICT DO NOTHING""", (cid, key))
        cur.execute("""INSERT INTO company_memberships (company_id,plan,start_date,end_date,note)
                       VALUES (%s,%s,%s,%s,'Created by master')""",
                    (cid, request.form.get("plan", "TRIAL"),
                     request.form.get("membership_start") or date.today().isoformat(),
                     request.form.get("membership_end") or None))
        admin_pin = request.form.get("admin_pin", "").strip()
        if admin_pin:
            from pin_auth import set_user_pin
            set_user_pin(cur, cid, admin_id, admin_pin)
        _audit_master(cur, "CREATE", "companies", cid, f"{code} {name}")
        conn.commit()
        flash(f"Company {name} ({code}) ban gayi. Admin login: {code} / {admin_uid}")
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("platform.master_dashboard"))


@bp.route("/master/companies/<int:cid>", methods=["GET", "POST"])
def company_edit(cid):
    master = current_master()
    if not master:
        return redirect(url_for("platform.master_login"))
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        action = request.form.get("action", "save")
        try:
            if action == "block":
                cur.execute("UPDATE companies SET is_blocked=TRUE WHERE id=%s", (cid,))
                _audit_master(cur, "BLOCK", "companies", cid)
                flash("Company block ho gayi — uske users login nahi kar payenge")
            elif action == "unblock":
                cur.execute("UPDATE companies SET is_blocked=FALSE WHERE id=%s", (cid,))
                _audit_master(cur, "UNBLOCK", "companies", cid)
                flash("Company unblock ho gayi")
            elif action == "delete":
                confirm = request.form.get("confirm_code", "").strip().upper()
                cur.execute("SELECT code FROM companies WHERE id=%s", (cid,))
                row = cur.fetchone()
                if not row or confirm != row[0]:
                    raise ValueError("Delete ke liye company code sahi type karo")
                _audit_master(cur, "DELETE", "companies", cid, row[0])
                cur.execute("DELETE FROM companies WHERE id=%s", (cid,))
                flash("Company delete ho gayi")
                conn.commit(); cur.close(); conn.close()
                return redirect(url_for("platform.master_dashboard"))
            elif action == "membership":
                cur.execute("""UPDATE companies SET membership_plan=%s,membership_start=%s,
                               membership_end=%s,user_limit=%s WHERE id=%s""",
                            (request.form.get("plan", "TRIAL"),
                             request.form.get("membership_start") or None,
                             request.form.get("membership_end") or None,
                             int(request.form.get("user_limit") or 0), cid))
                cur.execute("""INSERT INTO company_memberships
                               (company_id,plan,start_date,end_date,amount,note)
                               VALUES (%s,%s,%s,%s,%s,%s)""",
                            (cid, request.form.get("plan", "TRIAL"),
                             request.form.get("membership_start") or None,
                             request.form.get("membership_end") or None,
                             request.form.get("amount") or 0,
                             request.form.get("note", "").strip() or None))
                _audit_master(cur, "MEMBERSHIP", "companies", cid, request.form.get("plan", ""))
                flash("Membership update ho gayi")
            elif action == "set_pin":
                from pin_auth import set_user_pin
                target_pk = int(request.form.get("user_pk") or 0)
                set_user_pin(cur, cid, target_pk,
                             request.form.get("pin", "").strip())
                _audit_master(cur, "SET_PIN", "users", target_pk)
                flash("User ka PIN set ho gaya — Company + PIN se login hoga")
            elif action == "features":
                for key in ALL_FEATURES:
                    cur.execute("""INSERT INTO company_features (company_id,feature_key,is_enabled)
                                   VALUES (%s,%s,%s)
                                   ON CONFLICT (company_id,feature_key)
                                   DO UPDATE SET is_enabled=EXCLUDED.is_enabled, updated_at=NOW()""",
                                (cid, key, bool(request.form.get(f"feat_{key}"))))
                _audit_master(cur, "FEATURES", "companies", cid)
                flash("Feature switches save ho gaye")
            else:
                cur.execute("""UPDATE companies SET name=%s,brand_name=%s,brand_color=%s,
                               announcement=%s,city=%s,contact_email=%s,contact_phone=%s,
                               gst_no=%s WHERE id=%s""",
                            (request.form.get("name", "").strip(),
                             request.form.get("brand_name", "").strip() or None,
                             request.form.get("brand_color", "#6366f1"),
                             request.form.get("announcement", "").strip() or None,
                             request.form.get("city", "").strip() or None,
                             request.form.get("contact_email", "").strip() or None,
                             request.form.get("contact_phone", "").strip() or None,
                             request.form.get("gst_no", "").strip() or None, cid))
                _audit_master(cur, "UPDATE", "companies", cid)
                flash("Company details save ho gayi")
            conn.commit()
        except (ValueError, TypeError) as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("platform.company_edit", cid=cid))
    cur.execute("""SELECT id,code,name,is_blocked,membership_plan,membership_start,
                          membership_end,user_limit,brand_name,brand_color,announcement,
                          city,contact_email,contact_phone,gst_no
                   FROM companies WHERE id=%s""", (cid,))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close(); return "Company not found", 404
    keys = ["id", "code", "name", "is_blocked", "plan", "start", "end", "user_limit",
            "brand_name", "brand_color", "announcement", "city", "email", "phone", "gst_no"]
    company = dict(zip(keys, row))
    cur.execute("SELECT feature_key,is_enabled FROM company_features WHERE company_id=%s", (cid,))
    feats = {r[0]: r[1] for r in cur.fetchall()}
    cur.execute("""SELECT plan,start_date,end_date,amount,note,created_at
                   FROM company_memberships WHERE company_id=%s ORDER BY id DESC""", (cid,))
    memberships = [{"plan": r[0], "start": r[1], "end": r[2], "amount": r[3],
                    "note": r[4] or "", "at": str(r[5])} for r in cur.fetchall()]
    cur.execute("""SELECT (SELECT COUNT(*) FROM users WHERE company_id=%s),
                          (SELECT COUNT(*) FROM items WHERE company_id=%s AND item_type='STORE'),
                          (SELECT COUNT(*) FROM items WHERE company_id=%s AND item_type='VEG'),
                          (SELECT COUNT(*) FROM indents WHERE company_id=%s),
                          (SELECT COUNT(*) FROM grn WHERE company_id=%s)""",
                (cid, cid, cid, cid, cid))
    stats = dict(zip(["users", "store_items", "veg_items", "indents", "grns"], cur.fetchone()))
    cur.execute("""SELECT id,user_id,full_name,role,is_active,(pin_hash IS NOT NULL)
                   FROM users WHERE company_id=%s ORDER BY id""", (cid,))
    company_users = [{"id": r[0], "user_id": r[1], "name": r[2], "role": r[3],
                      "active": r[4], "has_pin": bool(r[5])}
                     for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("master_company.html", master=master, company=company,
                           features=ALL_FEATURES, feats={**{k: True for k in MODULE_FEATURES}, **feats},
                           memberships=memberships, stats=stats, plans=PLANS,
                           company_users=company_users)


@bp.route("/master/settings", methods=["POST"])
def master_settings():
    master = current_master()
    if not master:
        return redirect(url_for("platform.master_login"))
    conn = get_db(); cur = conn.cursor()
    for key in ("system_name", "support_email", "support_phone", "global_announcement"):
        cur.execute("""INSERT INTO system_settings (key,value) VALUES (%s,%s)
                       ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=NOW()""",
                    (key, request.form.get(key, "").strip()))
    _audit_master(cur, "SETTINGS", "system_settings", None)
    conn.commit(); cur.close(); conn.close()
    flash("System settings save ho gayi")
    return redirect(url_for("platform.master_dashboard"))
