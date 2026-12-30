"""Settings / Help / About — har option apni sahi jagah par.

Navigation ka naksha:
- Top bar: Dashboard, Sale, Purchase, Stock, Reports | Settings, Help, Logout
- Settings: theme, apna PIN badlo, company settings (admin), users (admin),
  departments (admin), backup/export jaankari
- Help: sale/GRN/PIN/master login ke short guides
- About: app naam, version, company info
"""
from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash

from db import get_db
from pin_auth import set_user_pin
from ui_helpers import friendly_error

bp = Blueprint("site", __name__)

APP_NAME = "PortionOS"
APP_VERSION = "5.0"


def current_user():
    if "user_pk" not in session:
        return None
    conn = get_db(); cur = conn.cursor()
    cur.execute(
        """SELECT u.id,u.user_id,u.full_name,u.role,u.company_id,
                  (u.pin_hash IS NOT NULL), c.name, c.code
           FROM users u JOIN companies c ON c.id=u.company_id
           WHERE u.id=%s AND u.is_active=TRUE""", (session["user_pk"],))
    row = cur.fetchone(); cur.close(); conn.close()
    if not row:
        return None
    return {"id": row[0], "user_id": row[1], "full_name": row[2],
            "role": row[3], "company_id": row[4], "has_pin": bool(row[5]),
            "company_name": row[6], "company_code": row[7]}


def _is_master():
    return "master_pk" in session


@bp.route("/settings", methods=["GET", "POST"])
def settings():
    user = current_user()
    if not user and not _is_master():
        return redirect(url_for("login_page"))
    if request.method == "POST":
        action = request.form.get("action", "")
        conn = get_db(); cur = conn.cursor()
        try:
            if action == "change_pin" and user:
                # Apna PIN badlo — pehle password confirm karo
                cur.execute("SELECT password_hash FROM users WHERE id=%s",
                            (user["id"],))
                row = cur.fetchone()
                if not row or not check_password_hash(
                        row[0], request.form.get("password", "")):
                    raise ValueError("Password galat hai, PIN nahi badla.")
                if request.form.get("new_pin") != request.form.get("confirm_pin"):
                    raise ValueError("Dono baar PIN ek jaisa daalo.")
                set_user_pin(cur, user["company_id"], user["id"],
                             request.form.get("new_pin", ""))
                conn.commit()
                flash("PIN set ho gaya. Ab Company + PIN se login kar sakte ho.")
            elif action == "company" and user and user["role"] == "admin":
                cur.execute(
                    """UPDATE companies SET brand_name=%s, announcement=%s,
                              city=%s, contact_phone=%s, contact_email=%s
                       WHERE id=%s""",
                    (request.form.get("brand_name", "").strip() or None,
                     request.form.get("announcement", "").strip() or None,
                     request.form.get("city", "").strip() or None,
                     request.form.get("contact_phone", "").strip() or None,
                     request.form.get("contact_email", "").strip() or None,
                     user["company_id"]))
                conn.commit()
                flash("Company settings save ho gayi.")
            else:
                flash("Ye kaam yahan se nahi hoga.")
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        finally:
            cur.close(); conn.close()
        return redirect(url_for("site.settings"))
    company = {}
    if user:
        conn = get_db(); cur = conn.cursor()
        cur.execute(
            """SELECT brand_name,announcement,city,contact_phone,contact_email,
                      membership_plan,membership_end
               FROM companies WHERE id=%s""", (user["company_id"],))
        row = cur.fetchone(); cur.close(); conn.close()
        if row:
            company = dict(zip(
                ["brand_name", "announcement", "city", "phone", "email",
                 "plan", "membership_end"], row))
    return render_template("settings.html", user=user, company=company,
                           is_master=_is_master(), app_name=APP_NAME,
                           app_version=APP_VERSION)


@bp.route("/help")
def help_page():
    user = current_user()
    if not user and not _is_master():
        return redirect(url_for("login_page"))
    return render_template("help.html", user=user, is_master=_is_master(),
                           app_name=APP_NAME, app_version=APP_VERSION)


@bp.route("/about")
def about_page():
    user = current_user()
    return render_template("about.html", user=user, is_master=_is_master(),
                           app_name=APP_NAME, app_version=APP_VERSION)
