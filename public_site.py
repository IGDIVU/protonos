"""PortionOS public product website.

Boss ke "New Website Builder Prompt" (2026-12-31) ke hisaab se bani
public site: landing, features, pricing, demo/contact (lead save),
FAQ, blog, privacy, terms, sitemap, robots.

Design research + resources: WEBSITE-RESEARCH.md
App ka login/data/deployment bilkul untouched — ye sirf additive hai.
Demo lead ek nayi table `demo_leads` mein save hoti hai (CREATE IF NOT
EXISTS, purani tables ko haath nahi lagta).
"""
import re

from flask import (Blueprint, Response, flash, redirect, render_template,
                   request, session, url_for)

bp = Blueprint("public", __name__)

SITE_NAME = "PortionOS"
TAGLINE = "Restaurant store, stock and staff — in one system"

FEATURES = [
    {"icon": "🚚", "title": "Stock Transfer (Issue)",
     "text": "Issue stock from the store to a Department (Customer). "
             "Sale, issue, transfer and indent are one flow with one report."},
    {"icon": "📥", "title": "Purchase Entry (GRN)",
     "text": "Search the supplier bill and add items one by one, with batch, "
             "expiry, free quantity, scheme/cash discount, freight and GST."},
    {"icon": "📦", "title": "Live Stock & Physical Count",
     "text": "Live stock for every item, low-stock alerts, and live variance "
             "during physical counts — stock corrects on approval."},
    {"icon": "🧾", "title": "Bill Entry / POS + KOT",
     "text": "Table-wise billing, KOT flow, split/merge bills, split payments, "
             "hold/recall, reprint and editing past bills — stock adjusts automatically."},
    {"icon": "👥", "title": "Staff, Attendance & Salary",
     "text": "Staff master, bulk attendance, advances, salary calculation and "
             "printable salary slips — month-end work in minutes."},
    {"icon": "🏢", "title": "Multi-Company + Master Login",
     "text": "Multiple companies in one system, each company's data fully separate. "
             "Manage companies, membership and feature switches from the master dashboard."},
    {"icon": "🔐", "title": "PIN Login",
     "text": "Just company + 4-digit PIN. No long passwords for staff to remember, "
             "with auto-lock after wrong PIN attempts."},
    {"icon": "📊", "title": "40+ Reports",
     "text": "Date-wise stock, department-wise issue, purchase history, "
             "food-cost %, wastage and supplier/customer dues — CSV and print."},
    {"icon": "🧮", "title": "Accounts & GST",
     "text": "Expenses/income, cash book, P&L, GSTR summary and Tally export. "
             "Supplier and customer ledgers in one place."},
]

PLANS = [
    {"name": "Starter", "price": "Custom quote", "note": "For a single outlet",
     "points": ["Stock Transfer (Issue) + Purchase Entry (GRN) + reports",
                "Department (Customer)-wise issue", "PIN login",
                "Works on mobile and PC"]},
    {"name": "Growth", "price": "Custom quote", "note": "With Bill Entry + staff",
     "points": ["Everything in Starter", "Bill Entry/POS + KOT + tables",
                "Staff, attendance, salary", "Accounts + GST + Tally export"],
     "featured": True},
    {"name": "Multi-Company", "price": "Custom quote",
     "note": "Multiple companies / outlets",
     "points": ["Everything in Growth", "Separate data for each company",
                "Master dashboard + membership control",
                "Per-company feature switches"]},
]

FAQS = [
    ("Who is PortionOS for?",
     "Restaurant, hotel, cloud kitchen and store owners/managers — where "
     "stock is issued daily from the store to kitchens/departments, "
     "purchases come in, and accounts must be kept."),
    ("Are departments and customers different?",
     "No. In PortionOS the Department (Customer) is the customer — "
     "departments such as CHINES, INDIAN and KITCHEN receive Stock "
     "Transfer (Issue), and their outstanding and reports are tracked."),
    ("Does it work on a phone?",
     "Yes, the design is mobile-first. A store manager can do transfers, "
     "purchases and stock counts from a phone; the same data shows on a "
     "PC. It can also be installed as an app (PWA)."),
    ("Can we start from existing data / Excel?",
     "Yes. Items and purchases can be loaded from Excel/CSV, and work can "
     "start right away after adding opening stock."),
    ("Can multiple companies run together?",
     "Yes. Each company's item list, stock and users stay fully separate. "
     "All companies are managed from one master login."),
    ("What is the price?",
     "Pricing is a custom quote based on outlets and modules. Fill in the "
     "demo form and we will suggest the right plan for your work."),
]

