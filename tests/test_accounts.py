"""Accounts + CRM/Loyalty + Advanced Reports tests.

Pure maths (GST, coupon, P&L, FIFO, Tally XML, occasions) bina DB ke, aur
route protection ek chhoti test Flask app par (app.py register nahi karta
abhi, isliye blueprint yahin register karke check karte hain — DB connect
kahin nahi hota, require mock hai).
"""
import os
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from flask import Flask

import accounts_crm
from accounts_crm import (ADVANCED_REPORTS, allocate_fifo, build_tally_xml,
                          compute_gst_3b, compute_pl, coupon_discount,
                          gst_breakdown, summarise_gst_slabs,
                          upcoming_occasions)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_app():
    app = Flask(__name__,
                template_folder=os.path.join(ROOT, "templates"),
                static_folder=os.path.join(ROOT, "static"))
    app.secret_key = "test"
    app.register_blueprint(accounts_crm.bp)

    @app.route("/login")
    def login_page():
        return "login"

    return app


class GstTests(unittest.TestCase):
    def test_intra_state_split(self):
        out = gst_breakdown(1000, 18)
        self.assertEqual(out["gst_amount"], Decimal("180.00"))
        self.assertEqual(out["cgst"], Decimal("90.00"))
        self.assertEqual(out["sgst"], Decimal("90.00"))
        self.assertEqual(out["igst"], Decimal("0.00"))
        self.assertEqual(out["total_amount"], Decimal("1180.00"))

    def test_odd_paisa_still_sums_to_gst(self):
        out = gst_breakdown(999, 5)
        self.assertEqual(out["gst_amount"], Decimal("49.95"))
        self.assertEqual(out["cgst"] + out["sgst"], out["gst_amount"])

    def test_inter_state_igst(self):
        out = gst_breakdown(500, 12, inter_state=True)
        self.assertEqual(out["igst"], Decimal("60.00"))
        self.assertEqual(out["cgst"], Decimal("0.00"))

    def test_bad_percent_rejected(self):
        with self.assertRaises(ValueError):
            gst_breakdown(100, 101)
        with self.assertRaises(ValueError):
            gst_breakdown(-5, 18)

    def test_slab_summary_b2b_b2c_grouping(self):
        rows = summarise_gst_slabs([
            {"party_type": "B2C", "tax_percent": 5, "bills": 2,
             "taxable_amount": 1000, "tax_amount": 50, "total_amount": 1050},
            {"party_type": "B2C", "tax_percent": 5, "bills": 1,
             "taxable_amount": 500, "tax_amount": 25, "total_amount": 525},
            {"party_type": "B2B", "tax_percent": 18, "bills": 1,
             "taxable_amount": 2000, "tax_amount": 360, "total_amount": 2360},
            {"party_type": "B2C", "tax_percent": 0, "bills": 3,
             "taxable_amount": 300, "tax_amount": 0, "total_amount": 300},
        ])
        self.assertEqual(len(rows), 3)
        b2b = [r for r in rows if r["party_type"] == "B2B"][0]
        self.assertEqual(b2b["cgst"], Decimal("180.00"))
        b2c5 = [r for r in rows
                if r["party_type"] == "B2C" and r["tax_percent"] == 5][0]
        self.assertEqual(b2c5["bills"], 3)
        self.assertEqual(b2c5["taxable_amount"], Decimal("1500.00"))
        self.assertEqual(b2c5["cgst"] + b2c5["sgst"], Decimal("75.00"))

    def test_gstr3b_net_payable_and_carry_forward(self):
        out = compute_gst_3b(1800, 1200, 10000, 8000)
        self.assertEqual(out["net_payable"], Decimal("600.00"))
        self.assertEqual(out["itc_carry_forward"], Decimal("0.00"))
        out = compute_gst_3b(500, 900)
        self.assertEqual(out["net_payable"], Decimal("0.00"))
        self.assertEqual(out["itc_carry_forward"], Decimal("400.00"))


class CouponTests(unittest.TestCase):
    def base(self, **kw):
        coupon = {"code": "WELCOME10", "discount_type": "PERCENT",
                  "discount_value": 10, "min_bill": 0, "max_discount": 0,
                  "valid_from": None, "valid_to": None,
                  "usage_limit": 0, "used_count": 0, "is_active": True}
        coupon.update(kw)
        return coupon

    def test_percent_with_cap(self):
        out = coupon_discount(self.base(max_discount=50), 1000)
        self.assertTrue(out["valid"])
        self.assertEqual(out["discount"], Decimal("50.00"))
        self.assertEqual(out["final_amount"], Decimal("950.00"))

    def test_percent_without_cap(self):
        out = coupon_discount(self.base(), 450)
        self.assertEqual(out["discount"], Decimal("45.00"))

    def test_flat_never_more_than_bill(self):
        out = coupon_discount(
            self.base(discount_type="FLAT", discount_value=200), 150)
        self.assertEqual(out["discount"], Decimal("150.00"))
        self.assertEqual(out["final_amount"], Decimal("0.00"))

    def test_min_bill_expired_inactive_limit_missing(self):
        self.assertFalse(coupon_discount(self.base(min_bill=500), 499)["valid"])
        self.assertFalse(coupon_discount(
            self.base(valid_to=date(2026, 1, 1)), 1000,
            today=date(2026, 6, 1))["valid"])
        self.assertFalse(coupon_discount(
            self.base(valid_from=date(2026, 12, 1)), 1000,
            today=date(2026, 6, 1))["valid"])
        self.assertFalse(coupon_discount(self.base(is_active=False), 1000)["valid"])
        self.assertFalse(coupon_discount(
            self.base(usage_limit=5, used_count=5), 1000)["valid"])
        self.assertFalse(coupon_discount(None, 1000)["valid"])
        self.assertFalse(coupon_discount(self.base(), 0)["valid"])


