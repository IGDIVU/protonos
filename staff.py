"""Staff + Attendance + Salary module for PortionOS (additive, v6 schema).

Boss ka order: sab features, poora working — staff master, bulk attendance,
attendance report, salary advance, salary slip calculate/pay, reports.
Har query company_id se bandhi hai; salary/advance sirf admin, attendance
admin+store. Module switch: pro_common.MODULE_FEATURES["staff_salary"]
(default ON, master dashboard se per-company OFF ho sakta hai).

Salary formula (calculate_salary, pure function — bina DB test hota hai):
  payable_days = present + half*0.5 + leave   (leave = PAID leave)
  MONTHLY gross = monthly_salary * payable_days / mahine ke kul din
                  (poora mahina present => poori salary, zyada kabhi nahi)
  DAILY   gross = daily_wage * payable_days
  overtime_amount = overtime_hours * overtime_rate
  advance_deduction = bacha hua advance, lekin (gross+overtime-other) se
                      zyada nahi — net kabhi negative nahi hota
  net_payable = gross + overtime - advance_deduction - other_deduction
"""
import calendar
import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal

from flask import (Blueprint, Response, abort, flash, redirect,
                   render_template, request, url_for)

from db import get_db, next_master_code, resolve_master_code
from pro_common import audit, dec, login_redirect, money, require, rows_to_dicts
from ui_helpers import friendly_error

bp = Blueprint("staff", __name__)

MODULE = "staff_salary"
ADMIN = ("admin",)
ADMIN_STORE = ("admin", "store")
STATUSES = ("PRESENT", "ABSENT", "HALF", "LEAVE")
STATUS_LABELS = {"PRESENT": "Present ✅", "ABSENT": "Absent ❌",
                 "HALF": "Half Day 🌗", "LEAVE": "Leave (paid) 🏖️"}
PAYMENT_MODES = ("CASH", "BANK", "UPI", "CHEQUE")
MONTH_NAMES = ["", "January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{8,14}$")


# ---------------------------------------------------------------- pure maths
def calculate_salary(salary_type="MONTHLY", monthly_salary=0, daily_wage=0,
                     present_days=0, absent_days=0, half_days=0, leave_days=0,
                     overtime_hours=0, overtime_rate=0, days_in_month=30,
                     advance_outstanding=0, other_deduction=0):
    """Salary slip ki poori calculation. DB nahi chhoota — test-friendly.

    Leave paid maani jaati hai (payable mein judti hai). Advance deduction
    bache advance aur dene layak rakam, dono mein se chhoti rakam tak simit
    hai taaki net kabhi negative na ho.
    """
    salary_type = str(salary_type or "MONTHLY").upper()
    if salary_type not in ("MONTHLY", "DAILY"):
        raise ValueError("Salary type MONTHLY ya DAILY hona chahiye.")
    monthly_salary = dec(monthly_salary, "monthly salary")
    daily_wage = dec(daily_wage, "daily wage")
    present = dec(present_days, "present days")
    absent = dec(absent_days, "absent days")
    half = dec(half_days, "half days")
    leave = dec(leave_days, "leave days")
    ot_hours = dec(overtime_hours, "overtime hours")
    ot_rate = dec(overtime_rate, "overtime rate")
    advance_out = dec(advance_outstanding, "advance")
    other = dec(other_deduction, "other deduction")
    days_in_month = int(days_in_month)
    if not 28 <= days_in_month <= 31:
        raise ValueError("Mahine ke din 28 se 31 ke beech hone chahiye.")
    for label, value in (("Monthly salary", monthly_salary),
                         ("Daily wage", daily_wage),
                         ("Present days", present), ("Absent days", absent),
                         ("Half days", half), ("Leave days", leave),
                         ("Overtime hours", ot_hours),
                         ("Overtime rate", ot_rate),
                         ("Advance", advance_out),
                         ("Other deduction", other)):
        if value < 0:
            raise ValueError(f"{label} negative nahi ho sakta.")

    payable_days = present + half * Decimal("0.5") + leave
    if salary_type == "MONTHLY":
        # Payable din mahine se zyada ho jayein to bhi poori salary se upar nahi
        capped = min(payable_days, Decimal(days_in_month))
        gross = money(monthly_salary * capped / Decimal(days_in_month))
    else:
        gross = money(daily_wage * payable_days)
    overtime_amount = money(ot_hours * ot_rate)
    other = money(other)
    due_before_advance = gross + overtime_amount - other
    advance_deduction = money(min(advance_out, max(due_before_advance, Decimal("0"))))
    net = money(max(due_before_advance - advance_deduction, Decimal("0")))
    return {
        "salary_type": salary_type,
        "payable_days": payable_days,
        "present_days": present, "absent_days": absent,
        "half_days": half, "leave_days": leave,
        "overtime_hours": ot_hours,
        "gross_amount": gross,
        "overtime_amount": overtime_amount,
        "advance_deduction": advance_deduction,
        "other_deduction": other,
        "net_payable": net,
        "days_in_month": days_in_month,
    }


def attendance_percent(present_days, absent_days, half_days, leave_days):
    """Marked dinon mein se kitne % kaam hua (half = aadha, leave ginti se bahar)."""
    present, absent = dec(present_days), dec(absent_days)
    half, leave = dec(half_days), dec(leave_days)
    marked = present + absent + half + leave
    if marked <= 0:
        return Decimal("0")
    worked = present + half * Decimal("0.5")
    return (worked * Decimal("100") / marked).quantize(Decimal("0.1"))


