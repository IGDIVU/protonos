"""Entry grid mobile card lock (Boss screenshot 2026-12-31).

Root cause: .retail-line ka flex/column rule <tr> par lag raha tha aur
ek jagah table{display:block} tha — header CODE/ITEM/MRP/RATE ek line
mein, fields ek ke neeche ek, aadhi screen khali.

Ab mobile par har item card hai: search upar poori chaudi, label ke
saath do-do fields, delete neeche. Desktop table waisa hi.
Asal render 390px/360px/430px + desktop 1280px par screenshot se
verify hua hai; yahan woh cheezein lock hain jo dobara tootni nahi
chahiye.
"""
import unittest


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class EntryGridCssTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = read("static/css/style.css")

    def test_table_kabhi_block_nahi(self):
        self.assertNotIn("table{display:block", self.css)

    def test_tr_retail_line_table_row_rahe(self):
        self.assertIn("tr.retail-line{display:table-row}", self.css)

    def test_mobile_card_grid(self):
        self.assertIn("table.entry-grid tbody tr{", self.css)
        self.assertIn("grid-template-columns:1fr 1fr", self.css)
        self.assertIn("content:attr(data-label)", self.css)
        self.assertIn("table.entry-grid thead{display:none}", self.css)
        self.assertIn(".transfer-grid .cell-item{order:1}", self.css)
        self.assertIn(".purchase-grid .cell-name{order:1}", self.css)
        self.assertIn("div.retail-line{", self.css)
        self.assertIn("label.line-field", self.css)


class EntryGridTemplateTests(unittest.TestCase):
    def test_transfer_grid_labels(self):
        body = read("templates/store_transfer.html")
        self.assertIn("entry-grid transfer-grid", body)
        for label in ("Code", "Item", "MRP", "Rate", "Qty", "Dis%",
                      "Amount", "SalesMan"):
            self.assertIn('data-label="%s"' % label, body, label)
        self.assertIn('class="cell-item"', body)
        self.assertIn('class="cell-delete"', body)

    def test_purchase_grid_labels(self):
        body = read("templates/grn_new.html")
        self.assertIn("entry-grid purchase-grid", body)
        for label in ("Sno", "Code", "Name", "Qty", "Free", "Pur.Rate",
                      "Batch", "Exp Date", "MRP", "Selling", "Tax%",
                      "Tstk", "Amount"):
            self.assertIn('data-label="%s"' % label, body, label)
        # History report-table hai, card nahi — scroll table rahe
        self.assertIn("scroll-table", body)

    def test_stock_count_grid_labels(self):
        body = read("templates/store_stock.html")
        self.assertIn("entry-grid count-grid", body)
        for label in ("Category", "Item", "Unit", "System Stock",
                      "Physical Count", "Variance"):
            self.assertIn('data-label="%s"' % label, body, label)

    def test_div_lines_par_label(self):
        for tpl in ("templates/retail_bill_new.html",
                    "templates/retail_purchase_return.html",
                    "templates/retail_unified.html",
                    "templates/store_sale.html"):
            body = read(tpl)
            self.assertIn('class="line-field">Qty', body, tpl)
            self.assertIn('class="line-field">Rate', body, tpl)

    def test_ops_tables_labels(self):
        for tpl in ("templates/ops_billing.html",
                    "templates/ops_stock_audit.html"):
            body = read(tpl)
            self.assertIn("entry-grid", body, tpl)
            self.assertIn('data-label="Item"', body, tpl)


if __name__ == "__main__":
    unittest.main()
