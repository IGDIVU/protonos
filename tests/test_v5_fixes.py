import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost/x")

from pin_auth import (MAX_FAILURES, lock_remaining_seconds, pin_problem,
                      set_user_pin, valid_pin_format)
from retail import stock_shortages
from ui_helpers import friendly_error


class PinFormatTests(unittest.TestCase):
    def test_valid_pin(self):
        self.assertTrue(valid_pin_format("4821"))
        self.assertIsNone(pin_problem("4821"))

    def test_invalid_pin(self):
        for bad in ("123", "12345", "abcd", "", None):
            self.assertFalse(valid_pin_format(bad))
            self.assertIsNotNone(pin_problem(bad))

    def test_weak_pin_rejected(self):
        self.assertIsNotNone(pin_problem("1234"))
        self.assertIsNotNone(pin_problem("0000"))


class PinLockoutTests(unittest.TestCase):
    def test_no_lock_below_limit(self):
        now = datetime.now(timezone.utc)
        failures = [now - timedelta(minutes=1)] * (MAX_FAILURES - 1)
        self.assertEqual(lock_remaining_seconds(failures, now), 0)

    def test_lock_after_limit(self):
        now = datetime.now(timezone.utc)
        failures = [now - timedelta(minutes=2)] * MAX_FAILURES
        remaining = lock_remaining_seconds(failures, now)
        self.assertGreater(remaining, 0)
        self.assertLessEqual(remaining, 15 * 60)

    def test_old_failures_expire(self):
        now = datetime.now(timezone.utc)
        failures = [now - timedelta(minutes=30)] * (MAX_FAILURES + 5)
        self.assertEqual(lock_remaining_seconds(failures, now), 0)


class PinUniqueTests(unittest.TestCase):
    def _cursor(self, existing):
        calls = []

        class Cursor:
            rowcount = 1

            def execute(self, query, params=None):
                calls.append((query, params))
                self._q = query

            def fetchall(self):
                return existing

        return Cursor(), calls

    def test_duplicate_pin_in_company_rejected(self):
        from werkzeug.security import generate_password_hash
        cur, _ = self._cursor([(99, generate_password_hash("4821"))])
        with self.assertRaises(ValueError):
            set_user_pin(cur, company_id=1, user_pk=5, pin="4821")

    def test_own_pin_allowed_and_hashed(self):
        from werkzeug.security import generate_password_hash
        cur, calls = self._cursor([(5, generate_password_hash("4821"))])
        set_user_pin(cur, company_id=1, user_pk=5, pin="4821")
        update = [c for c in calls if "UPDATE users SET pin_hash" in c[0]]
        self.assertEqual(len(update), 1)
        self.assertNotIn("4821", str(update[0][1][0]))


class FriendlyErrorTests(unittest.TestCase):
    def test_duplicate_admin_raw_error_hidden(self):
        raw = Exception(
            'duplicate key value violates unique constraint '
            '"users_user_id_key" DETAIL: Key (user_id)=(admin) already exists.')
        msg = friendly_error(raw)
        self.assertNotIn("duplicate key", msg)
        self.assertNotIn("DETAIL", msg)
        self.assertIn("company", msg)

    def test_company_code_duplicate(self):
        msg = friendly_error(Exception(
            'duplicate key value violates unique constraint '
            '"companies_code_key"'))
        self.assertIn("Company Code", msg)

    def test_validation_message_kept(self):
        self.assertEqual(friendly_error(ValueError("Qty zero nahi")),
                         "Qty zero nahi")


class StockShortageTests(unittest.TestCase):
    def test_shortage_detected(self):
        lines = [{"item_id": 1, "qty": "5"}, {"item_id": 2, "qty": "2"}]
        out = stock_shortages(lines, {1: 3, 2: 10}, {1: "Atta", 2: "Rice"})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["name"], "Atta")
        self.assertEqual(out[0]["short"], Decimal("2"))

    def test_same_item_lines_aggregate(self):
        lines = [{"item_id": 1, "qty": "2"}, {"item_id": 1, "qty": "2"}]
        out = stock_shortages(lines, {1: 3})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["qty"], Decimal("4"))

    def test_enough_stock_no_shortage(self):
        self.assertEqual(stock_shortages([{"item_id": 1, "qty": "2"}], {1: 5}), [])


