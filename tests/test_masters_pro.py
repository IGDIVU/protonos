import os
import unittest
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost/x")

from masters_pro import MASTERS_PRO, all_fields, mask_aadhar


class MastersProConfigTests(unittest.TestCase):
    def test_item_master_has_all_gofrugal_tabs(self):
        tabs = [t for t, _ in MASTERS_PRO["items"]["tabs"]]
        self.assertEqual(tabs, ["Gen", "Sales", "GST", "Misc", "Packing",
                                "Repackage", "Re-Order", "Category Attributes",
                                "Activation Status"])

    def test_item_packing_tab_fields(self):
        packing = dict(MASTERS_PRO["items"]["tabs"])["Packing"]
        names = {f["name"] for f in packing}
        for expected in ("barcode_print_profile", "barcode_manual_matrix",
                         "barcode_gen_profile", "barcode_label_required",
                         "barcode_print_qty", "is_weighable", "sell_by",
                         "image_data"):
            self.assertIn(expected, names)

    def test_distributor_details_and_gst_tds_fields(self):
        tabs = dict(MASTERS_PRO["suppliers"]["tabs"])
        self.assertEqual(list(tabs), ["Details", "Contact", "GST"])
        details = {f["name"] for f in tabs["Details"]}
        for expected in ("code", "name", "address", "phone",
                         "discount_percent", "activity_status", "purchase_type"):
            self.assertIn(expected, details)
        gst = {f["name"] for f in tabs["GST"]}
        for expected in ("gst_reg_type", "gst_no", "aadhar_no", "pan_no",
                         "state", "location_type", "tds_tcs_rate",
                         "tds_from_first_bill", "tds_not_applicable",
                         "tds_na_reason"):
            self.assertIn(expected, gst)

    def test_customer_gst_tab_same_fields(self):
        # Customer alag master nahi — Department (Customer) ek hi master,
        # GST/Credit fields usi par
        self.assertNotIn("customers", MASTERS_PRO)
        tabs = dict(MASTERS_PRO["departments"]["tabs"])
        self.assertIn("GST", tabs)
        self.assertIn("Credit", tabs)
        gst = {f["name"] for f in tabs["GST"]}
        self.assertIn("tds_tcs_rate", gst)
        self.assertIn("aadhar_no", gst)

    def test_department_master_fields(self):
        names = {f["name"] for f in all_fields("departments")}
        for expected in ("code", "name", "dept_type", "incharge_name",
                         "location", "indent_allowed", "phone", "gst_no",
                         "credit_limit", "outstanding"):
            self.assertIn(expected, names)

    def test_all_masters_have_fields(self):
        for kind in MASTERS_PRO:
            self.assertTrue(all_fields(kind), kind)

    def test_aadhar_masked(self):
        self.assertEqual(mask_aadhar("123456789012"), "XXXX XXXX 9012")
        self.assertEqual(mask_aadhar(""), "")
        self.assertNotIn("12345678", mask_aadhar("123456789012"))


class MastersProRouteTests(unittest.TestCase):
    def test_masters_pro_home_renders(self):
        from app import app
        user = {"id": 1, "user_id": "admin", "full_name": "Admin",
                "role": "admin", "company_id": 1}
        with patch("masters_pro.require", return_value=user), \
                patch("masters_pro.track_recent"):
            resp = app.test_client().get("/masters-pro")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Item Master", resp.data)
        self.assertIn(b"Distributor Master", resp.data)


if __name__ == "__main__":
    unittest.main()
