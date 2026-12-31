"""Accounts + CRM/Loyalty + Advanced Reports module for PortionOS (v6 schema).

Boss ka order: sab daalo, poora working — expense/income, cash/bank book,
P&L, GST (GSTR-1/3B summary), Tally XML export, supplier/customer ledger,
coupons, loyalty/wallet, birthday/anniversary WhatsApp queue, aur advanced
analytics reports. Har query company_id se bandhi hai, har route par module
switch check hota hai (pro_common.require, default ON), har write par audit
log banta hai, aur user ko hamesha friendly Hinglish error dikhta hai.

Module switches:
  accounts           -> /accounts/*
  crm_loyalty        -> /crm/*
  analytics_reports  -> /reports/advanced*

Note (approx hisaab, UI mein bhi likha hai):
  * COGS / food-cost items.avg_cost se approx hai (avg_cost na ho to
    purchase_price). Purchase P&L mein alag column hai, double minus nahi.
  * GST CGST/SGST aadha-aadha (intra-state) maana hai; customer ka state
    master mein nahi hai, isliye IGST alag nahi nikala.
  * Cash/Bank book mein split payment (bill_payments) ho to wahi gina jata
    hai, warna bill ka tender_mode — double counting nahi hoti.
  * Salary expense category P&L ke "expenses" se bahar hai kyunki salary
    cost salary_slips se alag column mein aati hai.
"""
import csv
import io
from datetime import date, timedelta
from decimal import Decimal
from xml.sax.saxutils import escape as xml_escape

from flask import (Blueprint, Response, flash, jsonify, redirect,
                   render_template, request, url_for)

from db import get_db, resolve_master_code
from pro_common import audit, dec, login_redirect, money, require, rows_to_dicts
from ui_helpers import friendly_error

bp = Blueprint("accounts", __name__)

ADMIN_ONLY = ("admin",)
ADMIN_STORE = ("admin", "store")  # sirf coupon validate (billing)
PAYMENT_MODES = ("CASH", "UPI", "CARD", "BANK", "NEFT", "RTGS", "CHEQUE")
CASH_MODES = ("CASH",)
BANK_MODES = ("UPI", "CARD", "BANK", "NEFT", "RTGS", "CHEQUE")
MODE_LEDGER = {
    "CASH": "Cash", "UPI": "Bank (UPI)", "CARD": "Bank (Card)",
    "BANK": "Bank", "NEFT": "Bank", "RTGS": "Bank", "CHEQUE": "Bank",
    "CREDIT": "Sundry Debtors",
}


# ---------------------------------------------------------------- pure maths
def _as_date(value):
    """date / ISO string / None -> date ya None (pure helper)."""
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def gst_breakdown(taxable_amount, gst_percent, inter_state=False):
    """Ek taxable rakam par GST: CGST+SGST (intra) ya IGST (inter).

    >>> gst_breakdown(1000, 18)["gst_amount"]
    Decimal('180.00')
    """
    taxable = dec(taxable_amount, "taxable amount")
    percent = dec(gst_percent, "GST percent")
    if taxable < 0:
        raise ValueError("Taxable amount negative nahi ho sakta.")
    if not Decimal("0") <= percent <= Decimal("100"):
        raise ValueError("GST percent 0 se 100 ke beech hona chahiye.")
    gst = money(taxable * percent / Decimal("100"))
    if inter_state:
        cgst = sgst = Decimal("0.00")
        igst = gst
    else:
        cgst = money(gst / 2)
        sgst = gst - cgst  # odd paisa SGST mein, kul hamesha gst ke barabar
        igst = Decimal("0.00")
    return {
        "taxable_amount": money(taxable), "gst_percent": percent,
        "gst_amount": gst, "cgst": cgst, "sgst": sgst, "igst": igst,
        "total_amount": money(taxable + gst),
    }


def summarise_gst_slabs(lines):
    """GSTR-1 slab summary: (B2B/B2C, GST%) ke hisaab se jodo.

    lines: dicts jinke paas party_type, tax_percent, taxable_amount,
    tax_amount, total_amount, bills hon. CGST/SGST aadha-aadha.
    """
    grouped = {}
    for line in lines or []:
        party = str(line.get("party_type") or "B2C").upper()
        if party not in ("B2B", "B2C"):
            party = "B2C"
        slab = dec(line.get("tax_percent"), "GST percent")
        key = (party, slab)
        row = grouped.setdefault(key, {
            "party_type": party, "tax_percent": slab, "bills": 0,
            "taxable_amount": Decimal("0"), "tax_amount": Decimal("0"),
            "total_amount": Decimal("0"),
        })
        row["bills"] += int(line.get("bills") or 0)
        row["taxable_amount"] += dec(line.get("taxable_amount"), "taxable")
        row["tax_amount"] += dec(line.get("tax_amount"), "GST")
        row["total_amount"] += dec(line.get("total_amount"), "total")
    out = []
    for row in grouped.values():
        row["taxable_amount"] = money(row["taxable_amount"])
        row["tax_amount"] = money(row["tax_amount"])
        row["total_amount"] = money(row["total_amount"])
        row["cgst"] = money(row["tax_amount"] / 2)
        row["sgst"] = row["tax_amount"] - row["cgst"]
        out.append(row)
    out.sort(key=lambda r: (r["party_type"], r["tax_percent"]))
    return out


def compute_gst_3b(output_gst, input_gst, sale_taxable=0, purchase_taxable=0):
    """GSTR-3B summary: net payable, ya ITC carry-forward agar input zyada."""
    output_gst = money(dec(output_gst, "output GST"))
    input_gst = money(dec(input_gst, "input GST"))
    net = money(output_gst - input_gst)
    return {
        "sale_taxable": money(dec(sale_taxable, "sale taxable")),
        "purchase_taxable": money(dec(purchase_taxable, "purchase taxable")),
        "output_gst": output_gst, "input_gst": input_gst,
        "net_payable": net if net > 0 else Decimal("0.00"),
        "itc_carry_forward": -net if net < 0 else Decimal("0.00"),
    }


def coupon_discount(coupon, bill_amount, today=None):
    """Coupon validate + discount calculate (pure, DB nahi chhoota).

    coupon: coupons table jaisa dict ya None. Return hamesha dict:
    {valid, discount, final_amount, message}. used_count yahan nahi badhta —
    wo billing ke time badhega, validate sirf check hai.
    """
    bill = dec(bill_amount, "bill amount")
    result = {"valid": False, "discount": Decimal("0.00"),
              "final_amount": money(bill) if bill > 0 else Decimal("0.00"),
              "message": ""}
    if bill <= 0:
        result["message"] = "Bill amount pehle daalo."
        return result
    if not coupon:
        result["message"] = "Ye coupon code nahi mila."
        return result
    if not coupon.get("is_active", True):
        result["message"] = "Ye coupon band hai."
        return result
    today = _as_date(today) or date.today()
    valid_from, valid_to = _as_date(coupon.get("valid_from")), _as_date(coupon.get("valid_to"))
    if valid_from and today < valid_from:
        result["message"] = f"Ye coupon {valid_from.isoformat()} se chalega."
        return result
    if valid_to and today > valid_to:
        result["message"] = "Ye coupon expire ho gaya hai."
        return result
    min_bill = dec(coupon.get("min_bill"), "minimum bill")
    if bill < min_bill:
        result["message"] = f"Is coupon ke liye kam se kam ₹{min_bill:.0f} ka bill chahiye."
        return result
    usage_limit = int(coupon.get("usage_limit") or 0)
    if usage_limit and int(coupon.get("used_count") or 0) >= usage_limit:
        result["message"] = "Is coupon ki limit poori ho gayi hai."
        return result
    value = dec(coupon.get("discount_value"), "discount")
    if value <= 0:
        result["message"] = "Coupon par discount set nahi hai."
        return result
    if str(coupon.get("discount_type") or "PERCENT").upper() == "FLAT":
        discount = min(value, bill)
    else:
        if value > 100:
            result["message"] = "Coupon percent galat set hai (100 se zyada)."
            return result
        discount = bill * value / Decimal("100")
        max_discount = dec(coupon.get("max_discount"), "maximum discount")
        if max_discount > 0:
            discount = min(discount, max_discount)
    discount = money(min(discount, bill))
    result.update(valid=True, discount=discount,
                  final_amount=money(bill - discount),
                  message=f"Coupon lag gaya — ₹{discount:.2f} discount.")
    return result


def compute_pl(sale, cogs, expenses, salary_cost, other_income=0, purchase=0):
    """P&L ek period ka (pure). Gross = sale - COGS, Net uske baad sab ghata ke."""
    sale = money(dec(sale, "sale"))
    cogs = money(dec(cogs, "COGS"))
    expenses = money(dec(expenses, "expenses"))
    salary_cost = money(dec(salary_cost, "salary cost"))
    other_income = money(dec(other_income, "other income"))
    purchase = money(dec(purchase, "purchase"))
    gross = money(sale - cogs)
    net = money(gross - expenses - salary_cost + other_income)

    def pct(part):
        return money(part * 100 / sale) if sale > 0 else Decimal("0.00")

    return {
        "sale": sale, "purchase": purchase, "cogs": cogs,
        "gross_profit": gross, "gross_margin_percent": pct(gross),
        "expenses": expenses, "salary_cost": salary_cost,
        "other_income": other_income, "net_profit": net,
        "net_margin_percent": pct(net),
        "food_cost_percent": pct(cogs),
    }


def allocate_fifo(grns, amount):
    """Supplier payment ko sabse purane unpaid GRN se FIFO mein baanto (pure).

    grns: [{id, due}, ...] purane-se-naye order mein. Return:
    (allocations [{grn_id, amount}], bacha_hua_advance)
    """
    remaining = money(dec(amount, "payment amount"))
    if remaining <= 0:
        raise ValueError("Payment amount zero se zyada hona chahiye.")
    allocations = []
    for grn in grns or []:
        if remaining <= 0:
            break
        due = money(dec(grn.get("due"), "GRN due"))
        if due <= 0:
            continue
        take = min(due, remaining)
        allocations.append({"grn_id": grn["id"], "amount": take})
        remaining = money(remaining - take)
    return allocations, remaining