# ---------------------------------------------------------------- helpers
def _num(form, field, label):
    try:
        value = dec(form.get(field), label)
    except ValueError:
        raise ValueError(f"{label} sahi number mein daalo.")
    if value < 0:
        raise ValueError(f"{label} negative nahi ho sakta.")
    return value


def _parse_date(value, label="Date", required=False):
    value = (value or "").strip()
    if not value:
        if required:
            raise ValueError(f"{label} daalna zaroori hai.")
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"{label} sahi format mein daalo (YYYY-MM-DD).")


def _parse_time(value, label):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError:
        raise ValueError(f"{label} sahi time mein daalo.")


def _month_year(source):
    today = date.today()
    try:
        month = int(source.get("month") or today.month)
        year = int(source.get("year") or today.year)
    except (TypeError, ValueError):
        raise ValueError("Month/year sahi number mein chuno.")
    if not 1 <= month <= 12 or not 2000 <= year <= 2100:
        raise ValueError("Month 1-12 aur year sahi chuno.")
    return month, year


def _departments(cur, company_id):
    cur.execute("""SELECT id, name FROM departments
                   WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                (company_id,))
    return rows_to_dicts(cur)


def _company_users(cur, company_id):
    cur.execute("""SELECT id, user_id, full_name, role FROM users
                   WHERE company_id=%s AND is_active=TRUE ORDER BY full_name, user_id""",
                (company_id,))
    return rows_to_dicts(cur)


def _validate_ref(cur, company_id, table, ref_id, label):
    """Department/user reference isi company ka hai ya nahi — leak rokne ke liye."""
    if not ref_id:
        return None
    cur.execute(f"SELECT 1 FROM {table} WHERE id=%s AND company_id=%s",
                (ref_id, company_id))
    if not cur.fetchone():
        raise ValueError(f"{label} is company ka nahi hai.")
    return ref_id


def _csv_response(filename, header, rows):
    buf = io.StringIO()
    buf.write("\ufeff")  # Excel mein Hindi/₹ sahi khule
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    return Response(buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition":
                             f'attachment; filename="{filename}"'})


def _attendance_aggregate(cur, company_id, month, year, active_only=False):
    """Staff-wise mahine ki attendance ginti + overtime + bacha advance."""
    where_active = "AND s.is_active=TRUE" if active_only else ""
    cur.execute(f"""
        SELECT s.id, s.name, s.role, s.phone, s.is_active, s.salary_type,
               s.monthly_salary, s.daily_wage, s.overtime_rate,
               d.name AS department_name,
               COUNT(a.id) AS marked_days,
               COALESCE(SUM(CASE WHEN a.status='PRESENT' THEN 1 ELSE 0 END),0) AS present_days,
               COALESCE(SUM(CASE WHEN a.status='ABSENT' THEN 1 ELSE 0 END),0) AS absent_days,
               COALESCE(SUM(CASE WHEN a.status='HALF' THEN 1 ELSE 0 END),0) AS half_days,
               COALESCE(SUM(CASE WHEN a.status='LEAVE' THEN 1 ELSE 0 END),0) AS leave_days,
               COALESCE(SUM(a.overtime_hours),0) AS overtime_hours,
               COALESCE((SELECT SUM(sa.amount - sa.recovered) FROM salary_advances sa
                         WHERE sa.company_id=s.company_id AND sa.staff_id=s.id),0)
                   AS advance_outstanding
        FROM staff s
        LEFT JOIN departments d ON d.id=s.department_id AND d.company_id=s.company_id
        LEFT JOIN attendance a ON a.staff_id=s.id AND a.company_id=s.company_id
             AND EXTRACT(MONTH FROM a.att_date)=%s
             AND EXTRACT(YEAR FROM a.att_date)=%s
        WHERE s.company_id=%s {where_active}
        GROUP BY s.id, d.name
        ORDER BY s.is_active DESC, s.name""", (month, year, company_id))
    rows = rows_to_dicts(cur)
    for r in rows:
        r["payable_days"] = (dec(r["present_days"]) + dec(r["half_days"]) * Decimal("0.5")
                             + dec(r["leave_days"]))
        r["attendance_percent"] = attendance_percent(
            r["present_days"], r["absent_days"], r["half_days"], r["leave_days"])
    return rows


# ---------------------------------------------------------------- staff CRUD
@bp.route("/staff")
def staff_list():
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    q = (request.args.get("q") or "").strip()
    dept_filter = request.args.get("department_id") or ""
    status_filter = request.args.get("status") or "active"
    conn = get_db(); cur = conn.cursor()
    try:
        departments = _departments(cur, user["company_id"])
        sql = """
            SELECT s.*, d.name AS department_name, a.status AS today_status,
                   a.overtime_hours AS today_overtime,
                   COALESCE((SELECT SUM(sa.amount - sa.recovered)
                             FROM salary_advances sa
                             WHERE sa.company_id=s.company_id AND sa.staff_id=s.id),0)
                       AS advance_outstanding
            FROM staff s
            LEFT JOIN departments d ON d.id=s.department_id AND d.company_id=s.company_id
            LEFT JOIN attendance a ON a.staff_id=s.id AND a.company_id=s.company_id
                 AND a.att_date=CURRENT_DATE
            WHERE s.company_id=%s"""
        params = [user["company_id"]]
        if status_filter == "active":
            sql += " AND s.is_active=TRUE"
        elif status_filter == "inactive":
            sql += " AND s.is_active=FALSE"
        if dept_filter.isdigit():
            sql += " AND s.department_id=%s"
            params.append(int(dept_filter))
        if q:
            sql += " AND (s.name ILIKE %s OR s.phone ILIKE %s OR s.role ILIKE %s)"
            params += [f"%{q}%"] * 3
        sql += " ORDER BY s.is_active DESC, s.name"
        cur.execute(sql, params)
        staff_rows = rows_to_dicts(cur)
        cur.execute("""
            SELECT COUNT(*) FILTER (WHERE s.is_active) AS total_active,
                   COUNT(a.id) FILTER (WHERE a.status='PRESENT') AS present_today,
                   COUNT(a.id) FILTER (WHERE a.status='ABSENT') AS absent_today,
                   COUNT(a.id) FILTER (WHERE a.status='HALF') AS half_today,
                   COUNT(a.id) FILTER (WHERE a.status='LEAVE') AS leave_today,
                   COUNT(*) FILTER (WHERE s.is_active AND a.id IS NULL) AS not_marked
            FROM staff s
            LEFT JOIN attendance a ON a.staff_id=s.id AND a.company_id=s.company_id
                 AND a.att_date=CURRENT_DATE
            WHERE s.company_id=%s""", (user["company_id"],))
        summary = rows_to_dicts(cur)[0]
    finally:
        cur.close(); conn.close()
    return render_template("staff_list.html", user=user, staff=staff_rows,
                           departments=departments, summary=summary, q=q,
                           department_id=dept_filter, status=status_filter,
                           status_labels=STATUS_LABELS, today=date.today())


def _staff_form_data(form):
    name = (form.get("name") or "").strip()
    if not name:
        raise ValueError("Staff ka naam daalna zaroori hai.")
    if len(name) > 150:
        raise ValueError("Naam bahut lamba hai (150 akshar tak rakho).")
    salary_type = (form.get("salary_type") or "MONTHLY").upper()
    if salary_type not in ("MONTHLY", "DAILY"):
        raise ValueError("Salary type MONTHLY ya DAILY chuno.")
    monthly = _num(form, "monthly_salary", "Monthly salary")
    daily = _num(form, "daily_wage", "Daily wage")
    if salary_type == "MONTHLY" and monthly <= 0:
        raise ValueError("Monthly salary 0 se zyada daalo (ya salary type DAILY chuno).")
    if salary_type == "DAILY" and daily <= 0:
        raise ValueError("Daily wage 0 se zyada daalo (ya salary type MONTHLY chuno).")
    phone = (form.get("phone") or "").strip() or None
    if phone and not PHONE_RE.match(phone):
        raise ValueError("Phone number sahi daalo (10 digit wala).")
    ifsc = ((form.get("bank_ifsc") or "").strip().upper()) or None
    if ifsc and not IFSC_RE.match(ifsc):
        raise ValueError("Bank IFSC sahi daalo (jaise SBIN0123456).")
    dept_raw = (form.get("department_id") or "").strip()
    user_raw = (form.get("user_id") or "").strip()
    return {
        "name": name,
        "role": (form.get("role") or "").strip()[:60] or None,
        "department_id": int(dept_raw) if dept_raw.isdigit() else None,
        "user_id": int(user_raw) if user_raw.isdigit() else None,
        "phone": phone,
        "joining_date": _parse_date(form.get("joining_date"), "Joining date"),
        "salary_type": salary_type,
        "monthly_salary": monthly,
        "daily_wage": daily,
        "overtime_rate": _num(form, "overtime_rate", "Overtime rate (per hour)"),
        "bank_name": (form.get("bank_name") or "").strip()[:100] or None,
        "bank_account": (form.get("bank_account") or "").strip()[:40] or None,
        "bank_ifsc": ifsc,
        "upi_id": (form.get("upi_id") or "").strip()[:80] or None,
    }


@bp.route("/staff/new", methods=["GET", "POST"])
def staff_new():
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    conn = get_db(); cur = conn.cursor()
    try:
        if request.method == "POST":
            try:
                data = _staff_form_data(request.form)
                _validate_ref(cur, user["company_id"], "departments",
                              data["department_id"], "Department")
                _validate_ref(cur, user["company_id"], "users",
                              data["user_id"], "Login user")
                code = resolve_master_code(cur, "staff", user["company_id"],
                                           request.form.get("code", ""))
                cur.execute("""
                    INSERT INTO staff (company_id,code,user_id,name,role,department_id,
                        phone,joining_date,salary_type,monthly_salary,daily_wage,
                        overtime_rate,bank_name,bank_account,bank_ifsc,upi_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    RETURNING id""",
                    (user["company_id"], code, data["user_id"], data["name"], data["role"],
                     data["department_id"], data["phone"], data["joining_date"],
                     data["salary_type"], data["monthly_salary"], data["daily_wage"],
                     data["overtime_rate"], data["bank_name"], data["bank_account"],
                     data["bank_ifsc"], data["upi_id"]))
                staff_id = cur.fetchone()[0]
                audit(cur, user, "CREATE", "staff", staff_id,
                      f"Staff add: {data['name']} ({data['salary_type']})")
                conn.commit()
                flash(f"✅ {data['name']} staff mein add ho gaya.")
                return redirect(url_for("staff.staff_list"))
            except Exception as exc:
                conn.rollback()
                flash(friendly_error(exc), "error")
        departments = _departments(cur, user["company_id"])
        users = _company_users(cur, user["company_id"])
    finally:
        cur.close(); conn.close()
    form_values = dict(request.form) if request.method == "POST" else {}
    if not form_values.get("code"):
        conn = get_db(); cur = conn.cursor()
        try:
            form_values["code"] = next_master_code(cur, "staff",
                                                   user["company_id"])
        except Exception:
            form_values["code"] = ""
        finally:
            cur.close(); conn.close()
    return render_template("staff_form.html", user=user, staff=None,
                           departments=departments, users=users, form=form_values)


@bp.route("/staff/<int:staff_id>/edit", methods=["GET", "POST"])
def staff_edit(staff_id):
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM staff WHERE id=%s AND company_id=%s",
                    (staff_id, user["company_id"]))
        rows = rows_to_dicts(cur)
        if not rows:
            abort(404)
        staff_row = rows[0]
        if request.method == "POST":
            try:
                data = _staff_form_data(request.form)
                _validate_ref(cur, user["company_id"], "departments",
                              data["department_id"], "Department")
                _validate_ref(cur, user["company_id"], "users",
                              data["user_id"], "Login user")
                cur.execute("""
                    UPDATE staff SET user_id=%s,name=%s,role=%s,department_id=%s,
                        phone=%s,joining_date=%s,salary_type=%s,monthly_salary=%s,
                        daily_wage=%s,overtime_rate=%s,bank_name=%s,bank_account=%s,
                        bank_ifsc=%s,upi_id=%s
                    WHERE id=%s AND company_id=%s""",
                    (data["user_id"], data["name"], data["role"],
                     data["department_id"], data["phone"], data["joining_date"],
                     data["salary_type"], data["monthly_salary"], data["daily_wage"],
                     data["overtime_rate"], data["bank_name"], data["bank_account"],
                     data["bank_ifsc"], data["upi_id"], staff_id, user["company_id"]))
                audit(cur, user, "UPDATE", "staff", staff_id,
                      f"Staff edit: {data['name']}")
                conn.commit()
                flash(f"✅ {data['name']} ki jaankari update ho gayi.")
                return redirect(url_for("staff.staff_list"))
            except Exception as exc:
                conn.rollback()
                flash(friendly_error(exc), "error")
        departments = _departments(cur, user["company_id"])
        users = _company_users(cur, user["company_id"])
    finally:
        cur.close(); conn.close()
    form_values = dict(request.form) if request.method == "POST" else {}
    return render_template("staff_form.html", user=user, staff=staff_row,
                           departments=departments, users=users, form=form_values)


@bp.route("/staff/<int:staff_id>/toggle", methods=["POST"])
def staff_toggle(staff_id):
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""UPDATE staff SET is_active = NOT is_active
                       WHERE id=%s AND company_id=%s RETURNING name, is_active""",
                    (staff_id, user["company_id"]))
        row = cur.fetchone()
        if not row:
            abort(404)
        audit(cur, user, "UPDATE", "staff", staff_id,
              f"Staff {'active' if row[1] else 'inactive'}: {row[0]}")
        conn.commit()
        flash(f"✅ {row[0]} ab {'active' if row[1] else 'inactive'} hai.")
    except Exception as exc:
        conn.rollback()
        if getattr(exc, "code", None) == 404:
            raise
        flash(friendly_error(exc), "error")
    finally:
        cur.close(); conn.close()
    return redirect(url_for("staff.staff_list"))


# ---------------------------------------------------------------- attendance
@bp.route("/staff/attendance", methods=["GET", "POST"])
def attendance():
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    raw_date = (request.values.get("att_date") or "").strip()
    try:
        att_date = _parse_date(raw_date, "Attendance date") or date.today()
    except ValueError as exc:
        flash(str(exc), "error")
        att_date = date.today()
    if att_date > date.today():
        flash("Aane wale din ki attendance abhi nahi lag sakti.", "error")
        att_date = date.today()

    conn = get_db(); cur = conn.cursor()
    try:
        if request.method == "POST":
            try:
                marked = 0
                for raw_id in request.form.getlist("staff_id"):
                    if not raw_id.isdigit():
                        continue
                    sid = int(raw_id)
                    status = (request.form.get(f"status_{sid}") or "").upper()
                    if status in ("", "SKIP"):
                        continue
                    if status not in STATUSES:
                        raise ValueError("Attendance status sahi chuno.")
                    overtime = _num(request.form, f"overtime_{sid}",
                                    "Overtime hours")
                    if overtime > 24:
                        raise ValueError("Overtime ek din mein 24 ghante se zyada nahi.")
                    if status in ("ABSENT", "LEAVE"):
                        overtime = Decimal("0")
                    check_in = _parse_time(request.form.get(f"check_in_{sid}"),
                                           "Check-in time")
                    check_out = _parse_time(request.form.get(f"check_out_{sid}"),
                                            "Check-out time")
                    if check_in and check_out and check_out <= check_in:
                        raise ValueError("Check-out time check-in ke baad ka hona chahiye.")
                    remarks = (request.form.get(f"remarks_{sid}") or "").strip()[:255] or None
                    # Staff isi company ka hai — INSERT..SELECT se pakka check
                    cur.execute("""
                        INSERT INTO attendance (company_id,staff_id,att_date,status,
                            check_in,check_out,overtime_hours,remarks,marked_by)
                        SELECT %s,id,%s,%s,%s,%s,%s,%s,%s FROM staff
                        WHERE id=%s AND company_id=%s
                        ON CONFLICT (company_id,staff_id,att_date) DO UPDATE SET
                            status=EXCLUDED.status, check_in=EXCLUDED.check_in,
                            check_out=EXCLUDED.check_out,
                            overtime_hours=EXCLUDED.overtime_hours,
                            remarks=EXCLUDED.remarks, marked_by=EXCLUDED.marked_by""",
                        (user["company_id"], att_date, status, check_in, check_out,
                         overtime, remarks, user["id"], sid, user["company_id"]))
                    marked += cur.rowcount
                if not marked:
                    raise ValueError("Kisi ki attendance select nahi hui — status chuno.")
                audit(cur, user, "UPDATE", "attendance", None,
                      f"{att_date} attendance: {marked} staff mark hue")
                conn.commit()
                flash(f"✅ {att_date.strftime('%d-%m-%Y')} ki attendance save ho gayi "
                      f"({marked} staff).")
                return redirect(url_for("staff.attendance",
                                        att_date=att_date.isoformat()))
            except Exception as exc:
                conn.rollback()
                flash(friendly_error(exc), "error")
        cur.execute("""
            SELECT s.id, s.name, s.role, d.name AS department_name,
                   a.status, a.check_in, a.check_out, a.overtime_hours, a.remarks
            FROM staff s
            LEFT JOIN departments d ON d.id=s.department_id AND d.company_id=s.company_id
            LEFT JOIN attendance a ON a.staff_id=s.id AND a.company_id=s.company_id
                 AND a.att_date=%s
            WHERE s.company_id=%s AND s.is_active=TRUE
            ORDER BY s.name""", (att_date, user["company_id"]))
        rows = rows_to_dicts(cur)
    finally:
        cur.close(); conn.close()
    summary = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
    summary["not_marked"] = sum(1 for r in rows if not r["status"])
    return render_template("staff_attendance.html", user=user, rows=rows,
                           att_date=att_date, today=date.today(),
                           summary=summary, status_labels=STATUS_LABELS)


@bp.route("/staff/attendance/report")
def attendance_report():
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    try:
        month, year = _month_year(request.args)
    except ValueError as exc:
        flash(str(exc), "error")
        month, year = date.today().month, date.today().year
    conn = get_db(); cur = conn.cursor()
    try:
        rows = _attendance_aggregate(cur, user["company_id"], month, year)
    finally:
        cur.close(); conn.close()
    if request.args.get("format") == "csv":
        return _csv_response(
            f"attendance-{year}-{month:02d}.csv",
            ["Staff", "Role", "Department", "Present", "Absent", "Half",
             "Leave (paid)", "Payable Days", "Overtime Hours", "Attendance %"],
            [[r["name"], r["role"] or "", r["department_name"] or "",
              r["present_days"], r["absent_days"], r["half_days"], r["leave_days"],
              r["payable_days"], r["overtime_hours"], r["attendance_percent"]]
             for r in rows])
    totals = {k: sum(dec(r[k]) for r in rows) for k in
              ("present_days", "absent_days", "half_days", "leave_days",
               "overtime_hours")}
    return render_template("staff_attendance_report.html", user=user, rows=rows,
                           month=month, year=year, month_name=MONTH_NAMES[month],
                           month_names=MONTH_NAMES, totals=totals)


# ---------------------------------------------------------------- advance
@bp.route("/staff/advance", methods=["GET", "POST"])
def advance():
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    conn = get_db(); cur = conn.cursor()
    try:
        if request.method == "POST":
            try:
                staff_raw = (request.form.get("staff_id") or "").strip()
                if not staff_raw.isdigit():
                    raise ValueError("Staff chuno jise advance diya hai.")
                amount = _num(request.form, "amount", "Advance amount")
                if amount <= 0:
                    raise ValueError("Advance amount 0 se zyada daalo.")
                adv_date = _parse_date(request.form.get("advance_date"),
                                       "Advance date") or date.today()
                if adv_date > date.today():
                    raise ValueError("Advance date aaj se aage ki nahi ho sakti.")
                remarks = (request.form.get("remarks") or "").strip()[:255] or None
                cur.execute("""
                    INSERT INTO salary_advances (company_id,staff_id,advance_date,
                        amount,remarks,created_by)
                    SELECT %s,id,%s,%s,%s,%s FROM staff
                    WHERE id=%s AND company_id=%s AND is_active=TRUE
                    RETURNING id""",
                    (user["company_id"], adv_date, amount, remarks, user["id"],
                     int(staff_raw), user["company_id"]))
                row = cur.fetchone()
                if not row:
                    raise ValueError("Staff nahi mila ya inactive hai.")
                audit(cur, user, "CREATE", "salary_advance", row[0],
                      f"Advance ₹{amount} staff #{staff_raw} ko")
                conn.commit()
                flash(f"✅ ₹{amount} advance entry ho gayi. Salary slip mein "
                      "khud kat jayega.")
                return redirect(url_for("staff.advance"))
            except Exception as exc:
                conn.rollback()
                flash(friendly_error(exc), "error")
        cur.execute("""SELECT id, name, role FROM staff
                       WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                    (user["company_id"],))
        staff_rows = rows_to_dicts(cur)
        cur.execute("""
            SELECT sa.*, s.name AS staff_name,
                   (sa.amount - sa.recovered) AS balance
            FROM salary_advances sa
            JOIN staff s ON s.id=sa.staff_id AND s.company_id=sa.company_id
            WHERE sa.company_id=%s
            ORDER BY sa.advance_date DESC, sa.id DESC LIMIT 100""",
            (user["company_id"],))
        advances = rows_to_dicts(cur)
        cur.execute("""
            SELECT s.id, s.name, s.role,
                   COALESCE(SUM(sa.amount),0) AS total_advance,
                   COALESCE(SUM(sa.recovered),0) AS total_recovered,
                   COALESCE(SUM(sa.amount - sa.recovered),0) AS outstanding
            FROM staff s
            LEFT JOIN salary_advances sa ON sa.staff_id=s.id
                 AND sa.company_id=s.company_id
            WHERE s.company_id=%s AND s.is_active=TRUE
            GROUP BY s.id ORDER BY outstanding DESC, s.name""",
            (user["company_id"],))
        balances = rows_to_dicts(cur)
    finally:
        cur.close(); conn.close()
    total_outstanding = sum(dec(b["outstanding"]) for b in balances)
    return render_template("staff_advance.html", user=user, staff=staff_rows,
                           advances=advances, balances=balances,
                           total_outstanding=total_outstanding, today=date.today())


# ---------------------------------------------------------------- salary
@bp.route("/staff/salary", methods=["GET", "POST"])
def salary():
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    try:
        month, year = _month_year(request.values)
    except ValueError as exc:
        flash(str(exc), "error")
        month, year = date.today().month, date.today().year
    days_in_month = calendar.monthrange(year, month)[1]
    conn = get_db(); cur = conn.cursor()
    try:
        if request.method == "POST":
            try:
                rows = _attendance_aggregate(cur, user["company_id"], month, year)
                # Active staff + jinki is mahine attendance hai (inactive bhi)
                rows = [r for r in rows if r["is_active"] or dec(r["marked_days"]) > 0]
                if not rows:
                    raise ValueError("Pehle staff add karo, phir salary banao.")
                cur.execute("""SELECT staff_id, status, other_deduction
                               FROM salary_slips
                               WHERE company_id=%s AND period_month=%s
                                 AND period_year=%s""",
                            (user["company_id"], month, year))
                existing = {r[0]: {"status": r[1], "other_deduction": r[2]}
                            for r in cur.fetchall()}
                made = updated = skipped_paid = no_attendance = 0
                for r in rows:
                    old = existing.get(r["id"])
                    if old and old["status"] == "PAID":
                        skipped_paid += 1
                        continue
                    if dec(r["marked_days"]) == 0:
                        no_attendance += 1
                    calc = calculate_salary(
                        salary_type=r["salary_type"],
                        monthly_salary=r["monthly_salary"],
                        daily_wage=r["daily_wage"],
                        present_days=r["present_days"],
                        absent_days=r["absent_days"],
                        half_days=r["half_days"],
                        leave_days=r["leave_days"],
                        overtime_hours=r["overtime_hours"],
                        overtime_rate=r["overtime_rate"],
                        days_in_month=days_in_month,
                        advance_outstanding=r["advance_outstanding"],
                        other_deduction=(old or {}).get("other_deduction", 0))
                    cur.execute("""
                        INSERT INTO salary_slips (company_id,staff_id,period_month,
                            period_year,present_days,absent_days,half_days,leave_days,
                            overtime_hours,gross_amount,overtime_amount,
                            advance_deduction,other_deduction,net_payable,
                            status,remarks,created_by)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'DRAFT',%s,%s)
                        ON CONFLICT (company_id,staff_id,period_month,period_year)
                        DO UPDATE SET present_days=EXCLUDED.present_days,
                            absent_days=EXCLUDED.absent_days,
                            half_days=EXCLUDED.half_days,
                            leave_days=EXCLUDED.leave_days,
                            overtime_hours=EXCLUDED.overtime_hours,
                            gross_amount=EXCLUDED.gross_amount,
                            overtime_amount=EXCLUDED.overtime_amount,
                            advance_deduction=EXCLUDED.advance_deduction,
                            other_deduction=EXCLUDED.other_deduction,
                            net_payable=EXCLUDED.net_payable
                        WHERE salary_slips.status='DRAFT'""",
                        (user["company_id"], r["id"], month, year,
                         calc["present_days"], calc["absent_days"], calc["half_days"],
                         calc["leave_days"], calc["overtime_hours"],
                         calc["gross_amount"], calc["overtime_amount"],
                         calc["advance_deduction"], calc["other_deduction"],
                         calc["net_payable"],
                         "Leave paid maani gayi hai", user["id"]))
                    if old:
                        updated += 1
                    else:
                        made += 1
                audit(cur, user, "CREATE", "salary_slip", None,
                      f"{MONTH_NAMES[month]} {year} salary: {made} nayi, "
                      f"{updated} update, {skipped_paid} paid skip")
                conn.commit()
                msg = (f"✅ {MONTH_NAMES[month]} {year} ki salary taiyaar: "
                       f"{made} nayi slip, {updated} update.")
                if skipped_paid:
                    msg += f" {skipped_paid} slip pehle se PAID thi, chhui nahi."
                if no_attendance:
                    msg += (f" ⚠️ {no_attendance} staff ki attendance hi nahi hai "
                            "— unki slip ₹0 bani hai, pehle attendance bharo.")
                flash(msg)
                return redirect(url_for("staff.salary", month=month, year=year))
            except Exception as exc:
                conn.rollback()
                flash(friendly_error(exc), "error")
        cur.execute("""
            SELECT ss.*, s.name AS staff_name, s.role AS staff_role,
                   s.salary_type, d.name AS department_name
            FROM salary_slips ss
            JOIN staff s ON s.id=ss.staff_id AND s.company_id=ss.company_id
            LEFT JOIN departments d ON d.id=s.department_id AND d.company_id=s.company_id
            WHERE ss.company_id=%s AND ss.period_month=%s AND ss.period_year=%s
            ORDER BY s.name""", (user["company_id"], month, year))
        slips = rows_to_dicts(cur)
    finally:
        cur.close(); conn.close()
    totals = {
        "gross": sum(dec(s["gross_amount"]) + dec(s["overtime_amount"]) for s in slips),
        "advance": sum(dec(s["advance_deduction"]) for s in slips),
        "other": sum(dec(s["other_deduction"]) for s in slips),
        "net": sum(dec(s["net_payable"]) for s in slips),
        "paid_net": sum(dec(s["net_payable"]) for s in slips if s["status"] == "PAID"),
        "draft": sum(1 for s in slips if s["status"] == "DRAFT"),
        "paid": sum(1 for s in slips if s["status"] == "PAID"),
    }
    totals["pending_net"] = totals["net"] - totals["paid_net"]
    return render_template("staff_salary.html", user=user, slips=slips,
                           month=month, year=year, month_name=MONTH_NAMES[month],
                           month_names=MONTH_NAMES, days_in_month=days_in_month,
                           totals=totals)


def _slip_or_404(cur, user, slip_id, for_update=False):
    cur.execute(f"""
        SELECT ss.*, s.name AS staff_name, s.role AS staff_role, s.phone,
               s.salary_type, s.monthly_salary, s.daily_wage, s.overtime_rate,
               s.bank_name, s.bank_account, s.bank_ifsc, s.upi_id,
               s.joining_date, d.name AS department_name, c.name AS company_name
        FROM salary_slips ss
        JOIN staff s ON s.id=ss.staff_id AND s.company_id=ss.company_id
        LEFT JOIN departments d ON d.id=s.department_id AND d.company_id=s.company_id
        LEFT JOIN companies c ON c.id=ss.company_id
        WHERE ss.id=%s AND ss.company_id=%s
        {'FOR UPDATE OF ss' if for_update else ''}""",
        (slip_id, user["company_id"]))
    rows = rows_to_dicts(cur)
    if not rows:
        abort(404)
    return rows[0]


@bp.route("/staff/salary/<int:slip_id>")
def salary_slip(slip_id):
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    conn = get_db(); cur = conn.cursor()
    try:
        slip = _slip_or_404(cur, user, slip_id)
    finally:
        cur.close(); conn.close()
    payable = (dec(slip["present_days"]) + dec(slip["half_days"]) * Decimal("0.5")
               + dec(slip["leave_days"]))
    return render_template(
        "staff_slip.html", user=user, slip=slip, payable_days=payable,
        month_name=MONTH_NAMES[slip["period_month"]],
        days_in_month=calendar.monthrange(slip["period_year"],
                                          slip["period_month"])[1],
        payment_modes=PAYMENT_MODES, today=date.today())


@bp.route("/staff/salary/<int:slip_id>/pay", methods=["POST"])
def salary_pay(slip_id):
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    conn = get_db(); cur = conn.cursor()
    try:
        slip = _slip_or_404(cur, user, slip_id, for_update=True)
        if slip["status"] == "PAID":
            flash("Ye slip pehle se PAID hai, dobara pay nahi hogi.", "error")
            return redirect(url_for("staff.salary_slip", slip_id=slip_id))
        paid_date = _parse_date(request.form.get("paid_date"),
                                "Payment date") or date.today()
        mode = (request.form.get("payment_mode") or "CASH").upper()
        if mode not in PAYMENT_MODES:
            raise ValueError("Payment mode sahi chuno (Cash/Bank/UPI/Cheque).")
        remarks = (request.form.get("remarks") or "").strip()[:255] or slip["remarks"]
        cur.execute("""UPDATE salary_slips SET status='PAID', paid_date=%s,
                       payment_mode=%s, remarks=%s
                       WHERE id=%s AND company_id=%s AND status='DRAFT'""",
                    (paid_date, mode, remarks, slip_id, user["company_id"]))
        # Advance recovery FIFO — sabse purana advance pehle kata
        to_recover = dec(slip["advance_deduction"])
        recovered_now = Decimal("0")
        if to_recover > 0:
            cur.execute("""SELECT id, amount, recovered FROM salary_advances
                           WHERE company_id=%s AND staff_id=%s
                             AND amount > recovered
                           ORDER BY advance_date, id FOR UPDATE""",
                        (user["company_id"], slip["staff_id"]))
            for adv_id, amount, recovered in cur.fetchall():
                if to_recover <= 0:
                    break
                balance = dec(amount) - dec(recovered)
                take = min(balance, to_recover)
                cur.execute("""UPDATE salary_advances
                               SET recovered = recovered + %s
                               WHERE id=%s AND company_id=%s""",
                            (take, adv_id, user["company_id"]))
                to_recover -= take
                recovered_now += take
        audit(cur, user, "UPDATE", "salary_slip", slip_id,
              f"Salary PAID {slip['staff_name']} ₹{slip['net_payable']} "
              f"({mode}), advance recovered ₹{recovered_now}")
        conn.commit()
        flash(f"✅ {slip['staff_name']} ki salary PAID mark ho gayi "
              f"(₹{slip['net_payable']}, {mode})."
              + (f" Advance ₹{recovered_now} kat gaya." if recovered_now else ""))
    except Exception as exc:
        conn.rollback()
        if getattr(exc, "code", None) == 404:
            raise
        flash(friendly_error(exc), "error")
    finally:
        cur.close(); conn.close()
    return redirect(url_for("staff.salary_slip", slip_id=slip_id))


@bp.route("/staff/salary/<int:slip_id>/deduction", methods=["POST"])
def salary_deduction(slip_id):
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    conn = get_db(); cur = conn.cursor()
    try:
        slip = _slip_or_404(cur, user, slip_id, for_update=True)
        if slip["status"] == "PAID":
            raise ValueError("PAID slip mein deduction nahi badal sakta.")
        other = _num(request.form, "other_deduction", "Other deduction")
        net = (dec(slip["gross_amount"]) + dec(slip["overtime_amount"])
               - dec(slip["advance_deduction"]) - other)
        if net < 0:
            raise ValueError("Deduction itna zyada hai ki net salary negative "
                             "ho jayegi — kam daalo.")
        cur.execute("""UPDATE salary_slips SET other_deduction=%s, net_payable=%s
                       WHERE id=%s AND company_id=%s AND status='DRAFT'""",
                    (money(other), money(net), slip_id, user["company_id"]))
        audit(cur, user, "UPDATE", "salary_slip", slip_id,
              f"Other deduction ₹{money(other)} set ({slip['staff_name']})")
        conn.commit()
        flash(f"✅ Deduction set ho gaya. Nayi net salary ₹{money(net)} hai.")
    except Exception as exc:
        conn.rollback()
        if getattr(exc, "code", None) == 404:
            raise
        flash(friendly_error(exc), "error")
    finally:
        cur.close(); conn.close()
    return redirect(url_for("staff.salary_slip", slip_id=slip_id))


# ---------------------------------------------------------------- reports
@bp.route("/staff/reports")
def reports():
    user = require(roles=ADMIN, module=MODULE)
    if not user:
        return login_redirect()
    try:
        month, year = _month_year(request.args)
    except ValueError as exc:
        flash(str(exc), "error")
        month, year = date.today().month, date.today().year
    conn = get_db(); cur = conn.cursor()
    try:
        perf = _attendance_aggregate(cur, user["company_id"], month, year)
        cur.execute("""
            SELECT staff_id, gross_amount, overtime_amount, advance_deduction,
                   other_deduction, net_payable, status
            FROM salary_slips
            WHERE company_id=%s AND period_month=%s AND period_year=%s""",
            (user["company_id"], month, year))
        slips = {r["staff_id"]: r for r in rows_to_dicts(cur)}
        for r in perf:
            slip = slips.get(r["id"])
            r["salary_cost"] = (dec(slip["gross_amount"]) + dec(slip["overtime_amount"])
                                if slip else Decimal("0"))
            r["net_payable"] = dec(slip["net_payable"]) if slip else Decimal("0")
            r["slip_status"] = slip["status"] if slip else "—"
        cur.execute("""
            SELECT period_year, period_month, COUNT(*) AS slips,
                   COALESCE(SUM(gross_amount + overtime_amount),0) AS total_cost,
                   COALESCE(SUM(net_payable),0) AS total_net,
                   COALESCE(SUM(net_payable) FILTER (WHERE status='PAID'),0) AS paid_net,
                   COALESCE(SUM(advance_deduction),0) AS advance_deducted
            FROM salary_slips WHERE company_id=%s
            GROUP BY period_year, period_month
            ORDER BY period_year DESC, period_month DESC LIMIT 12""",
            (user["company_id"],))
        monthly = rows_to_dicts(cur)
        for m in monthly:
            m["month_name"] = MONTH_NAMES[m["period_month"]]
            m["pending_net"] = dec(m["total_net"]) - dec(m["paid_net"])
    finally:
        cur.close(); conn.close()
    if request.args.get("format") == "csv":
        return _csv_response(
            f"staff-report-{year}-{month:02d}.csv",
            ["Staff", "Role", "Department", "Present", "Absent", "Half",
             "Leave (paid)", "Overtime Hours", "Attendance %",
             "Salary Cost (gross+overtime)", "Net Payable", "Slip Status",
             "Advance Bacha"],
            [[r["name"], r["role"] or "", r["department_name"] or "",
              r["present_days"], r["absent_days"], r["half_days"], r["leave_days"],
              r["overtime_hours"], r["attendance_percent"], r["salary_cost"],
              r["net_payable"], r["slip_status"], r["advance_outstanding"]]
             for r in perf])
    totals = {
        "cost": sum(r["salary_cost"] for r in perf),
        "net": sum(r["net_payable"] for r in perf),
        "advance_outstanding": sum(dec(r["advance_outstanding"]) for r in perf),
        "staff": sum(1 for r in perf if r["is_active"]),
    }
    return render_template("staff_reports.html", user=user, rows=perf,
                           monthly=monthly, month=month, year=year,
                           month_name=MONTH_NAMES[month],
                           month_names=MONTH_NAMES, totals=totals)
