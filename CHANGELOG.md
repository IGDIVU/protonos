# Changelog

## 2026-12-31 — English notes, filler notes removed (push Boss approval ke baad)
- Boss: Hinglish notes sab English mein karo, faltu notes jahan
  zaroorat nahi wahan se hatao.
- Poori app (dashboard, menu, entry screens, masters, reports,
  settings, help, public website, buttons/labels/hints/empty-state/
  error messages) ke ~1,100 Hinglish UI strings concise English
  hue. ~77 filler notes/subtitles/hints hataye ya chhote kiye —
  sirf woh short notes bache jo first-time user ko madad karein
  ya galti se bachayein.
- Naam preserve: Stock Transfer (Issue), Department (Customer),
  Bill Entry, Purchase Entry (GRN). "Mang" → "Request",
  "Namaste" → "Hello", CSS "Item hatao" → "Remove item".
- DB values/keys/status/logic untouched; comments/docstrings
  waise hi hain (UI nahi). Tests naye English strings par update.
- Asal Postgres (local pgserver) par seed + migrations + admin
  login, dashboard/transfer/GRN/masters/reports/settings/help/
  public pages sab 200, koi 500 nahi. 168 tests + 49 subtests
  pass. Screenshots: `mobile-check/english-dashboard.png`,
  `mobile-check/english-transfer.png` (390px).

## 2026-12-31 — Menu portrait fix (push Boss approval ke baad)
- Boss: menu options bas landscape mein khulte the, portrait mein
  peeche chhup jate the / dikhte hi nahi the.
- Wajah: portrait (<=640px) par menubar side-scroll
  (overflow-x:auto) tha aur dropdown usi ke andar position:fixed —
  iPhone Safari mein fixed dropdown scroll wale dabbe ke peeche
  kat/chhup jata hai. Landscape mein chaudi >640, ye rule lagta hi
  nahi tha, isliye wahan khul jata tha.
- Ab portrait mein menubar wrap hota hai (overflow visible, saare
  options dikhte hain, side-scroll nahi), dropdown button ke neeche
  absolute khulta hai aur JS use screen ke andar rakhta hai
  (dayein wale menu bhi bahar nahi jate). iOS scroll par
  height-resize se menu band hona bhi fix — sirf chaudi badle
  (portrait<->landscape) tab band hoga.
- Asal render screenshot 390x844 portrait
  (`mobile-check/menu-portrait.png`), 360px, landscape 844x390 aur
  desktop 1280px par saare menu tap karke verify, pehla link
  hit-test pass. 168 tests pass, asal Postgres par admin/store/
  kitchen/veg login + home 200, koi 500 nahi.

## 2026-12-31 — Entry grid mobile card (push Boss approval ke baad)
- Boss screenshot: Bill Entry/Transfer mobile par header CODE/ITEM/MRP/
  RATE ek line mein, fields ek ke neeche ek, aadhi screen khali.
  Root cause: `.retail-line` flex/column rule `<tr>` par lag raha tha
  aur ek jagah table ko display block kiya gaya tha.
- Ab mobile (<=640px) par har item ek card hai: item search sabse upar
  poori chaudi, phir Code/MRP/Rate/Qty/Dis%/Amount label ke saath
  do-do fields ki line, delete neeche poori chaudi ("✕ Item hatao").
  Purchase Entry, stock count, billing/POS, indent/issue, purchase
  return, ops billing/stock audit par bhi wahi card; masters form
  pehle jaisa saaf. Desktop par table waisa hi.
- Asal render screenshot 390px/360px/430px + desktop 1280px par
  verify (`mobile-check/`), 168 tests pass, asal Postgres par chaaro
  role login + entry pages + home links sweep, koi 500 nahi.

## 2026-12-31 — Menu click fix (push Boss approval ke baad)
- Dashboard menu dropdown sirf `:hover`/`:focus-within` se khulta tha —
  mobile par hover hota nahi, click handler tha hi nahi, isliye options
  par tap karne se kuch nahi hota tha. Ab `static/js/menubar.js` click/tap
  par `.open` toggle karta hai, bahar click/Escape par band, mobile par
  dropdown button ke neeche fixed position mein. Hover sirf mouse par.