ARTICLES = [
    {"slug": "store-se-kitchen-stock-issue",
     "title": "Stock issue from store to kitchen: from register to system",
     "date": "2026-12-31",
     "summary": "What gets missed when daily issues are written in a register, "
                "and how one transfer flow builds the report by itself.",
     "body": [
         "In many places, goods from the store to the kitchen are written in a "
         "register. The problem comes at month-end: how much went to which "
         "department? Pages have to be turned, and if sale, issue and indent "
         "are written under different names, the total never matches.",
         "In PortionOS all of this is one thing: Stock Transfer (Issue). "
         "Select the Department (Customer), search the item, enter the "
         "quantity and save — stock updates, the record is created in the "
         "department's name, and the entry appears in the report with its date.",
         "The benefit is not only the report. Low stock shows early, purchase "
         "orders are made from data instead of guesswork, and it is clear "
         "which department spends the most."]},
    {"slug": "physical-stock-count-variance",
     "title": "What variance in a physical stock count means",
     "date": "2026-12-31",
     "summary": "A gap between system stock and actual stock is not always "
                "theft — counting the right way shows the real reason.",
     "body": [
         "The system shows 40 kg of flour; the store has 36 kg. That 4 kg gap "
         "could be wastage, a wrong issue entry, or goods given without "
         "being recorded. Without counting, the gap keeps growing and "
         "purchase accounts go wrong.",
         "The right way: enter counts for all items together, watch the "
         "variance live, recheck items with large gaps, then approve. On "
         "approval, stock matches the actual count and the ledger keeps a "
         "record with the reason.",
         "The PortionOS physical count works exactly this way — a count of 0 "
         "is also a real answer and is not ignored."]},
    {"slug": "staff-salary-attendance",
     "title": "From attendance to salary slip, without Excel hassle",
     "date": "2026-12-31",
     "summary": "Present, absent, half-day, advances and overtime — doing "
                "salary calculations by hand is bound to cause mistakes.",
     "body": [
         "At month-end, counting every staff member's attendance, deducting "
         "advances and adding overtime takes hours in Excel — and one "
         "mistake shakes staff trust.",
         "If attendance is marked in the system daily, salary calculation "
         "happens by itself: present days, half-days, leave, overtime, "
         "advance deduction and net payable. Print the slip and hand it "
         "over — accounts clear.",
         "In PortionOS, the staff master, bulk attendance, advance entry and "
         "salary slip are in one place — connected with store work, not "
         "separate software."]},
]


def _ctx(page, **kw):
    return {"site_name": SITE_NAME, "tagline": TAGLINE, "page": page,
            "logged_in": "user_pk" in session or "master_pk" in session, **kw}


@bp.route("/welcome")
def home():
    return render_template("public_home.html", **_ctx(
        "home", features=FEATURES[:6], faqs=FAQS[:4]))


@bp.route("/features")
def features():
    return render_template("public_features.html",
                           **_ctx("features", features=FEATURES))


@bp.route("/pricing")
def pricing():
    return render_template("public_pricing.html", **_ctx("pricing", plans=PLANS))


@bp.route("/faq")
def faq():
    return render_template("public_faq.html", **_ctx("faq", faqs=FAQS))


@bp.route("/blog")
def blog():
    return render_template("public_blog.html", **_ctx("blog", articles=ARTICLES))