def build_tally_xml(vouchers):
    """Tally voucher import XML (pure). Voucher entries debit/credit dicts.

    Tally convention: debit amount negative + ISDEEMEDPOSITIVE=Yes,
    credit amount positive + No.
    """
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             "<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>",
             "<BODY><IMPORTDATA><REQUESTDESC><REPORTNAME>Vouchers</REPORTNAME>",
             "</REQUESTDESC><REQUESTDATA>"]
    for v in vouchers or []:
        vdate = _as_date(v.get("date")) or date.today()
        parts.append('<TALLYMESSAGE xmlns:UDF="TallyUDF">')
        parts.append(f'<VOUCHER VCHTYPE="{xml_escape(str(v.get("vch_type") or "Journal"))}" ACTION="Create">')
        parts.append(f"<DATE>{vdate.strftime('%Y%m%d')}</DATE>")
        parts.append(f"<VOUCHERTYPENAME>{xml_escape(str(v.get('vch_type') or 'Journal'))}</VOUCHERTYPENAME>")
        if v.get("number"):
            parts.append(f"<VOUCHERNUMBER>{xml_escape(str(v['number']))}</VOUCHERNUMBER>")
        if v.get("narration"):
            parts.append(f"<NARRATION>{xml_escape(str(v['narration']))}</NARRATION>")
        for entry in v.get("entries") or []:
            debit = money(dec(entry.get("debit"), "debit"))
            credit = money(dec(entry.get("credit"), "credit"))
            if debit == 0 and credit == 0:
                continue
            amount = -debit if debit else credit
            deemed = "Yes" if debit else "No"
            parts.append("<ALLLEDGERENTRIES.LIST>")
            parts.append(f"<LEDGERNAME>{xml_escape(str(entry.get('ledger') or 'Suspense'))}</LEDGERNAME>")
            parts.append(f"<ISDEEMEDPOSITIVE>{deemed}</ISDEEMEDPOSITIVE>")
            parts.append(f"<AMOUNT>{amount:.2f}</AMOUNT>")
            parts.append("</ALLLEDGERENTRIES.LIST>")
        parts.append("</VOUCHER></TALLYMESSAGE>")
    parts.append("</REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>")
    return "\n".join(parts)


def upcoming_occasions(customers, today=None, days=7):
    """Birthday/anniversary aaj se `days` din ke andar (pure, saal ignore).

    29 Feb wala birthday non-leap saal mein 28 Feb ko maana jata hai.
    """
    today = _as_date(today) or date.today()
    out = []
    for cust in customers or []:
        for field, label in (("birthday", "Birthday"), ("anniversary", "Anniversary")):
            occ = _as_date(cust.get(field))
            if not occ:
                continue
            for year in (today.year, today.year + 1):
                try:
                    this_year = date(year, occ.month, occ.day)
                except ValueError:  # 29 Feb
                    this_year = date(year, 2, 28)
                delta = (this_year - today).days
                if 0 <= delta <= days:
                    out.append({**cust, "occasion": label,
                                "occasion_date": this_year, "days_left": delta})
                    break
    out.sort(key=lambda r: (r["days_left"], str(r.get("name") or "")))
    return out


# ---------------------------------------------------------------- helpers
def _guard(module):
    """(user, None) ya (None, login redirect). Module OFF par require flash karta hai."""
    user = require(roles=ADMIN_ONLY, perm=module, module=module)
    if not user:
        return None, login_redirect()
    return user, None


def _dates():
    today = date.today()
    date_from = _as_date(request.args.get("from")) or today.replace(day=1)
    date_to = _as_date(request.args.get("to")) or today
    if date_from > date_to:
        date_from, date_to = date_to, date_from
    return date_from, date_to


