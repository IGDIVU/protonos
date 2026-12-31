import unittest
from decimal import Decimal
from unittest.mock import patch

from retail import (REPORTS, calculate_bill_totals, landed_cost,
                    margin_percent, parse_lines)
from app import app


class RetailMathTests(unittest.TestCase):
    def test_bill_totals_discount_gst_roundoff(self):
        totals = calculate_bill_totals([
            {"item_id": 1, "qty": "2", "rate": "100",
             "discount_percent": "10", "tax_percent": "18"},
            {"item_id": 2, "qty": "1", "rate": "49",
             "discount_percent": "0", "tax_percent": "0"},
        ])
        # line1: 200-20=180 +18% GST 32.40 = 212.40 ; line2: 49 ; total 261.40 -> 261
        self.assertEqual(totals["gross_amount"], Decimal("249.00"))
        self.assertEqual(totals["discount_amount"], Decimal("20.00"))
        self.assertEqual(totals["gst_amount"], Decimal("32.40"))
        self.assertEqual(totals["total_amount"], Decimal("261.00"))
        self.assertEqual(totals["round_off"], Decimal("-0.40"))

    def test_bill_totals_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            calculate_bill_totals([{"qty": "0", "rate": "10"}])
        with self.assertRaises(ValueError):
            calculate_bill_totals([{"qty": "1", "rate": "-5"}])
        with self.assertRaises(ValueError):
            calculate_bill_totals([{"qty": "1", "rate": "10", "tax_percent": "101"}])

    def test_landed_cost_and_margin(self):
        # 10 paid + 2 free at Rs.120 -> landed 100/unit
        self.assertEqual(landed_cost(120, 10, 2), Decimal("100.00"))
        self.assertEqual(margin_percent(200, 100), Decimal("50.00"))
        self.assertEqual(margin_percent(0, 100), Decimal("0"))

    def test_parse_lines_skips_blank_rows(self):
        class Form:
            def getlist(self, name):
                return {"item_id": ["1", "", "2"], "qty": ["2", "1", "3"],
                        "rate": ["10", "0", "20"], "discount_percent": ["0"] * 3,
                        "tax_percent": ["5"] * 3}[name]
        lines = parse_lines(Form())
        self.assertEqual([l["item_id"] for l in lines], [1, 2])

    def test_reports_registered(self):
        for key in ("purchase-register", "sales-register", "current-stock",
                    "gst-summary", "margin", "expiry-stock", "audit"):
            self.assertIn(key, REPORTS)


class RetailRouteTests(unittest.TestCase):
    def test_billing_requires_login(self):
        response = app.test_client().get("/billing")
        self.assertIn(response.status_code, (301, 302))

    def test_masters_home_for_store_user(self):
        # Gehri master setting store ko band, admin ko khuli;
        # Customer Master alag se kahin nahi
        store = {"id": 1, "role": "store", "full_name": "Store",
                 "user_id": "store", "company_id": 1}
        with patch("retail.current_user", return_value=store):
            response = app.test_client().get("/masters")
        self.assertIn(response.status_code, (301, 302, 403))
        admin = {"id": 1, "role": "admin", "full_name": "Admin",
                 "user_id": "admin", "company_id": 1}
        with patch("retail.current_user", return_value=admin):
            response = app.test_client().get("/masters")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"Customer Master", response.data)

    def test_unknown_master_and_report_404(self):
        user = {"id": 1, "role": "store", "full_name": "Store",
                "user_id": "store", "company_id": 1}
        with patch("retail.current_user", return_value=user):
            self.assertEqual(app.test_client().get("/masters/nope").status_code, 404)
            self.assertEqual(app.test_client().get("/reports/nope").status_code, 404)


if __name__ == "__main__":
    unittest.main()
