"""Staff module tests: salary calculation (pure) + route protection.

DB/Neon ko haath nahi lagta — calculation pure function hai aur bina login
require() session check par hi redirect kar deta hai.
"""
import unittest
from decimal import Decimal
from pathlib import Path

from flask import Flask, render_template

from staff import attendance_percent, bp as staff_bp, calculate_salary

ROOT = Path(__file__).resolve().parent.parent


def make_app():
    app = Flask(__name__, template_folder=str(ROOT / "templates"),
                static_folder=str(ROOT / "static"))
    app.secret_key = "test"
    app.register_blueprint(staff_bp)

    @app.route("/login")
    def login_page():
        return "login"

    return app


class CalculateSalaryTests(unittest.TestCase):
    def test_monthly_full_month_full_salary(self):
        calc = calculate_salary(monthly_salary=30000, present_days=30,
                                days_in_month=30)
        self.assertEqual(calc["payable_days"], Decimal("30"))
        self.assertEqual(calc["gross_amount"], Decimal("30000.00"))
        self.assertEqual(calc["net_payable"], Decimal("30000.00"))

    def test_monthly_partial_half_and_paid_leave(self):
        # 20 present + 2 half (1 din) + 3 leave (paid) = 24 payable / 30 din
        calc = calculate_salary(monthly_salary=30000, present_days=20,
                                absent_days=5, half_days=2, leave_days=3,
                                days_in_month=30)
        self.assertEqual(calc["payable_days"], Decimal("24"))
        self.assertEqual(calc["gross_amount"], Decimal("24000.00"))
        self.assertEqual(calc["net_payable"], Decimal("24000.00"))

    def test_monthly_never_above_full_salary(self):
        calc = calculate_salary(monthly_salary=31000, present_days=31,
                                days_in_month=30)
        self.assertEqual(calc["gross_amount"], Decimal("31000.00"))

    def test_monthly_february_28_days(self):
        calc = calculate_salary(monthly_salary=28000, present_days=14,
                                days_in_month=28)
        self.assertEqual(calc["gross_amount"], Decimal("14000.00"))

    def test_daily_wage_payable_days(self):
        # 10 present + 2 half (1) + 1 leave = 12 din x Rs.600
        calc = calculate_salary(salary_type="DAILY", daily_wage=600,
                                present_days=10, absent_days=4, half_days=2,
                                leave_days=1, days_in_month=30)
        self.assertEqual(calc["payable_days"], Decimal("12"))
        self.assertEqual(calc["gross_amount"], Decimal("7200.00"))

    def test_overtime_added(self):
        calc = calculate_salary(monthly_salary=30000, present_days=30,
                                days_in_month=30, overtime_hours="10.5",
                                overtime_rate=100)
        self.assertEqual(calc["overtime_amount"], Decimal("1050.00"))
        self.assertEqual(calc["net_payable"], Decimal("31050.00"))

    def test_advance_deducted_partially(self):
        calc = calculate_salary(monthly_salary=20000, present_days=30,
                                days_in_month=30, advance_outstanding=5000)
        self.assertEqual(calc["advance_deduction"], Decimal("5000.00"))
        self.assertEqual(calc["net_payable"], Decimal("15000.00"))

    def test_advance_capped_net_never_negative(self):
        # Bacha advance salary se zyada hai — sirf net tak katega
        calc = calculate_salary(salary_type="DAILY", daily_wage=500,
                                present_days=10, days_in_month=30,
                                advance_outstanding=99999)
        self.assertEqual(calc["gross_amount"], Decimal("5000.00"))
        self.assertEqual(calc["advance_deduction"], Decimal("5000.00"))
        self.assertEqual(calc["net_payable"], Decimal("0.00"))

    def test_other_deduction_and_advance_together(self):
        calc = calculate_salary(monthly_salary=30000, present_days=30,
                                days_in_month=30, overtime_hours=5,
                                overtime_rate=200, advance_outstanding=2000,
                                other_deduction=500)
        # 30000 + 1000 - 2000 - 500
        self.assertEqual(calc["net_payable"], Decimal("28500.00"))

    def test_zero_attendance_zero_salary(self):
        calc = calculate_salary(monthly_salary=30000, absent_days=30,
                                days_in_month=30, advance_outstanding=1000)
        self.assertEqual(calc["gross_amount"], Decimal("0.00"))
        self.assertEqual(calc["advance_deduction"], Decimal("0.00"))
        self.assertEqual(calc["net_payable"], Decimal("0.00"))

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            calculate_salary(salary_type="WEEKLY", monthly_salary=1000)
        with self.assertRaises(ValueError):
            calculate_salary(monthly_salary=-5, present_days=1)
        with self.assertRaises(ValueError):
            calculate_salary(monthly_salary=1000, present_days=-1)
        with self.assertRaises(ValueError):
            calculate_salary(monthly_salary=1000, present_days=1,
                             days_in_month=15)
        with self.assertRaises(ValueError):
            calculate_salary(monthly_salary="abc", present_days=1)

    def test_attendance_percent(self):
        self.assertEqual(attendance_percent(20, 5, 2, 3), Decimal("70.0"))
        self.assertEqual(attendance_percent(0, 0, 0, 0), Decimal("0"))
        self.assertEqual(attendance_percent(30, 0, 0, 0), Decimal("100.0"))


