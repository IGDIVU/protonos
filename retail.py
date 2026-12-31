"""Retail / billing / inventory expansion for PortionOS (additive module).

Existing login, roles, indent and GRN flows stay untouched.  Everything here
is new: masters, purchase/expiry returns, stock adjustment/wastage/opening,
reorder, barcode labels, billing/POS, reports with CSV export, audit log,
recently-viewed + favourites.
"""
import csv
import io
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import (Blueprint, Response, flash, jsonify, redirect,
                   render_template, request, session, url_for)

from db import get_db, next_master_code, resolve_master_code
from ui_helpers import friendly_error

bp = Blueprint("retail", __name__)

GST_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")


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
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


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
        # Permission check fail ho to access band (fail-safe), 500 nahi
        return []


def require(roles=("admin", "store"), perm=None):
    user = current_user()
    if not user:
        return None
    if user["role"] in roles:
        return user
    if perm and perm in user_perms(user["id"]):
        return user
    return None


# Boss ka ek naam: Sale / Issue / Indent / Transfer = ek hi cheez.
TRANSFER_LABEL = "Stock Transfer (Issue)"
# Department aur Customer ek hi master hai.
DEPT_LABEL = "Department (Customer)"


def require_admin(perm=None):
    """Sirf admin/owner. Store/kitchen/veg ko route par bhi rok —
    link se bhi gehri setting nahi khulegi. Explicit permission di ho
    (user_permissions) to wo user bhi chalega."""
    return require(roles=("admin",), perm=perm)


def forbidden():
    """Friendly 403 — chhupana hi nahi, route par rok."""
    flash("Ye option sirf Admin/Owner ke liye hai. "
          "Roz ka kaam dashboard se karo, setting admin se karwao.")
    return redirect(url_for("home"))


def audit(cur, user, action, entity, entity_id=None, details=""):
    cur.execute("""INSERT INTO audit_log (company_id,user_id,action,entity,entity_id,details)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (user["company_id"], user["id"], action, entity, entity_id, details[:500]))


def track_recent(label, url):
    recent = session.get("recent_menus", [])
    recent = [r for r in recent if r.get("url") != url]
    recent.insert(0, {"label": label, "url": url})
    session["recent_menus"] = recent[:8]


def move_stock(cur, user, item_id, qty_change, ref_type, ref_id, remarks):
    """Apply a stock movement + ledger entry. Returns (new_balance, warning)."""
    cur.execute("""INSERT INTO stock (company_id,item_id,qty) VALUES (%s,%s,0)
                   ON CONFLICT (company_id,item_id) DO NOTHING""",
                (user["company_id"], item_id))
    cur.execute("SELECT qty FROM stock WHERE company_id=%s AND item_id=%s FOR UPDATE",
                (user["company_id"], item_id))
    current = Decimal(str(cur.fetchone()[0] or 0))
    new_qty = current + qty_change
    warning = None
    if new_qty < 0:
        cur.execute("SELECT name FROM items WHERE id=%s AND company_id=%s",
                    (item_id, user["company_id"]))
        row = cur.fetchone()
        item_name = row[0] if row else f"Item {item_id}"
        warning = (f"⚠️ Stock kam hai: {item_name} ka stock {new_qty} ho gaya hai "
                   f"(negative). GRN/Opening stock check kar lo.")
    cur.execute("UPDATE stock SET qty=%s, updated_at=NOW() WHERE company_id=%s AND item_id=%s",
                (new_qty, user["company_id"], item_id))
    cur.execute("""INSERT INTO stock_ledger
                   (company_id,item_id,ref_type,ref_id,qty_change,balance_after,remarks,created_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (user["company_id"], item_id, ref_type, ref_id, qty_change,
                 new_qty, remarks, user["id"]))
    return new_qty, warning

def validate_company_refs(cur, user, item_ids=(), supplier_id=None, customer_id=None):
    """Cross-company data leak rokne ke liye har reference company se match karo."""
    ids = sorted({int(i) for i in item_ids})
    if ids:
        cur.execute("""SELECT id FROM items WHERE company_id=%s AND is_active=TRUE
                       AND id=ANY(%s)""", (user["company_id"], ids))
        if {r[0] for r in cur.fetchall()} != set(ids):
            raise ValueError("Item is company ka nahi hai")
    if supplier_id:
        cur.execute("SELECT 1 FROM suppliers WHERE id=%s AND company_id=%s",
                    (supplier_id, user["company_id"]))
        if not cur.fetchone():
            raise ValueError("Supplier is company ka nahi hai")
    if customer_id:
        # Customer = Department ek hi master (purane customer_id wale
        # records migration mein department se map ho chuke hain).
        cur.execute("SELECT 1 FROM departments WHERE id=%s AND company_id=%s",
                    (customer_id, user["company_id"]))
        if not cur.fetchone():
            raise ValueError("Department (Customer) is company ka nahi hai")


def calculate_bill_totals(items):
    """Pure billing maths: qty/rate/discount%/GST% per line, round-off to rupee."""
    normalized, gross_total, discount_total, gst_total = [], Decimal("0"), Decimal("0"), Decimal("0")
    for item in items:
        qty = dec(item.get("qty"), "quantity")
        rate = dec(item.get("rate"), "rate")
        disc_pct = dec(item.get("discount_percent"), "discount")
        tax_pct = dec(item.get("tax_percent"), "GST")
        if qty <= 0 or rate < 0:
            raise ValueError("Quantity must be positive; rate cannot be negative")
        if not (0 <= disc_pct <= 100 and 0 <= tax_pct <= 100):
            raise ValueError("Discount and GST must be between 0 and 100%")
        gross = money(qty * rate)
        discount = money(gross * disc_pct / Decimal("100"))
        taxable = gross - discount
        tax = money(taxable * tax_pct / Decimal("100"))
        line_total = taxable + tax
        gross_total += gross; discount_total += discount; gst_total += tax
        normalized.append({**item, "qty": qty, "rate": rate,
                           "discount_percent": disc_pct, "tax_percent": tax_pct,
                           "gross": gross, "discount_amount": discount,
                           "tax_amount": tax, "line_total": line_total})
    subtotal = gross_total - discount_total + gst_total
    rounded = subtotal.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return {"items": normalized, "gross_amount": money(gross_total),
            "discount_amount": money(discount_total), "gst_amount": money(gst_total),
            "round_off": money(rounded - subtotal), "total_amount": money(rounded)}


def landed_cost(rate, qty, free_qty, freight_share=0):
    qty, free_qty, rate = dec(qty, "qty"), dec(free_qty, "free qty"), dec(rate, "rate")
    total_qty = qty + free_qty
    if total_qty <= 0:
        return Decimal("0")
    return money((qty * rate + dec(freight_share, "freight")) / total_qty)


def margin_percent(selling, cost):
    selling, cost = dec(selling, "selling"), dec(cost, "cost")
    if selling <= 0:
        return Decimal("0")
    return money((selling - cost) / selling * Decimal("100"))


def parse_lines(form):
    ids = form.getlist("item_id"); qtys = form.getlist("qty")
    rates = form.getlist("rate"); discs = form.getlist("discount_percent")
    taxes = form.getlist("tax_percent")
    def _list(name):
        try:
            return form.getlist(name) or []
        except Exception:
            return []
    salesmen = _list("salesman_id")
    mrps = _list("mrp")
    codes = _list("item_code")
    lines = []
    for i, item_id in enumerate(ids):
        if not str(item_id).strip():
            continue
        lines.append({"item_id": int(item_id),
                      "qty": qtys[i] if i < len(qtys) else "0",
                      "rate": rates[i] if i < len(rates) else "0",
                      "discount_percent": discs[i] if i < len(discs) else "0",
                      "tax_percent": taxes[i] if i < len(taxes) else "0",
                      "salesman_id": salesmen[i] if i < len(salesmen) else "",
                      "mrp": mrps[i] if i < len(mrps) else "0",
                      "item_code": codes[i] if i < len(codes) else ""})
    return lines


def store_items(cur, company_id):
    cur.execute("""SELECT i.id,i.name,i.unit,i.category,COALESCE(i.selling_price,0),
                          COALESCE(i.purchase_price,0),COALESCE(i.gst_percent,0),
                          COALESCE(s.qty,0),COALESCE(i.reorder_min,0),i.barcode
                   FROM items i LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
                   WHERE i.company_id=%s AND i.is_active=TRUE ORDER BY i.category NULLS LAST,i.name""",
                (company_id, company_id))
    return [{"id": r[0], "name": r[1], "unit": r[2], "category": r[3] or "Other",
             "selling_price": float(r[4]), "purchase_price": float(r[5]),
             "gst_percent": float(r[6]), "stock": float(r[7]),
             "reorder_min": float(r[8]), "barcode": r[9]} for r in cur.fetchall()]


@bp.route("/api/items/search")
def api_items_search():
    """Har screen ka shared item search — type karte hi stock ke saath results.

    Pehle har screen saare items load karke <select> mein bharti thi aur
    search sirf options hide karta tha (mobile par kaam hi nahi karta tha).
    Ab sirf match hue 20 items aate hain, page halka rehta hai.
    """
    user = require(perm="billing")
    if not user:
        return jsonify({"items": []}), 401
    q = (request.args.get("q") or "").strip()
    cat = (request.args.get("cat") or "").strip()
    if not q and not cat:
        return jsonify({"items": []})
    like = f"%{q}%"
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT i.id,i.name,i.unit,i.category,
                          COALESCE(i.selling_price,0),COALESCE(i.purchase_price,0),
                          COALESCE(i.gst_percent,0),COALESCE(s.qty,0),
                          i.barcode,COALESCE(i.code,''),COALESCE(i.mrp,0),COALESCE(i.hsn_code,'')
                   FROM items i
                   LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
                   WHERE i.company_id=%s AND i.is_active=TRUE
                     AND (%s='' OR i.name ILIKE %s OR COALESCE(i.code,'') ILIKE %s
                          OR COALESCE(i.barcode,'') ILIKE %s
                          OR COALESCE(i.category,'') ILIKE %s
                          OR COALESCE(i.alias_name,'') ILIKE %s)
                     AND (%s='' OR COALESCE(i.category,'')=%s)
                   ORDER BY (i.name ILIKE %s) DESC, i.name
                   LIMIT 20""",
                (user["company_id"], user["company_id"], q,
                 like, like, like, like, like, cat, cat, q + "%"))
    items = [{"id": r[0], "name": r[1], "unit": r[2] or "",
              "category": r[3] or "Other", "selling_price": float(r[4]),
              "purchase_price": float(r[5]), "gst_percent": float(r[6]),
              "stock": float(r[7]), "barcode": r[8] or "", "code": r[9],
              "mrp": float(r[10]), "hsn": r[11]}
             for r in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify({"items": items})


# ---------------- Masters (generic CRUD) ----------------
# Purana simple master page — code har master mein auto 1,2,3 series se
# bhara aata hai (khali bheja to server bhi auto deta hai).
# Customer alag master nahi hai: Department (Customer) ek hi hai.
MASTERS = {
    "categories": ("item_categories", "Category Master",
                   [("code", "Code", "text", False),
                    ("name", "Name", "text", True)]),
    "gst": ("gst_masters", "GST / HSN Master",
            [("hsn_code", "HSN Code", "text", False),
             ("description", "Description", "text", False),
             ("gst_percent", "GST %", "number", False)]),
    "manufacturers": ("manufacturers", "Manufacturer Master",
                      [("code", "Code", "text", False),
                       ("name", "Name", "text", True),
                       ("phone", "Phone", "text", False)]),
    "areas": ("areas", "Area Master",
              [("code", "Code", "text", False),
               ("name", "Area", "text", True), ("city", "City", "text", False)]),
    "tenders": ("tender_modes", "Tender / Payment Modes",
                [("code", "Code", "text", False),
                 ("name", "Mode", "text", True)]),
}
# Gehri setting wale masters sirf admin/owner ke (store ko route par rok).
ADMIN_ONLY_MASTERS = set(MASTERS)


@bp.route("/masters")
def masters_home():
    # Masters ki gehri setting admin/owner ki hai; store ko roz ke
    # item/department/supplier masters dashboard cards se milte hain.
    user = require_admin(perm="master_manage")
    if not user:
        return forbidden() if current_user() else redirect(url_for("home"))
    track_recent("Masters", "/masters")
    return render_template("retail_masters.html",
                           masters=[(k, v[1]) for k, v in MASTERS.items()])


@bp.route("/masters/<kind>", methods=["GET", "POST"])
def master_list(kind):
    if kind == "customers":
        # Customer = Department: purana link ek hi master par jayega.
        return redirect("/masters-pro/departments")
    if kind not in MASTERS:
        return "Unknown master", 404
    user = require_admin(perm="master_manage")
    if not user:
        return forbidden() if current_user() else redirect(url_for("home"))
    table, title, fields = MASTERS[kind]
    track_recent(title, f"/masters/{kind}")
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        values, cols = [], []
        try:
            for name, label, ftype, required in fields:
                raw = request.form.get(name, "").strip()
                if required and not raw:
                    raise ValueError(f"{label} is required")
                if name == "gst_no" and raw and not GST_RE.match(raw.upper()):
                    raise ValueError("GST number format galat hai (15 character)")
                if name == "phone" and raw and not re.fullmatch(r"[0-9+\- ]{10,15}", raw):
                    raise ValueError("Phone number sahi daalo")
                cols.append(name)
                values.append(dec(raw, label) if ftype == "number" and raw else (raw or None))
            # Code khali = auto agla number; duplicate = friendly error
            for idx, (name, _label, _ft, _req) in enumerate(fields):
                if name in ("code", "hsn_code"):
                    values[idx] = resolve_master_code(
                        cur, table, user["company_id"], values[idx],
                        column=name)
            cur.execute(f"""INSERT INTO {table} (company_id,{','.join(cols)})
                            VALUES (%s,{','.join(['%s'] * len(cols))}) RETURNING id""",
                        [user["company_id"]] + values)
            new_id = cur.fetchone()[0]
            audit(cur, user, "CREATE", table, new_id, title)
            conn.commit(); flash(f"{title}: record added")
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("retail.master_list", kind=kind))
    cols = ["id"] + [f[0] for f in fields]
    cur.execute(f"SELECT {','.join(cols)} FROM {table} WHERE company_id=%s AND is_active=TRUE ORDER BY id DESC",
                (user["company_id"],))
    rows = [dict(zip(cols, [str(v) if v is not None else "" for v in r])) for r in cur.fetchall()]
    code_col = next((f[0] for f in fields if f[0] in ("code", "hsn_code")), None)
    next_code = (next_master_code(cur, table, user["company_id"], code_col)
                 if code_col else "")
    cur.close(); conn.close()
    return render_template("retail_master_list.html", title=title, kind=kind,
                           fields=fields, rows=rows, next_code=next_code)


@bp.route("/masters/<kind>/<int:rid>/delete", methods=["POST"])
def master_delete(kind, rid):
    if kind == "customers":
        return redirect("/masters-pro/departments")
    if kind not in MASTERS:
        return "Unknown master", 404
    user = require_admin(perm="master_manage")
    if not user:
        return forbidden() if current_user() else redirect(url_for("home"))
    table = MASTERS[kind][0]
    conn = get_db(); cur = conn.cursor()
    cur.execute(f"UPDATE {table} SET is_active=FALSE WHERE id=%s AND company_id=%s",
                (rid, user["company_id"]))
    audit(cur, user, "DELETE", table, rid)
    conn.commit(); cur.close(); conn.close()
    flash("Record removed")
    return redirect(url_for("retail.master_list", kind=kind))


# ---------------- Item / supplier extra fields ----------------
@bp.route("/masters/items")
def item_master_extra():
    """Purana price/GST wala item page band — naya 9-tab Item Master hi khule."""
    user = require(perm="item_manage")
    if not user:
        return redirect(url_for("home"))
    return redirect("/masters-pro/items")


@bp.route("/masters/items/<int:iid>", methods=["POST"])
def item_master_save(iid):
    user = require(perm="item_manage")
    if not user:
        return redirect(url_for("home"))
    try:
        vals = {k: dec(request.form.get(k), k) for k in
                ("gst_percent", "mrp", "selling_price", "purchase_price",
                 "reorder_min", "reorder_max")}
        if any(v < 0 for v in vals.values()):
            raise ValueError("Price/qty negative nahi ho sakta")
        if vals["gst_percent"] > 100:
            raise ValueError("GST % 0-100 ke beech rakho")
    except ValueError as exc:
        flash(friendly_error(exc)); return redirect("/masters-pro/items")
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT selling_price FROM items WHERE id=%s AND company_id=%s",
                (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close(); flash("Item not found")
        return redirect("/masters-pro/items")
    old_price = row[0]
    cur.execute("""UPDATE items SET hsn_code=%s,gst_percent=%s,mrp=%s,selling_price=%s,
                   purchase_price=%s,reorder_min=%s,reorder_max=%s,barcode=%s,
                   batch_required=%s,expiry_required=%s WHERE id=%s AND company_id=%s""",
                (request.form.get("hsn_code", "").strip() or None, vals["gst_percent"],
                 vals["mrp"], vals["selling_price"], vals["purchase_price"],
                 vals["reorder_min"], vals["reorder_max"],
                 request.form.get("barcode", "").strip() or None,
                 bool(request.form.get("batch_required")),
                 bool(request.form.get("expiry_required")), iid, user["company_id"]))
    if old_price is not None and Decimal(str(old_price)) != vals["selling_price"]:
        cur.execute("""INSERT INTO price_history (company_id,item_id,old_price,new_price,changed_by)
                       VALUES (%s,%s,%s,%s,%s)""",
                    (user["company_id"], iid, old_price, vals["selling_price"], user["id"]))
    audit(cur, user, "UPDATE", "items", iid, "price/gst/barcode fields")
    conn.commit(); cur.close(); conn.close()
    flash("Item updated")
    return redirect("/masters-pro/items")


@bp.route("/masters/suppliers/<int:sid>", methods=["GET", "POST"])
def supplier_extra(sid):
    user = require()
    if not user:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            credit_days = int(request.form.get("credit_days") or 0)
            if credit_days < 0:
                raise ValueError("Credit days negative nahi")
        except ValueError as exc:
            flash(friendly_error(exc)); cur.close(); conn.close()
            return redirect(url_for("retail.supplier_extra", sid=sid))
        cur.execute("""UPDATE suppliers SET pan_no=%s,credit_days=%s,city=%s,pincode=%s
                       WHERE id=%s AND company_id=%s""",
                    (request.form.get("pan_no", "").strip().upper() or None, credit_days,
                     request.form.get("city", "").strip() or None,
                     request.form.get("pincode", "").strip() or None, sid, user["company_id"]))
        audit(cur, user, "UPDATE", "suppliers", sid, "pan/credit/city")
        conn.commit(); flash("Supplier updated")
        cur.close(); conn.close()
        return redirect(url_for("store_suppliers"))
    cur.execute("""SELECT id,name,pan_no,credit_days,city,pincode FROM suppliers
                   WHERE id=%s AND company_id=%s""", (sid, user["company_id"]))
    row = cur.fetchone(); cur.close(); conn.close()
    if not row:
        return "Supplier not found", 404
    return render_template("retail_supplier_extra.html",
                           supplier=dict(zip(["id", "name", "pan_no", "credit_days", "city", "pincode"], row)))


# ---------------- Purchase / expiry returns + price history ----------------
@bp.route("/store/purchase-return", methods=["GET", "POST"])
def purchase_return():
    user = require()
    if not user:
        return redirect(url_for("home"))
    track_recent("Purchase / Expiry Return", "/store/purchase-return")
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            lines = parse_lines(request.form)
            if not lines:
                raise ValueError("Kam se kam ek item daalo")
            totals = calculate_bill_totals(lines)
            return_type = request.form.get("return_type", "PURCHASE").upper()
            if return_type not in ("PURCHASE", "EXPIRY"):
                raise ValueError("Invalid return type")
            supplier_id = request.form.get("supplier_id") or None
            validate_company_refs(cur, user, [l["item_id"] for l in lines],
                                  supplier_id=int(supplier_id) if supplier_id else None)
            cur.execute("""INSERT INTO purchase_returns
                           (company_id,return_type,supplier_id,reason,total_amount,gst_amount,created_by)
                           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (user["company_id"], return_type, supplier_id,
                         request.form.get("reason", "").strip() or None,
                         totals["total_amount"], totals["gst_amount"], user["id"]))
            rid = cur.fetchone()[0]
            warnings = []
            for line in totals["items"]:
                cur.execute("""INSERT INTO purchase_return_items
                               (return_id,item_id,qty,rate,tax_percent,line_total,batch_no,expiry_date)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                            (rid, line["item_id"], line["qty"], line["rate"],
                             line["tax_percent"], line["line_total"],
                             request.form.get("batch_no", "").strip() or None,
                             request.form.get("expiry_date") or None))
                _, warn = move_stock(cur, user, line["item_id"], -line["qty"],
                                     "PUR_RETURN" if return_type == "PURCHASE" else "EXPIRY_RETURN",
                                     rid, f"{return_type} return #{rid}")
                if warn:
                    warnings.append(warn)
            audit(cur, user, "CREATE", "purchase_returns", rid, return_type)
            conn.commit()
            flash(f"Return #{rid} saved. " + (" ".join(warnings)))
        except (ValueError, TypeError) as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("retail.purchase_return"))
    cur.execute("SELECT id,name FROM suppliers WHERE company_id=%s AND is_active=TRUE ORDER BY name",
                (user["company_id"],))
    suppliers = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
    cur.execute("""SELECT pr.id,pr.return_date,pr.return_type,COALESCE(s.name,'-'),pr.total_amount
                   FROM purchase_returns pr LEFT JOIN suppliers s ON s.id=pr.supplier_id
                   WHERE pr.company_id=%s ORDER BY pr.id DESC LIMIT 30""", (user["company_id"],))
    returns = [{"id": r[0], "date": str(r[1]), "type": r[2], "supplier": r[3],
                "amount": float(r[4] or 0)} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("retail_purchase_return.html",
                           suppliers=suppliers, returns=returns)


@bp.route("/store/price-history")
def price_history():
    user = require()
    if not user:
        return redirect(url_for("home"))
    track_recent("Price History", "/store/price-history")
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT i.name, COALESCE(s.name,g.supplier_name,'-'), g.grn_date, gi.rate,
                          gi.free_qty, gi.qty, COALESCE(i.selling_price,0)
                   FROM grn_items gi JOIN grn g ON g.id=gi.grn_id JOIN items i ON i.id=gi.item_id
                   LEFT JOIN suppliers s ON s.id=g.supplier_id
                   WHERE g.company_id=%s ORDER BY g.grn_date DESC, g.id DESC LIMIT 200""",
                (user["company_id"],))
    rows = []
    for r in cur.fetchall():
        cost = landed_cost(r[3] or 0, r[5], r[4] or 0)
        rows.append({"item": r[0], "supplier": r[1], "date": str(r[2]),
                     "rate": float(r[3] or 0), "landed": float(cost),
                     "selling": float(r[6]), "margin": float(margin_percent(r[6], cost))})
    cur.close(); conn.close()
    return render_template("retail_price_history.html", rows=rows)