def _csv_response(headers, rows, filename):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    return Response(buf.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": f"attachment; filename={filename}"})


def _positive_amount(raw, field="amount"):
    amount = money(dec(raw, field))
    if amount <= 0:
        raise ValueError(f"{field.capitalize()} zero se zyada hona chahiye.")
    return amount


def _mode(raw, default="CASH"):
    mode = str(raw or default).strip().upper()
    if mode not in PAYMENT_MODES:
        raise ValueError("Payment mode sahi chuno (Cash/UPI/Card/Bank).")
    return mode


def _form_date(raw):
    parsed = _as_date(raw)
    if raw and not parsed:
        raise ValueError("Date sahi daalo.")
    return parsed or date.today()


# ---------------------------------------------------------------- accounts home
@bp.route("/accounts")
def accounts_home():
    user, resp = _guard("accounts")
    if resp:
        return resp
    return render_template("acc_home.html", user=user)


@bp.route("/crm")
def crm_home():
    user, resp = _guard("crm_loyalty")
    if resp:
        return resp
    return render_template("crm_home.html", user=user)


# ---------------------------------------------------------------- expenses
@bp.route("/accounts/expenses", methods=["GET", "POST"])
def expenses():
    user, resp = _guard("accounts")
    if resp:
        return resp
    cid = user["company_id"]
    if request.method == "POST":
        conn = get_db(); cur = conn.cursor()
        try:
            if request.form.get("action") == "category":
                name = str(request.form.get("category_name") or "").strip()
                if not name:
                    raise ValueError("Category ka naam daalo.")
                code = resolve_master_code(cur, "expense_categories", cid,
                                           request.form.get("code", ""))
                cur.execute("""INSERT INTO expense_categories (company_id,code,name)
                               VALUES (%s,%s,%s) ON CONFLICT (company_id,name)
                               DO UPDATE SET is_active=TRUE RETURNING id""",
                            (cid, code, name[:100]))
                cat_id = cur.fetchone()[0]
                audit(cur, user, "CREATE", "expense_categories", cat_id, name)
                flash(f"Category '{name}' ready hai.")
            else:
                entry_type = str(request.form.get("entry_type") or "EXPENSE").upper()
                if entry_type not in ("EXPENSE", "INCOME"):
                    raise ValueError("Entry type Expense ya Income hona chahiye.")
                amount = _positive_amount(request.form.get("amount"))
                category_id = request.form.get("category_id") or None
                category_name = str(request.form.get("category_name") or "").strip()
                if category_id:
                    cur.execute("""SELECT id,name FROM expense_categories
                                   WHERE id=%s AND company_id=%s""",
                                (int(category_id), cid))
                    row = cur.fetchone()
                    if not row:
                        raise ValueError("Ye category is company ki nahi hai.")
                    category_id, category_name = row
                elif category_name:
                    code = resolve_master_code(cur, "expense_categories",
                                               cid, "")
                    cur.execute("""INSERT INTO expense_categories
                                   (company_id,code,name)
                                   VALUES (%s,%s,%s)
                                   ON CONFLICT (company_id,name)
                                   DO UPDATE SET is_active=TRUE RETURNING id""",
                                (cid, code, category_name[:100]))
                    category_id = cur.fetchone()[0]
                else:
                    category_name = "Miscellaneous" if entry_type == "EXPENSE" else "Other Income"
                cur.execute("""INSERT INTO expense_entries
                    (company_id,entry_date,entry_type,category_id,category_name,
                     amount,payment_mode,paid_to,bill_no,remarks,created_by)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (cid, _form_date(request.form.get("entry_date")), entry_type,
                     category_id, category_name[:100], amount,
                     _mode(request.form.get("payment_mode")),
                     (request.form.get("paid_to") or "").strip()[:150] or None,
                     (request.form.get("bill_no") or "").strip()[:80] or None,
                     (request.form.get("remarks") or "").strip()[:255] or None,
                     user["id"]))
                entry_id = cur.fetchone()[0]
                audit(cur, user, "CREATE", "expense_entries", entry_id,
                      f"{entry_type} {category_name} ₹{amount}")
                flash("Entry save ho gayi. ✅")
            conn.commit()
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        finally:
            cur.close(); conn.close()
        return redirect(url_for("accounts.expenses"))

    date_from, date_to = _dates()
    entry_type = str(request.args.get("entry_type") or "").upper()
    category_id = request.args.get("category_id") or ""
    where = ["company_id=%s", "entry_date BETWEEN %s AND %s"]
    params = [cid, date_from, date_to]
    if entry_type in ("EXPENSE", "INCOME"):
        where.append("entry_type=%s"); params.append(entry_type)
    if category_id.isdigit():
        where.append("category_id=%s"); params.append(int(category_id))
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(f"""SELECT id,entry_date,entry_type,category_name,amount,
                               payment_mode,paid_to,bill_no,remarks
                        FROM expense_entries WHERE {' AND '.join(where)}
                        ORDER BY entry_date DESC,id DESC LIMIT 1000""", params)
        entries = rows_to_dicts(cur)
        cur.execute("""SELECT id,name FROM expense_categories
                       WHERE company_id=%s AND is_active=TRUE ORDER BY name""", (cid,))
        categories = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); entries, categories = [], []
    finally:
        cur.close(); conn.close()
    totals = {
        "expense": sum((money(e["amount"]) for e in entries if e["entry_type"] == "EXPENSE"), Decimal("0")),
        "income": sum((money(e["amount"]) for e in entries if e["entry_type"] == "INCOME"), Decimal("0")),
    }
    totals["net"] = totals["income"] - totals["expense"]
    if request.args.get("format") == "csv":
        return _csv_response(
            ["Date", "Type", "Category", "Amount", "Mode", "Paid To/From", "Bill No", "Remarks"],
            [[e["entry_date"], e["entry_type"], e["category_name"], e["amount"],
              e["payment_mode"], e["paid_to"], e["bill_no"], e["remarks"]] for e in entries],
            f"expenses-{date_from}-to-{date_to}.csv")
    return render_template("acc_expenses.html", user=user, entries=entries,
                           categories=categories, totals=totals,
                           date_from=date_from, date_to=date_to,
                           entry_type=entry_type, category_id=category_id,
                           modes=PAYMENT_MODES, today=date.today())


# ---------------------------------------------------------------- cash / bank book
def _book_union(modes, opening=False):
    """Cash/Bank book ke saare sources ek UNION mein.

    opening=True par date_from se pehle ka net balance (ek number),
    warna date range ki entries. Modes placeholders har fragment mein
    dobara aate hain — params usi order mein bante hain.
    """
    ph = ",".join(["%s"] * len(modes))

    def date_cond(col):
        return f"{col} < %s" if opening else f"{col} BETWEEN %s AND %s"

    salary_date = "COALESCE(ss.paid_date, make_date(ss.period_year, ss.period_month, 1))"
    fragments = [
        # Sale: split payment ho to bill_payments, warna bill ka tender_mode
        f"""SELECT b.bill_date AS dt,
                   'Sale Bill ' || COALESCE(b.bill_no, '#' || b.id) AS particulars,
                   COALESCE(b.customer_name, 'Walk-in') AS ref,
                   b.total_amount AS amount_in, 0::numeric AS amount_out
            FROM sales_bills b
            WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER')
              AND {date_cond('b.bill_date')}
              AND UPPER(COALESCE(b.tender_mode,'CASH')) IN ({ph})
              AND NOT EXISTS (SELECT 1 FROM bill_payments bp WHERE bp.bill_id=b.id)""",
        f"""SELECT b.bill_date,
                   'Sale Bill ' || COALESCE(b.bill_no, '#' || b.id) || ' (' || bp.tender_mode || ')',
                   COALESCE(bp.reference, b.customer_name, 'Walk-in'),
                   bp.amount, 0::numeric
            FROM bill_payments bp JOIN sales_bills b ON b.id=bp.bill_id
            WHERE bp.company_id=%s AND b.company_id=%s AND b.status='FINAL'
              AND {date_cond('b.bill_date')}
              AND UPPER(COALESCE(bp.tender_mode,'CASH')) IN ({ph})""",
        f"""SELECT entry_date,
                   CASE WHEN entry_type='INCOME' THEN 'Income: ' ELSE 'Expense: ' END
                       || COALESCE(category_name,'Miscellaneous'),
                   COALESCE(paid_to, bill_no, remarks, '-'),
                   CASE WHEN entry_type='INCOME' THEN amount ELSE 0::numeric END,
                   CASE WHEN entry_type='EXPENSE' THEN amount ELSE 0::numeric END
            FROM expense_entries
            WHERE company_id=%s AND {date_cond('entry_date')}
              AND UPPER(COALESCE(payment_mode,'CASH')) IN ({ph})""",
        f"""SELECT sp.payment_date,
                   'Supplier Payment: ' || COALESCE(s.name,'Supplier'),
                   COALESCE(sp.reference, sp.remarks, '-'),
                   0::numeric, sp.amount
            FROM supplier_payments sp LEFT JOIN suppliers s ON s.id=sp.supplier_id
            WHERE sp.company_id=%s AND {date_cond('sp.payment_date')}
              AND UPPER(COALESCE(sp.payment_mode,'BANK')) IN ({ph})""",
        f"""SELECT {salary_date},
                   'Salary Paid: ' || COALESCE(st.name,'Staff'),
                   COALESCE(ss.payment_mode,'-'),
                   0::numeric, ss.net_payable
            FROM salary_slips ss LEFT JOIN staff st ON st.id=ss.staff_id
            WHERE ss.company_id=%s AND (ss.status='PAID' OR ss.paid_date IS NOT NULL)
              AND {date_cond(salary_date)}
              AND UPPER(COALESCE(ss.payment_mode,'CASH')) IN ({ph})""",
    ]
    sql = " UNION ALL ".join(fragments)
    if opening:
        sql = f"SELECT COALESCE(SUM(amount_in - amount_out),0) FROM ({sql}) book"
    else:
        sql = f"SELECT * FROM ({sql}) book ORDER BY dt, particulars"
    return sql


def _book_params(cid, modes, date_from, date_to, opening=False):
    dates = [date_from] if opening else [date_from, date_to]
    params = []
    # fragment order: sale, split sale (company do baar), expense, supplier, salary
    params += [cid] + dates + list(modes)
    params += [cid, cid] + dates + list(modes)
    params += [cid] + dates + list(modes)
    params += [cid] + dates + list(modes)
    params += [cid] + dates + list(modes)
    return params


def _book_view(title, modes, filename_prefix):
    user, resp = _guard("accounts")
    if resp:
        return resp
    date_from, date_to = _dates()
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(_book_union(modes, opening=True),
                    _book_params(user["company_id"], modes, date_from, date_to, opening=True))
        opening = money(cur.fetchone()[0])
        cur.execute(_book_union(modes),
                    _book_params(user["company_id"], modes, date_from, date_to))
        entries = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); opening, entries = Decimal("0"), []
    finally:
        cur.close(); conn.close()
    balance = opening
    total_in = total_out = Decimal("0")
    for e in entries:
        e["amount_in"], e["amount_out"] = money(e["amount_in"]), money(e["amount_out"])
        balance += e["amount_in"] - e["amount_out"]
        e["balance"] = money(balance)
        total_in += e["amount_in"]; total_out += e["amount_out"]
    if request.args.get("format") == "csv":
        rows = [[date_from, "Opening Balance", "", "", "", opening]]
        rows += [[e["dt"], e["particulars"], e["ref"], e["amount_in"],
                  e["amount_out"], e["balance"]] for e in entries]
        return _csv_response(["Date", "Particulars", "Ref", "In (₹)", "Out (₹)", "Balance (₹)"],
                             rows, f"{filename_prefix}-{date_from}-to-{date_to}.csv")
    return render_template("acc_book.html", user=user, title=title, entries=entries,
                           opening=opening, closing=money(balance),
                           total_in=money(total_in), total_out=money(total_out),
                           date_from=date_from, date_to=date_to,
                           book_key=filename_prefix)


@bp.route("/accounts/cash-book")
def cash_book():
    return _book_view("Cash Book", CASH_MODES, "cash-book")


@bp.route("/accounts/bank-book")
def bank_book():
    return _book_view("Bank Book (UPI / Card / Bank)", BANK_MODES, "bank-book")


# ---------------------------------------------------------------- P&L
@bp.route("/accounts/pl")
def profit_loss():
    user, resp = _guard("accounts")
    if resp:
        return resp
    cid = user["company_id"]
    date_from, date_to = _dates()
    months = {}

    def bucket(month):
        return months.setdefault(month, {
            "month": month, "sale": Decimal("0"), "bills": 0,
            "cogs": Decimal("0"), "purchase": Decimal("0"),
            "expenses": Decimal("0"), "other_income": Decimal("0"),
            "salary_cost": Decimal("0")})

    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT date_trunc('month',bill_date)::date, COUNT(*),
                              COALESCE(SUM(CASE WHEN COALESCE(gross_amount,0)>0
                                                THEN gross_amount-COALESCE(discount_amount,0)
                                                ELSE total_amount-COALESCE(gst_amount,0) END),0)
                       FROM sales_bills WHERE company_id=%s AND status='FINAL'
                         AND bill_type IN ('SALE','TRANSFER') AND bill_date BETWEEN %s AND %s
                       GROUP BY 1""", (cid, date_from, date_to))
        for month, bills, sale in cur.fetchall():
            b = bucket(month); b["bills"] = bills; b["sale"] = money(sale)
        cur.execute("""SELECT date_trunc('month',b.bill_date)::date,
                              COALESCE(SUM(sbi.qty * CASE
                                  WHEN COALESCE(i.avg_cost,0)>0 THEN i.avg_cost
                                  ELSE COALESCE(i.purchase_price,0) END),0)
                       FROM sales_bill_items sbi
                       JOIN sales_bills b ON b.id=sbi.bill_id
                       JOIN items i ON i.id=sbi.item_id
                       WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER')
                         AND b.bill_date BETWEEN %s AND %s GROUP BY 1""",
                    (cid, date_from, date_to))
        for month, cogs in cur.fetchall():
            bucket(month)["cogs"] = money(cogs)
        cur.execute("""SELECT date_trunc('month',COALESCE(invoice_date,grn_date))::date,
                              COALESCE(SUM(COALESCE(invoice_amount,0)-COALESCE(gst_amount,0)),0)
                       FROM grn WHERE company_id=%s
                         AND COALESCE(invoice_date,grn_date) BETWEEN %s AND %s
                       GROUP BY 1""", (cid, date_from, date_to))
        for month, purchase in cur.fetchall():
            bucket(month)["purchase"] = money(purchase)
        # Salary category expense yahan nahi — salary cost slips se alag aati hai
        cur.execute("""SELECT date_trunc('month',entry_date)::date, entry_type,
                              COALESCE(SUM(amount),0)
                       FROM expense_entries WHERE company_id=%s
                         AND entry_date BETWEEN %s AND %s
                         AND NOT (entry_type='EXPENSE'
                                  AND LOWER(COALESCE(category_name,''))='salary')
                       GROUP BY 1,2""", (cid, date_from, date_to))
        for month, entry_type, amount in cur.fetchall():
            key = "other_income" if entry_type == "INCOME" else "expenses"
            bucket(month)[key] = money(amount)
        cur.execute("""SELECT make_date(period_year,period_month,1),
                              COALESCE(SUM(CASE
                                  WHEN COALESCE(gross_amount,0)+COALESCE(overtime_amount,0)>0
                                  THEN gross_amount+COALESCE(overtime_amount,0)
                                  ELSE COALESCE(net_payable,0) END),0)
                       FROM salary_slips WHERE company_id=%s
                         AND COALESCE(status,'')<>'CANCELLED'
                         AND make_date(period_year,period_month,1)
                             BETWEEN date_trunc('month',%s::date)::date AND %s
                       GROUP BY 1""", (cid, date_from, date_to))
        for month, salary in cur.fetchall():
            bucket(month)["salary_cost"] = money(salary)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); months = {}
    finally:
        cur.close(); conn.close()

    rows = []
    for month in sorted(months):
        b = months[month]
        pl = compute_pl(b["sale"], b["cogs"], b["expenses"], b["salary_cost"],
                        b["other_income"], b["purchase"])
        rows.append({**b, **pl, "label": month.strftime("%b %Y")})
    totals = compute_pl(
        sum((r["sale"] for r in rows), Decimal("0")),
        sum((r["cogs"] for r in rows), Decimal("0")),
        sum((r["expenses"] for r in rows), Decimal("0")),
        sum((r["salary_cost"] for r in rows), Decimal("0")),
        sum((r["other_income"] for r in rows), Decimal("0")),
        sum((r["purchase"] for r in rows), Decimal("0")))
    totals["bills"] = sum(r["bills"] for r in rows)
    if request.args.get("format") == "csv":
        headers = ["Month", "Bills", "Sale (ex-GST)", "Purchase (ex-GST)",
                   "COGS (avg cost)", "Gross Profit", "Gross %", "Expenses",
                   "Salary Cost", "Other Income", "Net Profit", "Net %"]
        data = [[r["label"], r["bills"], r["sale"], r["purchase"], r["cogs"],
                 r["gross_profit"], r["gross_margin_percent"], r["expenses"],
                 r["salary_cost"], r["other_income"], r["net_profit"],
                 r["net_margin_percent"]] for r in rows]
        data.append(["TOTAL", totals["bills"], totals["sale"], totals["purchase"],
                     totals["cogs"], totals["gross_profit"],
                     totals["gross_margin_percent"], totals["expenses"],
                     totals["salary_cost"], totals["other_income"],
                     totals["net_profit"], totals["net_margin_percent"]])
        return _csv_response(headers, data, f"pl-{date_from}-to-{date_to}.csv")
    return render_template("acc_pl.html", user=user, rows=rows, totals=totals,
                           date_from=date_from, date_to=date_to)


