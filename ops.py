"""OPS module — Table Billing + KOT, split/merge bill, cashier shift,
Purchase Order flow, multi-godown transfer, stock audit, approvals,
recipe auto-deduct aur scanner-grade Code128 barcode.

Schema v6 (db.py) pehle se ready hai; ye module sirf DB+backend+UI hai.
Har query company_id isolation follow karti hai, module switches
pro_common.require se check hote hain, aur har badlaav audit_log mein jata hai.
"""
import json
import math
from datetime import date, datetime
from decimal import Decimal

from flask import (Blueprint, flash, redirect, render_template, request,
                   url_for)

from db import get_db, next_master_code, resolve_master_code
from pro_common import audit, dec, money, require, rows_to_dicts
from ui_helpers import friendly_error

bp = Blueprint("ops", __name__)

KOT_STATUSES = ("OPEN", "PREPARING", "READY", "SERVED", "CANCELLED")
# Aage badhna allowed, peeche nahi; cancel sirf shuru ke stages mein.
KOT_NEXT = {
    "OPEN": ("PREPARING", "READY", "SERVED", "CANCELLED"),
    "PREPARING": ("READY", "SERVED", "CANCELLED"),
    "READY": ("SERVED",),
    "SERVED": (),
    "CANCELLED": (),
}
OPEN_BILL_STATUSES = ("OPEN", "HOLD")
# Isse zyada discount (%) ho to admin approval lagega.
DISCOUNT_APPROVAL_THRESHOLD = Decimal("10")


# --------------------------------------------------------------------------
# Pure helpers (DB ke bina test hote hain)
# --------------------------------------------------------------------------
def calculate_totals(lines):
    """Line-wise gross/discount/GST + rupee round-off (retail style)."""
    normalized, gross_t, disc_t, gst_t = [], Decimal("0"), Decimal("0"), Decimal("0")
    for line in lines:
        qty = dec(line.get("qty"), "quantity")
        rate = dec(line.get("rate"), "rate")
        disc_pct = dec(line.get("discount_percent"), "discount")
        tax_pct = dec(line.get("tax_percent"), "GST")
        if qty <= 0 or rate < 0:
            raise ValueError("Quantity must be positive and rate cannot be negative")
        if not (0 <= disc_pct <= 100 and 0 <= tax_pct <= 100):
            raise ValueError("Discount and GST must be between 0–100%")
        gross = money(qty * rate)
        discount = money(gross * disc_pct / Decimal("100"))
        taxable = gross - discount
        tax = money(taxable * tax_pct / Decimal("100"))
        gross_t += gross; disc_t += discount; gst_t += tax
        normalized.append({**line, "qty": qty, "rate": rate,
                           "discount_percent": disc_pct, "tax_percent": tax_pct,
                           "gross": gross, "discount_amount": discount,
                           "tax_amount": tax, "line_total": taxable + tax})
    subtotal = gross_t - disc_t + gst_t
    rounded = subtotal.quantize(Decimal("1"))
    return {"items": normalized, "gross_amount": money(gross_t),
            "discount_amount": money(disc_t), "gst_amount": money(gst_t),
            "round_off": money(rounded - subtotal),
            "total_amount": money(rounded)}


def split_bill_totals(lines, selected_ids):
    """Bill split ka pure hisaab: (bache hue bill ke totals, naye bill ke totals).

    lines: dicts jinke paas 'id' (sales_bill_items.id) ho. selected_ids woh
    lines hain jo naye bill mein jayengi. Saari ya koi bhi nahi — dono galat.
    """
    selected = {int(i) for i in selected_ids}
    if not selected:
        raise ValueError("Select at least one item to split")
    chosen = [l for l in lines if int(l["id"]) in selected]
    remaining = [l for l in lines if int(l["id"]) not in selected]
    if len(chosen) != len(selected):
        raise ValueError("The selected item is not on this bill")
    if not remaining:
        raise ValueError("You cannot split all items — leave something on the original bill")
    return calculate_totals(remaining), calculate_totals(chosen)


def suggested_po_qty(stock, reorder_min, reorder_max, usage_30d):
    """Reorder suggestion: max level tak bharo, ya 30 din usage ka buffer."""
    stock, rmin = dec(stock), dec(reorder_min)
    rmax, usage = dec(reorder_max), dec(usage_30d)
    target = rmax if rmax > 0 else max(rmin * 2, usage)
    need = target - stock
    if need <= 0:
        need = max(rmin - stock, Decimal("0"))
    return Decimal(math.ceil(need)) if need > 0 else Decimal("0")


# --------------------------------------------------------------------------
# Code128 barcode — pure Python, koi bahari library nahi.
# Encoding table: har code value (0-106) ke bar/space widths.
# Har pattern ka total 11 modules hai (stop = 13).
# --------------------------------------------------------------------------
CODE128_PATTERNS = (
    "212222", "222122", "222221", "121223", "121322", "131222", "122213",
    "122312", "132212", "221213", "221312", "231212", "112232", "122132",
    "122231", "113222", "123122", "123221", "223211", "221132", "221231",
    "213212", "223112", "312131", "311222", "321122", "321221", "312212",
    "322112", "322211", "212123", "212321", "232121", "111323", "131123",
    "131321", "112313", "132113", "132311", "211313", "231113", "231311",
    "112133", "112331", "132131", "113123", "113321", "133121", "313121",
    "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111",
    "111224", "111422", "121124", "121421", "141122", "141221", "112214",
    "112412", "122114", "122411", "142112", "142211", "241211", "221114",
    "413111", "241112", "134111", "111242", "121142", "121241", "114212",
    "124112", "124211", "411212", "421112", "421211", "212141", "214121",
    "412121", "111143", "111341", "131141", "114113", "114311", "411113",
    "411311", "113141", "114131", "311141", "411131", "211412", "211214",
    "211232", "2331112",
)
_START_B, _START_C, _STOP = 104, 105, 106
_CODE_C_IN_B, _CODE_B_IN_C = 99, 100


def _digit_run(text, i):
    n = 0
    while i + n < len(text) and text[i + n].isdigit():
        n += 1
    return n


def code128_encode(text):
    """Text ko Code128 code values mein badlo: [start, data..., checksum, stop].

    Subset B (printable ASCII) + lambe digit runs ke liye subset C
    (do digit ek code mein) — scanner ke liye compact aur sahi.
    """
    text = str(text or "").strip()
    if not text:
        raise ValueError("Barcode code is empty")
    for ch in text:
        if not (32 <= ord(ch) <= 126):
            raise ValueError(f"This character cannot be used in a barcode: {ch!r}")
    values = []
    i = 0
    # Shuruaat: 4+ digit ya sirf digit (even) ho to seedha subset C.
    if _digit_run(text, 0) >= 4 or (text.isdigit() and len(text) % 2 == 0
                                     and len(text) >= 2):
        values.append(_START_C)
        mode = "C"
    else:
        values.append(_START_B)
        mode = "B"
    while i < len(text):
        if mode == "C":
            if _digit_run(text, i) >= 2:
                values.append(int(text[i:i + 2]))
                i += 2
            else:
                values.append(_CODE_B_IN_C)
                mode = "B"
        else:
            run = _digit_run(text, i)
            # 4+ digit aage hain to C mein jao; odd run ka pehla digit B mein.
            if run >= 4:
                if run % 2 == 1:
                    values.append(ord(text[i]) - 32)
                    i += 1
                values.append(_CODE_C_IN_B)
                mode = "C"
            else:
                values.append(ord(text[i]) - 32)
                i += 1
    checksum = (values[0] + sum(pos * v for pos, v in enumerate(values[1:], 1))) % 103
    values.append(checksum)
    values.append(_STOP)
    return values


def code128_svg(text, module_width=2, height=64, quiet=10):
    """Scanner-grade SVG: quiet zone dono taraf, kaale bars safed par."""
    values = code128_encode(text)
    widths = []
    for v in values:
        widths.extend(int(d) for d in CODE128_PATTERNS[v])
    total_modules = quiet * 2 + sum(widths)
    width_px = total_modules * module_width
    rects, x, is_bar = [], quiet * module_width, True
    for w in widths:
        if is_bar:
            rects.append(f'<rect x="{x}" y="0" width="{w * module_width}" '
                         f'height="{height}" fill="#000"/>')
        x += w * module_width
        is_bar = not is_bar
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_px}" '
            f'height="{height}" viewBox="0 0 {width_px} {height}" '
            f'role="img" aria-label="Barcode {text}">'
            f'<rect width="{width_px}" height="{height}" fill="#fff"/>'
            + "".join(rects) + "</svg>")


# --------------------------------------------------------------------------
# DB helpers
# --------------------------------------------------------------------------
def _guard(module=None, roles=("admin", "store")):
    """User ya None; None ho to caller login par bhejega."""
    return require(roles=roles, module=module)


def _login():
    return redirect(url_for("login_page"))


def _fetch(cur, sql, params):
    cur.execute(sql, params)
    return rows_to_dicts(cur)


def _one(cur, sql, params):
    rows = _fetch(cur, sql, params)
    return rows[0] if rows else None


def _main_godown(cur, user):
    """Main godown pakka karo + pehli baar main stock se seed karo."""
    cur.execute("""INSERT INTO godowns (company_id,name,is_main)
                   VALUES (%s,'Main Store',TRUE) ON CONFLICT DO NOTHING""",
                (user["company_id"],))
    cur.execute("""SELECT id FROM godowns WHERE company_id=%s AND is_main=TRUE
                   ORDER BY id LIMIT 1""", (user["company_id"],))
    row = cur.fetchone()
    if not row:
        cur.execute("""SELECT id FROM godowns WHERE company_id=%s
                       ORDER BY id LIMIT 1""", (user["company_id"],))
        row = cur.fetchone()
    godown_id = row[0]
    # Jo items godown_stock mein nahi hain, unka current main stock seed karo
    # (pehli baar sync; uske baad move_stock delta sync karta hai).
    cur.execute("""INSERT INTO godown_stock (company_id,godown_id,item_id,qty)
                   SELECT s.company_id,%s,s.item_id,s.qty FROM stock s
                   WHERE s.company_id=%s
                   ON CONFLICT (company_id,godown_id,item_id) DO NOTHING""",
                (godown_id, user["company_id"]))
    return godown_id