# ---------------- Inventory tools ----------------
ADJ_TYPES = {"ADJUSTMENT": "Stock Adjustment", "WASTAGE": "Wastage Entry",
             "OPENING": "Opening Stock"}


@bp.route("/store/stock-adjustment", methods=["GET", "POST"])
def stock_adjustment():
    user = require()
    if not user:
        return redirect(url_for("home"))
    track_recent("Stock Adjustment / Wastage", "/store/stock-adjustment")
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            adj_type = request.form.get("adj_type", "ADJUSTMENT").upper()
            if adj_type not in ADJ_TYPES:
                raise ValueError("Invalid type")
            item_id = int(request.form["item_id"])
            qty = dec(request.form.get("qty"), "qty")
            if qty == 0:
                raise ValueError("Qty zero nahi ho sakti")
            if adj_type == "WASTAGE":
                qty = -abs(qty)
            if adj_type == "OPENING":
                qty = abs(qty)
            validate_company_refs(cur, user, [item_id])
            cur.execute("""INSERT INTO stock_adjustments (company_id,adj_type,reason,created_by)
                           VALUES (%s,%s,%s,%s) RETURNING id""",
                        (user["company_id"], adj_type,
                         request.form.get("reason", "").strip() or None, user["id"]))
            aid = cur.fetchone()[0]
            cur.execute("""INSERT INTO stock_adjustment_items
                           (adjustment_id,item_id,qty_change,rate,batch_no,expiry_date)
                           VALUES (%s,%s,%s,%s,%s,%s)""",
                        (aid, item_id, qty, dec(request.form.get("rate"), "rate"),
                         request.form.get("batch_no", "").strip() or None,
                         request.form.get("expiry_date") or None))
            if request.form.get("expiry_date") or request.form.get("batch_no"):
                cur.execute("""INSERT INTO stock_batches
                               (company_id,item_id,batch_no,expiry_date,qty,rate)
                               VALUES (%s,%s,%s,%s,%s,%s)""",
                            (user["company_id"], item_id,
                             request.form.get("batch_no", "").strip() or None,
                             request.form.get("expiry_date") or None, qty,
                             dec(request.form.get("rate"), "rate")))
            _, warn = move_stock(cur, user, item_id, qty, adj_type, aid,
                                 f"{ADJ_TYPES[adj_type]} #{aid}")
            audit(cur, user, "CREATE", "stock_adjustments", aid, adj_type)
            conn.commit()
            flash(f"{ADJ_TYPES[adj_type]} saved. " + (warn or ""))
        except (ValueError, TypeError, KeyError) as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("retail.stock_adjustment"))
    cur.execute("""SELECT sa.id,sa.adj_date,sa.adj_type,i.name,sai.qty_change,sa.reason
                   FROM stock_adjustments sa JOIN stock_adjustment_items sai ON sai.adjustment_id=sa.id
                   JOIN items i ON i.id=sai.item_id WHERE sa.company_id=%s
                   ORDER BY sa.id DESC LIMIT 30""", (user["company_id"],))
    rows = [{"id": r[0], "date": str(r[1]), "type": r[2], "item": r[3],
             "qty": float(r[4]), "reason": r[5] or ""} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("retail_stock_adjustment.html", rows=rows,
                           adj_types=ADJ_TYPES)


@bp.route("/store/reorder")
def reorder_list():
    user = require()
    if not user:
        return redirect(url_for("home"))
    track_recent("Reorder List", "/store/reorder")
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT i.name,i.unit,COALESCE(s.qty,0),COALESCE(i.reorder_min,0),
                          COALESCE(i.reorder_max,0),COALESCE(i.purchase_price,0)
                   FROM items i LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
                   WHERE i.company_id=%s AND i.is_active=TRUE
                     AND COALESCE(i.reorder_min,0)>0 AND COALESCE(s.qty,0)<=i.reorder_min
                   ORDER BY i.name""", (user["company_id"], user["company_id"]))
    rows = [{"item": r[0], "unit": r[1], "stock": float(r[2]), "min": float(r[3]),
             "max": float(r[4]), "suggested": float(max(Decimal(str(r[4] or 0)) - Decimal(str(r[2] or 0)), 0)),
             "rate": float(r[5])} for r in cur.fetchall()]
    cur.execute("""SELECT i.name,COALESCE(s.qty,0) FROM items i
                   JOIN stock s ON s.item_id=i.id AND s.company_id=%s
                   WHERE i.company_id=%s AND s.qty<0 ORDER BY s.qty""",
                (user["company_id"], user["company_id"]))
    negative = [{"item": r[0], "stock": float(r[1])} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("retail_reorder.html", rows=rows, negative=negative)


@bp.route("/store/barcode")
def barcode_labels():
    user = require()
    if not user:
        return redirect(url_for("home"))
    track_recent("Barcode Labels", "/store/barcode")
    conn = get_db(); cur = conn.cursor()
    items = store_items(cur, user["company_id"])
    cur.close(); conn.close()
    for it in items:
        it["code"] = it["barcode"] or f"ITEM{it['id']:06d}"
        it["bars"] = [(ord(ch) % 3) + 1 for ch in it["code"]]
    return render_template("retail_barcode.html", items=items)


# ---------------- Billing / POS ----------------
@bp.route("/billing")
def billing_home():
    user = require(perm="billing")
    if not user:
        return redirect(url_for("home"))
    track_recent("Billing / POS", "/billing")
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT id,bill_no,bill_type,bill_date,COALESCE(customer_name,'Walk-in'),
                          status,total_amount,tender_mode FROM sales_bills
                   WHERE company_id=%s ORDER BY id DESC LIMIT 50""", (user["company_id"],))
    bills = [{"id": r[0], "no": r[1] or f"#{r[0]}", "type": r[2], "date": str(r[3]),
              "customer": r[4], "status": r[5], "total": float(r[6] or 0),
              "tender": r[7]} for r in cur.fetchall()]
    cur.execute("""SELECT COALESCE(SUM(total_amount),0),COUNT(*) FROM sales_bills
                   WHERE company_id=%s AND bill_date=CURRENT_DATE AND status='FINAL'
                     AND bill_type IN ('SALE','TRANSFER')""",
                (user["company_id"],))
    today_total, today_count = cur.fetchone()
    cur.close(); conn.close()
    return render_template("retail_billing.html", bills=bills,
                           today_total=float(today_total or 0), today_count=today_count)


