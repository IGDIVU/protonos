# Competitor Research — PortionOS (Restaurant Store / Sale Software)
*Date: 30 Dec 2026 | Research only, code nahi chhua | Live web search se 33 real systems study kiye*
*PortionOS context: multi-company (tenant) system — indent, GRN/purchase, stock ledger, veg/store issue, billing/POS, masters, 26 reports, master admin + hidden-feature switches. Ab add ho rahe hain: staff/salary, KOT/table billing, recipe costing, stock audit, PO flow, supplier ledger, GST/Tally export, loyalty, dashboard charts/alerts.*

## Sachchai wala note (pehle ye padho)
- Har feature ke peeche source URL diya hai. Jo sirf vendor apni site par claim karta hai, wo **"vendor claim / reported"** hai — haath se test nahi kiya.
- Jo verify nahi hua use **reported/unverified** likha hai. **iPOS247** ka official feature page live search mein nahi mila (sirf ek accounting firm ki page par naam mila ki wo iske CSV export ko Tally/Zoho mein reconcile karte hain) — isliye uske features invent nahi kiye. Dhyaan do: **iPOS (GCC, rms.ipossoft.io)** aur **epos247 (UK)** alag products hain, iPOS247 se confuse mat hona.
- Prices sirf wahan likhe hain jahan source mila, date/condition ke saath. Client ko quote dene se pehle us din dobara confirm karna — vendor pages badalte rehte hain.
- "Best feature" ka matlab hai: PortionOS ke liye uthane layak khaas baat, ye nahi ki poora system copy karna hai.

---

# PART A — India Restaurant POS / Operations (10 systems)

## 1. Petpooja
**Ek line:** India ka sabse bada cloud restaurant POS — billing/KOT + inventory + Swiggy/Zomato sync ek vendor se.
- **Billing/KOT/Table:** GST bill, split/merge/move table, category-wise KOT, captain app (phone se table order), KDS, QR ordering, token display, offline desktop billing (plan par depend). Captain/KDS/QR Base plan mein nahi, Operations Manager plans mein hain (reported).
- **Inventory/Recipe:** Recipe + multi-stage recipe, stock, wastage tracking, purchase manager, central kitchen module, food-costing reports, aggregator par stock auto-sync.
- **Staff/Salary:** Alag Payroll product — biometric attendance, salary calculation, PF/ESI/PT compliance (reported, third-party profile se). Tasks product bhi alag hai.
- **Accounts/GST:** Tally + SAP integration, e-invoice (top tier mein credit pack), aggregator payout reconciliation, card machine payment matching (Pay+/Finance) — ye sab upar wale plans mein.
- **CRM/Loyalty:** Marketing Manager add-on — CRM, loyalty, feedback, reputation, WhatsApp credits.
- **Reports/Dashboard:** 90+ reports (Base plan claim), unlimited users/terminals claim.
- **Price (source ke saath):** Base ₹12,000 + tax, Operations Manager ₹20,000 / ₹30,000 + tax (ek competitor comparison page ke hisaab se; per-outlet/per-year pricing page par saaf nahi — reported/unverified period). Ek aur listing ₹10,000 first year per outlet kehti hai — dono mein farq hai, quote se confirm karo.
- **PortionOS ke liye seekh:** Module ko plan/switch mein baantna (hamare hidden switches jaisa hi model), aggregator reconciliation, category-wise KOT routing.
- Source: https://findthatsoftware.com/tools/petpooja | https://dinesure.in/compare/petpooja | https://beta.techjockey.com/detail/petpooja-pos

## 2. iPOS247 — reported/unverified
**Ek line:** Naam ek Kerala hospitality-accounting firm ki page par restaurant POS ke roop mein mila hai; official website/feature list live search mein verify nahi hui.
- **Jo verify hua:** Us firm ke hisaab se iPOS247, Petpooja, Posist jaise POS ke daily Excel/CSV sales aur settlement exports ko TallyPrime/Zoho Books mein reconcile kiya jata hai; Swiggy/Zomato payout aur TCS matching usi process ka hissa hai.
- **Jo verify NAHI hua:** Billing, KOT, inventory, staff/salary, price — kuch bhi official source se confirm nahi. Isliye yahan koi feature claim nahi likha.
- **PortionOS ke liye seekh:** Sirf ek — chhote POS bhi tabhi accountant ko pasand aate hain jab daily sales/settlement export saaf CSV/Excel mein mile. Tally/Zoho export hamari list mein upar rakho.
- Source: https://aadiassociates.com/hotel-restaurant-accounting.html

## 3. GoFrugal RetailEasy
**Ek line:** Retail ERP/POS — fast barcode billing, purchase-reorder, inventory, GST accounting, CRM/loyalty, multi-store.
- **Billing:** Fast/offline billing, barcode, mobile billing app (GoBill), multiple price for same item, tax on MRP/selling rate options, weighing scale integration (store software page).
- **Inventory/Purchase:** **3-way auto-reconciliation (PO vs GIN vs GRN)** + price approvals, AI-driven auto reorder (vendor claim), expiry/damage/slow-moving alerts, batch + multi-location stock, warehouse indent flow (outlet indent → warehouse dispatch → outlet receipt), outlet-wise min/max/reorder level, pro-rata stock allocation, non-moving report.
- **Staff/Salary:** Is search mein RetailEasy ke andar payroll verify nahi hua — reported/unverified. Role-based access, audit trail, mobile alerts hain.
- **Accounts/GST:** GST accounting, one-click GST filing claim, e-invoice/e-way, bill-ledger auto reconcile, receivables/payables.
- **CRM/Loyalty:** Built-in CRM, customer segmentation, 70+ offer families (BOGO, Buy X Get Y, combo, bill-wise), loyalty points, gift vouchers/coupons.
- **Reports/Dashboard:** 150+ graphical BI reports claim, WhatsNow mobile app par reports, auto mail scheduler se daily performance stakeholders ko.
- **PortionOS ke liye seekh:** PO-GIN-GRN 3-way match, discrepancy approval HO se, offer engine ka structure, report mail scheduler. Boss ke 60 screenshots wali feature list isi system ki thi — ye hamara sabse direct retail benchmark hai.
- Source: http://www.gofrugal.com/retail/features/ | https://www.gofrugal.com/retail-chain-features.html | https://cdn.gofrugal.com/cloud/retail-pos.html

## 4. Restroworks (purana naam Posist)
**Ek line:** Enterprise chain platform — POS + inventory + central/base kitchen + franchise control, bade chains ke liye.
- **Billing/KOT:** POS, KDS, kiosk, QR ordering, marketplace (Swiggy/Zomato) integration.
- **Inventory/Recipe:** Recipe costing gram-level yield ke saath, indenting, central kitchen production + multi-outlet dispatch, stock transfer, **actual vs theoretical variance**, wastage, low-stock + near-expiry alerts, ML forecasting se auto indent/PO (vendor claim), mobile stock app.
- **Staff/Salary:** Is search mein payroll module verify nahi hua — reported/unverified. **Anti-theft module** khaas hai: void bill, discount, reprint, refund ko high/medium/low theft-risk mein baant kar real-time alert + bill-level detail (reported).
- **Accounts:** Tally/SAP/Xero/QuickBooks/Dynamics integration.
- **CRM:** Customer engagement module (detail reported).
- **Reports/Dashboard:** 200+ stock reports (reviewers ke hisaab se), Cockpit app — revenue, orders, rejections, aggregator performance, same-store comparison phone par. Estate menu/price control — HO se menu/price/promotion sab outlets par push, franchise reporting.
- **Price:** Quote-only / on request (source ke hisaab se); ek listing "INR 200 se shuru" kehti hai jo bharosemand nahi — reported/unverified, mat quote karo.
- **PortionOS ke liye seekh:** Anti-theft alert rules, variance report, HO menu-price lock, Cockpit-style owner mobile dashboard.
- Source: https://restauranttools.ai/tools/posist | https://webrun.ai/automate/apps/restroworks | https://www.softwr.com/software/restroworks

## 5. LimeTray
**Ek line:** POS + apni online ordering website/app + CRM/loyalty ek suite mein; marketing iski taakat hai.
- **Billing/KOT:** Cloud POS, KOT printing, KDS with course manager + meal pacing, offline billing, cash management, franchise access control.
- **Inventory:** Recipe-based stock deduction, low-stock alerts, purchase orders, vendor management.
- **Staff/Salary:** Verify nahi hua — reported/unverified.
- **Accounts:** Built-in accounting claim (Capterra listing); Merge se aggregator payout reconciliation.
- **CRM/Loyalty:** Sabse strong hissa — SMS/email/push CRM, loyalty tiers, omnichannel loyalty (phone/online/aggregator customer auto-enrol), points redemption min/max limit, feedback chatbot + negative feedback instant alert, inactivity par automated campaign, IVR, table reservation + staff reminder.
- **Reports/Dashboard:** Central dashboard, day-end + emailed reports, Pulse mobile analytics app.
- **Price:** India price published nahi, demo + quote. Kuch pages purani copy (Uber Eats/foodpanda naam) dikhati hain — current module demo mein confirm karo (reported).
- **PortionOS ke liye seekh:** Loyalty tiers + redemption limits, negative-feedback alert, scheduled/emailed day-end report, auto-enrol customer phone number se.
- Source: https://findthatsoftware.com/tools/limetray | https://fandbos.com/fandbos-vs-limetray | https://limetray.com/restaurant-software/qsr-software