def _godown_delta(cur, user, godown_id, item_id, delta):
    cur.execute("""INSERT INTO godown_stock (company_id,godown_id,item_id,qty)
                   VALUES (%s,%s,%s,%s)
                   ON CONFLICT (company_id,godown_id,item_id)
                   DO UPDATE SET qty=godown_stock.qty+EXCLUDED.qty,
                                 updated_at=NOW()
                   RETURNING qty""",
                (user["company_id"], godown_id, item_id, delta))
    return Decimal(str(cur.fetchone()[0] or 0))


def move_stock(cur, user, item_id, qty_change, ref_type, ref_id, remarks,
               department_id=None, sync_godown=True):
    """Main stock badlo + ledger entry (retail.move_stock jaisa, apna helper).

    Main godown_stock bhi saath sync hota hai taaki godown view sahi rahe.
    Returns (new_balance, warning_or_None). Negative stock par warning,
    rok nahi (restaurant mein bill rukna nahi chahiye).
    """
    qty_change = dec(qty_change)
    # Godown seed stock badalne se PEHLE karo, warna pehli baar delta
    # double-count ho jayega (seed naye stock par + phir delta).
    main_godown_id = _main_godown(cur, user) if sync_godown else None
    cur.execute("""INSERT INTO stock (company_id,item_id,qty) VALUES (%s,%s,0)
                   ON CONFLICT (company_id,item_id) DO NOTHING""",
                (user["company_id"], item_id))
    cur.execute("""SELECT qty FROM stock WHERE company_id=%s AND item_id=%s
                   FOR UPDATE""", (user["company_id"], item_id))
    current = Decimal(str(cur.fetchone()[0] or 0))
    new_qty = current + qty_change
    warning = None
    if new_qty < 0:
        cur.execute("SELECT name FROM items WHERE id=%s AND company_id=%s",
                    (item_id, user["company_id"]))
        row = cur.fetchone()
        warning = (f"⚠️ Low stock: {row[0] if row else item_id} stock is now "
                   f"{new_qty} (negative). Check GRN/Opening stock.")
    cur.execute("""UPDATE stock SET qty=%s, updated_at=NOW()
                   WHERE company_id=%s AND item_id=%s""",
                (new_qty, user["company_id"], item_id))
    cur.execute("""INSERT INTO stock_ledger
                   (company_id,item_id,ref_type,ref_id,department_id,
                    qty_change,balance_after,remarks,created_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (user["company_id"], item_id, ref_type, ref_id, department_id,
                 qty_change, new_qty, str(remarks)[:255], user["id"]))
    if sync_godown:
        _godown_delta(cur, user, main_godown_id, item_id, qty_change)
    return new_qty, warning


def _check_items(cur, user, item_ids):
    ids = sorted({int(i) for i in item_ids if i})
    if not ids:
        return
    cur.execute("""SELECT id FROM items WHERE company_id=%s AND is_active=TRUE
                   AND id=ANY(%s)""", (user["company_id"], ids))
    if {r[0] for r in cur.fetchall()} != set(ids):
        raise ValueError("An item does not belong to this company or is inactive")


def _items(cur, user):
    return _fetch(cur, """SELECT i.id,i.name,i.unit,COALESCE(i.selling_price,0) AS selling_price,
                          COALESCE(i.purchase_price,0) AS purchase_price,
                          COALESCE(i.gst_percent,0) AS gst_percent,
                          COALESCE(i.reorder_min,0) AS reorder_min,
                          COALESCE(s.qty,0) AS stock, i.barcode
                   FROM items i LEFT JOIN stock s
                     ON s.item_id=i.id AND s.company_id=%s
                   WHERE i.company_id=%s AND i.is_active=TRUE
                   ORDER BY i.name""", (user["company_id"], user["company_id"]))


def _open_session(cur, user):
    return _one(cur, """SELECT * FROM cashier_sessions
                        WHERE company_id=%s AND user_id=%s AND status='OPEN'
                        ORDER BY id DESC LIMIT 1""",
                (user["company_id"], user["id"]))


def _bill_lines(cur, bill_id):
    return _fetch(cur, """SELECT sbi.*, COALESCE(i.name, k.name, 'Recipe item') AS name,
                          i.unit
                   FROM sales_bill_items sbi
                   LEFT JOIN items i ON i.id=sbi.item_id
                   LEFT JOIN sales_bills b ON b.id=sbi.bill_id
                   LEFT JOIN LATERAL (
                       SELECT name FROM kot_items
                       WHERE kot_id=b.kot_id AND recipe_id IS NOT NULL
                         AND rate=sbi.rate AND qty=sbi.qty
                       ORDER BY id LIMIT 1) k ON sbi.item_id IS NULL
                   WHERE sbi.bill_id=%s ORDER BY sbi.id""", (bill_id,))


def _recalc_bill(cur, user, bill_id):
    """Bill items se totals dobara calculate karke sales_bills update karo."""
    lines = _bill_lines(cur, bill_id)
    if not lines:
        totals = {"gross_amount": Decimal("0"), "discount_amount": Decimal("0"),
                  "gst_amount": Decimal("0"), "round_off": Decimal("0"),
                  "total_amount": Decimal("0"), "items": []}
    else:
        totals = calculate_totals(lines)
        for line in totals["items"]:
            cur.execute("""UPDATE sales_bill_items SET discount_amount=%s,
                           tax_amount=%s, line_total=%s WHERE id=%s""",
                        (line["discount_amount"], line["tax_amount"],
                         line["line_total"], line["id"]))
    cur.execute("""SELECT COALESCE(coupon_discount,0) FROM sales_bills
                   WHERE id=%s AND company_id=%s""", (bill_id, user["company_id"]))
    coupon = Decimal(str(cur.fetchone()[0] or 0))
    total = money(max(totals["total_amount"] - coupon, Decimal("0")))
    cur.execute("""UPDATE sales_bills SET gross_amount=%s, discount_amount=%s,
                   gst_amount=%s, round_off=%s, total_amount=%s
                   WHERE id=%s AND company_id=%s""",
                (totals["gross_amount"], totals["discount_amount"],
                 totals["gst_amount"], totals["round_off"], total,
                 bill_id, user["company_id"]))
    totals["total_amount"] = total
    return totals


def _paid_amount(cur, user, bill_id):
    cur.execute("""SELECT COALESCE(SUM(amount),0) FROM bill_payments
                   WHERE company_id=%s AND bill_id=%s""",
                (user["company_id"], bill_id))
    return Decimal(str(cur.fetchone()[0] or 0))


def _refresh_table_status(cur, user, table_id):
    """Table status live haalat se sync karo: BILLING > OCCUPIED > FREE."""
    if not table_id:
        return
    cur.execute("""SELECT
        (SELECT COUNT(*) FROM sales_bills WHERE company_id=%s AND table_id=%s
           AND status=ANY(%s)),
        (SELECT COUNT(*) FROM kot_orders WHERE company_id=%s AND table_id=%s
           AND status IN ('OPEN','PREPARING','READY'))""",
                (user["company_id"], table_id, list(OPEN_BILL_STATUSES),
                 user["company_id"], table_id))
    open_bills, open_kots = cur.fetchone()
    status = "BILLING" if open_bills else ("OCCUPIED" if open_kots else "FREE")
    cur.execute("""UPDATE dining_tables SET status=%s
                   WHERE id=%s AND company_id=%s""",
                (status, table_id, user["company_id"]))


def _create_approval(cur, user, approval_type, entity, entity_id, title,
                     details, amount=0):
    cur.execute("""INSERT INTO approvals
                   (company_id,approval_type,entity,entity_id,title,details,
                    amount,requested_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (user["company_id"], approval_type, entity, entity_id,
                 title[:200], details, money(amount), user["id"]))
    approval_id = cur.fetchone()[0]
    audit(cur, user, "APPROVAL_REQUEST", entity, entity_id, title)
    return approval_id


# --------------------------------------------------------------------------
# Tables + KOT
# --------------------------------------------------------------------------
@bp.route("/ops/tables", methods=["GET", "POST"])
def ops_tables():
    # Table Master gehri setting hai — sirf admin/owner.
    user = _guard(module="kot_tables", roles=("admin",))
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            action = request.form.get("action", "add")
            name = request.form.get("name", "").strip()
            seats = int(request.form.get("seats") or 4)
            area = request.form.get("area", "").strip() or None
            if action == "add":
                if not name:
                    raise ValueError("Enter a table name")
                code = resolve_master_code(cur, "dining_tables",
                                           user["company_id"],
                                           request.form.get("code", ""))
                cur.execute("""INSERT INTO dining_tables (company_id,code,name,seats,area)
                               VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                            (user["company_id"], code, name, seats, area))
                audit(cur, user, "CREATE", "dining_tables", cur.fetchone()[0], name)
                flash(f"Table '{name}' created ✅")
            elif action == "edit":
                table_id = int(request.form["table_id"])
                if not name:
                    raise ValueError("Enter a table name")
                cur.execute("""UPDATE dining_tables SET name=%s,seats=%s,area=%s,
                               is_active=%s WHERE id=%s AND company_id=%s""",
                            (name, seats, area,
                             request.form.get("is_active") == "1",
                             table_id, user["company_id"]))
                if cur.rowcount == 0:
                    raise ValueError("Table not found")
                audit(cur, user, "UPDATE", "dining_tables", table_id, name)
                flash("Table updated ✅")
            elif action == "free":
                table_id = int(request.form["table_id"])
                _refresh_table_status(cur, user, table_id)
                flash("Table status refreshed from live state")
            else:
                raise ValueError("Invalid action")
            conn.commit()
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("ops.ops_tables"))
    tables = _fetch(cur, """SELECT t.*,
        (SELECT COUNT(*) FROM kot_orders k WHERE k.company_id=t.company_id
           AND k.table_id=t.id AND k.status IN ('OPEN','PREPARING','READY')) AS open_kots,
        (SELECT COALESCE(SUM(b.total_amount),0) FROM sales_bills b
           WHERE b.company_id=t.company_id AND b.table_id=t.id
             AND b.status=ANY(%s)) AS open_amount,
        (SELECT COUNT(*) FROM sales_bills b
           WHERE b.company_id=t.company_id AND b.table_id=t.id
             AND b.status=ANY(%s)) AS open_bills
        FROM dining_tables t WHERE t.company_id=%s
        ORDER BY t.area NULLS LAST, t.name""",
                    (list(OPEN_BILL_STATUSES), list(OPEN_BILL_STATUSES),
                     user["company_id"]))
    for t in tables:
        # Live status: open bill hai to BILLING, open KOT hai to OCCUPIED.
        if t["open_bills"]:
            t["live_status"] = "BILLING"
        elif t["open_kots"]:
            t["live_status"] = "OCCUPIED"
        else:
            t["live_status"] = "FREE"
    cur.close(); conn.close()
    conn = get_db(); cur = conn.cursor()
    nxt = next_master_code(cur, "dining_tables", user["company_id"])
    cur.close(); conn.close()
    return render_template("ops_tables.html", tables=tables, user=user,
                           next_code=nxt)


@bp.route("/ops/kot", methods=["GET", "POST"])
def ops_kot():
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            table_id = request.form.get("table_id") or None
            department_id = request.form.get("department_id") or None
            order_type = request.form.get("order_type", "DINE_IN").upper()
            if order_type not in ("DINE_IN", "TAKEAWAY", "DELIVERY"):
                raise ValueError("Select a valid order type")
            if table_id:
                table_id = int(table_id)
                if not _one(cur, """SELECT id FROM dining_tables
                                    WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                            (table_id, user["company_id"])):
                    raise ValueError("Table does not belong to this company")
            if department_id:
                department_id = int(department_id)
                if not _one(cur, """SELECT id FROM departments
                                    WHERE id=%s AND company_id=%s""",
                            (department_id, user["company_id"])):
                    raise ValueError("Department does not belong to this company")
            item_ids = request.form.getlist("item_id")
            recipe_ids = request.form.getlist("recipe_id")
            qtys = request.form.getlist("qty")
            rates = request.form.getlist("rate")
            lines = []
            for i in range(max(len(item_ids), len(recipe_ids))):
                item_id = item_ids[i] if i < len(item_ids) else ""
                recipe_id = recipe_ids[i] if i < len(recipe_ids) else ""
                if not item_id and not recipe_id:
                    continue
                qty = dec(qtys[i] if i < len(qtys) else "", "qty")
                if qty <= 0:
                    raise ValueError("Qty on every line must be positive")
                rate_raw = rates[i] if i < len(rates) else ""
                if recipe_id:
                    recipe = _one(cur, """SELECT id,name,selling_price FROM recipes
                                          WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                                  (int(recipe_id), user["company_id"]))
                    if not recipe:
                        raise ValueError("Recipe does not belong to this company")
                    rate = dec(rate_raw, "rate", str(recipe["selling_price"] or 0)) \
                        if rate_raw else Decimal(str(recipe["selling_price"] or 0))
                    lines.append({"item_id": None, "recipe_id": recipe["id"],
                                  "name": recipe["name"], "qty": qty, "rate": rate})
                else:
                    item = _one(cur, """SELECT id,name,selling_price FROM items
                                        WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                                (int(item_id), user["company_id"]))
                    if not item:
                        raise ValueError("Item does not belong to this company")
                    rate = dec(rate_raw, "rate") if rate_raw else \
                        Decimal(str(item["selling_price"] or 0))
                    lines.append({"item_id": item["id"], "recipe_id": None,
                                  "name": item["name"], "qty": qty, "rate": rate})
            if not lines:
                raise ValueError("Add at least one item/recipe to the KOT")
            cur.execute("""INSERT INTO kot_orders
                           (company_id,table_id,department_id,order_type,remarks,created_by)
                           VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (user["company_id"], table_id, department_id, order_type,
                         request.form.get("remarks", "").strip() or None, user["id"]))
            kot_id = cur.fetchone()[0]
            cur.execute("UPDATE kot_orders SET kot_no=%s WHERE id=%s",
                        (f"KOT-{kot_id:05d}", kot_id))
            for line in lines:
                cur.execute("""INSERT INTO kot_items (kot_id,item_id,recipe_id,name,qty,rate)
                               VALUES (%s,%s,%s,%s,%s,%s)""",
                            (kot_id, line["item_id"], line["recipe_id"],
                             line["name"], line["qty"], line["rate"]))
            if table_id:
                _refresh_table_status(cur, user, table_id)
            audit(cur, user, "CREATE", "kot_orders", kot_id,
                  f"{order_type} {len(lines)} lines")
            conn.commit()
            flash(f"KOT-{kot_id:05d} created 🍽️ Send it to the kitchen.")
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("ops.ops_kot"))
    status_filter = request.args.get("status", "").upper()
    params = [user["company_id"]]
    where = "k.company_id=%s"
    if status_filter in KOT_STATUSES:
        where += " AND k.status=%s"; params.append(status_filter)
    kots = _fetch(cur, f"""SELECT k.*, t.name AS table_name, d.name AS department_name,
                           COALESCE(u.full_name,u.user_id) AS created_name
                    FROM kot_orders k
                    LEFT JOIN dining_tables t ON t.id=k.table_id
                    LEFT JOIN departments d ON d.id=k.department_id
                    LEFT JOIN users u ON u.id=k.created_by
                    WHERE {where} ORDER BY k.id DESC LIMIT 100""", params)
    for kot in kots:
        kot["items"] = _fetch(cur, "SELECT * FROM kot_items WHERE kot_id=%s ORDER BY id",
                              (kot["id"],))
        kot["total"] = sum(Decimal(str(i["qty"])) * Decimal(str(i["rate"]))
                           for i in kot["items"])
        kot["next_statuses"] = KOT_NEXT.get(kot["status"], ())
    tables = _fetch(cur, """SELECT id,name,status FROM dining_tables
                            WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                    (user["company_id"],))
    departments = _fetch(cur, """SELECT id,name FROM departments
                                 WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                         (user["company_id"],))
    recipes = _fetch(cur, """SELECT id,name,selling_price FROM recipes
                             WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                     (user["company_id"],))
    items = _items(cur, user)
    cur.close(); conn.close()
    return render_template("ops_kot.html", kots=kots, tables=tables,
                           departments=departments, recipes=recipes, items=items,
                           statuses=KOT_STATUSES, status_filter=status_filter,
                           user=user)


@bp.route("/ops/kot/<int:kot_id>/status", methods=["POST"])
def ops_kot_status(kot_id):
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    try:
        new_status = request.form.get("status", "").upper()
        kot = _one(cur, """SELECT * FROM kot_orders WHERE id=%s AND company_id=%s
                           FOR UPDATE""", (kot_id, user["company_id"]))
        if not kot:
            raise ValueError("KOT not found")
        if new_status not in KOT_NEXT.get(kot["status"], ()):
            raise ValueError(f"KOT cannot move from {kot['status']} to {new_status}")
        cur.execute("""UPDATE kot_orders SET status=%s, updated_at=NOW()
                       WHERE id=%s AND company_id=%s""",
                    (new_status, kot_id, user["company_id"]))
        cur.execute("UPDATE kot_items SET status=%s WHERE kot_id=%s",
                    ("CANCELLED" if new_status == "CANCELLED" else new_status, kot_id))
        _refresh_table_status(cur, user, kot["table_id"])
        audit(cur, user, "STATUS", "kot_orders", kot_id, new_status)
        conn.commit(); flash(f"KOT marked {new_status} ✅")
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_kot"))


@bp.route("/ops/kot/<int:kot_id>/bill", methods=["POST"])
def ops_kot_bill(kot_id):
    """KOT se sales bill: recipe ke ingredients + item stock auto-deduct."""
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    try:
        kot = _one(cur, """SELECT * FROM kot_orders WHERE id=%s AND company_id=%s
                           FOR UPDATE""", (kot_id, user["company_id"]))
        if not kot:
            raise ValueError("KOT not found")
        if kot["bill_id"]:
            flash("A bill already exists for this KOT — see the billing page")
            cur.close(); conn.close()
            return redirect(url_for("ops.ops_billing"))
        if kot["status"] == "CANCELLED":
            raise ValueError("A bill cannot be made for a cancelled KOT")
        kot_items = _fetch(cur, "SELECT * FROM kot_items WHERE kot_id=%s ORDER BY id",
                           (kot_id,))
        if not kot_items:
            raise ValueError("KOT is empty")
        lines, deductions = [], []  # (item_id, qty, ref_type, remarks)
        for ki in kot_items:
            qty, rate = Decimal(str(ki["qty"])), Decimal(str(ki["rate"] or 0))
            if ki["recipe_id"]:
                recipe = _one(cur, """SELECT id,name FROM recipes
                                      WHERE id=%s AND company_id=%s""",
                              (ki["recipe_id"], user["company_id"]))
                if not recipe:
                    raise ValueError("Recipe does not belong to this company")
                lines.append({"item_id": None, "qty": qty, "rate": rate,
                              "discount_percent": 0, "tax_percent": 0})
                ingredients = _fetch(cur, """SELECT ri.item_id, ri.qty, i.name
                    FROM recipe_items ri JOIN items i ON i.id=ri.item_id
                    WHERE ri.recipe_id=%s AND i.company_id=%s""",
                    (ki["recipe_id"], user["company_id"]))
                for ing in ingredients:
                    deductions.append((ing["item_id"],
                                       Decimal(str(ing["qty"])) * qty,
                                       "RECIPE", f"{recipe['name']} x{qty} (KOT {kot_id})"))
            else:
                item = _one(cur, """SELECT id,name,gst_percent FROM items
                                    WHERE id=%s AND company_id=%s""",
                            (ki["item_id"], user["company_id"]))
                if not item:
                    raise ValueError("Item does not belong to this company")
                lines.append({"item_id": item["id"], "qty": qty, "rate": rate,
                              "discount_percent": 0,
                              "tax_percent": item["gst_percent"] or 0})
                deductions.append((item["id"], qty, "KOT_BILL",
                                   f"{item['name']} (KOT {kot_id})"))
        totals = calculate_totals(lines)
        session_row = _open_session(cur, user)
        cur.execute("""INSERT INTO sales_bills
                       (company_id,bill_type,customer_name,status,gross_amount,
                        discount_amount,gst_amount,round_off,total_amount,
                        tender_mode,table_id,kot_id,session_id,remarks,created_by)
                       VALUES (%s,'SALE',%s,'OPEN',%s,%s,%s,%s,%s,'CASH',%s,%s,%s,%s,%s)
                       RETURNING id""",
                    (user["company_id"],
                     request.form.get("customer_name", "").strip() or None,
                     totals["gross_amount"], totals["discount_amount"],
                     totals["gst_amount"], totals["round_off"],
                     totals["total_amount"], kot["table_id"], kot_id,
                     session_row["id"] if session_row else None,
                     f"KOT {kot.get('kot_no') or kot_id}", user["id"]))
        bill_id = cur.fetchone()[0]
        cur.execute("UPDATE sales_bills SET bill_no=%s WHERE id=%s",
                    (f"SAL-{bill_id:05d}", bill_id))
        for line in totals["items"]:
            cur.execute("""INSERT INTO sales_bill_items
                           (bill_id,item_id,qty,rate,discount_percent,tax_percent,
                            discount_amount,tax_amount,line_total)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (bill_id, line["item_id"], line["qty"], line["rate"],
                         line["discount_percent"], line["tax_percent"],
                         line["discount_amount"], line["tax_amount"],
                         line["line_total"]))
        warnings = []
        for item_id, qty, ref_type, remarks in deductions:
            _, warn = move_stock(cur, user, item_id, -qty, ref_type, bill_id, remarks)
            if warn:
                warnings.append(warn)
        cur.execute("""UPDATE kot_orders SET bill_id=%s,
                       status=CASE WHEN status IN ('OPEN','PREPARING','READY')
                                   THEN 'SERVED' ELSE status END,
                       updated_at=NOW() WHERE id=%s AND company_id=%s""",
                    (bill_id, kot_id, user["company_id"]))
        _refresh_table_status(cur, user, kot["table_id"])
        audit(cur, user, "KOT_BILL", "sales_bills", bill_id,
              f"KOT {kot_id} total {totals['total_amount']}")
        conn.commit()
        flash(f"Bill SAL-{bill_id:05d} created: ₹{totals['total_amount']} 🧾 "
              + " ".join(warnings))
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_billing"))


# --------------------------------------------------------------------------
# Billing: open bills, split / merge, split payment, discount approval
# --------------------------------------------------------------------------
def _get_open_bill(cur, user, bill_id):
    bill = _one(cur, """SELECT * FROM sales_bills WHERE id=%s AND company_id=%s
                        FOR UPDATE""", (bill_id, user["company_id"]))
    if not bill:
        raise ValueError("Bill not found")
    if bill["status"] not in OPEN_BILL_STATUSES:
        raise ValueError(f"Bill is {bill['status']} — this works only on an open bill")
    return bill


@bp.route("/ops/billing")
def ops_billing():
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    bills = _fetch(cur, """SELECT b.*, t.name AS table_name,
                           COALESCE(p.paid,0) AS paid
                    FROM sales_bills b
                    LEFT JOIN dining_tables t ON t.id=b.table_id
                    LEFT JOIN (SELECT bill_id, SUM(amount) AS paid
                               FROM bill_payments WHERE company_id=%s
                               GROUP BY bill_id) p ON p.bill_id=b.id
                    WHERE b.company_id=%s
                      AND (b.status=ANY(%s) OR b.bill_date=CURRENT_DATE)
                    ORDER BY (b.status=ANY(%s)) DESC, b.id DESC LIMIT 100""",
                   (user["company_id"], user["company_id"],
                    list(OPEN_BILL_STATUSES), list(OPEN_BILL_STATUSES)))
    open_bills = [b for b in bills if b["status"] in OPEN_BILL_STATUSES]
    for bill in bills:
        bill["balance"] = money(Decimal(str(bill["total_amount"] or 0))
                                - Decimal(str(bill["paid"] or 0)))
        bill["lines"] = _bill_lines(cur, bill["id"]) \
            if bill["status"] in OPEN_BILL_STATUSES else []
        bill["payments"] = _fetch(cur, """SELECT * FROM bill_payments
            WHERE company_id=%s AND bill_id=%s ORDER BY id""",
            (user["company_id"], bill["id"]))
    cur.close(); conn.close()
    return render_template("ops_billing.html", bills=bills,
                           open_bills=open_bills, user=user,
                           tenders=("CASH", "UPI", "CARD", "CREDIT"))


@bp.route("/ops/bill/<int:bill_id>/split", methods=["POST"])
def ops_bill_split(bill_id):
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    try:
        bill = _get_open_bill(cur, user, bill_id)
        if _paid_amount(cur, user, bill_id) > 0:
            raise ValueError("Payment has started — the bill can no longer be split")
        lines = _bill_lines(cur, bill_id)
        selected = request.form.getlist("bill_item_id")
        remaining_totals, split_totals = split_bill_totals(lines, selected)
        cur.execute("""INSERT INTO sales_bills
                       (company_id,bill_type,customer_id,customer_name,status,
                        tender_mode,table_id,kot_id,session_id,split_from,
                        remarks,created_by)
                       VALUES (%s,%s,%s,%s,'OPEN',%s,%s,%s,%s,%s,%s,%s)
                       RETURNING id""",
                    (user["company_id"], bill["bill_type"], bill["customer_id"],
                     bill["customer_name"], bill["tender_mode"], bill["table_id"],
                     bill["kot_id"], bill["session_id"], bill_id,
                     f"Split from {bill.get('bill_no') or bill_id}", user["id"]))
        new_bill_id = cur.fetchone()[0]
        cur.execute("UPDATE sales_bills SET bill_no=%s WHERE id=%s",
                    (f"SAL-{new_bill_id:05d}", new_bill_id))
        cur.execute("""UPDATE sales_bill_items SET bill_id=%s
                       WHERE bill_id=%s AND id=ANY(%s)""",
                    (new_bill_id, bill_id, [int(i) for i in selected]))
        _recalc_bill(cur, user, bill_id)
        _recalc_bill(cur, user, new_bill_id)
        audit(cur, user, "SPLIT", "sales_bills", bill_id,
              f"new bill {new_bill_id} ₹{split_totals['total_amount']}, "
              f"remaining ₹{remaining_totals['total_amount']}")
        conn.commit()
        flash(f"Bill split ✂️ Original ₹{remaining_totals['total_amount']}, "
              f"new SAL-{new_bill_id:05d} ₹{split_totals['total_amount']}")
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_billing"))


@bp.route("/ops/bill/<int:bill_id>/merge", methods=["POST"])
def ops_bill_merge(bill_id):
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    try:
        bill = _get_open_bill(cur, user, bill_id)
        target_id = int(request.form.get("target_bill_id") or 0)
        if target_id == bill_id:
            raise ValueError("A bill cannot be merged into itself")
        target = _get_open_bill(cur, user, target_id)
        if _paid_amount(cur, user, bill_id) > 0:
            raise ValueError("Payment has been made on this bill — it cannot be merged")
        cur.execute("UPDATE sales_bill_items SET bill_id=%s WHERE bill_id=%s",
                    (target_id, bill_id))
        cur.execute("""UPDATE sales_bills SET status='MERGED', merged_into=%s
                       WHERE id=%s AND company_id=%s""",
                    (target_id, bill_id, user["company_id"]))
        totals = _recalc_bill(cur, user, target_id)
        _refresh_table_status(cur, user, bill["table_id"])
        _refresh_table_status(cur, user, target["table_id"])
        audit(cur, user, "MERGE", "sales_bills", bill_id,
              f"merged into bill {target_id}, new total {totals['total_amount']}")
        conn.commit()
        flash(f"Bills merged 🔀 New total ₹{totals['total_amount']}")
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_billing"))


@bp.route("/ops/bill/<int:bill_id>/payment", methods=["POST"])
def ops_bill_payment(bill_id):
    """Split payment: kai tender modes ek saath bill_payments mein."""
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    try:
        bill = _get_open_bill(cur, user, bill_id)
        modes = request.form.getlist("tender_mode")
        amounts = request.form.getlist("amount")
        refs = request.form.getlist("reference")
        payments = []
        for i, mode in enumerate(modes):
            amount = dec(amounts[i] if i < len(amounts) else "", "amount")
            if amount <= 0:
                continue
            payments.append((str(mode).strip().upper()[:60] or "CASH", amount,
                             (refs[i] if i < len(refs) else "").strip() or None))
        if not payments:
            raise ValueError("Enter a payment amount")
        total = Decimal(str(bill["total_amount"] or 0))
        already = _paid_amount(cur, user, bill_id)
        paying = sum(p[1] for p in payments)
        if already + paying > total + Decimal("0.01"):
            raise ValueError(f"Payment is too high — only "
                             f"₹{money(total - already)} is due")
        for mode, amount, ref in payments:
            cur.execute("""INSERT INTO bill_payments
                           (company_id,bill_id,tender_mode,amount,reference,created_by)
                           VALUES (%s,%s,%s,%s,%s,%s)""",
                        (user["company_id"], bill_id, mode, amount, ref, user["id"]))
        paid_now = already + paying
        balance = money(total - paid_now)
        if balance <= 0:
            cur.execute("""UPDATE sales_bills SET status='FINAL', tender_mode=%s,
                           tender_amount=%s, change_amount=0
                           WHERE id=%s AND company_id=%s""",
                        (payments[-1][0], paid_now, bill_id, user["company_id"]))
            _refresh_table_status(cur, user, bill["table_id"])
            flash(f"Bill fully paid ✅ ₹{paid_now}")
        else:
            cur.execute("""UPDATE sales_bills SET tender_mode=%s, tender_amount=%s
                           WHERE id=%s AND company_id=%s""",
                        (payments[-1][0], paid_now, bill_id, user["company_id"]))
            flash(f"₹{paying} received, ₹{balance} still due")
        audit(cur, user, "PAYMENT", "sales_bills", bill_id,
              ", ".join(f"{m} ₹{a}" for m, a, _ in payments))
        conn.commit()
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_billing"))


def _apply_discount(cur, user, bill_id, discount_percent, approved_by=None):
    """Har line par discount % lagakar totals dobara calculate karo."""
    bill = _get_open_bill(cur, user, bill_id)
    if _paid_amount(cur, user, bill_id) > 0:
        raise ValueError("Discount cannot be changed after payment")
    cur.execute("UPDATE sales_bill_items SET discount_percent=%s WHERE bill_id=%s",
                (discount_percent, bill_id))
    totals = _recalc_bill(cur, user, bill_id)
    if approved_by:
        cur.execute("""UPDATE sales_bills SET discount_approved_by=%s
                       WHERE id=%s AND company_id=%s""",
                    (approved_by, bill_id, user["company_id"]))
    audit(cur, user, "DISCOUNT", "sales_bills", bill_id,
          f"{discount_percent}% new total {totals['total_amount']}")
    return totals


@bp.route("/ops/bill/<int:bill_id>/discount-approval", methods=["POST"])
def ops_bill_discount(bill_id):
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    try:
        bill = _get_open_bill(cur, user, bill_id)
        percent = dec(request.form.get("discount_percent"), "discount %")
        if not (0 < percent <= 100):
            raise ValueError("Discount % must be above 0 and up to 100")
        gross = Decimal(str(bill["gross_amount"] or 0))
        amount = money(gross * percent / Decimal("100"))
        if percent <= DISCOUNT_APPROVAL_THRESHOLD or user["role"] == "admin":
            totals = _apply_discount(cur, user, bill_id, percent,
                                     approved_by=user["id"]
                                     if user["role"] == "admin" else None)
            flash(f"{percent}% discount applied, new total "
                  f"₹{totals['total_amount']} ✅")
        else:
            approval_id = _create_approval(
                cur, user, "DISCOUNT", "sales_bills", bill_id,
                f"{percent}% discount on Bill {bill.get('bill_no') or bill_id}",
                json.dumps({"discount_percent": str(percent)}), amount)
            flash(f"Admin approval requested for {percent}% discount "
                  f"(#{approval_id}) ⏳")
        conn.commit()
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_billing"))


# --------------------------------------------------------------------------
# Cashier shift / session
# --------------------------------------------------------------------------
def _session_summary(cur, user, session_row):
    payments = _fetch(cur, """SELECT p.tender_mode, COUNT(*) AS n,
                              COALESCE(SUM(p.amount),0) AS amount
                       FROM bill_payments p
                       JOIN sales_bills b ON b.id=p.bill_id
                       WHERE p.company_id=%s AND b.session_id=%s
                       GROUP BY p.tender_mode ORDER BY p.tender_mode""",
                      (user["company_id"], session_row["id"]))
    bills = _one(cur, """SELECT COUNT(*) AS n, COALESCE(SUM(total_amount),0) AS total
                         FROM sales_bills WHERE company_id=%s AND session_id=%s
                           AND status IN ('OPEN','FINAL')""",
                 (user["company_id"], session_row["id"]))
    cash_in = sum(Decimal(str(p["amount"])) for p in payments
                  if p["tender_mode"] == "CASH")
    expected = money(Decimal(str(session_row["opening_cash"] or 0)) + cash_in)
    return {"payments": payments, "bill_count": bills["n"],
            "bill_total": Decimal(str(bills["total"] or 0)),
            "cash_in": cash_in, "expected_cash": expected}


@bp.route("/ops/session", methods=["GET", "POST"])
def ops_session():
    user = _guard(module="kot_tables")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            action = request.form.get("action", "open")
            current = _open_session(cur, user)
            if action == "open":
                if current:
                    raise ValueError("Your shift is already open — close it first")
                opening = dec(request.form.get("opening_cash"), "opening cash")
                if opening < 0:
                    raise ValueError("Opening cash cannot be negative")
                cur.execute("""INSERT INTO cashier_sessions
                               (company_id,user_id,shift_name,opening_cash,remarks)
                               VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                            (user["company_id"], user["id"],
                             request.form.get("shift_name", "GENERAL").strip()[:60]
                             or "GENERAL", opening,
                             request.form.get("remarks", "").strip() or None))
                audit(cur, user, "SHIFT_OPEN", "cashier_sessions",
                      cur.fetchone()[0], f"opening ₹{opening}")
                flash(f"Shift opened 🟢 Opening cash ₹{opening}")
            elif action == "close":
                if not current:
                    raise ValueError("No open shift")
                closing = dec(request.form.get("closing_cash"), "closing cash")
                if closing < 0:
                    raise ValueError("Closing cash cannot be negative")
                summary = _session_summary(cur, user, current)
                expected = summary["expected_cash"]
                difference = money(closing - expected)
                cur.execute("""UPDATE cashier_sessions SET status='CLOSED',
                               closed_at=NOW(), closing_cash=%s, expected_cash=%s,
                               difference=%s, remarks=COALESCE(%s,remarks)
                               WHERE id=%s AND company_id=%s""",
                            (closing, expected, difference,
                             request.form.get("remarks", "").strip() or None,
                             current["id"], user["company_id"]))
                audit(cur, user, "SHIFT_CLOSE", "cashier_sessions", current["id"],
                      f"expected ₹{expected} closing ₹{closing} diff ₹{difference}")
                flash(f"Shift closed 🔴 Expected ₹{expected}, "
                      f"closing ₹{closing}, difference ₹{difference}")
            else:
                raise ValueError("Invalid action")
            conn.commit()
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("ops.ops_session"))
    current = _open_session(cur, user)
    summary = _session_summary(cur, user, current) if current else None
    history = _fetch(cur, """SELECT s.*, COALESCE(u.full_name,u.user_id) AS user_name
                      FROM cashier_sessions s LEFT JOIN users u ON u.id=s.user_id
                      WHERE s.company_id=%s ORDER BY s.id DESC LIMIT 20""",
                     (user["company_id"],))
    cur.close(); conn.close()
    return render_template("ops_session.html", current=current, summary=summary,
                           history=history, user=user)