- Dashboard summary cards ab clickable links hain (transfer list, GRN,
  stock, reorder, pending mang, bills, staff, accounts waghera).

## 2026-12-31 — New Website Builder run (push Boss approval ke baad)
- Boss ke "New Website Builder Prompt" se PortionOS ki public product
  website: `/welcome` (landing), `/features`, `/pricing`, `/demo`
  (lead `demo_leads` table mein save, honeypot spam check), `/faq`,
  `/blog` + 3 article, `/privacy`, `/terms`, `/sitemap.xml`, `/robots.txt`.
  Root `/` ab public home par jata hai; login ho to seedha dashboard.
- Design: gehra teal + kesariya amber, Plus Jakarta Sans + Inter,
  dark/light, mobile-first, scroll reveal, cookie note, offline banner.
  Research + resources table: `WEBSITE-RESEARCH.md`.
- App ke andar design-system polish (style.css override): wahi pehchan,
  focus-visible, 16px input, mobile table scroll, reduced motion.
- Login/data/deployment untouched, sab additive.

## 2026-12-31 — Boss live-mobile round (v9, push Boss approval ke baad)
- Tender popup page khulte hi khul jata tha (`hidden` + inline
  `display:flex` — inline jeet gaya). Ab `[hidden]` hamesha jeet-ta hai,
  popup sirf Save dabane par khulta hai. GRN ke distributor/load popup bhi.
- Mobile 360-430px: label+field saath, form grid ek column, table wrapper
  scroll, topbar/menu scroll, touch target 44px, dashboard 2/1 column.
- Code automatic: har master mein naya record code khud agla number
  1,2,3 series mein (per company, numeric max+1; purane text code safe).
  Khali bheja to server auto, duplicate par friendly error + agla code.
- Sale/Issue/Stock Transfer/Indent = ek naam **Stock Transfer (Issue)**.
  List/register/detail/dashboard sab merged; kal ki mang aaj issue ho to
  aaj ke report mein (`indents.issued_at`). Purani entries delete nahi.
- Customer + Department = ek master **Department (Customer)**. Migration
  v9 purane customers ko department mein merge karta hai (same naam wala
  judta hai, naya banta hai; phone/GST/credit/outstanding safe, bill/ledger
  references repoint, rerun par outstanding dobara nahi judta). Customer
  master ke purane link department par redirect.
- Dashboard duplicate khatam: quick-actions/top-tools/cards/bottom-nav hat
  gaye, menubar mein har option ek baar (admin/store alag menu).
- Print sirf data: `@media print` menu/buttons/form/dashboard chhupata hai;
  bill/GRN slip (company, no, date, department/supplier, items, totals) aur
  report header ke saath saaf print.
- Role sahi jagah: store ko sirf roz ka kaam (transfer, purchase, stock,
  reports, item/department/supplier). Area/Tender/Godown/Table/Staff/
  GST-HSN/Conversion/SalesMan/Counter/category jaise gehri master setting,
  staff/salary, accounts/CRM, approvals, users, company setting sirf
  admin/owner — link se bhi band (route par rok, friendly message).
  Kitchen/veg ko sirf unki mang/veg order.
- Test: 149 pytest pass; asal Postgres (purani schema se migration samet)
  43/43 pass, 86 routes x 4 role sweep mein koi 500 nahi.

## 2026-12-30 — Boss live feedback round + dashboard redesign (v8)
- Departments hi customer: Direct Sale ab **Bill Entry / Stock Transfer**
  (`/store/transfer`, purana `/store/sale` bhi chalta hai). Customer
  (department) list se select, Customer Details (Door/Flat, Street,
  Landmark, City, Category, Credit Limit, Outstanding) + Shipping Details,
  auto TRF no + date, Enter par item search, grid Code/Item/MRP/Rate/Qty/
  Dis%/Amount/SalesMan, Tot Qty/Items, Stock, Position, Pricing, Save Cash,
  Quick Add Customer, Cash Discount, View Bills, Save, Clear Screen,
  Reprint Bill, Recall, Hold Bill. Tender popup: Cash/Credit Sale/Credit
  Card/UPI/Transfer, RRN, Surcharge, Advance, Tender Amount, Change,
  Save [No Print]/Save/Cancel. Bill Edit (Date From/To, Customer, Counter,
  Prefix, Bill No) — edit par stock delta se adjust. Credit par department
  outstanding badhta hai. Purani SALE entries/reports nahi tooti.