## 6. UrbanPiper
**Ek line:** POS nahi, middleware hai — Swiggy/Zomato orders maujooda POS mein, ek jagah menu/stock on-off sync.
- **Billing/KOT:** Hub aggregator order ko POS mein itemised ticket ki tarah bhejta hai; Prime naam ka apna POS bhi reported hai (billing/KOT/inventory/table).
- **Inventory:** Real-time stock/availability sync — item khatm to sab channels par ek saath off, outlet bhi ek click mein offline; menu version control, item/modifier mapping, tax-price sync.
- **Staff/Salary:** Nahi hai (scope ke bahar).
- **Accounts:** Payout/commission reconciliation connector level par reported; khud accounting nahi.
- **CRM:** Direct ordering storefront/app (Meraki reported), AI phone agent (Orderline) reservations/orders ke liye (vendor claim).
- **Reports/Dashboard:** Centralised reporting, multi-brand/multi-outlet analytics (Atlas reported), channel-wise cancellation/performance.
- **Price:** Quote-only, list price published nahi.
- **PortionOS ke liye seekh:** "Ek click stock-out sab jagah", menu ek jagah se push, channel-wise report. Aggregator API baad mein; pehle CSV import + payout reconciliation.
- Source: https://findthatsoftware.com/tools/urbanpiper | https://www.softwr.com/compare/urbanpiper-vs-verbit

## 7. SlickPOS
**Ek line:** Chhote cafe/restaurant/food-truck ke liye sasta cloud POS, offline bhi chalta hai.
- **Billing/KOT/Table:** Table management, KOT generation, KDS + waiter app, split/separate checks, bookings, digital (SMS) receipt + usi par customer feedback.
- **Inventory/Recipe:** Recipe management, realtime inventory, reorder-level alerts, wastage tracking, multiple inventories/outlets, petty expense tracking.
- **Staff/Salary:** Cashier shift cash balance tracking + discrepancy summary (listing ke hisaab se); proper payroll verify nahi — reported/unverified.
- **Accounts:** Basic reports; deep GST/accounts iska focus nahi (reported).
- **CRM:** Customer info/purchase history, feedback tracking, item/bulk discount promotions.
- **Reports:** Analytics + owner app, sales history.
- **Price (source):** ₹999/month reported (Techjockey-type listing), free tier/startup limit aur $19/month listing bhi mili — currency/plan farq hai, reported, confirm karo.
- **PortionOS ke liye seekh:** Digital receipt par feedback, petty expense, sasta simple UI — chhota client pehle yehi dekhta hai.
- Source: https://www.saasworthy.com/product/slickpos | https://www.capterra.com/p/168682/SlickPOS/

## 8. OrderNest
**Ek line:** Naya Indian platform jo claim karta hai — POS + inventory + payroll + proper double-entry books ek hi ledger mein (vendor claim, launch-stage reported).
- **Billing/KOT/Table:** KOT routing zone/category/station-wise, table split/merge/move/swap, split bill by item, partial + multi-mode settlement, captain mode same app mein role-gated (alag licence nahi), offline billing queue-sync, NC (complimentary) with reason, tips, customer khata, shift + auto day-close.
- **Inventory/Recipe:** Recipe + sub-recipe, weighted-average cost par auto deduction, stock-take, wastage reason codes (spoilage/breakage/expired/over-portion), theoretical vs actual, central kitchen indent/transfer with approval, PO-GRN-supplier bill, **purchase price variance alag head mein**, supplier bill WhatsApp photo se read + PO match (vendor claim).
- **Staff/Salary:** Face-recognition attendance kiosk + self check-in, shifts, overtime, payroll runs (vendor claim).
- **Accounts/GST:** Double-entry journal har transaction par, trial balance/P&L/balance sheet, GST, Tally XML voucher + Zoho API sync duplicate-proof retry ke saath (vendor claim).
- **CRM:** CRM, WhatsApp/SMS/email inbox, campaigns; aggregator commission cost line ki tarah post.
- **Reports/Dashboard:** Owner app, live food cost per outlet per shift (claim), WhatsApp daily briefing/AI agents (kuch "coming 2027" likha hai — future claim, abhi ka feature mat samjho).
- **Price (vendor site):** ₹15,000/outlet/year platform, agents ₹3,500/outlet/month extra; site khud kehti hai figures "indicative until launch", GST extra.
- **PortionOS ke liye seekh:** Ye hamara sabse kareebi soch-wala competitor hai — ek ledger, NC-with-reason, wastage reason codes, price variance head, captain mode same app mein. Lekin iske claims launch-stage hain; hamara fayda: jo hai wo chalta hai, tested hai.
- Source: https://ordernest.com/platform | https://ordernest.com/pricing | https://ordernest.com/compare/petpooja

## 9. Rista (DotPe)
**Ek line:** Cloud POS + inventory jisme PO/GRN/indent/audit/recipe sab documented hai; DotPe ke CRM/WhatsApp stack se juda.
- **Billing/KOT:** Offline billing auto-sync, KOT + KDS (recipe display ke saath reported), Swiggy/Zomato/ONDC ek queue, one-click stock-out, QR table ordering, direct ordering site.
- **Inventory/Recipe:** Recipe consumption branch/channel-wise recipe ke saath, semi-finished + finished item, **purchase order + returns, goods receipt, indent, transfer, audit**, supplier contracts, **FIFO average unit cost**, lot + expiry tracking, **low-stock alert days-of-sale ke hisaab se** (kitne din chalega), automated replenishment claim.
- **Staff/Salary:** Permissions control engine + approvals documented; payroll verify nahi — reported/unverified.
- **Accounts:** GST/accounts detail public pages par saaf nahi (reported).
- **CRM/Loyalty:** CRM + loyalty, WhatsApp marketing (DotPe product), digital receipts.
- **Reports:** Dashboards, custom reports (column select/rename/rearrange); inventory reports ek page par "coming soon" reported tha — confirm karo.
- **Price:** Published nahi, quote/demo only.
- **PortionOS ke liye seekh:** Days-of-sale low-stock alert (sirf qty nahi), supplier contract rate, audit workflow, custom report columns.
- Source: https://fandbos.com/fandbos-vs-rista | https://findthatsoftware.com/tools/rista

## 10. GoFrugal ServeEasy (Restaurant)
**Ek line:** GoFrugal ka restaurant RMS — KOT/table/inventory/production/CRM, Windows + cloud (ServQuick/ServeEasy OnCloud) versions.
- **Billing/KOT/Table:** KOT automation, create/split/merge/edit KOT, table occupancy + KOT status + table cleanliness status, split/shared/individual bill, ServJoy order-taking app, KDS/CDS, QR menu, offline billing.
- **Inventory/Recipe:** UOM conversion manager, stock ledger, stock transfer, batch tracking, wastage, **daily stock audit of ingredients**, stock discrepancy resolution, BOM se auto inventory update, production plan, food-cost calculator, quality control.
- **Staff/Salary:** Staff management — user-based performance reports, shift timing allocation (vendor page); payroll verify nahi — reported/unverified.
- **Accounts:** Accounts & analytics module listed; aggregator auto item toggling threshold par.
- **CRM/Loyalty:** CRM + loyalty integration, customised campaigns, feedback app.
- **Reports/Dashboard:** 140+ real-time reports claim, WhatsNow mobile app ek screen par sales/purchase/inventory, insightful dashboard.
- **PortionOS ke liye seekh:** Daily ingredient stock audit screen, table cleanliness status, UOM manager ko first-class banana, discrepancy resolution flow.
- Source: https://www.gofrugal.com/restaurant/features/ | https://www.gofrugal.com/blog/essential-restaurant-management-tools/ | https://www.gofrugal.com/cloud/restaurant-point-of-sale.html


---

# PART B — Global Restaurant POS / Back-Office (9 systems)

## 11. Toast (US)
**Ek line:** Restaurant-only platform — POS/KDS/handheld/offline + payroll/scheduling + xtraCHEF inventory, sab ek login, lekin hardware/contract lock-in zyada.
- **Billing/KOT/Table:** Table management, coursing, nested modifiers, handheld ordering, KDS sab channels se, online ordering, offline mode mein order/ticket/card chalta hai.
- **Inventory/Recipe:** xtraCHEF add-on — invoice OCR scan se item/ingredient library auto, recipe costing, inventory, food-cost analytics, accounting sync. Recipe/inventory Pro tier mein (reported).
- **Staff/Salary:** Native Toast Payroll (add-on) — timekeeping, tax filing, digital onboarding, tip distribution; Sling by Toast scheduling included claim. POS + Payroll bundle $69/month + $9/employee/month reported (new restaurant offer, US).
- **Accounts:** Accounting sync xtraCHEF se; khud full ledger nahi.
- **CRM/Loyalty:** Guest CRM, email/SMS marketing, loyalty + gift cards (Marketing suite).
- **Reports/Dashboard:** Toast IQ AI assistant — sales forecast, menu/labor insight, chat mein action (vendor claim); advanced + multi-location reporting upar ke tier mein.
- **Price (source):** Entry $69/month, $0 starter kit offer reported (US, conditions ke saath).
- **PortionOS ke liye seekh:** Tip distribution ko salary se jodna, scheduling ko sales forecast se jodna, invoice scan ko draft-approve flow banana.
- Source: https://pos.toasttab.com/compare/toast-vs-clover | https://ferculon.com/blog/toast-pos-pricing