# --------------------------------------------------------------------------
# Purchase Orders
# --------------------------------------------------------------------------
def _po_totals(lines):
    gross = sum(money(dec(l["qty"]) * dec(l["rate"])) for l in lines)
    gst = sum(money(money(dec(l["qty"]) * dec(l["rate"]))
                    * dec(l.get("tax_percent")) / Decimal("100")) for l in lines)
    return money(gross), money(gst), money(gross + gst)


def _create_po(cur, user, supplier_id, lines, expected_date=None, remarks=None):
    """lines: [{item_id, qty, rate, tax_percent}] — DRAFT PO banao."""
    supplier = _one(cur, """SELECT id,name FROM suppliers
                            WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                    (supplier_id, user["company_id"]))
    if not supplier:
        raise ValueError("Supplier does not belong to this company")
    _check_items(cur, user, [l["item_id"] for l in lines])
    for line in lines:
        if dec(line["qty"]) <= 0 or dec(line["rate"]) < 0:
            raise ValueError("PO line qty must be positive and rate cannot be negative")
    _, _, total = _po_totals(lines)
    cur.execute("""INSERT INTO purchase_orders
                   (company_id,supplier_id,expected_date,total_amount,remarks,created_by)
                   VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                (user["company_id"], supplier_id, expected_date or None, total,
                 remarks, user["id"]))
    po_id = cur.fetchone()[0]
    cur.execute("UPDATE purchase_orders SET po_no=%s WHERE id=%s",
                (f"PO-{po_id:05d}", po_id))
    for line in lines:
        qty, rate = dec(line["qty"]), dec(line["rate"])
        tax_pct = dec(line.get("tax_percent"))
        line_total = money(qty * rate) + money(money(qty * rate) * tax_pct
                                               / Decimal("100"))
        cur.execute("""INSERT INTO purchase_order_items
                       (po_id,item_id,qty,rate,tax_percent,line_total)
                       VALUES (%s,%s,%s,%s,%s,%s)""",
                    (po_id, line["item_id"], qty, rate, tax_pct, line_total))
    audit(cur, user, "CREATE", "purchase_orders", po_id,
          f"{supplier['name']} ₹{total}")
    return po_id