@bp.route("/billing/new", methods=["GET", "POST"])
def billing_new():
    user = require(perm="billing")
    if not user:
        return redirect(url_for("home"))
    track_recent("New Bill", "/billing/new")
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            lines = parse_lines(request.form)
            if not lines:
                raise ValueError("Kam se kam ek item daalo")
            totals = calculate_bill_totals(lines)
            bill_type = request.form.get("bill_type", "SALE").upper()
            if bill_type not in ("SALE", "QUOTATION", "RETURN"):
                raise ValueError("Invalid bill type")
            status = "HOLD" if request.form.get("action") == "hold" else "FINAL"
            if bill_type == "QUOTATION":
                status = "QUOTATION"
            tender_mode = request.form.get("tender_mode", "CASH").upper()
            tender_amount = dec(request.form.get("tender_amount"), "tender",
                                str(totals["total_amount"]))
            change = money(tender_amount - totals["total_amount"]) if status == "FINAL" else Decimal("0")
            # Customer = Department ek hi list se chuna jata hai.
            customer_id = (request.form.get("department_id")
                           or request.form.get("customer_id") or None)
            validate_company_refs(cur, user, [l["item_id"] for l in lines],
                                  customer_id=int(customer_id) if customer_id else None)
            dept_name = None
            if customer_id:
                cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s",
                            (int(customer_id), user["company_id"]))
                dept_name = (cur.fetchone() or [None])[0]
            if status == "FINAL" and bill_type == "SALE" and not request.form.get("confirm_overstock"):
                _items = store_items(cur, user["company_id"])
                shortages = stock_shortages(
                    lines, {i["id"]: i["stock"] for i in _items},
                    {i["id"]: i["name"] for i in _items})
                if shortages:
                    detail = "; ".join(
                        f"{x['name']}: stock {x['stock']}, sale qty {x['qty']}"
                        for x in shortages)
                    raise ValueError(
                        "Stock se zyada sale ho rahi hai — " + detail +
                        ". Phir bhi sale karni hai to confirm tick karo.")
            cur.execute("""INSERT INTO sales_bills
                           (company_id,bill_type,department_id,customer_name,status,gross_amount,
                            discount_amount,gst_amount,round_off,total_amount,tender_mode,
                            tender_amount,change_amount,remarks,created_by)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (user["company_id"], bill_type,
                         int(customer_id) if customer_id else None,
                         dept_name or request.form.get("customer_name", "").strip() or None, status,
                         totals["gross_amount"], totals["discount_amount"], totals["gst_amount"],
                         totals["round_off"], totals["total_amount"], tender_mode,
                         tender_amount, change,
                         request.form.get("remarks", "").strip() or None, user["id"]))
            bill_id = cur.fetchone()[0]
            cur.execute("UPDATE sales_bills SET bill_no=%s WHERE id=%s",
                        (f"{bill_type[:3]}-{bill_id:05d}", bill_id))
            warnings = []
            for line in totals["items"]:
                cur.execute("""INSERT INTO sales_bill_items
                               (bill_id,item_id,qty,rate,discount_percent,tax_percent,
                                discount_amount,tax_amount,line_total)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                            (bill_id, line["item_id"], line["qty"], line["rate"],
                             line["discount_percent"], line["tax_percent"],
                             line["discount_amount"], line["tax_amount"], line["line_total"]))
                if status == "FINAL" and bill_type in ("SALE", "RETURN"):
                    change_qty = -line["qty"] if bill_type == "SALE" else line["qty"]
                    _, warn = move_stock(cur, user, line["item_id"], change_qty,
                                         "SALE" if bill_type == "SALE" else "SALE_RETURN",
                                         bill_id, f"Bill #{bill_id}")
                    if warn:
                        warnings.append(warn)
            if status == "FINAL" and bill_type == "SALE" and tender_mode == "CREDIT" and customer_id:
                cur.execute("""UPDATE departments SET outstanding=COALESCE(outstanding,0)+%s
                               WHERE id=%s AND company_id=%s""",
                            (totals["total_amount"], int(customer_id), user["company_id"]))
            audit(cur, user, "CREATE", "sales_bills", bill_id, f"{bill_type}/{status}")
            conn.commit()
            flash(f"Bill #{bill_id} {status.lower()} saved. " + " ".join(warnings))
            cur.close(); conn.close()
            return redirect(url_for("retail.billing_view", bill_id=bill_id))
        except (ValueError, TypeError) as exc:
            conn.rollback(); flash(friendly_error(exc))
            cur.close(); conn.close()
            return redirect(url_for("retail.billing_new"))
    cur.execute("""SELECT id,name,COALESCE(phone,incharge_phone,'') FROM departments
                   WHERE company_id=%s AND is_active=TRUE AND LOWER(name)<>'store'
                   ORDER BY name""", (user["company_id"],))
    customers = [{"id": r[0], "name": r[1], "phone": r[2]} for r in cur.fetchall()]
    cur.execute("SELECT name FROM tender_modes WHERE company_id=%s AND is_active=TRUE ORDER BY name",
                (user["company_id"],))
    tenders = [r[0] for r in cur.fetchall()] or ["CASH", "UPI", "CARD", "CREDIT"]
    cur.close(); conn.close()
    return render_template("retail_bill_new.html", customers=customers,
                           tenders=tenders, today=date.today().isoformat())


@bp.route("/billing/<int:bill_id>")
def billing_view(bill_id):
    user = require(perm="billing")
    if not user:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT id,bill_no,bill_type,bill_date,COALESCE(customer_name,'Walk-in'),status,
                          gross_amount,discount_amount,gst_amount,round_off,total_amount,
                          tender_mode,tender_amount,change_amount
                   FROM sales_bills WHERE id=%s AND company_id=%s""",
                (bill_id, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close(); return "Bill not found", 404
    keys = ["id", "no", "type", "date", "customer", "status", "gross", "discount",
            "gst", "round_off", "total", "tender", "tender_amount", "change"]
    bill = dict(zip(keys, row)); bill["date"] = str(bill["date"])
    bill["type_label"] = (TRANSFER_LABEL if bill["type"] in ("SALE", "TRANSFER")
                          else bill["type"])
    cur.execute("SELECT COALESCE(brand_name,name) FROM companies WHERE id=%s",
                (user["company_id"],))
    bill["company"] = (cur.fetchone() or ["PortionOS"])[0]
    cur.execute("""SELECT i.name,sbi.qty,sbi.rate,sbi.discount_percent,sbi.tax_percent,sbi.line_total
                   FROM sales_bill_items sbi JOIN items i ON i.id=sbi.item_id
                   WHERE sbi.bill_id=%s ORDER BY sbi.id""", (bill_id,))
    lines = [{"item": r[0], "qty": float(r[1]), "rate": float(r[2]),
              "disc": float(r[3]), "tax": float(r[4]), "total": float(r[5])}
             for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("retail_bill_view.html", bill=bill, lines=lines)


@bp.route("/billing/<int:bill_id>/finalize", methods=["POST"])
def billing_finalize(bill_id):
    """Recall a held bill and finalise it (stock deducts now)."""
    user = require(perm="billing")
    if not user:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT status,bill_type FROM sales_bills WHERE id=%s AND company_id=%s FOR UPDATE""",
                (bill_id, user["company_id"]))
    row = cur.fetchone()
    if not row or row[0] != "HOLD":
        cur.close(); conn.close(); flash("Sirf HOLD bill finalize hota hai")
        return redirect(url_for("retail.billing_home"))
    cur.execute("SELECT item_id,qty FROM sales_bill_items WHERE bill_id=%s", (bill_id,))
    warnings = []
    for item_id, qty in cur.fetchall():
        change = -Decimal(str(qty)) if row[1] == "SALE" else Decimal(str(qty))
        _, warn = move_stock(cur, user, item_id, change, "SALE", bill_id, f"Bill #{bill_id} recalled")
        if warn:
            warnings.append(warn)
    cur.execute("UPDATE sales_bills SET status='FINAL' WHERE id=%s", (bill_id,))
    audit(cur, user, "FINALIZE", "sales_bills", bill_id)
    conn.commit(); cur.close(); conn.close()
    flash("Bill final ho gaya. " + " ".join(warnings))
    return redirect(url_for("retail.billing_view", bill_id=bill_id))