## 12. Square for Restaurants
**Ek line:** Free POS se shuru hone wala simple system; payments + team + loyalty strong, deep recipe inventory kamzor.
- **Billing/KOT/Table:** Table management, open bills, coursing/seat management (upar plan), KDS (Plus), auto-86ing (item khatm to menu se auto off) + item counts, split/reopen checks, bar tab preauth.
- **Inventory:** Basic stock, low-stock alerts, counting tools, vendor + purchase order (Plus), COGS report; ingredient recipe deduction limited — deep inventory ke liye MarketMan add-on (Square Restaurant Inventory by MarketMan $99–129/location/month reported).
- **Staff/Salary:** Team Management — POS par clock in/out, hours/overtime/breaks, sales by team member, refund/discount permission; payroll integrated option, timecards + shift scheduling + tip splitting (Plus reported).
- **Accounts:** Invoices, estimates, auto reminders; full accounting nahi.
- **CRM/Loyalty:** Customer profiles/visits/feedback, loyalty program, gift cards, targeted messages lapsed customers ko.
- **Reports/Dashboard:** Real-time sales, daypart/covers/employee/comps/voids reports, close-of-day, shift reports, live sales.
- **Price (source):** Free plan; Plus $49/month reported (NerdWallet review).
- **PortionOS ke liye seekh:** Auto-86, comps/voids report, clock-in POS par hi, lapsed-customer message list.
- Source: https://squareup.com/ca/en/point-of-sale/restaurants/full-service | https://www.nerdwallet.com/business/software/reviews/square-for-restaurants

## 13. Lightspeed Restaurant
**Ek line:** Premium restaurant + retail POS — ingredient-level inventory aur analytics iski pehchan hai.
- **Billing/KOT/Table:** Visual floor plan drag-drop, table status, split by seat/item, table turn time, QR ordering, time-based menus (lunch/dinner auto), quick 86-ing, modifier groups.
- **Inventory/Recipe:** Ingredient-level real-time deduction, recipe building + suggested menu pricing, **par levels**, stock counts with variance, **stock locations** (bar/cellar/fridge), wastage dashboard reason + value ke saath, packaging formats (carton→crate), purchase price history, recurring supplier orders auto par tak, gross profit % per item.
- **Staff/Salary:** Labor reports actual vs scheduled, overtime alerts; payroll integration se (7shifts/Homebase reported).
- **Accounts:** QuickBooks/Xero sync reported.
- **CRM/Loyalty:** Customer reports visit frequency/average spend/favourite; loyalty integration se.
- **Reports/Dashboard:** Insights analytics — guest/staff/menu, benchmark, AI plain-English sawaal (vendor claim), theoretical vs actual variance alerts, server performance insight.
- **Price:** Ek review $139–319/month kehta hai, doosra kehta hai quote-only/transparent nahi — reported/unverified, confirm karo.
- **PortionOS ke liye seekh:** Stock locations, wastage value dashboard, packaging format/UOM, suggested price from recipe cost, table turn time.
- Source: https://k-series-support.lightspeedhq.com/hc/en-us/articles/4407509542043-Stock-management-Inventory | https://product-info.lightspeedhq.com/lightspeed-inventory-k-series-noam/

## 14. TouchBistro
**Ek line:** iPad-based restaurant POS — tableside ordering, floor plan, coursing; baaki sab quote-only add-on.
- **Billing/KOT/Table:** Tableside ordering, one-touch split/seat join, bar tabs, kitchen coursing, KDS add-on (color-coded ticket, timer alert, station routing, bump-to-complete), reservations/waitlist + SMS, offline mode.
- **Inventory/Recipe:** Inventory add-on — ingredient-level food cost, level alerts, vendor management, POS se har 15 minute data pull claim; recipe management.
- **Staff/Salary:** Staff profiles, permissions, scheduling, clock in/out, tip pooling, overtime alerts, labor cost tracking, per-staff performance, payroll export. Labor Management add-on sales/shift data se forecast.
- **Accounts:** Profit Management back-office layer (add-on, detail reported).
- **CRM/Loyalty:** Customer accounts, purchase history, birthday/anniversary alerts, loyalty + gift cards + marketing add-on.
- **Reports/Dashboard:** Cloud reporting/analytics, table value + time seated floor plan par.
- **Price (source):** Core POS $69/month se reported; KDS/inventory/loyalty/reservations quote-only add-on.
- **PortionOS ke liye seekh:** Table par value + seated-time dikhana, KDS timer color, birthday alert list, tip pooling rule.
- Source: https://www.touchbistro.com/forbesadvisor/ | https://restaurantsoftwarehub.com/vendors/touchbistro/

## 15. MarketMan
**Ek line:** Back-of-house specialist (POS nahi) — par-level ordering, supplier price compare, recipe costing, actual-vs-theoretical.
- **Billing/KOT:** Nahi — POS se integrate hota hai (Toast/Square/Lightspeed etc. 50+ reported).
- **Inventory/Recipe:** **Par-level smart ordering** (suggested PO review karke bhejo), **Order by Recipe**, mobile receiving (discrepancy flag), mobile counts, waste tracking, **actual vs theoretical (AVT)**, real-time recipe costing sub-recipe/modifier ke saath, target food-cost %, digital cookbook allergen ke saath, transfers dono taraf auto, commissary/HQ approved suppliers + approvals.
- **Staff/Salary:** Ordering controls — budgets, price limits, user permissions; payroll nahi.
- **Accounts:** Invoice photo scan (handwritten bhi claim) se stock/cost update, AP, PO matching, credit + price-change tracking, QuickBooks/Xero/Sage sync.
- **CRM:** Nahi.
- **Reports/Dashboard:** COGS, menu profitability, supplier price trend, variance — filter supplier/time/category.
- **Price (source):** Starter $249/location/month reported (vendor comparison page, Nov 2026 reviewed); Square version $99–129 reported alag hai.
- **PortionOS ke liye seekh:** Suggested PO (auto bhej nahi, review), price limit per item, receiving discrepancy flag, target food-cost % per dish.
- Source: https://www.marketman.com/compare/marketman-vs-marginedge | https://procurewave.com/software/marketman | https://squareup.com/us/en/inventory-management/restaurants

## 16. MarginEdge
**Ek line:** Invoice-processing + daily P&L specialist — bill photo bhejo, books/food-cost khud banta hai (service + software model reported).
- **Billing/KOT:** Nahi — POS se nightly sales + labor data import.
- **Inventory/Recipe:** Auto-updating count sheets (naya item khud jud jata hai), sheet-to-shelf drag-drop order, multiple count-by units, waste tracking, theoretical vs actual (PMIX se), recipe auto-updating price + food-cost %, prep recipe yield + batch scale, kitchen recipe display photo/video/allergen ke saath, price alerts unexpected cost par email.
- **Staff/Salary:** Labor summaries POS data se; payroll khud nahi (reported).
- **Accounts:** Unlimited invoice processing flat rate claim, line item chart-of-accounts coding, vendor SKU ko ek product se relate karna (supplier badle to bhi history ek), bill pay, category budgets, **daily controllable P&L (prime cost)**, DSR auto accounting mein GL format mein.
- **CRM:** Nahi.
- **Reports/Dashboard:** Daily sales vs last year same day, consolidated multi-unit, price movers, menu analysis.
- **Price:** $350/location/month reported (MarketMan comparison page se — competitor source hai, reported/unverified).
- **PortionOS ke liye seekh:** Count sheet sheet-to-shelf order mein, naya GRN item count sheet mein auto-add, price alert threshold, daily prime-cost (food + labor) ek number.
- Source: https://www.marginedge.com/how-it-works | https://www.marginedge.com/hubfs/GRP-Features-US-04_2024-email.pdf

## 17. Restaurant365
**Ek line:** Accounting + inventory + workforce ek platform — counts seedha GL/COGS mein, multi-location consolidated P&L.
- **Billing/KOT:** Nahi — 90+ POS se connect claim, daily sales/labor journal auto GL mein.
- **Inventory/Recipe:** Recipe costing live vendor price se, actual vs theoretical food + labor, counts/transfers/valuation, purchasing-receiving, forecasting, commissary, price-change alerts, prep planning, yield.
- **Staff/Salary:** Scheduling sales forecast + labor target se, shift swap/availability self-service, time tracking, overtime monitor, hiring/onboarding, payroll + tips, payroll journal auto GL mein.
- **Accounts:** Restaurant chart of accounts, AP automation + approval routing, bank reconciliation, budgeting/forecasting, fixed assets, multi-entity books + consolidation, side-by-side P&L outlets ka.
- **CRM:** Nahi (scope alag).
- **Reports/Dashboard:** Real-time sales/labor/cost, budget vs actual, mobile app leaders ke liye.
- **Price:** Ek source Accounting Pro $399/location/month, doosra "starts $499/month" — farq hai, reported, package-wise alag (inventory/labor alag package reported).
- **PortionOS ke liye seekh:** Salary/food cost ko P&L se jodna, budget vs actual dashboard, outlet side-by-side compare.
- Source: https://www.restaurant365.com/blog/how-does-r365-work | https://www.workstream.us/blog/restaurant365-review?hs_amp=true

