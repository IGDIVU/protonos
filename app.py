import os
import unicodedata
import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from psycopg2.errors import UniqueViolation
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory, Response
from werkzeug.security import check_password_hash, generate_password_hash
from dotenv import load_dotenv
from db import get_db, next_master_code, resolve_master_code
from retail import bp as retail_bp
from platform_admin import bp as platform_bp, company_access_error, ensure_master_from_env
from pin_auth import bp as pin_bp, set_user_pin
from site_pages import bp as site_bp
from staff import bp as staff_bp
from ops import bp as ops_bp
from accounts_crm import bp as accounts_bp
from masters_pro import bp as masters_pro_bp
from public_site import bp as public_bp
from ui_helpers import friendly_error

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.register_blueprint(retail_bp)
app.register_blueprint(platform_bp)
app.register_blueprint(pin_bp)
app.register_blueprint(site_bp)
app.register_blueprint(staff_bp)
app.register_blueprint(ops_bp)
app.register_blueprint(accounts_bp)
app.register_blueprint(masters_pro_bp)
app.register_blueprint(public_bp)
try:
    # Render free plan par Shell nahi milta: env vars set hon aur master na
    # bana ho to pehla master account app start par khud ban jata hai.
    ensure_master_from_env()
except Exception:
    pass  # DB ready na ho to app phir bhi chale; agle start par try hoga
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'


def _decimal(value, field, default=None):
    if value in (None, "") and default is not None:
        return Decimal(str(default))
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"Invalid {field}")
    if not result.is_finite():
        raise ValueError(f"Invalid {field}")
    return result


def _money(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_grn_totals(items, discount_percent, freight, bill_discount_amount=0):
    discount_percent = _decimal(discount_percent, "discount", Decimal("0"))
    freight = _decimal(freight, "freight", Decimal("0"))
    bill_discount_amount = _decimal(bill_discount_amount, "bill discount", Decimal("0"))
    if not Decimal("0") <= discount_percent <= Decimal("100") or freight < 0 or bill_discount_amount < 0:
        raise ValueError("Discount must be 0-100%; flat discount and freight cannot be negative")
    normalized = []
    subtotal = Decimal("0")
    for item in items:
        qty = _decimal(item.get("qty"), "quantity")
        free_qty = _decimal(item.get("free_qty"), "free quantity", Decimal("0"))
        rate = _decimal(item.get("rate"), "purchase rate", Decimal("0"))
        tax_percent = _decimal(item.get("tax_percent"), "GST rate", Decimal("0"))
        item_discount_percent = _decimal(item.get("discount_percent"), "item discount", Decimal("0"))
        if qty <= 0 or free_qty < 0 or rate < 0:
            raise ValueError("Quantity must be positive; free quantity and rate cannot be negative")
        if not Decimal("0") <= tax_percent <= Decimal("100") or not Decimal("0") <= item_discount_percent <= Decimal("100"):
            raise ValueError("GST and item discount must be between 0 and 100%")
        gross = _money(qty * rate)
        line_discount = _money(gross * item_discount_percent / Decimal("100"))
        line_subtotal = gross - line_discount
        subtotal += line_subtotal
        normalized.append({
            **item,
            "qty": qty,
            "free_qty": free_qty,
            "rate": rate,
            "tax_percent": tax_percent,
            "gross": gross,
            "line_discount": line_discount,
            "line_subtotal": line_subtotal,
        })

    subtotal = _money(subtotal)
    header_discount = _money(subtotal * discount_percent / Decimal("100")) + _money(bill_discount_amount)
    if header_discount > subtotal:
        raise ValueError("Bill discount cannot exceed the item subtotal")
    discount_left = header_discount
    tax_total = Decimal("0")
    for index, item in enumerate(normalized):
        if index == len(normalized) - 1:
            allocated_discount = discount_left
        elif subtotal:
            allocated_discount = min(discount_left, _money(header_discount * item["line_subtotal"] / subtotal))
            discount_left -= allocated_discount
        else:
            allocated_discount = Decimal("0")
        taxable = item["line_subtotal"] - allocated_discount
        item["discount_amount"] = item["line_discount"] + allocated_discount
        item["tax_amount"] = _money(taxable * item["tax_percent"] / Decimal("100"))
        item["line_total"] = taxable + item["tax_amount"]
        tax_total += item["tax_amount"]

    return {
        "items": normalized,
        "gross_amount": _money(sum((item["gross"] for item in normalized), Decimal("0"))),
        "discount_amount": _money(header_discount + sum((item["line_discount"] for item in normalized), Decimal("0"))),
        "gst_amount": _money(tax_total),
        "freight": _money(freight),
        "invoice_amount": _money(subtotal - header_discount + tax_total + freight),
    }


# ---------- Auto emoji icons ----------
def get_item_emoji(name):
    if not name:
        return "📦"

    def normalize(value):
        value = unicodedata.normalize("NFKC", value).casefold()
        chars = (
            char if char.isalnum() or char.isspace() or unicodedata.category(char).startswith("M")
            else " "
            for char in value
        )
        return " ".join("".join(chars).split())

    normalized_name = f" {normalize(name)} "

    def matches(*terms):
        return any(f" {normalize(term)} " in normalized_name for term in terms)

    produce_emojis = [
        ("🍉", ("watermelon", "water melon", "tarbooz", "tarbuj", "तरबूज")),
        ("🍍", ("pineapple", "ananas", "अनानास")),
        ("🍓", ("strawberry", "strawberries", "स्ट्रॉबेरी")),
        ("🍊", ("mosambi", "mousambi", "mausambi", "sweet lime", "मौसंबी", "मौसमी")),
        ("🍊", ("orange", "santra", "santara", "संतरा", "नारंगी")),
        ("🍈", ("sitafal", "sitaphal", "sita fal", "custard apple", "sharifa", "सीताफल", "शरीफा")),
        ("🫑", ("shimla mirch", "shimla", "capsicum", "bell pepper", "शिमला मिर्च", "शिमला", "कैप्सिकम")),
        ("🍅", ("tomato", "tamatar", "टमाटर")),
        ("🍃", ("mint", "pudina", "पुदीना")),
        ("🥬", ("spinach", "palak", "पालक", "lettuce", "सलाद पत्ता")),
        ("🍋", ("lemon", "nimbu", "नींबू")),
        ("🥭", ("mango", "aam", "आम")),
        ("🍌", ("banana", "kela", "केला")),
        ("🍎", ("apple", "seb", "सेब")),
        ("🍇", ("grapes", "grape", "angoor", "अंगूर")),
        ("🧅", ("onion", "pyaz", "pyaaz", "प्याज", "प्याज़")),
        ("🥔", ("potato", "aloo", "आलू")),
        ("🧄", ("garlic", "lehsun", "लहसुन")),
        ("🫚", ("ginger", "adrak", "अदरक")),
        ("🌶️", ("chili", "chilli", "mirchi", "हरी मिर्च", "मिर्च")),
        ("🌿", ("coriander", "cilantro", "dhania", "धनिया")),
        ("🥕", ("carrot", "gajar", "गाजर")),
        ("🥦", ("cauliflower", "gobhi", "gobi", "फूलगोभी", "गोभी")),
        ("🥒", ("cucumber", "kheera", "खीरा")),
        ("🍆", ("eggplant", "brinjal", "baingan", "बैंगन")),
    ]
    for emoji, terms in produce_emojis:
        if matches(*terms):
            return emoji

    if matches("curd", "dahi", "yogurt", "yoghurt", "दही"):
        return "🥣"
    if matches("paneer", "cheese", "पनीर", "चीज़"):
        return "🧀"
    if matches("butter", "मक्खन"):
        return "🧈"
    if matches("milk", "doodh", "दूध"):
        return "🥛"
    if matches("egg", "anda", "अंडा"):
        return "🥚"
    if matches("fish", "मछली"):
        return "🐟"
    if matches("mutton", "gosht", "मटन", "गोश्त"):
        return "🍖"
    if matches("chicken", "मुर्गा", "चिकन"):
        return "🍗"
    if matches("fruit", "fruits", "फल"):
        return "🍎"
    if matches("oil", "tel", "तेल", "ghee", "घी"):
        return "🛢️"
    if matches("sauce", "ketchup", "vinegar", "sirka", "soya", "schezwan", "सॉस", "सिरका"):
        return "🥫"
    if matches("soap", "detergent", "clean", "scrub", "wash", "tissue", "foil", "glove", "साबुन"):
        return "🧼"
    if matches("atta", "maida", "aata", "flour", "besan", "आटा", "मैदा", "बेसन"):
        return "🌾"
    if matches("sugar", "cheeni", "salt", "namak", "चीनी", "नमक"):
        return "🧂"
    if matches("rice", "chawal", "pulao", "चावल", "पुलाव"):
        return "🍚"
    if matches("dal", "daal", "lentil", "दाल"):
        return "🫘"
    if matches("ice", "baraf", "बर्फ"):
        return "🧊"
    if matches("cola", "pepsi", "drink", "beverage", "juice", "sharbat", "जूस", "शरबत"):
        return "🥤"
    if matches("veg", "vegetable", "vegetables", "sabzi", "sabji", "सब्जी", "शाक"):
        return "🥬"
    return "📦"


@app.context_processor
def inject_helpers():
    return {"get_item_emoji": get_item_emoji}


# ---------- Helpers ----------
def current_user():
    if "user_pk" not in session:
        return None
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, user_id, full_name, role, company_id FROM users WHERE id=%s", (session["user_pk"],))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return None
    return {"id": row[0], "user_id": row[1], "full_name": row[2], "role": row[3], "company_id": row[4]}


def user_perms(user_pk):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT permission FROM user_permissions WHERE user_id=%s", (user_pk,))
    perms = [r[0] for r in cur.fetchall()]
    cur.close()
    conn.close()
    return perms


def can_edit_indent(user, indent_row):
    if (user["role"] == "store" and indent_row["indent_type"] == "VEG"
            and indent_row["status"] == "FINAL"
            and indent_row["indent_date"] == date.today().isoformat()):
        return True
    if indent_row["status"] in ("ISSUED", "FINAL"):
        return False
    if user["role"] in ("admin", "store", "veg", "kitchen"):
        return True
    return False


def finalize_due_veg_orders(company_id):
    """Approve veg orders on their delivery date and set approved quantities."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""UPDATE indent_items ii
                   SET approved_qty=ii.qty
                   WHERE ii.approved_qty IS NULL
                     AND EXISTS (
                         SELECT 1 FROM indents i
                         WHERE i.id=ii.indent_id AND i.company_id=%s
                           AND i.indent_type='VEG' AND i.indent_date<=CURRENT_DATE
                           AND i.status IN ('PENDING','AUTHORIZED')
                     )""", (company_id,))
    cur.execute("""UPDATE indents
                   SET status='FINAL',
                       authorized_by=COALESCE(authorized_by,created_by),
                       authorized_at=COALESCE(authorized_at,NOW())
                   WHERE company_id=%s AND indent_type='VEG'
                     AND indent_date<=CURRENT_DATE
                     AND status IN ('PENDING','AUTHORIZED')""", (company_id,))
    conn.commit()
    cur.close()
    conn.close()