- Item search har screen par ek jaisa tez: `/api/items/search` (naam/code/
  barcode/category/alias, stock ke saath) + shared picker. Pehle search
  sirf `<option>` chhupata tha — mobile par kaam hi nahi karta tha.
- Purchase Entry poori screenshot jaisi: header (Grn Type, Dist. Code,
  Parcel No, Tax Exclusive/Inclusive, FormulaID, Pur. Type, More Options,
  Dist Name/Address/GST/Phone/Type, GRN No/Date/Amount, Invoice
  No/Date/Amt), amount side (Gross, Rate Deductions, Scheme/Cash Discount,
  GST, Freight, Rounded Off), Created/Modified by/on, Counter, Distributor
  List popup, search-add grid (Sno/Code/Name+HSN/Qty/Free/Pur.Rate/Batch/
  Exp/MRP/Selling/Tax/Tstk), Purchase History last 10, footer (ROI%, Mar%,
  Land Cost, Cur.Val, Conversion, Cur.Stock, Tax%, Goods/Other Tax, Total
  Mar%/Lcost/Qty/FQ, Narration, Tax Details) aur saare 27 options button
  ke roop mein — koi dead button nahi. Saare items load nahi hote.
  TempSave/Load Temp/Load Old/Edit delta stock ke saath.
- Physical stock count fix: pehle sirf STORE items dikhte the aur 0 count
  ignore hota tha. Ab saare items, count bharo -> variance preview ->
  approve par stock theek (0 bhi). Stock Management se Issue to Kitchen
  hata — woh Bill Entry/Transfer screen ke side mein hai.
- Item Master: purane `/admin/items` aur `/masters/items` ab
  `/masters-pro/items` (9 tabs) par redirect; har link naya master kholta
  hai, purana 4-field form kahin se nahi khulta.
- **Dashboard redesign (Admin + Store):** upar menu bar (Customer,
  Sales/Transfer, Purchase, Inventory, Accounts, Reports, Tools, Help),
  quick actions, Favourites, Recently Viewed, aaj ke numbers, 14-din
  Transfer/Sale vs Purchase chart, category chart, low-stock/expiry
  alerts, top items, approvals, recent activity. Rang/layout
  `style.css` ke `--dash-*` variables se aasani se badalta hai.
- Migration v8 additive (transfer/GRN/department ke naye columns, item
  alias + search index). Asal Postgres par purana schema -> migration ->
  poora flow 186 checks pass; 129 unit tests + 49 subtests pass.
  **Push Boss ki haan ke baad hoga.**


## 2026-12-30 — GoFrugal-style deep tabbed masters (v7)
- Naya `/masters-pro`: 17 masters, har ek tabs ke saath. Item Master ke
  9 tabs (Gen/Sales/GST/Misc/Packing/Repackage/Re-Order/Category
  Attributes/Activation Status) feature-list ke saare fields ke saath,
  item image 100x100 upload. Distributor Details/Contact/GST (Discount %,
  Activity Status, Purchase Type + poore GST/TDS fields), Customer
  Details/Contact/GST/Credit, Department Details/Indent Settings, baaki
  Category/Customer Category/Distributor Category/Manufacturer/Area/
  Tender/Godown/Table/Staff/GST/Conversion/SalesMan/Counter.
- Aadhaar save hota hai lekin list/view mein masked (XXXX XXXX + aakhri 4).
- F-keys: F3 New, F4 Edit, F5 View, F6 Save, F7 Clear, F10 Delete,
  F12 Close, F2 dropdown focus; neeche shortcut bar.
- Migration v7 additive, fail-safe; asal Postgres par 17 masters
  create/edit/view test, 122 unit tests pass.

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
