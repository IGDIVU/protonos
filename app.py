import os
from datetime import date
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import check_password_hash, generate_password_hash
from db import get_db

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "fallback-secret")

# ---------------- HELPERS ----------------

def current_user():
    if "user_pk" not in session:
        return None
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT id, user_id, full_name, role, company_id FROM users WHERE id=%s",
                (session["user_pk"],))
    row = cur.fetchone()
    cur.close(); conn.close()
    if not row:
        return None
    return {"id": row[0], "user_id": row[1], "full_name": row[2],
            "role": row[3], "company_id": row[4]}

def user_perms(user_pk):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT permission FROM user_permissions WHERE user_id=%s", (user_pk,))
    perms = [r[0] for r in cur.fetchall()]
    cur.close(); conn.close()
    return perms

# ---------------- AUTH ----------------

@app.route("/")
def index():
    return redirect(url_for("login_page"))

@app.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        code = request.form.get("company_code", "").strip().upper()
        uid = request.form.get("user_id", "").strip()
        pwd = request.form.get("password", "")
        conn = get_db(); cur = conn.cursor()
        cur.execute("""SELECT u.id, u.password_hash, u.role, c.id
                       FROM users u JOIN companies c ON c.id=u.company_id
                       WHERE c.code=%s AND u.user_id=%s AND u.is_active=TRUE""",
                    (code, uid))
        row = cur.fetchone()
        cur.close(); conn.close()
        if row and check_password_hash(row[1], pwd):
            session["user_pk"] = row[0]
            session["role"] = row[2]
            session["company_id"] = row[3]
            return redirect(url_for("home"))
        flash("Invalid company code / user id / password")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login_page"))

# ---------------- HOME ----------------

@app.route("/home")
def home():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT id, name FROM departments WHERE company_id=%s AND is_active=TRUE ORDER BY id",
                (user["company_id"],))
    departments = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
    cur.close(); conn.close()
    perms = user_perms(user["id"])
    return render_template("home.html", departments=departments,
                           user_name=user["full_name"] or user["user_id"],
                           role=user["role"], perms=perms)

@app.route("/api/indents")
def api_indents():
    user = current_user()
    if not user:
        return jsonify({"indents": []}), 401
    dept = request.args.get("dept")
    date_q = request.args.get("date")
    indent_type = request.args.get("type", "STORE")
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT i.id, i.indent_type, i.status, COALESCE(u.full_name, u.user_id)
                   FROM indents i JOIN users u ON u.id=i.created_by
                   WHERE i.department_id=%s AND i.indent_date=%s AND i.indent_type=%s
                   ORDER BY i.id DESC""", (dept, date_q, indent_type))
    rows = [{"id": r[0], "indent_type": r[1], "status": r[2], "created_by_name": r[3]}
            for r in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify({"indents": rows})

# ---------------- DEPARTMENTS ADMIN ----------------

@app.route("/admin/departments")
def admin_departments():
    user = current_user()
    if not user or "dept_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT id, name, is_active FROM departments WHERE company_id=%s ORDER BY id",
                (user["company_id"],))
    depts = [{"id": r[0], "name": r[1], "is_active": r[2]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("admin_departments.html", departments=depts)

@app.route("/admin/departments/add", methods=["POST"])
def add_department():
    user = current_user()
    if not user or "dept_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    name = request.form.get("name", "").strip()
    if name:
        conn = get_db(); cur = conn.cursor()
        cur.execute("INSERT INTO departments (company_id, name) VALUES (%s,%s)",
                    (user["company_id"], name))
        conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_departments"))

@app.route("/admin/departments/rename/<int:did>", methods=["POST"])
def rename_department(did):
    user = current_user()
    if not user or "dept_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    name = request.form.get("name", "").strip()
    if name:
        conn = get_db(); cur = conn.cursor()
        cur.execute("UPDATE departments SET name=%s WHERE id=%s AND company_id=%s",
                    (name, did, user["company_id"]))
        conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_departments"))

@app.route("/admin/departments/toggle/<int:did>", methods=["POST"])
def toggle_department(did):
    user = current_user()
    if not user or "dept_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE departments SET is_active = NOT is_active WHERE id=%s AND company_id=%s",
                (did, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_departments"))

# ---------------- USERS ADMIN ----------------

@app.route("/admin/users")
def admin_users():
    user = current_user()
    if not user or "user_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT id, user_id, full_name, role, is_active FROM users WHERE company_id=%s ORDER BY id",
                (user["company_id"],))
    users = [{"id": r[0], "user_id": r[1], "full_name": r[2], "role": r[3], "is_active": r[4]}
             for r in cur.fetchall()]
    perm_map = {}
    for u in users:
        cur.execute("SELECT permission FROM user_permissions WHERE user_id=%s", (u["id"],))
        perm_map[u["id"]] = [r[0] for r in cur.fetchall()]
    cur.close(); conn.close()
    all_perms = ["user_manage", "dept_manage", "indent_punch", "indent_authorize"]
    return render_template("admin_users.html", users=users, perm_map=perm_map,
                           all_perms=all_perms, current_user_id=user["id"])

@app.route("/admin/users/add", methods=["POST"])
def add_user():
    user = current_user()
    if not user or "user_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    uid = request.form.get("user_id", "").strip()
    pwd = request.form.get("password", "")
    full_name = request.form.get("full_name", "").strip()
    role = request.form.get("role", "staff")
    perms = request.form.getlist("perms")
    if uid and pwd:
        conn = get_db(); cur = conn.cursor()
        try:
            cur.execute("""INSERT INTO users (company_id, user_id, password_hash, full_name, role)
                           VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                        (user["company_id"], uid, generate_password_hash(pwd), full_name, role))
            new_id = cur.fetchone()[0]
            for p in perms:
                cur.execute("INSERT INTO user_permissions (user_id, permission) VALUES (%s,%s)",
                            (new_id, p))
            conn.commit()
        except Exception as e:
            conn.rollback()
            flash(f"Error: {e}")
        finally:
            cur.close(); conn.close()
    return redirect(url_for("admin_users"))

