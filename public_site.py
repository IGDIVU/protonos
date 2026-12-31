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
TAGLINE = "Restaurant store, stock aur staff — ek hi system mein"

FEATURES = [
    {"icon": "🚚", "title": "Stock Transfer (Issue)",
     "text": "Store se department ko stock do — department hi customer hai. "
             "Sale, issue, transfer aur indent ek hi flow, ek hi report."},
    {"icon": "📥", "title": "Purchase / GRN Entry",
     "text": "Supplier bill search karke item-by-item add karo. Batch, expiry, "
             "free qty, scheme/cash discount, freight aur GST ke saath."},
    {"icon": "📦", "title": "Live Stock & Physical Count",
     "text": "Har item ka live stock, low-stock alert, physical count mein "
             "variance live dikhe — approve karte hi stock theek."},
    {"icon": "🧾", "title": "Billing / POS + KOT",
     "text": "Table-wise billing, KOT flow, split/merge bill, split payment, "
             "hold/recall, reprint aur purana bill edit — stock khud adjust."},
    {"icon": "👥", "title": "Staff, Attendance & Salary",
     "text": "Staff master, bulk attendance, advance, salary calculation aur "
             "printable salary slip — mahine ke aakhir ka kaam minutes mein."},
    {"icon": "🏢", "title": "Multi-Company + Master Login",
     "text": "Kai companies ek system mein, har company ka data bilkul alag. "
             "Master dashboard se company, membership aur feature switches."},
    {"icon": "🔐", "title": "PIN Login",
     "text": "Sirf company + 4-digit PIN. Staff ko lamba password yaad nahi "
             "rakhna, galat PIN par auto-lock."},
    {"icon": "📊", "title": "40+ Reports",
     "text": "Date-wise stock, department-wise issue, purchase history, "
             "food-cost %, wastage, supplier/customer due — CSV aur print."},
    {"icon": "🧮", "title": "Accounts & GST",
     "text": "Expense/income, cash book, P&L, GSTR summary aur Tally export. "
             "Supplier aur customer ledger ek jagah."},
]

PLANS = [
    {"name": "Starter", "price": "Custom quote", "note": "Ek outlet ke liye",
     "points": ["Stock transfer + purchase + reports", "Department-wise issue",
                "PIN login", "Mobile + PC dono par"]},
    {"name": "Growth", "price": "Custom quote", "note": "Billing + staff ke saath",
     "points": ["Starter ka sab kuch", "Billing/POS + KOT + tables",
                "Staff, attendance, salary", "Accounts + GST + Tally export"],
     "featured": True},
    {"name": "Multi-Company", "price": "Custom quote",
     "note": "Kai companies / outlets",
     "points": ["Growth ka sab kuch", "Har company ka alag data",
                "Master dashboard + membership control",
                "Per-company feature switches"]},
]

FAQS = [
    ("PortionOS kis ke liye hai?",
     "Restaurant, hotel, cloud kitchen aur store owners/managers ke liye — "
     "jahan store se kitchen/departments ko roz stock issue hota hai, "
     "purchase aati hai aur hisaab rakhna padta hai."),
    ("Department aur customer alag hain kya?",
     "Nahi. PortionOS mein department hi customer hai — CHINES, INDIAN, "
     "KITCHEN jaise departments ko hi stock transfer (issue) hota hai, "
     "unhi ka outstanding aur report banta hai."),
    ("Phone par chalega?",
     "Haan, mobile-first design hai. Store manager phone se transfer, "
     "purchase aur stock count kar sakta hai; PC par wahi data bade "
     "screen par dikhta hai. App install (PWA) bhi ho sakta hai."),
    ("Purana data / Excel se shuru kar sakte hain?",
     "Haan. Items aur purchase Excel/CSV se load ho sakte hain, opening "
     "stock daalkar turant kaam shuru ho sakta hai."),
    ("Kai companies ek saath chal sakti hain?",
     "Haan. Har company ka item list, stock aur users bilkul alag rehte "
     "hain. Master login se sab companies ek jagah se manage hoti hain."),
    ("Price kya hai?",
     "Outlet aur modules ke hisaab se custom quote milta hai. Demo form "
     "bharo, hum aapke kaam ke hisaab se sahi plan batayenge."),
]