@bp.route("/billing/cash-handover", methods=["GET", "POST"])
def cash_handover():
    user = require(perm="billing")
    if not user:
        return redirect(url_for("home"))
    track_recent("Cash Hand Over", "/billing/cash-handover")
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            amount = dec(request.form.get("amount"), "amount")
            if amount < 0:
                raise ValueError("Amount negative nahi")
            cur.execute("""INSERT INTO cash_handovers
                           (company_id,amount,handed_by,received_by,remarks)
                           VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                        (user["company_id"], amount, user["id"],
                         request.form.get("received_by", "").strip() or None,
                         request.form.get("remarks", "").strip() or None))
            audit(cur, user, "CREATE", "cash_handovers", cur.fetchone()[0])
            conn.commit(); flash("Cash hand over saved")
        except ValueError as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("retail.cash_handover"))
    cur.execute("""SELECT ch.id,ch.handover_date,ch.amount,COALESCE(u.full_name,u.user_id),
                          ch.received_by,ch.remarks FROM cash_handovers ch
                   LEFT JOIN users u ON u.id=ch.handed_by WHERE ch.company_id=%s
                   ORDER BY ch.id DESC LIMIT 30""", (user["company_id"],))
    rows = [{"id": r[0], "date": str(r[1]), "amount": float(r[2]), "by": r[3],
             "to": r[4] or "", "remarks": r[5] or ""} for r in cur.fetchall()]
    cur.execute("""SELECT tender_mode,COUNT(*),COALESCE(SUM(total_amount),0) FROM sales_bills
                   WHERE company_id=%s AND bill_date=CURRENT_DATE AND status='FINAL'
                     AND bill_type IN ('SALE','TRANSFER')
                   GROUP BY tender_mode ORDER BY tender_mode""",
                (user["company_id"],))
    day_end = [{"tender": r[0], "count": r[1], "total": float(r[2])} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("retail_cash_handover.html", rows=rows, day_end=day_end)



# ---------------- Stock Transfer (store ka main flow) ----------------
# Boss ka rule (30 Dec): departments hi customer hain — store se department
# ko stock diya jata hai, isliye purani Direct Sale ab Stock Transfer hai.
# Transfer screen ke side mein Pending Indents (Issue to Kitchen/Department)
# dikhte hain, ek click mein issue ho jata hai. Item search type karte hi
# stock ke saath results deta hai. Purani SALE entries/reports waise hi
# rahenge, naye transfer bill_type='TRANSFER' se save honge.

def stock_shortages(lines, stock_map, name_map=None):
    """Pure check: kin items ki qty stock se zyada hai?"""
    wanted = {}
    for line in lines:
        wanted[line["item_id"]] = wanted.get(line["item_id"], Decimal("0")) + dec(line.get("qty"), "qty")
    out = []
    for item_id, qty in wanted.items():
        stock = Decimal(str(stock_map.get(item_id, 0)))
        if qty > stock:
            out.append({"item_id": item_id,
                        "name": (name_map or {}).get(item_id, f"Item {item_id}"),
                        "stock": stock, "qty": qty,
                        "short": qty - stock})
    return out


def pending_indents(cur, company_id, limit=20):
    cur.execute("""SELECT i.id,i.indent_date,i.status,d.name,
                          COALESCE(i.total_amount,0),
                          COALESCE(u.full_name,u.user_id),
                          (SELECT STRING_AGG(it.name || ' x' ||
                                   COALESCE(ii.approved_qty,ii.qty)::text, ', ')
                           FROM indent_items ii JOIN items it ON it.id=ii.item_id
                           WHERE ii.indent_id=i.id)
                   FROM indents i JOIN departments d ON d.id=i.department_id
                   JOIN users u ON u.id=i.created_by
                   WHERE i.company_id=%s
                     AND i.status IN ('PENDING','AUTHORIZED','FINAL')
                   ORDER BY i.id DESC LIMIT %s""", (company_id, limit))
    return [{"id": r[0], "date": str(r[1]), "status": r[2], "dept": r[3],
             "total": float(r[4] or 0), "by": r[5], "items": r[6] or ""}
            for r in cur.fetchall()]


def _issue_pending_indent(cur, user, doc_id):
    """Pending indent ko issue karo = stock ghata, department record bana."""
    cur.execute("""SELECT status,department_id FROM indents
                   WHERE id=%s AND company_id=%s FOR UPDATE""",
                (doc_id, user["company_id"]))
    row = cur.fetchone()
    if not row:
        raise ValueError("Indent nahi mila")
    if row[0] not in ("PENDING", "AUTHORIZED", "FINAL"):
        raise ValueError("Ye indent pehle se issue ho chuka hai")
    cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s",
                (row[1], user["company_id"]))
    dept_name = (cur.fetchone() or ["Department"])[0]
    cur.execute("""SELECT item_id,COALESCE(approved_qty,qty),COALESCE(rate,0),
                          COALESCE(amount,0)
                   FROM indent_items WHERE indent_id=%s""", (doc_id,))
    warnings = []
    for item_id, qty, rate, amount in cur.fetchall():
        _, warn = move_stock(cur, user, item_id, -Decimal(str(qty)),
                             "ISSUE", doc_id,
                             f"Indent #{doc_id} issued to {dept_name}")
        cur.execute("""UPDATE stock_ledger SET department_id=%s,rate=%s,amount=%s
                       WHERE id=(SELECT MAX(id) FROM stock_ledger
                                 WHERE company_id=%s AND ref_id=%s AND item_id=%s)""",
                    (row[1], rate, amount, user["company_id"], doc_id, item_id))
        if warn:
            warnings.append(warn)
    cur.execute("""UPDATE indent_items SET issued_qty=COALESCE(approved_qty,qty)
                   WHERE indent_id=%s""", (doc_id,))
    cur.execute("""UPDATE indents SET status='ISSUED', issued_at=NOW()
                   WHERE id=%s AND company_id=%s""",
                (doc_id, user["company_id"]))
    audit(cur, user, "ISSUE", "indents", doc_id, TRANSFER_LABEL)
    return warnings


def _departments_with_details(cur, company_id):
    cur.execute("""SELECT id,COALESCE(code,''),name,COALESCE(door_flat,''),
                          COALESCE(street,''),COALESCE(landmark,''),
                          COALESCE(city,''),COALESCE(category,''),
                          COALESCE(credit_limit,0),COALESCE(outstanding,0),
                          COALESCE(shipping_address,''),COALESCE(location,''),
                          COALESCE(incharge_name,''),COALESCE(incharge_phone,'')
                   FROM departments
                   WHERE company_id=%s AND is_active=TRUE
                     AND LOWER(name)<>'store' ORDER BY name""",
                (company_id,))
    keys = ["id", "code", "name", "door_flat", "street", "landmark", "city",
            "category", "credit_limit", "outstanding", "shipping_address",
            "location", "incharge_name", "incharge_phone"]
    out = []
    for r in cur.fetchall():
        d = dict(zip(keys, r))
        d["credit_limit"] = float(d["credit_limit"] or 0)
        d["outstanding"] = float(d["outstanding"] or 0)
        out.append(d)
    return out


def _salesmen_list(cur, company_id):
    try:
        cur.execute("""SELECT id,name FROM salesmen
                       WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                    (company_id,))
        return [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
    except Exception:
        return []


def _counters_list(cur, company_id):
    try:
        cur.execute("""SELECT name FROM counters
                       WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                    (company_id,))
        names = [r[0] for r in cur.fetchall()]
    except Exception:
        names = []
    return names or ["Main Counter"]


def _save_transfer_bill(cur, user, form, bill_id=None):
    """Bill Entry save — naya transfer ya purana bill edit.

    Edit mein stock delta se adjust hota hai: purani qty wapas, nayi qty
    ghatao, ledger mein TRANSFER_EDIT. HOLD par stock nahi ghatta.
    Returns (bill_id, dept_name, total, warnings, status).
    """
    dept_raw = form.get("department_id") or ""
    if not dept_raw:
        raise ValueError("Customer (department) chuno — list se select karo")
    department_id = int(dept_raw)
    cur.execute("""SELECT name,COALESCE(outstanding,0) FROM departments
                   WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                (department_id, user["company_id"]))
    dept_row = cur.fetchone()
    if not dept_row:
        raise ValueError("Department is company ka nahi hai")
    dept_name, dept_outstanding = dept_row[0], Decimal(str(dept_row[1] or 0))
    lines = parse_lines(form)
    if not lines:
        raise ValueError("Kam se kam ek item daalo — Enter dabakar search karo")
    totals = calculate_bill_totals(lines)
    validate_company_refs(cur, user, [l["item_id"] for l in lines])

    action = (form.get("action") or "save").lower()
    status = "HOLD" if action == "hold" else "FINAL"
    bill_date = form.get("bill_date") or date.today().isoformat()
    try:
        bill_date = date.fromisoformat(bill_date)
    except ValueError:
        raise ValueError("Date sahi daalo")
    counter_name = (form.get("counter_name") or "Main Counter").strip()[:60]
    shipping = (form.get("shipping_details") or "").strip() or None

    # Cash discount (header) — total se ghatega
    cash_disc_pct = dec(form.get("cash_discount_percent"), "cash discount")
    if not (0 <= cash_disc_pct <= 100):
        raise ValueError("Cash discount 0-100% ke beech rakho")
    cash_disc_amt = money(totals["total_amount"] * cash_disc_pct / Decimal("100"))
    net_total = money(totals["total_amount"] - cash_disc_amt)

    # Tender popup
    tender_mode = (form.get("tender_mode") or "TRANSFER").upper()
    if action == "save_cash":
        tender_mode = "CASH"
    if tender_mode not in ("CASH", "CREDIT", "CARD", "UPI", "TRANSFER"):
        tender_mode = "TRANSFER"
    surcharge = dec(form.get("surcharge_amount"), "surcharge")
    advance = dec(form.get("advance_amount"), "advance")
    if surcharge < 0 or advance < 0:
        raise ValueError("Surcharge/advance negative nahi hoga")
    payable = money(net_total + surcharge)
    tender_amount = dec(form.get("tender_amount"), "tender", str(payable))
    if tender_amount < 0:
        raise ValueError("Tender amount negative nahi hoga")
    change = money(tender_amount + advance - payable)
    if change < 0:
        change = Decimal("0")
    rrn = (form.get("rrn") or "").strip() or None
    salesman_raw = form.get("header_salesman_id") or ""
    salesman_id = int(salesman_raw) if str(salesman_raw).isdigit() else None

    # Purana bill (edit/recall)
    old_lines, old_status, old_dept_id = {}, None, None
    if bill_id:
        cur.execute("""SELECT status,department_id FROM sales_bills
                       WHERE id=%s AND company_id=%s FOR UPDATE""",
                    (bill_id, user["company_id"]))
        row = cur.fetchone()
        if not row:
            raise ValueError("Bill nahi mila")
        old_status, old_dept_id = row[0], row[1]
        cur.execute("""SELECT item_id,SUM(qty) FROM sales_bill_items
                       WHERE bill_id=%s GROUP BY item_id""", (bill_id,))
        old_lines = {r[0]: Decimal(str(r[1])) for r in cur.fetchall()}

    # Stock check (sirf FINAL par; edit mein purani qty wapas milti hai)
    warnings = []
    if status == "FINAL":
        ids = sorted({l["item_id"] for l in lines} | set(old_lines))
        cur.execute("""SELECT i.id,i.name,COALESCE(s.qty,0) FROM items i
                       LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
                       WHERE i.company_id=%s AND i.id=ANY(%s)""",
                    (user["company_id"], user["company_id"], ids))
        rows = cur.fetchall()
        stock_map = {r[0]: Decimal(str(r[2])) for r in rows}
        name_map = {r[0]: r[1] for r in rows}
        if old_status == "FINAL":
            for iid, q in old_lines.items():
                stock_map[iid] = stock_map.get(iid, Decimal("0")) + q
        shortages = stock_shortages(lines, stock_map, name_map)
        if shortages and not form.get("confirm_overstock"):
            detail = "; ".join(
                f"{x['name']}: stock {x['stock']}, qty {x['qty']}"
                for x in shortages)
            raise ValueError(
                "Stock se zyada ja raha hai — " + detail +
                ". Phir bhi karna hai to confirm tick karo.")

    values = (department_id, dept_name, status, bill_date,
              totals["gross_amount"],
              money(totals["discount_amount"] + cash_disc_amt),
              totals["gst_amount"], totals["round_off"], payable,
              tender_mode, tender_amount, change,
              (form.get("remarks") or "").strip() or None,
              counter_name, salesman_id, rrn, surcharge, advance,
              cash_disc_pct, cash_disc_amt, shipping)
    if bill_id:
        cur.execute("""UPDATE sales_bills SET department_id=%s,customer_name=%s,
                       status=%s,bill_date=%s,gross_amount=%s,
                       discount_amount=%s,gst_amount=%s,round_off=%s,
                       total_amount=%s,tender_mode=%s,tender_amount=%s,
                       change_amount=%s,remarks=%s,counter_name=%s,
                       salesman_id=%s,rrn=%s,surcharge_amount=%s,
                       advance_amount=%s,cash_discount_percent=%s,
                       cash_discount_amount=%s,shipping_details=%s
                       WHERE id=%s AND company_id=%s""",
                    values + (bill_id, user["company_id"]))
        cur.execute("DELETE FROM sales_bill_items WHERE bill_id=%s", (bill_id,))
    else:
        cur.execute("""INSERT INTO sales_bills
                       (company_id,bill_type,department_id,customer_name,status,
                        bill_date,gross_amount,discount_amount,gst_amount,
                        round_off,total_amount,tender_mode,tender_amount,
                        change_amount,remarks,created_by,counter_name,
                        salesman_id,rrn,surcharge_amount,advance_amount,
                        cash_discount_percent,cash_discount_amount,
                        shipping_details)
                       VALUES (%s,'TRANSFER',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                               %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       RETURNING id""",
                    (user["company_id"],) + values[:13] + (user["id"],) + values[13:])
        bill_id = cur.fetchone()[0]
        cur.execute("UPDATE sales_bills SET bill_no=%s WHERE id=%s",
                    (f"TRF-{bill_id:05d}", bill_id))

    for line in totals["items"]:
        line_salesman = line.get("salesman_id") or ""
        cur.execute("""INSERT INTO sales_bill_items
                       (bill_id,item_id,qty,rate,discount_percent,tax_percent,
                        discount_amount,tax_amount,line_total,salesman_id,mrp,
                        item_code)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (bill_id, line["item_id"], line["qty"], line["rate"],
                     line["discount_percent"], line["tax_percent"],
                     line["discount_amount"], line["tax_amount"],
                     line["line_total"],
                     int(line_salesman) if str(line_salesman).isdigit() else salesman_id,
                     dec(line.get("mrp"), "mrp"),
                     (line.get("item_code") or "").strip() or None))

    # Stock movement: edit = delta, naya FINAL = poora ghatao, HOLD = kuch nahi
    if status == "FINAL":
        new_qty = {}
        for line in totals["items"]:
            new_qty[line["item_id"]] = new_qty.get(
                line["item_id"], Decimal("0")) + line["qty"]
        rate_map = {l["item_id"]: l for l in totals["items"]}
        all_ids = sorted(set(new_qty) | set(old_lines))
        for iid in all_ids:
            old_q = old_lines.get(iid, Decimal("0")) if old_status == "FINAL" else Decimal("0")
            delta = new_qty.get(iid, Decimal("0")) - old_q
            if delta == 0:
                continue
            ref = "TRANSFER_EDIT" if bill_id and old_status == "FINAL" else "TRANSFER"
            _, warn = move_stock(
                cur, user, iid, -delta, ref, bill_id,
                f"Stock transfer #{bill_id} to {dept_name}"
                + (" (bill edit)" if ref == "TRANSFER_EDIT" else ""))
            line = rate_map.get(iid)
            cur.execute("""UPDATE stock_ledger SET department_id=%s,rate=%s,amount=%s
                           WHERE id=(SELECT MAX(id) FROM stock_ledger
                                     WHERE company_id=%s AND ref_id=%s
                                       AND item_id=%s)""",
                        (department_id,
                         line["rate"] if line else 0,
                         line["line_total"] if line else 0,
                         user["company_id"], bill_id, iid))
            if warn:
                warnings.append(warn)
    elif old_status == "FINAL" and status == "HOLD":
        # Final bill ko hold karna matlab stock wapas
        for iid, q in old_lines.items():
            move_stock(cur, user, iid, q, "TRANSFER_EDIT", bill_id,
                       f"Bill #{bill_id} hold — stock wapas")

    # Credit par department outstanding badhega (jo paisa baki raha)
    if status == "FINAL" and tender_mode == "CREDIT":
        due = payable - advance - tender_amount
        if due > 0:
            cur.execute("""UPDATE departments
                           SET outstanding=COALESCE(outstanding,0)+%s
                           WHERE id=%s AND company_id=%s""",
                        (due, department_id, user["company_id"]))
    audit(cur, user, "UPDATE" if old_status else "CREATE", "sales_bills",
          bill_id, f"STOCK_TRANSFER/{status} to {dept_name}")
    return bill_id, dept_name, payable, warnings, status


@bp.route("/store/transfer", methods=["GET", "POST"])
@bp.route("/store/sale", methods=["GET", "POST"])
def stock_transfer():
    """Bill Entry — Store -> Department stock transfer.

    Flow Boss ke screenshot jaisa: pehle customer (department) list se
    select, auto transfer no + date, Enter par item search, grid mein
    Code/Item/MRP/Rate/Qty/Dis%/Amount/SalesMan, neeche totals + options,
    Save par tender popup. Departments hi customer hain.
    """
    user = require(perm="billing")
    if not user:
        return redirect(url_for("home"))
    track_recent(TRANSFER_LABEL, "/store/transfer")
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            bill_id, dept_name, payable, warnings, status = _save_transfer_bill(
                cur, user, request.form)
            conn.commit()
            if status == "HOLD":
                flash(f"Bill hold ho gaya — TRF-{bill_id:05d} ({dept_name}). "
                      "Recall se wapas khol sakte ho.")
                cur.close(); conn.close()
                return redirect(url_for("retail.stock_transfer"))
            flash(f"{TRANSFER_LABEL} ho gaya — {dept_name} ko ₹{payable} ka "
                  f"stock diya (TRF-{bill_id:05d}). " + " ".join(warnings))
            cur.close(); conn.close()
            if request.form.get("print"):
                return redirect(url_for("retail.billing_view",
                                        bill_id=bill_id, print=1))
            return redirect(url_for("retail.billing_view", bill_id=bill_id))
        except (ValueError, TypeError) as exc:
            conn.rollback(); flash(friendly_error(exc))
            cur.close(); conn.close()
            return redirect(url_for("retail.stock_transfer"))
    pendings = pending_indents(cur, user["company_id"])
    departments = _departments_with_details(cur, user["company_id"])
    salesmen = _salesmen_list(cur, user["company_id"])
    counters = _counters_list(cur, user["company_id"])
    cur.execute("""SELECT COALESCE(MAX(id),0)+1 FROM sales_bills
                   WHERE company_id=%s""", (user["company_id"],))
    next_no = f"TRF-{cur.fetchone()[0]:05d}"
    cur.execute("""SELECT id,bill_no FROM sales_bills
                   WHERE company_id=%s AND bill_type='TRANSFER'
                     AND status='FINAL' ORDER BY id DESC LIMIT 1""",
                (user["company_id"],))
    last = cur.fetchone()
    cur.close(); conn.close()
    return render_template("store_transfer.html", pendings=pendings,
                           departments=departments, salesmen=salesmen,
                           counters=counters, next_no=next_no,
                           last_bill={"id": last[0], "no": last[1]} if last else None,
                           today=date.today().isoformat())


# Purana naam — purane links/bookmarks na tootein
direct_sale = stock_transfer


@bp.route("/store/transfer/department/quick-add", methods=["POST"])
def transfer_quick_add_department():
    """Quick Add Customer — Bill Entry se hi naya department banao."""
    user = require(perm="billing")
    if not user:
        return jsonify({"ok": False, "error": "auth"}), 401
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        return jsonify({"ok": False, "error": "Department ka naam daalo"}), 400
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT id FROM departments WHERE company_id=%s
                       AND LOWER(name)=LOWER(%s) AND is_active=TRUE""",
                    (user["company_id"], name))
        if cur.fetchone():
            return jsonify({"ok": False,
                            "error": "Ye department pehle se hai"}), 409
        auto_code = resolve_master_code(
            cur, "departments", user["company_id"], data.get("code", ""))
        cur.execute("""INSERT INTO departments
                       (company_id,code,name,door_flat,street,landmark,city,
                        category,credit_limit,shipping_address)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (user["company_id"], auto_code, name,
                     str(data.get("door_flat", "")).strip() or None,
                     str(data.get("street", "")).strip() or None,
                     str(data.get("landmark", "")).strip() or None,
                     str(data.get("city", "")).strip() or None,
                     str(data.get("category", "")).strip() or None,
                     dec(data.get("credit_limit"), "credit limit"),
                     str(data.get("shipping_address", "")).strip() or None))
        dept_id = cur.fetchone()[0]
        audit(cur, user, "CREATE", "departments", dept_id, "quick add customer")
        conn.commit()
    except (ValueError, TypeError) as exc:
        conn.rollback()
        return jsonify({"ok": False, "error": friendly_error(exc)}), 400
    finally:
        cur.close(); conn.close()
    return jsonify({"ok": True, "department": {
        "id": dept_id, "name": name, "code": auto_code,
        "door_flat": data.get("door_flat", ""), "street": data.get("street", ""),
        "landmark": data.get("landmark", ""), "city": data.get("city", ""),
        "category": data.get("category", ""),
        "credit_limit": float(dec(data.get("credit_limit"), "credit limit")),
        "outstanding": 0, "shipping_address": data.get("shipping_address", "")}})


@bp.route("/store/transfer/bills")
def transfer_bills():
    """Ek hi list: purani Sale + Transfer bills AUR purane Indent/Issue
    entries sab yahin (Boss: sab ek hi cheez, naam Stock Transfer
    (Issue)). Date/Customer/Counter/Prefix/Bill No filter sab par."""
    user = require(perm="billing")
    if not user:
        return redirect(url_for("home"))
    track_recent(TRANSFER_LABEL + " List", "/store/transfer/bills")
    date_from = request.args.get("date_from") or ""
    date_to = request.args.get("date_to") or ""
    customer = (request.args.get("customer") or "").strip()
    counter = (request.args.get("counter") or "").strip()
    prefix = (request.args.get("prefix") or "").strip().upper()
    bill_no = (request.args.get("bill_no") or "").strip()
    status = (request.args.get("status") or "").strip().upper()
    conn = get_db(); cur = conn.cursor()
    # --- Bills (SALE + TRANSFER) ---
    where = ["b.company_id=%s", "b.bill_type IN ('TRANSFER','SALE')"]
    params = [user["company_id"]]
    if date_from:
        where.append("b.bill_date>=%s"); params.append(date_from)
    if date_to:
        where.append("b.bill_date<=%s"); params.append(date_to)
    if customer:
        where.append("COALESCE(b.customer_name,'') ILIKE %s")
        params.append(f"%{customer}%")
    if counter:
        where.append("COALESCE(b.counter_name,'Main Counter')=%s")
        params.append(counter)
    if prefix:
        where.append("COALESCE(b.bill_no,'') ILIKE %s")
        params.append(prefix + "%")
    if bill_no:
        where.append("(COALESCE(b.bill_no,'') ILIKE %s OR b.id::text=%s)")
        params.extend([f"%{bill_no}%", bill_no])
    if status in ("FINAL", "HOLD"):
        where.append("b.status=%s"); params.append(status)
    cur.execute(f"""SELECT b.id,b.bill_no,b.bill_date,
                           COALESCE(b.customer_name,'-'),b.status,
                           b.total_amount,b.tender_mode,
                           COALESCE(b.counter_name,'Main Counter'),
                           COALESCE(u.full_name,u.user_id)
                    FROM sales_bills b
                    LEFT JOIN users u ON u.id=b.created_by
                    WHERE {' AND '.join(where)}
                    ORDER BY b.bill_date DESC, b.id DESC LIMIT 200""", params)
    bills = [{"id": r[0], "no": r[1] or f"#{r[0]}", "type": TRANSFER_LABEL,
              "date": str(r[2]), "customer": r[3], "status": r[4],
              "total": float(r[5] or 0), "tender": r[6], "counter": r[7],
              "by": r[8], "source": "bill"} for r in cur.fetchall()]
    # --- Purane Indent/Issue entries (wahi ek list) ---
    # HOLD filter sirf bills ka hai; indent entries tab nahi dikhengi.
    if status != "HOLD" and not counter and not prefix:
        iwhere = ["i.company_id=%s"]
        iparams = [user["company_id"]]
        # Issue ki asal date: issued_at, warna indent_date — aaj ka
        # issue aaj ke filter mein dikhega chahe mang kal ki ho.
        eff_date = "COALESCE(i.issued_at::date, i.indent_date)"
        if date_from:
            iwhere.append(f"{eff_date}>=%s"); iparams.append(date_from)
        if date_to:
            iwhere.append(f"{eff_date}<=%s"); iparams.append(date_to)
        if customer:
            iwhere.append("d.name ILIKE %s"); iparams.append(f"%{customer}%")
        if bill_no:
            iwhere.append("i.id::text=%s"); iparams.append(bill_no)
        if status == "FINAL":
            iwhere.append("i.status='ISSUED'")
        cur.execute(f"""SELECT i.id,{eff_date},d.name,i.status,
                               COALESCE(NULLIF(i.total_amount,0),
                                 (SELECT COALESCE(SUM(COALESCE(ii.amount,
                                     ii.qty*COALESCE(ii.rate,0))),0)
                                  FROM indent_items ii
                                  WHERE ii.indent_id=i.id)),
                               COALESCE(u.full_name,u.user_id)
                        FROM indents i
                        JOIN departments d ON d.id=i.department_id
                        LEFT JOIN users u ON u.id=i.created_by
                        WHERE {' AND '.join(iwhere)}
                        ORDER BY {eff_date} DESC, i.id DESC LIMIT 200""",
                    iparams)
        for r in cur.fetchall():
            bills.append({
                "id": r[0], "no": f"ISS-{r[0]:05d}", "type": TRANSFER_LABEL,
                "date": str(r[1]), "customer": r[2],
"status": r[3],
                "total": float(r[4] or 0), "tender": "TRANSFER",
                "counter": "-", "by": r[5], "source": "indent"})
    bills.sort(key=lambda b: (b["date"], b["id"]), reverse=True)
    bills = bills[:200]
    counters = _counters_list(cur, user["company_id"])
    cur.close(); conn.close()
    return render_template("transfer_bills.html", bills=bills,
                           counters=counters,
                           filters={"date_from": date_from, "date_to": date_to,
                                    "customer": customer, "counter": counter,
                                    "prefix": prefix, "bill_no": bill_no,
                                    "status": status})


@bp.route("/store/transfer/bills/<int:bill_id>/edit", methods=["GET", "POST"])
def transfer_bill_edit(bill_id):
    """Purana bill kholkar edit — items badlo, stock delta se adjust hoga."""
    user = require(perm="billing")
    if not user:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            bid, dept_name, payable, warnings, status = _save_transfer_bill(
                cur, user, request.form, bill_id=bill_id)
            conn.commit()
            flash(f"Bill edit ho gaya — {dept_name}, ₹{payable} ({status}). "
                  + " ".join(warnings))
            cur.close(); conn.close()
            return redirect(url_for("retail.billing_view", bill_id=bid))
        except (ValueError, TypeError) as exc:
            conn.rollback(); flash(friendly_error(exc))
            cur.close(); conn.close()
            return redirect(url_for("retail.transfer_bill_edit",
                                    bill_id=bill_id))
    cur.execute("""SELECT id,bill_no,bill_type,bill_date,department_id,
                          customer_name,status,total_amount,tender_mode,
                          tender_amount,change_amount,remarks,counter_name,
                          salesman_id,rrn,surcharge_amount,advance_amount,
                          cash_discount_percent,shipping_details
                   FROM sales_bills WHERE id=%s AND company_id=%s
                     AND bill_type IN ('TRANSFER','SALE')""",
                (bill_id, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return "Bill not found", 404
    keys = ["id", "no", "type", "date", "department_id", "customer", "status",
            "total", "tender_mode", "tender_amount", "change", "remarks",
            "counter_name", "salesman_id", "rrn", "surcharge", "advance",
            "cash_discount_percent", "shipping_details"]
    bill = dict(zip(keys, row))
    bill["date"] = str(bill["date"])
    cur.execute("""SELECT sbi.item_id,i.name,COALESCE(sbi.item_code,i.code,''),
                          COALESCE(sbi.mrp,i.mrp,0),sbi.qty,sbi.rate,
                          sbi.discount_percent,sbi.tax_percent,
                          sbi.line_total,sbi.salesman_id,
                          COALESCE(st.qty,0),i.unit
                   FROM sales_bill_items sbi
                   JOIN items i ON i.id=sbi.item_id
                   LEFT JOIN stock st ON st.item_id=i.id AND st.company_id=%s
                   WHERE sbi.bill_id=%s ORDER BY sbi.id""",
                (user["company_id"], bill_id))
    lines = [{"item_id": r[0], "name": r[1], "code": r[2] or "",
              "mrp": float(r[3] or 0), "qty": float(r[4]),
              "rate": float(r[5] or 0), "discount_percent": float(r[6] or 0),
              "tax_percent": float(r[7] or 0), "amount": float(r[8] or 0),
              "salesman_id": r[9], "stock": float(r[10] or 0),
              "unit": r[11] or ""} for r in cur.fetchall()]
    departments = _departments_with_details(cur, user["company_id"])
    salesmen = _salesmen_list(cur, user["company_id"])
    counters = _counters_list(cur, user["company_id"])
    pendings = pending_indents(cur, user["company_id"])
    cur.close(); conn.close()
    return render_template("store_transfer.html", pendings=pendings,
                           departments=departments, salesmen=salesmen,
                           counters=counters, next_no=bill["no"],
                           last_bill=None, today=bill["date"],
                           edit_bill=bill, edit_lines=lines)


@bp.route("/store/transfer/indent/<int:doc_id>/issue", methods=["POST"])
@bp.route("/store/sale/indent/<int:doc_id>/issue", methods=["POST"])
def sale_issue_indent(doc_id):
    """Transfer screen se ek click mein pending indent issue karo
    (Issue to Kitchen/Department yahin aata hai, Stock Management mein nahi)."""
    user = require()
    if not user:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    try:
        warnings = _issue_pending_indent(cur, user, doc_id)
        conn.commit()
        flash(f"{TRANSFER_LABEL} #{doc_id} ho gaya — department ko stock mil gaya. "
              + " ".join(warnings))
    except (ValueError, TypeError) as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("retail.stock_transfer"))


# ---------------- Reports (date filter + CSV) ----------------
REPORTS = {
    "purchase-register": ("Purchase Register",
        """SELECT g.grn_date,COALESCE(s.name,g.supplier_name),g.invoice_no,g.gross_amount,
                  g.discount_amount,g.gst_amount,g.freight,g.invoice_amount
           FROM grn g LEFT JOIN suppliers s ON s.id=g.supplier_id
           WHERE g.company_id=%s AND g.grn_date BETWEEN %s AND %s ORDER BY g.grn_date,g.id""",
        ["Date", "Supplier", "Invoice", "Gross", "Discount", "GST", "Freight", "Amount"]),
    "purchase-detail": ("Purchase Detail - Itemwise",
        """SELECT g.grn_date,i.name,gi.qty,gi.free_qty,gi.rate,gi.tax_percent,gi.line_total
           FROM grn_items gi JOIN grn g ON g.id=gi.grn_id JOIN items i ON i.id=gi.item_id
           WHERE g.company_id=%s AND g.grn_date BETWEEN %s AND %s ORDER BY g.grn_date,i.name""",
        ["Date", "Item", "Qty", "Free", "Rate", "GST%", "Total"]),
    "purchase-returns": ("Purchase / Expiry Returns",
        """SELECT pr.return_date,pr.return_type,COALESCE(s.name,'-'),i.name,pri.qty,pri.rate,pri.line_total
           FROM purchase_returns pr JOIN purchase_return_items pri ON pri.return_id=pr.id
           JOIN items i ON i.id=pri.item_id LEFT JOIN suppliers s ON s.id=pr.supplier_id
           WHERE pr.company_id=%s AND pr.return_date BETWEEN %s AND %s ORDER BY pr.return_date""",
        ["Date", "Type", "Supplier", "Item", "Qty", "Rate", "Total"]),
    # Boss: Sale/Issue/Indent/Transfer ek hi cheez — register mein purani
    # SALE/TRANSFER bills AUR purane Indent/Issue entries sab ek saath.
    # Issue ki date issued_at se (aaj ka issue aaj dikhega).
    "sales-register": ("Stock Transfer (Issue) Register",
        """SELECT * FROM (
             SELECT bill_date AS d,COALESCE(bill_no,'#'||id) AS no,
                    'Stock Transfer (Issue)' AS typ,
                    COALESCE(customer_name,'Walk-in') AS dept,status,
                    gross_amount,discount_amount,gst_amount,total_amount,
                    tender_mode
             FROM sales_bills
             WHERE company_id=%s AND bill_type IN ('SALE','TRANSFER')
               AND bill_date BETWEEN %s AND %s
             UNION ALL
             SELECT COALESCE(i.issued_at::date,i.indent_date),
                    'ISS-'||LPAD(i.id::text,5,'0'),
                    'Stock Transfer (Issue)',d.name,
i.status,
                    COALESCE(NULLIF(i.total_amount,0),
                      (SELECT COALESCE(SUM(COALESCE(ii.amount,
                          ii.qty*COALESCE(ii.rate,0))),0)
                       FROM indent_items ii WHERE ii.indent_id=i.id)),
                    0,0,
                    COALESCE(NULLIF(i.total_amount,0),
                      (SELECT COALESCE(SUM(COALESCE(ii.amount,
                          ii.qty*COALESCE(ii.rate,0))),0)
                       FROM indent_items ii WHERE ii.indent_id=i.id)),
                    'TRANSFER'
             FROM indents i JOIN departments d ON d.id=i.department_id
             WHERE i.company_id=%s
               AND COALESCE(i.issued_at::date,i.indent_date)
                   BETWEEN %s AND %s
             UNION ALL
             SELECT st.transfer_date,'TRF-G'||LPAD(st.id::text,5,'0'),
                    'Stock Transfer (Issue)',
                    COALESCE(d.name,g.name,'-'),st.status,0,0,0,0,'TRANSFER'
             FROM stock_transfers st
             LEFT JOIN departments d ON d.id=st.to_department_id
             LEFT JOIN godowns g ON g.id=st.to_godown_id
             WHERE st.company_id=%s
               AND st.transfer_date BETWEEN %s AND %s
           ) merged ORDER BY d DESC, no DESC""",
        ["Date", "Bill", "Type", "Department (Customer)", "Status", "Gross", "Discount", "GST", "Total", "Tender"]),
    "sales-detail": ("Stock Transfer (Issue) Detail - Itemwise",
        """SELECT * FROM (
             SELECT b.bill_date AS d,COALESCE(b.bill_no,'#'||b.id) AS no,
                    i.name,sbi.qty,sbi.rate,sbi.discount_percent,
                    sbi.tax_percent,sbi.line_total
             FROM sales_bill_items sbi JOIN sales_bills b ON b.id=sbi.bill_id
             JOIN items i ON i.id=sbi.item_id
             WHERE b.company_id=%s AND b.bill_type IN ('SALE','TRANSFER')
               AND b.bill_date BETWEEN %s AND %s
             UNION ALL
             SELECT COALESCE(ind.issued_at::date,ind.indent_date),
                    'ISS-'||LPAD(ind.id::text,5,'0'),i.name,
                    COALESCE(ii.issued_qty,ii.approved_qty,ii.qty),
                    COALESCE(ii.rate,0),0,0,
                    COALESCE(ii.amount,ii.qty*COALESCE(ii.rate,0))
             FROM indent_items ii JOIN indents ind ON ind.id=ii.indent_id
             JOIN items i ON i.id=ii.item_id
             WHERE ind.company_id=%s
               AND COALESCE(ind.issued_at::date,ind.indent_date)
                   BETWEEN %s AND %s
             UNION ALL
             SELECT st.transfer_date,'TRF-G'||LPAD(st.id::text,5,'0'),
                    i.name,sti.qty,COALESCE(i.selling_price,0),0,0,
                    sti.qty*COALESCE(i.selling_price,0)
             FROM stock_transfer_items sti
             JOIN stock_transfers st ON st.id=sti.transfer_id
             JOIN items i ON i.id=sti.item_id
             WHERE st.company_id=%s
               AND st.transfer_date BETWEEN %s AND %s
           ) merged ORDER BY d DESC, name""",
        ["Date", "Bill", "Item", "Qty", "Rate", "Disc%", "GST%", "Total"]),
    "current-stock": ("Current Stock Detail",
        """SELECT i.name,i.category,i.unit,COALESCE(s.qty,0),COALESCE(i.purchase_price,0),
                  COALESCE(s.qty,0)*COALESCE(i.purchase_price,0),COALESCE(i.reorder_min,0)
           FROM items i LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
           WHERE i.company_id=%s AND i.is_active=TRUE ORDER BY i.category NULLS LAST,i.name""",
        ["Item", "Category", "Unit", "Stock", "Purchase Rate", "Stock Value", "Reorder Min"]),
    "stock-ledger": ("Stock Ledger",
        """SELECT sl.created_at::date,i.name,sl.ref_type,sl.qty_change,sl.balance_after,sl.remarks
           FROM stock_ledger sl JOIN items i ON i.id=sl.item_id
           WHERE sl.company_id=%s AND sl.created_at::date BETWEEN %s AND %s
           ORDER BY sl.id DESC LIMIT 1000""",
        ["Date", "Item", "Ref", "Qty Change", "Balance", "Remarks"]),
    "expiry-stock": ("Expiry Stock - Datewise",
        """SELECT i.name,sb.batch_no,sb.expiry_date,sb.qty,sb.rate
           FROM stock_batches sb JOIN items i ON i.id=sb.item_id
           WHERE sb.company_id=%s AND sb.expiry_date IS NOT NULL
             AND sb.expiry_date BETWEEN %s AND %s ORDER BY sb.expiry_date""",
        ["Item", "Batch", "Expiry", "Qty", "Rate"]),
    "non-moving": ("Non Moving Items",
        """SELECT i.name,i.category,COALESCE(s.qty,0),MAX(sl.created_at)::date
           FROM items i LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
           LEFT JOIN stock_ledger sl ON sl.item_id=i.id AND sl.company_id=%s
           WHERE i.company_id=%s AND i.is_active=TRUE
           GROUP BY i.id,i.name,i.category,s.qty
           HAVING MAX(sl.created_at) IS NULL OR MAX(sl.created_at)::date < %s
           ORDER BY i.name""",
        ["Item", "Category", "Stock", "Last Movement"]),
    "margin": ("Item Margin Report",
        """SELECT i.name,COALESCE(i.purchase_price,0),COALESCE(i.selling_price,0),
                  CASE WHEN COALESCE(i.selling_price,0)>0
                       THEN ROUND((i.selling_price-COALESCE(i.purchase_price,0))/i.selling_price*100,2)
                       ELSE 0 END
           FROM items i WHERE i.company_id=%s AND i.is_active=TRUE ORDER BY i.name""",
        ["Item", "Purchase", "Selling", "Margin %"]),
    "gst-summary": ("GST Summary (Purchase + Stock Transfer (Issue))",
        """SELECT 'Purchase' AS side,COALESCE(SUM(gst_amount),0),COALESCE(SUM(invoice_amount),0)
           FROM grn WHERE company_id=%s AND grn_date BETWEEN %s AND %s
           UNION ALL
           SELECT 'Stock Transfer (Issue)',COALESCE(SUM(gst_amount),0),
                  COALESCE(SUM(total_amount),0)
           FROM sales_bills WHERE company_id=%s AND bill_date BETWEEN %s AND %s
             AND status='FINAL' AND bill_type IN ('SALE','TRANSFER')""",
        ["Side", "GST Amount", "Total Amount"]),
    "item-list": ("Item List",
        """SELECT name,category,unit,hsn_code,gst_percent,mrp,selling_price,purchase_price,barcode
           FROM items WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
        ["Item", "Category", "Unit", "HSN", "GST%", "MRP", "Selling", "Purchase", "Barcode"]),
    "customer-list": ("Department (Customer) List",
        """SELECT code,name,COALESCE(phone,incharge_phone),city,gst_no,
                  credit_limit,outstanding
           FROM departments WHERE company_id=%s AND is_active=TRUE
             AND LOWER(name)<>'store' ORDER BY name""",
        ["Code", "Name", "Phone", "City", "GST", "Credit Limit", "Outstanding"]),
    "supplier-list": ("Supplier / Distributor List",
        """SELECT code,name,phone,gst_no,state,discount_percent,credit_days
           FROM suppliers WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
        ["Code", "Name", "Phone", "GST", "State", "Discount%", "Credit Days"]),
    "wastage": ("Wastage Report",
        """SELECT sa.adj_date,i.name,ABS(sai.qty_change),sai.rate,sa.reason
           FROM stock_adjustments sa JOIN stock_adjustment_items sai ON sai.adjustment_id=sa.id
           JOIN items i ON i.id=sai.item_id
           WHERE sa.company_id=%s AND sa.adj_type='WASTAGE'
             AND sa.adj_date BETWEEN %s AND %s ORDER BY sa.adj_date""",
        ["Date", "Item", "Qty", "Rate", "Reason"]),
    "audit": ("Audit Log",
        """SELECT al.created_at::date,COALESCE(u.full_name,u.user_id),al.action,al.entity,al.entity_id,al.details
           FROM audit_log al LEFT JOIN users u ON u.id=al.user_id
           WHERE al.company_id=%s AND al.created_at::date BETWEEN %s AND %s
           ORDER BY al.id DESC LIMIT 1000""",
        ["Date", "User", "Action", "Entity", "ID", "Details"]),
}

# Reports from the retail prompt that do not apply to this restaurant store
# system (kept documented instead of faked): salesman commission, quotation
# category analysis beyond bill_type filter, multi-currency register,
# wallet/card bill-wise split beyond tender_mode, matrix/IMEI/serial stock,
# COFO margin variants, shift-wise sales (no shift master yet).


def _report_params(key, company_id, date_from, date_to):
    if key in ("sales-register", "sales-detail"):
        return (company_id, date_from, date_to,
                company_id, date_from, date_to,
                company_id, date_from, date_to)
    if key in ("current-stock",):
        return (company_id, company_id)
    if key in ("item-list", "customer-list", "supplier-list", "margin"):
        return (company_id,)
    if key == "non-moving":
        return (company_id, company_id, company_id, date_from)
    if key == "gst-summary":
        return (company_id, date_from, date_to, company_id, date_from, date_to)
    return (company_id, date_from, date_to)


@bp.route("/reports")
def reports_home():
    user = require()
    if not user:
        return redirect(url_for("home"))
    track_recent("Reports (New)", "/reports")
    return render_template("retail_reports.html",
                           reports=[(k, v[0]) for k, v in REPORTS.items()])


@bp.route("/reports/<key>")
def report_view(key):
    if key not in REPORTS:
        return "Unknown report", 404
    user = require()
    if not user:
        return redirect(url_for("home"))
    title, sql, headers = REPORTS[key]
    track_recent(title, f"/reports/{key}")
    date_from = request.args.get("from") or date.today().replace(day=1).isoformat()
    date_to = request.args.get("to") or date.today().isoformat()
    conn = get_db(); cur = conn.cursor()
    cur.execute(sql, _report_params(key, user["company_id"], date_from, date_to))
    rows = [[("" if v is None else str(v)) for v in r] for r in cur.fetchall()]
    cur.close(); conn.close()
    if request.args.get("format") == "csv":
        buf = io.StringIO(); writer = csv.writer(buf)
        writer.writerow(headers); writer.writerows(rows)
        return Response(buf.getvalue(), mimetype="text/csv", headers={
            "Content-Disposition": f"attachment; filename={key}-{date_from}-to-{date_to}.csv"})
    return render_template("retail_report_view.html", title=title, key=key,
                           headers=headers, rows=rows,
                           date_from=date_from, date_to=date_to)


# ---------------- Favourites / recent / search ----------------
@bp.route("/api/menu-prefs")
def menu_prefs():
    user = require(roles=("admin", "store", "veg", "kitchen"))
    if not user:
        return jsonify({"ok": False}), 401
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT label,url FROM user_favourites WHERE user_id=%s ORDER BY id",
                (user["id"],))
    favourites = [{"label": r[0], "url": r[1]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify({"ok": True, "favourites": favourites,
                    "recent": session.get("recent_menus", [])})


@bp.route("/api/menu-prefs/favourite", methods=["POST"])
def menu_favourite_toggle():
    user = require(roles=("admin", "store", "veg", "kitchen"))
    if not user:
        return jsonify({"ok": False}), 401
    data = request.get_json(silent=True) or {}
    label, url = str(data.get("label", "")).strip(), str(data.get("url", "")).strip()
    if not label or not url.startswith("/"):
        return jsonify({"ok": False, "error": "label/url required"}), 400
    conn = get_db(); cur = conn.cursor()
    cur.execute("DELETE FROM user_favourites WHERE user_id=%s AND url=%s", (user["id"], url))
    added = cur.rowcount == 0
    if added:
        cur.execute("INSERT INTO user_favourites (user_id,label,url) VALUES (%s,%s,%s)",
                    (user["id"], label, url))
    conn.commit(); cur.close(); conn.close()
    return jsonify({"ok": True, "added": added})


@bp.route("/api/search")
def global_search():
    user = require()
    if not user:
        return jsonify({"ok": False}), 401
    q = f"%{request.args.get('q', '').strip()}%"
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT id,name,barcode FROM items WHERE company_id=%s AND is_active=TRUE
                   AND (name ILIKE %s OR COALESCE(barcode,'') ILIKE %s) ORDER BY name LIMIT 20""",
                (user["company_id"], q, q))
    items = [{"id": r[0], "name": r[1], "barcode": r[2]} for r in cur.fetchall()]
    cur.execute("""SELECT id,name FROM departments WHERE company_id=%s AND is_active=TRUE
                   AND LOWER(name)<>'store' AND name ILIKE %s
                   ORDER BY name LIMIT 10""", (user["company_id"], q))
    customers = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
    cur.execute("""SELECT id,name FROM suppliers WHERE company_id=%s AND is_active=TRUE
                   AND name ILIKE %s ORDER BY name LIMIT 10""", (user["company_id"], q))
    suppliers = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify({"ok": True, "items": items, "customers": customers, "suppliers": suppliers})


# ---------------- Indent / Issue (ek hi flow) ----------------
# Boss ka rule: teeno ek hi kaam hai, isliye page par EK hi option hai —
# indent punch karo, Issue dabao to stock ghatta hai (wahi department ko
# sale/transfer hai). "Turant Issue" tick karne se punch+issue ek saath.
# Purani entries ke doc_type (INDENT/SALE/TRANSFER) reports mein dikhte rahenge,
# nayi entries hamesha INDENT type se jati hain.


def unified_doc_totals(lines):
    """Pure maths for unified doc lines (qty x rate)."""
    total = Decimal("0"); out = []
    for line in lines:
        qty = dec(line.get("qty"), "qty"); rate = dec(line.get("rate"), "rate")
        if qty <= 0 or rate < 0:
            raise ValueError("Qty positive aur rate negative nahi hona chahiye")
        amount = money(qty * rate); total += amount
        out.append({**line, "qty": qty, "rate": rate, "amount": amount})
    return out, money(total)


@bp.route("/store/unified", methods=["GET", "POST"])
def unified_doc():
    user = require(perm="indent_punch")
    if not user:
        return redirect(url_for("home"))
    if request.method == "GET":
        # Duplicate entry point merge: ek hi Stock Transfer (Issue)
        # screen hai, pending mang wahi side mein dikhti hai.
        return redirect(url_for("retail.stock_transfer"))
    track_recent(TRANSFER_LABEL, "/store/transfer")
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            doc_type = "INDENT"  # ek hi flow, type selector nahi hai
            turant = bool(request.form.get("turant_issue"))
            department_id = int(request.form["department_id"])
            cur.execute("""SELECT name FROM departments WHERE id=%s AND company_id=%s
                           AND is_active=TRUE""", (department_id, user["company_id"]))
            dept = cur.fetchone()
            if not dept:
                raise ValueError("Department is company ka nahi hai")
            lines = parse_lines(request.form)
            if not lines:
                raise ValueError("Kam se kam ek item daalo")
            lines, total = unified_doc_totals(lines)
            validate_company_refs(cur, user, [l["item_id"] for l in lines])
            doc_date = request.form.get("doc_date") or date.today().isoformat()
            status = "ISSUED" if turant else "PENDING"
            cur.execute("""INSERT INTO indents
                           (company_id,department_id,indent_type,doc_type,indent_date,status,
                            customer_name,total_amount,tender_mode,remarks,created_by,
                            issued_at)
                           VALUES (%s,%s,'STORE',%s,%s,%s,%s,%s,%s,%s,%s,
                                   CASE WHEN %s='ISSUED' THEN NOW() END)
                           RETURNING id""",
                        (user["company_id"], department_id, doc_type, doc_date, status,
                         request.form.get("customer_name", "").strip() or None, total,
                         None,
                         request.form.get("remarks", "").strip() or None, user["id"],
                         status))
            doc_id = cur.fetchone()[0]
            warnings = []
            for line in lines:
                issued = line["qty"] if status == "ISSUED" else None
                cur.execute("""INSERT INTO indent_items
                               (indent_id,item_id,qty,approved_qty,issued_qty,rate,amount)
                               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                            (doc_id, line["item_id"], line["qty"], line["qty"],
                             issued, line["rate"], line["amount"]))
                if status == "ISSUED":
                    _, warn = move_stock(
                        cur, user, line["item_id"], -line["qty"], "ISSUE", doc_id,
                        f"Indent #{doc_id} issued to {dept[0]}")
                    cur.execute("""UPDATE stock_ledger SET department_id=%s,rate=%s,amount=%s
                                   WHERE id=(SELECT MAX(id) FROM stock_ledger
                                             WHERE company_id=%s AND ref_id=%s AND item_id=%s)""",
                                (department_id, line["rate"], line["amount"],
                                 user["company_id"], doc_id, line["item_id"]))
                    if warn:
                        warnings.append(warn)
            audit(cur, user, "CREATE", "indents", doc_id,
                  f"Indent total {total} status {status}")
            conn.commit()
            if status == "ISSUED":
                flash(f"{TRANSFER_LABEL} #{doc_id} ho gaya (₹{total}). "
                      + " ".join(warnings))
            else:
                flash(f"Mang #{doc_id} save ho gayi (₹{total}). "
                      f"Neeche list se Issue Karo dabao. " + " ".join(warnings))
        except (ValueError, TypeError, KeyError) as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("retail.unified_doc"))
    cur.execute("""SELECT id,name FROM departments WHERE company_id=%s AND is_active=TRUE
                   ORDER BY name""", (user["company_id"],))
    departments = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
    cur.execute("""SELECT i.id,COALESCE(i.doc_type,'INDENT'),i.indent_date,i.status,
                          d.name,COALESCE(i.total_amount,0),COALESCE(i.customer_name,'')
                   FROM indents i JOIN departments d ON d.id=i.department_id
                   WHERE i.company_id=%s ORDER BY i.id DESC LIMIT 40""",
                (user["company_id"],))
    docs = [{"id": r[0], "type": r[1], "date": str(r[2]), "status": r[3],
             "dept": r[4], "total": float(r[5]), "customer": r[6]}
            for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("retail_unified.html", departments=departments,
                           docs=docs, today=date.today().isoformat())


@bp.route("/store/unified/<int:doc_id>/issue", methods=["POST"])
def unified_issue(doc_id):
    """Punch kiye hue indent ko issue karo = sale/transfer complete."""
    user = require()
    if not user:
        return redirect(url_for("home"))
    conn = get_db(); cur = conn.cursor()
    try:
        warnings = _issue_pending_indent(cur, user, doc_id)
        conn.commit()
        flash(f"{TRANSFER_LABEL} #{doc_id} ho gaya. " + " ".join(warnings))
    except (ValueError, TypeError) as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("retail.unified_doc"))


# ---------------- Extra reports (Boss ki list + screenshots) ----------------
REPORTS.update({
    "date-wise-stock": ("Date-wise Stock (kisi date par stock)",
        """WITH later AS (SELECT item_id,SUM(qty_change) AS ch FROM stock_ledger
             WHERE company_id=%s AND created_at >= (%s::date + INTERVAL '1 day')
             GROUP BY item_id)
           SELECT i.name,i.category,i.unit,
                  COALESCE(s.qty,0)-COALESCE(l.ch,0) AS qty_on_date,
                  COALESCE(i.purchase_price,0),
                  (COALESCE(s.qty,0)-COALESCE(l.ch,0))*COALESCE(i.purchase_price,0)
           FROM items i LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
           LEFT JOIN later l ON l.item_id=i.id
           WHERE i.company_id=%s AND i.is_active=TRUE ORDER BY i.category NULLS LAST,i.name""",
        ["Item", "Category", "Unit", "Stock on Date", "Purchase Rate", "Value"]),
    "item-list-price": ("Item List with Price (sab kuch)",
        """SELECT i.name,i.item_type,i.category,i.unit,i.hsn_code,i.gst_percent,i.mrp,
                  i.selling_price,i.purchase_price,i.avg_cost,i.barcode,
                  COALESCE(s.qty,0),i.reorder_min,i.last_grn_date
           FROM items i LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
           WHERE i.company_id=%s AND i.is_active=TRUE ORDER BY i.item_type,i.name""",
        ["Item", "Type", "Category", "Unit", "HSN", "GST%", "MRP", "Selling",
         "Purchase", "Avg Cost", "Barcode", "Stock", "Reorder Min", "Last GRN"]),
    "item-sale-dept": ("Stock Transfer (Issue) - Date / Department-wise",
        """SELECT sl.created_at::date,COALESCE(d.name,'-'),i.name,
                  'Stock Transfer (Issue)', 
                  SUM(-sl.qty_change),SUM(COALESCE(sl.amount,0))
           FROM stock_ledger sl JOIN items i ON i.id=sl.item_id
           LEFT JOIN departments d ON d.id=sl.department_id
           WHERE sl.company_id=%s AND sl.ref_type IN ('ISSUE','SALE','TRANSFER','TRANSFER_EDIT')
             AND sl.created_at::date BETWEEN %s AND %s
           GROUP BY sl.created_at::date,d.name,i.name
           ORDER BY sl.created_at::date DESC,i.name""",
        ["Date", "Department", "Item", "Type", "Qty", "Amount"]),
    "item-sale-overall": ("Stock Transfer (Issue) - Overall",
        """SELECT i.name,i.unit,SUM(-sl.qty_change),SUM(COALESCE(sl.amount,0)),
                  COUNT(*) FROM stock_ledger sl JOIN items i ON i.id=sl.item_id
           WHERE sl.company_id=%s AND sl.ref_type IN ('ISSUE','SALE','TRANSFER','TRANSFER_EDIT')
             AND sl.created_at::date BETWEEN %s AND %s
           GROUP BY i.name,i.unit ORDER BY SUM(-sl.qty_change) DESC""",
        ["Item", "Unit", "Total Qty Sold/Issued", "Total Amount", "Entries"]),
    "item-purchase-supplier": ("Item Purchase - Date / Supplier-wise",
        """SELECT COALESCE(g.invoice_date,g.grn_date),COALESCE(s.name,g.supplier_name,'-'),
                  i.name,gi.qty,gi.free_qty,gi.rate,gi.line_total
           FROM grn_items gi JOIN grn g ON g.id=gi.grn_id JOIN items i ON i.id=gi.item_id
           LEFT JOIN suppliers s ON s.id=g.supplier_id
           WHERE g.company_id=%s AND COALESCE(g.invoice_date,g.grn_date) BETWEEN %s AND %s
           ORDER BY COALESCE(g.invoice_date,g.grn_date) DESC,i.name""",
        ["Date", "Supplier", "Item", "Qty", "Free", "Rate", "Total"]),
    "department-issue-summary": ("Department (Customer) Stock Transfer (Issue) Summary",
        """SELECT COALESCE(d.name,'-'),COUNT(DISTINCT sl.ref_id),SUM(-sl.qty_change),
                  SUM(COALESCE(sl.amount,0))
           FROM stock_ledger sl LEFT JOIN departments d ON d.id=sl.department_id
           WHERE sl.company_id=%s AND sl.ref_type IN ('ISSUE','SALE','TRANSFER','TRANSFER_EDIT')
             AND sl.created_at::date BETWEEN %s AND %s
           GROUP BY d.name ORDER BY d.name""",
        ["Department", "Documents", "Qty", "Amount"]),
    "supplier-outstanding": ("Supplier Purchase Summary",
        """SELECT COALESCE(s.name,g.supplier_name,'-'),COUNT(*),SUM(g.invoice_amount),
                  MAX(COALESCE(g.invoice_date,g.grn_date))
           FROM grn g LEFT JOIN suppliers s ON s.id=g.supplier_id
           WHERE g.company_id=%s AND COALESCE(g.invoice_date,g.grn_date) BETWEEN %s AND %s
           GROUP BY COALESCE(s.name,g.supplier_name,'-') ORDER BY SUM(g.invoice_amount) DESC""",
        ["Supplier", "Bills", "Total Purchase", "Last Bill"]),
    "customer-outstanding": ("Department (Customer) Outstanding",
        """SELECT code,name,COALESCE(phone,incharge_phone),credit_limit,
                  outstanding FROM departments
           WHERE company_id=%s AND is_active=TRUE
             AND COALESCE(outstanding,0)<>0
           ORDER BY outstanding DESC""",
        ["Code", "Department (Customer)", "Phone", "Credit Limit", "Outstanding"]),
    "day-book": ("Day Book (sab movement ek jagah)",
        """SELECT sl.created_at::date,i.name,sl.ref_type,sl.qty_change,
                  COALESCE(sl.amount,0),sl.balance_after,sl.remarks
           FROM stock_ledger sl JOIN items i ON i.id=sl.item_id
           WHERE sl.company_id=%s AND sl.created_at::date BETWEEN %s AND %s
           ORDER BY sl.id DESC LIMIT 1000""",
        ["Date", "Item", "Ref", "Qty Change", "Amount", "Balance", "Remarks"]),
    "indent-status": ("Stock Transfer (Issue) Status",
        """SELECT i.id,'Stock Transfer (Issue)',
                  COALESCE(i.issued_at::date,i.indent_date),d.name,i.status,
                  COALESCE(i.total_amount,0),COALESCE(u.full_name,u.user_id)
           FROM indents i JOIN departments d ON d.id=i.department_id
           JOIN users u ON u.id=i.created_by
           WHERE i.company_id=%s AND COALESCE(i.issued_at::date,i.indent_date) BETWEEN %s AND %s
           ORDER BY i.id DESC LIMIT 500""",
        ["Doc", "Type", "Date", "Department", "Status", "Amount", "By"]),
})


def _extra_report_params(key, company_id, date_from, date_to):
    if key == "date-wise-stock":
        return (company_id, date_to, company_id, company_id)
    if key in ("item-list-price",):
        return (company_id, company_id)
    if key in ("customer-outstanding",):
        return (company_id,)
    return None


_orig_report_params = _report_params


def _report_params(key, company_id, date_from, date_to):  # noqa: F811
    extra = _extra_report_params(key, company_id, date_from, date_to)
    return extra if extra is not None else _orig_report_params(key, company_id, date_from, date_to)


# ---------------- Hidden features (master switch OFF = 404) ----------------
def _feature_or_404(user, key):
    from platform_admin import feature_enabled
    conn = get_db(); cur = conn.cursor()
    enabled = feature_enabled(cur, user["company_id"], key)
    cur.close(); conn.close()
    return enabled


@bp.route("/features/<key>", methods=["GET", "POST"])
def hidden_feature(key):
    from platform_admin import HIDDEN_FEATURES
    if key not in HIDDEN_FEATURES:
        return "Unknown feature", 404
    user = require()
    if not user:
        return redirect(url_for("home"))
    if not _feature_or_404(user, key):
        return "Ye feature abhi band hai. Master admin se on karwao.", 404
    conn = get_db(); cur = conn.cursor()
    rows, note = [], ""
    if request.method == "POST":
        try:
            if key == "recipe_costing":
                cur.execute("""INSERT INTO recipes (company_id,name,selling_price)
                               VALUES (%s,%s,%s) RETURNING id""",
                            (user["company_id"], request.form["name"].strip(),
                             dec(request.form.get("selling_price"), "price")))
                rid = cur.fetchone()[0]
                for line in parse_lines(request.form):
                    validate_company_refs(cur, user, [line["item_id"]])
                    cur.execute("INSERT INTO recipe_items (recipe_id,item_id,qty) VALUES (%s,%s,%s)",
                                (rid, line["item_id"], dec(line["qty"], "qty")))
                note = "Recipe save ho gayi"
            elif key == "loyalty":
                cid = int(request.form["customer_id"])
                validate_company_refs(cur, user, customer_id=cid)
                cur.execute("""INSERT INTO loyalty_members
                               (company_id,department_id,points)
                               VALUES (%s,%s,%s)""",
                            (user["company_id"], cid, int(request.form.get("points") or 0)))
                cur.execute("""UPDATE departments
                               SET loyalty_points=COALESCE(loyalty_points,0)+%s
                               WHERE id=%s AND company_id=%s""",
                            (int(request.form.get("points") or 0), cid,
                             user["company_id"]))
                note = "Points add ho gaye"
            elif key == "aggregator_orders":
                cur.execute("""INSERT INTO aggregator_orders
                               (company_id,platform,order_no,amount,status)
                               VALUES (%s,%s,%s,%s,%s)""",
                            (user["company_id"], request.form.get("platform", "SWIGGY"),
                             request.form.get("order_no", "").strip(),
                             dec(request.form.get("amount"), "amount"),
                             request.form.get("status", "NEW")))
                note = "Order save ho gaya"
            elif key == "whatsapp_reports":
                cur.execute("""INSERT INTO message_queue (company_id,recipient,message)
                               VALUES (%s,%s,%s)""",
                            (user["company_id"], request.form.get("recipient", "").strip(),
                             request.form.get("message", "").strip()))
                note = "Message queue mein gaya (provider connect hone par jayega)"
            elif key == "ai_invoice_scan":
                cur.execute("""INSERT INTO invoice_scan_drafts
                               (company_id,supplier_name,invoice_no,amount,raw_text,created_by)
                               VALUES (%s,%s,%s,%s,%s,%s)""",
                            (user["company_id"], request.form.get("supplier_name", "").strip(),
                             request.form.get("invoice_no", "").strip(),
                             dec(request.form.get("amount"), "amount"),
                             request.form.get("raw_text", "").strip(), user["id"]))
                note = "Scan draft save ho gaya — GRN banane se pehle check karo"
            audit(cur, user, "CREATE", key, None, note)
            conn.commit(); flash(note or "Saved")
        except (ValueError, TypeError, KeyError) as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("retail.hidden_feature", key=key))
    items = store_items(cur, user["company_id"])
    if key == "recipe_costing":
        cur.execute("""SELECT r.name,r.selling_price,
                              COALESCE(SUM(ri.qty*COALESCE(i.purchase_price,0)),0)
                       FROM recipes r LEFT JOIN recipe_items ri ON ri.recipe_id=r.id
                       LEFT JOIN items i ON i.id=ri.item_id
                       WHERE r.company_id=%s AND r.is_active=TRUE
                       GROUP BY r.id,r.name,r.selling_price ORDER BY r.name""",
                    (user["company_id"],))
        rows = [{"Recipe": r[0], "Selling": float(r[1] or 0),
                 "Plate Cost": float(r[2] or 0),
                 "Margin": float((r[1] or 0) - (r[2] or 0))} for r in cur.fetchall()]
    elif key == "qr_menu":
        rows = [{"Item": i["name"], "Price": i["selling_price"], "Category": i["category"]}
                for i in items if i["selling_price"]]
    elif key == "expiry_alerts":
        cur.execute("""SELECT i.name,sb.batch_no,sb.expiry_date,sb.qty FROM stock_batches sb
                       JOIN items i ON i.id=sb.item_id
                       WHERE sb.company_id=%s AND sb.expiry_date IS NOT NULL
                         AND sb.expiry_date <= CURRENT_DATE + INTERVAL '30 days'
                       ORDER BY sb.expiry_date""", (user["company_id"],))
        rows = [{"Item": r[0], "Batch": r[1] or "-", "Expiry": str(r[2]),
                 "Qty": float(r[3] or 0)} for r in cur.fetchall()]
    elif key == "smart_reorder":
        rows = [{"Item": i["name"], "Stock": i["stock"], "Reorder Min": i["reorder_min"],
                 "Suggest Order": max(i["reorder_min"] * 2 - i["stock"], 0)}
                for i in items if i["reorder_min"] and i["stock"] <= i["reorder_min"]]
    elif key == "loyalty":
        cur.execute("""SELECT name,COALESCE(loyalty_points,0) FROM departments
                       WHERE company_id=%s AND is_active=TRUE
                       ORDER BY loyalty_points DESC""",
                    (user["company_id"],))
        rows = [{"Department (Customer)": r[0], "Points": r[1]}
                for r in cur.fetchall()]
    elif key == "aggregator_orders":
        cur.execute("""SELECT platform,order_no,amount,status,order_date
                       FROM aggregator_orders WHERE company_id=%s ORDER BY id DESC LIMIT 50""",
                    (user["company_id"],))
        rows = [{"Platform": r[0], "Order": r[1], "Amount": float(r[2] or 0),
                 "Status": r[3], "Date": str(r[4])} for r in cur.fetchall()]
    elif key == "whatsapp_reports":
        cur.execute("""SELECT recipient,message,status,created_at FROM message_queue
                       WHERE company_id=%s ORDER BY id DESC LIMIT 50""",
                    (user["company_id"],))
        rows = [{"To": r[0], "Message": r[1], "Status": r[2], "At": str(r[3])}
                for r in cur.fetchall()]
    elif key == "ai_invoice_scan":
        cur.execute("""SELECT supplier_name,invoice_no,amount,status,created_at
                       FROM invoice_scan_drafts WHERE company_id=%s ORDER BY id DESC LIMIT 50""",
                    (user["company_id"],))
        rows = [{"Supplier": r[0], "Invoice": r[1], "Amount": float(r[2] or 0),
                 "Status": r[3], "At": str(r[4])} for r in cur.fetchall()]
    elif key in ("e_invoice", "multi_outlet"):
        cur.execute("""SELECT bill_no,bill_date,total_amount,gst_amount FROM sales_bills
                       WHERE company_id=%s AND status='FINAL' ORDER BY id DESC LIMIT 50""",
                    (user["company_id"],))
        rows = [{"Bill": r[0], "Date": str(r[1]), "Total": float(r[2] or 0),
                 "GST": float(r[3] or 0)} for r in cur.fetchall()]
    cur.execute("""SELECT id,name FROM departments WHERE company_id=%s
                   AND is_active=TRUE AND LOWER(name)<>'store' ORDER BY name""",
                (user["company_id"],))
    customers = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
    cur.close(); conn.close()
    return render_template("retail_hidden.html", key=key, title=HIDDEN_FEATURES[key],
                           rows=rows, items=items, customers=customers)
