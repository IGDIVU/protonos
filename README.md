# PortionOS (protonos) — Restaurant Store, Indent, Billing, Multi-Company

Flask + PostgreSQL (Neon) app. Ek system, kai companies — har company ka
item list, veg list, stock, indent, GRN, billing aur reports bilkul alag
(`company_id` isolation).

## Chalana
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
# .env mein DATABASE_URL aur SECRET_KEY rakho (kabhi GitHub par mat daalo)
.venv/bin/python app.py
```
Database migration app chalne par khud lagti hai (additive only — purana
data kabhi delete nahi hota).

## Master (Super Admin) Login
Pehla master ek baar banao (password code mein kabhi mat likho):
```bash
MASTER_ADMIN_USER=boss MASTER_ADMIN_PASSWORD='strong-password' .venv/bin/python create_master.py
```
Phir browser mein `/master/login` kholo. Master dashboard se:
- Company create / edit / delete (code confirm karke) / block-unblock
- Membership plan, start/end date, user limit (expired/blocked company ka
  login band, saaf message ke saath)
- Har company ke hidden-feature switches (recipe costing, WhatsApp queue,
  QR menu, loyalty, aggregator, AI invoice scan, expiry alerts, smart
  reorder, e-invoice, multi-outlet) — default OFF
- Branding (naam, color), announcement, system settings
- Saare users aur sab companies ka audit log ek jagah

Nayi company bante hi uske departments, admin user, tender modes ready
milte hain; item/veg list uski apni khali list se shuru hoti hai.

## Company Login
`/login` — Company Code + User ID + Password (jaise AMAR).
Har company mein User ID ek jaisi ho sakti hai (admin/store/veg) —
unique sirf company ke andar hai.

## PIN Login
`/login/pin` — sirf Company (code ya naam) + 4-digit PIN.
PIN set karo: Settings → Mera PIN, ya Admin → Users, ya Master →
company page. 8 baar galat PIN par 15 minute PIN login band.

## Navigation
Top bar: Sale, Purchase, Stock, Reports | Settings, Help, About, Theme.
Store dashboard ke top par 4 bade tools; mobile par bottom nav.

## Main Modules
- **Indent / Sale / Transfer** (`/store/unified`) — ek hi screen, teeno
  type: indent punch karke baad mein issue, direct sale, department
  transfer. Stock + ledger + department record ek saath.
- Store indent, veg indent/issue, stock count, manual issue, ledger
- Purchase/GRN (naye GRN se item purchase price + avg cost auto update),
  suppliers, purchase/expiry returns, price history
- Billing/POS: bill, hold/recall, return, quotation, cash handover, day-end
- Masters: item (HSN/GST/MRP/barcode/reorder), category, GST, manufacturer,
  customer, tender, area
- Inventory: adjustment, wastage, opening, reorder, barcode labels
- **26 reports** date filter + CSV + print: current stock, date-wise stock,
  item list with price, item sale date/department-wise, item purchase
  date/supplier-wise, day book, GST, margin, audit, aur bhi
- Dark/light mode toggle har page par, keyboard shortcuts, favourites

## Tests
```bash
.venv/bin/python -m pytest tests -q
```
