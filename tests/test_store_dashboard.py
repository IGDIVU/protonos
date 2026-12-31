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
        # Indent alag entry nahi — ek hi Stock Transfer (Issue) entry
        self.assertNotIn(b'href="/store/indent"', response.data)
        self.assertEqual(response.data.count(b'href="/store/transfer"'), 1)
        # Gehri setting store dashboard par nahi
        for deep in (b"/masters-pro/areas", b"/staff", b"/accounts",
                     b"/admin/users", b"/ops/approvals"):
            self.assertNotIn(deep, response.data)
        self.assertIn(b'href="/store/reports"', response.data)
        self.assertIn(b'href="/masters-pro/items"', response.data)
        self.assertIn(b'href="/store/orders"', response.data)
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

        # Duplicate entry point merge: seedha Stock Transfer (Issue) par
        self.assertIn(response.status_code, (301, 302))
        self.assertIn("/store/transfer", response.headers["Location"])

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

    def test_store_orders_page_has_both_order_options(self):
        with app.test_request_context("/store/orders"):
            html = render_template(
                "store_orders.html",
                departments=[{"id": 4, "name": "Kitchen"}],
                department_id=4,
                selected_date=(date.today() + timedelta(days=1)).isoformat(),
            )

        self.assertIn("Veg Order", html)
        self.assertIn("Store Order", html)
        self.assertIn("/indent/veg?dept=", html)
        self.assertIn("/indent/new?type=STORE", html)
        self.assertIn("Order Totals", html)

    def test_item_master_template_supports_quick_and_bulk_add(self):
        with app.test_request_context("/admin/items"):
            html = render_template(
                "admin_items.html",
                items=[{"id": 1, "name": "Rice", "item_type": "STORE", "category": "Grocery",
                        "unit": "KG", "icon_url": None, "is_active": True}],
            )

        self.assertIn("Quick Add", html)
        self.assertIn("Bulk Add", html)
        self.assertIn("Add All", html)
        self.assertIn("Rice", html)

    def test_item_delete_falls_back_to_deactivation_when_in_use(self):
        class Cursor:
            rowcount = 1

            def __init__(self):
                self.calls = []

            def execute(self, query, params=None):
                self.calls.append((query, params))
                if "SELECT id FROM items" in query:
                    return None
                if "DELETE FROM items" in query:
                    raise Exception("foreign key constraint")

            def fetchone(self):
                return (12,)

            def close(self):
                pass

        class Connection:
            def __init__(self):
                self.committed = False

            def cursor(self):
                return Cursor()

            def commit(self):
                self.committed = True

            def rollback(self):
                pass

            def close(self):
                pass

        user = {"role": "admin", "company_id": 1, "id": 1}
        conn = Connection()
        with app.test_request_context("/admin/items/delete/12", method="POST"), \
                patch("app.current_user", return_value=user), patch("app.get_db", return_value=conn):
            response = app.full_dispatch_request()

        self.assertEqual(response.status_code, 302)


if __name__ == "__main__":
    unittest.main()
