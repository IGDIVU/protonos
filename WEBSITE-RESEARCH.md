# PortionOS Website — Research & Design (2026-12-31)

Boss ke "New Website Builder Prompt" ke hisaab se. Details:
- Niche: restaurant/store inventory + billing + staff/salary SaaS
- Audience: restaurant/store owners, store managers (India, mobile-first)
- Brand: PortionOS, logo/rang tay nahi tha — research se chuna
- Hosting: free — GitHub + Neon + Render (maujooda setup, badla nahi)
- Stack: **Flask + Jinja + vanilla CSS/JS hi rakha.** Wajah: maujooda app,
  login, data, deployment isi par hai; React/build-step jodne se free
  hosting par bojh aur tootne ka risk badhta, fayda nahi. Public site bhi
  isi app mein additive blueprint (`public_site.py`) hai.

## Design choices
- **Rang:** gehra teal `#0b3b36`/`#0f766e` (bharosa, taazgi — khana/store)
  + kesariya amber `#f59e0b` (garmi, bhookh, CTA par nazar) + slate ink.
  Template jaisa indigo/pink gradient chhoda.
- **Font:** Plus Jakarta Sans (headings) + Inter (body) — Google Fonts,
  SIL OFL, commercial use allowed, visible credit nahi chahiye.
- **Dark/light:** dono, theme toggle har page par, `prefers-reduced-motion`
  ka samman, focus-visible outline (accessibility).
- **Mobile:** pehle mobile — menu button, ek column, 16px input (iPhone
  zoom nahi), table side-scroll, safe-area padding.
- **Animation:** halki — hero mockup ka 3D tilt (CSS transform), bars grow,
  scroll reveal IntersectionObserver se. Koi bhaari library nahi.

## Open-source resources — checked table
Sirf wahi use kiya jiska license commercial use deta hai. Jo verify nahi
hua, saaf likha hai.

| Resource | Link | License | Last update | Kaam / kyun | Use kiya? |
|---|---|---|---|---|---|
| Google Fonts (Plus Jakarta Sans, Inter) | https://font-inspector.com/guides/are-google-fonts-free-for-commercial-use | SIL OFL 1.1 | catalogue ongoing, per-family date unverified | Headings + body font | **Haan** |
| Open Props | https://github.com/argyleink/open-props | MIT | v1.7.23, 31 Jan 2026 | Design tokens (spacing/shadow/easing) | Idea liya, tokens apne CSS variables mein — file copy nahi |
| Lucide icons | https://www.codeworlds.com/en/collections/lucide | ISC (+ MIT parts) | frequent releases, exact latest unverified | Icons | Abhi emoji icons hi rakhe (halka); aage inline SVG copy-in ka plan, poora bundle nahi |
| htmx | https://www.jpkc.com/db/en/blog/htmx-einordnung/ | 0BSD | 2.0.x, 2026 | Flask partial updates (live search) | Abhi nahi — maujooda JS chal raha hai; agla kadam |
| Alpine.js | https://github.com/alpinejs/alpine | MIT | v3.17.6, 1 Dec 2026 | Modal/tabs/drawer state | Abhi nahi — vanilla JS kaafi hai |
| Chart.js | https://reviews.cemresearchproject.org/products/chart-js | MIT | v4.x active, exact latest unverified | Dashboard charts | Nahi — maujooda canvas charts halke hain |
| GSAP | https://github.com/greensock/GSAP | No-Charge licence (MIT nahi), commercial free | v3.15, 2026 | Hero animation | Nahi — CSS animation kaafi hai, licence shart se bache |
| shadcn/ui | https://sapphirekit.com/blog/shadcn-ui-review/ | MIT | CLI 4.24.1, 4 Dec 2026 | Component patterns | Sirf inspiration — React chahiye, Flask mein nahi chalega |
| Magic UI | https://github.com/magicuidesign/magicui | MIT (free), Pro paid | recent, exact unverified | Bento/marquee ideas | Sirf inspiration — React |
| Aceternity UI | https://ui.aceternity.com/licence | Proprietary licence (MIT nahi) | 2026-12-30 | Visual ideas | Sirf inspiration, code bilkul nahi |
| daisyUI / HyperUI / Flowbite | https://github.com/themesberg/flowbite | MIT core | Flowbite v5.0.0, 5 Dec 2026 | Components | Nahi — Tailwind chahiye; Tailwind Play CDN production ke liye nahi hai |
| Three.js | https://techloghub.com/open-source/three-js | MIT | monthly revisions, exact unverified | 3D hero | Nahi — low-end mobile par bhaari |
| Swiper | https://designseer.com/free-responsive-jquery-image-sliders/ | MIT | 14.6.0, 30 Dec 2026 | Carousel | Nahi — zaroorat nahi, scroll-snap kaafi |
| AOS / Animate.css / Pico CSS | https://www.aicssanimations.com/guides/best-css-animation-libraries | MIT / Hippocratic / MIT | stale / stale / archived Oct 2026 | Scroll animation | Nahi — purane ya licence-review wale |

Attribution: use kiye gaye font (OFL) ke liye visible credit nahi chahiye.
Kisi site ka code, image, text ya branding copy nahi kiya.