@bp.route("/blog/<slug>")
def article(slug):
    for art in ARTICLES:
        if art["slug"] == slug:
            return render_template("public_article.html",
                                   **_ctx("blog", article=art))
    return render_template("public_legal.html", **_ctx(
        "404", heading="Page not found",
        paragraphs=["This page does not exist. Please return to Home."])), 404


@bp.route("/privacy")
def privacy():
    return render_template("public_legal.html", **_ctx(
        "privacy", heading="Privacy Policy", paragraphs=[
            "PortionOS keeps your company's data (items, stock, bills, staff) "
            "only for your account. Each company's data stays fully "
            "separate from other companies.",
            "Details given in the demo form (name, phone, business) are used "
            "only to contact you. We do not sell this information to any "
            "third party.",
            "Passwords and PINs are stored hashed — the actual password is "
            "never kept in plain text.",
            "To export or delete your data, contact us through the demo/contact "
            "form and we will help."]))


@bp.route("/terms")
def terms():
    return render_template("public_legal.html", **_ctx(
        "terms", heading="Terms of Use", paragraphs=[
            "PortionOS is a software service. Proper use of the account and the "
            "security of your users and their PINs/passwords are your "
            "responsibility.",
            "The membership plan and its period are set from the master "
            "dashboard. If the plan ends or the account is blocked, login "
            "may stop; data is not deleted.",
            "The software is provided on an 'as is' basis. We make every effort "
            "to protect and back up data, but exporting your data from time "
            "to time is still advisable.",
            "Misuse, attempts to access another company's data, or harming the "
            "system may lead to the account being closed."]))


def _save_lead(name, phone, business, city, message):
    from db import get_db
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS demo_leads (
            id SERIAL PRIMARY KEY,
            name VARCHAR(150) NOT NULL,
            phone VARCHAR(30) NOT NULL,
            business VARCHAR(200),
            city VARCHAR(100),
            message TEXT,
            status VARCHAR(20) DEFAULT 'NEW',
            created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute(
            "INSERT INTO demo_leads (name, phone, business, city, message) "
            "VALUES (%s,%s,%s,%s,%s)",
            (name, phone, business or None, city or None, message or None))
        conn.commit()
        cur.close()
    finally:
        conn.close()


@bp.route("/demo", methods=["GET", "POST"])
def demo():
    if request.method == "POST":
        # Honeypot: bot bharega, insaan nahi (field chhupa hai)
        if request.form.get("website"):
            return redirect(url_for("public.demo", sent=1))
        name = request.form.get("name", "").strip()
        phone = re.sub(r"[^0-9+]", "", request.form.get("phone", ""))
        business = request.form.get("business", "").strip()
        city = request.form.get("city", "").strip()
        message = request.form.get("message", "").strip()
        if len(name) < 2 or len(phone) < 10:
            flash("Enter your name and a valid mobile number, then send.")
            return render_template("public_demo.html", **_ctx(
                "demo", form=request.form)), 400
        try:
            _save_lead(name[:150], phone[:30], business[:200],
                       city[:100], message[:2000])
        except Exception:
            flash("The form could not be saved. Please try again shortly.")
            return render_template("public_demo.html", **_ctx(
                "demo", form=request.form)), 503
        return redirect(url_for("public.demo", sent=1))
    return render_template("public_demo.html", **_ctx(
        "demo", sent=request.args.get("sent") == "1", form={}))


@bp.route("/robots.txt")
def robots():
    body = ("User-agent: *\nAllow: /\nDisallow: /login\nDisallow: /master/\n"
            "Disallow: /store/\nDisallow: /admin/\n"
            f"Sitemap: {request.url_root.rstrip('/')}/sitemap.xml\n")
    return Response(body, mimetype="text/plain")


@bp.route("/sitemap.xml")
def sitemap():
    base = request.url_root.rstrip("/")
    paths = ["/welcome", "/features", "/pricing", "/demo", "/faq", "/blog",
             "/privacy", "/terms"] + [f"/blog/{a['slug']}" for a in ARTICLES]
    urls = "".join(f"<url><loc>{base}{p}</loc></url>" for p in paths)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           f"{urls}</urlset>")
    return Response(xml, mimetype="application/xml")
