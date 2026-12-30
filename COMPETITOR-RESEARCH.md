# Competitor Research — Restaurant / Store Inventory + Billing
*Date: 30 Dec 2026 | Research only, code nahi chhua | Chhoti multi-tenant system ke liye: indent, GRN, stock, billing, reports, multi-company SaaS*

## 15 Real Competitors — Main Features

### India-focused
1. **Petpooja** — Cloud billing/KOT, inventory, menu, 90+ reports, Swiggy/Zomato sync, unlimited users/terminals. Captain app, KDS, QR ordering, Tally, aggregator reconciliation upar wale plans mein; loyalty/WhatsApp alag. Base ₹12,000+tax published (period/outlet confirm karna padta hai).
2. **GoFrugal RetailEasy** — Retail ERP: fast/barcode/offline billing, purchase-reorder, GRN, 3-way PO-GIN-GRN reconciliation, expiry/low-stock/slow-moving alerts. GST accounting, e-invoice/e-way, BI reports, multi-store, CRM/loyalty, omnichannel.
3. **Restroworks (ex-Posist)** — Enterprise chains: recipe costing/yield, indenting, central/base kitchen, multi-outlet stock transfer, variance (actual vs theoretical). POS, KDS, mobile stock app, low-stock alerts, Tally/SAP/Xero integration.
4. **SlickPOS** — Chhote cafe/restaurant ke liye sasta cloud POS (free tier / ~₹999/mo reported), offline bhi. Table/KOT, recipe inventory, wastage, stock alerts, Swiggy/Zomato, digital receipt, multi-outlet.
5. **UrbanPiper** — POS nahi, middleware hai: Swiggy/Zomato orders existing POS mein, ek jagah menu/stock on-off sync, central reporting. Own ordering site/app (Meraki) + AI phone agent; price quote-only.
6. **LimeTray** — POS + own online ordering website/app + CRM/loyalty ek suite mein. Recipe stock deduction, low-stock, purchase orders, KDS, offline billing, multi-outlet dashboard; India price published nahi.
7. **Rista (DotPe)** — Cloud POS, offline billing, Swiggy/Zomato/ONDC ek queue, auto stock-out. Indent, PO, goods receipt, transfer, audit, recipe consumption, days-of-sale low-stock, FIFO average cost.
8. **Vyapar** — Small business GST billing app: invoice/UPI QR/WhatsApp PDF, stock + low-stock, barcode, udhar/khata, payment reminder. GSTR reports, P&L, e-invoice/e-way, POS thermal print — restaurant recipe/KOT nahi.
9. **TallyPrime** — Accounting-first: bill = stock kam + GST + ledger ek saath, batch/expiry, godown, reorder, price levels, barcode. E-invoice/e-way, GST returns reconciliation; restaurant operations (KOT/table/aggregator) iska kaam nahi.

### Global / General inventory
10. **Zoho Inventory** — Multi-warehouse, transfer orders, PO approval workflow, purchase receive (partial bhi), batch/serial, reorder points. Composite/bundle items, multi-organisation ek login mein, Books/Shopify/Amazon sync; restaurant recipe layer kamzor.
11. **MarketMan** — Back-of-house specialist: par-level smart ordering, supplier price compare, mobile receiving/counts, waste, actual-vs-theoretical. AI invoice scan se stock/cost update, recipe costing, multi-unit/commissary, POS integrations.
12. **Restaurant365** — Accounting + inventory ek platform: counts seedha general ledger/COGS mein, actual-vs-theoretical food cost, recipe cost live vendor price se. AP/invoice automation, price-change alerts, multi-location consolidated P&L, payroll/scheduling.
13. **Toast** — Restaurant POS strong (KDS, handheld, offline, online ordering); inventory xtraCHEF/IQ se: invoice OCR, recipe costing, variance, counts. Retail SKU inventory, barcode labels, cross-location transfer; ecosystem lock-in zyada.
14. **Square for Restaurants** — Free POS se shuru, simple stock/low-stock; paid mein unit cost, COGS, transfers, PO/vendor, barcode labels. Ingredient recipe deduction naya/beta-type, deep inventory ke liye MarketMan add-on.
15. **Lightspeed** — Restaurant + retail dono: ingredient/recipe stock real-time deduction, par levels, wastage, stock counts/locations, supplier PO. Multi-location menu/price control, insights/analytics, accounting sync.

**Pattern saaf hai:** Sab ke paas billing + stock hai; jeet wahan hoti hai jahan *recipe costing, variance/wastage, indent-transfer, supplier price control, aggregator sync, aur owner reports* strong hain. Chhoti system ko sab copy nahi karna — store/indent/GRN ko perfect karke wahi depth dheere-dheere add karni hai.

## Gap List — Hamari Chhoti Multi-Tenant System Ke Liye