class PlAndFifoTests(unittest.TestCase):
    def test_compute_pl(self):
        pl = compute_pl(sale=10000, cogs=3500, expenses=1000,
                        salary_cost=2000, other_income=500, purchase=4000)
        self.assertEqual(pl["gross_profit"], Decimal("6500.00"))
        self.assertEqual(pl["net_profit"], Decimal("4000.00"))
        self.assertEqual(pl["gross_margin_percent"], Decimal("65.00"))
        self.assertEqual(pl["net_margin_percent"], Decimal("40.00"))
        self.assertEqual(pl["food_cost_percent"], Decimal("35.00"))
        # purchase sirf jaankari hai, net mein double minus nahi
        self.assertEqual(pl["purchase"], Decimal("4000.00"))

    def test_compute_pl_zero_sale_no_division_error(self):
        pl = compute_pl(0, 0, 500, 0)
        self.assertEqual(pl["net_profit"], Decimal("-500.00"))
        self.assertEqual(pl["net_margin_percent"], Decimal("0.00"))

    def test_fifo_allocation_and_advance(self):
        grns = [{"id": 1, "due": 1000}, {"id": 2, "due": 500},
                {"id": 3, "due": 0}]
        alloc, advance = allocate_fifo(grns, 1200)
        self.assertEqual(alloc, [{"grn_id": 1, "amount": Decimal("1000.00")},
                                 {"grn_id": 2, "amount": Decimal("200.00")}])
        self.assertEqual(advance, Decimal("0.00"))
        alloc, advance = allocate_fifo(grns, 2000)
        self.assertEqual(advance, Decimal("500.00"))
        with self.assertRaises(ValueError):
            allocate_fifo(grns, 0)


class TallyAndOccasionTests(unittest.TestCase):
    def test_tally_xml_debit_negative_and_escaped(self):
        xml = build_tally_xml([{
            "date": date(2026, 12, 5), "vch_type": "Sales", "number": "B-1",
            "narration": "Sale & test",
            "entries": [{"ledger": "Cash", "debit": 118},
                        {"ledger": "Sales Account", "credit": 100},
                        {"ledger": "Output GST", "credit": 18},
                        {"ledger": "Zero Ledger", "credit": 0}]}])
        self.assertIn("<DATE>20261205</DATE>", xml)
        self.assertIn("<AMOUNT>-118.00</AMOUNT>", xml)
        self.assertIn("<AMOUNT>100.00</AMOUNT>", xml)
        self.assertIn("Sale &amp; test", xml)
        self.assertNotIn("Zero Ledger", xml)

    def test_upcoming_occasions_week_window(self):
        customers = [
            {"id": 1, "name": "Aaj Wala", "birthday": date(1990, 12, 30),
             "anniversary": None},
            {"id": 2, "name": "Kal Wala", "birthday": None,
             "anniversary": date(2015, 12, 31)},
            {"id": 3, "name": "Door Wala", "birthday": date(1990, 2, 10),
             "anniversary": None},
        ]
        out = upcoming_occasions(customers, today=date(2026, 12, 30), days=7)
        self.assertEqual([o["name"] for o in out], ["Aaj Wala", "Kal Wala"])
        self.assertEqual(out[0]["days_left"], 0)
        self.assertEqual(out[1]["occasion"], "Anniversary")


class RouteProtectionTests(unittest.TestCase):
    def setUp(self):
        self.client = make_app().test_client()

    def test_all_routes_redirect_without_login(self):
        paths = [
            "/accounts", "/accounts/expenses", "/accounts/cash-book",
            "/accounts/bank-book", "/accounts/pl", "/accounts/gst",
            "/accounts/tally-export", "/accounts/supplier-ledger",
            "/accounts/supplier-payment", "/accounts/supplier/1",
            "/accounts/customer-ledger", "/accounts/customer/1",
            "/crm", "/crm/coupons", "/crm/loyalty", "/crm/birthdays",
            "/reports/advanced", "/reports/advanced/top-items",
        ]
        with patch.object(accounts_crm, "require", return_value=None):
            for path in paths:
                resp = self.client.get(path)
                self.assertIn(resp.status_code, (301, 302), path)
                self.assertIn("/login", resp.headers["Location"], path)

    def test_coupon_validate_401_json_without_login(self):
        with patch.object(accounts_crm, "require", return_value=None):
            resp = self.client.post("/crm/coupon/validate",
                                    json={"code": "X", "bill_amount": 100})
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(resp.get_json()["valid"])

    def test_unknown_advanced_report_404(self):
        with patch.object(accounts_crm, "require", return_value=None):
            resp = self.client.get("/reports/advanced/nope")
        self.assertEqual(resp.status_code, 404)

    def test_advanced_reports_all_present(self):
        for key in ("hourly-sale", "category-sale", "top-items", "slow-movers",
                    "department-consumption", "food-cost", "wastage-percent",
                    "supplier-due", "customer-due", "staff-cost",
                    "payment-mode-summary", "table-sale", "kot-status",
                    "discount-report"):
            self.assertIn(key, ADVANCED_REPORTS)

    def test_module_switch_passed_to_require(self):
        # Har section apna module switch check karta hai
        seen = []

        def fake_require(roles=None, perm=None, module=None):
            seen.append(module)
            return None

        with patch.object(accounts_crm, "require", side_effect=fake_require):
            self.client.get("/accounts/expenses")
            self.client.get("/crm/coupons")
            self.client.get("/reports/advanced")
        self.assertEqual(seen, ["accounts", "crm_loyalty", "analytics_reports"])


if __name__ == "__main__":
    unittest.main()