# ---------------------------------------------------------------- GST
@bp.route("/accounts/gst")
def gst_summary():
    user, resp = _guard("accounts")
    if resp:
        return resp
    cid = user["company_id"]
    date_from, date_to = _dates()
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT CASE WHEN c.gst_no IS NOT NULL AND TRIM(c.gst_no)<>''
                                   THEN 'B2B' ELSE 'B2C' END AS party_type,
                              COALESCE(sbi.tax_percent,0) AS tax_percent,
                              COUNT(DISTINCT b.id) AS bills,
                              COALESCE(SUM(sbi.qty*sbi.rate
                                           -COALESCE(sbi.discount_amount,0)),0)
                                  AS taxable_amount,
                              COALESCE(SUM(sbi.tax_amount),0) AS tax_amount,
                              COALESCE(SUM(sbi.line_total),0) AS total_amount
                       FROM sales_bill_items sbi
                       JOIN sales_bills b ON b.id=sbi.bill_id
                       LEFT JOIN departments c ON c.id=b.department_id
                       WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER')
                         AND b.bill_date BETWEEN %s AND %s
                       GROUP BY 1,2 ORDER BY 1,2""", (cid, date_from, date_to))
        slab_rows = summarise_gst_slabs(rows_to_dicts(cur))
        cur.execute("""SELECT COALESCE(SUM(total_amount-COALESCE(gst_amount,0)),0),
                              COALESCE(SUM(gst_amount),0), COUNT(*)
                       FROM sales_bills WHERE company_id=%s AND status='FINAL'
                         AND bill_type IN ('SALE','TRANSFER') AND bill_date BETWEEN %s AND %s""",
                    (cid, date_from, date_to))
        sale_taxable, output_gst, bill_count = cur.fetchone()
        cur.execute("""SELECT COALESCE(SUM(COALESCE(invoice_amount,0)
                                           -COALESCE(gst_amount,0)),0),
                              COALESCE(SUM(gst_amount),0)
                       FROM grn WHERE company_id=%s
                         AND COALESCE(invoice_date,grn_date) BETWEEN %s AND %s""",
                    (cid, date_from, date_to))
        purchase_taxable, purchase_gst = cur.fetchone()
        cur.execute("""SELECT COALESCE(SUM(gst_amount),0),
                              COALESCE(SUM(total_amount),0)
                       FROM purchase_returns WHERE company_id=%s
                         AND return_date BETWEEN %s AND %s""",
                    (cid, date_from, date_to))
        return_gst, return_total = cur.fetchone()
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
        slab_rows, sale_taxable, output_gst, bill_count = [], 0, 0, 0
        purchase_taxable = purchase_gst = return_gst = return_total = 0
    finally:
        cur.close(); conn.close()
    input_gst = money(dec(purchase_gst) - dec(return_gst))
    gstr3b = compute_gst_3b(output_gst, input_gst, sale_taxable,
                            money(dec(purchase_taxable) - dec(return_total)))
    if request.args.get("format") == "csv":
        if request.args.get("type") == "gstr3b":
            return _csv_response(
                ["Particulars", "Amount (₹)"],
                [["Sale Taxable (ex-GST)", gstr3b["sale_taxable"]],
                 ["Output GST", gstr3b["output_gst"]],
                 ["Purchase Taxable (ex-GST, return ghata ke)", gstr3b["purchase_taxable"]],
                 ["Input GST (ITC, return ghata ke)", gstr3b["input_gst"]],
                 ["Net GST Payable", gstr3b["net_payable"]],
                 ["ITC Carry Forward", gstr3b["itc_carry_forward"]]],
                f"gstr3b-summary-{date_from}-to-{date_to}.csv")
        return _csv_response(
            ["Party Type", "GST %", "Bills", "Taxable (₹)", "CGST (₹)",
             "SGST (₹)", "Total GST (₹)", "Invoice Total (₹)"],
            [[r["party_type"], r["tax_percent"], r["bills"], r["taxable_amount"],
              r["cgst"], r["sgst"], r["tax_amount"], r["total_amount"]]
             for r in slab_rows],
            f"gstr1-summary-{date_from}-to-{date_to}.csv")
    return render_template("acc_gst.html", user=user, slab_rows=slab_rows,
                           gstr3b=gstr3b, bill_count=bill_count,
                           date_from=date_from, date_to=date_to)


# ---------------------------------------------------------------- Tally export
@bp.route("/accounts/tally-export")
def tally_export():
    user, resp = _guard("accounts")
    if resp:
        return resp
    cid = user["company_id"]
    date_from, date_to = _dates()
    vouchers = []
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT bill_date,bill_no,customer_name,tender_mode,
                              gst_amount,total_amount
                       FROM sales_bills WHERE company_id=%s AND status='FINAL'
                         AND bill_type IN ('SALE','TRANSFER') AND bill_date BETWEEN %s AND %s
                       ORDER BY bill_date,id""", (cid, date_from, date_to))
        for bill_date, bill_no, customer, tender, gst, total in cur.fetchall():
            total, gst = money(total), money(gst)
            mode = str(tender or "CASH").upper()
            debit_ledger = (customer or "Sundry Debtors") if mode == "CREDIT" \
                else MODE_LEDGER.get(mode, "Cash")
            vouchers.append({
                "date": bill_date, "vch_type": "Sales", "number": bill_no,
                "narration": f"PortionOS sale bill {bill_no or ''}".strip(),
                "entries": [
                    {"ledger": debit_ledger, "debit": total},
                    {"ledger": "Sales Account", "credit": money(total - gst)},
                    {"ledger": "Output GST", "credit": gst},
                ]})
        cur.execute("""SELECT COALESCE(g.invoice_date,g.grn_date),g.invoice_no,
                              COALESCE(s.name,g.supplier_name,'Sundry Creditors'),
                              g.gst_amount,g.invoice_amount
                       FROM grn g LEFT JOIN suppliers s ON s.id=g.supplier_id
                       WHERE g.company_id=%s
                         AND COALESCE(g.invoice_date,g.grn_date) BETWEEN %s AND %s
                       ORDER BY 1,g.id""", (cid, date_from, date_to))
        for grn_date, invoice_no, supplier, gst, total in cur.fetchall():
            total, gst = money(total), money(gst)
            vouchers.append({
                "date": grn_date, "vch_type": "Purchase", "number": invoice_no,
                "narration": f"PortionOS purchase / GRN {invoice_no or ''}".strip(),
                "entries": [
                    {"ledger": "Purchase Account", "debit": money(total - gst)},
                    {"ledger": "Input GST", "debit": gst},
                    {"ledger": supplier, "credit": total},
                ]})
        cur.execute("""SELECT entry_date,entry_type,category_name,amount,
                              payment_mode,paid_to,bill_no,remarks
                       FROM expense_entries WHERE company_id=%s
                         AND entry_date BETWEEN %s AND %s
                       ORDER BY entry_date,id""", (cid, date_from, date_to))
        for entry_date, entry_type, category, amount, mode, paid_to, bill_no, remarks in cur.fetchall():
            amount = money(amount)
            mode_ledger = MODE_LEDGER.get(str(mode or "CASH").upper(), "Cash")
            category = category or ("Other Income" if entry_type == "INCOME" else "Miscellaneous Expenses")
            narration = " · ".join(str(x) for x in (paid_to, bill_no, remarks) if x) \
                or f"PortionOS {entry_type.lower()} entry"
            if entry_type == "INCOME":
                entries = [{"ledger": mode_ledger, "debit": amount},
                           {"ledger": category, "credit": amount}]
                vch_type = "Receipt"
            else:
                entries = [{"ledger": category, "debit": amount},
                           {"ledger": mode_ledger, "credit": amount}]
                vch_type = "Payment"
            vouchers.append({"date": entry_date, "vch_type": vch_type,
                             "number": bill_no, "narration": narration,
                             "entries": entries})
        audit(cur, user, "EXPORT", "tally_vouchers", None,
              f"{date_from} to {date_to}: {len(vouchers)} vouchers")
        conn.commit()
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
        return redirect(url_for("accounts.accounts_home"))
    finally:
        cur.close(); conn.close()
    return Response(build_tally_xml(vouchers), mimetype="application/xml",
                    headers={"Content-Disposition":
                             f"attachment; filename=tally-vouchers-{date_from}-to-{date_to}.xml"})


# ---------------------------------------------------------------- supplier ledger
_SUPPLIER_DUE_SQL = """
SELECT s.id, s.name, s.phone, s.gst_no,
       COALESCE(s.opening_balance,0) AS opening_balance,
       COALESCE(g.grn_total,0) AS grn_total,
       COALESCE(g.grn_paid,0) AS grn_paid,
       COALESCE(r.return_total,0) AS return_total,
       COALESCE(p.payment_total,0) AS payment_total,
       COALESCE(s.opening_balance,0) + COALESCE(g.grn_total,0)
           - COALESCE(r.return_total,0) - COALESCE(p.payment_total,0)
           AS outstanding
FROM suppliers s
LEFT JOIN (SELECT supplier_id, SUM(COALESCE(invoice_amount,0)) AS grn_total,
                  SUM(COALESCE(paid_amount,0)) AS grn_paid
           FROM grn WHERE company_id=%s AND supplier_id IS NOT NULL
           GROUP BY supplier_id) g ON g.supplier_id=s.id
LEFT JOIN (SELECT supplier_id, SUM(COALESCE(total_amount,0)) AS return_total
           FROM purchase_returns WHERE company_id=%s AND supplier_id IS NOT NULL
           GROUP BY supplier_id) r ON r.supplier_id=s.id
LEFT JOIN (SELECT supplier_id, SUM(amount) AS payment_total
           FROM supplier_payments WHERE company_id=%s AND supplier_id IS NOT NULL
           GROUP BY supplier_id) p ON p.supplier_id=s.id
WHERE s.company_id=%s AND s.is_active=TRUE
"""


def _supplier_dues(cur, cid, supplier_id=None):
    sql = _SUPPLIER_DUE_SQL
    params = [cid, cid, cid, cid]
    if supplier_id:
        sql += " AND s.id=%s"
        params.append(supplier_id)
    sql += " ORDER BY outstanding DESC, s.name"
    cur.execute(sql, params)
    return rows_to_dicts(cur)


