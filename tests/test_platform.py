import unittest
from datetime import date, timedelta
from unittest.mock import patch

from platform_admin import HIDDEN_FEATURES, company_access_error
from retail import REPORTS, unified_doc_totals


class CompanyAccessTests(unittest.TestCase):
    def test_active_company_no_error(self):
        self.assertIsNone(company_access_error({"is_blocked": False, "membership_end": None}))

    def test_blocked_company(self):
        self.assertIn("blocked", company_access_error({"is_blocked": True}))

    def test_expired_membership(self):
        past = (date.today() - timedelta(days=1)).isoformat()
        self.assertIn("Membership", company_access_error(
            {"is_blocked": False, "membership_end": past}))

    def test_future_membership_ok(self):
        future = (date.today() + timedelta(days=30)).isoformat()
        self.assertIsNone(company_access_error(
            {"is_blocked": False, "membership_end": future}))


class UnifiedDocTests(unittest.TestCase):
    def test_totals(self):
        lines, total = unified_doc_totals(
            [{"item_id": 1, "qty": "2", "rate": "50"},
             {"item_id": 2, "qty": "3", "rate": "10.50"}])
        self.assertEqual(str(total), "131.50")
        self.assertEqual(str(lines[0]["amount"]), "100.00")

    def test_zero_qty_rejected(self):
        with self.assertRaises(ValueError):
            unified_doc_totals([{"item_id": 1, "qty": "0", "rate": "5"}])


class ReportsAndFeaturesTests(unittest.TestCase):
    def test_boss_reports_present(self):
        for key in ("current-stock", "date-wise-stock", "item-list-price",
                    "item-sale-dept", "item-purchase-supplier", "item-sale-overall"):
            self.assertIn(key, REPORTS)

    def test_hidden_features_count(self):
        self.assertGreaterEqual(len(HIDDEN_FEATURES), 8)


class RouteProtectionTests(unittest.TestCase):
    def test_master_dashboard_redirects_without_login(self):
        from app import app
        resp = app.test_client().get("/master")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/master/login", resp.headers["Location"])

    def test_unified_redirects_without_login(self):
        from app import app
        with patch("retail.current_user", return_value=None):
            resp = app.test_client().get("/store/unified")
        self.assertEqual(resp.status_code, 302)

    def test_hidden_feature_404_when_off(self):
        from app import app
        user = {"id": 1, "user_id": "store", "full_name": "S",
                "role": "store", "company_id": 1}
        with patch("retail.current_user", return_value=user), \
             patch("retail._feature_or_404", return_value=False):
            resp = app.test_client().get("/features/recipe_costing")
        self.assertEqual(resp.status_code, 404)


if __name__ == "__main__":
    unittest.main()


class MasterAutoCreateTests(unittest.TestCase):
    """Render free plan: env vars se pehla master khud bane, duplicate na bane."""

    def _fake_db(self, existing_count):
        calls = []

        class Cursor:
            rowcount = 1
            def execute(self, query, params=None):
                calls.append((query, params))
            def fetchone(self):
                return (existing_count,)
            def close(self):
                pass

        class Conn:
            def cursor(self):
                return Cursor()
            def commit(self):
                pass
            def close(self):
                pass
        return (lambda: Conn()), calls

    def test_creates_master_when_none_exists(self):
        import os
        from platform_admin import ensure_master_from_env
        get_db_fn, calls = self._fake_db(0)
        with patch.dict(os.environ, {"MASTER_ADMIN_USER": "boss",
                                     "MASTER_ADMIN_PASSWORD": "strong-pass-123"}):
            self.assertTrue(ensure_master_from_env(get_db_fn))
        insert = [c for c in calls if "INSERT INTO master_admins" in c[0]]
        self.assertEqual(len(insert), 1)
        # password hash hokar gaya, plain kabhi nahi
        self.assertNotIn("strong-pass-123", str(insert[0][1]))

    def test_no_duplicate_when_master_exists(self):
        import os
        from platform_admin import ensure_master_from_env
        get_db_fn, calls = self._fake_db(1)
        with patch.dict(os.environ, {"MASTER_ADMIN_USER": "boss",
                                     "MASTER_ADMIN_PASSWORD": "strong-pass-123"}):
            self.assertFalse(ensure_master_from_env(get_db_fn))
        self.assertFalse([c for c in calls if "INSERT" in c[0]])

    def test_no_env_no_create(self):
        import os
        from platform_admin import ensure_master_from_env
        get_db_fn, calls = self._fake_db(0)
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(ensure_master_from_env(get_db_fn))
        self.assertEqual(calls, [])


class SingleFlowPageTests(unittest.TestCase):
    def test_unified_template_has_no_type_selector(self):
        html = open("templates/retail_unified.html").read()
        self.assertNotIn("doc_type", html)
        self.assertNotIn("Direct Sale", html)
        self.assertNotIn("Stock Transfer", html)
        self.assertIn("turant_issue", html)
        self.assertIn("Indent / Issue", html)

    def test_login_page_has_master_link(self):
        html = open("templates/login.html").read()
        self.assertIn("/master/login", html)