ARTICLES = [
    {"slug": "store-se-kitchen-stock-issue",
     "title": "Store se kitchen ko stock issue: register se system tak",
     "date": "2026-12-31",
     "summary": "Roz ka issue register mein likhne se kya-kya chhoot jata hai, "
                "aur ek hi transfer flow se report khud kaise banti hai.",
     "body": [
         "Bahut si jagah store se kitchen ko samaan register mein likhkar "
         "diya jata hai. Problem tab aati hai jab mahine ke aakhir mein "
         "poochha jaye: kis department ko kitna gaya? Register ke panne "
         "palatne padte hain, aur sale, issue, indent alag-alag naam se "
         "likha ho to total kabhi milta hi nahi.",
         "PortionOS mein ye sab ek hi cheez hai: Stock Transfer (Issue). "
         "Department select karo, item search karke qty daalo, save karo — "
         "stock ghat gaya, department ke naam record ban gaya, aur report "
         "mein wahi entry date ke saath dikhne lagi.",
         "Iska fayda sirf report nahi hai. Low stock pehle dikhta hai, "
         "purchase ka order andaze se nahi data se banta hai, aur kis "
         "department ka kharcha zyada hai ye saaf nazar aata hai."]},
    {"slug": "physical-stock-count-variance",
     "title": "Physical stock count mein variance ka matlab",
     "date": "2026-12-31",
     "summary": "System stock aur asal stock ka farak chori hi nahi hota — "
                "count sahi tareeke se karne par asal wajah dikhti hai.",
     "body": [
         "System mein 40 kg atta dikh raha hai, godown mein 36 kg hai. "
         "Ye 4 kg ka farak wastage ho sakta hai, galat issue entry ho "
         "sakti hai, ya bina likhe diya gaya samaan. Bina count ke ye "
         "farak badhta rehta hai aur purchase ka hisaab bigad jata hai.",
         "Sahi tareeka: saare items ka count ek saath bharo, variance "
         "live dekho, bade farak wale items dobara check karo, phir "
         "approve karo. Approve karte hi stock asal ke barabar ho jata "
         "hai aur ledger mein wajah ke saath record reh jata hai.",
         "PortionOS ka physical count bilkul aise hi chalta hai — 0 count "
         "bhi ek asal jawab hai, woh ignore nahi hota."]},
    {"slug": "staff-salary-attendance",
     "title": "Attendance se salary slip tak, bina Excel jhanjhat",
     "date": "2026-12-31",
     "summary": "Present, absent, half-day, advance aur overtime — salary "
                "ka hisaab haath se karne mein galti pakki hai.",
     "body": [
         "Mahine ke aakhir mein har staff ki haziri ginna, advance kaatna, "
         "overtime jodna — ye kaam Excel mein ghanton leta hai aur ek "
         "galti par staff ka bharosa hil jata hai.",
         "Agar attendance roz system mein lage, to salary calculation "
         "khud ho jati hai: present days, half-day, leave, overtime, "
         "advance auto-cut aur net payable. Slip print karke de do, "
         "hisaab saaf.",
         "PortionOS mein staff master, bulk attendance, advance entry aur "
         "salary slip ek hi jagah hain — store ke kaam ke saath juda hua, "
         "alag software nahi."]},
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
        "404", heading="Page nahi mila",
        paragraphs=["Ye page maujood nahi hai. Home par wapas jao."])), 404


@bp.route("/privacy")
def privacy():
    return render_template("public_legal.html", **_ctx(
        "privacy", heading="Privacy Policy", paragraphs=[
            "PortionOS aapki company ka data (items, stock, bills, staff) "
            "sirf aapke account ke liye rakhta hai. Har company ka data "
            "doosri company se bilkul alag rehta hai.",
            "Demo form mein di gayi jaankari (naam, phone, business) sirf "
            "aapse sampark karne ke liye use hoti hai. Hum ye jaankari "
            "kisi teesri party ko bechte nahi hain.",
            "Password aur PIN hashed roop mein save hote hain — asal "
            "password kahin plain text mein nahi rakha jata.",
            "Apna data export ya delete karwana ho to demo/contact form se "
            "batao, hum madad karenge."]))


@bp.route("/terms")
def terms():
    return render_template("public_legal.html", **_ctx(
        "terms", heading="Terms of Use", paragraphs=[
            "PortionOS ek software service hai. Account ka sahi istemal, "
            "apne users aur unke PIN/password ki suraksha aapki zimmedari hai.",
            "Membership plan aur uski avadhi master dashboard se tay hoti "
            "hai. Plan khatm ya account block hone par login band ho sakta "
            "hai, data delete nahi hota.",
            "Software 'jaisa hai' aadhar par diya jata hai. Hum data ki "
            "suraksha aur backup ki poori koshish karte hain, phir bhi "
            "samay-samay par apna data export karke rakhna samajhdari hai.",
            "Galat istemal, doosri company ke data tak pahunchne ki koshish "
            "ya system ko nuksan pahunchane par account band kiya ja sakta hai."]))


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
            flash("Naam aur sahi mobile number daalo, phir bhejo.")
            return render_template("public_demo.html", **_ctx(
                "demo", form=request.form)), 400
        try:
            _save_lead(name[:150], phone[:30], business[:200],
                       city[:100], message[:2000])
        except Exception:
            flash("Abhi form save nahi ho paya. Thodi der baad phir try karo.")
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
