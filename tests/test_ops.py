"""OPS module tests — Code128, split bill maths, route protection.

DB nahi chahiye: pure functions + bina-login route protection check hota hai
(parent app.py mein blueprint register karega, yahan test app banaya hai).
"""
import unittest
from decimal import Decimal
from unittest.mock import patch

from flask import Flask

import ops
from ops import (CODE128_PATTERNS, bp, calculate_totals, code128_encode,
                 code128_svg, split_bill_totals, suggested_po_qty)


def make_app():
    app = Flask(__name__, template_folder="../templates",
                static_folder="../static")
    app.secret_key = "test"
    app.register_blueprint(bp)

    @app.route("/login")
    def login_page():
        return "login"

    @app.route("/home")
    def home():
        return "home"

    return app


class Code128Tests(unittest.TestCase):
    def test_pattern_table_complete_and_valid(self):
        self.assertEqual(len(CODE128_PATTERNS), 107)
        for value, pattern in enumerate(CODE128_PATTERNS):
            total = sum(int(d) for d in pattern)
            if value == 106:  # stop pattern
                self.assertEqual(total, 13)
                self.assertEqual(len(pattern), 7)
            else:
                self.assertEqual(total, 11, f"value {value}")
                self.assertEqual(len(pattern), 6, f"value {value}")

    def test_digit_pairs_use_subset_c(self):
        # Start C (105), pairs 12/34/56, checksum, stop (106)
        # checksum = (105 + 1*12 + 2*34 + 3*56) % 103 = 353 % 103 = 44
        self.assertEqual(code128_encode("123456"),
                         [105, 12, 34, 56, 44, 106])

    def test_text_uses_subset_b(self):
        # Start B (104), 'A' = 65-32 = 33, checksum (104+33)%103 = 34
        self.assertEqual(code128_encode("A"), [104, 33, 34, 106])

    def test_mixed_text_switches_to_c_for_digit_run(self):
        values = code128_encode("ITEM000123")
        self.assertEqual(values[0], 104)   # Start B
        self.assertIn(99, values)          # Code C switch
        self.assertEqual(values[-1], 106)  # Stop
        # Checksum dobara gin kar verify karo
        checksum = (values[0] + sum(i * v for i, v in
                                     enumerate(values[1:-2], 1))) % 103
        self.assertEqual(values[-2], checksum)

    def test_odd_digit_run(self):
        # Start C se 12/34 pairs, aakhri digit ke liye Code B (100) switch
        values = code128_encode("12345")
        self.assertEqual(values[0], 105)
        self.assertIn(100, values)
        checksum = (values[0] + sum(i * v for i, v in
                                     enumerate(values[1:-2], 1))) % 103
        self.assertEqual(values[-2], checksum)

    def test_rejects_empty_and_non_ascii(self):
        with self.assertRaises(ValueError):
            code128_encode("")
        with self.assertRaises(ValueError):
            code128_encode("चाय")

    def test_svg_has_quiet_zone_and_bars(self):
        svg = code128_svg("ITEM000001")
        self.assertIn("<svg", svg)
        self.assertIn('fill="#fff"', svg)
        self.assertIn('fill="#000"', svg)
        # Pehla bar quiet zone (10 modules * 2px) ke baad shuru hota hai
        self.assertIn('x="20"', svg)


class SplitBillTests(unittest.TestCase):
    LINES = [
        {"id": 1, "qty": "2", "rate": "100", "discount_percent": "10",
         "tax_percent": "5"},    # 200-20=180 +9 GST = 189
        {"id": 2, "qty": "1", "rate": "50", "discount_percent": "0",
         "tax_percent": "0"},    # 50
        {"id": 3, "qty": "3", "rate": "30", "discount_percent": "0",
         "tax_percent": "0"},    # 90
    ]

    def test_split_totals(self):
        remaining, split = split_bill_totals(self.LINES, [2, 3])
        self.assertEqual(split["gross_amount"], Decimal("140.00"))
        self.assertEqual(split["total_amount"], Decimal("140.00"))
        self.assertEqual(remaining["gross_amount"], Decimal("200.00"))
        self.assertEqual(remaining["discount_amount"], Decimal("20.00"))
        self.assertEqual(remaining["gst_amount"], Decimal("9.00"))
        self.assertEqual(remaining["total_amount"], Decimal("189.00"))
        # Dono hisse milakar asal bill ke barabar (round-off alag ho sakta hai)
        whole = calculate_totals(self.LINES)
        self.assertEqual(remaining["gross_amount"] + split["gross_amount"],
                         whole["gross_amount"])

    def test_split_rejects_empty_all_and_foreign(self):
        with self.assertRaises(ValueError):
            split_bill_totals(self.LINES, [])
        with self.assertRaises(ValueError):
            split_bill_totals(self.LINES, [1, 2, 3])
        with self.assertRaises(ValueError):
            split_bill_totals(self.LINES, [99])

    def test_suggested_po_qty(self):
        # stock 2, min 10, max 50 -> 48 chahiye
        self.assertEqual(suggested_po_qty(2, 10, 50, 30), Decimal("48"))
        # max nahi hai to 30 din usage target
        self.assertEqual(suggested_po_qty(5, 10, 0, 40), Decimal("35"))
        # stock kaafi hai
        self.assertEqual(suggested_po_qty(60, 10, 50, 30), Decimal("0"))


class OpsRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.client = self.app.test_client()

    def test_all_spec_routes_registered(self):
        rules = {(r.rule, tuple(sorted(r.methods - {"HEAD", "OPTIONS"})))
                 for r in self.app.url_map.iter_rules()}
        expected = [
            ("/ops/tables", ("GET", "POST")),
            ("/ops/kot", ("GET", "POST")),
            ("/ops/kot/<int:kot_id>/status", ("POST",)),
            ("/ops/kot/<int:kot_id>/bill", ("POST",)),
            ("/ops/billing", ("GET",)),
            ("/ops/bill/<int:bill_id>/split", ("POST",)),
            ("/ops/bill/<int:bill_id>/merge", ("POST",)),
            ("/ops/bill/<int:bill_id>/payment", ("POST",)),
            ("/ops/bill/<int:bill_id>/discount-approval", ("POST",)),
            ("/ops/session", ("GET", "POST")),
            ("/ops/po", ("GET", "POST")),
            ("/ops/po/<int:po_id>", ("GET",)),
            ("/ops/po/<int:po_id>/receive", ("POST",)),
            ("/ops/po/suggest", ("GET", "POST")),
            ("/ops/godowns", ("GET", "POST")),
            ("/ops/godown-stock", ("GET",)),
            ("/ops/transfer", ("GET", "POST")),
            ("/ops/stock-audit", ("GET", "POST")),
            ("/ops/approvals", ("GET",)),
            ("/ops/approvals/<int:approval_id>/decide", ("POST",)),
            ("/ops/barcode/<int:item_id>", ("GET",)),
        ]
        for rule in expected:
            self.assertIn(rule, rules)

    def test_routes_require_login(self):
        # Bina session ke har OPS page login par bhejta hai (DB touch nahi hota)
        for path in ("/ops/tables", "/ops/kot", "/ops/billing", "/ops/session",
                     "/ops/po", "/ops/po/suggest", "/ops/godowns",
                     "/ops/godown-stock", "/ops/stock-audit", "/ops/approvals",
                     "/ops/barcode/1"):
            response = self.client.get(path)
            self.assertIn(response.status_code, (301, 302), path)
            self.assertIn("/login", response.headers["Location"], path)

    def test_post_routes_require_login(self):
        for path in ("/ops/kot/1/status", "/ops/kot/1/bill",
                     "/ops/bill/1/split", "/ops/bill/1/merge",
                     "/ops/bill/1/payment", "/ops/bill/1/discount-approval",
                     "/ops/po/1/receive", "/ops/transfer",
                     "/ops/approvals/1/decide"):
            response = self.client.post(path, data={})
            self.assertIn(response.status_code, (301, 302), path)

    def test_module_off_or_wrong_role_redirects(self):
        # require() None de (module band / role galat) to page nahi khulta
        with patch.object(ops, "require", return_value=None):
            response = self.client.get("/ops/tables")
        self.assertIn(response.status_code, (301, 302))

    def test_templates_compile(self):
        import glob
        import os
        names = sorted(os.path.basename(p) for p in
                       glob.glob(os.path.join(os.path.dirname(__file__),
                                              "..", "templates", "ops_*.html")))
        self.assertGreaterEqual(len(names), 12)
        for name in names:
            self.app.jinja_env.get_template(name)  # syntax error par fail


if __name__ == "__main__":
    unittest.main()
