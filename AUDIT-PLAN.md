# Audit + Improvement Plan (Universal Dev Master Prompt run, 30 Dec 2026)

## Audit ratings (10 mein se, is round se pehle → baad)
| Area | Pehle | Baad | Wajah |
|---|---|---|---|
| Structure | 6 | 7 | app.py bada hai, lekin retail/platform modules alag hain |
| Features | 6 | 8 | Unified doc, 26 reports, multi-company, hidden features |
| UI/Design | 6 | 7 | Dark/light, premium tables; kuch purane pages abhi purane style mein |
| Performance | 6 | 6 | Har request par migration check; index aur badh sakte hain |
| Security | 4 | 7 | Company isolation validate, block/membership, cookie flags; .env public wala issue Boss ke faisle par chhoda |
| Admin Control | 3 | 8 | Master dashboard: company/membership/feature/branding/settings |
| Scalability | 5 | 7 | Multi-tenant ready; billing/indent company-scoped |

## Competitor research
15 products ki live research `COMPETITOR-RESEARCH.md` mein hai
(Petpooja, GoFrugal, Restroworks, SlickPOS, UrbanPiper, LimeTray, Rista,
Vyapar, TallyPrime, Zoho Inventory, MarketMan, Restaurant365, Toast,
Square, Lightspeed). Pattern: billing+stock sabke paas hai; jeet recipe
costing, variance, indent-transfer, supplier price control aur owner
reports se hoti hai.

## Gap plan — kya kiya
- **Improve**: reports depth, GRN price auto-update, isolation validation,
  dark/light, security flags.
- **Add now**: master admin, multi-company membership/block, unified
  indent/sale/transfer, 10 naye reports.
- **Hidden (OFF switch)**: recipe costing, WhatsApp queue, QR menu,
  loyalty, aggregator orders, AI invoice scan, expiry alerts, smart
  reorder, e-invoice, multi-outlet.

## Bacha hua (agla round)
- WhatsApp/AI scan ke asal provider API connect karna (abhi queue/draft)
- Recipe auto-deduct billing se jodna, KOT/KDS, table management
- app.py ko modules mein todna, DB indexes, CSRF tokens har form par
- Barcode scanner-grade Code128, thermal print layout