@bp.route("/ops/po", methods=["GET", "POST"])
def ops_po():
    user = _guard(module="purchase_orders")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            action = request.form.get("action", "create")
            if action == "create":
                supplier_id = int(request.form.get("supplier_id") or 0)
                ids = request.form.getlist("item_id")
                qtys = request.form.getlist("qty")
                rates = request.form.getlist("rate")
                taxes = request.form.getlist("tax_percent")
                lines = []
                for i, item_id in enumerate(ids):
                    if not str(item_id).strip():
                        continue
                    lines.append({"item_id": int(item_id),
                                  "qty": qtys[i] if i < len(qtys) else "0",
                                  "rate": rates[i] if i < len(rates) else "0",
                                  "tax_percent": taxes[i] if i < len(taxes) else "0"})
                if not lines:
                    raise ValueError("Add at least one item to the PO")
                po_id = _create_po(
                    cur, user, supplier_id, lines,
                    expected_date=request.form.get("expected_date") or None,
                    remarks=request.form.get("remarks", "").strip() or None)
                flash(f"PO-{po_id:05d} draft created 📋 Approve it and send it to the supplier")
            elif action in ("approve", "cancel"):
                po_id = int(request.form["po_id"])
                po = _one(cur, """SELECT * FROM purchase_orders
                                  WHERE id=%s AND company_id=%s FOR UPDATE""",
                          (po_id, user["company_id"]))
                if not po:
                    raise ValueError("PO not found")
                if action == "cancel":
                    if po["status"] in ("RECEIVED", "CANCELLED"):
                        raise ValueError(f"A {po['status']} PO cannot be cancelled")
                    cur.execute("""UPDATE purchase_orders SET status='CANCELLED'
                                   WHERE id=%s AND company_id=%s""",
                                (po_id, user["company_id"]))
                    audit(cur, user, "CANCEL", "purchase_orders", po_id)
                    flash("PO cancelled")
                elif po["status"] != "DRAFT":
                    raise ValueError("Only a DRAFT PO can be approved")
                elif user["role"] == "admin":
                    cur.execute("""UPDATE purchase_orders SET status='APPROVED',
                                   approved_by=%s WHERE id=%s AND company_id=%s""",
                                (user["id"], po_id, user["company_id"]))
                    audit(cur, user, "APPROVE", "purchase_orders", po_id)
                    flash("PO approved ✅ You can now receive goods")
                else:
                    approval_id = _create_approval(
                        cur, user, "PURCHASE_ORDER", "purchase_orders", po_id,
                        f"Approve {po.get('po_no') or po_id}",
                        "PO approval request", po["total_amount"] or 0)
                    flash(f"Admin approval requested (#{approval_id}) ⏳")
            else:
                raise ValueError("Invalid action")
            conn.commit()
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("ops.ops_po"))
    pos = _fetch(cur, """SELECT p.*, s.name AS supplier_name,
                         COALESCE(u.full_name,u.user_id) AS created_name
                  FROM purchase_orders p
                  LEFT JOIN suppliers s ON s.id=p.supplier_id
                  LEFT JOIN users u ON u.id=p.created_by
                  WHERE p.company_id=%s ORDER BY p.id DESC LIMIT 100""",
                 (user["company_id"],))
    suppliers = _fetch(cur, """SELECT id,name FROM suppliers
                               WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                       (user["company_id"],))
    items = _items(cur, user)
    cur.close(); conn.close()
    return render_template("ops_po.html", pos=pos, suppliers=suppliers,
                           items=items, user=user, today=date.today().isoformat())


@bp.route("/ops/po/<int:po_id>")
def ops_po_detail(po_id):
    user = _guard(module="purchase_orders")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    po = _one(cur, """SELECT p.*, s.name AS supplier_name FROM purchase_orders p
                      LEFT JOIN suppliers s ON s.id=p.supplier_id
                      WHERE p.id=%s AND p.company_id=%s""",
              (po_id, user["company_id"]))
    if not po:
        cur.close(); conn.close()
        return "PO not found", 404
    lines = _fetch(cur, """SELECT poi.*, i.name AS item_name, i.unit
                    FROM purchase_order_items poi JOIN items i ON i.id=poi.item_id
                    WHERE poi.po_id=%s ORDER BY poi.id""", (po_id,))
    grns = _fetch(cur, """SELECT id,grn_date,invoice_no,invoice_amount,payment_status
                   FROM grn WHERE company_id=%s AND po_id=%s ORDER BY id""",
                  (user["company_id"], po_id))
    cur.close(); conn.close()
    return render_template("ops_po_detail.html", po=po, lines=lines, grns=grns,
                           user=user, today=date.today().isoformat())


@bp.route("/ops/po/<int:po_id>/receive", methods=["POST"])
def ops_po_receive(po_id):
    """PO se GRN banao (partial/full), stock badhe, received_qty update."""
    user = _guard(module="purchase_orders")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    try:
        po = _one(cur, """SELECT p.*, s.name AS supplier_name, s.gst_no
                          FROM purchase_orders p
                          LEFT JOIN suppliers s ON s.id=p.supplier_id
                          WHERE p.id=%s AND p.company_id=%s FOR UPDATE OF p""",
                  (po_id, user["company_id"]))
        if not po:
            raise ValueError("PO not found")
        if po["status"] not in ("APPROVED", "PARTIAL"):
            raise ValueError(f"PO is {po['status']} — approve it first, "
                             "then receive goods")
        po_lines = {l["id"]: l for l in _fetch(
            cur, "SELECT * FROM purchase_order_items WHERE po_id=%s", (po_id,))}
        receive_ids = request.form.getlist("po_item_id")
        receive_qtys = request.form.getlist("receive_qty")
        receiving = []
        for i, line_id in enumerate(receive_ids):
            qty = dec(receive_qtys[i] if i < len(receive_qtys) else "",
                      "receive qty")
            if qty <= 0:
                continue
            line = po_lines.get(int(line_id))
            if not line:
                raise ValueError("PO line does not belong to this PO")
            remaining = Decimal(str(line["qty"])) - Decimal(str(line["received_qty"] or 0))
            if qty > remaining:
                raise ValueError(f"Receiving too much — only {remaining} remaining")
            receiving.append((line, qty))
        if not receiving:
            raise ValueError("Enter receive qty")
        grn_date = request.form.get("grn_date") or date.today().isoformat()
        invoice_no = request.form.get("invoice_no", "").strip() or \
            f"PO{po_id}-{datetime.now():%Y%m%d%H%M%S}"
        totals_lines = [{"qty": qty, "rate": line["rate"],
                         "tax_percent": line["tax_percent"]}
                        for line, qty in receiving]
        gross, gst, invoice_amount = _po_totals(totals_lines)
        cur.execute("""INSERT INTO grn
                       (company_id,grn_date,invoice_date,supplier_id,supplier_name,
                        invoice_no,gst_number,purchase_type,gross_amount,
                        gst_amount,invoice_amount,remarks,created_by,po_id,
                        payment_status,paid_amount)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,'CREDIT',%s,%s,%s,%s,%s,%s,
                               'UNPAID',0) RETURNING id""",
                    (user["company_id"], grn_date, grn_date, po["supplier_id"],
                     po["supplier_name"], invoice_no, po["gst_no"], gross, gst,
                     invoice_amount, f"Received from PO {po.get('po_no') or po_id}",
                     user["id"], po_id))
        grn_id = cur.fetchone()[0]
        for line, qty in receiving:
            rate, tax_pct = Decimal(str(line["rate"])), Decimal(str(line["tax_percent"] or 0))
            line_gross = money(qty * rate)
            tax_amount = money(line_gross * tax_pct / Decimal("100"))
            cur.execute("""INSERT INTO grn_items
                           (grn_id,item_id,qty,free_qty,rate,tax_percent,
                            tax_amount,line_total)
                           VALUES (%s,%s,%s,0,%s,%s,%s,%s)""",
                        (grn_id, line["item_id"], qty, rate, tax_pct,
                         tax_amount, line_gross + tax_amount))
            move_stock(cur, user, line["item_id"], qty, "GRN", grn_id,
                       f"PO {po.get('po_no') or po_id} receive, invoice {invoice_no}")
            cur.execute("""UPDATE items SET purchase_price=%s, last_grn_date=%s
                           WHERE id=%s AND company_id=%s""",
                        (rate, grn_date, line["item_id"], user["company_id"]))
            cur.execute("""UPDATE purchase_order_items
                           SET received_qty=COALESCE(received_qty,0)+%s
                           WHERE id=%s""", (qty, line["id"]))
        cur.execute("""SELECT COALESCE(SUM(qty),0), COALESCE(SUM(received_qty),0)
                       FROM purchase_order_items WHERE po_id=%s""", (po_id,))
        ordered, received = cur.fetchone()
        new_status = "RECEIVED" if Decimal(str(received)) >= Decimal(str(ordered)) \
            else "PARTIAL"
        cur.execute("""UPDATE purchase_orders SET status=%s
                       WHERE id=%s AND company_id=%s""",
                    (new_status, po_id, user["company_id"]))
        audit(cur, user, "PO_RECEIVE", "purchase_orders", po_id,
              f"GRN {grn_id} ₹{invoice_amount} status {new_status}")
        conn.commit()
        flash(f"GRN created 📥 Stock updated, PO is now {new_status}")
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_po_detail", po_id=po_id))


@bp.route("/ops/po/suggest", methods=["GET", "POST"])
def ops_po_suggest():
    """Reorder suggestion: reorder_min se neeche + 30 din usage; ek click PO draft."""
    user = _guard(module="purchase_orders")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            item_ids = request.form.getlist("item_id")
            qtys = request.form.getlist("qty")
            supplier_ids = request.form.getlist("supplier_id")
            by_supplier = {}
            for i, item_id in enumerate(item_ids):
                qty = dec(qtys[i] if i < len(qtys) else "", "qty")
                supplier_id = supplier_ids[i] if i < len(supplier_ids) else ""
                if qty <= 0 or not supplier_id:
                    continue
                item = _one(cur, """SELECT id,purchase_price,gst_percent FROM items
                                    WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                            (int(item_id), user["company_id"]))
                if not item:
                    raise ValueError("Item does not belong to this company")
                by_supplier.setdefault(int(supplier_id), []).append(
                    {"item_id": item["id"], "qty": qty,
                     "rate": item["purchase_price"] or 0,
                     "tax_percent": item["gst_percent"] or 0})
            if not by_supplier:
                raise ValueError("Select items with a supplier — a PO cannot be made without one")
            created = []
            for supplier_id, lines in by_supplier.items():
                created.append(_create_po(cur, user, supplier_id, lines,
                                          remarks="From reorder suggestion"))
            conn.commit()
            flash(f"{len(created)} PO drafts created 📋 "
                  + ", ".join(f"PO-{i:05d}" for i in created))
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("ops.ops_po"))
    rows = _fetch(cur, """SELECT i.id,i.name,i.unit,COALESCE(s.qty,0) AS stock,
                          COALESCE(i.reorder_min,0) AS reorder_min,
                          COALESCE(i.reorder_max,0) AS reorder_max,
                          COALESCE(i.purchase_price,0) AS purchase_price,
                          COALESCE(u.usage_30d,0) AS usage_30d,
                          last_sup.supplier_id, sup.name AS supplier_name
                   FROM items i
                   LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
                   LEFT JOIN (SELECT item_id, SUM(-qty_change) AS usage_30d
                              FROM stock_ledger
                              WHERE company_id=%s AND qty_change<0
                                AND created_at >= NOW() - INTERVAL '30 days'
                              GROUP BY item_id) u ON u.item_id=i.id
                   LEFT JOIN LATERAL (
                       SELECT g.supplier_id FROM grn_items gi
                       JOIN grn g ON g.id=gi.grn_id
                       WHERE gi.item_id=i.id AND g.company_id=%s
                         AND g.supplier_id IS NOT NULL
                       ORDER BY g.id DESC LIMIT 1) last_sup ON TRUE
                   LEFT JOIN suppliers sup ON sup.id=last_sup.supplier_id
                   WHERE i.company_id=%s AND i.is_active=TRUE
                     AND ((COALESCE(i.reorder_min,0)>0
                           AND COALESCE(s.qty,0) <= i.reorder_min)
                          OR COALESCE(u.usage_30d,0) > COALESCE(s.qty,0))
                   ORDER BY i.name""",
                  (user["company_id"], user["company_id"],
                   user["company_id"], user["company_id"]))
    for row in rows:
        row["suggested_qty"] = suggested_po_qty(
            row["stock"], row["reorder_min"], row["reorder_max"], row["usage_30d"])
    rows = [r for r in rows if r["suggested_qty"] > 0]
    suppliers = _fetch(cur, """SELECT id,name FROM suppliers
                               WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                       (user["company_id"],))
    cur.close(); conn.close()
    return render_template("ops_po_suggest.html", rows=rows,
                           suppliers=suppliers, user=user)


# --------------------------------------------------------------------------
# Godowns + stock transfer
# --------------------------------------------------------------------------
@bp.route("/ops/godowns", methods=["GET", "POST"])
def ops_godowns():
    # Godown Master gehri setting hai — sirf admin/owner.
    user = _guard(module="godown_transfer", roles=("admin",))
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            action = request.form.get("action", "add")
            name = request.form.get("name", "").strip()
            address = request.form.get("address", "").strip() or None
            if not name:
                raise ValueError("Enter a godown name")
            if action == "add":
                code = resolve_master_code(cur, "godowns",
                                           user["company_id"],
                                           request.form.get("code", ""))
                cur.execute("""INSERT INTO godowns (company_id,code,name,address,is_main)
                               VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                            (user["company_id"], code, name, address,
                             request.form.get("is_main") == "1"))
                godown_id = cur.fetchone()[0]
                if request.form.get("is_main") == "1":
                    cur.execute("""UPDATE godowns SET is_main=FALSE
                                   WHERE company_id=%s AND id<>%s""",
                                (user["company_id"], godown_id))
                audit(cur, user, "CREATE", "godowns", godown_id, name)
                flash(f"Godown '{name}' created 🏬")
            elif action == "edit":
                godown_id = int(request.form["godown_id"])
                cur.execute("""UPDATE godowns SET name=%s,address=%s,is_active=%s
                               WHERE id=%s AND company_id=%s""",
                            (name, address, request.form.get("is_active") == "1",
                             godown_id, user["company_id"]))
                if cur.rowcount == 0:
                    raise ValueError("Godown not found")
                audit(cur, user, "UPDATE", "godowns", godown_id, name)
                flash("Godown updated ✅")
            else:
                raise ValueError("Invalid action")
            conn.commit()
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("ops.ops_godowns"))
    _main_godown(cur, user)
    conn.commit()
    godowns = _fetch(cur, """SELECT g.*,
                             COALESCE(SUM(gs.qty),0) AS total_qty,
                             COUNT(gs.item_id) AS item_count
                      FROM godowns g
                      LEFT JOIN godown_stock gs ON gs.godown_id=g.id
                        AND gs.company_id=%s
                      WHERE g.company_id=%s GROUP BY g.id
                      ORDER BY g.is_main DESC, g.name""",
                     (user["company_id"], user["company_id"]))
    cur.close(); conn.close()
    conn = get_db(); cur = conn.cursor()
    nxt = next_master_code(cur, "godowns", user["company_id"])
    cur.close(); conn.close()
    return render_template("ops_godowns.html", godowns=godowns, user=user,
                           next_code=nxt)


