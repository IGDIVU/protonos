# Changelog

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
