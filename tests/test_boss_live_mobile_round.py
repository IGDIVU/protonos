"""Boss live-mobile round (8 points) — template/CSS/config lock.

Asal Postgres flow alag se verify hua hai; yahan woh cheezein lock hain
jo dobara tootni nahi chahiye: popup band, mobile CSS, print sirf data,
dashboard duplicate nahi, store ko gehri setting nahi, ek naam har jagah.
"""
import re
import unittest


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class PopupTests(unittest.TestCase):
    def test_tender_popup_band_rahe_save_par_khule(self):
        body = read("templates/store_transfer.html")
        # Root cause tha: hidden + inline display:flex (inline jeet gaya)
        self.assertIn('id="tenderPopup" class="popup-overlay" hidden', body)
        popup_tag = re.search(r'<div id="tenderPopup"[^>]*>', body).group(0)
        self.assertNotIn("display:flex", popup_tag)
        self.assertNotIn("style=", popup_tag)
        # Save dabane par hi khulta hai, Cancel par band
        self.assertIn("document.getElementById('saveBtn').onclick", body)
        self.assertIn("popup.hidden = false", body)
        self.assertIn("tenderCancelBtn", body)

    def test_grn_popups_bhi_band(self):
        body = read("templates/grn_new.html")
        for pid in ("distPopup", "loadPopup"):
            tag = re.search(r'<div id="%s"[^>]*>' % pid, body).group(0)
            self.assertIn("hidden", tag)
            self.assertNotIn("display:flex", tag)

    def test_hidden_hamesha_jeete(self):
        css = read("static/css/style.css")
        self.assertIn("[hidden]{display:none!important}", css)
        self.assertIn(".popup-overlay[hidden]{display:none!important}", css)


class MobileCssTests(unittest.TestCase):
    def test_mobile_breakpoints(self):
        css = read("static/css/style.css")
        self.assertIn("@media (max-width:640px)", css)
        self.assertIn("@media (max-width:430px)", css)
        # Label+field saath, field poori chaudi
        self.assertIn("label>input,label>select,label>textarea{width:100%", css)
        # Form grid mobile par ek column
        self.assertIn(".form-grid,.form-grid.wide{grid-template-columns:1fr}", css)
        # Table wrapper scroll, page side nahi hilega
        self.assertIn("overflow-x:auto", css)
        self.assertIn("html,body{overflow-x:hidden}", css)
        # Touch target
        self.assertIn("min-height:44px", css)

    def test_viewport_har_page_par(self):
        import glob
        missing = []
        for tpl in glob.glob("templates/*.html"):
            body = read(tpl)
            if "<head" in body and "viewport" not in body:
                # base template se inherit hone wale chhodo
                if "extends" not in body:
                    missing.append(tpl)
        self.assertEqual(missing, [])

    def test_transfer_grn_mobile_grid_class(self):
        for tpl in ("templates/store_transfer.html", "templates/grn_new.html"):
            body = read(tpl)
            self.assertIn('class="form-grid', body, tpl)
            self.assertNotIn("minmax(260px", body, tpl)
            self.assertIn("table-scroll", body, tpl)


class PrintTests(unittest.TestCase):
    def test_print_sirf_data(self):
        css = read("static/css/style.css")
        print_block = css.split("@media print", 1)[1]
        for hidden in (".topbar", ".bottom-nav", ".dash-menubar",
                       ".retail-btn", "form", ".dash-hero",
                       ".store-card-grid", ".no-print"):
            self.assertIn(hidden, print_block, hidden)
        self.assertIn(".print-slip{display:block!important", print_block)
        self.assertIn("thead{display:table-header-group}", print_block)

    def test_bill_slip_fields(self):
        body = read("templates/retail_bill_view.html")
        for marker in ("print-slip", "bill.company", "Bill No",
                       "Department (Customer)", "bill.type_label",
                       "print-area"):
            self.assertIn(marker, body, marker)

    def test_grn_slip_fields(self):
        body = read("templates/grn_detail.html")
        for marker in ("print-slip", "Purchase / GRN", "Supplier",
                       "Invoice", "GSTIN", "print-area"):
            self.assertIn(marker, body, marker)

    def test_report_print_header(self):
        body = read("templates/retail_report_view.html")
        self.assertIn("print-slip", body)
        self.assertIn("date_from", body)