## 18. Loyverse
**Ek line:** Free POS (phone/tablet) + paid add-ons — chhote cafe/shop ke liye duniya bhar mein popular model.
- **Billing/KOT/Table:** Table/counter order, split bills, modifiers, discounts/refunds, open tickets, Kitchen Display + Customer Display free claim, offline sales sync.
- **Inventory:** Essential inventory free — stock + components, low-stock alerts, ingredient auto-deduct dish bikne par, counts; Advanced Inventory add-on — purchase orders, supplier orders/receipts, stock transfers, production, deeper insights.
- **Staff/Salary:** Employee Management add-on — sales by employee, clock in/out + hours auto, permissions (discount/refund/void control). Salary calculation verify nahi — hours export tak reported.
- **Accounts:** Basic profit reports; GST/accounts India ke liye kaafi nahi (reported samjho).
- **CRM/Loyalty:** **Loyalty program free** — points earn/redeem discount, purchase history, preferences notes, visit count.
- **Reports/Dashboard:** Sales analytics last 31 days free, expected vs actual cash shift-end discrepancy, modifier/discount/tax reports; unlimited history paid.
- **Price (source):** Core free; Unlimited history $7/store/month, Employee + Advanced Inventory $25/store/month each (vendor pricing page; ek review employee ko $5/employee kehta hai — farq reported).
- **PortionOS ke liye seekh:** Free core + paid add-on model, loyalty ko free rakh kar client fasana, shift cash discrepancy report.
- Source: https://loyverse.com/en-us/pricing | https://loyverse.com/restaurants-pos

## 19. SambaPOS
**Ek line:** Windows restaurant POS — V3 open-source/free (ab develop nahi hota reported), V5 paid; deep customization iski pehchan.
- **Billing/KOT/Table:** Touch POS, departments (FastFood/A-la Carte/Delivery alag screen/menu/bill format), table entities floor plan, split/merge/transfer ticket, partial payment, order tags/modifiers, printer mapping station-wise (2nd floor tea → 2nd floor printer), ticket tagging, work period (shift) start/end.
- **Inventory/Recipe:** Inventory items + recipe (product bikne par ingredient auto kam), automatic bulk recipe, purchasing, cost tracking.
- **Staff/Salary:** Users/roles/permissions, login audit; payroll verify nahi — reported/unverified.
- **Accounts:** Accounts/reports work-period based, Excel export pivot ke liye.
- **CRM/Loyalty:** Customers custom fields; coupon/discount loyalty reported (V5).
- **Reports/Dashboard:** Sales/inventory/accounts reports, Z-out type day reconciliation reported.
- **Price:** V3 free open-source; V4/V5 paid (amount is search mein verify nahi).
- **PortionOS ke liye seekh:** Department-wise alag screen/menu (hamare store/veg/retail departments se milta hai), ticket tagging extra data ke liye, bulk recipe banana.
- Source: https://kb.sambapos.com/en/2-2-1-sambapos-v5-quick-setup/ | https://v2.sambapos.org/en/content/free-restaurant-software

---

# PART C — India Billing / Accounts / Khata (12 systems)
*Ye restaurant POS nahi hain, lekin Boss ke client ki duniya yahi hai — GST bill, khata, staff salary, supplier ledger mein yehi benchmark hain.*

## 20. Zoho Inventory
**Ek line:** Cloud stock/order system — warehouse, PO, batch/serial, reorder; restaurant recipe layer kamzor.
- **Billing:** Sales order → package/shipment → invoice; committed stock (promise kiya hua stock alag dikhta hai, double promise nahi).
- **Inventory/Purchase:** Multi-warehouse + transfer orders + in-transit stock, PO → purchase receive (partial bhi) → vendor bill, batch/expiry + serial (upar plans), reorder point **per item per warehouse**, composite/bundle items, bin locations + picklists (plan par), barcode, stock adjustment counted qty se variance + reason audit ke liye.
- **Staff/Salary:** Nahi (Zoho Payroll alag).
- **Accounts:** Zoho Books sync, multi-organisation ek login mein, workflow rules email/field update.
- **CRM:** Zoho CRM/Analytics/Shopify/Amazon connect.
- **Reports/Dashboard:** Stock summary, ageing, valuation, sales/purchase, fulfilment; custom filter item/warehouse/date.
- **Price (source):** India Free ₹0 (50 orders), Standard ₹999, Premium ₹2,299, Plus ₹4,999, Enterprise ₹7,499 /month billed annually + GST reported (22 Dec 2026 checked source ke hisaab se).
- **PortionOS ke liye seekh:** Committed vs available stock, in-transit transfer, adjustment reason audit, per-location reorder.
- Source: https://www.zoho.com/us/inventory/inventory-faq | https://www.techmagify.com/blog/zoho-inventory-management/

## 21. Zoho Books
**Ek line:** India GST accounting cloud — invoice, e-invoice, GST filing, bank rec, inventory; payroll upar plan mein.
- **Billing:** Quotes, GST invoice HSN/GSTIN ke saath, e-invoice IRN/QR, e-way, recurring/progress invoicing, customer portal, payment reminders, online collection.
- **Inventory:** Basic inventory free se, warehouses/batch/serial Elite plan mein reported.
- **Staff/Salary:** Payroll Premium plan se (employee add-on ₹60/employee/month reported); alag Zoho Payroll PF/ESI/PT/TDS, payslip, salary journal Books mein auto.
- **Accounts/GST:** GSTR-1/3B filing portal API se, Invoice Management System ITC matching, bank feeds + reconciliation, budgets, fixed assets, vendor portal, period locking, approvals/workflows, custom roles.
- **CRM:** Zoho CRM integration.
- **Reports/Dashboard:** 70+ reports claim, scheduled reports email par, Ultimate mein advanced analytics 50+ visualisations + custom KPI.
- **Price (source):** Free revenue ₹25 lakh tak reported; Standard ₹749/month billed yearly, Professional ₹1,499, Premium ₹2,999, Elite ₹4,999, Ultimate ₹7,999 + GST reported.
- **PortionOS ke liye seekh:** Period locking (mahina band to purani entry edit nahi), scheduled report email, CA/accountant login alag, GST summary CA-ready format.
- Source: https://findthatsoftware.com/tools/zoho-books | https://devmixa.com/software/zoho-books/

## 22. Vyapar
**Ek line:** Small business GST billing app — invoice/UPI QR/WhatsApp PDF, stock, udhar, GSTR reports; KOT/recipe nahi.
- **Billing:** GST/non-GST bill logo ke saath, UPI QR har invoice par, estimate/quotation/challan/sale-purchase order se invoice convert, e-invoice/e-way, POS thermal print + barcode, multi-unit billing (pcs/box/kg auto conversion).
- **Inventory:** Stock har sale/purchase se update, low-stock alerts, batch/serial/expiry, category, multi-godown/store, stock value.
- **Staff/Salary:** Official pages par payroll verify nahi hua — reported/unverified (Vyapar1/VyaparSaathi naam wale alag products hain, confuse mat hona).
- **Accounts/GST:** GSTR-1/2/3B/9 reports PDF/Excel CA ke liye, P&L, balance sheet, 37+ reports claim, payment reminders, udhar/khata receivable-payable.
- **CRM/Loyalty:** Credit limits, greetings/offers, loyalty points ek page par listed (reported, plan confirm karo).
- **Reports/Dashboard:** Business reports, party-wise P&L listed.
- **Price:** Is search mein official price verify nahi — mat quote karo.
- **PortionOS ke liye seekh:** UPI QR bill par, WhatsApp PDF bill, estimate→invoice convert, CA ko GSTR Excel ek click.
- Source: https://vyaparapp.in/business-management-software | https://vyaparapp.in/city/free-billing-software-mumbai

## 23. Marg ERP (Marg ERP 9+)
**Ek line:** Desktop-first ERP, pharma/FMCG/retail/distribution mein strong — batch/expiry, GST, payroll module.
- **Billing:** GST invoice, e-invoice/e-way bulk JSON upload, multi-language invoice (Hindi etc.), kam Enter key wala fast billing claim, salesman ordering apps (eOrder/eRetail).
- **Inventory:** Reorder points, focused/dump/near-expiry stock, batch-wise stock, min/max level, scheme/discount policies, item-wise pricing.
- **Staff/Salary:** Payroll module — automatic salary, pay slabs/templates, leave apply/approve, face biometrics in-out, Daily Work Report, monthly performance rating, PF/PT/ESI/LWF/IT, salary history/designation, exit management (vendor page claims).
- **Accounts/GST:** GSTR-1/2/3B/4/9 direct filing claim, GSTR-2A/2B reconciliation, balance sheet tak accounting, bank reconciliation 140+ banks reported, multi-branch sale report.
- **CRM:** Customer balance/history/invoice/payment ek jagah; loyalty verify nahi.
- **Reports/Dashboard:** MIS reports sales/purchase/stock/outstanding, margin/invoice tracking.
- **Price (source):** Basic ₹10,300, Silver ₹13,900, Gold ₹26,000 + 18% GST 1-year licence reported (Nov 2026 listing); ek aur listing ₹8,991 se shuru kehti hai — farq reported.
- **PortionOS ke liye seekh:** Near-expiry/dump stock list, pay slab template, Daily Work Report, bulk GST JSON export.
- Source: https://margcompusoft.com/chennai/payroll-software.html | https://www.techjockey.com/detail/margerp-9 | https://lekhabooks.in/lekha-books-vs-marg.html