def _refresh_supplier_outstanding(cur, cid, supplier_id):
    rows = _supplier_dues(cur, cid, supplier_id)
    outstanding = money(rows[0]["outstanding"]) if rows else Decimal("0.00")
    cur.execute("UPDATE suppliers SET outstanding=%s WHERE id=%s AND company_id=%s",
                (outstanding, supplier_id, cid))
    return outstanding


@bp.route("/accounts/supplier-ledger")
def supplier_ledger():
    user, resp = _guard("accounts")
    if resp:
        return resp
    conn = get_db(); cur = conn.cursor()
    try:
        suppliers = _supplier_dues(cur, user["company_id"])
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); suppliers = []
    finally:
        cur.close(); conn.close()
    if request.args.get("format") == "csv":
        return _csv_response(
            ["Supplier", "Phone", "GST", "Opening", "GRN Total", "Returns",
             "Payments", "Outstanding"],
            [[s["name"], s["phone"], s["gst_no"], s["opening_balance"],
              s["grn_total"], s["return_total"], s["payment_total"],
              s["outstanding"]] for s in suppliers],
            "supplier-ledger.csv")
    total_due = sum((money(s["outstanding"]) for s in suppliers
                     if money(s["outstanding"]) > 0), Decimal("0"))
    return render_template("acc_supplier_ledger.html", user=user,
                           suppliers=suppliers, total_due=money(total_due))


@bp.route("/accounts/supplier-payment", methods=["GET", "POST"])
def supplier_payment():
    user, resp = _guard("accounts")
    if resp:
        return resp
    cid = user["company_id"]
    if request.method == "POST":
        conn = get_db(); cur = conn.cursor()
        try:
            supplier_id = int(request.form.get("supplier_id") or 0)
            amount = _positive_amount(request.form.get("amount"), "payment amount")
            cur.execute("""SELECT id,name FROM suppliers
                           WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                        (supplier_id, cid))
            supplier = cur.fetchone()
            if not supplier:
                raise ValueError("Supplier sahi chuno — ye is company ka nahi hai.")
            payment_date = _form_date(request.form.get("payment_date"))
            mode = _mode(request.form.get("payment_mode"), "BANK")
            reference = (request.form.get("reference") or "").strip()[:100] or None
            remarks = (request.form.get("remarks") or "").strip()[:255] or None
            cur.execute("""INSERT INTO supplier_payments
                (company_id,supplier_id,payment_date,amount,payment_mode,
                 reference,remarks,created_by)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (cid, supplier_id, payment_date, amount, mode,
                         reference, remarks, user["id"]))
            payment_id = cur.fetchone()[0]
            # FIFO: sabse purana unpaid GRN pehle band hoga
            cur.execute("""SELECT id, COALESCE(invoice_amount,0)-COALESCE(paid_amount,0)
                           FROM grn WHERE company_id=%s AND supplier_id=%s
                             AND COALESCE(invoice_amount,0) > COALESCE(paid_amount,0)
                           ORDER BY COALESCE(invoice_date,grn_date), id""",
                        (cid, supplier_id))
            unpaid = [{"id": r[0], "due": r[1]} for r in cur.fetchall()]
            allocations, advance = allocate_fifo(unpaid, amount)
            for alloc in allocations:
                cur.execute("""UPDATE grn
                               SET paid_amount=COALESCE(paid_amount,0)+%s,
                                   payment_status=CASE
                                       WHEN COALESCE(paid_amount,0)+%s
                                            >= COALESCE(invoice_amount,0)
                                       THEN 'PAID' ELSE 'PARTIAL' END
                               WHERE id=%s AND company_id=%s""",
                            (alloc["amount"], alloc["amount"],
                             alloc["grn_id"], cid))
            outstanding = _refresh_supplier_outstanding(cur, cid, supplier_id)
            audit(cur, user, "CREATE", "supplier_payments", payment_id,
                  f"{supplier[1]} ₹{amount} {mode}, {len(allocations)} GRN FIFO")
            conn.commit()
            msg = f"{supplier[1]} ko ₹{amount:.2f} payment save ho gaya. Bacha due: ₹{outstanding:.2f}."
            if advance > 0:
                msg += f" ₹{advance:.2f} advance mein raha (koi GRN due nahi bacha)."
            flash(msg)
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        finally:
            cur.close(); conn.close()
        return redirect(url_for("accounts.supplier_payment"))

    conn = get_db(); cur = conn.cursor()
    try:
        suppliers = _supplier_dues(cur, cid)
        cur.execute("""SELECT sp.id,sp.payment_date,s.name AS supplier_name,
                              sp.amount,sp.payment_mode,sp.reference,sp.remarks
                       FROM supplier_payments sp
                       LEFT JOIN suppliers s ON s.id=sp.supplier_id
                       WHERE sp.company_id=%s
                       ORDER BY sp.payment_date DESC,sp.id DESC LIMIT 100""", (cid,))
        payments = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); suppliers, payments = [], []
    finally:
        cur.close(); conn.close()
    return render_template("acc_supplier_payment.html", user=user,
                           suppliers=suppliers, payments=payments,
                           modes=PAYMENT_MODES, today=date.today(),
                           preselect=request.args.get("supplier_id") or "")


@bp.route("/accounts/supplier/<int:supplier_id>")
def supplier_detail(supplier_id):
    user, resp = _guard("accounts")
    if resp:
        return resp
    cid = user["company_id"]
    conn = get_db(); cur = conn.cursor()
    try:
        dues = _supplier_dues(cur, cid, supplier_id)
        if not dues:
            flash("Supplier nahi mila.")
            return redirect(url_for("accounts.supplier_ledger"))
        cur.execute("""SELECT id,COALESCE(invoice_date,grn_date) AS grn_date,
                              invoice_no,invoice_amount,paid_amount,payment_status
                       FROM grn WHERE company_id=%s AND supplier_id=%s
                       ORDER BY COALESCE(invoice_date,grn_date) DESC,id DESC
                       LIMIT 200""", (cid, supplier_id))
        grns = rows_to_dicts(cur)
        cur.execute("""SELECT id,payment_date,amount,payment_mode,reference,remarks
                       FROM supplier_payments
                       WHERE company_id=%s AND supplier_id=%s
                       ORDER BY payment_date DESC,id DESC LIMIT 200""",
                    (cid, supplier_id))
        payments = rows_to_dicts(cur)
        cur.execute("""SELECT id,return_date,return_type,total_amount,reason
                       FROM purchase_returns
                       WHERE company_id=%s AND supplier_id=%s
                       ORDER BY return_date DESC,id DESC LIMIT 100""",
                    (cid, supplier_id))
        returns = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
        return redirect(url_for("accounts.supplier_ledger"))
    finally:
        cur.close(); conn.close()
    return render_template("acc_supplier_detail.html", user=user, supplier=dues[0],
                           grns=grns, payments=payments, returns=returns)


# ---------------------------------------------------------------- customer ledger
@bp.route("/accounts/customer-ledger")
def customer_ledger():
    user, resp = _guard("accounts")
    if resp:
        return resp
    show_all = request.args.get("all") == "1"
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(f"""SELECT c.id,c.code,c.name,COALESCE(c.phone,c.incharge_phone) AS phone,c.credit_limit,
                               COALESCE(c.outstanding,0) AS outstanding,
                               COALESCE(c.wallet_balance,0) AS wallet_balance,
                               COALESCE(c.loyalty_points,0) AS loyalty_points,
                               (SELECT MAX(cl.entry_date) FROM customer_ledger cl
                                WHERE cl.department_id=c.id AND cl.company_id=c.company_id)
                                   AS last_entry
                        FROM departments c
                        WHERE c.company_id=%s AND LOWER(c.name)<>'store' AND c.is_active=TRUE
                        {'' if show_all else 'AND COALESCE(c.outstanding,0)<>0'}
                        ORDER BY outstanding DESC,c.name""",
                    (user["company_id"],))
        customers = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); customers = []
    finally:
        cur.close(); conn.close()
    if request.args.get("format") == "csv":
        return _csv_response(
            ["Code", "Customer", "Phone", "Credit Limit", "Outstanding",
             "Wallet", "Points", "Last Entry"],
            [[c["code"], c["name"], c["phone"], c["credit_limit"],
              c["outstanding"], c["wallet_balance"], c["loyalty_points"],
              c["last_entry"]] for c in customers],
            "customer-ledger.csv")
    total_due = sum((money(c["outstanding"]) for c in customers
                     if money(c["outstanding"]) > 0), Decimal("0"))
    return render_template("acc_customer_ledger.html", user=user,
                           customers=customers, total_due=money(total_due),
                           show_all=show_all)