# ---------- PWA files ----------
@app.route("/manifest.json")
def manifest():
    return jsonify({
        "name": "Amar ERP", "short_name": "Amar",
        "start_url": "/home", "display": "standalone",
        "background_color": "#6366f1", "theme_color": "#6366f1",
        "icons": [
            {"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}
        ]
    })


@app.route("/icon-<int:size>.png")
def pwa_icon(size):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}">
        <rect width="100%" height="100%" fill="#6366f1" rx="20%"/>
        <text x="50%" y="55%" font-family="Arial" font-size="{int(size*0.6)}px" fill="#fff" text-anchor="middle" dominant-baseline="middle" font-weight="bold">A</text>
    </svg>'''
    return Response(svg, mimetype="image/svg+xml")


@app.route("/favicon.ico")
def favicon():
    return send_from_directory("static", "icon-192.png", mimetype="image/png")


@app.route("/sw.js")
def service_worker():
    resp = send_from_directory("static", "sw.js", mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


# ---------- Auth ----------
@app.route("/")
def index():
    # Public product website pehle; login kiya ho to seedha dashboard.
    if "user_pk" in session or "master_pk" in session:
        return redirect(url_for("home"))
    return redirect(url_for("public.home"))


@app.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        code = request.form.get("company_code", "").strip().upper()
        uid = request.form.get("user_id", "").strip()
        pwd = request.form.get("password", "")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("""SELECT u.id, u.password_hash, u.role, c.id,
                              COALESCE(c.is_blocked,FALSE), c.membership_end
                       FROM users u JOIN companies c ON c.id=u.company_id
                       WHERE c.code=%s AND u.user_id=%s AND u.is_active=TRUE""", (code, uid))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if row and check_password_hash(row[1], pwd):
            block_reason = company_access_error(
                {"is_blocked": row[4], "membership_end": row[5]})
            if block_reason:
                flash(block_reason)
                return render_template("login.html")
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


def _merged_total_sql(bill_cond, indent_cond):
    """Stock Transfer (Issue) total: SALE/TRANSFER bills + issued indents.
    Params: (company_id, company_id)."""
    return f"""SELECT
        (SELECT COALESCE(SUM(total_amount),0) FROM sales_bills
         WHERE company_id=%s AND status='FINAL'
           AND bill_type IN ('SALE','TRANSFER') AND {bill_cond})
        + (SELECT COALESCE(SUM(COALESCE(NULLIF(i.total_amount,0),
             (SELECT COALESCE(SUM(COALESCE(ii.amount,
                 ii.qty*COALESCE(ii.rate,0))),0)
              FROM indent_items ii WHERE ii.indent_id=i.id))),0)
           FROM indents i WHERE i.company_id=%s
             AND i.status='ISSUED' AND {indent_cond})"""


def _admin_summary(user):
    """Admin dashboard ke summary numbers. Har query alag safe hai:
    ek fail ho to baaki dashboard phir bhi khulta hai (500 nahi)."""
    cid = user["company_id"]
    queries = {
        # Stock Transfer (Issue) ek hi total: SALE/TRANSFER bills +
        # aaj issue hue indents (issued_at aaj ka).
        "today_sale": ("""SELECT
            (SELECT COALESCE(SUM(total_amount),0) FROM sales_bills
             WHERE company_id=%s AND bill_date=CURRENT_DATE
               AND status='FINAL' AND bill_type IN ('SALE','TRANSFER'))
            + (SELECT COALESCE(SUM(COALESCE(NULLIF(total_amount,0),
                 (SELECT COALESCE(SUM(COALESCE(ii.amount,
                     ii.qty*COALESCE(ii.rate,0))),0)
                  FROM indent_items ii WHERE ii.indent_id=i.id))),0)
               FROM indents i WHERE i.company_id=%s
                 AND i.status='ISSUED'
                 AND COALESCE(i.issued_at::date,i.indent_date)=CURRENT_DATE)""",
            (cid, cid)),
        "today_purchase": ("""SELECT COALESCE(SUM(invoice_amount),0) FROM grn
                              WHERE company_id=%s
                                AND COALESCE(invoice_date, grn_date)=CURRENT_DATE""", (cid,)),
        "stock_value": ("""SELECT COALESCE(SUM(s.qty * COALESCE(i.purchase_price,0)),0)
                           FROM stock s JOIN items i ON i.id=s.item_id
                           WHERE s.company_id=%s""", (cid,)),
        "low_stock": ("""SELECT COUNT(*) FROM items i
                         LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=i.company_id
                         WHERE i.company_id=%s AND COALESCE(i.reorder_min,0) > 0
                           AND COALESCE(s.qty,0) <= i.reorder_min""", (cid,)),
        "pending_indents": ("""SELECT COUNT(*) FROM indents
                               WHERE company_id=%s AND status IN ('PENDING','AUTHORIZED','FINAL')""", (cid,)),
        "users": ("SELECT COUNT(*) FROM users WHERE company_id=%s", (cid,)),
        "departments": ("""SELECT COUNT(*) FROM departments
                           WHERE company_id=%s AND is_active=TRUE""", (cid,)),
    }
    summary = {key: 0 for key in queries}
    try:
        conn = get_db()
    except Exception:
        return summary
    try:
        cur = conn.cursor()
        for key, (sql, params) in queries.items():
            try:
                cur.execute(sql, params)
                row = cur.fetchone()
                summary[key] = row[0] if row and row[0] is not None else 0
            except Exception:
                conn.rollback()
        cur.close()
    finally:
        conn.close()
    return summary


def _admin_analytics(user):
    """Premium dashboard data: trend, comparison, category, top items,
    alerts, approvals, activity. Har query fail-safe (500 kabhi nahi)."""
    cid = user["company_id"]
    out = {"trend_labels": [], "trend_sale": [], "trend_purchase": [],
           "week_sale": 0, "prev_week_sale": 0, "month_sale": 0,
           "prev_month_sale": 0, "week_change": None, "month_change": None,
           "categories": [], "top_items": [], "low_stock_list": [],
           "expiry_list": [], "pending_approvals": 0, "approvals": [],
           "activity": [], "today_bills": 0, "avg_bill": 0,
           "staff_present": 0, "staff_total": 0, "customer_due": 0,
           "supplier_due": 0, "expense_month": 0}
    def q(cur, sql, params):
        try:
            cur.execute(sql, params)
            return cur.fetchall()
        except Exception:
            return []
    try:
        conn = get_db()
    except Exception:
        return out
    try:
        cur = conn.cursor()
        rows = q(cur, """SELECT d::date,
                           COALESCE(SUM(b.total_amount),0)
                           + COALESCE((SELECT SUM(COALESCE(NULLIF(i.total_amount,0),
                               (SELECT COALESCE(SUM(COALESCE(ii.amount,
                                   ii.qty*COALESCE(ii.rate,0))),0)
                                FROM indent_items ii WHERE ii.indent_id=i.id)))
                             FROM indents i WHERE i.company_id=%s
                               AND i.status='ISSUED'
                               AND COALESCE(i.issued_at::date,i.indent_date)=d::date),0)
                         FROM generate_series(CURRENT_DATE-13, CURRENT_DATE, '1 day') d
                         LEFT JOIN sales_bills b ON b.bill_date=d::date
                           AND b.company_id=%s AND b.status='FINAL'
                           AND b.bill_type IN ('SALE','TRANSFER')
                         GROUP BY d ORDER BY d""", (cid, cid))
        out["trend_labels"] = [str(r[0])[5:] for r in rows]
        out["trend_sale"] = [float(r[1] or 0) for r in rows]
        rows = q(cur, """SELECT d::date, COALESCE(SUM(g.invoice_amount),0)
                         FROM generate_series(CURRENT_DATE-13, CURRENT_DATE, '1 day') d
                         LEFT JOIN grn g ON COALESCE(g.invoice_date,g.grn_date)=d::date
                           AND g.company_id=%s
                         GROUP BY d ORDER BY d""", (cid,))
        out["trend_purchase"] = [float(r[1] or 0) for r in rows]
        def scalar(sql, params=(cid,)):
            r = q(cur, sql, params)
            return float(r[0][0] or 0) if r else 0
        out["week_sale"] = scalar(_merged_total_sql("bill_date>CURRENT_DATE-7",
            "COALESCE(i.issued_at::date,i.indent_date)>CURRENT_DATE-7"),
            (cid, cid))
        out["prev_week_sale"] = scalar(_merged_total_sql(
            "bill_date>CURRENT_DATE-14 AND bill_date<=CURRENT_DATE-7",
            "COALESCE(i.issued_at::date,i.indent_date)>CURRENT_DATE-14 "
            "AND COALESCE(i.issued_at::date,i.indent_date)<=CURRENT_DATE-7"),
            (cid, cid))
        out["month_sale"] = scalar(_merged_total_sql(
            "bill_date>=date_trunc('month',CURRENT_DATE)",
            "COALESCE(i.issued_at::date,i.indent_date)"
            ">=date_trunc('month',CURRENT_DATE)"), (cid, cid))
        out["prev_month_sale"] = scalar(_merged_total_sql(
            "bill_date>=date_trunc('month',CURRENT_DATE)-interval '1 month' "
            "AND bill_date<date_trunc('month',CURRENT_DATE)",
            "COALESCE(i.issued_at::date,i.indent_date)"
            ">=date_trunc('month',CURRENT_DATE)-interval '1 month' "
            "AND COALESCE(i.issued_at::date,i.indent_date)"
            "<date_trunc('month',CURRENT_DATE)"), (cid, cid))
        for cur_key, prev_key, change_key in (
                ("week_sale", "prev_week_sale", "week_change"),
                ("month_sale", "prev_month_sale", "month_change")):
            if out[prev_key] > 0:
                out[change_key] = round((out[cur_key] - out[prev_key]) * 100.0 / out[prev_key], 1)
        out["today_bills"] = int(scalar("""SELECT
            (SELECT COUNT(*) FROM sales_bills WHERE company_id=%s
               AND status='FINAL' AND bill_type IN ('SALE','TRANSFER')
               AND bill_date=CURRENT_DATE)
            + (SELECT COUNT(*) FROM indents WHERE company_id=%s
                 AND status='ISSUED'
                 AND COALESCE(issued_at::date,indent_date)=CURRENT_DATE)""",
            (cid, cid)))
        out["avg_bill"] = scalar("""SELECT COALESCE(AVG(total_amount),0) FROM sales_bills
            WHERE company_id=%s AND status='FINAL' AND bill_date>CURRENT_DATE-30""")
        out["categories"] = [{"name": r[0] or "Other", "amount": float(r[1] or 0)}
            for r in q(cur, """SELECT COALESCE(i.category,'Other'), SUM(bi.line_total)
                FROM sales_bill_items bi JOIN sales_bills b ON b.id=bi.bill_id
                JOIN items i ON i.id=bi.item_id
                WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER') AND b.bill_date>CURRENT_DATE-30
                GROUP BY i.category ORDER BY 2 DESC LIMIT 6""", (cid,))]
        out["top_items"] = [{"name": r[0], "qty": float(r[1] or 0), "amount": float(r[2] or 0)}
            for r in q(cur, """SELECT i.name, SUM(bi.qty), SUM(bi.line_total)
                FROM sales_bill_items bi JOIN sales_bills b ON b.id=bi.bill_id
                JOIN items i ON i.id=bi.item_id
                WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER') AND b.bill_date>CURRENT_DATE-30
                GROUP BY i.name ORDER BY 3 DESC LIMIT 5""", (cid,))]
        out["low_stock_list"] = [{"name": r[0], "qty": float(r[1] or 0), "min": float(r[2] or 0)}
            for r in q(cur, """SELECT i.name, COALESCE(s.qty,0), i.reorder_min
                FROM items i LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=i.company_id
                WHERE i.company_id=%s AND COALESCE(i.reorder_min,0)>0
                  AND COALESCE(s.qty,0)<=i.reorder_min
                ORDER BY COALESCE(s.qty,0) LIMIT 8""", (cid,))]
        out["expiry_list"] = [{"name": r[0], "batch": r[1] or "-", "expiry": str(r[2]), "qty": float(r[3] or 0)}
            for r in q(cur, """SELECT i.name, sb.batch_no, sb.expiry_date, sb.qty
                FROM stock_batches sb JOIN items i ON i.id=sb.item_id
                WHERE sb.company_id=%s AND sb.expiry_date IS NOT NULL
                  AND sb.expiry_date<=CURRENT_DATE+7 AND sb.qty>0
                ORDER BY sb.expiry_date LIMIT 8""", (cid,))]
        out["pending_approvals"] = int(scalar(
            "SELECT COUNT(*) FROM approvals WHERE company_id=%s AND status='PENDING'"))
        out["approvals"] = [{"id": r[0], "type": r[1], "title": r[2] or "", "amount": float(r[3] or 0)}
            for r in q(cur, """SELECT id, approval_type, title, amount FROM approvals
                WHERE company_id=%s AND status='PENDING' ORDER BY id DESC LIMIT 5""", (cid,))]
        out["activity"] = [{"action": r[0], "entity": r[1], "details": r[2] or "", "at": str(r[3])[:16]}
            for r in q(cur, """SELECT action, entity, details, created_at FROM audit_log
                WHERE company_id=%s ORDER BY id DESC LIMIT 8""", (cid,))]
        out["staff_total"] = int(scalar(
            "SELECT COUNT(*) FROM staff WHERE company_id=%s AND is_active=TRUE"))
        out["staff_present"] = int(scalar("""SELECT COUNT(*) FROM attendance
            WHERE company_id=%s AND att_date=CURRENT_DATE AND status IN ('PRESENT','HALF')"""))
        out["customer_due"] = scalar(
            "SELECT COALESCE(SUM(outstanding),0) FROM departments WHERE company_id=%s")
        out["supplier_due"] = scalar("""SELECT COALESCE(SUM(g.invoice_amount
            - COALESCE(g.paid_amount,0)),0) FROM grn g WHERE g.company_id=%s""")
        out["expense_month"] = scalar("""SELECT COALESCE(SUM(amount),0) FROM expense_entries
            WHERE company_id=%s AND entry_type='EXPENSE'
              AND entry_date>=date_trunc('month',CURRENT_DATE)""")
        cur.close()
    finally:
        conn.close()
    return out


# ---------- Home ----------
@app.route("/home")
def home():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    if user["role"] in ("store", "veg"):
        finalize_due_veg_orders(user["company_id"])
    if user["role"] == "store":
        return render_template("store_home.html",
                               user_name=user["full_name"] or user["user_id"],
                               role=user["role"], summary=_admin_summary(user),
                               analytics=_admin_analytics(user))
    if user["role"] == "admin":
        return render_template("admin_home.html",
                               user_name=user["full_name"] or user["user_id"],
                               role=user["role"], summary=_admin_summary(user),
                               analytics=_admin_analytics(user))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, name FROM departments WHERE company_id=%s AND is_active=TRUE ORDER BY id", (user["company_id"],))
    departments = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
    cur.execute("SELECT id FROM departments WHERE company_id=%s AND name='Store' AND is_active=TRUE LIMIT 1", (user["company_id"],))
    srow = cur.fetchone()
    store_dept_id = srow[0] if srow else (departments[0]["id"] if departments else None)
    cur.close()
    conn.close()
    perms = user_perms(user["id"])

    if user["role"] == "veg":
        return render_template("veg_home.html", departments=departments,
                               user_name=user["full_name"] or user["user_id"],
                               role=user["role"], perms=perms,
                               today=(date.today() + timedelta(days=1)).isoformat())

    return render_template("home.html", departments=departments,
                           user_name=user["full_name"] or user["user_id"],
                           role=user["role"], perms=perms,
                           today=date.today().isoformat(),
                           store_dept_id=store_dept_id)


# ---------- Indent listing API ----------
@app.route("/api/indents")
def api_indents():
    user = current_user()
    if not user:
        return jsonify({"indents": []}), 401
    finalize_due_veg_orders(user["company_id"])
    dept = request.args.get("dept")
    date_q = request.args.get("date")
    indent_type = request.args.get("type", "STORE")
    conn = get_db()
    cur = conn.cursor()
    if dept:
        cur.execute("""SELECT i.id, i.indent_type, i.status, COALESCE(u.full_name, u.user_id)
                       FROM indents i JOIN users u ON u.id=i.created_by
                       WHERE i.department_id=%s AND i.indent_date=%s AND i.indent_type=%s
                         AND i.company_id=%s
                       ORDER BY i.id DESC""",
                    (dept, date_q, indent_type, user["company_id"]))
    else:
        cur.execute("""SELECT i.id, i.indent_type, i.status, COALESCE(u.full_name, u.user_id)
                       FROM indents i JOIN users u ON u.id=i.created_by
                       WHERE i.company_id=%s AND i.indent_date=%s AND i.indent_type=%s
                       ORDER BY i.id DESC""",
                    (user["company_id"], date_q, indent_type))
    rows = [{"id": r[0], "indent_type": r[1], "status": r[2], "created_by_name": r[3]} for r in cur.fetchall()]
    cur.close()
    conn.close()
    return jsonify({"indents": rows})


@app.route("/api/indents/all")
def api_indents_all():
    user = current_user()
    if not user:
        return jsonify({"items": []}), 401
    finalize_due_veg_orders(user["company_id"])
    date_q = request.args.get("date")
    indent_type = request.args.get("type", "VEG")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT it.name, it.category, it.unit, SUM(ii.qty) as total_qty
                   FROM indent_items ii JOIN indents i ON i.id = ii.indent_id JOIN items it ON it.id = ii.item_id
                   WHERE i.company_id=%s AND i.indent_date=%s AND i.indent_type=%s
                   GROUP BY it.id, it.name, it.category, it.unit ORDER BY it.category, it.name""",
                (user["company_id"], date_q, indent_type))
    rows = [{"name": r[0], "category": r[1], "unit": r[2], "total_qty": float(r[3])} for r in cur.fetchall()]
    grouped = {}
    for r in rows:
        grouped.setdefault(r["category"] or "Store", []).append(r)
    cur.close()
    conn.close()
    return jsonify({"grouped": grouped})


# ---------- Departments admin ----------
@app.route("/admin/departments")
def admin_departments():
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT id, name, is_active, COALESCE(code,''),
                          COALESCE(outstanding,0), COALESCE(credit_limit,0)
                   FROM departments WHERE company_id=%s ORDER BY id""",
                (user["company_id"],))
    depts = [{"id": r[0], "name": r[1], "is_active": r[2], "code": r[3],
              "outstanding": float(r[4] or 0),
              "credit_limit": float(r[5] or 0)} for r in cur.fetchall()]
    try:
        next_code = next_master_code(cur, "departments", user["company_id"])
    except Exception:
        next_code = ""
    cur.close()
    conn.close()
    return render_template("admin_departments.html", departments=depts,
                           next_code=next_code,
                           is_admin=user["role"] == "admin")


@app.route("/admin/departments/add", methods=["POST"])
def add_department():
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    name = request.form.get("name", "").strip()
    if name:
        conn = get_db()
        cur = conn.cursor()
        try:
            code = resolve_master_code(cur, "departments",
                                       user["company_id"],
                                       request.form.get("code", ""))
            cur.execute("INSERT INTO departments (company_id, code, name) VALUES (%s,%s,%s)",
                        (user["company_id"], code, name))
            conn.commit()
            flash(f"Department (Customer) ban gaya — code {code}")
        except Exception as exc:
            conn.rollback()
            flash(friendly_error(exc))
        cur.close()
        conn.close()
    return redirect(url_for("admin_departments"))


@app.route("/admin/departments/rename/<int:did>", methods=["POST"])
def rename_department(did):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    name = request.form.get("name", "").strip()
    if name:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("UPDATE departments SET name=%s WHERE id=%s AND company_id=%s", (name, did, user["company_id"]))
        conn.commit()
        cur.close()
        conn.close()
    return redirect(url_for("admin_departments"))


@app.route("/admin/departments/delete/<int:did>", methods=["POST"])
def delete_department(did):
    user = current_user()
    if not user or (user["role"] != "admin" and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE departments SET is_active=FALSE WHERE id=%s AND company_id=%s", (did, user["company_id"]))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for("admin_departments"))


@app.route("/admin/departments/toggle/<int:did>", methods=["POST"])
def toggle_department(did):
    user = current_user()
    if not user or (user["role"] != "admin" and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE departments SET is_active = NOT is_active WHERE id=%s AND company_id=%s", (did, user["company_id"]))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for("admin_departments"))


@app.route("/admin/departments/assign/<int:did>")
def department_assign(did):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s", (did, user["company_id"]))
    drow = cur.fetchone()
    if not drow:
        cur.close()
        conn.close()
        return redirect(url_for("admin_departments"))
    dept_name = drow[0]

    cur.execute("""SELECT di.item_id, i.category, di.fixed_qty
                   FROM department_items di JOIN items i ON i.id = di.item_id
                   WHERE di.department_id=%s""", (did,))
    assigned_veg, assigned_store, fixed_qtys = set(), set(), {}
    for iid, cat, fq in cur.fetchall():
        if cat:
            assigned_veg.add(iid)
        else:
            assigned_store.add(iid)
        if fq is not None:
            fixed_qtys[iid] = float(fq)
    cur.close()
    conn.close()
    return render_template("department_assign.html", dept_id=did, dept_name=dept_name,
                           assigned_veg=assigned_veg, assigned_store=assigned_store,
                           fixed_qtys=fixed_qtys)


@app.route("/api/items/by_type")
def api_items_by_type():
    user = current_user()
    if not user:
        return jsonify({"items": []}), 401
    item_type = request.args.get("type", "VEG")
    conn = get_db()
    cur = conn.cursor()
    if item_type == "VEG":
        cur.execute("SELECT id, name, category, unit FROM items WHERE company_id=%s AND item_type='VEG' AND is_active=TRUE ORDER BY category, name", (user["company_id"],))
    else:
        cur.execute("SELECT id, name, category, unit FROM items WHERE company_id=%s AND item_type='STORE' AND is_active=TRUE ORDER BY category, name", (user["company_id"],))
    items = [{"id": r[0], "name": r[1], "category": r[2], "unit": r[3]} for r in cur.fetchall()]
    cur.close()
    conn.close()
    return jsonify({"items": items})


@app.route("/admin/departments/assign/<int:did>/save", methods=["POST"])
def save_department_assign(did):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "dept_manage" not in user_perms(user["id"])):
        return jsonify({"error": "auth"}), 401

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM departments WHERE id=%s AND company_id=%s", (did, user["company_id"]))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Invalid dept"}), 404

    data = request.get_json()
    item_type = data.get("type", "VEG")
    items_raw = data.get("items")
    if items_raw is None:
        items_raw = [{"id": iid, "fixed_qty": None} for iid in data.get("item_ids", [])]

    if item_type == "VEG":
        cur.execute("DELETE FROM department_items WHERE department_id=%s AND item_id IN (SELECT id FROM items WHERE item_type='VEG' AND company_id=%s)", (did, user["company_id"]))
    else:
        cur.execute("DELETE FROM department_items WHERE department_id=%s AND item_id IN (SELECT id FROM items WHERE item_type='STORE' AND company_id=%s)", (did, user["company_id"]))

    for it in items_raw:
        if isinstance(it, dict):
            iid = it.get("id")
            fq = it.get("fixed_qty")
        else:
            iid, fq = it, None
        if iid is None:
            continue
        if fq == "" or fq is None:
            fq = None
        else:
            try:
                fq = float(fq)
            except Exception:
                fq = None
        cur.execute("""INSERT INTO department_items (department_id, item_id, fixed_qty)
                       VALUES (%s,%s,%s)
                       ON CONFLICT (department_id, item_id) DO UPDATE SET fixed_qty = EXCLUDED.fixed_qty""",
                    (did, iid, fq))

    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"ok": True})


# ---------- Users admin ----------
@app.route("/admin/users")
def admin_users():
    user = current_user()
    if not user or (user["role"] != "admin" and "user_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, user_id, full_name, role, is_active FROM users WHERE company_id=%s ORDER BY id", (user["company_id"],))
    users = [{"id": r[0], "user_id": r[1], "full_name": r[2], "role": r[3], "is_active": r[4]} for r in cur.fetchall()]
    perm_map = {}
    for u in users:
        cur.execute("SELECT permission FROM user_permissions WHERE user_id=%s", (u["id"],))
        perm_map[u["id"]] = [r[0] for r in cur.fetchall()]
    cur.close()
    conn.close()
    all_perms = ["user_manage", "dept_manage", "indent_punch", "indent_authorize", "item_manage", "stock_manage", "veg_issue"]
    return render_template("admin_users.html", users=users, perm_map=perm_map, all_perms=all_perms, current_user_id=user["id"])


@app.route("/admin/users/add", methods=["POST"])
def add_user():
    user = current_user()
    if not user or (user["role"] != "admin" and "user_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    uid = request.form.get("user_id", "").strip()
    pwd = request.form.get("password", "")
    full_name = request.form.get("full_name", "").strip()
    role = request.form.get("role", "staff")
    perms = request.form.getlist("perms")
    if uid and pwd:
        conn = get_db()
        cur = conn.cursor()
        try:
            cur.execute("SELECT COALESCE(user_limit,0) FROM companies WHERE id=%s",
                        (user["company_id"],))
            limit_row = cur.fetchone()
            if limit_row and limit_row[0]:
                cur.execute("""SELECT COUNT(*) FROM users
                               WHERE company_id=%s AND is_active=TRUE""",
                            (user["company_id"],))
                if cur.fetchone()[0] >= limit_row[0]:
                    flash("User limit poori ho gayi hai. Membership upgrade karo.")
                    cur.close(); conn.close()
                    return redirect(url_for("admin_users"))
            cur.execute("INSERT INTO users (company_id, user_id, password_hash, full_name, role) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                        (user["company_id"], uid, generate_password_hash(pwd), full_name, role))
            new_id = cur.fetchone()[0]
            for p in perms:
                cur.execute("INSERT INTO user_permissions (user_id, permission) VALUES (%s,%s)", (new_id, p))
            pin = request.form.get("pin", "").strip()
            if pin:
                set_user_pin(cur, user["company_id"], new_id, pin)
            conn.commit()
            flash(f"User {uid} ban gaya." + (" PIN login bhi set hai." if pin else ""))
        except Exception as e:
            conn.rollback()
            flash(friendly_error(e))
        finally:
            cur.close()
            conn.close()
    return redirect(url_for("admin_users"))


@app.route("/admin/users/edit/<int:uid>", methods=["GET", "POST"])
def edit_user(uid):
    user = current_user()
    if not user or (user["role"] != "admin" and "user_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        role = request.form.get("role", "staff")
        pwd = request.form.get("password", "").strip()
        perms = request.form.getlist("perms")
        try:
            if pwd:
                cur.execute("UPDATE users SET full_name=%s, role=%s, password_hash=%s WHERE id=%s AND company_id=%s",
                            (full_name, role, generate_password_hash(pwd), uid, user["company_id"]))
            else:
                cur.execute("UPDATE users SET full_name=%s, role=%s WHERE id=%s AND company_id=%s",
                            (full_name, role, uid, user["company_id"]))
            cur.execute("DELETE FROM user_permissions WHERE user_id=%s", (uid,))
            for p in perms:
                cur.execute("INSERT INTO user_permissions (user_id, permission) VALUES (%s,%s)", (uid, p))
            pin = request.form.get("pin", "").strip()
            if pin:
                set_user_pin(cur, user["company_id"], uid, pin)
            conn.commit()
            flash("User save ho gaya." + (" PIN bhi set ho gaya." if pin else ""))
        except Exception as e:
            conn.rollback()
            flash(friendly_error(e))
        finally:
            cur.close()
            conn.close()
        return redirect(url_for("admin_users"))
    cur.execute("SELECT id, user_id, full_name, role, is_active FROM users WHERE id=%s AND company_id=%s", (uid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return redirect(url_for("admin_users"))
    edit_u = {"id": row[0], "user_id": row[1], "full_name": row[2], "role": row[3], "is_active": row[4]}
    cur.execute("SELECT permission FROM user_permissions WHERE user_id=%s", (uid,))
    edit_perms = [r[0] for r in cur.fetchall()]
    cur.close()
    conn.close()
    all_perms = ["user_manage", "dept_manage", "indent_punch", "indent_authorize", "item_manage", "stock_manage", "veg_issue"]
    return render_template("edit_user.html", edit_u=edit_u, edit_perms=edit_perms, all_perms=all_perms)


@app.route("/admin/users/delete/<int:uid>", methods=["POST"])
def delete_user(uid):
    user = current_user()
    if not user or (user["role"] != "admin" and "user_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    if uid == user["id"]:
        flash("You cannot delete yourself")
        return redirect(url_for("admin_users"))
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET is_active=FALSE WHERE id=%s AND company_id=%s", (uid, user["company_id"]))
        conn.commit()
        flash("User deactivated")
    except Exception as e:
        conn.rollback()
        flash(friendly_error(e))
    finally:
        cur.close()
        conn.close()
    return redirect(url_for("admin_users"))


@app.route("/admin/users/toggle/<int:uid>", methods=["POST"])
def toggle_user(uid):
    user = current_user()
    if not user or (user["role"] != "admin" and "user_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE users SET is_active = NOT is_active WHERE id=%s AND company_id=%s", (uid, user["company_id"]))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for("admin_users"))


# ---------- Items master ----------
@app.route("/admin/items")
def admin_items():
    """Purana 4-field item master band — Boss ko naya 9-tab wala hi dikhe.

    Dashboard/store/admin/settings har jagah ke links bhi /masters-pro/items
    par hain; ye redirect purane bookmark/recent-menu ke liye hai.
    """
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    return redirect("/masters-pro/items")


@app.route("/admin/items/add", methods=["POST"])
def add_item():
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    payload = request.get_json(silent=True)
    wants_json = bool(payload) or request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if payload and isinstance(payload, dict) and isinstance(payload.get("items"), list):
        raw_items = payload["items"]
        default_type = str(payload.get("item_type", "VEG")).strip().upper()
    elif payload and isinstance(payload, dict):
        raw_items = [payload]
        default_type = str(payload.get("item_type", "VEG")).strip().upper()
    else:
        raw_items = [{
            "name": request.form.get("name", ""),
            "category": request.form.get("category", ""),
            "unit": request.form.get("unit", "KG"),
            "item_type": request.form.get("item_type", "VEG"),
        }]
        default_type = "VEG"

    normalized = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name", "")).strip()
        category = str(raw.get("category", "")).strip() or None
        unit = str(raw.get("unit", "KG")).strip() or "KG"
        item_type = str(raw.get("item_type", default_type)).strip().upper()
        if not name:
            continue
        if item_type not in ("VEG", "STORE"):
            item_type = "VEG"
        normalized.append({"name": name, "category": category, "unit": unit,
                           "item_type": item_type,
                           "code": str(raw.get("code", "")).strip()})
    if not normalized:
        if wants_json:
            return jsonify({"ok": False, "error": "Enter at least one item name"}), 400
        flash("Enter at least one item name")
        return redirect("/masters-pro/items")

    conn = get_db()
    cur = conn.cursor()
    created = []
    try:
        for item in normalized:
            cur.execute("""SELECT id FROM items
                           WHERE company_id=%s AND item_type=%s AND LOWER(name)=LOWER(%s)
                             AND is_active=TRUE LIMIT 1""",
                        (user["company_id"], item["item_type"], item["name"]))
            if cur.fetchone():
                continue
            code = resolve_master_code(cur, "items", user["company_id"],
                                       item.get("code", ""))
            cur.execute("""INSERT INTO items (company_id, code, name, item_type, category, unit)
                           VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (user["company_id"], code, item["name"], item["item_type"], item["category"], item["unit"]))
            item_id = cur.fetchone()[0]
            created.append({"id": item_id, "code": code, **item})
        conn.commit()
    except Exception as exc:
        conn.rollback()
        cur.close()
        conn.close()
        if wants_json:
            return jsonify({"ok": False, "error": friendly_error(exc)}), 400
        flash(friendly_error(exc))
        return redirect("/masters-pro/items")
    cur.close()
    conn.close()
    if wants_json:
        skipped = len(normalized) - len(created)
        return jsonify({"ok": True, "items": created, "created": len(created), "skipped": skipped})
    if created:
        flash(f"{len(created)} item(s) added")
    else:
        flash("Items already exist")
    return redirect("/masters-pro/items")


@app.route("/admin/items/edit/<int:iid>", methods=["POST"])
def edit_item(iid):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    wants_json = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip() or None
    unit = request.form.get("unit", "KG").strip()
    icon_url = request.form.get("icon_url", "").strip() or None
    item_type = request.form.get("item_type", "VEG").strip().upper()
    if item_type not in ("VEG", "STORE"):
        item_type = "VEG"
    if name:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("""UPDATE items SET name=%s, item_type=%s, category=%s, unit=%s, icon_url=%s
                       WHERE id=%s AND company_id=%s""",
                    (name, item_type, category, unit, icon_url, iid, user["company_id"]))
        conn.commit()
        cur.close()
        conn.close()
        if wants_json:
            return jsonify({"ok": True})
    elif wants_json:
        return jsonify({"ok": False, "error": "Item name is required"}), 400
    return redirect("/masters-pro/items")


@app.route("/admin/items/delete/<int:iid>", methods=["POST"])
def delete_item(iid):
    user = current_user()
    if not user or (user["role"] != "admin" and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    wants_json = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    mode = "deleted"
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM items WHERE id=%s AND company_id=%s", (iid, user["company_id"]))
        if not cur.fetchone():
            flash("Item not found")
        else:
            try:
                cur.execute("DELETE FROM items WHERE id=%s AND company_id=%s", (iid, user["company_id"]))
                if cur.rowcount:
                    conn.commit()
                    flash("Item deleted")
                else:
                    conn.rollback()
                    flash("Item not found")
            except Exception:
                conn.rollback()
                cur.execute("UPDATE items SET is_active=FALSE WHERE id=%s AND company_id=%s",
                            (iid, user["company_id"]))
                conn.commit()
                mode = "deactivated"
                flash("Item is in use, so it was removed from the active item list")
    finally:
        cur.close()
        conn.close()
    if wants_json:
        return jsonify({"ok": True, "mode": mode})
    return redirect("/masters-pro/items")


@app.route("/admin/items/icon/<int:iid>", methods=["POST"])
def admin_item_icon(iid):
    user = current_user()
    if not user or (user["role"] not in ["admin", "store"] and "item_manage" not in user_perms(user["id"])):
        return redirect(url_for("home"))
    icon_url = request.form.get("icon_url", "").strip()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE items SET icon_url=%s WHERE id=%s AND company_id=%s", (icon_url or None, iid, user["company_id"]))
    conn.commit()
    cur.close()
    conn.close()
    return redirect("/masters-pro/items")


# ---------- Stock management ----------
@app.route("/store/stock")
def store_stock():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT i.id, i.name, i.category, i.unit, COALESCE(s.qty, 0) as qty,
                          COALESCE(i.purchase_price, 0)
                   FROM items i
                   LEFT JOIN stock s ON s.item_id = i.id AND s.company_id = %s
                   WHERE i.company_id = %s AND i.is_active = TRUE
                   ORDER BY i.category NULLS LAST, i.name""",
                (user["company_id"], user["company_id"]))
    items = [{"id": r[0], "name": r[1], "category": r[2] or "Other", "unit": r[3],
              "qty": float(r[4]), "rate": float(r[5] or 0)} for r in cur.fetchall()]
    cur.close()
    conn.close()
    # Issue to Kitchen yahan nahi — woh Stock Transfer screen par hai (Boss).
    return render_template("store_stock.html", items=items)


@app.route("/store/stock/count", methods=["POST"])
def stock_count():
    """Physical count: pehle action=preview se variance dekho, phir
    action=approve par stock theek hota hai. 0 count bhi valid hai
    (pehle qty>0 wale hi jaate the, isliye khali item count hota hi nahi tha).
    """
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"error": "auth"}), 401
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"ok": False, "error": "Invalid request"}), 400
    if not isinstance(data.get("items"), list) or not data["items"]:
        return jsonify({"ok": False, "error": "Kam se kam ek item ka count bharo"}), 400
    action = str(data.get("action", "approve")).lower()
    if action not in ("preview", "approve"):
        return jsonify({"ok": False, "error": "Invalid action"}), 400
    try:
        if any(not isinstance(item, dict) for item in data["items"]):
            raise ValueError("Invalid stock count item")
        entries = [(int(it["id"]), _decimal(it.get("qty"), "quantity")) for it in data["items"]]
        if any(qty < 0 for _, qty in entries):
            raise ValueError("Stock quantity negative nahi ho sakti")
        if len({item_id for item_id, _ in entries}) != len(entries):
            raise ValueError("Ek item count mein ek hi baar aayega")
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": friendly_error(exc)}), 400
    conn = get_db()
    cur = conn.cursor()
    try:
        lines = []
        for item_id, counted_qty in entries:
            cur.execute("""SELECT i.name, i.unit, COALESCE(i.purchase_price,0)
                           FROM items i
                           WHERE i.id=%s AND i.company_id=%s AND i.is_active=TRUE""",
                        (item_id, user["company_id"]))
            item = cur.fetchone()
            if not item:
                conn.rollback()
                return jsonify({"ok": False, "error": "Invalid item"}), 400
            cur.execute("SELECT qty FROM stock WHERE company_id=%s AND item_id=%s FOR UPDATE",
                        (user["company_id"], item_id))
            srow = cur.fetchone()
            system_qty = Decimal(str(srow[0])) if srow else Decimal("0")
            variance = counted_qty - system_qty
            lines.append({"id": item_id, "name": item[0], "unit": item[1] or "",
                          "system_qty": float(system_qty),
                          "counted_qty": float(counted_qty),
                          "variance": float(variance),
                          "variance_value": float(variance * Decimal(str(item[2] or 0)))})
            if action == "approve" and variance != 0:
                cur.execute("""INSERT INTO stock (company_id, item_id, qty) VALUES (%s, %s, %s)
                               ON CONFLICT (company_id, item_id) DO UPDATE SET qty=%s, updated_at=NOW()
                               RETURNING qty""",
                            (user["company_id"], item_id, counted_qty, counted_qty))
                balance = cur.fetchone()[0]
                cur.execute("""INSERT INTO stock_ledger
                               (company_id, item_id, ref_type, qty_change, balance_after, remarks, created_by)
                               VALUES (%s, %s, 'COUNT', %s, %s, %s, %s)""",
                            (user["company_id"], item_id, variance, balance,
                             f"Physical count approve: {system_qty} -> {counted_qty}",
                             user["id"]))
        if action == "approve":
            conn.commit()
        else:
            conn.rollback()
    except Exception as exc:
        conn.rollback()
        return jsonify({"ok": False, "error": friendly_error(exc)}), 500
    finally:
        cur.close()
        conn.close()
    changed = [l for l in lines if l["variance"] != 0]
    return jsonify({"ok": True, "action": action, "lines": lines,
                    "changed": len(changed),
                    "variance_value": sum(l["variance_value"] for l in lines)})


@app.route("/store/issue", methods=["POST"])
def store_issue_manual():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"error": "auth"}), 401
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"ok": False, "error": "Invalid request"}), 400
    if not isinstance(data.get("items"), list) or not data["items"]:
        return jsonify({"ok": False, "error": "Select at least one item"}), 400
    try:
        if any(not isinstance(item, dict) for item in data["items"]):
            raise ValueError("Invalid issue item")
        department_id = int(data.get("department_id"))
        entries = [(int(it["id"]), _decimal(it.get("qty"), "quantity"), it.get("name", "")) for it in data["items"]]
        if any(qty <= 0 for _, qty, _ in entries):
            raise ValueError("Issue quantity must be greater than zero")
        if len({item_id for item_id, _, _ in entries}) != len(entries):
            raise ValueError("An item can only appear once in an issue")
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": friendly_error(exc)}), 400
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s AND is_active=TRUE",
                    (department_id, user["company_id"]))
        department = cur.fetchone()
        if not department:
            return jsonify({"ok": False, "error": "Select a valid department"}), 400
        for item_id, qty, name in entries:
            cur.execute("SELECT id FROM items WHERE id=%s AND company_id=%s AND item_type='STORE' AND is_active=TRUE",
                        (item_id, user["company_id"]))
            if not cur.fetchone():
                conn.rollback()
                return jsonify({"ok": False, "error": "Invalid store item"}), 400
            cur.execute("""INSERT INTO stock (company_id, item_id, qty) VALUES (%s, %s, 0)
                           ON CONFLICT (company_id, item_id) DO NOTHING""",
                        (user["company_id"], item_id))
            cur.execute("SELECT qty FROM stock WHERE company_id=%s AND item_id=%s FOR UPDATE",
                        (user["company_id"], item_id))
            current = Decimal(str(cur.fetchone()[0]))
            new_qty = current - qty
            if new_qty < 0:
                conn.rollback()
                return jsonify({"ok": False, "error": f"Insufficient stock: {name or item_id}"}), 400
            cur.execute("UPDATE stock SET qty=%s, updated_at=NOW() WHERE company_id=%s AND item_id=%s",
                        (new_qty, user["company_id"], item_id))
            cur.execute("""INSERT INTO stock_ledger
                           (company_id, item_id, ref_type, department_id, qty_change, balance_after, remarks, created_by)
                           VALUES (%s, %s, 'ISSUE', %s, %s, %s, %s, %s)""",
                        (user["company_id"], item_id, department_id, -qty, new_qty,
                         f"Manual issue to {department[0]}", user["id"]))
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return jsonify({"ok": False, "error": friendly_error(exc)}), 500
    finally:
        cur.close()
        conn.close()
    return jsonify({"ok": True})


@app.route("/store/stock/ledger")
def stock_ledger():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    page = max(1, request.args.get("page", 1, type=int) or 1)
    page_size = 100
    cur.execute("SELECT COUNT(*) FROM stock_ledger WHERE company_id=%s", (user["company_id"],))
    total_entries = cur.fetchone()[0]
    page_count = max(1, (total_entries + page_size - 1) // page_size)
    page = min(page, page_count)
    cur.execute("""SELECT sl.id, i.name, sl.qty_change, sl.ref_type, sl.remarks, sl.created_at,
                          COALESCE(u.full_name, u.user_id), d.name, sl.balance_after, sl.ref_id
                   FROM stock_ledger sl JOIN items i ON i.id = sl.item_id JOIN users u ON u.id = sl.created_by
                   LEFT JOIN departments d ON d.id = sl.department_id
                   WHERE sl.company_id = %s ORDER BY sl.id DESC LIMIT %s OFFSET %s""",
                (user["company_id"], page_size, (page - 1) * page_size))
    entries = [{"id": r[0], "item": r[1], "change": float(r[2]), "ref": r[3], "remarks": r[4],
                "date": str(r[5]), "by": r[6], "department": r[7], "balance": r[8], "ref_id": r[9]} for r in cur.fetchall()]
    cur.close()
    conn.close()
    return render_template("stock_ledger.html", entries=entries, page=page, page_count=page_count)


@app.route("/store/reports")
def store_reports():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))

    report_type = request.args.get("report_type", "current_stock")
    if report_type not in {"current_stock", "stock_as_of", "issues", "purchases"}:
        report_type = "current_stock"
    group_by = request.args.get("group_by", "")
    date_from_text = request.args.get("date_from", date.today().isoformat())
    date_to_text = request.args.get("date_to", date.today().isoformat())
    as_of_text = request.args.get("as_of_date", date.today().isoformat())
    item_id_text = request.args.get("item_id", "")
    department_id_text = request.args.get("department_id", "")
    supplier_id_text = request.args.get("supplier_id", "")
    error = None
    rows = []
    columns = []

    try:
        date_from = date.fromisoformat(date_from_text)
        date_to = date.fromisoformat(date_to_text)
        as_of_date = date.fromisoformat(as_of_text)
        if date_from > date_to:
            raise ValueError("Start date must be on or before end date")
        item_id = int(item_id_text) if item_id_text else None
        department_id = int(department_id_text) if department_id_text else None
        supplier_id = int(supplier_id_text) if supplier_id_text else None
    except (TypeError, ValueError):
        error = "Enter valid dates and filters."
        date_from = date.today()
        date_to = date.today()
        as_of_date = date.today()
        item_id = department_id = supplier_id = None

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, name, category, unit FROM items WHERE company_id=%s AND item_type='STORE' AND is_active=TRUE ORDER BY category, name",
                (user["company_id"],))
    items = [{"id": row[0], "name": row[1], "category": row[2], "unit": row[3]} for row in cur.fetchall()]
    cur.execute("SELECT id, name FROM departments WHERE company_id=%s AND is_active=TRUE ORDER BY name",
                (user["company_id"],))
    departments = [{"id": row[0], "name": row[1]} for row in cur.fetchall()]
    cur.execute("SELECT id, name FROM suppliers WHERE company_id=%s AND is_active=TRUE ORDER BY name",
                (user["company_id"],))
    suppliers = [{"id": row[0], "name": row[1]} for row in cur.fetchall()]

    if not error and report_type == "current_stock":
        query = """SELECT i.category, i.name, i.unit, COALESCE(s.qty, 0)
                   FROM items i LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=i.company_id
                   WHERE i.company_id=%s AND i.item_type='STORE' AND i.is_active=TRUE"""
        params = [user["company_id"]]
        if item_id:
            query += " AND i.id=%s"
            params.append(item_id)
        query += " ORDER BY i.category, i.name"
        cur.execute(query, params)
        columns = [("category", "Category"), ("item", "Item"), ("unit", "Unit"), ("quantity", "Current Stock")]
        rows = [{"category": row[0] or "Other", "item": row[1], "unit": row[2], "quantity": row[3]}
                for row in cur.fetchall()]

    elif not error and report_type == "stock_as_of":
        query = """WITH later_movements AS (
                       SELECT item_id, SUM(qty_change) AS qty_change
                       FROM stock_ledger
                       WHERE company_id=%s AND created_at >= (%s::date + INTERVAL '1 day')
                       GROUP BY item_id
                   )
                   SELECT i.category, i.name, i.unit,
                          COALESCE(s.qty, 0) - COALESCE(l.qty_change, 0)
                   FROM items i
                   LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=i.company_id
                   LEFT JOIN later_movements l ON l.item_id=i.id
                   WHERE i.company_id=%s AND i.item_type='STORE' AND i.is_active=TRUE"""
        params = [user["company_id"], as_of_date, user["company_id"]]
        if item_id:
            query += " AND i.id=%s"
            params.append(item_id)
        query += " ORDER BY i.category, i.name"
        cur.execute(query, params)
        columns = [("category", "Category"), ("item", "Item"), ("unit", "Unit"), ("quantity", "Stock on Date")]
        rows = [{"category": row[0] or "Other", "item": row[1], "unit": row[2], "quantity": row[3]}
                for row in cur.fetchall()]

    elif not error and report_type == "issues":
        selected_group = group_by if group_by in {"item", "department", "transaction"} else "item"
        where = ["sl.company_id=%s",
                 "sl.ref_type IN ('ISSUE','SALE','TRANSFER','TRANSFER_EDIT')",
                 "sl.created_at >= %s::date", "sl.created_at < (%s::date + INTERVAL '1 day')"]
        params = [user["company_id"], date_from, date_to]
        if item_id:
            where.append("sl.item_id=%s")
            params.append(item_id)
        if department_id:
            where.append("sl.department_id=%s")
            params.append(department_id)
        if selected_group == "department":
            query = f"""SELECT COALESCE(d.name, 'Unassigned'), SUM(-sl.qty_change), COUNT(*)
                        FROM stock_ledger sl LEFT JOIN departments d ON d.id=sl.department_id
                        WHERE {' AND '.join(where)}
                        GROUP BY d.name ORDER BY d.name"""
            columns = [("department", "Department (Customer)"), ("quantity", "Qty"), ("transactions", "Entries")]
            keys = ("department", "quantity", "transactions")
        elif selected_group == "transaction":
            query = f"""SELECT sl.created_at, i.name, i.unit, COALESCE(d.name, 'Unassigned'),
                               -sl.qty_change, sl.ref_id, sl.remarks
                        FROM stock_ledger sl JOIN items i ON i.id=sl.item_id
                        LEFT JOIN departments d ON d.id=sl.department_id
                        WHERE {' AND '.join(where)}
                        ORDER BY sl.created_at DESC, i.name"""
            columns = [("date", "Date"), ("item", "Item"), ("unit", "Unit"), ("department", "Department (Customer)"),
                       ("quantity", "Qty"), ("reference", "Reference"), ("remarks", "Details")]
            keys = ("date", "item", "unit", "department", "quantity", "reference", "remarks")
        else:
            query = f"""SELECT i.category, i.name, i.unit, SUM(-sl.qty_change), COUNT(*)
                        FROM stock_ledger sl JOIN items i ON i.id=sl.item_id
                        WHERE {' AND '.join(where)}
                        GROUP BY i.category, i.name, i.unit ORDER BY i.category, i.name"""
            columns = [("category", "Category"), ("item", "Item"), ("unit", "Unit"),
                       ("quantity", "Qty"), ("transactions", "Entries")]
            keys = ("category", "item", "unit", "quantity", "transactions")
        cur.execute(query, params)
        rows = [dict(zip(keys, row)) for row in cur.fetchall()]
        group_by = selected_group

    elif not error and report_type == "purchases":
        selected_group = group_by if group_by in {"date", "item", "supplier", "transaction"} else "date"
        header_where = ["g.company_id=%s", "COALESCE(g.invoice_date, g.grn_date) >= %s::date",
                        "COALESCE(g.invoice_date, g.grn_date) < (%s::date + INTERVAL '1 day')"]
        header_params = [user["company_id"], date_from, date_to]
        if supplier_id:
            header_where.append("g.supplier_id=%s")
            header_params.append(supplier_id)
        if item_id:
            header_where.append("EXISTS (SELECT 1 FROM grn_items filter_gi WHERE filter_gi.grn_id=g.id AND filter_gi.item_id=%s)")
            header_params.append(item_id)
        where_sql = " AND ".join(header_where)

        if selected_group == "date":
            query = f"""SELECT COALESCE(g.invoice_date, g.grn_date), COUNT(*), SUM(g.gross_amount),
                               SUM(g.discount_amount), SUM(g.gst_amount), SUM(g.freight), SUM(g.invoice_amount)
                        FROM grn g WHERE {where_sql}
                        GROUP BY COALESCE(g.invoice_date, g.grn_date)
                        ORDER BY COALESCE(g.invoice_date, g.grn_date) DESC"""
            columns = [("date", "Bill Date"), ("bills", "Bills"), ("gross", "Gross"),
                       ("discount", "Discount"), ("gst", "GST"), ("freight", "Freight"), ("total", "Bill Total")]
            keys = ("date", "bills", "gross", "discount", "gst", "freight", "total")
            cur.execute(query, header_params)
        elif selected_group == "supplier":
            query = f"""SELECT COALESCE(g.supplier_name, s.name, 'Unknown'), COUNT(*), SUM(g.gross_amount),
                               SUM(g.discount_amount), SUM(g.gst_amount), SUM(g.freight), SUM(g.invoice_amount)
                        FROM grn g LEFT JOIN suppliers s ON s.id=g.supplier_id
                        WHERE {where_sql}
                        GROUP BY COALESCE(g.supplier_name, s.name, 'Unknown')
                        ORDER BY COALESCE(g.supplier_name, s.name, 'Unknown')"""
            columns = [("supplier", "Supplier"), ("bills", "Bills"), ("gross", "Gross"),
                       ("discount", "Discount"), ("gst", "GST"), ("freight", "Freight"), ("total", "Bill Total")]
            keys = ("supplier", "bills", "gross", "discount", "gst", "freight", "total")
            cur.execute(query, header_params)
        elif selected_group == "item":
            line_where = ["g.company_id=%s", "COALESCE(g.invoice_date, g.grn_date) >= %s::date",
                          "COALESCE(g.invoice_date, g.grn_date) < (%s::date + INTERVAL '1 day')"]
            line_params = [user["company_id"], date_from, date_to]
            if supplier_id:
                line_where.append("g.supplier_id=%s")
                line_params.append(supplier_id)
            if item_id:
                line_where.append("gi.item_id=%s")
                line_params.append(item_id)
            query = f"""SELECT i.category, i.name, i.unit, SUM(gi.qty), SUM(gi.free_qty),
                               COUNT(DISTINCT g.id), SUM(gi.line_total)
                        FROM grn g JOIN grn_items gi ON gi.grn_id=g.id JOIN items i ON i.id=gi.item_id
                        WHERE {' AND '.join(line_where)}
                        GROUP BY i.category, i.name, i.unit ORDER BY i.category, i.name"""
            columns = [("category", "Category"), ("item", "Item"), ("unit", "Unit"),
                       ("quantity", "Purchased Qty"), ("free_qty", "Free Qty"), ("bills", "Bills"), ("total", "Line Total")]
            keys = ("category", "item", "unit", "quantity", "free_qty", "bills", "total")
            cur.execute(query, line_params)
        else:
            line_where = ["g.company_id=%s", "COALESCE(g.invoice_date, g.grn_date) >= %s::date",
                          "COALESCE(g.invoice_date, g.grn_date) < (%s::date + INTERVAL '1 day')"]
            line_params = [user["company_id"], date_from, date_to]
            if supplier_id:
                line_where.append("g.supplier_id=%s")
                line_params.append(supplier_id)
            if item_id:
                line_where.append("gi.item_id=%s")
                line_params.append(item_id)
            query = f"""SELECT COALESCE(g.invoice_date, g.grn_date), COALESCE(g.supplier_name, s.name, 'Unknown'),
                               g.invoice_no, i.name, i.unit, gi.qty, gi.free_qty, gi.rate,
                               gi.tax_percent, gi.line_total
                        FROM grn g JOIN grn_items gi ON gi.grn_id=g.id JOIN items i ON i.id=gi.item_id
                        LEFT JOIN suppliers s ON s.id=g.supplier_id
                        WHERE {' AND '.join(line_where)}
                        ORDER BY COALESCE(g.invoice_date, g.grn_date) DESC, g.id DESC, i.name"""
            columns = [("date", "Bill Date"), ("supplier", "Supplier"), ("invoice", "Invoice No."),
                       ("item", "Item"), ("unit", "Unit"), ("quantity", "Qty"), ("free_qty", "Free Qty"),
                       ("rate", "Rate"), ("gst_percent", "GST %"), ("total", "Line Total")]
            keys = ("date", "supplier", "invoice", "item", "unit", "quantity", "free_qty",
                    "rate", "gst_percent", "total")
            cur.execute(query, line_params)
        rows = [dict(zip(keys, row)) for row in cur.fetchall()]
        group_by = selected_group

    group_options = {
        "current_stock": [],
        "stock_as_of": [],
        "issues": [("item", "Item-wise"), ("department", "Department-wise"), ("transaction", "Transactions")],
        "purchases": [("date", "Date-wise"), ("item", "Item-wise"), ("supplier", "Supplier-wise"), ("transaction", "Bill details")],
    }[report_type]
    if report_type in {"current_stock", "stock_as_of"}:
        group_by = ""

    cur.close()
    conn.close()
    return render_template(
        "store_reports.html", report_type=report_type, group_by=group_by,
        date_from=date_from.isoformat(), date_to=date_to.isoformat(), as_of_date=as_of_date.isoformat(),
        item_id=item_id, department_id=department_id, supplier_id=supplier_id, items=items,
        departments=departments, suppliers=suppliers, columns=columns, rows=rows, error=error,
        group_options=group_options,
    )


@app.route("/store/grn")
def store_grn():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT g.id, g.grn_date, g.invoice_date, g.supplier_name, g.invoice_no,
                          g.invoice_amount, u.full_name FROM grn g
                   JOIN users u ON u.id = g.created_by WHERE g.company_id = %s ORDER BY g.id DESC LIMIT 50""",
                (user["company_id"],))
    grns = [{"id": r[0], "date": str(r[1]), "invoice_date": str(r[2]) if r[2] else "-",
             "supplier": r[3], "invoice": r[4], "amount": float(r[5] or 0), "by": r[6]} for r in cur.fetchall()]
    cur.close()
    conn.close()
    return render_template("store_grn.html", grns=grns)


@app.route("/store/suppliers", methods=["GET", "POST"])
def store_suppliers():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip() or None  # khali = auto
        discount = request.form.get("discount_percent", "0").strip() or "0"
        purchase_type = request.form.get("purchase_type", "CREDIT").strip().upper()
        if not name:
            flash("Supplier name is required")
            return redirect(url_for("store_suppliers"))
        if purchase_type not in ("CASH", "CREDIT"):
            flash("Choose a valid purchase type")
            return redirect(url_for("store_suppliers"))
        try:
            discount_value = _decimal(discount, "discount")
            if not Decimal("0") <= discount_value <= Decimal("100"):
                raise ValueError("Discount must be between 0 and 100%")
        except ValueError as exc:
            flash(friendly_error(exc))
            return redirect(url_for("store_suppliers"))
        conn = get_db()
        cur = conn.cursor()
        try:
            code = resolve_master_code(cur, "suppliers",
                                       user["company_id"], code)
            cur.execute("""INSERT INTO suppliers
                           (company_id, code, name, phone, email, address, gst_no, state, discount_percent, purchase_type)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (user["company_id"], code, name, request.form.get("phone", "").strip() or None,
                         request.form.get("email", "").strip() or None, request.form.get("address", "").strip() or None,
                         request.form.get("gst_no", "").strip() or None, request.form.get("state", "").strip() or None,
                         discount_value, purchase_type))
            conn.commit()
            flash("Supplier created")
        except Exception as exc:
            conn.rollback()
            flash("Supplier nahi bana: " + friendly_error(exc))
        finally:
            cur.close()
            conn.close()
        return redirect(url_for("store_suppliers"))

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT id, code, name, phone, email, gst_no, state, discount_percent, purchase_type
                   FROM suppliers WHERE company_id=%s AND is_active=TRUE ORDER BY name""",
                (user["company_id"],))
    suppliers = [{
        "id": row[0], "code": row[1], "name": row[2], "phone": row[3], "email": row[4],
        "gst_no": row[5], "state": row[6], "discount_percent": float(row[7] or 0), "purchase_type": row[8],
    } for row in cur.fetchall()]
    try:
        next_code = next_master_code(cur, "suppliers", user["company_id"])
    except Exception:
        next_code = ""
    cur.close()
    conn.close()
    return render_template("store_suppliers.html", suppliers=suppliers,
                           next_code=next_code)


@app.route("/store/grn/new", methods=["GET", "POST"])
def grn_new():
    """Purchase Entry — Boss ke screenshot ka poora flow.

    Header (Grn Type, Dist Code, Parcel, Tax mode, Formula, Pur Type,
    distributor details, GRN/Invoice no-date-amount), amount side
    (Gross, Rate Deductions, Scheme/Cash Discount, GST, Freight, Rounded),
    item grid search se ek-ek add, TempSave, purana GRN load/edit.
    """
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            conn.close()
            return jsonify({"ok": False, "error": "Invalid request"}), 400
        invoice_no = str(data.get("invoice_no", "")).strip()
        is_temp = bool(data.get("is_temp"))
        edit_grn_id = data.get("grn_id")
        try:
            edit_grn_id = int(edit_grn_id) if edit_grn_id else None
            supplier_id = int(data.get("supplier_id"))
            if not invoice_no:
                raise ValueError("Supplier invoice number daalo")
            grn_date = date.fromisoformat(data.get("grn_date") or date.today().isoformat())
            invoice_date = date.fromisoformat(data.get("invoice_date") or date.today().isoformat())
            purchase_type = str(data.get("purchase_type", "CREDIT")).upper()
            if purchase_type not in ("CASH", "CREDIT"):
                raise ValueError("Pur. Type CASH ya CREDIT chuno")
            tax_mode = str(data.get("tax_mode", "EXCLUSIVE")).upper()
            if tax_mode not in ("EXCLUSIVE", "INCLUSIVE"):
                raise ValueError("Tax Exclusive/Inclusive chuno")
            raw_items = data.get("items")
            if not isinstance(raw_items, list) or not raw_items:
                raise ValueError("Kam se kam ek item add karo — search karke")
            if any(not isinstance(item, dict) for item in raw_items):
                raise ValueError("Invalid bill item")
            # Tax Inclusive: rate mein GST shamil hai, pehle alag karo
            calc_items = []
            for item in raw_items:
                it = dict(item)
                if tax_mode == "INCLUSIVE":
                    tax_pct = _decimal(it.get("tax_percent"), "GST",
                                       Decimal("0"))
                    rate = _decimal(it.get("rate"), "rate", Decimal("0"))
                    it["rate"] = str(rate / (1 + tax_pct / Decimal("100"))) \
                        if tax_pct else str(rate)
                calc_items.append(it)
            scheme_discount = _decimal(data.get("scheme_discount"),
                                       "scheme discount", Decimal("0"))
            cash_discount = _decimal(data.get("cash_discount"),
                                     "cash discount", Decimal("0"))
            rate_deductions = _decimal(data.get("rate_deductions"),
                                       "rate deductions", Decimal("0"))
            if min(scheme_discount, cash_discount, rate_deductions) < 0:
                raise ValueError("Deduction/discount negative nahi hoga")
            header_flat = (_decimal(data.get("bill_discount_amount"),
                                    "bill discount", Decimal("0"))
                           + scheme_discount + cash_discount)
            totals = calculate_grn_totals(
                calc_items, data.get("discount_percent", 0),
                data.get("freight", 0), header_flat)
            # Rate deductions tax ke baad ghatega, phir round-off
            pre_round = totals["invoice_amount"] - rate_deductions
            if pre_round < 0:
                raise ValueError("Rate deductions invoice amount se zyada hai")
            rounded = pre_round.quantize(Decimal("1"),
                                         rounding=ROUND_HALF_UP)
            totals["round_off"] = _money(rounded - pre_round)
            totals["invoice_amount"] = _money(rounded)
            totals["rate_deductions"] = _money(rate_deductions)
            totals["scheme_discount"] = _money(scheme_discount)
            totals["cash_discount"] = _money(cash_discount)
            item_ids = [int(item["id"]) for item in totals["items"]]
            if len(set(item_ids)) != len(item_ids):
                raise ValueError("Ek item bill mein ek hi baar aayega — qty badhao")
        except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
            conn.close()
            return jsonify({"ok": False, "error": friendly_error(exc)}), 400

        cur.execute("""SELECT id, name, gst_no, COALESCE(code,'') FROM suppliers
                       WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                    (supplier_id, user["company_id"]))
        supplier = cur.fetchone()
        if not supplier:
            conn.close()
            return jsonify({"ok": False, "error": "Distributor list se supplier chuno"}), 400
        cur.execute("""SELECT id FROM items WHERE company_id=%s AND is_active=TRUE
                       AND id = ANY(%s)""", (user["company_id"], item_ids))
        if {row[0] for row in cur.fetchall()} != set(item_ids):
            conn.close()
            return jsonify({"ok": False, "error": "Bill mein galat item hai"}), 400
        cur.execute("""SELECT 1 FROM grn WHERE company_id=%s AND supplier_id=%s
                       AND invoice_no=%s AND COALESCE(is_temp,FALSE)=FALSE
                       AND (%s IS NULL OR id<>%s)""",
                    (user["company_id"], supplier_id, invoice_no,
                     edit_grn_id, edit_grn_id))
        if cur.fetchone() and not is_temp:
            conn.close()
            return jsonify({"ok": False, "error": "Ye supplier invoice pehle se recorded hai"}), 409

        gst_number = str(data.get("gst_number", supplier[2] or "")).strip() or None
        header = {
            "grn_type": str(data.get("grn_type", "DIRECT")).upper()[:30],
            "parcel_no": str(data.get("parcel_no", "")).strip() or None,
            "tax_mode": tax_mode,
            "formula_id": str(data.get("formula_id", "")).strip() or None,
            "dist_code": str(data.get("dist_code", "")).strip() or supplier[3] or None,
            "counter_name": str(data.get("counter_name", "Main Counter")).strip()[:60],
            "narration": str(data.get("narration", "")).strip() or None,
        }
        try:
            old_lines, old_was_temp = {}, False
            if edit_grn_id:
                cur.execute("""SELECT COALESCE(is_temp,FALSE) FROM grn
                               WHERE id=%s AND company_id=%s FOR UPDATE""",
                            (edit_grn_id, user["company_id"]))
                row = cur.fetchone()
                if not row:
                    conn.close()
                    return jsonify({"ok": False, "error": "GRN nahi mila"}), 404
                old_was_temp = bool(row[0])
                cur.execute("""SELECT item_id,SUM(qty+COALESCE(free_qty,0))
                               FROM grn_items WHERE grn_id=%s GROUP BY item_id""",
                            (edit_grn_id,))
                old_lines = {r[0]: Decimal(str(r[1])) for r in cur.fetchall()}
                cur.execute("""UPDATE grn SET grn_date=%s,invoice_date=%s,
                               supplier_id=%s,supplier_name=%s,invoice_no=%s,
                               gst_number=%s,purchase_type=%s,gross_amount=%s,
                               discount_amount=%s,gst_amount=%s,freight=%s,
                               invoice_amount=%s,remarks=%s,grn_type=%s,
                               parcel_no=%s,tax_mode=%s,formula_id=%s,
                               dist_code=%s,rate_deductions=%s,
                               scheme_discount=%s,cash_discount=%s,
                               round_off=%s,counter_name=%s,narration=%s,
                               is_temp=%s,modified_by=%s,modified_at=NOW()
                               WHERE id=%s AND company_id=%s""",
                            (grn_date, invoice_date, supplier_id, supplier[1],
                             invoice_no, gst_number, purchase_type,
                             totals["gross_amount"], totals["discount_amount"],
                             totals["gst_amount"], totals["freight"],
                             totals["invoice_amount"],
                             str(data.get("remarks", "")).strip() or None,
                             header["grn_type"], header["parcel_no"],
                             header["tax_mode"], header["formula_id"],
                             header["dist_code"], totals["rate_deductions"],
                             totals["scheme_discount"],
                             totals["cash_discount"], totals["round_off"],
                             header["counter_name"], header["narration"],
                             is_temp, user["id"], edit_grn_id,
                             user["company_id"]))
                grn_id = edit_grn_id
                cur.execute("DELETE FROM grn_items WHERE grn_id=%s", (grn_id,))
            else:
                cur.execute("""INSERT INTO grn
                               (company_id, grn_date, invoice_date, supplier_id,
                                supplier_name, invoice_no, gst_number,
                                purchase_type, gross_amount, discount_amount,
                                gst_amount, freight, invoice_amount, remarks,
                                created_by, grn_type, parcel_no, tax_mode,
                                formula_id, dist_code, rate_deductions,
                                scheme_discount, cash_discount, round_off,
                                counter_name, narration, is_temp)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                                       %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                               RETURNING id""",
                            (user["company_id"], grn_date, invoice_date,
                             supplier_id, supplier[1], invoice_no, gst_number,
                             purchase_type, totals["gross_amount"],
                             totals["discount_amount"], totals["gst_amount"],
                             totals["freight"], totals["invoice_amount"],
                             str(data.get("remarks", "")).strip() or None,
                             user["id"], header["grn_type"],
                             header["parcel_no"], header["tax_mode"],
                             header["formula_id"], header["dist_code"],
                             totals["rate_deductions"],
                             totals["scheme_discount"],
                             totals["cash_discount"], totals["round_off"],
                             header["counter_name"], header["narration"],
                             is_temp))
                grn_id = cur.fetchone()[0]

            raw_by_id = {int(i["id"]): i for i in raw_items}
            for item in totals["items"]:
                raw = raw_by_id.get(int(item["id"]), {})
                expiry = raw.get("expiry_date") or None
                cur.execute("""INSERT INTO grn_items
                               (grn_id, item_id, qty, free_qty, rate,
                                tax_percent, discount_amount, tax_amount,
                                line_total, batch_no, expiry_date, mrp,
                                selling_price, item_code, hsn_code)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                            (grn_id, item["id"], item["qty"], item["free_qty"],
                             item["rate"], item["tax_percent"],
                             item["discount_amount"], item["tax_amount"],
                             item["line_total"],
                             str(raw.get("batch_no", "")).strip() or None,
                             expiry,
                             _decimal(raw.get("mrp"), "MRP", Decimal("0")),
                             _decimal(raw.get("selling_price"), "selling",
                                      Decimal("0")),
                             str(raw.get("item_code", "")).strip() or None,
                             str(raw.get("hsn_code", "")).strip() or None))

            # Stock: TempSave par nahi; edit par delta; naya par poora
            if not is_temp:
                new_qty = {int(i["id"]): i["qty"] + i["free_qty"]
                           for i in totals["items"]}
                item_by_id = {int(i["id"]): i for i in totals["items"]}
                all_ids = sorted(set(new_qty) | set(old_lines))
                for iid in all_ids:
                    old_q = Decimal("0") if old_was_temp else \
                        old_lines.get(iid, Decimal("0"))
                    delta = new_qty.get(iid, Decimal("0")) - old_q
                    if delta == 0:
                        continue
                    cur.execute("""INSERT INTO stock (company_id, item_id, qty)
                                   VALUES (%s, %s, %s)
                                   ON CONFLICT (company_id, item_id) DO UPDATE
                                   SET qty = stock.qty + EXCLUDED.qty,
                                       updated_at = NOW()
                                   RETURNING qty""",
                                (user["company_id"], iid, delta))
                    balance = cur.fetchone()[0]
                    item = item_by_id.get(iid)
                    landed = Decimal("0")
                    if item:
                        qty_in = item["qty"] + item["free_qty"]
                        landed = (item["qty"] * item["rate"] / qty_in) \
                            if qty_in else item["rate"]
                        raw = raw_by_id.get(iid, {})
                        if delta > 0:
                            cur.execute("""UPDATE items SET purchase_price=%s,
                                           last_grn_date=%s,
                                           mrp=CASE WHEN %s>0 THEN %s ELSE mrp END,
                                           selling_price=CASE WHEN %s>0 THEN %s
                                                              ELSE selling_price END,
                                           gst_percent=CASE WHEN %s>0 THEN %s
                                                            ELSE gst_percent END
                                           WHERE id=%s AND company_id=%s""",
                                        (landed, grn_date,
                                         _decimal(raw.get("mrp"), "MRP", Decimal("0")),
                                         _decimal(raw.get("mrp"), "MRP", Decimal("0")),
                                         _decimal(raw.get("selling_price"), "selling", Decimal("0")),
                                         _decimal(raw.get("selling_price"), "selling", Decimal("0")),
                                         item["tax_percent"], item["tax_percent"],
                                         iid, user["company_id"]))
                            if raw.get("batch_no") or raw.get("expiry_date"):
                                cur.execute("""INSERT INTO stock_batches
                                               (company_id,item_id,batch_no,
                                                expiry_date,qty,rate)
                                               VALUES (%s,%s,%s,%s,%s,%s)""",
                                            (user["company_id"], iid,
                                             str(raw.get("batch_no", "")).strip() or None,
                                             raw.get("expiry_date") or None,
                                             delta, landed))
                    cur.execute("""INSERT INTO stock_ledger
                                   (company_id, item_id, ref_type, ref_id,
                                    qty_change, balance_after, remarks,
                                    created_by, rate, amount)
                                   VALUES (%s, %s, 'GRN', %s, %s, %s, %s, %s, %s, %s)""",
                                (user["company_id"], iid, grn_id, delta,
                                 balance,
                                 f"Supplier {supplier[1]} invoice {invoice_no}"
                                 + (" (GRN edit)" if edit_grn_id else ""),
                                 user["id"], landed,
                                 item["line_total"] if item else 0))
            conn.commit()
        except UniqueViolation:
            conn.rollback()
            return jsonify({"ok": False, "error": "Ye supplier invoice pehle se recorded hai"}), 409
        except Exception as exc:
            conn.rollback()
            return jsonify({"ok": False, "error": friendly_error(exc)}), 500
        finally:
            cur.close()
            conn.close()
        return jsonify({"ok": True, "grn_id": grn_id, "is_temp": is_temp,
                        "totals": {key: str(totals[key]) for key in
                                   ("gross_amount", "discount_amount",
                                    "gst_amount", "freight", "invoice_amount",
                                    "round_off", "rate_deductions",
                                    "scheme_discount", "cash_discount")}})
    # Saare items load nahi karte — search se ek-ek add hota hai.
    cur.execute("""SELECT id, COALESCE(code,''), name, COALESCE(address,''),
                          COALESCE(phone,''), COALESCE(area,''),
                          COALESCE(gst_no,''), COALESCE(state,''),
                          discount_percent, purchase_type,
                          COALESCE(location_type,'LOCAL')
                   FROM suppliers WHERE company_id=%s AND is_active=TRUE
                   ORDER BY name""", (user["company_id"],))
    suppliers = [{"id": r[0], "code": r[1], "name": r[2], "address": r[3],
                  "phone": r[4], "area": r[5], "gst_no": r[6], "state": r[7],
                  "discount_percent": float(r[8] or 0),
                  "purchase_type": r[9], "location_type": r[10]}
                 for r in cur.fetchall()]
    cur.execute("SELECT COALESCE(MAX(id),0)+1 FROM grn WHERE company_id=%s",
                (user["company_id"],))
    next_grn_no = cur.fetchone()[0]
    try:
        cur.execute("""SELECT name FROM counters WHERE company_id=%s
                       AND is_active=TRUE ORDER BY name""",
                    (user["company_id"],))
        counters = [r[0] for r in cur.fetchall()] or ["Main Counter"]
    except Exception:
        counters = ["Main Counter"]
    cur.execute("""SELECT DISTINCT category FROM items
                   WHERE company_id=%s AND is_active=TRUE
                     AND category IS NOT NULL ORDER BY category""",
                (user["company_id"],))
    categories = [r[0] for r in cur.fetchall()]
    cur.close()
    conn.close()
    return render_template("grn_new.html", suppliers=suppliers,
                           role=user["role"],
                           counters=counters, categories=categories,
                           next_grn_no=next_grn_no,
                           user_name=user.get("full_name") or user.get("user_id"),
                           today=date.today().isoformat(),
                           now=datetime.now().strftime("%d-%m-%Y %I:%M %p"))


@app.route("/store/grn/history")
def grn_purchase_history():
    """Purchase History — item ke last 10 transactions."""
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"rows": []}), 401
    item_id = request.args.get("item_id", type=int)
    if not item_id:
        return jsonify({"rows": []})
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT g.id,g.grn_date,COALESCE(s.name,g.supplier_name),
                          g.invoice_no,g.invoice_date,gi.qty,gi.free_qty,
                          gi.rate,COALESCE(gi.mrp,i.mrp,0),
                          COALESCE(gi.selling_price,i.selling_price,0),
                          COALESCE(gi.batch_no,''),gi.expiry_date
                   FROM grn_items gi
                   JOIN grn g ON g.id=gi.grn_id
                   JOIN items i ON i.id=gi.item_id
                   LEFT JOIN suppliers s ON s.id=g.supplier_id
                   WHERE g.company_id=%s AND gi.item_id=%s
                     AND COALESCE(g.is_temp,FALSE)=FALSE
                   ORDER BY g.id DESC LIMIT 10""",
                (user["company_id"], item_id))
    rows = []
    for r in cur.fetchall():
        qty, free, rate = float(r[5] or 0), float(r[6] or 0), float(r[7] or 0)
        landing = (qty * rate / (qty + free)) if (qty + free) else rate
        selling = float(r[9] or 0)
        margin = ((selling - landing) / selling * 100) if selling else 0
        rows.append({"tran_no": r[0], "tran_date": str(r[1]),
                     "supplier": r[2], "invoice_no": r[3],
                     "invoice_date": str(r[4]) if r[4] else "",
                     "qty": qty, "free": free, "pur_rate": rate,
                     "mrp": float(r[8] or 0), "selling": selling,
                     "batch_no": r[10],
                     "expiry": str(r[11]) if r[11] else "",
                     "landing": round(landing, 2),
                     "margin_percent": round(margin, 2)})
    cur.close(); conn.close()
    return jsonify({"rows": rows})


@app.route("/store/grn/list-json")
def grn_list_json():
    """Load Old Purchase / Load Temp / Load RN ke liye list."""
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"rows": []}), 401
    kind = request.args.get("kind", "old")
    conn = get_db(); cur = conn.cursor()
    if kind == "rn":
        cur.execute("""SELECT pr.id,pr.return_date,COALESCE(s.name,'-'),
                              pr.return_type,pr.total_amount
                       FROM purchase_returns pr
                       LEFT JOIN suppliers s ON s.id=pr.supplier_id
                       WHERE pr.company_id=%s ORDER BY pr.id DESC LIMIT 30""",
                    (user["company_id"],))
        rows = [{"id": r[0], "date": str(r[1]), "supplier": r[2],
                 "invoice_no": r[3], "amount": float(r[4] or 0)}
                for r in cur.fetchall()]
    else:
        temp_filter = "COALESCE(g.is_temp,FALSE)=TRUE" if kind == "temp" \
            else "COALESCE(g.is_temp,FALSE)=FALSE"
        cur.execute(f"""SELECT g.id,g.grn_date,COALESCE(s.name,g.supplier_name),
                               g.invoice_no,g.invoice_amount
                        FROM grn g LEFT JOIN suppliers s ON s.id=g.supplier_id
                        WHERE g.company_id=%s AND {temp_filter}
                        ORDER BY g.id DESC LIMIT 30""",
                    (user["company_id"],))
        rows = [{"id": r[0], "date": str(r[1]), "supplier": r[2],
                 "invoice_no": r[3], "amount": float(r[4] or 0)}
                for r in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify({"rows": rows})


@app.route("/store/grn/<int:grn_id>/json")
def grn_load_json(grn_id):
    """Purana/temp GRN screen par load karo (Load Old Purchase / Temp / Edit)."""
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"ok": False}), 401
    conn = get_db(); cur = conn.cursor()
    cur.execute("""SELECT g.id,g.grn_date,g.invoice_date,g.supplier_id,
                          g.invoice_no,g.gst_number,g.purchase_type,
                          g.freight,g.remarks,COALESCE(g.grn_type,'DIRECT'),
                          COALESCE(g.parcel_no,''),COALESCE(g.tax_mode,'EXCLUSIVE'),
                          COALESCE(g.formula_id,''),COALESCE(g.dist_code,''),
                          COALESCE(g.rate_deductions,0),
                          COALESCE(g.scheme_discount,0),
                          COALESCE(g.cash_discount,0),
                          COALESCE(g.counter_name,'Main Counter'),
                          COALESCE(g.narration,''),COALESCE(g.is_temp,FALSE),
                          COALESCE(g.discount_amount,0),g.invoice_amount
                   FROM grn g WHERE g.id=%s AND g.company_id=%s""",
                (grn_id, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return jsonify({"ok": False, "error": "GRN nahi mila"}), 404
    keys = ["id", "grn_date", "invoice_date", "supplier_id", "invoice_no",
            "gst_number", "purchase_type", "freight", "remarks", "grn_type",
            "parcel_no", "tax_mode", "formula_id", "dist_code",
            "rate_deductions", "scheme_discount", "cash_discount",
            "counter_name", "narration", "is_temp", "discount_amount",
            "invoice_amount"]
    grn = dict(zip(keys, row))
    grn["grn_date"] = str(grn["grn_date"])
    grn["invoice_date"] = str(grn["invoice_date"]) if grn["invoice_date"] else ""
    for k in ("freight", "rate_deductions", "scheme_discount",
              "cash_discount", "discount_amount", "invoice_amount"):
        grn[k] = float(grn[k] or 0)
    cur.execute("""SELECT gi.item_id,i.name,COALESCE(gi.item_code,i.code,''),
                          COALESCE(gi.hsn_code,i.hsn_code,''),gi.qty,
                          COALESCE(gi.free_qty,0),gi.rate,
                          COALESCE(gi.batch_no,''),gi.expiry_date,
                          COALESCE(gi.mrp,i.mrp,0),
                          COALESCE(gi.selling_price,i.selling_price,0),
                          gi.tax_percent,COALESCE(st.qty,0),i.unit,i.category
                   FROM grn_items gi JOIN items i ON i.id=gi.item_id
                   LEFT JOIN stock st ON st.item_id=i.id AND st.company_id=%s
                   WHERE gi.grn_id=%s ORDER BY gi.id""",
                (user["company_id"], grn_id))
    items = [{"id": r[0], "name": r[1], "code": r[2] or "", "hsn": r[3] or "",
              "qty": float(r[4]), "free_qty": float(r[5]), "rate": float(r[6] or 0),
              "batch_no": r[7], "expiry_date": str(r[8]) if r[8] else "",
              "mrp": float(r[9] or 0), "selling_price": float(r[10] or 0),
              "tax_percent": float(r[11] or 0), "stock": float(r[12] or 0),
              "unit": r[13] or "", "category": r[14] or ""}
             for r in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify({"ok": True, "grn": grn, "items": items})


@app.route("/store/grn/<int:grn_id>")
def store_grn_detail(grn_id):
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT id, grn_date, invoice_date, supplier_name, invoice_no, gst_number, purchase_type,
                          gross_amount, discount_amount, gst_amount, freight, invoice_amount, remarks
                   FROM grn WHERE id=%s AND company_id=%s""", (grn_id, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return "GRN not found", 404
    grn = {"id": row[0], "date": str(row[1]), "invoice_date": str(row[2]) if row[2] else "-",
           "supplier": row[3], "invoice": row[4], "gst_number": row[5], "purchase_type": row[6],
           "gross": float(row[7] or 0), "discount": float(row[8] or 0), "gst": float(row[9] or 0),
           "freight": float(row[10] or 0), "amount": float(row[11] or 0), "remarks": row[12]}
    cur.execute("SELECT name FROM companies WHERE id=%s", (user["company_id"],))
    _co = cur.fetchone()
    grn["company"] = _co[0] if _co else "PortionOS"
    cur.execute("""SELECT i.name, i.unit, gi.qty, gi.free_qty, gi.rate, gi.tax_percent,
                          gi.discount_amount, gi.tax_amount, gi.line_total
                   FROM grn_items gi JOIN items i ON i.id=gi.item_id
                   WHERE gi.grn_id=%s ORDER BY i.name""", (grn_id,))
    lines = [{"item": r[0], "unit": r[1], "qty": float(r[2]), "free_qty": float(r[3] or 0),
              "rate": float(r[4] or 0), "tax_percent": float(r[5] or 0),
              "discount": float(r[6] or 0), "tax": float(r[7] or 0), "total": float(r[8] or 0)}
             for r in cur.fetchall()]
    cur.close()
    conn.close()
    return render_template("grn_detail.html", grn=grn, lines=lines)


@app.route("/store/orders")
def store_orders():
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return redirect(url_for("home"))
    try:
        selected_date = date.fromisoformat(request.args.get("date"))
    except (TypeError, ValueError):
        selected_date = date.today() + timedelta(days=1)

    department_text = request.args.get("dept", "")
    try:
        department_id = int(department_text) if department_text else None
    except (TypeError, ValueError):
        department_id = None

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT id, name FROM departments
                   WHERE company_id=%s AND is_active=TRUE
                   ORDER BY name""", (user["company_id"],))
    departments = [{"id": row[0], "name": row[1]} for row in cur.fetchall()]
    cur.close()
    conn.close()
    if department_id and department_id not in {d["id"] for d in departments}:
        department_id = None
    if department_id is None and departments:
        department_id = departments[0]["id"]
    return render_template(
        "store_orders.html",
        departments=departments,
        department_id=department_id,
        selected_date=selected_date.isoformat(),
    )


@app.route("/store/indent")
def store_indent():
    # Duplicate entry point merge: Stock Transfer (Issue) ek hi screen
    # hai — pending mang wahi dikhti hai, wahi se issue hota hai.
    user = current_user()
    if not user or user["role"] not in ("admin", "store"):
        return redirect(url_for("home"))
    return redirect("/store/transfer")
    date_text = request.args.get("date", date.today().isoformat())
    department_text = request.args.get("dept", "")
    error = None
    try:
        selected_date = date.fromisoformat(date_text)
        department_id = int(department_text) if department_text else None
    except (TypeError, ValueError):
        selected_date = date.today()
        department_id = None
        error = "Select a valid date and department."

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT id, name FROM departments
                   WHERE company_id=%s AND is_active=TRUE AND LOWER(name)<>'store'
                   ORDER BY name""", (user["company_id"],))
    departments = [{"id": row[0], "name": row[1]} for row in cur.fetchall()]
    department_names = {dept["id"]: dept["name"] for dept in departments}
    if department_id and department_id not in department_names:
        error = "Select a valid department."
        department_id = None

    existing_indent = None
    if department_id and not error:
        cur.execute("""SELECT id, status FROM indents
                       WHERE company_id=%s AND department_id=%s AND indent_type='STORE' AND indent_date=%s
                       ORDER BY id DESC LIMIT 1""",
                    (user["company_id"], department_id, selected_date))
        row = cur.fetchone()
        if row:
            existing_indent = {"id": row[0], "status": row[1]}
    cur.close()
    conn.close()
    return render_template(
        "store_indent_select.html", departments=departments, department_id=department_id,
        department_name=department_names.get(department_id), selected_date=selected_date.isoformat(),
        existing_indent=existing_indent, created=request.args.get("created") == "1", error=error,
    )


# ---------- Store Indent (new simplified page) ----------
@app.route("/indent/new", methods=["GET", "POST"])
def indent_new():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))

    if request.method == "GET":
        indent_type = request.args.get("type", "STORE")
        dept_id = request.args.get("dept")
        try:
            dept_id = int(dept_id)
            indent_date = date.fromisoformat(request.args.get("date", date.today().isoformat()))
        except (TypeError, ValueError):
            return "Select a valid department and date", 400
        if indent_type not in ("STORE", "VEG"):
            return "Invalid indent type", 400
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s AND is_active=TRUE",
                    (dept_id, user["company_id"]))
        drow = cur.fetchone()
        if not drow:
            cur.close()
            conn.close()
            return "Invalid department", 400
        dept_name = drow[0]
        item_type = "STORE" if indent_type == "STORE" else "VEG"

        cur.execute("""SELECT id, status FROM indents
                       WHERE company_id=%s AND department_id=%s AND indent_type=%s
                         AND indent_date=%s ORDER BY id DESC LIMIT 1""",
                    (user["company_id"], dept_id, indent_type, indent_date))
        existing = cur.fetchone()
        is_locked = existing is not None
        indent_id = existing[0] if existing else None
        status = existing[1] if existing else None

        cur.execute("""SELECT i.id, i.name, i.icon_url, i.unit, i.category, di.fixed_qty
                       FROM items i JOIN department_items di ON di.item_id = i.id
                       WHERE di.department_id=%s AND i.item_type=%s AND i.is_active=TRUE
                       ORDER BY i.category, i.name""", (dept_id, item_type))
        rows = cur.fetchall()
        if not rows:
            cur.execute("""SELECT id, name, icon_url, unit, category, NULL::numeric AS fixed_qty
                           FROM items WHERE company_id=%s AND item_type=%s AND is_active=TRUE
                           ORDER BY category, name""", (user["company_id"], item_type))
            rows = cur.fetchall()

        items = []
        for r in rows:
            items.append({
                "id": r[0], "name": r[1], "icon_url": r[2], "unit": r[3], "category": r[4] or "Other",
                "fixed_qty": float(r[5]) if r[5] is not None else 0,
                "qty": 0
            })

        if indent_id:
            cur.execute("""SELECT ii.item_id, ii.qty FROM indent_items ii
                           JOIN items i ON i.id=ii.item_id
                           WHERE ii.indent_id=%s AND i.item_type=%s""", (indent_id, item_type))
            qty_map = {r[0]: float(r[1]) for r in cur.fetchall()}
            for it in items:
                if it["id"] in qty_map:
                    it["qty"] = qty_map[it["id"]]
        else:
            for it in items:
                it["qty"] = it["fixed_qty"]

        grouped = {}
        categories = []
        for it in items:
            cat = it["category"] or "Other"
            grouped.setdefault(cat, []).append(it)
            if cat not in categories:
                categories.append(cat)

        cur.close()
        conn.close()
        return render_template("indent_punch.html",
                               dept_id=dept_id, dept_name=dept_name,
                               indent_type=indent_type,
                               role=user["role"],
                               items=items, indent_id=indent_id,
                               grouped=grouped, categories=categories,
                               is_locked=is_locked,
                               status=status or "NEW",
                               status_class=status.lower() if status else "pending",
                               today=date.today().isoformat(), indent_date=indent_date.isoformat())

    # POST branch
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"ok": False, "error": "Invalid request"}), 400
    indent_type = data.get("indent_type")
    if indent_type not in ("STORE", "VEG"):
        return jsonify({"ok": False, "error": "Invalid indent type"}), 400
    dept_id = data.get("dept")
    items = data.get("items")
    if not dept_id or not isinstance(items, list):
        return jsonify({"ok": False, "error": "Invalid request"}), 400
    try:
        dept_id = int(dept_id)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid department"}), 400
    try:
        indent_date = date.fromisoformat(data.get("indent_date", date.today().isoformat()))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid indent date"}), 400
    if user["role"] == "store" and indent_type != "STORE":
        return jsonify({"ok": False, "error": "Store users can only create store indents"}), 403
    normalized_items = []
    seen_item_ids = set()
    for it in items:
        if not isinstance(it, dict):
            return jsonify({"ok": False, "error": "Invalid item"}), 400
        try:
            item_id = int(it["id"])
            qty = _decimal(it.get("qty"), "quantity")
        except (KeyError, TypeError, ValueError):
            return jsonify({"ok": False, "error": "Invalid item"}), 400
        if qty < 0:
            return jsonify({"ok": False, "error": "Quantity cannot be negative"}), 400
        if qty > 0:
            if item_id in seen_item_ids:
                return jsonify({"ok": False, "error": "An item can only appear once in an indent"}), 400
            seen_item_ids.add(item_id)
            normalized_items.append({"id": item_id, "qty": qty})
    if not normalized_items:
        return jsonify({"ok": False, "error": "Please select at least one item"}), 400

    perms = user_perms(user["id"])
    if user["role"] not in ("admin", "store", "veg", "kitchen") and "indent_punch" not in perms:
        return jsonify({"ok": False, "error": "forbidden"}), 403

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM departments WHERE id=%s AND company_id=%s AND is_active=TRUE",
                (dept_id, user["company_id"]))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Invalid department"}), 400

    item_type = "STORE" if indent_type == "STORE" else "VEG"
    cur.execute("SELECT id FROM items WHERE company_id=%s AND item_type=%s AND is_active=TRUE AND id=ANY(%s)",
                (user["company_id"], item_type, [item["id"] for item in normalized_items]))
    if {row[0] for row in cur.fetchall()} != {item["id"] for item in normalized_items}:
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Indent contains an invalid item"}), 400

    cur.execute("""SELECT id FROM indents
                   WHERE company_id=%s AND department_id=%s
                     AND indent_type=%s AND indent_date=%s LIMIT 1""",
                (user["company_id"], dept_id, indent_type, indent_date))
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "An indent already exists for this department and date"}), 400

    cur.execute("""INSERT INTO indents (company_id, department_id, indent_type, indent_date, status, created_by)
                   VALUES (%s,%s,%s,%s,'PENDING',%s) RETURNING id""",
                (user["company_id"], dept_id, indent_type, indent_date, user["id"]))
    indent_id = cur.fetchone()[0]
    for it in normalized_items:
        cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                    (indent_id, it["id"], it["qty"]))
    conn.commit()
    cur.close()
    conn.close()
    redirect_url = "/store/transfer" if user["role"] == "store" else url_for("home")
    return jsonify({"ok": True, "indent_id": indent_id, "redirect": redirect_url})


# ---------- Veg Indent ----------
@app.route("/indent/veg")
def indent_veg():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    finalize_due_veg_orders(user["company_id"])
    dept_id = request.args.get("dept")
    delivery_date_text = request.args.get("date")
    try:
        delivery_date = date.fromisoformat(delivery_date_text) if delivery_date_text else date.today() + timedelta(days=1)
    except ValueError:
        delivery_date = date.today() + timedelta(days=1)
    if delivery_date < date.today():
        delivery_date = date.today()
    if not dept_id:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id FROM departments WHERE company_id=%s AND is_active=TRUE ORDER BY id LIMIT 1", (user["company_id"],))
        r = cur.fetchone()
        cur.close()
        conn.close()
        if not r:
            flash("No departments configured")
            return redirect(url_for("home"))
        dept_id = r[0]

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT name FROM departments WHERE id=%s AND company_id=%s", (dept_id, user["company_id"]))
    drow = cur.fetchone()
    if not drow:
        cur.close()
        conn.close()
        return redirect(url_for("home"))
    dept_name = drow[0]

    cur.execute("""SELECT id, status FROM indents
                   WHERE company_id=%s AND department_id=%s AND indent_type='VEG'
                     AND indent_date=%s LIMIT 1""",
                (user["company_id"], dept_id, delivery_date))
    existing = cur.fetchone()
    is_locked = existing is not None
    indent_id = existing[0] if existing else None
    status = existing[1] if existing else None

    cur.execute("""SELECT i.id, i.name, i.category, i.unit, i.icon_url, di.fixed_qty
                   FROM items i JOIN department_items di ON di.item_id = i.id
                   WHERE di.department_id=%s AND i.item_type='VEG' AND i.is_active=TRUE
                   ORDER BY i.category, i.name""", (dept_id,))
    rows = cur.fetchall()
    if not rows:
        cur.execute("""SELECT i.id, i.name, i.category, i.unit, i.icon_url, NULL::numeric AS fixed_qty
                       FROM items i WHERE i.company_id=%s AND i.item_type='VEG' AND i.is_active=TRUE
                       ORDER BY i.category, i.name""", (user["company_id"],))
        rows = cur.fetchall()

    grouped = {}
    categories = []
    for r in rows:
        cat = r[2]
        if cat not in grouped:
            grouped[cat] = []
            categories.append(cat)
        grouped[cat].append({
            "id": r[0], "name": r[1], "category": r[2], "unit": r[3], "icon_url": r[4],
            "fixed_qty": float(r[5]) if r[5] is not None else 0,
            "qty": 0
        })

    if indent_id:
        cur.execute("""SELECT ii.item_id, ii.qty FROM indent_items ii
                       JOIN items i ON i.id=ii.item_id
                       WHERE ii.indent_id=%s AND i.item_type='VEG'""", (indent_id,))
        qty_map = {r[0]: float(r[1]) for r in cur.fetchall()}
        for cat in grouped:
            for it in grouped[cat]:
                if it["id"] in qty_map:
                    it["qty"] = qty_map[it["id"]]
    else:
        for cat in grouped:
            for it in grouped[cat]:
                it["qty"] = it["fixed_qty"]

    cur.close()
    conn.close()
    return render_template("indent_veg.html",
                           dept_id=dept_id, dept_name=dept_name,
                           grouped=grouped, categories=categories,
                           indent_id=indent_id, is_locked=is_locked,
                           status=status or "NEW",
                           status_class=status.lower() if status else "pending",
                           today=delivery_date.isoformat())


@app.route("/veg/indent")
def veg_indent_alias():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    dept_id = request.args.get("dept")
    if not dept_id:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id FROM departments WHERE company_id=%s AND is_active=TRUE ORDER BY id LIMIT 1", (user["company_id"],))
        r = cur.fetchone()
        cur.close()
        conn.close()
        if not r:
            flash("No departments configured")
            return redirect(url_for("home"))
        dept_id = r[0]
    return redirect(url_for("indent_veg", dept=dept_id))


@app.route("/indent/veg", methods=["POST"])
def indent_veg_create():
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    finalize_due_veg_orders(user["company_id"])
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"ok": False, "error": "Invalid request"}), 400
    try:
        dept_id = int(data["dept"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid department"}), 400
    try:
        delivery_date = date.fromisoformat(data.get("delivery_date", (date.today() + timedelta(days=1)).isoformat()))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid delivery date"}), 400
    if delivery_date < date.today():
        return jsonify({"ok": False, "error": "Delivery date cannot be in the past"}), 400
    items = data.get("items")
    if not isinstance(items, list):
        return jsonify({"ok": False, "error": "Invalid request"}), 400
    normalized_items = []
    for it in items:
        try:
            item_id = int(it["id"])
            qty = float(it["qty"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"ok": False, "error": "Invalid item"}), 400
        if qty < 0:
            return jsonify({"ok": False, "error": "Quantity cannot be negative"}), 400
        if qty > 0:
            normalized_items.append({"id": item_id, "qty": qty})
    if not normalized_items:
        return jsonify({"ok": False, "error": "Please select at least one item"}), 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM departments WHERE id=%s AND company_id=%s AND is_active=TRUE",
                (dept_id, user["company_id"]))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Invalid department"}), 400
    cur.execute("""SELECT id FROM indents
                   WHERE company_id=%s AND department_id=%s AND indent_type='VEG'
                     AND indent_date=%s LIMIT 1""",
                (user["company_id"], dept_id, delivery_date))
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Veg Order already exists for this department and delivery date"}), 400
    cur.execute("""INSERT INTO indents (company_id, department_id, indent_type, indent_date, status, created_by)
                   VALUES (%s,%s,'VEG',%s,'PENDING',%s) RETURNING id""",
                (user["company_id"], dept_id, delivery_date, user["id"]))
    indent_id = cur.fetchone()[0]
    for it in normalized_items:
        cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                    (indent_id, it["id"], it["qty"]))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"ok": True, "indent_id": indent_id})


@app.route("/indent/veg/update/<int:iid>", methods=["POST"])
def indent_veg_update(iid):
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT id, status, indent_date FROM indents
                   WHERE id=%s AND company_id=%s AND indent_type='VEG'
                     AND status IN ('PENDING','AUTHORIZED','FINAL')""",
                (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Indent locked or not found"}), 403
    if row[1] == "FINAL" and not (user["role"] == "store" and row[2] == date.today()):
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Approved Veg Orders can only be changed by Store on delivery date"}), 403
    data = request.get_json()
    cur.execute("DELETE FROM indent_items WHERE indent_id=%s", (iid,))
    for it in data["items"]:
        cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                    (iid, it["id"], it["qty"]))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"ok": True})


# ---------- Veg Issue ----------
@app.route("/veg/issue")
def veg_issue_list():
    user = current_user()
    if not user:
        return redirect(url_for("home"))
    if user["role"] == "veg":
        return redirect(url_for("home"))
    if user["role"] != "admin":
        return redirect(url_for("home"))

    date_from_raw = request.args.get("from", "").strip()
    date_to_raw = request.args.get("to", "").strip()
    today_str = date.today().isoformat()

    try:
        date_from = date.fromisoformat(date_from_raw).isoformat() if date_from_raw else today_str
    except ValueError:
        date_from = today_str

    try:
        date_to = date.fromisoformat(date_to_raw).isoformat() if date_to_raw else date_from
    except ValueError:
        date_to = date_from

    if date_from > date_to:
        date_from, date_to = date_to, date_from

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT i.id, i.indent_date, i.status, d.name, COALESCE(u.full_name, u.user_id)
                   FROM indents i JOIN departments d ON d.id = i.department_id JOIN users u ON u.id = i.created_by
                   WHERE i.company_id=%s AND i.indent_type='VEG'
                     AND i.indent_date BETWEEN %s AND %s
                   ORDER BY i.id DESC LIMIT 200""",
                (user["company_id"], date_from, date_to))
    indents = [{"id": r[0], "date": str(r[1]), "status": r[2], "dept": r[3], "by": r[4]} for r in cur.fetchall()]
    cur.close()
    conn.close()
    return render_template("veg_issue.html", indents=indents, date_from=date_from, date_to=date_to)


@app.route("/veg/issue/<int:iid>", methods=["GET", "POST"])
def veg_issue_detail(iid):
    user = current_user()
    if not user:
        if request.method == "POST":
            return jsonify({"ok": False, "error": "auth"}), 401
        return redirect(url_for("login_page"))
    if user["role"] != "admin":
        if request.method == "POST":
            return jsonify({"ok": False, "error": "forbidden"}), 403
        return redirect(url_for("home"))

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT i.id, i.indent_date, i.status, d.name
                   FROM indents i JOIN departments d ON d.id=i.department_id
                   WHERE i.id=%s AND i.company_id=%s AND i.indent_type='VEG'""",
                (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        if request.method == "POST":
            return jsonify({"ok": False, "error": "Not found"}), 404
        return redirect(url_for("veg_issue_list"))

    if request.method == "POST":
        data = request.get_json()
        for it in data["items"]:
            cur.execute("UPDATE indent_items SET issued_qty=%s WHERE id=%s AND indent_id=%s",
                        (it["issued_qty"], it["id"], iid))
        cur.execute("UPDATE indents SET status='ISSUED', issued_at=NOW() WHERE id=%s AND company_id=%s",
                    (iid, user["company_id"]))
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"ok": True})

    indent = {"id": row[0], "date": str(row[1]), "status": row[2], "dept": row[3]}
    cur.execute("""SELECT ii.id, it.name, ii.qty, ii.issued_qty, it.unit
                   FROM indent_items ii JOIN items it ON it.id=ii.item_id
                   WHERE ii.indent_id=%s ORDER BY ii.id""", (iid,))
    items = [{"id": r[0], "name": r[1], "qty": float(r[2]),
              "issued_qty": float(r[3]) if r[3] is not None else 0,
              "unit": r[4]} for r in cur.fetchall()]
    cur.close()
    conn.close()
    return render_template("veg_issue_detail.html", indent=indent, items=items)


# ---------- Indent view / edit / authorize / issue ----------
@app.route("/indent/<int:iid>")
def indent_view(iid):
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    finalize_due_veg_orders(user["company_id"])
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT i.id, i.indent_type, i.indent_date, i.status, d.name, COALESCE(u.full_name,u.user_id), i.department_id
                   FROM indents i JOIN departments d ON d.id=i.department_id JOIN users u ON u.id=i.created_by
                   WHERE i.id=%s AND i.company_id=%s""", (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return redirect(url_for("home"))
    indent = {"id": row[0], "indent_type": row[1], "indent_date": str(row[2]), "status": row[3],
              "dept_name": row[4], "created_by_name": row[5], "department_id": row[6]}

    cur.execute("""SELECT ii.id, it.id, it.name, ii.qty, ii.approved_qty, ii.remarks, it.unit, ii.issued_qty
                   FROM indent_items ii JOIN items it ON it.id=ii.item_id
                   WHERE ii.indent_id=%s ORDER BY ii.id""", (iid,))
    items = [{
        "id": r[0], "item_id": r[1], "name": r[2], "qty": float(r[3]),
        "approved_qty": float(r[4]) if r[4] is not None else None,
        "remarks": r[5], "unit": r[6],
        "issued_qty": float(r[7]) if r[7] is not None else None
    } for r in cur.fetchall()]
    cur.close()
    conn.close()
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
    finalize_due_veg_orders(user["company_id"])
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, indent_type, indent_date, status, department_id FROM indents WHERE id=%s AND company_id=%s",
                (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return redirect(url_for("home"))
    indent = {"id": row[0], "indent_type": row[1], "indent_date": str(row[2]),
              "status": row[3], "department_id": row[4]}
    if not can_edit_indent(user, indent):
        cur.close()
        conn.close()
        flash("You cannot edit this indent")
        return redirect(url_for("indent_view", iid=iid))

    if request.method == "POST":
        data = request.get_json()
        cur.execute("DELETE FROM indent_items WHERE indent_id=%s", (iid,))
        for it in data["items"]:
            cur.execute("INSERT INTO indent_items (indent_id, item_id, qty) VALUES (%s,%s,%s)",
                        (iid, it["id"], it["qty"]))
        if user["role"] == "store" and indent["indent_type"] == "VEG" and indent["indent_date"] == date.today().isoformat():
            cur.execute("UPDATE indent_items SET approved_qty=qty WHERE indent_id=%s", (iid,))
            cur.execute("UPDATE indents SET status='FINAL', authorized_by=COALESCE(authorized_by,%s), authorized_at=COALESCE(authorized_at,NOW()) WHERE id=%s",
                        (user["id"], iid))
        else:
            cur.execute("UPDATE indents SET status='PENDING', authorized_by=NULL, authorized_at=NULL WHERE id=%s", (iid,))
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"ok": True})

    cur.execute("SELECT ii.item_id, ii.qty FROM indent_items ii WHERE ii.indent_id=%s", (iid,))
    current_items = {r[0]: float(r[1]) for r in cur.fetchall()}
    if indent["indent_type"] == "VEG":
        cur.execute("""SELECT i.id, i.name, i.category, i.unit, i.icon_url
                       FROM items i JOIN department_items di ON di.item_id = i.id
                       WHERE di.department_id=%s AND i.item_type='VEG' AND i.is_active=TRUE
                       ORDER BY i.category, i.name""", (indent["department_id"],))
    else:
        cur.execute("""SELECT i.id, i.name, i.category, i.unit, i.icon_url
                       FROM items i JOIN department_items di ON di.item_id = i.id
                       WHERE di.department_id=%s AND i.item_type='STORE' AND i.is_active=TRUE
                       ORDER BY i.name""", (indent["department_id"],))
    rows = cur.fetchall()
    if not rows:
        if indent["indent_type"] == "VEG":
            cur.execute("SELECT id, name, category, unit, icon_url FROM items WHERE company_id=%s AND item_type='VEG' AND is_active=TRUE ORDER BY category, name",
                        (user["company_id"],))
        else:
            cur.execute("SELECT id, name, category, unit, icon_url FROM items WHERE company_id=%s AND item_type='STORE' AND is_active=TRUE ORDER BY category, name",
                        (user["company_id"],))
        rows = cur.fetchall()

    grouped = {}
    categories = []
    for r in rows:
        cat = r[2] or "Items"
        if cat not in grouped:
            grouped[cat] = []
            categories.append(cat)
        grouped[cat].append({
            "id": r[0], "name": r[1], "category": r[2], "unit": r[3], "icon_url": r[4],
            "qty": current_items.get(r[0], 0)
        })
    cur.close()
    conn.close()
    return render_template("indent_edit.html", indent=indent, grouped=grouped,
                           categories=categories, today=date.today().isoformat())


@app.route("/indent/<int:iid>/delete", methods=["POST"])
def indent_delete(iid):
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    if user["role"] not in ("admin", "store"):
        return jsonify({"ok": False, "error": "Only Store/Admin can delete"}), 403
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT status FROM indents WHERE id=%s AND company_id=%s", (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Indent not found"}), 404
    if row[0] not in ("PENDING", "AUTHORIZED"):
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": f"{row[0]} indent cannot be deleted"}), 400
    cur.execute("DELETE FROM indents WHERE id=%s AND company_id=%s", (iid, user["company_id"]))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"ok": True})


@app.route("/indent/<int:iid>/authorize", methods=["POST"])
def indent_authorize(iid):
    user = current_user()
    if not user:
        return jsonify({"error": "auth"}), 401
    if user["role"] not in ("admin", "store") and "indent_authorize" not in user_perms(user["id"]):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    data = request.get_json()
    if data.get("next_status") not in ("AUTHORIZED", "FINAL"):
        return jsonify({"ok": False, "error": "Invalid status"}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT status FROM indents WHERE id=%s AND company_id=%s", (iid, user["company_id"]))
    row = cur.fetchone()
    if not row or row[0] not in ("PENDING",):
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "This indent cannot be authorized"}), 400
    for it in data["items"]:
        cur.execute("UPDATE indent_items SET approved_qty=%s WHERE id=%s AND indent_id=%s",
                    (it["approved_qty"], it["id"], iid))
    cur.execute("UPDATE indents SET status=%s, authorized_by=%s, authorized_at=NOW() WHERE id=%s AND company_id=%s",
                (data["next_status"], user["id"], iid, user["company_id"]))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"ok": True})


@app.route("/indent/<int:iid>/issue", methods=["POST"])
def indent_issue(iid):
    user = current_user()
    if not user or user["role"] not in ["admin", "store"]:
        return jsonify({"error": "auth"}), 401
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"ok": False, "error": "Invalid request"}), 400
    if not isinstance(data.get("items"), list) or not data["items"]:
        return jsonify({"ok": False, "error": "Select at least one item"}), 400
    try:
        entries = []
        if any(not isinstance(item, dict) for item in data["items"]):
            raise ValueError("Invalid indent item")
        for item in data["items"]:
            qty = _decimal(item.get("qty"), "issue quantity")
            if qty <= 0:
                raise ValueError("Issue quantity must be greater than zero")
            entries.append((int(item["item_id"]), int(item["row_id"]), qty, item.get("name", "")))
        if len({row_id for _, row_id, _, _ in entries}) != len(entries):
            raise ValueError("An indent row can only be issued once")
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": friendly_error(exc)}), 400
    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT status, indent_type, department_id FROM indents WHERE id=%s AND company_id=%s FOR UPDATE",
                (iid, user["company_id"]))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Indent not found"}), 404
    if row[1] != "STORE":
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Only STORE indents can be issued here"}), 400
    if row[0] not in ("AUTHORIZED", "PENDING"):
        cur.close()
        conn.close()
        return jsonify({"ok": False, "error": "Indent is not authorized"}), 400

    try:
        for item_id, row_id, qty, item_name in entries:
            cur.execute("""SELECT qty, approved_qty FROM indent_items
                           WHERE id=%s AND indent_id=%s AND item_id=%s FOR UPDATE""",
                        (row_id, iid, item_id))
            indent_item = cur.fetchone()
            if not indent_item:
                conn.rollback()
                return jsonify({"ok": False, "error": "Indent item not found"}), 400
            max_qty = Decimal(str(indent_item[1] if indent_item[1] is not None else indent_item[0]))
            if qty > max_qty:
                conn.rollback()
                return jsonify({"ok": False, "error": f"Issue quantity exceeds approved quantity for {item_name}"}), 400
            cur.execute("""SELECT 1 FROM items WHERE id=%s AND company_id=%s
                           AND item_type='STORE' AND is_active=TRUE""", (item_id, user["company_id"]))
            if not cur.fetchone():
                conn.rollback()
                return jsonify({"ok": False, "error": "Invalid item or issue quantity"}), 400
            cur.execute("""INSERT INTO stock (company_id, item_id, qty) VALUES (%s, %s, 0)
                           ON CONFLICT (company_id, item_id) DO NOTHING""", (user["company_id"], item_id))
            cur.execute("SELECT qty FROM stock WHERE company_id=%s AND item_id=%s FOR UPDATE",
                        (user["company_id"], item_id))
            current = Decimal(str(cur.fetchone()[0]))
            new_qty = current - qty
            if new_qty < 0:
                conn.rollback()
                return jsonify({"ok": False, "error": f"Insufficient stock: {item_name}"}), 400

            cur.execute("UPDATE stock SET qty=%s, updated_at=NOW() WHERE company_id=%s AND item_id=%s",
                        (new_qty, user["company_id"], item_id))
            cur.execute("""INSERT INTO stock_ledger
                           (company_id, item_id, ref_type, ref_id, department_id, qty_change, balance_after, remarks, created_by)
                           VALUES (%s, %s, 'ISSUE', %s, %s, %s, %s, %s, %s)""",
                        (user["company_id"], item_id, iid, row[2], -qty, new_qty,
                         f"Indent #{iid} issued to department #{row[2]}", user["id"]))
            cur.execute("UPDATE indent_items SET issued_qty=%s WHERE id=%s AND indent_id=%s AND item_id=%s",
                        (qty, row_id, iid, item_id))
            if cur.rowcount != 1:
                conn.rollback()
                return jsonify({"ok": False, "error": "Indent item not found"}), 400

        cur.execute("UPDATE indents SET status='ISSUED', issued_at=NOW() WHERE id=%s", (iid,))
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return jsonify({"ok": False, "error": friendly_error(exc)}), 500
    finally:
        cur.close()
        conn.close()
    return jsonify({"ok": True})


# ---------- Friendly error pages (raw error user ko kabhi nahi) ----------
@app.errorhandler(404)
def not_found(_err):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Ye page nahi mila"}), 404
    return render_template("error.html", code=404,
                           message="Ye page nahi mila. Dashboard se sahi option chuno."), 404


@app.errorhandler(500)
def server_error(_err):
    # Asal wajah Render logs mein jaye, user ko sirf friendly page dikhe.
    app.logger.exception("500 error on %s %s", request.method, request.path)
    if request.path.startswith("/api/"):
        return jsonify({"ok": False,
                        "error": "Kuch gadbad ho gayi. Dobara try karo."}), 500
    return render_template("error.html", code=500,
                           message="Kuch gadbad ho gayi. Thodi der baad dobara try karo."), 500


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