## 24. TallyPrime
**Ek line:** Accounting-first king — bill = stock kam + GST + ledger ek saath; restaurant operations (KOT/table) iska kaam nahi.
- **Billing:** GST invoice, price lists, discount control, orders-to-invoice, WhatsApp/email bill, credit limit amount/days par (purana due zyada to naya bill roko).
- **Inventory:** Godown-wise stock, batch/manufacturing/expiry, reorder levels, alternate/compound units, **Bill of Materials + manufacturing journal + job work**, physical stock verification, stock ageing/movement/valuation, GRN/delivery note tracking, purchase/sales order processing.
- **Staff/Salary:** Payroll — pay structures/salary heads, attendance + pay process, payslip bulk email, PF/ESI/PT e-returns, employee income tax, payment advice.
- **Accounts/GST:** GSTR-1/3B direct upload, 2A/2B auto reconciliation, e-invoice IRN/QR + e-way save karte hi, TDS/TCS, bill-wise outstanding + ageing reminders, multi-GSTIN, group company consolidation.
- **CRM/Loyalty:** Nahi.
- **Reports/Dashboard:** 500+ reports drill-down claim, dashboard tiles sales/cash/dues/stock ek screen par customise.
- **Price (source):** Silver ₹22,500 + GST, Gold ₹67,500 + GST perpetual reported (2026 indicative, ek dealer page se); rent ₹750/month se claim bhi mila — reported.
- **PortionOS ke liye seekh:** Tally export format hi accountant ki bhasha hai — voucher XML/Excel sahi banao to client khush. Credit limit rule, bill-wise outstanding, dashboard tiles.
- Source: https://www.tallyspecialist.com/tally-prime/ | https://dbcpl.com/tally/features/

## 25. Busy (BUSY Accounting Software)
**Ek line:** Indian SME accounting — GST billing, multi-godown inventory, payroll Enterprise mein, MIS strong.
- **Billing:** POS fast billing screen, barcode/QR, dynamic payment QR, WhatsApp invoice, quotation/order/challan/invoice cycle pending visibility ke saath, scheme engine item/party/qty-slab auto apply.
- **Inventory:** Multi-godown, batch/serial/expiry/MRP-wise, size-colour parameter, BOM/production + variance report, job work ITC-04, stock ageing FIFO, critical levels reorder/min/max, multiple price lists party-wise, **Indent Management Enterprise mein listed**.
- **Staff/Salary:** Payroll Enterprise — salary components, daily/monthly calculation, PF/ESI registers/returns, loan/advance, auto posting accounts mein; ek review kehta hai salary attendance se direct calculate nahi hoti (reported).
- **Accounts/GST:** GSTR-1/3B/9, e-invoice/e-way, 2B reconciliation, TDS/TCS, MSME 45-day payment tracking, bill-by-bill outstanding, payment reminder letters, interest calculation auto post, voucher/master approval-rejection (Enterprise).
- **CRM:** Customer management + salesman/broker reporting.
- **Reports/Dashboard:** 400+ reports claim, configurable MIS dashboard, party dashboard voucher time par, alerts.
- **Price (source):** Basic ₹11,000, Standard ₹16,500, Enterprise ₹22,000 per 360 days single-user + GST (vendor pricing page); Magic subscription ₹5,000/year se reported alag model hai.
- **PortionOS ke liye seekh:** Approval/rejection workflow, MSME supplier due-date alert, party dashboard entry ke time, scheme engine.
- Source: https://busy.in/busy-21-pricing/ | https://bstackradar.com/tools/busy

## 26. Khatabook
**Ek line:** Digital bahi-khata — kisne kitna udhar liya, reminder bhejo; billing/stock baad mein jude.
- **Billing:** GST/non-GST invoice WhatsApp share; e-way/e-invoice/GSTR export listing mein nahi (reported).
- **Inventory:** Stock tracking + low-stock alerts, item-wise reports.
- **Staff/Salary:** Current listing mein staff salary/attendance nahi (ek review ke hisaab se); ek purana brochure staff salary/attendance claim karta hai — **reported/unverified, dono baatein saamne rakhi hain**.
- **Accounts:** Per-customer/supplier ledger, do button — diya / mila; payment reminder SMS/WhatsApp, entry par customer ko SMS update, QR UPI collection, backup mobile number se.
- **CRM/Loyalty:** Personal khata books; loyalty nahi.
- **Reports/Dashboard:** Account summary dashboard, reports.
- **Price:** Core free reported; loans se kamai model reported.
- **PortionOS ke liye seekh:** "Diya/Mila" do-button simplicity supplier/customer ledger mein, entry hote hi dusri party ko message — bharosa banta hai.
- Source: https://devmixa.com/software/khatabook/ | https://play.google.com/store/apps/details?id=com.vaibhavkalpe.android.khatabook&hl=en

## 27. OkCredit
**Ek line:** Khata + UPI collection app — ledger, reminder, payment link; bill/stock paid plan mein.
- **Billing:** Kacha/pakka/GST/non-GST bill, unpaid bill khud ledger entry ban jata hai, stock item bill mein select/update.
- **Inventory:** Stock auto update sale/purchase par, low-stock alerts (paid plan reported).
- **Staff/Salary:** Verify nahi hua — nahi hai samjho (reported).
- **Accounts:** Customer receivable + supplier payable ledger, har transaction par balance auto share, statement PDF, bulk WhatsApp/SMS reminders, UPI app ke andar se collect/pay + ledger auto settle.
- **CRM/Loyalty:** Defaulters view paid plan mein reported; loyalty nahi.
- **Reports/Dashboard:** Detailed reports/statements, monthly collection report.
- **Price (source):** Free ads ke saath; Ads Free++ ₹75/30 days bills/stock/desktop ke saath reported (11 Dec 2026 read source).
- **PortionOS ke liye seekh:** Unpaid bill → auto khata entry, balance share har entry par, defaulters list.
- Source: https://play.google.com/store/apps/details?id=in.okcredit.merchant&pcampaignid=web_share | https://toolgpa.com/tools/okcredit

## 28. CaptainBiz
**Ek line:** GST billing cloud app — invoice, inventory, GSTR, Tally export; GSTN-recognised claim.
- **Billing:** Customised invoice WhatsApp/email, e-invoice/e-way (unlimited claim listing mein), document sequencing, rounding options, GSTIN daalte hi business detail auto-fill claim.
- **Inventory:** Real-time inventory auto-update, surplus/deficit adjustment, low-stock alerts, barcode scanner in-built, party/product level stock view, IMEI/serial.
- **Staff/Salary:** Verify nahi hua — reported/unverified.
- **Accounts/GST:** GSTR-1/3B/4 ready-to-file, **Tally export**, cash/bank tracking + reconciliation, expense management, P&L/cash flow, CA ko real-time data.
- **CRM:** Customer/supplier overview, multi-company + multi-user roles, alag admin/CA per company.
- **Reports/Dashboard:** Real-time dashboard, summary reports, Excel export sales/purchase.
- **Price (source):** Bronze ₹1,555+GST/3 months, Copper ₹4,999+GST/1 year reported (SaaSWorthy listing); basic free claim bhi hai — reported.
- **PortionOS ke liye seekh:** GSTIN se auto-fill, Tally export ko headline feature banana, CA login alag role.
- Source: https://www.captainbiz.com/service/billing-software-for-small-business/ | https://www.saasworthy.com/product/captainbiz

## 29. myBillBook (FloBiz)
**Ek line:** GST billing + inventory + staff attendance/payroll ek app mein, MSME ke liye sasta.
- **Billing:** GST/non-GST bill 8+ themes, logo/signature/custom fields, POS billing desktop (Enterprise), e-invoice/e-way 1-click, recurring billing reported, online store reported.
- **Inventory:** Multi-godown/warehouse, batch + serial + expiry/manufacturing, barcode generate/print/scan, low-stock summary, item batch report.
- **Staff/Salary:** **Staff attendance + payroll Platinum plan se** — present/absent/half-day/paid leave/weekly off/overtime, daily/monthly salary, advances/loans/bonus auto calculate; page khud kehta hai PF/ESI/PT/payroll-TDS ke liye design nahi hai (reported) — ye imaandari wali seema PortionOS ko bhi likhni chahiye.
- **Accounts/GST:** GSTR-1/3B + JSON, auto email GSTR CA ko, double-entry trial balance/P&L/balance sheet 25+ reports, party outstanding, Tally import + export on request reported.
- **CRM/Loyalty:** WhatsApp/SMS marketing Platinum se, loyalty programme higher plan reported, user roles partner/salesman/stock manager/CA, salesman ko voucher edit se rokna.
- **Reports/Dashboard:** Sales/purchase summary, low stock, P&L, actionable alerts claim.
- **Price (source):** Diamond ₹217/month, Platinum ₹250/month billed annually + GST (vendor page); Silver ₹399/year claim Play listing mein — plan naam/price badalte rehte hain, reported.
- **PortionOS ke liye seekh:** Attendance status list (half-day/weekly-off/overtime), advance/loan salary se auto cut, salesman edit-lock, CA seat har plan mein.
- Source: https://freetrial.mybillbook.in/generate-bills-online-v2.html | https://teamshastra.com/compare/teamshastra-vs-mybillbook

