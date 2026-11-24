import os
from datetime import date
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory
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

def can_edit_indent(user, indent_row):
    """Kaun indent edit kar sakta hai."""
    role = user["role"]
    if role in ("admin", "store"):
        return True
    # Veg/Kitchen sirf apne dept ka PENDING indent edit kar sakte hain
    if role in ("veg", "kitchen"):
        if indent_row["status"] not in ("PENDING", "AUTHORIZED"):
            return False
        if indent_row["indent_type"] == "VEG" and role != "veg":
            return False
        if indent_row["indent_type"] == "STORE" and role != "kitchen":
            return False
        return True
    return False

# ---------------- PWA FILES ----------------

@app.route("/manifest.json")
def manifest():
    return send_from_directory("static", "manifest.json", mimetype="application/manifest+json")

@app.route("/sw.js")
def service_worker():
    resp = send_from_directory("static", "sw.js", mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp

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
    # Store dept id for store role
    cur.execute("""SELECT id FROM departments WHERE company_id=%s AND name='Store'
                   AND is_active=TRUE LIMIT 1""", (user["company_id"],))
    srow = cur.fetchone()
    store_dept_id = srow[0] if srow else (departments[0]["id"] if departments else 1)
    cur.close(); conn.close()
    perms = user_perms(user["id"])
    if user["role"] == "veg":
        return render_template("veg_home.html", departments=departments,
                               user_name=user["full_name"] or user["user_id"],
                               role=user["role"], perms=perms,
                               today=date.today().isoformat())
    return render_template("home.html", departments=departments,
                           user_name=user["full_name"] or user["user_id"],
                           role=user["role"], perms=perms,
                           today=date.today().isoformat(),
                           store_dept_id=store_dept_id)

@app.route("/api/indents")
def api_indents():
    user = current_user()
    if not user:
        return jsonify({"indents": []}), 401
    dept = request.args.get("dept")
    date_q = request.args.get("date")
    indent_type = request.args.get("type", "STORE")
    conn = get_db(); cur = conn.cursor()
    if dept:
        cur.execute("""SELECT i.id, i.indent_type, i.status, COALESCE(u.full_name, u.user_id)
                       FROM indents i JOIN users u ON u.id=i.created_by
                       WHERE i.department_id=%s AND i.indent_date=%s AND i.indent_type=%s
                       ORDER BY i.id DESC""", (dept, date_q, indent_type))
    else:
        cur.execute("""SELECT i.id, i.indent_type, i.status, COALESCE(u.full_name, u.user_id)
                       FROM indents i JOIN users u ON u.id=i.created_by
                       WHERE i.company_id=%s AND i.indent_date=%s AND i.indent_type=%s
                       ORDER BY i.id DESC""", (user["company_id"], date_q, indent_type))
    rows = [{"id": r[0], "indent_type": r[1], "status": r[2], "created_by_name": r[3]}
            for r in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify({"indents": rows})

@app.route("/api/indents/all")
def api_indents_all():
    user = current_user()
    if not user:
        return jsonify({"items": []}), 401
    date_q = request.args.get("date")
    indent_type = request.args.get("type", "VEG")
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT it.name, it.category, it.unit, SUM(ii.qty) as total_qty
                   FROM indent_items ii
                   JOIN indents i ON i.id = ii.indent_id
                   JOIN items it ON it.id = ii.item_id
                   WHERE i.company_id=%s AND i.indent_date=%s AND i.indent_type=%s
                   GROUP BY it.id, it.name, it.category, it.unit
                   ORDER BY it.category, it.name""", (user["company_id"], date_q, indent_type))
    rows = [{"name": r[0], "category": r[1], "unit": r[2], "total_qty": float(r[3])}
            for r in cur.fetchall()]
    grouped = {}
    for r in rows:
        cat = r["category"] or "Store"
        grouped.setdefault(cat, []).append(r)
    cur.close(); conn.close()
    return jsonify({"grouped": grouped})

# ---------------- DEPARTMENTS ADMIN ----------------

@app.route("/admin/departments")
def admin_departments():
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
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
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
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
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    name = request.form.get("name", "").strip()
    if name:
        conn = get_db(); cur = conn.cursor()
        cur.execute("UPDATE departments SET name=%s WHERE id=%s AND company_id=%s",
                    (name, did, user["company_id"]))
        conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_departments"))

@app.route("/admin/departments/delete/<int:did>", methods=["POST"])
def delete_department(did):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE departments SET is_active=FALSE WHERE id=%s AND company_id=%s",
                (did, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_departments"))

@app.route("/admin/departments/toggle/<int:did>", methods=["POST"])
def toggle_department(did):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE departments SET is_active = NOT is_active WHERE id=%s AND company_id=%s",
                (did, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_departments"))

@app.route("/admin/departments/assign/<int:did>")
def department_assign(did):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s", (did, user["company_id"]))
    drow = cur.fetchone()
    if not drow:
        cur.close(); conn.close()
        return redirect(url_for("admin_departments"))
    dept_name = drow[0]
    cur.execute("""SELECT di.item_id, i.category FROM department_items di
                   JOIN items i ON i.id = di.item_id
                   WHERE di.department_id=%s""", (did,))
    assigned_veg, assigned_store = set(), set()
    for iid, cat in cur.fetchall():
        if cat:
            assigned_veg.add(iid)
        else:
            assigned_store.add(iid)
    cur.close(); conn.close()
    return render_template("department_assign.html", dept_id=did, dept_name=dept_name,
                           assigned_veg=assigned_veg, assigned_store=assigned_store)

@app.route("/api/items/by_type")
def api_items_by_type():
    user = current_user()
    if not user:
        return jsonify({"items": []}), 401
    item_type = request.args.get("type", "VEG")
    conn = get_db(); cur = conn.cursor()
    if item_type == "VEG":
        cur.execute("""SELECT id, name, category, unit FROM items
                       WHERE company_id=%s AND category IS NOT NULL AND is_active=TRUE
                       ORDER BY category, name""", (user["company_id"],))
    else:
        cur.execute("""SELECT id, name, category, unit FROM items
                       WHERE company_id=%s AND category IS NULL AND is_active=TRUE
                       ORDER BY name""", (user["company_id"],))
    items = [{"id": r[0], "name": r[1], "category": r[2], "unit": r[3]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify({"items": items})

@app.route("/admin/departments/assign/<int:did>/save", methods=["POST"])
def save_department_assign(did):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return jsonify({"error": "auth"}), 401
    data = request.get_json()
    item_type = data.get("type", "VEG")
    item_ids = data.get("item_ids", [])
    conn = get_db(); cur = conn.cursor()
    if item_type == "VEG":
        cur.execute("""DELETE FROM department_items WHERE department_id=%s AND item_id IN
                       (SELECT id FROM items WHERE category IS NOT NULL)""", (did,))
    else:
        cur.execute("""DELETE FROM department_items WHERE department_id=%s AND item_id IN
                       (SELECT id FROM items WHERE category IS NULL)""", (did,))
    for iid in item_ids:
        cur.execute("INSERT INTO department_items (department_id, item_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                    (did, iid))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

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
    all_perms = ["user_manage", "dept_manage", "indent_punch", "indent_authorize", "item_manage", "stock_manage", "veg_issue"]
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
    all_perms = ["user_manage", "dept_manage", "indent_punch", "indent_authorize", "item_manage", "stock_manage", "veg_issue"]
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
        # Soft delete (FK safe)
        cur.execute("UPDATE users SET is_active=FALSE WHERE id=%s AND company_id=%s",
                    (uid, user["company_id"]))
        conn.commit()
        flash("User deactivated")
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

# ---------------- ITEMS MASTER ----------------

@app.route("/admin/items")
def admin_items():
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT id, name, category, unit, icon_url, is_active
                   FROM items WHERE company_id=%s ORDER BY category NULLS LAST, name""",
                (user["company_id"],))
    items = [{"id": r[0], "name": r[1], "category": r[2], "unit": r[3],
              "icon_url": r[4], "is_active": r[5]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("admin_items.html", items=items)

@app.route("/admin/items/add", methods=["POST"])
def add_item():
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip() or None
    unit = request.form.get("unit", "KG").strip()
    if name:
        conn = get_db(); cur = conn.cursor()
        try:
            cur.execute("INSERT INTO items (company_id, name, category, unit) VALUES (%s,%s,%s,%s)",
                        (user["company_id"], name, category, unit))
            conn.commit()
        except Exception as e:
            conn.rollback()
            flash(f"Error: {e}")
        finally:
            cur.close(); conn.close()
    return redirect(url_for("admin_items"))

@app.route("/admin/items/edit/<int:iid>", methods=["POST"])
def edit_item(iid):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip() or None
    unit = request.form.get("unit", "KG").strip()
    if name:
        conn = get_db(); cur = conn.cursor()
        cur.execute("UPDATE items SET name=%s, category=%s, unit=%s WHERE id=%s AND company_id=%s",
                    (name, category, unit, iid, user["company_id"]))
        conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_items"))

@app.route("/admin/items/delete/<int:iid>", methods=["POST"])
def delete_item(iid):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE items SET is_active=FALSE WHERE id=%s AND company_id=%s",
                (iid, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_items"))

@app.route("/admin/items/icon/<int:iid>", methods=["POST"])
def admin_item_icon(iid):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    icon_url = request.form.get("icon_url", "").strip()
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE items SET icon_url=%s WHERE id=%s AND company_id=%s",
                (icon_url or None, iid, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return redirect(url_for("admin_items"))

# ---------------- STOCK MANAGEMENT ----------------

@app.route("/store/stock")
def store_stock():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT i.id, i.name, i.unit, COALESCE(s.qty, 0) as qty
                   FROM items i
                   LEFT JOIN stock s ON s.item_id = i.id AND s.company_id = %s
                   WHERE i.company_id = %s AND i.is_active = TRUE AND i.category IS NULL
                   ORDER BY i.name""", (user["company_id"], user["company_id"]))
    items = [{"id": r[0], "name": r[1], "unit": r[2], "qty": float(r[3])} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("store_stock.html", items=items)

@app.route("/store/stock/count", methods=["POST"])
def stock_count():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"error": "auth"}), 401
    data = request.get_json()
    conn = get_db(); cur = conn.cursor()
    for it in data["items"]:
        cur.execute("""INSERT INTO stock (company_id, item_id, qty)
                       VALUES (%s, %s, %s)
                       ON CONFLICT (company_id, item_id)
                       DO UPDATE SET qty = %s, updated_at = NOW()""",
                    (user["company_id"], it["id"], it["qty"], it["qty"]))
        cur.execute("""INSERT INTO stock_ledger (company_id, item_id, ref_type, qty_change, remarks, created_by)
                       VALUES (%s, %s, 'COUNT', %s, 'Physical count', %s)""",
                    (user["company_id"], it["id"], it["qty"], user["id"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

@app.route("/store/issue", methods=["POST"])
def store_issue_manual():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"error": "auth"}), 401
    data = request.get_json()
    conn = get_db(); cur = conn.cursor()
    for it in data["items"]:
        iid, qty = int(it["id"]), float(it["qty"])
        cur.execute("SELECT qty FROM stock WHERE company_id=%s AND item_id=%s",
                    (user["company_id"], iid))
        srow = cur.fetchone()
        current = float(srow[0]) if srow else 0
        new_qty = current - qty
        if new_qty < 0:
            cur.close(); conn.close()
            return jsonify({"ok": False, "error": f"Stock kam hai: {it.get('name','')}"}), 400
        cur.execute("""INSERT INTO stock (company_id, item_id, qty)
                       VALUES (%s,%s,%s)
                       ON CONFLICT (company_id, item_id)
                       DO UPDATE SET qty = %s, updated_at = NOW()""",
                    (user["company_id"], iid, new_qty, new_qty))
        cur.execute("""INSERT INTO stock_ledger (company_id, item_id, ref_type, ref_id, qty_change, remarks, created_by)
                       VALUES (%s,%s,'ISSUE',NULL,%s,'Manual issue',%s)""",
                    (user["company_id"], iid, -qty, user["id"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

@app.route("/store/stock/ledger")
def stock_ledger():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT sl.id, i.name, sl.qty_change, sl.ref_type, sl.remarks,
                          sl.created_at, COALESCE(u.full_name, u.user_id)
                   FROM stock_ledger sl
                   JOIN items i ON i.id = sl.item_id
                   JOIN users u ON u.id = sl.created_by
                   WHERE sl.company_id = %s
                   ORDER BY sl.id DESC LIMIT 100""", (user["company_id"],))
    entries = [{"id": r[0], "item": r[1], "change": float(r[2]), "ref": r[3],
                "remarks": r[4], "date": str(r[5]), "by": r[6]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("stock_ledger.html", entries=entries)

@app.route("/store/grn")
def store_grn():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT g.id, g.grn_date, g.supplier_name, g.invoice_no, u.full_name
                   FROM grn g JOIN users u ON u.id = g.created_by
                   WHERE g.company_id = %s ORDER BY g.id DESC LIMIT 50""", (user["company_id"],))
    grns = [{"id": r[0], "date": str(r[1]), "supplier": r[2], "invoice": r[3], "by": r[4]}
            for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("store_grn.html", grns=grns)

@app.route("/store/grn/new", methods=["GET", "POST"])
def grn_new():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        data = request.get_json()
        cur.execute("""INSERT INTO grn (company_id, grn_date, supplier_name, invoice_no, remarks, created_by)
                       VALUES (%s, CURRENT_DATE, %s, %s, %s, %s) RETURNING id""",
                    (user["company_id"], data.get("supplier"), data.get("invoice"), data.get("remarks"), user["id"]))
        grn_id = cur.fetchone()[0]
        for it in data["items"]:
            cur.execute("INSERT INTO grn_items (grn_id, item_id, qty, rate) VALUES (%s,%s,%s,%s)",
                        (grn_id, it["id"], it["qty"], it.get("rate")))
            cur.execute("""INSERT INTO stock (company_id, item_id, qty)
                           VALUES (%s, %s, %s)
                           ON CONFLICT (company_id, item_id)
                           DO UPDATE SET qty = stock.qty + %s, updated_at = NOW()""",
                        (user["company_id"], it["id"], it["qty"], it["qty"]))
            cur.execute("""INSERT INTO stock_ledger (company_id, item_id, ref_type, ref_id, qty_change, remarks, created_by)
                           VALUES (%s, %s, 'GRN', %s, %s, 'GRN received', %s)""",
                        (user["company_id"], it["id"], grn_id, it["qty"], user["id"]))
        conn.commit(); cur.close(); conn.close()
        return jsonify({"ok": True, "grn_id": grn_id})
    cur.execute("""SELECT id, name, unit FROM items
                   WHERE company_id=%s AND is_active=TRUE AND category IS NULL ORDER BY name""",
                (user["company_id"],))
    items = [{"id": r[0], "name": r[1], "unit": r[2]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("grn_new.html", items=items)

# ---------------- INDENT PUNCH (STORE) ----------------

@app.route("/indent/new", methods=["GET", "POST"])
def indent_new():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    if request.method == "GET":
        indent_type = request.args.get("type", "STORE")
        dept_id = request.args.get("dept")
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s",
                    (dept_id, user["company_id"]))
        drow = cur.fetchone()
        dept_name = drow[0] if drow else "Store"
        cur.execute("""SELECT i.id, i.name, i.icon_url, i.unit FROM items i
                       JOIN department_items di ON di.item_id = i.id
                       WHERE di.department_id=%s AND i.category IS NULL AND i.is_active=TRUE
                       ORDER BY i.name""", (dept_id,))
        items = [{"id": r[0], "name": r[1], "icon_url": r[2], "unit": r[3]}
                 for r in cur.fetchall()]
        if not items and indent_type == "STORE":
            cur.execute("""SELECT id, name, icon_url, unit FROM items
                           WHERE company_id=%s AND category IS NULL AND is_active=TRUE
                           ORDER BY name""", (user["company_id"],))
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

# ---------------- VEG INDENT ----------------

@app.route("/indent/veg")
def indent_veg():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    dept_id = request.args.get("dept")
    if not dept_id:
        # Default: pehla active department
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT id FROM departments WHERE company_id=%s AND is_active=TRUE ORDER BY id LIMIT 1",
                    (user["company_id"],))
        r = cur.fetchone()
        cur.close(); conn.close()
        if not r:
            flash("Koi department nahi hai")
            return redirect(url_for("home"))
        dept_id = r[0]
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

    cur.execute("""SELECT i.id, i.name, i.category, i.unit, i.icon_url
                   FROM items i
                   JOIN department_items di ON di.item_id = i.id
                   WHERE di.department_id=%s AND i.category IS NOT NULL AND i.is_active=TRUE
                   ORDER BY i.category, i.name""", (dept_id,))
    rows = cur.fetchall()
    if not rows:
        cur.execute("""SELECT i.id, i.name, i.category, i.unit, i.icon_url
                       FROM items i
                       WHERE i.company_id=%s AND i.category IS NOT NULL AND i.is_active=TRUE
                       ORDER BY i.category, i.name""", (user["company_id"],))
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

# Alias for veg_home.html broken link
@app.route("/veg/indent")
def veg_indent_alias():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    dept_id = request.args.get("dept")
    if not dept_id:
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT id FROM departments WHERE company_id=%s AND is_active=TRUE ORDER BY id LIMIT 1",
                    (user["company_id"],))
        r = cur.fetchone()
        cur.close(); conn.close()
        if not r:
            flash("Koi department nahi hai")
            return redirect(url_for("home"))
        dept_id = r[0]
    return redirect(url_for("indent_veg", dept=dept_id))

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
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT id FROM indents
                   WHERE id=%s AND company_id=%s AND indent_type='VEG'
                     AND indent_date=CURRENT_DATE AND status IN ('PENDING','AUTHORIZED')""",
                (iid, user["company_id"]))
    if not cur.fetchone():
        cur.close(); conn.close()
        return jsonify({"ok": False, "error": "Indent locked ya mila nahi"}), 403
    data = request.get_json()
    cur.execute("DELETE FROM indent_items WHERE indent_id=%s", (iid,))
    for it in data["items"]:
        cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                    (iid, it["id"], it["qty"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

# ---------------- VEG ISSUE ----------------

@app.route("/veg/issue")
def veg_issue_list():
    user = current_user()
    if not user or user["role"] not in ["admin", "veg"]:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT i.id, i.indent_date, i.status, d.name, COALESCE(u.full_name, u.user_id)
                   FROM indents i
                   JOIN departments d ON d.id = i.department_id
                   JOIN users u ON u.id = i.created_by
                   WHERE i.company_id=%s AND i.indent_type='VEG'
                   ORDER BY i.id DESC LIMIT 50""", (user["company_id"],))
    indents = [{"id": r[0], "date": str(r[1]), "status": r[2], "dept": r[3], "by": r[4]}
               for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("veg_issue.html", indents=indents)

@app.route("/veg/issue/<int:iid>", methods=["GET", "POST"])
def veg_issue_detail(iid):
    user = current_user()
    if not user or user["role"] not in ["admin", "veg"]:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        data = request.get_json()
        for it in data["items"]:
            cur.execute("UPDATE indent_items SET issued_qty=%s WHERE id=%s AND indent_id=%s",
                        (it["issued_qty"], it["id"], iid))
        cur.execute("UPDATE indents SET status='ISSUED' WHERE id=%s", (iid,))
        conn.commit(); cur.close(); conn.close()
        return jsonify({"ok": True})
    cur.execute("""SELECT i.id, i.indent_date, i.status, d.name
                   FROM indents i JOIN departments d ON d.id=i.department_id
                   WHERE i.id=%s AND i.company_id=%s AND i.indent_type='VEG'""",
                (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return redirect(url_for("veg_issue_list"))
    indent = {"id": row[0], "date": str(row[1]), "status": row[2], "dept": row[3]}
    cur.execute("""SELECT ii.id, it.name, ii.qty, ii.issued_qty, it.unit
                   FROM indent_items ii JOIN items it ON it.id=ii.item_id
                   WHERE ii.indent_id=%s ORDER BY ii.id""", (iid,))
    items = [{"id": r[0], "name": r[1], "qty": float(r[2]),
              "issued_qty": float(r[3]) if r[3] is not None else 0,
              "unit": r[4]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("veg_issue_detail.html", indent=indent, items=items)

# ---------------- INDENT VIEW / EDIT / AUTHORIZE / ISSUE ----------------

@app.route("/indent/<int:iid>")
def indent_view(iid):
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT i.id, i.indent_type, i.indent_date, i.status,
                          d.name, COALESCE(u.full_name,u.user_id), i.department_id
                   FROM indents i
                   JOIN departments d ON d.id=i.department_id
                   JOIN users u ON u.id=i.created_by
                   WHERE i.id=%s AND i.company_id=%s""", (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return redirect(url_for("home"))
    indent = {"id": row[0], "indent_type": row[1], "indent_date": str(row[2]),
              "status": row[3], "dept_name": row[4], "created_by_name": row[5],
              "department_id": row[6]}
    cur.execute("""SELECT ii.id, it.name, ii.qty, ii.approved_qty, ii.remarks, it.unit, ii.issued_qty
                   FROM indent_items ii JOIN items it ON it.id=ii.item_id
                   WHERE ii.indent_id=%s ORDER BY ii.id""", (iid,))
    items = [{"id": r[0], "name": r[1], "qty": float(r[2]),
              "approved_qty": float(r[3]) if r[3] is not None else None,
              "remarks": r[4], "unit": r[5],
              "issued_qty": float(r[6]) if r[6] is not None else None} for r in cur.fetchall()]
    cur.close(); conn.close()
    perms = user_perms(user["id"])
    edit_allowed = can_edit_indent(user, indent)
    delete_allowed = user["role"] in ("admin", "store") and indent["status"] in ("PENDING", "AUTHORIZED")
    return render_template("indent_view.html", indent=indent, items=items,
                           role=user["role"], perms=perms,
                           edit_allowed=edit_allowed, delete_allowed=delete_allowed)

@app.route("/indent/<int:iid>/edit", methods=["GET", "POST"])
def indent_edit(iid):
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT id, indent_type, indent_date, status, department_id, company_id
                   FROM indents WHERE id=%s AND company_id=%s""",
                (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return redirect(url_for("home"))
    indent = {"id": row[0], "indent_type": row[1], "indent_date": str(row[2]),
              "status": row[3], "department_id": row[4]}
    if not can_edit_indent(user, indent):
        cur.close(); conn.close()
        flash("Aap ye indent edit nahi kar sakte")
        return redirect(url_for("indent_view", iid=iid))

    if request.method == "POST":
        data = request.get_json()
        # Sirf PENDING/AUTHORIZED indent edit ho sakta hai
        cur.execute("DELETE FROM indent_items WHERE indent_id=%s", (iid,))
        for it in data["items"]:
            cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                        (iid, it["id"], it["qty"]))
        conn.commit(); cur.close(); conn.close()
        return jsonify({"ok": True})

    # GET: current items + available items
    cur.execute("""SELECT ii.item_id, ii.qty FROM indent_items ii WHERE ii.indent_id=%s""", (iid,))
    current_items = {r[0]: float(r[1]) for r in cur.fetchall()}

    if indent["indent_type"] == "VEG":
        cur.execute("""SELECT i.id, i.name, i.category, i.unit, i.icon_url
                       FROM items i
                       JOIN department_items di ON di.item_id = i.id
                       WHERE di.department_id=%s AND i.category IS NOT NULL AND i.is_active=TRUE
                       ORDER BY i.category, i.name""", (indent["department_id"],))
    else:
        cur.execute("""SELECT i.id, i.name, i.category, i.unit, i.icon_url
                       FROM items i
                       JOIN department_items di ON di.item_id = i.id
                       WHERE di.department_id=%s AND i.category IS NULL AND i.is_active=TRUE
                       ORDER BY i.name""", (indent["department_id"],))
    rows = cur.fetchall()
    if not rows:
        # Fallback: saare items of that type
        if indent["indent_type"] == "VEG":
            cur.execute("""SELECT id, name, category, unit, icon_url FROM items
                           WHERE company_id=%s AND category IS NOT NULL AND is_active=TRUE
                           ORDER BY category, name""", (user["company_id"],))
        else:
            cur.execute("""SELECT id, name, category, unit, icon_url FROM items
                           WHERE company_id=%s AND category IS NULL AND is_active=TRUE
                           ORDER BY name""", (user["company_id"],))
        rows = cur.fetchall()

    grouped = {}
    categories = []
    for r in rows:
        cat = r[2] or "Items"
        if cat not in grouped:
            grouped[cat] = []
            categories.append(cat)
        grouped[cat].append({"id": r[0], "name": r[1], "category": r[2],
                             "unit": r[3], "icon_url": r[4],
                             "qty": current_items.get(r[0], 0)})
    cur.close(); conn.close()
    return render_template("indent_edit.html", indent=indent,
                           grouped=grouped, categories=categories,
                           today=date.today().isoformat())

@app.route("/indent/<int:iid>/delete", methods=["POST"])
def indent_delete(iid):
    """Store/Admin permanent delete — sirf PENDING/AUTHORIZED."""
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    if user["role"] not in ("admin", "store"):
        return jsonify({"ok": False, "error": "Sirf Store/Admin delete kar sakte hain"}), 403
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT status FROM indents WHERE id=%s AND company_id=%s",
                (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return jsonify({"ok": False, "error": "Indent mila nahi"}), 404
    if row[0] not in ("PENDING", "AUTHORIZED"):
        cur.close(); conn.close()
        return jsonify({"ok": False, "error": f"{row[0]} indent delete nahi ho sakta"}), 400
    # Permanent delete (cascade indent_items)
    cur.execute("DELETE FROM indents WHERE id=%s AND company_id=%s", (iid, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

@app.route("/indent/<int:iid>/authorize", methods=["POST"])
def indent_authorize(iid):
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    data = request.get_json()
    conn = get_db(); cur = conn.cursor()
    # Status validation
    cur.execute("SELECT status FROM indents WHERE id=%s AND company_id=%s", (iid, user["company_id"]))
    row = cur.fetchone()
    if not row or row[0] not in ("PENDING",):
        cur.close(); conn.close()
        return jsonify({"ok": False, "error": "Ye indent authorize nahi ho sakta"}), 400
    for it in data["items"]:
        cur.execute("UPDATE indent_items SET approved_qty=%s WHERE id=%s AND indent_id=%s",
                    (it["approved_qty"], it["id"], iid))
    cur.execute("""UPDATE indents SET status=%s, authorized_by=%s, authorized_at=NOW()
                   WHERE id=%s AND company_id=%s""",
                (data["next_status"], user["id"], iid, user["company_id"]))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

@app.route("/indent/<int:iid>/issue", methods=["POST"])
def indent_issue(iid):
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"error": "auth"}), 401
    data = request.get_json()
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT status FROM indents WHERE id=%s AND company_id=%s", (iid, user["company_id"]))
    row = cur.fetchone()
    if not row or row[0] not in ["AUTHORIZED", "PENDING"]:
        cur.close(); conn.close()
        return jsonify({"ok": False, "error": "Indent authorize nahi hai"}), 400
    for it in data["items"]:
        qty = float(it["qty"])
        cur.execute("SELECT qty FROM stock WHERE company_id=%s AND item_id=%s",
                    (user["company_id"], it["item_id"]))
        srow = cur.fetchone()
        current = float(srow[0]) if srow else 0
        new_qty = current - qty
        if new_qty < 0:
            cur.close(); conn.close()
            return jsonify({"ok": False, "error": f"Stock kam hai: {it.get('name','')}"}), 400
        cur.execute("""INSERT INTO stock (company_id, item_id, qty)
                       VALUES (%s, %s, %s)
                       ON CONFLICT (company_id, item_id)
                       DO UPDATE SET qty = %s, updated_at = NOW()""",
                    (user["company_id"], it["item_id"], new_qty, new_qty))
        cur.execute("""INSERT INTO stock_ledger (company_id, item_id, ref_type, ref_id, qty_change, remarks, created_by)
                       VALUES (%s, %s, 'ISSUE', %s, %s, %s, %s)""",
                    (user["company_id"], it["item_id"], iid, -qty, f"Indent #{iid} issued", user["id"]))
        cur.execute("UPDATE indent_items SET issued_qty=%s WHERE id=%s", (qty, it["id"]))
    cur.execute("UPDATE indents SET status='ISSUED' WHERE id=%s", (iid,))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True})

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