@bp.route("/ops/godown-stock")
def ops_godown_stock():
    user = _guard(module="godown_transfer")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    _main_godown(cur, user)
    conn.commit()
    godowns = _fetch(cur, """SELECT id,name,is_main FROM godowns
                             WHERE company_id=%s AND is_active=TRUE
                             ORDER BY is_main DESC, name""",
                     (user["company_id"],))
    departments = _fetch(cur, """SELECT id,name FROM departments
                                 WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                         (user["company_id"],))
    selected = request.args.get("godown_id", type=int)
    params, where = [user["company_id"]], "gs.company_id=%s"
    if selected:
        where += " AND gs.godown_id=%s"; params.append(selected)
    stock_rows = _fetch(cur, f"""SELECT gs.qty, g.name AS godown_name,
                                 i.id AS item_id, i.name AS item_name, i.unit,
                                 COALESCE(s.qty,0) AS main_stock
                          FROM godown_stock gs
                          JOIN godowns g ON g.id=gs.godown_id
                          JOIN items i ON i.id=gs.item_id
                          LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
                          WHERE {where} AND i.is_active=TRUE
                          ORDER BY g.name, i.name""",
                        [user["company_id"]] + params)
    transfers = _fetch(cur, """SELECT t.*, fg.name AS from_name,
                               tg.name AS to_name, d.name AS department_name
                        FROM stock_transfers t
                        LEFT JOIN godowns fg ON fg.id=t.from_godown_id
                        LEFT JOIN godowns tg ON tg.id=t.to_godown_id
                        LEFT JOIN departments d ON d.id=t.to_department_id
                        WHERE t.company_id=%s ORDER BY t.id DESC LIMIT 30""",
                       (user["company_id"],))
    items = _items(cur, user)
    cur.close(); conn.close()
    return render_template("ops_godown_stock.html", godowns=godowns,
                           departments=departments, stock_rows=stock_rows,
                           transfers=transfers, items=items,
                           selected=selected, user=user)


@bp.route("/ops/transfer", methods=["GET", "POST"])
def ops_transfer():
    user = _guard(module="godown_transfer")
    if not user:
        return _login()
    if request.method == "GET":
        return redirect(url_for("ops.ops_godown_stock"))
    conn = get_db(); cur = conn.cursor()
    try:
        from_id = int(request.form.get("from_godown_id") or 0)
        to_godown_id = request.form.get("to_godown_id") or None
        to_department_id = request.form.get("to_department_id") or None
        if bool(to_godown_id) == bool(to_department_id):
            raise ValueError("Select either another godown or a department — not both")
        if to_godown_id and int(to_godown_id) == from_id:
            raise ValueError("Cannot transfer within the same godown")
        from_godown = _one(cur, """SELECT id,name,is_main FROM godowns
                                   WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                           (from_id, user["company_id"]))
        if not from_godown:
            raise ValueError("From-godown does not belong to this company")
        dest_name = None
        if to_godown_id:
            to_godown_id = int(to_godown_id)
            dest = _one(cur, """SELECT id,name FROM godowns
                                WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                        (to_godown_id, user["company_id"]))
            if not dest:
                raise ValueError("To-godown does not belong to this company")
            dest_name = dest["name"]
        else:
            to_department_id = int(to_department_id)
            dest = _one(cur, """SELECT id,name FROM departments
                                WHERE id=%s AND company_id=%s""",
                        (to_department_id, user["company_id"]))
            if not dest:
                raise ValueError("Department does not belong to this company")
            dest_name = dest["name"]
        ids = request.form.getlist("item_id")
        qtys = request.form.getlist("qty")
        lines = []
        for i, item_id in enumerate(ids):
            if not str(item_id).strip():
                continue
            qty = dec(qtys[i] if i < len(qtys) else "", "qty")
            if qty <= 0:
                raise ValueError("Transfer qty must be positive")
            lines.append({"item_id": int(item_id), "qty": qty})
        if not lines:
            raise ValueError("Add at least one item to the transfer")
        _check_items(cur, user, [l["item_id"] for l in lines])
        _main_godown(cur, user)
        # Pehle saara stock check karo, phir hi badlo (aadha transfer nahi).
        for line in lines:
            row = _one(cur, """SELECT qty FROM godown_stock
                               WHERE company_id=%s AND godown_id=%s AND item_id=%s
                               FOR UPDATE""",
                       (user["company_id"], from_id, line["item_id"]))
            available = Decimal(str(row["qty"] or 0)) if row else Decimal("0")
            if available < line["qty"]:
                item = _one(cur, "SELECT name FROM items WHERE id=%s AND company_id=%s",
                            (line["item_id"], user["company_id"]))
                raise ValueError(f"Only {available} of {item['name'] if item else line['item_id']} "
                                 f"is available in {from_godown['name']}")
        cur.execute("""INSERT INTO stock_transfers
                       (company_id,from_godown_id,to_godown_id,to_department_id,
                        remarks,created_by)
                       VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (user["company_id"], from_id, to_godown_id, to_department_id,
                     request.form.get("remarks", "").strip() or None, user["id"]))
        transfer_id = cur.fetchone()[0]
        for line in lines:
            cur.execute("""INSERT INTO stock_transfer_items (transfer_id,item_id,qty)
                           VALUES (%s,%s,%s)""",
                        (transfer_id, line["item_id"], line["qty"]))
            remarks = f"Transfer {from_godown['name']} → {dest_name}"
            if to_godown_id:
                _godown_delta(cur, user, from_id, line["item_id"], -line["qty"])
                _godown_delta(cur, user, to_godown_id, line["item_id"], line["qty"])
                # Main stock same rehta hai, par ledger entry zaroor banti hai.
                cur.execute("""SELECT COALESCE(qty,0) FROM stock
                               WHERE company_id=%s AND item_id=%s""",
                            (user["company_id"], line["item_id"]))
                row = cur.fetchone()
                cur.execute("""INSERT INTO stock_ledger
                               (company_id,item_id,ref_type,ref_id,qty_change,
                                balance_after,remarks,created_by)
                               VALUES (%s,%s,'TRANSFER',%s,0,%s,%s,%s)""",
                            (user["company_id"], line["item_id"], transfer_id,
                             row[0] if row else 0, remarks, user["id"]))
            else:
                # Department ko issue = main stock se bahar.
                if from_godown["is_main"]:
                    move_stock(cur, user, line["item_id"], -line["qty"],
                               "TRANSFER", transfer_id, remarks,
                               department_id=to_department_id)
                else:
                    _godown_delta(cur, user, from_id, line["item_id"], -line["qty"])
                    move_stock(cur, user, line["item_id"], -line["qty"],
                               "TRANSFER", transfer_id, remarks,
                               department_id=to_department_id, sync_godown=False)
        audit(cur, user, "TRANSFER", "stock_transfers", transfer_id,
              f"{from_godown['name']} → {dest_name} {len(lines)} items")
        conn.commit()
        flash(f"Transfer done 🚚 {from_godown['name']} → {dest_name}")
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_godown_stock"))