## 30. Swipe (getswipe.in)
**Ek line:** GST billing/invoicing app — unlimited documents claim, inventory, POS, Tally integration.
- **Billing:** Unlimited GST/non-GST invoice/purchase/quotation claim, 15+ templates, POS thermal 2/3 inch, recurring billing, export/SEZ/LUT invoice multi-currency, delivery challan, credit notes.
- **Inventory:** Stock in/out/value, low-stock alerts, batch/expiry, serial, multiple warehouses + transfers, price lists, barcode scan/print, product grouping (manufacturing inventory) Rise plan reported.
- **Staff/Salary:** Staff add + roles/access control; payroll/salary verify nahi — reported/unverified.
- **Accounts/GST:** 40+ reports (P&L, day book, HSN, TDS/TCS), GSTR-1/3B/9 + direct filing claim, e-invoice/e-way unlimited claim, bank reconciliation beta reported, Tally/Shopify/Shiprocket integration, payment links UPI/card.
- **CRM/Loyalty:** Online store, payment reminders; loyalty verify nahi.
- **Reports/Dashboard:** Real-time analytics, cash flow/dues tracking mobile/desktop.
- **Price (source):** Pro ₹3,399, Jet ₹4,999, Rise ₹5,499, E-Invoicing ₹8,899 in-app purchase listing (period listing mein saaf nahi — reported); ek listing Pro ₹233/month billed yearly kehti hai (2024 data) — farq reported.
- **PortionOS ke liye seekh:** "Unlimited" ko headline banana, price list wholesale/retail alag, payment link bill ke saath.
- Source: https://play.google.com/store/apps/details?id=in.swipe.app&hl=en_IE | https://www.saasworthy.com/product/swipe

## 31. Refrens
**Ek line:** Cloud accounting + GST + inventory + CRM, AI OCR ke saath; POS counter billing nahi hai (khud kehta hai).
- **Billing:** Quotation→sales order→invoice bina retype, partial/bulk conversion, recurring invoice, e-invoice bulk IRN, e-way, GSTIN verify auto-fill, place-of-supply se CGST/SGST/IGST.
- **Inventory:** Multi-warehouse live stock, transfer challan dono taraf adjust, batch/expiry har bill par, reorder + overstock points per warehouse, low-stock list se PO, stock reserve (bill par rokna, nikaalna nahi), carton/piece unit conversion rate ke saath, strict inventory control claim.
- **Staff/Salary:** Payroll (PF/ESI/PT) **nahi hai** — khud comparison mein likha hai. Approvals multi-stage, audit trail, user permissions hain.
- **Accounts/GST:** Double-entry, GSTR-1 JSON/Excel, 3B late-fee/interest ke saath, 9/9C, **GSTR-2B line-by-line reconciliation**, TDS threshold alerts, bank rec PDF/CSV se, receivable ageing, Business Health Dashboard revenue/spends/leads period compare ke saath.
- **CRM/Loyalty:** Sales CRM pipeline, IndiaMART lead integration, payment reminders WhatsApp/email, document-view tracking (customer ne bill dekha ya nahi).
- **Reports/Dashboard:** Health dashboard, custom reports, AI (FREYA) plain-language sawaal, Eagle OCR WhatsApp/email bill scan, WhatsApp par invoice banana + morning digest (vendor claims).
- **Price:** Free plan hai; paid Lite/Plus/Pro/Enterprise — amount is search mein verify nahi.
- **PortionOS ke liye seekh:** Supplier quote link se compare karke PO, document-view tracking, morning digest WhatsApp par, overstock point bhi (sirf low-stock nahi).
- Source: https://www.refrens.com/en-in/accounting-software-features | https://www.refrens.com/refrens-vs-tally | https://www.refrens.com/en-in/trading-business-management-software

---

# PART D — Open / General ERP (2 systems)

## 32. ERPNext (+ Frappe HR)
**Ek line:** 100% open-source ERP (India, Frappe) — accounting/stock/manufacturing/POS core mein, HR/payroll alag free app Frappe HR mein.
- **Billing/POS:** Cloud POS multi-store, shift management/open-close, barcode, discount/coupon/loyalty points, return/exchange, offline-capable reported; restaurant KOT/KDS core mein verify nahi — reported/unverified (community app lagta hai).
- **Inventory/Manufacturing:** Multi-warehouse, batch/serial, stock ledger, reorder levels, landed cost, stock reconciliation, quality inspection, **multi-level BOM, production plan, work order, job card, subcontracting, scrap/by-product**.
- **Staff/Salary:** Frappe HR — shifts/attendance (biometric integration), leave, expense claims, payroll salary structures + tax slabs, PF/ESI/PT/TDS, Form 16, payslip, bank transfer file (partner pages ke hisaab se).
- **Accounts/GST:** Multi-subsidiary, procure-to-pay, material request (= indent jaisa), India Compliance app se GST/e-invoicing.
- **CRM/Loyalty:** Frappe CRM leads/opportunities, POS loyalty points.
- **Reports/Dashboard:** Inventory/manufacturing reports, cashflow, approval workflows.
- **Price:** Licence free open-source; hosting/support ka kharcha alag (Frappe Cloud ~₹410/month se reported ek comparison mein).
- **PortionOS ke liye seekh:** Material Request → PO flow ka data model, landed cost (transport jod kar item cost), stock reconciliation document, salary structure components.
- Source: https://frappe.io/files/ERPNext%20-%20Brochure.pdf | https://kalvyai.com/odoo-vs-erpnext

## 33. Odoo POS / Inventory
**Ek line:** Modular ERP — Restaurant POS (floor/KDS) + Inventory (BOM/FEFO) + Accounting + HR/Payroll ek database mein. *(Neeche ke points zyadatar Odoo partner pages se hain — reported, official odoo.com se is search mein verify nahi.)*
- **Billing/KOT/Table:** Floor plan editor, table status, merge/split, course pacing, modifiers, split bills, tips, KDS station routing, offline POS auto-sync, cashier session/drawer audit manager override ke saath.
- **Inventory/Recipe:** Recipe BOM se ingredient deduction, theoretical vs actual food cost + variance alerts, FEFO perishables ke liye, low-stock par auto PO, purchase 3-way matching + delivery variance/credit note.
- **Staff/Salary:** HR — scheduling, POS terminal se clock-in/out, overtime, tip distribution, payroll (Enterprise mein reported, country rules ke saath).
- **Accounts:** POS session close seedha GL mein, cash/card/tips/voids/comps alag journal, multi-outlet P&L, GST/VAT.
- **CRM/Loyalty:** Centralised loyalty sab outlets par earn/redeem, tiers HQ se, gift cards/coupons, segmentation visit pattern par.
- **Reports/Dashboard:** Central financial dashboard, ticket time per section/item, real-time sales analytics.
- **Price:** Community free, Enterprise paid per-user (amount is search mein verify nahi).
- **PortionOS ke liye seekh:** Session close → day journal, FEFO issue rule, loyalty HQ-tier/outlet-redeem model, drawer audit.
- Source: https://www.techultrasolutions.com/industries/hospitality | https://www.deploymonkey.com/blog/odoo-for-restaurants | https://kalvyai.com/odoo-vs-erpnext


---

# PART E — Khaas Dhyaan Wale 9 Areas (jo ab PortionOS mein add ho rahe hain)

## E1. Staff / Salary
Market mein 3 level dikhe:
1. **Sirf attendance + salary hisaab** (myBillBook, Khatabook-brochure claim): present/absent/half-day/paid-leave/weekly-off/overtime, daily ya monthly salary, advance/loan/bonus auto cut, payslip share. PF/ESI nahi — myBillBook ye seema khud likhta hai.
2. **Attendance + payroll + statutory** (TallyPrime, Busy Enterprise, Marg, Zoho Payroll, ERPNext/Frappe HR): salary heads/components, pay slab template, PF/ESI/PT/TDS, Form 16, bank payment file/advice, leave apply-approve.
3. **Restaurant labor** (Toast, Square, TouchBistro, Restaurant365, OrderNest claim, Petpooja Payroll): POS par clock-in, shift scheduling sales forecast se, tip pooling/distribution, labor cost % sales ke saamne live, overtime alert, face/biometric attendance.
- **PortionOS ke liye sahi level:** Pehle Level-1 perfect karo (attendance status list myBillBook wali, advance ledger, salary slip PDF/WhatsApp, salary kharcha report mein). PF/ESI/PT ko hidden switch rakho — jab client mange tab. Tip/service-charge distribution KOT/table ke saath jodo. **Seema saaf likho** ki statutory filing abhi nahi — jhootha vaada client todta hai.
- Extra uthane layak: Marg ka Daily Work Report + monthly rating; Square ka sales-by-employee; Loyverse ka discount/refund permission per staff; Busy ka loan/advance auto-posting.

## E2. KOT / Table Billing
- **Table state machine** sab mein ek jaisa hai: free → occupied → KOT gaya → bill manga → cleaning → free. ServeEasy table cleanliness status bhi rakhta hai; TouchBistro table par bill value + seated time dikhata hai; iPOS-type system mein guest count + area (AC/non-AC) hota hai (reported).
- **KOT routing:** Category/station-wise alag printer/KDS (Petpooja category KOT, OrderNest station override, SambaPOS printer mapping, Odoo KDS routing). Merge/split/move/swap table, split bill by item/seat/guest, partial + multi-mode settlement — ye table billing ki minimum list hai.
- **Captain mode:** Petpooja alag app/licence bechta hai; OrderNest same app role-gated claim karta hai — PortionOS ke liye same-app PIN/role wala captain mode sasta aur asaan padega.
- **KDS timer:** TouchBistro/iPOS-type color timer (5 min amber, 10 min red reported) — kitchen delay dikhta hai, report banta hai.
- **NC / comps / voids:** OrderNest NC-with-reason, Square comps/voids report, Restroworks anti-theft risk scoring — bill cancel/NC/discount bina reason + permission ke nahi hona chahiye.
- **PortionOS ke liye:** Table master (area, capacity), running bill per table, KOT print + KDS screen (web page hi kaafi), course/firing baad mein hidden.

