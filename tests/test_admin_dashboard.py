import unittest
from unittest.mock import patch

from app import app


class AdminDashboardTests(unittest.TestCase):
    def test_admin_home_is_management_dashboard_without_indent_punch(self):
        user = {"id": 1, "role": "admin", "full_name": "Admin User",
                "user_id": "admin", "company_id": 1}
        summary = {"today_sale": 1200, "today_purchase": 800,
                   "stock_value": 5000, "low_stock": 2,
                   "pending_indents": 3, "users": 4, "departments": 5}
        with patch("app.current_user", return_value=user), \
                patch("app._admin_summary", return_value=summary):
            response = app.test_client().get("/home")

        self.assertEqual(response.status_code, 200)
        body = response.data.decode()
        self.assertIn("Admin Dashboard", body)
        self.assertIn("Today's Stock Transfer (Issue)", body)
        self.assertIn("Pending Requests", body)
        self.assertIn('href="/admin/users"', body)
        # Department (Customer) ek hi entry — duplicate card nahi
        self.assertEqual(body.count('href="/masters-pro/departments"'), 1)
        self.assertNotIn('href="/admin/departments"', body)
        self.assertIn('href="/reports"', body)
        self.assertIn('href="/store/transfer"', body)
        # Indent punch karna admin ka kaam nahi — page par nahi hona chahiye
        self.assertNotIn("newIndentBtn", body)
        self.assertNotIn("/indent/new", body)
        self.assertNotIn("Store Request", body)
        self.assertNotIn("Veg Order", body)

    def test_kitchen_home_still_gets_indent_page(self):
        user = {"id": 2, "role": "kitchen", "full_name": "Kitchen User",
                "user_id": "kitchen", "company_id": 1}

        class Cursor:
            def execute(self, query, params=None):
                self.query = query

            def fetchall(self):
                return [(1, "Kitchen"), (2, "Store")]

            def fetchone(self):
                return (2,)

            def close(self):
                pass

        class Connection:
            def cursor(self):
                return Cursor()

            def close(self):
                pass

        with patch("app.current_user", return_value=user), \
                patch("app.get_db", return_value=Connection()), \
                patch("app.user_perms", return_value=set()):
            response = app.test_client().get("/home")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Store Request", response.data)


if __name__ == "__main__":
    unittest.main()
