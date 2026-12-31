"""Boss live-feedback round: transfer, purchase entry, count, dashboard.

Asal Postgres flow alag se verify hua (186 checks). Yahan template/route
markers lock karte hain taaki koi cheez chhoot na jaye.
"""
import unittest


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class TransferScreenTests(unittest.TestCase):
    def test_bill_entry_flow_markers(self):
        body = read("templates/store_transfer.html")
        for marker in ("Department (Customer) Details", "Shipping Details",
                       "Tot Qty", "Position", "Save Cash",
                       "Quick Add Department (Customer)",
                       "Cash Discount", "View Bills", "Clear Screen",
                       "Reprint Bill", "Recall", "Hold Bill", "Tender",
                       "Credit Sale", "RRN", "Surcharge", "Tender Amount",
                       "Change", "Save [No Print]", "Pending Requests",
                       "Stock Transfer (Issue)",
                       "data-item-picker", "SalesMan", "Dis%"):
            self.assertIn(marker, body, marker)

    def test_stock_page_has_no_issue_to_kitchen(self):
        body = read("templates/store_stock.html")
        self.assertNotIn("Issue to Kitchen", body)
        self.assertIn("/store/transfer", body)
        self.assertIn("count-variance", body)

    def test_old_item_master_links_redirect(self):
        app_src = read("app.py")
        self.assertIn('redirect("/masters-pro/items")', app_src)
        # Option ek baar menubar mein hai, dashboard file mein repeat nahi
        self.assertIn("/masters-pro/items", read("templates/_menubar.html"))
        for tpl in ("templates/admin_home.html", "templates/store_home.html"):
            self.assertNotIn('href="/admin/items"', read(tpl), tpl)
            self.assertNotIn('href="/masters-pro/items"', read(tpl), tpl)


class PurchaseEntryTests(unittest.TestCase):
    def test_every_screenshot_element_present(self):
        body = read("templates/grn_new.html")
        for marker in ("Grn Type", "Dist. Code", "Parcel No",
                       "Tax Exclusive", "Tax Inclusive", "FormulaID",
                       "CR - CREDIT PURCHASE", "More Options", "Dist Name",
                       "Distributor List", "GRN No", "GRN Date", "GRN Amount",
                       "Invoice No", "Invoice Date", "Invoice Amt",
                       "Gross Amount", "Rate Deductions", "Scheme Discount",
                       "Cash Discount", "Freight", "Rounded Off",
                       "Created by", "Modified by", "Counter", "Sno",
                       "Pur.Rate", "Batch", "Exp Date", "MRP", "Selling",
                       "Tstk", "Purchase History", "Tran No", "TranDate",
                       "SupplierName", "InvoiceNo", "InvoiceDate", "PurRate",
                       "BatchNo", "ExpiryDt", "Landing", "Margin%",
                       "ROI%", "Mar%", "Land Cost", "Cur.Val", "Conversion",
                       "Cur.Stock", "Tax%", "Goods Tax", "Other Tax",
                       "Total Mar%", "Total Lcost", "Total Qty", "Total FQ",
                       "Narration", "Tax Details", "Help", "Show/Hide Header",
                       "PurAdj", "View", "Save", "Clear", "Print",
                       "Bill Disc", "TempSave", "Close", "ItemMaster",
                       "AliasName", "Cat Master", "Barcode", "Edit",
                       "DistMaster", "Refresh", "Repeat Row", "Dist View",
                       "Cat Filter", "Get HSN", "From Excel",
                       "Load Old Purchase", "Load RN", "Load Temp",
                       "Show Cat", "data-item-picker"):
            self.assertIn(marker, body, marker)


class DashboardRedesignTests(unittest.TestCase):
    def test_menubar_has_all_menus(self):
        body = read("templates/_menubar.html")
        for menu in ("Stock Transfer (Issue)", "Purchase", "Inventory",
                     "Masters", "Accounts", "Reports", "Tools", "Help",
                     "Department (Customer) Master"):
            self.assertIn(menu, body, menu)

    def test_both_dashboards_use_menubar_and_charts(self):
        for tpl in ("templates/admin_home.html", "templates/store_home.html"):
            body = read(tpl)
            self.assertIn('_menubar.html', body, tpl)
            self.assertIn("Favourites", body, tpl)
            self.assertIn("Recently Viewed", body, tpl)
            # Duplicate quick-actions/top-tools/bottom-nav hat gaye
            self.assertNotIn("quick-actions", body, tpl)
            self.assertNotIn("top-tools", body, tpl)
            self.assertNotIn("bottom-nav", body, tpl)
            self.assertIn("trendChart", body, tpl)
            self.assertIn("Today's Stock Transfer (Issue)", body, tpl)

    def test_dashboard_colours_are_variables(self):
        css = read("static/css/style.css")
        for var in ("--dash-accent", "--dash-hero-from", "--dash-hero-to",
                    "--dash-card-radius"):
            self.assertIn(var, css, var)


if __name__ == "__main__":
    unittest.main()