@bp.route("/accounts/customer/<int:customer_id>", methods=["GET", "POST"])
def customer_detail(customer_id):
    user, resp = _guard("accounts")
    if resp:
        return resp
    cid = user["company_id"]
    if request.method == "POST":
        conn = get_db(); cur = conn.cursor()
        try:
            cur.execute("""SELECT id,name,COALESCE(outstanding,0) FROM departments
                           WHERE id=%s AND company_id=%s FOR UPDATE""",
                        (customer_id, cid))
            row = cur.fetchone()
            if not row:
                raise ValueError("Department (Customer) nahi mila.")
            amount = _positive_amount(request.form.get("amount"))
            entry_kind = str(request.form.get("entry_kind") or "PAYMENT").upper()
            if entry_kind not in ("PAYMENT", "DUE"):
                raise ValueError("Entry type sahi chuno.")
            mode = _mode(request.form.get("payment_mode"))
            remarks = (request.form.get("remarks") or "").strip()[:200]
            outstanding = money(row[2])
            if entry_kind == "PAYMENT":
                debit, credit = Decimal("0"), amount
                new_outstanding = money(outstanding - amount)
                note = f"Payment receive ({mode})" + (f" · {remarks}" if remarks else "")
            else:
                debit, credit = amount, Decimal("0")
                new_outstanding = money(outstanding + amount)
                note = "Due / opening balance" + (f" · {remarks}" if remarks else "")
            cur.execute("""INSERT INTO customer_ledger
                (company_id,department_id,entry_date,entry_type,debit,credit,
                 balance_after,ref_type,remarks,created_by)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (cid, customer_id,
                         _form_date(request.form.get("entry_date")), entry_kind,
                         debit, credit, new_outstanding, entry_kind,
                         note[:255], user["id"]))
            ledger_id = cur.fetchone()[0]
            cur.execute("""UPDATE departments SET outstanding=%s
                           WHERE id=%s AND company_id=%s""",
                        (new_outstanding, customer_id, cid))
            audit(cur, user, "CREATE", "customer_ledger", ledger_id,
                  f"{row[1]} {entry_kind} ₹{amount} {mode}")
            conn.commit()
            flash(f"{row[1]} ki entry save ho gayi. Ab due: ₹{new_outstanding:.2f}.")
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        finally:
            cur.close(); conn.close()
        return redirect(url_for("accounts.customer_detail", customer_id=customer_id))

    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT id,code,name,COALESCE(phone,incharge_phone) AS phone,email,address,city,gst_no,
                              credit_limit,COALESCE(outstanding,0) AS outstanding,
                              COALESCE(wallet_balance,0) AS wallet_balance,
                              COALESCE(loyalty_points,0) AS loyalty_points,
                              birthday,anniversary
                       FROM departments WHERE id=%s AND company_id=%s""",
                    (customer_id, cid))
        rows = rows_to_dicts(cur)
        if not rows:
            flash("Department (Customer) nahi mila.")
            return redirect(url_for("accounts.customer_ledger"))
        customer = rows[0]
        cur.execute("""SELECT id,entry_date,entry_type,debit,credit,
                              balance_after,ref_type,remarks
                       FROM customer_ledger
                       WHERE company_id=%s AND department_id=%s
                       ORDER BY entry_date DESC,id DESC LIMIT 200""",
                    (cid, customer_id))
        ledger = rows_to_dicts(cur)
        cur.execute("""SELECT id,bill_date,bill_no,total_amount,tender_mode,status
                       FROM sales_bills
                       WHERE company_id=%s AND department_id=%s
                       ORDER BY bill_date DESC,id DESC LIMIT 50""",
                    (cid, customer_id))
        bills = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
        return redirect(url_for("accounts.customer_ledger"))
    finally:
        cur.close(); conn.close()
    return render_template("acc_customer_detail.html", user=user,
                           customer=customer, ledger=ledger, bills=bills,
                           modes=PAYMENT_MODES, today=date.today())


# ---------------------------------------------------------------- CRM: coupons
@bp.route("/crm/coupons", methods=["GET", "POST"])
def coupons():
    user, resp = _guard("crm_loyalty")
    if resp:
        return resp
    cid = user["company_id"]
    if request.method == "POST":
        conn = get_db(); cur = conn.cursor()
        try:
            if request.form.get("action") == "toggle":
                coupon_id = int(request.form.get("coupon_id") or 0)
                cur.execute("""UPDATE coupons SET is_active=NOT COALESCE(is_active,TRUE)
                               WHERE id=%s AND company_id=%s RETURNING code,is_active""",
                            (coupon_id, cid))
                row = cur.fetchone()
                if not row:
                    raise ValueError("Coupon nahi mila.")
                audit(cur, user, "UPDATE", "coupons", coupon_id,
                      f"{row[0]} {'ON' if row[1] else 'OFF'}")
                flash(f"Coupon {row[0]} {'chalu' if row[1] else 'band'} kar diya.")
            else:
                code = str(request.form.get("code") or "").strip().upper()
                if not code or len(code) > 40:
                    raise ValueError("Coupon code daalo (40 akshar tak).")
                discount_type = str(request.form.get("discount_type") or "PERCENT").upper()
                if discount_type not in ("PERCENT", "FLAT"):
                    raise ValueError("Discount type Percent ya Flat rakho.")
                value = _positive_amount(request.form.get("discount_value"), "discount")
                if discount_type == "PERCENT" and value > 100:
                    raise ValueError("Percent discount 100 se zyada nahi ho sakta.")
                valid_from = _as_date(request.form.get("valid_from"))
                valid_to = _as_date(request.form.get("valid_to"))
                if valid_from and valid_to and valid_from > valid_to:
                    raise ValueError("Valid-from date, valid-to se pehle honi chahiye.")
                usage_limit = int(dec(request.form.get("usage_limit"), "usage limit"))
                if usage_limit < 0:
                    raise ValueError("Usage limit negative nahi ho sakta.")
                cur.execute("""INSERT INTO coupons
                    (company_id,code,title,discount_type,discount_value,min_bill,
                     max_discount,valid_from,valid_to,usage_limit)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                            (cid, code,
                             (request.form.get("title") or "").strip()[:150] or None,
                             discount_type, value,
                             money(dec(request.form.get("min_bill"), "minimum bill")),
                             money(dec(request.form.get("max_discount"), "maximum discount")),
                             valid_from, valid_to, usage_limit))
                coupon_id = cur.fetchone()[0]
                audit(cur, user, "CREATE", "coupons", coupon_id,
                      f"{code} {discount_type} {value}")
                flash(f"Coupon {code} ban gaya. 🎟️")
            conn.commit()
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        finally:
            cur.close(); conn.close()
        return redirect(url_for("accounts.coupons"))

    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT id,code,title,discount_type,discount_value,min_bill,
                              max_discount,valid_from,valid_to,usage_limit,
                              used_count,is_active
                       FROM coupons WHERE company_id=%s
                       ORDER BY is_active DESC,code""", (cid,))
        coupon_rows = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); coupon_rows = []
    finally:
        cur.close(); conn.close()
    return render_template("crm_coupons.html", user=user, coupons=coupon_rows,
                           today=date.today())


@bp.route("/crm/coupon/validate", methods=["POST"])
def coupon_validate():
    user = require(roles=ADMIN_STORE, perm="crm_loyalty", module="crm_loyalty")
    if not user:
        return jsonify({"ok": False, "valid": False,
                        "message": "Pehle login karo."}), 401
    data = request.get_json(silent=True) or request.form
    code = str(data.get("code") or "").strip().upper()
    try:
        bill_amount = dec(data.get("bill_amount", data.get("amount")), "bill amount")
    except ValueError:
        return jsonify({"ok": False, "valid": False,
                        "message": "Bill amount sahi daalo."}), 400
    if not code:
        return jsonify({"ok": False, "valid": False,
                        "message": "Coupon code daalo."}), 400
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT id,code,title,discount_type,discount_value,min_bill,
                              max_discount,valid_from,valid_to,usage_limit,
                              used_count,is_active
                       FROM coupons WHERE company_id=%s AND UPPER(code)=%s""",
                    (user["company_id"], code))
        rows = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback()
        return jsonify({"ok": False, "valid": False,
                        "message": friendly_error(exc)}), 500
    finally:
        cur.close(); conn.close()
    coupon = rows[0] if rows else None
    result = coupon_discount(coupon, bill_amount)
    return jsonify({
        "ok": True, "valid": result["valid"],
        "code": code,
        "title": coupon.get("title") if coupon else None,
        "bill_amount": float(money(bill_amount)),
        "discount": float(result["discount"]),
        "final_amount": float(result["final_amount"]),
        "message": result["message"],
    })


# ---------------------------------------------------------------- CRM: loyalty / wallet
@bp.route("/crm/loyalty")
def loyalty():
    user, resp = _guard("crm_loyalty")
    if resp:
        return resp
    cid = user["company_id"]
    search = str(request.args.get("q") or "").strip()
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT id,code,name,COALESCE(phone,incharge_phone) AS phone,
                              COALESCE(loyalty_points,0) AS loyalty_points,
                              COALESCE(wallet_balance,0) AS wallet_balance,
                              COALESCE(outstanding,0) AS outstanding
                       FROM departments
                       WHERE company_id=%s AND is_active=TRUE
                         AND LOWER(name)<>'store'
                         AND (%s='' OR name ILIKE '%%' || %s || '%%'
                              OR COALESCE(phone,'') ILIKE '%%' || %s || '%%')
                       ORDER BY loyalty_points DESC,wallet_balance DESC,name
                       LIMIT 500""", (cid, search, search, search))
        customers = rows_to_dicts(cur)
        cur.execute("""SELECT lt.id,lt.created_at,c.name AS customer_name,
                              lt.points_change,lt.balance_after,lt.remarks
                       FROM loyalty_transactions lt
                       JOIN departments c ON c.id=lt.department_id
                       WHERE lt.company_id=%s
                       ORDER BY lt.id DESC LIMIT 50""", (cid,))
        transactions = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); customers, transactions = [], []
    finally:
        cur.close(); conn.close()
    totals = {
        "points": sum(int(c["loyalty_points"] or 0) for c in customers),
        "wallet": money(sum((money(c["wallet_balance"]) for c in customers), Decimal("0"))),
    }
    return render_template("crm_loyalty.html", user=user, customers=customers,
                           transactions=transactions, totals=totals, search=search)


