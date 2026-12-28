import unittest
from decimal import Decimal

from app import calculate_grn_totals


class GrnTotalsTests(unittest.TestCase):
    def test_calculates_item_discount_bill_discount_gst_and_freight(self):
        totals = calculate_grn_totals([
            {"id": 1, "qty": 10, "free_qty": 2, "rate": 20, "discount_percent": 10, "tax_percent": 5},
            {"id": 2, "qty": 2, "free_qty": 0, "rate": 50, "discount_percent": 0, "tax_percent": 5},
        ], discount_percent=10, freight=5, bill_discount_amount=10)

        self.assertEqual(totals["gross_amount"], Decimal("300.00"))
        self.assertEqual(totals["discount_amount"], Decimal("58.00"))
        self.assertEqual(totals["gst_amount"], Decimal("12.10"))
        self.assertEqual(totals["invoice_amount"], Decimal("259.10"))
        self.assertEqual(totals["items"][0]["qty"] + totals["items"][0]["free_qty"], Decimal("12"))

    def test_rejects_negative_quantity_and_out_of_range_tax(self):
        with self.assertRaisesRegex(ValueError, "Quantity must be positive"):
            calculate_grn_totals([{"qty": -1, "rate": 4}], 0, 0)
        with self.assertRaisesRegex(ValueError, "GST and item discount"):
            calculate_grn_totals([{"qty": 1, "rate": 4, "tax_percent": 101}], 0, 0)
        with self.assertRaisesRegex(ValueError, "Bill discount cannot exceed"):
            calculate_grn_totals([{"qty": 1, "rate": 4}], 0, 0, bill_discount_amount=5)


if __name__ == "__main__":
    unittest.main()
