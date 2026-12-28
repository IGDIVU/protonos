import unittest
from unittest.mock import patch

from app import app


class StoreDashboardTests(unittest.TestCase):
    def test_store_login_gets_card_dashboard_with_a_single_indent_entry(self):
        user = {"role": "store", "full_name": "Store User", "user_id": "store"}
        with patch("app.current_user", return_value=user):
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


if __name__ == "__main__":
    unittest.main()
