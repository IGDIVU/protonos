import unittest
from unittest.mock import patch
from datetime import date, timedelta
from flask import render_template

from app import app, can_edit_indent


class StoreDashboardTests(unittest.TestCase):
    def test_store_login_gets_card_dashboard_with_a_single_indent_entry(self):
        user = {"role": "store", "full_name": "Store User", "user_id": "store", "company_id": 1}
        with patch("app.current_user", return_value=user), patch("app.finalize_due_veg_orders"):
            response = app.test_client().get("/home")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Store Dashboard", response.data)
        self.assertIn(b'href="/store/indent"', response.data)
        self.assertIn(b'href="/store/reports"', response.data)
        self.assertNotIn(b'id="typeTabs"', response.data)

    def test_store_indent_page_keeps_selected_date_and_department(self):
        class Cursor:
            def execute(self, query, params):
                pass

            def fetchall(self):
                return [(7, "Kitchen")]

            def fetchone(self):
                return None

            def close(self):
                pass

        class Connection:
            def cursor(self):
                return Cursor()

            def close(self):
                pass

        user = {"role": "store", "company_id": 1}
        with patch("app.current_user", return_value=user), patch("app.get_db", return_value=Connection()):
            response = app.test_client().get("/store/indent?date=2025-04-15&dept=7")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"2025-04-15", response.data)
        self.assertIn(b"Kitchen", response.data)
        self.assertIn(b"dept=7", response.data)

    def test_store_can_edit_auto_approved_veg_order_on_delivery_date(self):
        allowed = can_edit_indent(
            {"role": "store"},
            {"status": "FINAL", "indent_type": "VEG", "indent_date": date.today().isoformat()},
        )
        blocked = can_edit_indent(
            {"role": "store"},
            {"status": "FINAL", "indent_type": "VEG",
             "indent_date": (date.today() + timedelta(days=1)).isoformat()},
        )

        self.assertTrue(allowed)
        self.assertFalse(blocked)

    def test_veg_dashboard_has_veg_and_store_order_cards(self):
        with app.test_request_context("/home"):
            html = render_template(
                "veg_home.html",
                user_name="Veg Manager",
                role="veg",
                departments=[{"id": 4, "name": "Kitchen"}],
                today=(date.today() + timedelta(days=1)).isoformat(),
            )

        self.assertIn("Veg Order", html)
        self.assertIn("Store Order", html)
        self.assertIn("/indent/new?type=STORE", html)
        self.assertNotIn("Veg Issue", html)


if __name__ == "__main__":
    unittest.main()