# --------------------------------------------------------------------------
# Stock audit / physical verification
# --------------------------------------------------------------------------
def _apply_stock_audit(cur, user, audit_id):
    """Approve par variance ke hisaab se stock adjustment ledger se theek karo."""
    audit_row = _one(cur, """SELECT * FROM stock_audits
                             WHERE id=%s AND company_id=%s FOR UPDATE""",
                     (audit_id, user["company_id"]))
    if not audit_row:
        raise ValueError("Audit not found")
    if audit_row["status"] == "APPROVED":
        raise ValueError("Audit is already approved")
    items = _fetch(cur, "SELECT * FROM stock_audit_items WHERE audit_id=%s",
                   (audit_id,))
    warnings = []
    for item in items:
        variance = Decimal(str(item["variance"] or 0))
        if variance == 0:
            continue
        _, warn = move_stock(cur, user, item["item_id"], variance,
                             "STOCK_AUDIT", audit_id,
                             f"Audit #{audit_id} physical {item['physical_qty']} "
                             f"vs system {item['system_qty']}")
        if warn:
            warnings.append(warn)
    cur.execute("""UPDATE stock_audits SET status='APPROVED', approved_by=%s
                   WHERE id=%s AND company_id=%s""",
                (user["id"], audit_id, user["company_id"]))
    audit(cur, user, "APPROVE", "stock_audits", audit_id)
    return warnings