@bp.route("/crm/loyalty/adjust", methods=["POST"])
def loyalty_adjust():
    user, resp = _guard("crm_loyalty")
    if resp:
        return resp
    cid = user["company_id"]
    conn = get_db(); cur = conn.cursor()
    try:
        customer_id = int(request.form.get("customer_id") or 0)
        kind = str(request.form.get("kind") or "points").lower()
        direction = str(request.form.get("direction") or "add").lower()
        if kind not in ("points", "wallet") or direction not in ("add", "redeem"):
            raise ValueError("Points/Wallet aur Add/Redeem sahi chuno.")
        amount = _positive_amount(request.form.get("amount"))
        remarks = (request.form.get("remarks") or "").strip()[:200]
        cur.execute("""SELECT id,name,COALESCE(loyalty_points,0),
                              COALESCE(wallet_balance,0)
                       FROM departments WHERE id=%s AND company_id=%s FOR UPDATE""",
                    (customer_id, cid))
        row = cur.fetchone()
        if not row:
            raise ValueError("Department (Customer) nahi mila — ye is company ka nahi hai.")
        _, name, points, wallet = row[0], row[1], int(row[2]), money(row[3])
        sign = 1 if direction == "add" else -1
        if kind == "points":
            change = int(amount) * sign
            if change == 0:
                raise ValueError("Points poori sankhya mein daalo (1, 10, 50...).")
            new_points = points + change
            if new_points < 0:
                raise ValueError(f"{name} ke paas sirf {points} points hain, itne redeem nahi honge.")
            cur.execute("""UPDATE departments SET loyalty_points=%s
                           WHERE id=%s AND company_id=%s""",
                        (new_points, customer_id, cid))
            note = (f"Points {'add' if sign > 0 else 'redeem'} {abs(change)}"
                    + (f" · {remarks}" if remarks else ""))
            flash(f"{name}: ab {new_points} points. ⭐")
        else:
            change = 0
            new_points = points
            new_wallet = money(wallet + amount * sign)
            if new_wallet < 0:
                raise ValueError(f"{name} ke wallet mein sirf ₹{wallet:.2f} hai.")
            cur.execute("""UPDATE departments SET wallet_balance=%s
                           WHERE id=%s AND company_id=%s""",
                        (new_wallet, customer_id, cid))
            note = (f"Wallet {'add' if sign > 0 else 'redeem'} ₹{amount:.2f} "
                    f"(balance ₹{new_wallet:.2f})"
                    + (f" · {remarks}" if remarks else ""))
            flash(f"{name}: wallet balance ab ₹{new_wallet:.2f}. 👛")
        cur.execute("""INSERT INTO loyalty_transactions
            (company_id,department_id,points_change,balance_after,remarks)
            VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                    (cid, customer_id, change, new_points, note[:255]))
        txn_id = cur.fetchone()[0]
        audit(cur, user, "UPDATE", "loyalty", txn_id, f"{name}: {note}")
        conn.commit()
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc))
    finally:
        cur.close(); conn.close()
    return redirect(url_for("accounts.loyalty"))


# ---------------------------------------------------------------- CRM: birthdays
@bp.route("/crm/birthdays", methods=["GET", "POST"])
@bp.route("/crm/birthdays/queue", methods=["POST"])
def birthdays():
    user, resp = _guard("crm_loyalty")
    if resp:
        return resp
    cid = user["company_id"]
    if request.method == "POST":
        conn = get_db(); cur = conn.cursor()
        try:
            customer_id = int(request.form.get("customer_id") or 0)
            occasion = str(request.form.get("occasion") or "Birthday")
            if occasion not in ("Birthday", "Anniversary"):
                occasion = "Birthday"
            cur.execute("""SELECT id,name,COALESCE(phone,incharge_phone) FROM departments
                           WHERE id=%s AND company_id=%s AND is_active=TRUE""",
                        (customer_id, cid))
            row = cur.fetchone()
            if not row:
                raise ValueError("Department (Customer) nahi mila.")
            if not (row[2] or "").strip():
                raise ValueError(f"{row[1]} ka phone number master mein nahi hai.")
            if occasion == "Birthday":
                message = (f"Namaste {row[1]} ji! 🎂 Janamdin ki bahut-bahut "
                           "shubhkamnaye. Aapke khaas din par humari taraf se "
                           "dher saari khushiyan — jald milte hain!")
            else:
                message = (f"Namaste {row[1]} ji! 💐 Anniversary ki bahut-bahut "
                           "shubhkamnaye. Aap dono hamesha khush rahein — "
                           "jald milte hain!")
            cur.execute("""INSERT INTO message_queue
                (company_id,channel,recipient,message,status)
                VALUES (%s,'WHATSAPP',%s,%s,'QUEUED') RETURNING id""",
                        (cid, row[2].strip()[:60], message))
            queue_id = cur.fetchone()[0]
            audit(cur, user, "CREATE", "message_queue", queue_id,
                  f"{occasion} wish: {row[1]}")
            conn.commit()
            flash(f"{row[1]} ke liye WhatsApp message queue mein daal diya. 💬")
        except Exception as exc:
            conn.rollback(); flash(friendly_error(exc))
        finally:
            cur.close(); conn.close()
        return redirect(url_for("accounts.birthdays"))

    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT id,name,COALESCE(phone,incharge_phone) AS phone,birthday,anniversary,
                              COALESCE(loyalty_points,0) AS loyalty_points
                       FROM departments WHERE company_id=%s AND is_active=TRUE
                         AND (birthday IS NOT NULL OR anniversary IS NOT NULL)
                       ORDER BY name""", (cid,))
        customers = rows_to_dicts(cur)
        cur.execute("""SELECT recipient,message,status,created_at
                       FROM message_queue WHERE company_id=%s
                       ORDER BY id DESC LIMIT 20""", (cid,))
        queued = rows_to_dicts(cur)
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); customers, queued = [], []
    finally:
        cur.close(); conn.close()
    occasions = upcoming_occasions(customers, days=7)
    return render_template("crm_birthdays.html", user=user, occasions=occasions,
                           today_list=[o for o in occasions if o["days_left"] == 0],
                           queued=queued, today=date.today())


