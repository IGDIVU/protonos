"""4-digit PIN login (passport login) — Boss ki demand.

User sirf Company (code ya naam) + 4-digit PIN daalkar login kar sakta hai.
PIN hash hokar save hota hai, company ke andar unique rehta hai, aur
baar-baar galat PIN par kuch der ke liye PIN login band ho jata hai.
"""
import re
from datetime import datetime, timedelta, timezone

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db
from platform_admin import company_access_error
from ui_helpers import friendly_error

bp = Blueprint("pin_auth", __name__)

PIN_RE = re.compile(r"^\d{4}$")
MAX_FAILURES = 8          # itni galat koshish ke baad lock
LOCK_MINUTES = 15         # kitni der band rahega
WEAK_PINS = {"0000", "1111", "1234", "4321", "9999"}


def valid_pin_format(pin):
    return bool(pin) and bool(PIN_RE.match(str(pin).strip()))


def pin_problem(pin):
    """PIN set karte time ki jaanch. Problem ho to message, warna None."""
    pin = str(pin or "").strip()
    if not valid_pin_format(pin):
        return "PIN must be exactly 4 digits, e.g. 4821."
    if pin in WEAK_PINS:
        return "This PIN is too easy to guess. Choose a different 4-digit PIN."
    return None


def lock_remaining_seconds(failure_times, now=None):
    """failure_times: recent galat koshishon ke datetime (purane se naye).

    Agar MAX_FAILURES ya zyada galat koshish LOCK_MINUTES ke andar hui hain
    to bachi hui lock seconds, warna 0.
    """
    now = now or datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=LOCK_MINUTES)
    recent = sorted(t for t in failure_times if t and t >= window_start)
    if len(recent) < MAX_FAILURES:
        return 0
    unlock_at = recent[-MAX_FAILURES] + timedelta(minutes=LOCK_MINUTES)
    remaining = (unlock_at - now).total_seconds()
    return max(0, int(remaining))


def find_company_for_pin(cur, company_text):
    """Company code ya naam se company dhoondho (case ka farq nahi)."""
    text = (company_text or "").strip()
    if not text:
        return None
    cur.execute(
        """SELECT id, code, name, COALESCE(is_blocked,FALSE), membership_end
           FROM companies
           WHERE UPPER(code)=UPPER(%s) OR LOWER(name)=LOWER(%s)
           ORDER BY CASE WHEN UPPER(code)=UPPER(%s) THEN 0 ELSE 1 END
           LIMIT 1""", (text, text, text))
    row = cur.fetchone()
    if not row:
        return None
    return {"id": row[0], "code": row[1], "name": row[2],
            "is_blocked": row[3], "membership_end": row[4]}


def pin_taken_by_other(cur, company_id, pin, exclude_user_pk=None):
    """Company ke andar ye PIN kisi aur user ka to nahi?"""
    cur.execute(
        """SELECT id, pin_hash FROM users
           WHERE company_id=%s AND pin_hash IS NOT NULL AND is_active=TRUE""",
        (company_id,))
    for uid, pin_hash in cur.fetchall():
        if exclude_user_pk and uid == exclude_user_pk:
            continue
        if pin_hash and check_password_hash(pin_hash, pin):
            return True
    return False


def set_user_pin(cur, company_id, user_pk, pin):
    """PIN set karo (unique check ke saath). Problem ho to ValueError."""
    problem = pin_problem(pin)
    if problem:
        raise ValueError(problem)
    if pin_taken_by_other(cur, company_id, pin, exclude_user_pk=user_pk):
        raise ValueError(
            "This PIN is already used by another user in this company. "
            "Choose a different PIN.")
    cur.execute(
        """UPDATE users SET pin_hash=%s, pin_failed_attempts=0,
                  pin_locked_until=NULL
           WHERE id=%s AND company_id=%s""",
        (generate_password_hash(str(pin).strip()), user_pk, company_id))
    if cur.rowcount != 1:
        raise ValueError("This user does not belong to this company.")


@bp.route("/login/pin", methods=["GET", "POST"])
def pin_login():
    if request.method == "POST":
        company_text = request.form.get("company", "")
        pin = (request.form.get("pin") or "").strip()
        if not valid_pin_format(pin):
            flash("Enter the 4-digit PIN.")
            return render_template("pin_login.html", company=company_text)
        conn = get_db(); cur = conn.cursor()
        try:
            company = find_company_for_pin(cur, company_text)
            if not company:
                flash("Company not found. Enter the correct company code or name.")
                return render_template("pin_login.html", company=company_text)
            block = company_access_error(company)
            if block:
                flash(block)
                return render_template("pin_login.html", company=company_text)
            # Lockout check — recent galat koshishein
            cur.execute(
                """SELECT attempted_at FROM pin_login_attempts
                   WHERE company_id=%s AND success=FALSE
                     AND attempted_at >= NOW() - make_interval(mins => %s)
                   ORDER BY attempted_at""",
                (company["id"], LOCK_MINUTES))
            failures = [r[0] if r[0].tzinfo else
                        r[0].replace(tzinfo=timezone.utc)
                        for r in cur.fetchall()]
            remaining = lock_remaining_seconds(failures)
            if remaining:
                mins = max(1, (remaining + 59) // 60)
                flash(f"Too many wrong PIN attempts. PIN login is locked for "
                      f"{mins} minutes. Use the normal login.")
                return render_template("pin_login.html", company=company_text)
            cur.execute(
                """SELECT id, user_id, role, pin_hash FROM users
                   WHERE company_id=%s AND is_active=TRUE
                     AND pin_hash IS NOT NULL""", (company["id"],))
            matched = None
            for uid, user_id, role, pin_hash in cur.fetchall():
                if check_password_hash(pin_hash, pin):
                    matched = (uid, user_id, role)
                    break
            cur.execute(
                """INSERT INTO pin_login_attempts (company_id, success)
                   VALUES (%s,%s)""", (company["id"], bool(matched)))
            if matched:
                cur.execute(
                    """UPDATE users SET pin_failed_attempts=0,
                              pin_locked_until=NULL WHERE id=%s""",
                    (matched[0],))
                # Purani galat koshishein saaf — lock ginati reset
                cur.execute(
                    "DELETE FROM pin_login_attempts WHERE company_id=%s",
                    (company["id"],))
            conn.commit()
            if not matched:
                flash("Wrong PIN. Please try again.")
                return render_template("pin_login.html", company=company_text)
            session.clear()
            session["user_pk"] = matched[0]
            session["role"] = matched[2]
            session["company_id"] = company["id"]
            return redirect(url_for("home"))
        except Exception as exc:  # raw DB error user ko kabhi nahi
            conn.rollback()
            flash(friendly_error(exc))
            return render_template("pin_login.html", company=company_text)
        finally:
            cur.close(); conn.close()
    return render_template("pin_login.html", company="")
