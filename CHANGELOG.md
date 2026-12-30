# Changelog

## 2026-12-30 — Admin dashboard alag banaya (indent hataya)
- Admin ko ab purana indent wala home page nahi milta. Naya
  `admin_home.html`: summary cards (aaj ki sale/purchase, stock value,
  low stock, pending indent sirf number, users/departments), Management
  group (Users, Departments, Items, Masters, Suppliers, Reports),
  Store Tools (Sale, Purchase, Stock, Billing), System
  (Settings/Help/About), mobile bottom nav.
- Indent punch/issue admin page par nahi hai — indent kitchen/department
  aur store ke pending list mein hi hai. Kitchen role ko indent page
  pehle jaisa milta hai, kisi ka access nahi toota.
- Summary ki har query alag fail-safe hai, ek fail ho to dashboard
  phir bhi khulta hai.

## 2026-12-30 — Live 500 fix (v5 migration)
- **Asal wajah**: v5 migration mein `array_agg(att.attname)` Postgres par
  `name[]` deta tha, `ARRAY['user_id']` `text[]` hai — har `get_db()` par
  "operator does not exist: name[] = text[]" fail hota tha, isliye login
  ke baad har page 500 deta tha. `attname::text` cast laga diya.
- Migrations ab process mein **ek hi baar** chalti hain aur fail hon to
  app band nahi hota — log hota hai, 30s baad dobara try hota hai.
- 500 handler asal exception Render logs mein likhta hai, user ko
  friendly page hi dikhta hai.
- Asal Postgres (purani schema, global unique user_id) par poora flow
  test: login, dashboard, sale, reports, master, nayi company same
  "admin" ID se, PIN login, 60 GET routes — koi 500 nahi.

## 2026-12-30 — Multi-company platform + unified indent/sale/transfer
- **Master Admin** (`/master/login`, `create_master.py`): companies
  create/edit/delete/block-unblock, membership plan/dates/user-limit,
  per-company hidden-feature switches, branding, announcement, system
  settings, all-users + all-company audit log.
- **Multi-company isolation pakki**: cross-company item/supplier/customer
  references billing, returns, adjustment mein validate; department-items
  delete company-scoped. Blocked/expired company ka login band.
- **Unified Indent/Sale/Transfer** (`/store/unified`): ek screen, teeno
  type; indent punch → issue, direct sale, department transfer; stock,
  ledger (department/rate/amount ke saath), audit ek saath. Purana indent
  flow waise ka waisa.
- **Reports 16 → 26**: date-wise stock, item list with price (sab fields),
  item sale date/department-wise, item sale overall, item purchase
  date/supplier-wise, department summary, supplier summary, customer
  outstanding, day book, indent/sale/transfer status.
- **GRN price auto-update**: naye GRN par item purchase price (landed),
  weighted avg cost, GST% aur last GRN date auto update.
- **10 hidden features** code-ready, master switch OFF default: recipe
  costing, WhatsApp queue, QR menu, loyalty, aggregator orders, AI invoice
  scan drafts, expiry alerts, smart reorder, e-invoice export, multi-outlet.
- **Design**: dark/light toggle, premium table/card style, print CSS.
- **Security**: session cookie HttpOnly/SameSite, debug env se (default off),
  user limit enforcement.
- Tests: 32 pass (11 naye).

## 2026-12-30 — Retail expansion (commit b703a2b)
- Masters, purchase/expiry returns, stock adjustment/wastage/opening,
  reorder, barcode, billing/POS, 16 reports CSV ke saath, audit log,
  favourites/recent, shortcuts. 21 tests pass.

## 2026-12-30 — v5: PIN login, Direct Sale, premium dashboard (Boss feedback)
- **Company-wise User ID fix**: purani global unique constraint
  (`users_user_id_key`) hatakar `(company_id, user_id)` composite unique —
  har company ka admin "admin" hi rahega. Raw DB error user ko kabhi nahi,
  saaf Hinglish message (`ui_helpers.friendly_error`).
- **PIN (passport) login** (`/login/pin`): sirf Company (code/naam) +
  4-digit PIN, bade number pad ke saath. PIN hash, company ke andar unique,
  8 galat koshish par 15 minute lock. PIN set: Settings (khud), Admin Users,
  Master company page, nayi company banate time.
- **Direct Sale** (`/store/sale`): store ka main flow, item chunte hi live
  stock, qty par bacha stock, stock se zyada par laal warning + confirm,
  item search stock ke saath. Side mein Pending Indents, ek click issue.
  Billing screen par bhi live stock + overstock confirm.
- **Premium dashboard**: top par 4 bade tools (Sale, Purchase, Reports,
  Stock Management), neeche groups (Roz ka Kaam, Masters, Indent, System),
  mobile bottom nav. Master dashboard bhi premium.
- **Navigation A-to-Z**: top bar mein Sale/Purchase/Stock/Reports +
  Settings/Help/About/Theme/Logout; naye Settings, Help, About pages.
- **Dark/Light pakka**: har page par theme script (head mein, FOUC nahi),
  choice localStorage + cookie mein yaad, saare cards/tables/inputs dono
  mode mein saaf, header text fix.
- **Responsive**: mobile 360 / tablet 768 / PC 1200 — tables scroll,
  bade tap-target, horizontal overflow band, companies table mobile-safe.
- **Poori codebase check**: saari Python files compile, JS syntax, saare
  templates render, saare routes smoke test, dead link/form fix
  (department_items), 500 par friendly error page.
- Tests: 59 pass (22 naye).

## v6 — Pro Backend (30 Dec 2026, push pending Boss approval)
- 33 competitor systems research (COMPETITOR-RESEARCH.md, 69-feature table)
- Staff + attendance + advance + salary slips/reports
- Table billing + KOT + split/merge bill + split payment + cashier shift
- Purchase orders (PO → partial GRN → payment), reorder suggestion
- Multi-godown + stock transfer, stock audit with variance approval
- Approvals (discount/PO/audit), scanner-grade Code128 barcode
- Accounts: expense/income, cash/bank book, P&L, GSTR-1/3B summary, Tally XML export
- Supplier/customer ledger + FIFO payments, CRM coupons/loyalty/wallet/birthdays
- 14 advanced reports (hourly, food cost, top/slow, staff cost...)
- Premium admin dashboard: 14-day sale vs purchase chart, category pie,
  week/month comparison, low-stock/expiry alerts, approvals, activity feed
- Har module per-company switch (master dashboard, default ON)
- Asal Postgres par poora flow test, 114 unit tests pass