@app.route("/admin/users/edit/<int:uid>", methods=["GET", "POST"])
def edit_user(uid):
    user = current_user()
    if not user or "user_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        role = request.form.get("role", "staff")
        pwd = request.form.get("password", "").strip()
        perms = request.form.getlist("perms")
        try:
            if pwd:
                cur.execute("""UPDATE users SET full_name=%s, role=%s, password_hash=%s
                               WHERE id=%s AND company_id=%s""",
                            (full_name, role, generate_password_hash(pwd), uid, user["company_id"]))
            else:
                cur.execute("""UPDATE users SET full_name=%s, role=%s
                               WHERE id=%s AND company_id=%s""",
                            (full_name, role, uid, user["company_id"]))
            cur.execute("DELETE FROM user_permissions WHERE user_id=%s", (uid,))
            for p in perms:
                cur.execute("INSERT INTO user_permissions (user_id, permission) VALUES (%s,%s)",
                            (uid, p))
            conn.commit()
        except Exception as e:
            conn.rollback()
            flash(f"Error: {e}")
        finally:
            cur.close(); conn.close()
        return redirect(url_for("admin_users"))
    cur.execute("SELECT id, user_id, full_name, role, is_active FROM users WHERE id=%s AND company_id=%s",
                (uid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return redirect(url_for("admin_users"))
    edit_u = {"id": row[0], "user_id": row[1], "full_name": row[2], "role": row[3], "is_active": row[4]}
    cur.execute("SELECT permission FROM user_permissions WHERE user_id=%s", (uid,))
    edit_perms = [r[0] for r in cur.fetchall()]
    cur.close(); conn.close()
    all_perms = ["user_manage", "dept_manage", "indent_punch", "indent_authorize"]
    return render_template("edit_user.html", edit_u=edit_u, edit_perms=edit_perms, all_perms=all_perms)

@app.route("/admin/users/delete/<int:uid>", methods=["POST"])
def delete_user(uid):
    user = current_user()
    if not user or "user_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    if uid == user["id"]:
        flash("Aap khud ko delete nahi kar sakte")
        return redirect(url_for("admin_users"))
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("DELETE FROM user_permissions WHERE user_id=%s", (uid,))
        cur.execute("DELETE FROM users WHERE id=%s AND company_id=%s",
                    (uid, user["company_id"]))
        conn.commit()
    except Exception as e:
        conn.rollback()
        flash(f"Error: {e}")
    finally:
        cur.close(); conn.close()
    return redirect(url_for("admin_users"))

@app.route("/admin/users/toggle/<int:uid>", methods=["POST"])
def toggle_user(uid):
    user = current_user()
    if not user or "user_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE users SET is_active = NOT is_active WHERE id=%s AND company_id=%s",
                (uid, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_users"))

# ---------------- STORE INDENT PUNCH ----------------

@app.route("/indent/new", methods=["GET", "POST"])
def indent_new():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    if request.method == "GET":
        dept_id = request.args.get("dept")
        indent_type = request.args.get("type", "STORE")
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s",
                    (dept_id, user["company_id"]))
        drow = cur.fetchone()
        if not drow:
            cur.close(); conn.close()
            return redirect(url_for("home"))
        dept_name = drow[0]
        cur.execute("""SELECT i.id, i.name, i.icon_url, i.unit
                       FROM items i
                       JOIN item_departments idp ON idp.item_id=i.id
                       WHERE idp.department_id=%s AND i.is_active=TRUE
                       ORDER BY i.name""", (dept_id,))
        items = [{"id": r[0], "name": r[1], "icon_url": r[2], "unit": r[3]}
                 for r in cur.fetchall()]
        cur.close(); conn.close()
        return render_template("indent_punch.html", dept_id=dept_id,
                               dept_name=dept_name, indent_type=indent_type, items=items)
    data = request.get_json()
    conn = get_db(); cur = conn.cursor()
    cur.execute("""INSERT INTO indents (company_id, department_id, indent_type, indent_date, status, created_by)
                   VALUES (%s,%s,%s,CURRENT_DATE,'PENDING',%s) RETURNING id""",
                (user["company_id"], data["dept"], data["indent_type"], user["id"]))
    indent_id = cur.fetchone()[0]
    for it in data["items"]:
        cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                    (indent_id, it["id"], it["qty"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True, "indent_id": indent_id})

# ---------------- VEG INDENT (special) ----------------

@app.route("/indent/veg")
def indent_veg():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    dept_id = request.args.get("dept")
    conn = get_db(); cur = conn.cursor()

    cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s",
                (dept_id, user["company_id"]))
    drow = cur.fetchone()
    if not drow:
        cur.close(); conn.close()
        return redirect(url_for("home"))
    dept_name = drow[0]

    cur.execute("""SELECT id, status FROM indents
                   WHERE company_id=%s AND department_id=%s AND indent_type='VEG'
                     AND indent_date=CURRENT_DATE LIMIT 1""",
                (user["company_id"], dept_id))
    existing = cur.fetchone()
    is_locked = existing is not None
    indent_id = existing[0] if existing else None
    status = existing[1] if existing else None

    cur.execute("""SELECT id, name, category, unit, icon_url
                   FROM items
                   WHERE company_id=%s AND category IS NOT NULL AND is_active=TRUE
                   ORDER BY category, name""", (user["company_id"],))
    rows = cur.fetchall()

    grouped = {}
    categories = []
    for r in rows:
        cat = r[2]
        if cat not in grouped:
            grouped[cat] = []
            categories.append(cat)
        grouped[cat].append({"id": r[0], "name": r[1], "category": r[2],
                             "unit": r[3], "icon_url": r[4], "qty": 0})

    if indent_id:
        cur.execute("""SELECT ii.item_id, ii.qty FROM indent_items ii
                       JOIN items i ON i.id=ii.item_id
                       WHERE ii.indent_id=%s AND i.category IS NOT NULL""", (indent_id,))
        qty_map = {r[0]: float(r[1]) for r in cur.fetchall()}
        for cat in grouped:
            for it in grouped[cat]:
                if it["id"] in qty_map:
                    it["qty"] = qty_map[it["id"]]

    cur.close(); conn.close()

    status_class = status.lower() if status else "pending"
    return render_template("indent_veg.html",
                           dept_id=dept_id, dept_name=dept_name,
                           grouped=grouped, categories=categories,
                           indent_id=indent_id, is_locked=is_locked,
                           status=status or "NEW", status_class=status_class,
                           today=date.today().isoformat())

@app.route("/indent/veg", methods=["POST"])
def indent_veg_create():
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    data = request.get_json()
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT id FROM indents
                   WHERE company_id=%s AND department_id=%s AND indent_type='VEG'
                     AND indent_date=CURRENT_DATE LIMIT 1""",
                (user["company_id"], data["dept"]))
    if cur.fetchone():
        cur.close(); conn.close()
        return jsonify({"ok": False, "error": "Aaj ka Veg Indent already ban chuka hai."}), 400
    cur.execute("""INSERT INTO indents (company_id, department_id, indent_type, indent_date, status, created_by)
                   VALUES (%s,%s,'VEG',CURRENT_DATE,'PENDING',%s) RETURNING id""",
                (user["company_id"], data["dept"], user["id"]))
    indent_id = cur.fetchone()[0]
    for it in data["items"]:
        cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                    (indent_id, it["id"], it["qty"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True, "indent_id": indent_id})

@app.route("/indent/veg/update/<int:iid>", methods=["POST"])
def indent_veg_update(iid):
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    data = request.get_json()
    conn = get_db(); cur = conn.cursor()
    cur.execute("DELETE FROM indent_items WHERE indent_id=%s", (iid,))
    for it in data["items"]:
        cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                    (iid, it["id"], it["qty"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

# ---------------- INDENT VIEW / AUTHORIZE ----------------

@app.route("/indent/<int:iid>")
def indent_view(iid):
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT i.id, i.indent_type, i.indent_date, i.status,
                          d.name, COALESCE(u.full_name,u.user_id)
                   FROM indents i
                   JOIN departments d ON d.id=i.department_id
                   JOIN users u ON u.id=i.created_by
                   WHERE i.id=%s AND i.company_id=%s""", (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return redirect(url_for("home"))
    indent = {"id": row[0], "indent_type": row[1], "indent_date": str(row[2]),
              "status": row[3], "dept_name": row[4], "created_by_name": row[5]}
    cur.execute("""SELECT ii.id, it.name, ii.qty, ii.approved_qty, ii.remarks
                   FROM indent_items ii JOIN items it ON it.id=ii.item_id
                   WHERE ii.indent_id=%s ORDER BY ii.id""", (iid,))
    items = [{"id": r[0], "name": r[1], "qty": float(r[2]),
              "approved_qty": float(r[3]) if r[3] is not None else None,
              "remarks": r[4]} for r in cur.fetchall()]
    cur.close(); conn.close()
    perms = user_perms(user["id"])
    return render_template("indent_view.html", indent=indent, items=items,
                           role=user["role"], perms=perms)

@app.route("/indent/<int:iid>/authorize", methods=["POST"])
def indent_authorize(iid):
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    data = request.get_json()
    conn = get_db(); cur = conn.cursor()
    for it in data["items"]:
        cur.execute("UPDATE indent_items SET approved_qty=%s WHERE id=%s AND indent_id=%s",
                    (it["approved_qty"], it["id"], iid))
    cur.execute("""UPDATE indents SET status=%s, authorized_by=%s, authorized_at=NOW()
                   WHERE id=%s AND company_id=%s""",
                (data["next_status"], user["id"], iid, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

# ---------------- ITEMS ADMIN (icon upload) ----------------

@app.route("/admin/items")
def admin_items():
    user = current_user()
    if not user or "user_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT id, name, category, unit, icon_url, is_active
                   FROM items WHERE company_id=%s ORDER BY category NULLS LAST, name""",
                (user["company_id"],))
    items = [{"id": r[0], "name": r[1], "category": r[2], "unit": r[3],
              "icon_url": r[4], "is_active": r[5]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("admin_items.html", items=items)

@app.route("/admin/items/icon/<int:iid>", methods=["POST"])
def admin_item_icon(iid):
    user = current_user()
    if not user or "user_manage" not in user_perms(user["id"]):
        return redirect(url_for("home"))
    icon_url = request.form.get("icon_url", "").strip()
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE items SET icon_url=%s WHERE id=%s AND company_id=%s",
                (icon_url or None, iid, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_items"))