# ---------------------------------------------------------------- advanced reports
# key -> (title, description, headers, sql, param_kind)
ADVANCED_REPORTS = {
    "hourly-sale": (
        "Hourly Sale (ghante-wise)", "Kis ghante mein kitni sale hoti hai — staff planning ke liye.",
        ["Hour", "Bills", "Sale (₹)", "Avg Bill (₹)"],
        """SELECT EXTRACT(HOUR FROM created_at)::int AS hour, COUNT(*),
                  COALESCE(SUM(total_amount),0),
                  ROUND(COALESCE(AVG(total_amount),0),2)
           FROM sales_bills WHERE company_id=%s AND status='FINAL'
             AND bill_type IN ('SALE','TRANSFER') AND bill_date BETWEEN %s AND %s
           GROUP BY 1 ORDER BY 1""", "range"),
    "category-sale": (
        "Category-wise Sale", "Kaunsi category kitna bechti hai.",
        ["Category", "Qty Sold", "Sale (₹)", "GST (₹)"],
        """SELECT COALESCE(ic.name, i.category, 'Bina Category'), SUM(sbi.qty),
                  COALESCE(SUM(sbi.line_total),0), COALESCE(SUM(sbi.tax_amount),0)
           FROM sales_bill_items sbi
           JOIN sales_bills b ON b.id=sbi.bill_id
           JOIN items i ON i.id=sbi.item_id
           LEFT JOIN item_categories ic ON ic.id=i.category_id
                AND ic.company_id=i.company_id
           WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER')
             AND b.bill_date BETWEEN %s AND %s
           GROUP BY 1 ORDER BY 3 DESC""", "range"),
    "top-items": (
        "Top Items (sabse zyada bikne wale)", "Sale value ke hisaab se top 50 item.",
        ["Item", "Category", "Qty Sold", "Bills", "Sale (₹)"],
        """SELECT i.name, COALESCE(i.category,'-'), SUM(sbi.qty),
                  COUNT(DISTINCT b.id), COALESCE(SUM(sbi.line_total),0)
           FROM sales_bill_items sbi
           JOIN sales_bills b ON b.id=sbi.bill_id
           JOIN items i ON i.id=sbi.item_id
           WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER')
             AND b.bill_date BETWEEN %s AND %s
           GROUP BY i.id,i.name,i.category ORDER BY 5 DESC LIMIT 50""", "range"),
    "slow-movers": (
        "Slow Movers (30 din se no sale)", "To-date se 30 din peeche tak jo item bika hi nahi — stock phasa hai.",
        ["Item", "Category", "Stock", "Last Sale", "Din Bina Sale", "Stock Value (₹)"],
        """SELECT i.name, COALESCE(i.category,'-'), COALESCE(s.qty,0),
                  MAX(b.bill_date),
                  CASE WHEN MAX(b.bill_date) IS NULL THEN NULL
                       ELSE (%s::date - MAX(b.bill_date)) END,
                  COALESCE(s.qty,0) * CASE WHEN COALESCE(i.avg_cost,0)>0
                                            THEN i.avg_cost
                                            ELSE COALESCE(i.purchase_price,0) END
           FROM items i
           LEFT JOIN stock s ON s.item_id=i.id AND s.company_id=%s
           LEFT JOIN sales_bill_items sbi ON sbi.item_id=i.id
           LEFT JOIN sales_bills b ON b.id=sbi.bill_id
                AND b.company_id=i.company_id AND b.status='FINAL'
                AND b.bill_type IN ('SALE','TRANSFER')
           WHERE i.company_id=%s AND i.is_active=TRUE
           GROUP BY i.id,i.name,i.category,s.qty,i.avg_cost,i.purchase_price
           HAVING MAX(b.bill_date) IS NULL
               OR MAX(b.bill_date) < (%s::date - INTERVAL '30 days')
           ORDER BY 6 DESC, i.name LIMIT 500""", "slow"),
    "department-consumption": (
        "Department Consumption", "Kitchen/department ko kitna maal gaya (issue/transfer).",
        ["Department", "Entries", "Qty Out", "Value (₹)"],
        """SELECT COALESCE(d.name,'Bina Department'), COUNT(*),
                  COALESCE(SUM(-sl.qty_change),0),
                  COALESCE(SUM(COALESCE(ABS(sl.amount),
                               -sl.qty_change*COALESCE(sl.rate,0))),0)
           FROM stock_ledger sl
           LEFT JOIN departments d ON d.id=sl.department_id
           WHERE sl.company_id=%s AND sl.qty_change<0
             AND sl.ref_type IN ('ISSUE','TRANSFER','SALE')
             AND sl.department_id IS NOT NULL
             AND sl.created_at::date BETWEEN %s AND %s
           GROUP BY d.name ORDER BY 4 DESC""", "range"),
    "food-cost": (
        "Food Cost %", "Overall purchase/sale % + recipe-wise cost (avg_cost se approx).",
        ["Type", "Name", "Sale / Selling Price (₹)", "Purchase / Recipe Cost (₹)", "Food Cost %", "Note"],
        """SELECT * FROM (
             SELECT 'Overall (period)'::text AS type, 'Purchase / Sale'::text AS name,
                    (SELECT COALESCE(SUM(total_amount-COALESCE(gst_amount,0)),0)
                     FROM sales_bills WHERE company_id=%s AND status='FINAL'
                       AND bill_type IN ('SALE','TRANSFER') AND bill_date BETWEEN %s AND %s)::numeric
                        AS sale_amt,
                    (SELECT COALESCE(SUM(COALESCE(invoice_amount,0)
                                         -COALESCE(gst_amount,0)),0)
                     FROM grn WHERE company_id=%s
                       AND COALESCE(invoice_date,grn_date) BETWEEN %s AND %s)::numeric
                        AS cost_amt,
                    NULL::numeric AS pct,
                    'Purchase ex-GST / Sale ex-GST'::text AS note
             UNION ALL
             SELECT 'Recipe', r.name, COALESCE(r.selling_price,0)::numeric,
                    COALESCE(SUM(ri.qty * CASE WHEN COALESCE(i.avg_cost,0)>0
                                                THEN i.avg_cost
                                                ELSE COALESCE(i.purchase_price,0) END),0)::numeric,
                    NULL::numeric, 'Recipe cost avg_cost se approx'
             FROM recipes r
             LEFT JOIN recipe_items ri ON ri.recipe_id=r.id
             LEFT JOIN items i ON i.id=ri.item_id
             WHERE r.company_id=%s AND r.is_active=TRUE
             GROUP BY r.id,r.name,r.selling_price
           ) fc
           ORDER BY CASE WHEN type LIKE 'Overall%%' THEN 0 ELSE 1 END, name""",
        "food"),
    "wastage-percent": (
        "Wastage % (item-wise)", "Purchase value ke muqable kitna wastage hua.",
        ["Item", "Wastage Qty", "Wastage Value (₹)", "Purchase Qty",
         "Purchase Value (₹)", "Wastage %"],
        """SELECT i.name, COALESCE(w.qty,0), COALESCE(w.value,0),
                  COALESCE(p.qty,0), COALESCE(p.value,0),
                  CASE WHEN COALESCE(p.value,0)>0
                       THEN ROUND(COALESCE(w.value,0)*100/p.value,2) ELSE 0 END
           FROM items i
           LEFT JOIN (SELECT sai.item_id, SUM(ABS(sai.qty_change)) AS qty,
                             SUM(ABS(sai.qty_change)*COALESCE(sai.rate,0)) AS value
                      FROM stock_adjustments sa
                      JOIN stock_adjustment_items sai ON sai.adjustment_id=sa.id
                      WHERE sa.company_id=%s AND sa.adj_type='WASTAGE'
                        AND sa.adj_date BETWEEN %s AND %s
                      GROUP BY sai.item_id) w ON w.item_id=i.id
           LEFT JOIN (SELECT gi.item_id, SUM(gi.qty) AS qty,
                             SUM(COALESCE(gi.line_total, gi.qty*gi.rate)) AS value
                      FROM grn_items gi JOIN grn g ON g.id=gi.grn_id
                      WHERE g.company_id=%s
                        AND COALESCE(g.invoice_date,g.grn_date) BETWEEN %s AND %s
                      GROUP BY gi.item_id) p ON p.item_id=i.id
           WHERE i.company_id=%s AND COALESCE(w.qty,0)>0
           ORDER BY 6 DESC, 3 DESC LIMIT 500""", "wastage"),
    "supplier-due": (
        "Supplier Due", "Kis supplier ko kitna dena bacha hai (opening + GRN - return - payment).",
        ["Supplier", "Phone", "Opening (₹)", "GRN Total (₹)", "Returns (₹)",
         "Payments (₹)", "Outstanding (₹)"],
        _SUPPLIER_DUE_SQL.replace(
            "SELECT s.id, s.name, s.phone, s.gst_no,",
            "SELECT s.name, s.phone,").replace(
            "COALESCE(g.grn_paid,0) AS grn_paid,", "")
        + " ORDER BY outstanding DESC, s.name",
        "supplier_due"),
    "customer-due": (
        "Department (Customer) Due", "Kis department (customer) se kitna lena bacha hai.",
        ["Code", "Department (Customer)", "Phone", "Credit Limit (₹)", "Outstanding (₹)",
         "Wallet (₹)", "Points"],
        """SELECT code,name,COALESCE(phone,incharge_phone),credit_limit,COALESCE(outstanding,0),
                  COALESCE(wallet_balance,0),COALESCE(loyalty_points,0)
           FROM departments WHERE company_id=%s AND is_active=TRUE
             AND COALESCE(outstanding,0)<>0
           ORDER BY outstanding DESC""", "company"),
    "staff-cost": (
        "Staff Cost (salary slips se)", "Mahine-wise salary kharcha slip ke hisaab se.",
        ["Staff", "Period", "Present Days", "Gross (₹)", "Overtime (₹)",
         "Deductions (₹)", "Net Payable (₹)", "Status", "Paid Date"],
        """SELECT COALESCE(st.name,'Staff #' || ss.staff_id),
                  ss.period_month || '/' || ss.period_year,
                  ss.present_days, ss.gross_amount, ss.overtime_amount,
                  COALESCE(ss.advance_deduction,0)+COALESCE(ss.other_deduction,0),
                  ss.net_payable, ss.status, ss.paid_date
           FROM salary_slips ss LEFT JOIN staff st ON st.id=ss.staff_id
           WHERE ss.company_id=%s
             AND make_date(ss.period_year,ss.period_month,1)
                 BETWEEN date_trunc('month',%s::date)::date AND %s
           ORDER BY ss.period_year,ss.period_month,st.name""", "range"),
    "payment-mode-summary": (
        "Payment Mode Summary", "Cash/UPI/Card/Credit — paisa kahan se aaya (split payment samet).",
        ["Mode", "Bills / Entries", "Amount (₹)", "Share %"],
        """SELECT mode, COUNT(*) AS entries, COALESCE(SUM(amount),0) AS amount,
                  CASE WHEN SUM(SUM(amount)) OVER () > 0
                       THEN ROUND(SUM(amount)*100 / SUM(SUM(amount)) OVER (),2)
                       ELSE 0 END
           FROM (
             SELECT UPPER(COALESCE(bp.tender_mode,'CASH')) AS mode, bp.amount
             FROM bill_payments bp JOIN sales_bills b ON b.id=bp.bill_id
             WHERE bp.company_id=%s AND b.company_id=%s AND b.status='FINAL'
               AND b.bill_type IN ('SALE','TRANSFER') AND b.bill_date BETWEEN %s AND %s
             UNION ALL
             SELECT UPPER(COALESCE(b.tender_mode,'CASH')), b.total_amount
             FROM sales_bills b
             WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER')
               AND b.bill_date BETWEEN %s AND %s
               AND NOT EXISTS (SELECT 1 FROM bill_payments bp WHERE bp.bill_id=b.id)
           ) modes GROUP BY mode ORDER BY amount DESC""", "payment_mode"),
    "table-sale": (
        "Table-wise Sale", "Kaunsi table kitni sale laati hai.",
        ["Table", "Bills", "Sale (₹)", "Avg Bill (₹)"],
        """SELECT COALESCE(dt.name,
                         CASE WHEN b.table_id IS NULL THEN 'No Table / Counter'
                              ELSE 'Table #' || b.table_id END),
                  COUNT(*), COALESCE(SUM(b.total_amount),0),
                  ROUND(COALESCE(AVG(b.total_amount),0),2)
           FROM sales_bills b
           LEFT JOIN dining_tables dt ON dt.id=b.table_id
                AND dt.company_id=b.company_id
           WHERE b.company_id=%s AND b.status='FINAL' AND b.bill_type IN ('SALE','TRANSFER')
             AND b.bill_date BETWEEN %s AND %s
           GROUP BY 1 ORDER BY 3 DESC""", "range"),
    "kot-status": (
        "KOT Status", "Kitchen order kis haal mein hain.",
        ["Status", "KOTs", "Items Qty", "Sabse Purana", "Sabse Naya"],
        """SELECT k.status, COUNT(DISTINCT k.id),
                  COALESCE(SUM(ki.qty),0), MIN(k.created_at)::date,
                  MAX(k.created_at)::date
           FROM kot_orders k LEFT JOIN kot_items ki ON ki.kot_id=k.id
           WHERE k.company_id=%s AND k.created_at::date BETWEEN %s AND %s
           GROUP BY k.status ORDER BY k.status""", "range"),
    "discount-report": (
        "Discount Report", "Kis bill par kitna discount/coupon gaya.",
        ["Date", "Bill", "Customer", "Gross (₹)", "Discount (₹)",
         "Coupon (₹)", "Coupon Code", "Total (₹)", "Discount %"],
        """SELECT bill_date,bill_no,COALESCE(customer_name,'Walk-in'),
                  gross_amount,discount_amount,COALESCE(coupon_discount,0),
                  coupon_code,total_amount,
                  CASE WHEN COALESCE(gross_amount,0)>0
                       THEN ROUND((COALESCE(discount_amount,0)
                                   +COALESCE(coupon_discount,0))*100/gross_amount,2)
                       ELSE 0 END
           FROM sales_bills WHERE company_id=%s AND status='FINAL'
             AND bill_type IN ('SALE','TRANSFER') AND bill_date BETWEEN %s AND %s
             AND (COALESCE(discount_amount,0)>0
                  OR COALESCE(coupon_discount,0)>0)
           ORDER BY bill_date DESC,id DESC LIMIT 500""", "range"),
}


def _advanced_params(kind, cid, date_from, date_to):
    if kind == "company":
        return (cid,)
    if kind == "slow":
        return (date_to, cid, cid, date_to)
    if kind == "food":
        return (cid, date_from, date_to, cid, date_from, date_to, cid)
    if kind == "wastage":
        return (cid, date_from, date_to, cid, date_from, date_to, cid)
    if kind == "supplier_due":
        return (cid, cid, cid, cid)
    if kind == "payment_mode":
        return (cid, cid, date_from, date_to, cid, date_from, date_to)
    return (cid, date_from, date_to)  # range


@bp.route("/reports/advanced")
def advanced_reports_home():
    user, resp = _guard("analytics_reports")
    if resp:
        return resp
    return render_template(
        "acc_reports_index.html", user=user,
        reports=[(key, title, desc)
                 for key, (title, desc, _h, _s, _k) in ADVANCED_REPORTS.items()])


@bp.route("/reports/advanced/<key>")
def advanced_report_view(key):
    if key not in ADVANCED_REPORTS:
        return "Unknown report", 404
    user, resp = _guard("analytics_reports")
    if resp:
        return resp
    title, description, headers, sql, kind = ADVANCED_REPORTS[key]
    date_from, date_to = _dates()
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(sql, _advanced_params(kind, user["company_id"], date_from, date_to))
        rows = [list(r) for r in cur.fetchall()]
    except Exception as exc:
        conn.rollback(); flash(friendly_error(exc)); rows = []
    finally:
        cur.close(); conn.close()
    if key == "food-cost":
        # % python mein: sale 0 ho to division-by-zero ka jhanjhat nahi
        for row in rows:
            sale_amt, cost_amt = money(row[2]), money(row[3])
            row[4] = money(cost_amt * 100 / sale_amt) if sale_amt > 0 else Decimal("0.00")
    if request.args.get("format") == "csv":
        return _csv_response(headers, rows,
                             f"advanced-{key}-{date_from}-to-{date_to}.csv")
    return render_template("acc_report_view.html", user=user, title=title,
                           description=description, key=key, headers=headers,
                           rows=rows, date_from=date_from, date_to=date_to)