## E3. Recipe Costing
- **Model sab ka ek hai:** Dish = ingredients (qty + unit) → sale par auto-deduct → plate cost live purchase rate se → margin/food-cost %. Sub-recipe/prep item (sauce, dough) chain hota hai (OrderNest, MarketMan, MarginEdge prep yield).
- **Yield/wastage:** Restroworks gram-level yield, MarginEdge prep batch scale + conversion ek jagah, Lightspeed suggested menu price cost se, MarketMan target food-cost % per dish + menu profitability.
- **Rate badle to:** MarginEdge/MarketMan/R365 recipe cost khud update + price alert. PortionOS mein GRN rate update pehle se avg cost badalta hai — recipe cost usi se live rakho, purani date ka cost report mein freeze rakho warna margin history jhoothi ho jayegi.
- **Unit conversion** sabse bada practical point hai: carton→pcs, kg→g, litre→ml, packaging format (Lightspeed), UOM manager (ServeEasy), alternate/compound unit (Tally). Recipe bina UOM ke chalegi nahi.
- **PortionOS ke liye:** Recipe master + sub-recipe, plate cost + margin report, dish-wise food-cost % alert (target se upar laal), allergen/portion note optional.

## E4. Stock Audit
- **Count sheet design:** MarginEdge sheet-to-shelf order (godown mein jis kram mein rakha hai usi kram mein list), multiple count-by units, naya item auto-add. Zoho counted qty daalo variance + reason audit trail. Lightspeed count ke baad variance + stock value. Rista audit workflow alag documented. ServeEasy daily ingredient stock audit + discrepancy resolution.
- **Actual vs Theoretical:** MarketMan/Restroworks/R365/MarginEdge — recipe ke hisaab se hona chahiye tha vs asal use; farq = wastage/chori/over-portion. Ye audit ka asli paisa hai.
- **Wastage reason codes:** OrderNest spoilage/breakage/expired/over-portion; Lightspeed wastage value dashboard reason-wise.
- **PortionOS ke liye:** Stock audit screen category/location order mein, blind count option (system qty chhupa kar ginna — chori pakadne ke liye), variance approve karke hi adjustment post, audit history kabhi delete nahi.

## E5. PO Flow (Purchase Order)
- **Poora chain:** Indent/material request (ERPNext, Rista, Restroworks) → approval → PO → GRN (partial bhi, Zoho) → supplier bill match → payment. GoFrugal 3-way PO-GIN-GRN reconciliation + price approval + HO discrepancy approval. Odoo 3-way matching + delivery variance credit note.
- **Smart suggestion:** MarketMan par-level suggested PO review karke bhejna; Rista days-of-sale alert; Refrens low-stock list se PO + supplier quote link compare; Restroworks forecast se auto indent.
- **Controls:** MarketMan budget + price limit per item; Busy voucher approval/rejection; Rista supplier contract rate.
- **PortionOS ke liye:** Indent pehle se hai — usi se PO draft, PO rate vs GRN rate farq flag (purchase price variance OrderNest-style alag report), partial GRN pending dikhe, PO bina approval ke supplier ko na jaye (switch).

## E6. Supplier Ledger
- **Khata model:** Khatabook/OkCredit diya-mila + balance share + reminder; Vyapar/myBillBook party outstanding + ageing; Tally bill-wise outstanding + credit limit; Busy MSME 45-day due alert + interest calculation; MarginEdge vendor SKU ko ek product se jodna (supplier badle to price history na toote); MarketMan supplier price compare + order history ek jagah.
- **PortionOS ke liye:** Supplier ledger bill-wise (kaunsa GRN/bill baki hai, kitne din purana), payment entry bill se allocate, ageing buckets (0-15/16-30/31-45/45+), due-date reminder list WhatsApp ke liye, supplier-wise last rate + rate history graph, ek item ke sab supplier rate compare.

## E7. GST / Tally Export
- **Accountant ki bhasha:** CaptainBiz/Swipe Tally export ko headline banate hain; OrderNest Tally XML voucher duplicate-proof claim; iPOS247 jaise POS ka CSV bhi accountant Tally/Zoho mein daalta hai. Matlab: export saaf hai to software bikta hai.
- **GST reports:** GSTR-1 (B2B/B2CS/HSN summary), GSTR-3B summary, 2B reconciliation purchase se (Zoho Books, Refrens, Tally, Busy), e-invoice IRN + e-way (bade client ke liye, switch OFF rakho).
- **PortionOS ke liye:** Pehle Excel/CSV registers (sales, purchase, GST summary HSN-wise) + Tally XML voucher export (sales/purchase/payment) duplicate-check ke saath. Direct GST filing abhi mat vaada karo — CA ko ready file do, wahi kaafi hai chhote client ke liye. Period lock (Zoho Books) — mahina band, purani entry edit band.

## E8. Loyalty / CRM
- **Simple model jeet-ta hai:** Loyverse free points earn/redeem; LimeTray tiers + redemption min/max + omnichannel auto-enrol phone se; GoFrugal 70+ offer families; Square lapsed customer message; TouchBistro birthday alert; Odoo HQ tier, outlet redeem.
- **PortionOS ke liye:** Customer mobile number = identity, points earn % bill par, redeem limit (bill ka max x%), birthday/anniversary list, last-visit se lapsed list, WhatsApp offer bhejne ki ready list (auto-send baad mein, opt-in ke saath). Loyalty liability report (kitne points baki hain = kitna paisa dena hai) owner ko dikhao — ye koi chhota system nahi dikhata.

## E9. Dashboard Charts / Alerts
- **Owner ek screen par:** Restroworks Cockpit (revenue/orders/rejection/aggregator), GoFrugal WhatsNow (sales/purchase/inventory ek screen) + auto mail scheduler, Refrens Health Dashboard period-compare, Tally dashboard tiles, MarginEdge daily prime cost, R365 budget vs actual + outlet side-by-side.
- **Alerts jo paisa bachate hain:** Low-stock days-of-sale (Rista), near-expiry (Restroworks/Marg), price badha (MarginEdge/MarketMan/R365), void/discount/reprint risk (Restroworks anti-theft), negative feedback (LimeTray), cash discrepancy shift-end (Loyverse/SlickPOS), supplier due (Busy MSME), overtime (TouchBistro/R365).
- **PortionOS ke liye dashboard v1:** Aaj ki sale (tender-wise), kal se compare %, top 5 item, low-stock list days-of-sale ke saath, supplier due aaj/hafta, staff present/absent, wastage aaj ₹ mein, pending indent/PO, chart: 7-din sale bar, category pie, hourly sale. Alert list ek jagah — laal/peela. WhatsApp day-end summary owner ko (switch).

---

# PART F — Feature Uthao Table
*Easy = maujooda PortionOS data/model par chhota kaam. Hard = naya bada module, hardware, API, ya compliance.*