class RouteSmokeTests(unittest.TestCase):
    def test_pin_login_page_opens(self):
        from app import app
        resp = app.test_client().get("/login/pin")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"pin-pad", resp.data)
        self.assertIn("Company".encode(), resp.data)

    def test_login_page_has_pin_option(self):
        from app import app
        resp = app.test_client().get("/login")
        self.assertIn(b"/login/pin", resp.data)

    def test_settings_help_about_require_login(self):
        from app import app
        client = app.test_client()
        self.assertEqual(client.get("/settings").status_code, 302)
        self.assertEqual(client.get("/help").status_code, 302)
        self.assertEqual(client.get("/about").status_code, 200)

    def test_sale_requires_login(self):
        from app import app
        self.assertEqual(app.test_client().get("/store/sale").status_code, 302)

    def test_store_dashboard_top_tools(self):
        from app import app
        user = {"id": 1, "user_id": "store", "full_name": "Store",
                "role": "store", "company_id": 1}
        with patch("app.current_user", return_value=user), \
             patch("app.finalize_due_veg_orders"):
            resp = app.test_client().get("/home")
        self.assertEqual(resp.status_code, 200)
        for marker in (b"top-tools", b"/store/transfer", b"/store/grn/new",
                       b"/reports", b"/store/stock", b"/settings",
                       b"/help", b"bottom-nav"):
            self.assertIn(marker, resp.data)

    def test_sale_page_live_stock_and_pending(self):
        from app import app
        user = {"id": 1, "user_id": "store", "full_name": "Store",
                "role": "store", "company_id": 1}
        items = [{"id": 7, "name": "Atta", "unit": "kg", "category": "Store",
                  "selling_price": 40, "purchase_price": 30, "gst_percent": 5,
                  "stock": 12, "reorder_min": 2, "barcode": None}]
        pendings = [{"id": 45, "date": "2026-12-30", "status": "PENDING",
                     "dept": "Main Kitchen", "total": 100, "by": "Kitchen",
                     "items": "Atta x2"}]

        class Cursor:
            def execute(self, query, params=None):
                self._q = query

            def fetchall(self):
                return []

            def fetchone(self):
                return (1, 'TRF-00001')

            def close(self):
                pass

        class Conn:
            def cursor(self):
                return Cursor()

            def close(self):
                pass

        with patch("retail.current_user", return_value=user), \
             patch("retail.get_db", return_value=Conn()), \
             patch("retail.store_items", return_value=items), \
             patch("retail.pending_indents", return_value=pendings):
            resp = app.test_client().get("/store/transfer")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"data-item-picker", resp.data)
        self.assertIn(b"live-stock", resp.data)
        self.assertIn("Pending Indents".encode(), resp.data)
        self.assertIn(b"/store/transfer/indent/45/issue", resp.data)
        self.assertIn("Main Kitchen".encode(), resp.data)

    def test_all_templates_have_theme(self):
        import glob
        for fn in glob.glob("templates/*.html"):
            if "/_" in fn:
                continue  # partial (menubar) — theme parent page se aata hai
            body = open(fn).read()
            # Jo template base extend karta hai, theme base se aata hai
            ok = "theme.js" in body or "extends" in body
            self.assertTrue(ok, fn)

    def test_migration_v5_companywise_unique(self):
        src = open("db.py").read()
        self.assertIn("users_company_user_unique", src)
        self.assertIn("pin_hash", src)
        self.assertIn("pin_login_attempts", src)
        self.assertIn("DROP CONSTRAINT", src)


if __name__ == "__main__":
    unittest.main()