## Checklist coverage (prompt Step 3)
- Layout: header, menu (mobile drawer), hero, footer, breadcrumbs (blog) ✓
- Components: buttons, inputs, textarea, cards, accordion (FAQ), popup
  (cookie note), toast ki jagah flash message, tabs app masters mein pehle se ✓
- States: loading (dashboard), empty, error (form), success (demo sent),
  offline (banner), 404 (blog unknown + app error page) ✓
- Animation: hover, scroll reveal, hero 3D tilt, page par halki motion ✓
- Pages: home, features, pricing, demo/contact, FAQ, blog + 3 article,
  privacy, terms, about, help ✓
- Users: login, PIN login, roles, master login pehle se; signup demo-lead
  se hota hai (company master banata hai) ✓
- Admin: dashboard, feature switches, reports pehle se ✓
- Backend: database, file upload (item image), WhatsApp queue pehle se;
  payment gateway abhi nahi (membership manual) — saaf gap
- Quality: responsive, accessibility (skip-link, aria, focus), SEO
  (meta/OG/sitemap/robots), speed (koi bhaari library nahi), security
  (honeypot spam check, hashed password/PIN), testing ✓
- Launch: PWA installable, cookie notice, documentation (README + ye file) ✓
- Language: Hinglish UI (audience wahi hai); Devanagari/English switch
  aage ka kaam

## Niche websites research
20 live niche websites fresh search se check ki gayin (search-result text
aadharit; mobile visual rendering unverified, vendor ke number unke daave
hain). iPOS247 ki official site/features/pricing verify nahi hui — uspar
koi daava nahi kiya gaya.

| Site | Link | Public site se seekh | Pricing pattern |
|---|---|---|---|
| Petpooja | https://www.petpooja.com/-2/pricing | India pricing, add-on bundles, baar-baar free demo CTA | Price dikhata hai + demo |
| GoFrugal | https://www.gofrugal.com/restaurant/?ref=common-header | Segment page, feature groups, onboarding steps | India mein price, bahar quote |
| Restroworks | https://www.restroworks.com/restaurant-pos-system/ | Ecosystem map, onboarding/academy | Demo/quote only |
| Zoho Inventory | https://www.zoho.com/in/inventory/pricing-comparison | Pricing comparison, limits, free plan | Poori price + free tier |
| Toast | https://pos.toasttab.com/lp/get-started-1 | Budget tiers, login alag prominent | Starting price + demo |
| Square | https://squareup.com/us/en/campaigns/pos-restaurants | Free/Plus/Premium, fees saaf | Price + fees + trial |
| Lightspeed | https://www.lightspeedhq.com/uk/pos/restaurant/pricing/ | Self-serve demo + expert, extra register price | Starting price |
| Vyapar | https://vyapar.com/pricing | ₹/month equivalent, device plans | Price dikhata hai |
| Marg ERP | https://margcompusoft.com/pos-software-for-pharmacy-shop.html | Edition by business size, renewal saaf | Licence price |
| Odoo POS | https://fandbos.com/guides/odoo-pos-restaurant-review (third-party, official URL search mein nahi aaya) | One app free, plan matrix imaandari se | Price dikhata hai (reported) |
| ERPNext | https://frappe.io/erpnext/pricing | Business model saaf, per-user fee nahi | Hosting price |
| LimeTray | https://limetray.com/en/restaurant-management-solution | Outcome suite, segment pages | India mein demo/quote |
| UrbanPiper | https://findthatsoftware.com/tools/urbanpiper (third-party profile) | Integration story | Quote only |
| SlickPOS | https://www.capterra.com/p/168682/SlickPOS/ (listing) | Chhote outlet ke liye flat plan | Starting price (listings mein) |
| myBillBook | https://mybillbook.in/s/erp-accounting-software/ | Staff/payroll plan mein headline, CA seat | ₹/month price |
| CaptainBiz | https://www.captainbiz.com/service/billing-software-for-merchant/ | 3-step trial, GST trust | Trial + promo price |
| TallyPrime | https://tallysolutions.com/accounting-software/erp/ | Single vs multi-user naam, CA trust | Rental + lifetime price |
| TouchBistro | https://www.touchbistro.com/pricing/ | Software vs hardware bundle, footnote imaandari | Starting price |
| MarketMan | https://www.marketman.com/pricing-for-restaurant-inventory-management-system | Operator size se price, implementation time | Price + demo |
| iPOS247 | https://aadiassociates.com/hotel-restaurant-accounting.html | **Unverified** — official page nahi mila; sirf CSV export ka zikr | Unknown |

### Apnaye gaye patterns
1. Outcome hero + dashboard namuna + 2 CTA (Free Demo / Pricing), mobile
   par sticky CTA bar.
2. Plans business size se (Starter/Growth/Multi-Company), features kaam se
   group kiye. **Price abhi "Custom quote" hai kyunki Boss ne rate tay nahi
   kiya** — research kehta hai starting price dikhana SMB mein behtar hai;
   Boss rate tay kare to pricing page par daal denge.
3. Onboarding strip: Excel load → department banao → kaam shuru.
4. Staff/salary headline feature (zyadaatar POS sites ise chhupate hain).
5. Imaandar FAQ: department=customer, phone par chalega, Excel se shuru,
   multi-company, price.
6. Login header mein alag, demo CTA alag.
7. Nakli number/testimonial bilkul nahi — jo sach hai wahi likha hai.