@bp.route("/ops/stock-audit", methods=["GET", "POST"])
def ops_stock_audit():
    user = _guard(module="stock_audit")
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        try:
            action = request.form.get("action", "create")
            if action == "create":
                cur.execute("""INSERT INTO stock_audits (company_id,remarks,created_by)
                               VALUES (%s,%s,%s) RETURNING id""",
                            (user["company_id"],
                             request.form.get("remarks", "").strip() or None,
                             user["id"]))
                audit_id = cur.fetchone()[0]
                cur.execute("""INSERT INTO stock_audit_items
                               (audit_id,item_id,system_qty,physical_qty,variance,
                                rate,variance_value)
                               SELECT %s, i.id, COALESCE(s.qty,0), COALESCE(s.qty,0), 0,
                                      COALESCE(NULLIF(i.avg_cost,0),
                                               i.purchase_price, 0), 0
                               FROM items i
                               LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
                               WHERE i.company_id=%s AND i.is_active=TRUE""",
                            (audit_id, user["company_id"], user["company_id"]))
                audit(cur, user, "CREATE", "stock_audits", audit_id)
                conn.commit()
                flash(f"Stock audit #{audit_id} started 📋 Enter physical qty")
                cur.close(); conn.close()
                return redirect(url_for("ops.ops_stock_audit", audit_id=audit_id))
            audit_id = int(request.form["audit_id"])
            audit_row = _one(cur, """SELECT * FROM stock_audits
                                     WHERE id=%s AND company_id=%s FOR UPDATE""",
                             (audit_id, user["company_id"]))
            if not audit_row:
                raise ValueError("Audit not found")
            if audit_row["status"] == "APPROVED":
                raise ValueError("An approved audit cannot be changed")
            if action == "save":
                for key, value in request.form.items():
                    if not key.startswith("physical_"):
                        continue
                    item_row_id = int(key.split("_", 1)[1])
                    physical = dec(value, "physical qty")
                    if physical < 0:
                        raise ValueError("Physical qty cannot be negative")
                    cur.execute("""UPDATE stock_audit_items
                                   SET physical_qty=%s,
                                       variance=%s - system_qty,
                                       variance_value=(%s - system_qty) * rate
                                   WHERE id=%s AND audit_id=%s""",
                                (physical, physical, physical,
                                 item_row_id, audit_id))
                cur.execute("""UPDATE stock_audits SET status='IN_PROGRESS'
                               WHERE id=%s AND company_id=%s""",
                            (audit_id, user["company_id"]))
                audit(cur, user, "UPDATE", "stock_audits", audit_id, "physical qty")
                flash("Physical qty saved — see variance below ✅")
            elif action == "approve":
                if user["role"] == "admin":
                    warnings = _apply_stock_audit(cur, user, audit_id)
                    flash("Audit approved and stock corrected ✅ "
                          + " ".join(warnings))
                else:
                    cur.execute("""SELECT COALESCE(SUM(variance_value),0)
                                   FROM stock_audit_items WHERE audit_id=%s""",
                                (audit_id,))
                    value = cur.fetchone()[0]
                    approval_id = _create_approval(
                        cur, user, "STOCK_AUDIT", "stock_audits", audit_id,
                        f"Approve stock audit #{audit_id}",
                        "Stock audit approval request", value or 0)
                    flash(f"Admin approval requested (#{approval_id}) ⏳")
            else:
                raise ValueError("Invalid action")
            conn.commit()
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        cur.close(); conn.close()
        return redirect(url_for("ops.ops_stock_audit",
                                audit_id=request.form.get("audit_id") or None))
    audits = _fetch(cur, """SELECT a.*, COALESCE(u.full_name,u.user_id) AS created_name,
                            COALESCE(SUM(ai.variance_value),0) AS variance_value,
                            COUNT(ai.id) FILTER (WHERE ai.variance<>0) AS diff_items
                     FROM stock_audits a
                     LEFT JOIN users u ON u.id=a.created_by
                     LEFT JOIN stock_audit_items ai ON ai.audit_id=a.id
                     WHERE a.company_id=%s GROUP BY a.id, u.full_name, u.user_id
                     ORDER BY a.id DESC LIMIT 30""", (user["company_id"],))
    selected_id = request.args.get("audit_id", type=int)
    selected, audit_items = None, []
    if selected_id:
        selected = _one(cur, """SELECT * FROM stock_audits
                                WHERE id=%s AND company_id=%s""",
                        (selected_id, user["company_id"]))
        if selected:
            audit_items = _fetch(cur, """SELECT ai.*, i.name AS item_name, i.unit
                                  FROM stock_audit_items ai
                                  JOIN items i ON i.id=ai.item_id
                                  WHERE ai.audit_id=%s ORDER BY i.name""",
                                 (selected_id,))
    cur.close(); conn.close()
    return render_template("ops_stock_audit.html", audits=audits,
                           selected=selected, audit_items=audit_items, user=user)