class StaffRouteProtectionTests(unittest.TestCase):
    """Bina login har staff route login par redirect kare (DB chhue bina)."""

    @classmethod
    def setUpClass(cls):
        cls.client = make_app().test_client()

    def test_get_routes_require_login(self):
        for path in ("/staff", "/staff/new", "/staff/1/edit",
                     "/staff/attendance", "/staff/attendance/report",
                     "/staff/advance", "/staff/salary", "/staff/salary/1",
                     "/staff/reports"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertIn(response.status_code, (301, 302))
                self.assertIn("/login", response.headers.get("Location", ""))

    def test_post_routes_require_login(self):
        for path in ("/staff/new", "/staff/1/edit", "/staff/1/toggle",
                     "/staff/attendance", "/staff/advance", "/staff/salary",
                     "/staff/salary/1/pay", "/staff/salary/1/deduction"):
            with self.subTest(path=path):
                response = self.client.post(path, data={})
                self.assertIn(response.status_code, (301, 302))
                self.assertIn("/login", response.headers.get("Location", ""))


class StaffTemplateTests(unittest.TestCase):
    """Saare staff templates bina error render hon (premium base ke saath)."""

    def test_templates_render(self):
        from datetime import date
        app = make_app()
        user = {"full_name": "Boss", "user_id": "boss", "role": "admin",
                "company_id": 1, "id": 1}
        month_names = ["", "January", "February", "March", "April", "May",
                       "June", "July", "August", "September", "October",
                       "November", "December"]
        labels = {"PRESENT": "Present", "ABSENT": "Absent",
                  "HALF": "Half", "LEAVE": "Leave"}
        contexts = {
            "staff_list.html": dict(
                user=user, staff=[], departments=[], q="", department_id="",
                status="active", status_labels=labels, today=date.today(),
                summary={"total_active": 0, "present_today": 0,
                         "absent_today": 0, "half_today": 0,
                         "leave_today": 0, "not_marked": 0}),
            "staff_form.html": dict(user=user, staff=None, departments=[],
                                    users=[], form={}),
            "staff_attendance.html": dict(
                user=user, rows=[], att_date=date.today(), today=date.today(),
                status_labels=labels,
                summary={"PRESENT": 0, "ABSENT": 0, "HALF": 0, "LEAVE": 0,
                         "not_marked": 0}),
            "staff_attendance_report.html": dict(
                user=user, rows=[], month=1, year=2027, month_name="January",
                month_names=month_names,
                totals={"present_days": 0, "absent_days": 0, "half_days": 0,
                        "leave_days": 0, "overtime_hours": 0}),
            "staff_advance.html": dict(
                user=user, staff=[], advances=[], balances=[],
                total_outstanding=Decimal("0"), today=date.today()),
            "staff_salary.html": dict(
                user=user, slips=[], month=1, year=2027, month_name="January",
                month_names=month_names, days_in_month=31,
                totals={"gross": 0, "advance": 0, "other": 0, "net": 0,
                        "paid_net": 0, "pending_net": 0, "draft": 0,
                        "paid": 0}),
            "staff_reports.html": dict(
                user=user, rows=[], monthly=[], month=1, year=2027,
                month_name="January", month_names=month_names,
                totals={"cost": 0, "net": 0, "advance_outstanding": 0,
                        "staff": 0}),
        }
        with app.test_request_context("/staff"):
            for template, ctx in contexts.items():
                with self.subTest(template=template):
                    html = render_template(template, **ctx)
                    self.assertIn("theme.js", html)
                    self.assertIn("staff-nav", html)


if __name__ == "__main__":
    unittest.main()