class DashboardDedupeTests(unittest.TestCase):
    def _hrefs(self, role):
        from app import app
        from flask import render_template
        with app.test_request_context("/home"):
            html = render_template("_menubar.html", role=role)
        return re.findall(r'href="([^"]+)"', html)

    def test_admin_menu_har_option_ek_baar(self):
        hrefs = self._hrefs("admin")
        dupes = {h for h in hrefs if hrefs.count(h) > 1}
        self.assertEqual(dupes, set())

    def test_store_menu_har_option_ek_baar_aur_gehri_setting_nahi(self):
        hrefs = self._hrefs("store")
        dupes = {h for h in hrefs if hrefs.count(h) > 1}
        self.assertEqual(dupes, set())
        for deep in ("/masters-pro", "/staff", "/accounts/expenses",
                     "/crm/loyalty", "/ops/approvals", "/ops/tables",
                     "/ops/godowns", "/admin/users", "/reports/advanced"):
            self.assertNotIn(deep, hrefs, deep)
        for daily in ("/store/transfer", "/store/grn/new", "/store/stock",
                      "/reports", "/masters-pro/items",
                      "/masters-pro/departments", "/masters-pro/suppliers"):
            self.assertIn(daily, hrefs, daily)

    def test_dashboard_files_mein_duplicate_sections_nahi(self):
        for tpl in ("templates/admin_home.html", "templates/store_home.html"):
            body = read(tpl)
            for gone in ("quick-actions", "top-tools", "bottom-nav",
                         "store-card-grid", "dash-section"):
                self.assertNotIn(gone, body, (tpl, gone))


class RoleRouteTests(unittest.TestCase):
    """Store login se gehri setting band, admin se khuli (route level)."""

    def _get(self, path, role):
        from unittest.mock import patch
        from app import app
        user = {"id": 1, "user_id": role, "full_name": role,
                "role": role, "company_id": 1}
        patches = [patch("%s.current_user" % m, return_value=user)
                   for m in ("retail", "pro_common", "app")]
        for p in patches:
            p.start()
        try:
            return app.test_client().get(path)
        finally:
            for p in patches:
                p.stop()

    def test_store_gehri_setting_band(self):
        for path in ("/masters-pro/areas", "/masters-pro/tenders",
                     "/masters-pro/godowns", "/masters-pro/tables",
                     "/masters-pro/staff", "/masters-pro/gst",
                     "/masters-pro/conversions", "/masters-pro/salesmen",
                     "/masters-pro/counters", "/masters-pro/categories",
                     "/masters", "/staff", "/accounts/expenses",
                     "/crm/loyalty", "/ops/tables", "/ops/godowns",
                     "/ops/approvals"):
            resp = self._get(path, "store")
            self.assertIn(resp.status_code, (301, 302, 403), path)

    def test_store_roz_ka_kaam_khula(self):
        # Ye routes store ke liye band NAHI hone chahiye (DB mock nahi hai,
        # isliye 200/500 jo bhi ho, forbidden redirect nahi hona chahiye
        # jab tak route khud redirect na kare — masters home render hota hai)
        resp = self._get("/masters-pro", "store")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Item Master", resp.data)
        self.assertNotIn(b"Area Master", resp.data)
        self.assertNotIn(b"Tender Master", resp.data)

    def test_customer_master_redirect_department_par(self):
        for role in ("admin", "store"):
            resp = self._get("/masters-pro/customers", role)
            self.assertIn(resp.status_code, (301, 302))
            self.assertIn("/masters-pro/departments",
                          resp.headers["Location"])
            resp = self._get("/masters/customers", role)
            self.assertIn(resp.status_code, (301, 302))
            self.assertIn("/masters-pro/departments",
                          resp.headers["Location"])


class EkNaamTests(unittest.TestCase):
    def test_transfer_label_har_jagah(self):
        for tpl in ("templates/store_transfer.html", "templates/_menubar.html",
                    "templates/transfer_bills.html"):
            self.assertIn("Stock Transfer (Issue)", read(tpl), tpl)
        menu = read("templates/_menubar.html")
        self.assertNotIn("Customer Master", menu)
        self.assertNotIn("Sales / Transfer", menu)
        self.assertNotIn("/store/indent", menu)

    def test_department_customer_ek_master(self):
        from masters_pro import MASTERS_PRO
        self.assertNotIn("customers", MASTERS_PRO)
        self.assertEqual(MASTERS_PRO["departments"]["title"],
                         "Department (Customer) Master")
        from retail import MASTERS
        self.assertNotIn("customers", MASTERS)


class AutoCodeConfigTests(unittest.TestCase):
    def test_code_field_optional_auto(self):
        from masters_pro import MASTERS_PRO, all_fields
        for kind in ("items", "departments", "suppliers", "areas",
                     "tenders", "godowns", "tables", "staff", "salesmen",
                     "counters", "conversions", "categories",
                     "manufacturers"):
            fields = {f["name"]: f for f in all_fields(kind)}
            code_field = fields.get("code")
            self.assertIsNotNone(code_field, kind)
            self.assertFalse(code_field.get("required"), kind)
            self.assertIn("auto", code_field["label"].lower(), kind)

    def test_code_tables_whitelist(self):
        from db import CODE_TABLES
        for table in ("items", "departments", "suppliers", "item_categories",
                      "manufacturers", "areas", "tender_modes", "godowns",
                      "dining_tables", "staff", "salesmen", "counters",
                      "unit_conversions", "expense_categories"):
            self.assertIn(table, CODE_TABLES, table)


if __name__ == "__main__":
    unittest.main()