| Feature | Kis system se uthaya | PortionOS mein kahan lagega (module) | Easy/Hard |
|---|---|---|---|
| Attendance status: present/absent/half-day/paid-leave/weekly-off/overtime | myBillBook | Staff | Easy |
| Advance/loan/bonus salary se auto cut + payslip | myBillBook, Busy | Staff/Salary | Easy |
| Pay slab / salary component template | Marg, TallyPrime, ERPNext | Staff/Salary | Easy |
| PF/ESI/PT/TDS calculation + returns | TallyPrime, Zoho Payroll, Frappe HR | Staff/Salary (hidden switch) | Hard |
| POS par clock-in/out + hours auto | Square, Loyverse, TouchBistro | Staff + Billing | Easy |
| Sales by employee / staff performance report | Square, Loyverse, ServeEasy | Reports/Dashboard | Easy |
| Tip/service-charge distribution | Toast, TouchBistro, Odoo | Billing + Salary | Easy |
| Shift scheduling sales forecast se | Toast (Sling), Restaurant365 | Staff (hidden) | Hard |
| Face/biometric attendance | Petpooja Payroll, OrderNest (claim), Marg | Staff (hardware) | Hard |
| Table state: free/occupied/bill-manga/cleaning + area/capacity | ServeEasy, TouchBistro, Petpooja | KOT/Table Billing | Easy |
| Table par bill value + seated time | TouchBistro | KOT/Table Billing | Easy |
| KOT routing category/station-wise printer/KDS | Petpooja, OrderNest, SambaPOS, Odoo | KOT/Table Billing | Easy |
| Split/merge/move table, split bill by item/seat | Petpooja, OrderNest, Square | KOT/Table Billing | Easy |
| Captain mode same app, role/PIN gated | OrderNest (claim) | KOT/Table Billing | Easy |
| KDS timer color (5 min amber, 10 min red) | TouchBistro, iPOS-type (reported) | KDS screen | Easy |
| NC/complimentary with reason + permission | OrderNest | Billing | Easy |
| Void/discount/reprint anti-theft alert + risk score | Restroworks | Admin Dashboard/Alerts | Easy |
| Comps/voids report | Square | Reports | Easy |
| Auto-86: item khatm to menu/aggregator off | Square, UrbanPiper, Rista | Billing + Menu | Easy (apna menu) / Hard (aggregator API) |
| Recipe + sub-recipe, sale par auto-deduct | MarketMan, Restroworks, Rista, OrderNest | Recipe Costing | Easy |
| Plate cost live rate se + margin/food-cost % | MarketMan, MarginEdge, Lightspeed | Recipe Costing | Easy |
| Target food-cost % per dish + alert | MarketMan | Recipe + Alerts | Easy |
| Suggested menu price cost se | Lightspeed | Recipe Costing | Easy |
| UOM conversion manager (carton→pcs, kg→g) | ServeEasy, TallyPrime, Refrens | Masters (Item) | Easy |
| Yield % prep/batch recipe | Restroworks, MarginEdge | Recipe/Central Kitchen | Hard |
| Stock audit sheet-to-shelf order + blind count | MarginEdge, Zoho Inventory | Stock Audit | Easy |
| Audit variance approve karke adjustment + reason | Zoho Inventory, Rista, ServeEasy | Stock Audit | Easy |
| Wastage reason codes + value dashboard | OrderNest, Lightspeed | Stock/Wastage | Easy |
| Actual vs Theoretical variance report | MarketMan, Restroworks, R365, MarginEdge | Stock Audit/Reports | Hard (recipe data chahiye pehle) |
| Stock locations (store/fridge/bar) | Lightspeed, Zoho, Tally godown | Stock | Easy |
| Committed vs available stock, in-transit transfer | Zoho Inventory | Stock/Indent | Easy |
| Indent → approval → PO draft | Rista, ERPNext, Restroworks | Purchase/PO | Easy |
| 3-way match PO vs GRN vs supplier bill | GoFrugal RetailEasy, Odoo | Purchase/PO | Easy |
| Partial GRN + pending PO dikhe | Zoho Inventory | Purchase/GRN | Easy |
| Purchase price variance report (PO rate vs GRN rate) | OrderNest (claim), GoFrugal | Purchase/Reports | Easy |
| Par-level suggested PO (review karke bhejo) | MarketMan | Purchase (hidden smart reorder) | Easy |
| Low-stock alert days-of-sale mein | Rista | Dashboard/Alerts | Easy |
| Overstock point alert | Refrens | Dashboard/Alerts | Easy |
| Near-expiry / dump stock list | Marg, Restroworks, Vyapar | Stock/Alerts | Easy |
| Supplier contract rate + price limit | Rista, MarketMan | Supplier Master | Easy |
| Supplier quote compare karke PO | Refrens, MarketMan | Purchase/PO | Easy |
| Supplier ledger bill-wise + ageing buckets | TallyPrime, Vyapar, myBillBook | Supplier Ledger | Easy |
| Diya/Mila khata + balance share + reminder | Khatabook, OkCredit | Supplier/Customer Ledger | Easy |
| Unpaid bill → auto khata entry | OkCredit | Billing + Ledger | Easy |
| Supplier due-date / MSME 45-day alert | Busy | Supplier Ledger/Alerts | Easy |
| Ek item ke sab supplier rate compare + history | MarketMan, MarginEdge | Supplier/Item | Easy |
| GSTR-1/3B summary + HSN report Excel | Vyapar, Zoho Books, Swipe | GST/Reports | Easy |
| Tally XML voucher export duplicate-check ke saath | CaptainBiz, OrderNest (claim), Swipe | GST/Tally Export | Easy |
| GSTR-2B reconciliation purchase se | Zoho Books, Refrens, TallyPrime | GST (hidden) | Hard |
| E-invoice IRN + e-way bill | TallyPrime, Zoho Books, CaptainBiz | GST (hidden switch) | Hard |
| Period locking (mahina band) | Zoho Books | Admin/Accounts | Easy |
| CA/accountant alag login role | myBillBook, CaptainBiz, Zoho Books | Admin/Users | Easy |
| Loyalty points earn/redeem + redemption limit | Loyverse, LimeTray | Loyalty/CRM | Easy |
| Loyalty tiers + birthday/lapsed list | LimeTray, TouchBistro, Square | Loyalty/CRM | Easy |
| Loyalty liability report (points baki = ₹) | Odoo model se apna jod | Reports | Easy |
| Offer engine BOGO/combo/bill-wise | GoFrugal RetailEasy | Billing/Offers | Hard |
| Digital receipt par feedback + negative alert | SlickPOS, LimeTray | Billing/CRM | Easy |
| UPI QR bill par + WhatsApp PDF bill | Vyapar, Khatabook, Swipe | Billing | Easy |
| Estimate/quotation → invoice convert | Vyapar, Refrens, Swipe | Billing | Easy |
| Credit limit customer/supplier (amount/days) | TallyPrime, Vyapar | Masters/Ledger | Easy |
| Owner dashboard: aaj sale vs kal, top item, due, alerts | Restroworks Cockpit, GoFrugal WhatsNow, Refrens | Admin Dashboard | Easy |
| Daily prime cost (food + labor) ek number | MarginEdge | Dashboard | Easy (salary+recipe ke baad) |
| Budget vs actual + outlet side-by-side | Restaurant365 | Dashboard (multi-outlet) | Hard |
| Scheduled report email/WhatsApp day-end summary | LimeTray, Zoho Books, GoFrugal | Reports/Alerts | Easy |
| Shift cash expected vs actual discrepancy | Loyverse, SlickPOS, Odoo drawer audit | Billing/Day-end | Easy |
| Aggregator order ek queue + payout reconciliation | UrbanPiper, Petpooja, LimeTray, Rista | Aggregator (hidden) | Hard (API) / Easy (CSV import) |
| Supplier bill photo scan → GRN draft approve | MarketMan, MarginEdge, Toast xtraCHEF, Refrens Eagle | Purchase (hidden AI scan) | Hard |
| Central kitchen production + dispatch indent | Restroworks, Rista, Petpooja | Central Kitchen (hidden) | Hard |
| HO menu/price lock sab outlets par | Restroworks, UrbanPiper | Master Admin | Easy |
| Offline billing queue-sync | Petpooja, Rista, OrderNest, Odoo, Loyverse | Billing | Hard |
| Document-view tracking (bill dekha ya nahi) | Refrens | Billing/CRM | Easy |
| Morning digest WhatsApp par | Refrens (claim), OrderNest (claim) | Dashboard/Alerts | Easy |

---

# PART G — Top 20 Features Jo Uthane Layak Hain (priority order)
1. **Attendance + salary hisaab** (myBillBook) — present/absent/half-day/weekly-off/overtime, advance auto-cut, payslip.
2. **Table billing state machine** (ServeEasy/TouchBistro) — area, occupied, bill-manga, cleaning, seated time + bill value.
3. **KOT station routing + captain mode same app** (Petpooja/OrderNest) — category-wise KOT print/KDS.
4. **NC/void/discount reason + anti-theft alert** (OrderNest/Restroworks/Square) — chori yahin rukti hai.
5. **Recipe + sub-recipe auto-deduct** (MarketMan/Rista) — plate cost live rate se.
6. **Food-cost % target + margin report** (MarketMan/Lightspeed) — kaunsi dish paisa kha rahi hai.
7. **UOM conversion manager** (ServeEasy/Tally) — recipe/stock dono ki neev.
8. **Stock audit sheet-to-shelf + blind count + variance approve** (MarginEdge/Zoho/Rista).
9. **Wastage reason codes + ₹ value** (OrderNest/Lightspeed).
10. **Indent → PO → GRN → bill 3-way match** (GoFrugal/Odoo) — partial GRN pending ke saath.
11. **Purchase price variance** (OrderNest/GoFrugal) — rate badha to turant dikhe.
12. **Days-of-sale low-stock + overstock + near-expiry alerts** (Rista/Refrens/Marg).
13. **Supplier ledger bill-wise ageing + due reminder** (Tally/Khatabook/Busy).
14. **Supplier rate compare + price history** (MarketMan/MarginEdge).
15. **GST summary (GSTR-1/3B/HSN) Excel + Tally XML export** (Vyapar/CaptainBiz) — accountant khush = client ruka.
16. **Period locking + CA login** (Zoho Books/myBillBook).
17. **Loyalty points + redemption limit + birthday/lapsed list** (Loyverse/LimeTray/Square).
18. **Owner dashboard + alert list** (Restroworks Cockpit/GoFrugal WhatsNow) — aaj vs kal, top item, due, laal alert.
19. **Shift cash discrepancy + day-end WhatsApp summary** (Loyverse/LimeTray).
20. **Actual vs Theoretical variance** (MarketMan/Restroworks) — recipe data jamne ke baad, ye sabse bada paisa-bachao report hai.

**Hidden switch mein rakho (abhi OFF):** PF/ESI/PT statutory, e-invoice/e-way, GSTR-2B rec, aggregator API, AI bill scan, central kitchen production, offline billing sync, shift scheduling forecast, face attendance, offer engine.

## Aakhri baat — PortionOS kahan jeet sakta hai
Bade system (Petpooja/Restroworks/Toast) breadth mein jeette hain lekin plan/add-on mein feature band karke client ko thakate hain. Chhote billing app (Vyapar/Khatabook/myBillBook) GST/khata mein strong hain lekin restaurant store/indent/recipe unke paas nahi. **PortionOS ki jagah beech mein hai:** store/indent/GRN pehle se strong hai; staff-salary + table-KOT + recipe + audit + supplier ledger + Tally export judte hi ye ek chhote restaurant ka poora system ban jata hai — bina add-on ke jhanjhat, ek hi jagah, Hinglish asaan UI ke saath. Wahi iski pitch hai.

*Sources har system ke neeche diye hain. Vendor claim ko claim hi samjho; client ko koi feature/price vaada karne se pehle us din source dobara check karo.*
