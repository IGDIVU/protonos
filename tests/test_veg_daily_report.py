import json
import re
import unittest
from decimal import Decimal
from unittest.mock import patch

import app as app_module


class ReportCursor:
    def __init__(self):
        self.rows = []
        self.queries = []

    def execute(self, query, params):
        self.queries.append((query, params))
        if "SELECT DISTINCT d.id, d.name" in query:
            self.rows = [(1, "PANTRY"), (2, "TANDOOR")]
        elif "SUM(ii.qty)" in query:
            self.rows = [
                (10, "Tomato", "KG", 1, Decimal("2.50")),
                (10, "Tomato", "KG", 2, Decimal("1.00")),
                (11, "Mint", "BUNCH", 1, Decimal("2")),
            ]
        else:
            raise AssertionError(f"Unexpected report query: {query}")

    def fetchall(self):
        return self.rows

    def close(self):
        pass


class ReportConnection:
    def __init__(self):
        self.report_cursor = ReportCursor()

    def cursor(self):
        return self.report_cursor

    def close(self):
        pass


class VegDailyReportTests(unittest.TestCase):
    def test_report_groups_requested_quantities_by_department(self):
        connection = ReportConnection()
        with (
            patch.object(
                app_module,
                "current_user",
                return_value={"id": 5, "company_id": 7, "role": "store"},
            ),
            patch.object(app_module, "get_db", return_value=connection),
        ):
            response = app_module.app.test_client().get("/veg/report?date=2026-04-11")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("PANTRY", html)
        self.assertIn("TANDOOR", html)
        self.assertIn("Download JPG", html)
        self.assertIn("Print / Save PDF", html)
        report_json = re.search(r"const REPORT = (.*);", html).group(1)
        report = json.loads(report_json)
        self.assertEqual(report["date"], "2026-04-11")
        tomato = next(row for row in report["rows"] if row["name"] == "Tomato")
        self.assertEqual(tomato, {
            "name": "Tomato",
            "unit": "KG",
            "quantities": {"1": "2.5", "2": "1"},
            "total": "3.5",
        })
        query, params = connection.report_cursor.queries[1]
        self.assertIn("SUM(ii.qty)", query)
        self.assertNotIn("approved_qty", query)
        self.assertNotIn("issued_qty", query)
        self.assertEqual(params, (7, app_module.date(2026, 4, 11)))

    def test_invalid_date_is_rejected(self):
        with (
            patch.object(
                app_module,
                "current_user",
                return_value={"id": 5, "company_id": 7, "role": "store"},
            ),
            patch.object(app_module, "get_db") as get_db,
        ):
            response = app_module.app.test_client().get("/veg/report?date=not-a-date")

        self.assertEqual(response.status_code, 400)
        get_db.assert_not_called()


if __name__ == "__main__":
    unittest.main()