### Must-have now (bina iske client nahi rukega)
- **Tenant isolation pakka:** har company ka data alag, role-based access (owner / store keeper / cashier / kitchen), audit log — kisne kab stock/bill badla.
- **Indent → approval → issue/transfer flow:** outlet indent, partial issue, pending/backorder dikhe, dono taraf stock update.
- **GRN proper:** PO/indent se GRN, partial receive, rate/qty mismatch flag, supplier bill attach, batch + expiry entry.
- **Stock ledger (kabhi overwrite nahi):** har movement ek entry — GRN, issue, sale, wastage, adjustment, return; negative-stock warning/block option.
- **Billing GST-ready:** CGST/SGST/IGST auto, HSN, FSSAI/GSTIN print, split payment (cash/UPI/card), bill cancel/return with reason + permission.
- **Masters saaf:** item (unit conversion: carton→pcs, kg→g), supplier, category, reorder/par level per outlet.
- **Core reports:** day-end sales, stock on hand + value, low-stock, purchase register, indent pending, wastage, supplier outstanding — Excel/PDF export.
- **Backup/export:** company apna data CSV/Excel mein nikaal sake; daily backup. Trust yahi se banta hai.

### Useful soon (2nd phase)
- Recipe/BOM: dish bikte hi ingredient auto-deduct, plate cost + margin report.
- Wastage + stock count/audit: physical count vs system variance report.
- Supplier price history + last-rate auto-fill, rate badhe to alert.
- Barcode label print + scan billing/GRN; weighing-scale friendly qty entry.
- WhatsApp par day-end summary owner ko + low-stock alert; e-bill WhatsApp par.
- Tally/Zoho export format (sales/purchase voucher), GSTR-1/3B summary sheet.
- Aggregator order import (Swiggy/Zomato CSV/payout reconciliation) — API baad mein.
- Multi-outlet central dashboard: ek login, sab outlet sales/stock compare.

### Hidden-later (code-ready, admin switch OFF — 8 ideas)
1. **Actual-vs-Theoretical variance engine** — recipe ke hisaab se hona chahiye tha vs asal use; chori/over-portion pakadne ke liye.
2. **AI invoice scan (OCR)** — supplier bill photo se GRN draft bane, human approve kare.
3. **Smart reorder suggestion** — pichle 30 din usage + par level se auto indent/PO draft.
4. **Central kitchen / production module** — raw → semi-finished batch banana, outlet ko dispatch, yield %.
5. **Expiry & FEFO alerts** — expiry paas wala stock pehle issue, near-expiry discount/wastage warning.
6. **Loyalty + customer wallet** — points, repeat customer offer, birthday WhatsApp (opt-in ke saath).
7. **QR table ordering + KDS** — customer QR se order, kitchen screen par ticket; billing se auto-link.
8. **Franchise/royalty mode** — franchise outlet alag tenant, HO ko sirf sales %/royalty report, menu-price lock.
9. **Offline billing sync** — net jaye to bill bante rahe, online aate hi sync + conflict report.
10. **E-invoice / e-way bill** — bade client ke liye IRN generation switch.

*Rule: hidden feature ka data model + switch pehle din se rakho, UI/client ko tab dikhao jab woh mange ya pay kare. OFF matlab bilkul invisible, aadha-adhoora menu nahi.*

## Sources
- Petpooja: https://restrofi.com/vs/petpooja ; https://findthatsoftware.com/tools/petpooja
- GoFrugal RetailEasy: http://www.gofrugal.com/retail/features/ ; https://www.gofrugal.com/retail/
- Restroworks: https://dev.restroworks.com/restaurant-inventory-management-software/ ; https://www.capterra.com/p/214036/Restroworks-Inventory-Management/
- SlickPOS: https://www.saasworthy.com/product/slickpos ; https://blog.petpooja.com/industry-business-guides/best-cafe-pos-system-india-top-compared/
- UrbanPiper: https://findthatsoftware.com/tools/urbanpiper
- LimeTray: https://limetray.com/restaurant-pos ; https://findthatsoftware.com/tools/limetray
- Rista: https://ristaapps.com/restaurant-inventory-management?utm_source=blog ; https://ristaapps.com/restaurant-point-of-sale-software?utm_source=blog
- Vyapar: https://play.google.com/store/apps/details?id=in.android.vyapar&hl=en_IN&gl=US
- TallyPrime: https://tallysolutions.com/inventory-management-software/billing/ ; https://tallysolutions.com/billing-software/retail/
- Zoho Inventory: https://www.zoho.com/us/inventory/help/warehouses/warehouse-operations.html ; https://www.zoho.com/us/inventory/inventory-faq
- MarketMan: https://www.marketman.com/page/food-service-management-software ; https://www.marketman.com/compare/marketman-vs-restaurant365
- Restaurant365: https://www.restaurant365.com/restaurant-food-cost-software ; https://www.restaurant365.com/blog/accounting-software-with-inventory-management-features-comparison
- Toast: https://pos.toasttab.com/products/retail-inventory-management ; https://support.toasttab.com/en/article/Toast-IQ-Inventory-Overview
- Square: https://squareup.com/ie/en/inventory-management/restaurants ; https://www.restaurantinventorymanagementsoftware.com/solutions/square
- Lightspeed: https://www.lightspeedhq.com/au/pos/restaurant/inventory/ ; https://k-series-support.lightspeedhq.com/hc/en-us/articles/4407509542043-Stock-management-Inventory

*Note: Prices/features vendor pages par badalte rehte hain — client ko quote dene se pehle us din dobara confirm karo.*