# --------------------------------------------------------------------------
# Approvals
# --------------------------------------------------------------------------
@bp.route("/ops/approvals")
def ops_approvals():
    user = _guard(module="approvals", roles=("admin",))
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    approvals = _fetch(cur, """SELECT a.*,
                               COALESCE(u.full_name,u.user_id) AS requested_name,
                               COALESCE(d.full_name,d.user_id) AS decided_name
                        FROM approvals a
                        LEFT JOIN users u ON u.id=a.requested_by
                        LEFT JOIN users d ON d.id=a.decided_by
                        WHERE a.company_id=%s
                        ORDER BY (a.status='PENDING') DESC, a.id DESC LIMIT 100""",
                       (user["company_id"],))
    cur.close(); conn.close()
    return render_template("ops_approvals.html", approvals=approvals, user=user)


@bp.route("/ops/approvals/<int:approval_id>/decide", methods=["POST"])
def ops_approval_decide(approval_id):
    user = _guard(module="approvals", roles=("admin",))
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    try:
        decision = request.form.get("decision", "").upper()
        if decision not in ("APPROVED", "REJECTED"):
            raise ValueError("Choose approve or reject")
        approval = _one(cur, """SELECT * FROM approvals
                                WHERE id=%s AND company_id=%s FOR UPDATE""",
                        (approval_id, user["company_id"]))
        if not approval:
            raise ValueError("Approval not found")
        if approval["status"] != "PENDING":
            raise ValueError("This approval has already been decided")
        if decision == "APPROVED":
            # Asli kaam yahin apply hota hai, sirf status nahi badalta.
            if approval["approval_type"] == "DISCOUNT" \
                    and approval["entity"] == "sales_bills":
                details = json.loads(approval["details"] or "{}")
                _apply_discount(cur, user, approval["entity_id"],
                                dec(details.get("discount_percent"), "discount"),
                                approved_by=user["id"])
            elif approval["approval_type"] == "PURCHASE_ORDER":
                cur.execute("""UPDATE purchase_orders SET status='APPROVED',
                               approved_by=%s WHERE id=%s AND company_id=%s
                                 AND status='DRAFT'""",
                            (user["id"], approval["entity_id"], user["company_id"]))
                if cur.rowcount == 0:
                    raise ValueError("PO is no longer DRAFT")
            elif approval["approval_type"] == "STOCK_AUDIT":
                _apply_stock_audit(cur, user, approval["entity_id"])
        cur.execute("""UPDATE approvals SET status=%s, decided_by=%s, decided_at=NOW()
                       WHERE id=%s AND company_id=%s""",
                    (decision, user["id"], approval_id, user["company_id"]))
        audit(cur, user, decision, "approvals", approval_id, approval["title"])
        conn.commit()
        flash(f"Approval {decision.lower()} ✅")
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    cur.close(); conn.close()
    return redirect(url_for("ops.ops_approvals"))


# --------------------------------------------------------------------------
# Barcode label (Code128)
# --------------------------------------------------------------------------
@bp.route("/ops/barcode/<int:item_id>")
def ops_barcode(item_id):
    user = _guard()
    if not user:
        return _login()
    conn = get_db(); cur = conn.cursor()
    item = _one(cur, """SELECT id,name,unit,barcode,
                        COALESCE(selling_price,0) AS selling_price,
                        COALESCE(mrp,0) AS mrp
                 FROM items WHERE id=%s AND company_id=%s""",
                (item_id, user["company_id"]))
    cur.close(); conn.close()
    if not item:
        return "Item not found", 404
    code = (item["barcode"] or "").strip() or f"ITEM{item_id:06d}"
    try:
        svg = code128_svg(code)
    except ValueError:
        # Purana barcode Code128-safe nahi hai to item code se label banao.
        code = f"ITEM{item_id:06d}"
        svg = code128_svg(code)
        flash("The item's old barcode is not Code128-safe, "
              "so a label was made from the item code")
    copies = min(max(request.args.get("copies", 1, type=int) or 1, 1), 100)
    return render_template("ops_barcode.html", item=item, code=code, svg=svg,
                           copies=copies, user=user)
