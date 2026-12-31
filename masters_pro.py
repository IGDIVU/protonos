"""GoFrugal-style deep tabbed masters for PortionOS.

Boss: "customer or department create karenge tab sab chahiye" — har master
create/edit karte time saare fields/tabs, jaise GoFrugal RetailEasy mein.
Config-driven: har master ke tabs + fields yahin define hain, ek hi form
template sabko render karta hai. F-keys: F3 New, F4 Edit, F6 Save,
F7 Clear, F10 Delete, F12 Close, F2 dropdown focus.
"""
import base64
import io
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)

from db import get_db, next_master_code, resolve_master_code
from retail import audit, current_user, forbidden, require, require_admin, track_recent
from ui_helpers import friendly_error

bp = Blueprint("masters_pro", __name__)

GST_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")

YES_NO = [("YES", "Yes"), ("NO", "No")]


def F(name, label, ftype="text", required=False, options=None, lookup=None,
      default=None, masked=False, hint=None):
    return {"name": name, "label": label, "type": ftype, "required": required,
            "options": options, "lookup": lookup, "default": default,
            "masked": masked, "hint": hint}


def gst_tds_fields(state_required=True):
    """Distributor/Customer GST tab — GoFrugal screenshot ke saare fields."""
    return [
        F("gst_reg_type", "GST Reg Type", "select", True,
          [("REGULAR", "Regular"), ("COMPOSITION", "Composition"),
           ("UNREGISTERED", "Unregistered")], default="REGULAR"),
        F("gst_no", "GST No"),
        F("aadhar_no", "AADHAR No", masked=True,
          hint="List mein masked dikhega, sirf aakhri 4 ank"),
        F("pan_no", "PAN No"),
        F("state", "State Name", required=state_required),
        F("location_type", "Location Type", "select", True,
          [("LOCAL", "LOCAL"), ("INTERSTATE", "INTERSTATE")], default="LOCAL"),
        F("tds_tcs_rate", "Special TDS/TCS Rate %", "number"),
        F("tds_from_first_bill", "Deduct TDS/TCS from 1st Bill", "select",
          options=YES_NO, default="NO"),
        F("tds_not_applicable", "Is TDS Not Applicable?", "select",
          options=YES_NO, default="NO"),
        F("tds_na_reason", "TDS Not Applicable Reason"),
    ]


MASTERS_PRO = {
    "items": {
        "table": "items", "title": "Item Master", "icon": "🏷️",
        "list_cols": ["code", "name", "category", "unit", "selling_price", "mrp", "barcode"],
        "tabs": [
            ("Gen", [
                F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"),
                F("name", "Name", required=True),
                F("product_type", "Product Type", "select", True,
                  [("STANDARD", "Standard"), ("MATRIX", "Matrix"),
                   ("SERIAL", "Serial"), ("SERVICE", "Service")], default="STANDARD"),
                F("item_type", "Item Type", "select", True,
                  [("STORE", "Store"), ("VEG", "Veg")], default="STORE"),
                F("category_id", "Category", "select", lookup="item_categories"),
                F("category", "Category (purana naam)"),
                F("manufacturer_id", "Manufacturer / Brand", "select", lookup="manufacturers"),
                F("unit", "Unit", "select", True,
                  [(u, u) for u in ("PCS", "KG", "GM", "LTR", "ML", "BOX", "PACK", "ROLL", "DOZEN")],
                  default="PCS"),
                F("batch_expiry_details", "Batch / Expiry Details", "select",
                  options=[("NOT_REQUIRED", "Not Required"), ("REQUIRED", "Required")],
                  default="NOT_REQUIRED"),
                F("expiry_date_format", "Expiry/Mfr date format", "select",
                  options=[("NONE", "None"), ("DDMMYYYY", "DD/MM/YYYY"),
                           ("MMYYYY", "MM/YYYY")], default="NONE"),
                F("batch_expiry_optional", "Batch / Expiry Optional", "select",
                  options=[("NOT_APPLICABLE", "Not Applicable"),
                           ("OPTIONAL", "Optional"), ("MANDATORY", "Mandatory")],
                  default="NOT_APPLICABLE"),
                F("batch_required", "Batch Required", "checkbox"),
                F("expiry_required", "Expiry Required", "checkbox"),
                F("barcode", "UPC/EAN CODE"),
                F("selling_price", "Selling Price", "number"),
                F("mrp", "M.R.P", "number"),
                F("purchase_price", "Purchase Price", "number"),
                F("company_scope", "Company Name", "select",
                  options=[("ALL", "All Company")], default="ALL"),
                F("division_scope", "Division Name", "select",
                  options=[("ALL", "All Division")], default="ALL"),
            ]),
            ("Sales", [
                F("min_sale_qty", "Minimum Sale Qty", "number"),
                F("allow_rate_edit", "Allow Rate Edit", "select", options=YES_NO, default="YES"),
                F("decimals_required", "Decimals Required", "select",
                  options=[("QTY", "Qty"), ("RATE", "Rate"), ("BOTH", "Both"),
                           ("NONE", "None")], default="QTY"),
                F("max_discount_percent", "Max Discount %", "number"),
                F("min_margin_percent", "Minimum Margin %", "number"),
                F("alternate_unit", "Alternate Unit"),
                F("unit_conversion", "Unit Conversion (1 unit = ?)", "number"),
            ]),
            ("GST", [
                F("hsn_code", "HSN/SAC Code"),
                F("gst_percent", "GST Tax %", "number", True),
                F("purchase_gst_on", "Purchase GST Calculate On", "select", True,
                  [("PURCHASE_RATE", "Purchase Rate"), ("MRP", "MRP")],
                  default="PURCHASE_RATE"),
                F("purchase_abatement", "Purchase Abatement %", "number"),
                F("sales_gst_on", "Sales GST Calculate On", "select", True,
                  [("SELLING_RATE", "Selling Rate"), ("MRP", "MRP")],
                  default="SELLING_RATE"),
                F("sales_abatement", "Sales Abatement %", "number"),
                F("rate_inclusive_tax", "Rate is inclusive of all Taxes", "select",
                  options=YES_NO, default="YES"),
                F("extra_cess", "Extra cess Amount (Per Qty)", "number"),
                F("gst_uom", "GST UOM", default="UNITS"),
            ]),
            ("Misc", [
                F("price_maintain_by", "Maintain Selling & M.R.P by", "select",
                  options=[("MULTIPLE", "Multiple Selling Price & Multiple M.R.P"),
                           ("SINGLE", "Single Selling Price & Single M.R.P")],
                  default="MULTIPLE"),
                F("rack_no", "Rack No"),
                F("shelf_life_days", "Shelf Life (days)", "number"),
                F("remarks", "Remarks", "textarea"),
            ]),
            ("Packing", [
                F("barcode_print_profile", "Barcode Print Profile", default="Default Profile"),
                F("barcode_manual_matrix", "Apply Barcode Manual[Matrix]", "select",
                  options=YES_NO, default="NO"),
                F("barcode_gen_profile", "Barcode Generation Profile", default="Default Profile"),
                F("barcode_label_required", "Barcode label print required", "select",
                  options=YES_NO, default="YES"),
                F("barcode_print_qty", "Barcode print quantity", "number", default="1"),
                F("is_weighable", "Is Weighable", "select", options=YES_NO, default="NO"),
                F("sell_by", "Sell By Weight or By Units", "select",
                  options=[("NONE", "None"), ("WEIGHT", "By Weight"),
                           ("UNITS", "By Units")], default="NONE"),
                F("pack_size", "Pack Size (pcs per pack)", "number"),
                F("image_data", "Item Image (100x100)", "image"),
            ]),
            ("Repackage", [
                F("preparation_status", "Preparation Status", "select",
                  options=[("TRADE_AS_IS", "Trade As Is"), ("REPACK", "Repack"),
                           ("PREPARED", "Prepared")], default="TRADE_AS_IS"),
                F("parent_item_id", "Bulk/Parent Item", "select", lookup="items"),
                F("repack_conversion", "Repack Conversion", "select",
                  options=[("GRAMS", "Grams"), ("KG", "KG"), ("ML", "ML"),
                           ("PCS", "Pcs")], default="GRAMS"),
                F("repack_qty", "Repack Qty (parent se kitna banta hai)", "number"),
            ]),
            ("Re-Order", [
                F("reorder_min", "Fixed minimum stock", "number"),
                F("reorder_max", "Fixed maximum stock", "number"),
                F("reorder_type", "Indent/Reorder Generation Type", "select",
                  options=[("MANUAL", "Manual"), ("AUTO", "Auto")], default="MANUAL"),
                F("reorder_formula", "Indent/Reorder Formula", "select",
                  options=[("NONE", "None"), ("AVG_SALES", "Avg Sales"),
                           ("FIXED", "Fixed Min/Max")], default="NONE"),
                F("avg_sales_days", "Avg N days Sales", "number"),
                F("main_supplier_id", "Main Distributor", "select", lookup="suppliers"),
            ]),
            ("Category Attributes", [
                F("attr_brand", "BRAND"),
                F("attr_product", "PRODUCT"),
                F("attr_product_type", "PRODUCT TYPE"),
                F("attr_size", "SIZE"),
                F("attr_colour", "COLOUR"),
                F("attr_flavour", "FLAVOUR"),
            ]),
            ("Activation Status", [
                F("activity_status", "Activity Status", "select",
                  options=[("REGULAR", "Regular"), ("SEASONAL", "Seasonal"),
                           ("DISCONTINUED", "Discontinued")], default="REGULAR"),
                F("allow_purchase", "Purchase", "select", options=YES_NO, default="YES"),
                F("allow_sales", "Sales", "select", options=YES_NO, default="YES"),
                F("allow_sales_return", "Sales Return", "select", options=YES_NO, default="YES"),
                F("change_selling_allowed", "Change selling allowed", "select",
                  options=YES_NO, default="YES"),
                F("allow_matrix_price", "Allow Matrix Price Rule", "select",
                  options=YES_NO, default="YES"),
                F("active_from", "Active From", "date"),
                F("active_to", "Active To", "date"),
                F("is_active", "Active", "checkbox", default="1"),
            ]),
        ],
    },
    "suppliers": {
        "table": "suppliers", "title": "Distributor Master", "icon": "🚚",
        "list_cols": ["code", "name", "phone", "city", "gst_no", "activity_status"],
        "tabs": [
            ("Details", [
                F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"),
                F("name", "Name", required=True),
                F("address", "Address1"),
                F("address2", "Address2"),
                F("address3", "Address3"),
                F("city", "City"),
                F("pincode", "Pincode"),
                F("phone", "Tel No. Office"),
                F("discount_percent", "Discount %", "number"),
                F("activity_status", "Activity Status", "select",
                  options=[("ACTIVE", "Active"), ("INACTIVE", "Inactive")], default="ACTIVE"),
                F("purchase_type", "Purchase Type", "select",
                  options=[("CREDIT", "Credit"), ("CASH", "Cash")], default="CREDIT"),
                F("distributor_category_id", "Distributor Category", "select",
                  lookup="distributor_categories"),
                F("is_active", "Active", "checkbox", default="1"),
            ]),
            ("Contact", [
                F("contact_person", "Contact Person"),
                F("mobile", "Mobile"),
                F("email", "Email", "email"),
                F("alt_phone", "Alternate Phone"),
                F("website", "Website"),
                F("bank_name", "Bank Name"),
                F("bank_account", "Bank Account No"),
                F("bank_ifsc", "Bank IFSC"),
                F("upi_id", "UPI ID"),
                F("remarks", "Remarks", "textarea"),
            ]),
            ("GST", gst_tds_fields() + [
                F("credit_days", "Credit Days", "number"),
                F("credit_limit", "Credit Limit", "number"),
                F("opening_balance", "Opening Balance", "number"),
            ]),
        ],
    },
    "departments": {
        "table": "departments", "title": "Department (Customer) Master",
        "icon": "🏢",
        "list_cols": ["code", "name", "dept_type", "phone", "city",
                      "gst_no", "credit_limit", "outstanding"],
        "tabs": [
            ("Details", [
                F("code", "Code (auto 1,2,3…)",
                  hint="Khali chhoda to agla number khud bhar jayega"),
                F("name", "Name", required=True),
                F("dept_type", "Type", "select", True,
                  [("KITCHEN", "Kitchen"), ("STORE", "Store"),
                   ("OTHER", "Other / Customer")], default="KITCHEN"),
                F("incharge_name", "Head / Incharge"),
                F("incharge_phone", "Incharge Phone"),
                F("location", "Location"),
                F("door_flat", "Door/Flat"),
                F("street", "Street"),
                F("landmark", "Landmark"),
                F("city", "City"),
                F("pincode", "Pincode"),
                F("address", "Address1"),
                F("address2", "Address2"),
                F("address3", "Address3"),
                F("shipping_address", "Shipping Address"),
                F("category", "Category"),
                F("customer_category_id", "Customer Category", "select",
                  lookup="customer_categories"),
                F("area_id", "Area", "select", lookup="areas"),
                F("godown_id", "Godown", "select", lookup="godowns"),
                F("activity_status", "Activity Status", "select",
                  options=[("ACTIVE", "Active"), ("INACTIVE", "Inactive")],
                  default="ACTIVE"),
                F("is_active", "Active", "checkbox", default="1"),
            ]),
            ("Contact", [
                F("phone", "Mobile"),
                F("alt_phone", "Alternate Phone"),
                F("email", "Email", "email"),
                F("contact_person", "Contact Person"),
                F("birthday", "Birthday", "date"),
                F("anniversary", "Anniversary", "date"),
                F("remarks", "Remarks", "textarea"),
            ]),
            ("GST", gst_tds_fields(state_required=False)),
            ("Credit", [
                F("credit_limit", "Credit Limit", "number"),
                F("credit_days", "Credit Days", "number"),
                F("outstanding", "Outstanding (baki)", "number"),
                F("discount_percent", "Discount %", "number"),
                F("price_level", "Price Level", "select",
                  options=[("RETAIL", "Retail"), ("WHOLESALE", "Wholesale"),
                           ("SPECIAL", "Special")], default="RETAIL"),
                F("loyalty_points", "Loyalty Points", "number"),
                F("wallet_balance", "Wallet Balance", "number"),
            ]),
            ("Indent Settings", [
                F("indent_allowed", "Indent Allowed", "select",
                  options=YES_NO, default="YES"),
                F("indent_approval_required", "Indent Approval Required",
                  "select", options=YES_NO, default="NO"),
                F("daily_indent_limit", "Daily Limit ₹", "number"),
            ]),
        ],
    },
    "categories": {
        "table": "item_categories", "title": "Category Master", "icon": "🗂️",
        "list_cols": ["code", "name", "parent_name", "gst_percent"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Name", required=True),
            F("parent_name", "Parent Category"),
            F("gst_percent", "Default GST %", "number"),
            F("margin_percent", "Default Margin %", "number"),
            F("remarks", "Remarks", "textarea"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "customer_categories": {
        "table": "customer_categories", "title": "Customer Category Master", "icon": "👥",
        "list_cols": ["code", "name", "discount_percent", "credit_days"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Name", required=True),
            F("discount_percent", "Discount %", "number"),
            F("credit_limit", "Default Credit Limit", "number"),
            F("credit_days", "Default Credit Days", "number"),
            F("remarks", "Remarks", "textarea"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "distributor_categories": {
        "table": "distributor_categories", "title": "Distributor Category Master", "icon": "🚛",
        "list_cols": ["code", "name", "markup_percent", "credit_days"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Name", required=True),
            F("markup_percent", "Category Markup %", "number"),
            F("discount_percent", "Discount %", "number"),
            F("credit_days", "Default Credit Days", "number"),
            F("remarks", "Remarks", "textarea"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "manufacturers": {
        "table": "manufacturers", "title": "Manufacturer Master", "icon": "🏭",
        "list_cols": ["code", "name", "phone", "city"],
        "tabs": [
            ("Details", [
                F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Name", required=True),
                F("address", "Address"), F("city", "City"), F("state", "State"),
                F("pincode", "Pincode"),
                F("is_active", "Active", "checkbox", default="1"),
            ]),
            ("Contact", [
                F("contact_person", "Contact Person"), F("phone", "Phone"),
                F("mobile", "Mobile"), F("email", "Email", "email"),
                F("website", "Website"), F("gst_no", "GST No"), F("pan_no", "PAN No"),
            ]),
        ],
    },
    "areas": {
        "table": "areas", "title": "Area Master", "icon": "📍",
        "list_cols": ["code", "name", "city", "pincode", "delivery_charge"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Area", required=True),
            F("city", "City"), F("state", "State"), F("pincode", "Pincode"),
            F("delivery_charge", "Delivery Charge", "number"),
            F("min_order", "Minimum Order ₹", "number"),
            F("remarks", "Remarks", "textarea"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "tenders": {
        "table": "tender_modes", "title": "Tender / Payment Modes", "icon": "💳",
        "list_cols": ["code", "name", "tender_type", "surcharge_percent"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Mode", required=True),
            F("tender_type", "Type", "select",
              options=[("CASH", "Cash"), ("UPI", "UPI"), ("CARD", "Card"),
                       ("CREDIT", "Credit"), ("WALLET", "Wallet")], default="CASH"),
            F("surcharge_percent", "Surcharge %", "number"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "godowns": {
        "table": "godowns", "title": "Godown Master", "icon": "🏬",
        "list_cols": ["code", "name", "city", "incharge_name", "is_main"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Name", required=True),
            F("address", "Address"), F("city", "City"), F("state", "State"),
            F("pincode", "Pincode"), F("incharge_name", "Incharge"),
            F("incharge_phone", "Incharge Phone"),
            F("is_main", "Main Godown", "checkbox"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "tables": {
        "table": "dining_tables", "title": "Table Master", "icon": "🪑",
        "list_cols": ["code", "name", "seats", "area", "status"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Table Name", required=True),
            F("seats", "Seats", "number"), F("area", "Area / Section"),
            F("floor", "Floor"),
            F("status", "Status", "select",
              options=[("FREE", "Free"), ("OCCUPIED", "Occupied"),
                       ("BILLING", "Billing")], default="FREE"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "staff": {
        "table": "staff", "title": "Staff Master", "icon": "👨‍🍳",
        "list_cols": ["code", "name", "role", "phone", "monthly_salary"],
        "tabs": [
            ("Details", [
                F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Name", required=True),
                F("role", "Role"), F("department_id", "Department", "select",
                  lookup="departments"),
                F("phone", "Phone"), F("email", "Email", "email"),
                F("address", "Address"), F("joining_date", "Joining Date", "date"),
                F("is_active", "Active", "checkbox", default="1"),
            ]),
            ("Salary", [
                F("salary_type", "Salary Type", "select",
                  options=[("MONTHLY", "Monthly"), ("DAILY", "Daily")], default="MONTHLY"),
                F("monthly_salary", "Monthly Salary", "number"),
                F("daily_wage", "Daily Wage", "number"),
                F("overtime_rate", "Overtime Rate / hour", "number"),
            ]),
            ("Bank", [
                F("bank_name", "Bank Name"), F("bank_account", "Account No"),
                F("bank_ifsc", "IFSC"), F("upi_id", "UPI ID"),
                F("pan_no", "PAN No"), F("aadhar_no", "AADHAR No", masked=True),
            ]),
        ],
    },
    "gst": {
        "table": "gst_masters", "title": "GST / HSN Master", "icon": "🧾",
        "list_cols": ["hsn_code", "description", "gst_percent", "cess_percent"],
        "tabs": [("Details", [
            F("hsn_code", "HSN Code (auto series)", hint="Khali chhoda to agla number khud bhar jayega"),
            F("description", "Description"),
            F("gst_percent", "GST %", "number"),
            F("cess_percent", "Cess %", "number"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "conversions": {
        "table": "unit_conversions", "title": "Conversion Master", "icon": "🔁",
        "list_cols": ["code", "from_unit", "to_unit", "factor"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)",
              hint="Khali chhoda to agla number khud bhar jayega"),
            F("from_unit", "From Unit", required=True),
            F("to_unit", "To Unit", required=True),
            F("factor", "Conversion Factor", "number", True),
            F("remarks", "Remarks", "textarea"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "salesmen": {
        "table": "salesmen", "title": "SalesMan Master", "icon": "🧑‍💼",
        "list_cols": ["code", "name", "phone", "commission_percent"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Name", required=True),
            F("phone", "Phone"), F("email", "Email", "email"),
            F("area_id", "Area", "select", lookup="areas"),
            F("commission_percent", "Commission %", "number"),
            F("target_amount", "Monthly Target ₹", "number"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
    "counters": {
        "table": "counters", "title": "Counter Master", "icon": "🖥️",
        "list_cols": ["code", "name", "counter_type", "location"],
        "tabs": [("Details", [
            F("code", "Code (auto 1,2,3…)", hint="Khali chhoda to agla number khud bhar jayega"), F("name", "Name", required=True),
            F("counter_type", "Type", "select",
              options=[("BILLING", "Billing"), ("STORE", "Store"),
                       ("KITCHEN", "Kitchen")], default="BILLING"),
            F("location", "Location"),
            F("is_active", "Active", "checkbox", default="1"),
        ])],
    },
}

LOOKUP_TABLES = {
    "item_categories": "item_categories", "manufacturers": "manufacturers",
    "suppliers": "suppliers", "areas": "areas", "departments": "departments",
    "items": "items", "customer_categories": "customer_categories",
    "distributor_categories": "distributor_categories", "godowns": "godowns",
}

NUMBER_FIELDS = set()
for _m in MASTERS_PRO.values():
    for _tab, _fields in _m["tabs"]:
        for _f in _fields:
            if _f["type"] == "number":
                NUMBER_FIELDS.add(_f["name"])


def all_fields(kind):
    out = []
    for _tab, fields in MASTERS_PRO[kind]["tabs"]:
        out.extend(fields)
    return out


def mask_aadhar(value):
    if not value:
        return ""
    digits = re.sub(r"\D", "", str(value))
    return ("XXXX XXXX " + digits[-4:]) if len(digits) >= 4 else "XXXX"


def _lookup_options(cur, company_id, lookup):
    table = LOOKUP_TABLES[lookup]
    cur.execute(f"SELECT id, name FROM {table} WHERE company_id=%s "
                f"AND is_active=TRUE ORDER BY name", (company_id,))
    return [(str(r[0]), r[1]) for r in cur.fetchall()]


def _parse_value(field, form, files):
    name, ftype = field["name"], field["type"]
    if ftype == "checkbox":
        return bool(form.get(name))
    if ftype == "image":
        upload = files.get(name)
        if upload and upload.filename:
            try:
                from PIL import Image
                img = Image.open(upload.stream).convert("RGB")
                img.thumbnail((100, 100))
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=80)
                return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
            except Exception:
                raise ValueError("Image sahi nahi hai (JPG/PNG daalo)")
        return form.get(name + "_existing") or None
    raw = (form.get(name) or "").strip()
    if field["required"] and not raw:
        raise ValueError(f"{field['label']} zaroori hai")
    if not raw:
        return None
    if ftype == "number":
        try:
            val = Decimal(raw)
        except InvalidOperation:
            raise ValueError(f"{field['label']} number mein daalo")
        if val < 0:
            raise ValueError(f"{field['label']} negative nahi ho sakta")
        return val
    if ftype == "date":
        try:
            return date.fromisoformat(raw)
        except ValueError:
            raise ValueError(f"{field['label']} ki date sahi daalo")
    if name == "gst_no" and not GST_RE.match(raw.upper()):
        raise ValueError("GST number format galat hai (15 character)")
    if name == "pan_no" and not PAN_RE.match(raw.upper()):
        raise ValueError("PAN format galat hai (ABCDE1234F jaisa)")
    if name == "aadhar_no":
        digits = re.sub(r"\D", "", raw)
        if digits and len(digits) != 12:
            raise ValueError("Aadhaar 12 ank ka hona chahiye")
        return digits or None
    if name in ("phone", "mobile", "alt_phone", "incharge_phone") and \
            not re.fullmatch(r"[0-9+\- ]{10,15}", raw):
        raise ValueError(f"{field['label']} sahi daalo")
    if field["lookup"]:
        return int(raw)
    return raw.upper() if name in ("gst_no", "pan_no", "code") else raw


# Store ko roz ke masters (item, department/customer, supplier) milte
# hain; baaki gehri setting (area, tender, godown, table, staff, GST,
# conversion, salesman, counter, category…) sirf admin/owner ki hai.
STORE_OK_MASTERS = {"items", "departments", "suppliers"}


def _master_user(kind):
    """(user, error_response) — route par rok, sirf chhupana nahi."""
    if kind in STORE_OK_MASTERS:
        user = require(perm="master_manage")
    else:
        user = require_admin(perm="master_manage")
    if user:
        return user, None
    if current_user():
        return None, forbidden()
    return None, redirect(url_for("home"))


def _code_field(kind):
    for f in all_fields(kind):
        if f["name"] in ("code", "hsn_code"):
            return f["name"]
    return None


def _save(kind, user, rid=None):
    meta = MASTERS_PRO[kind]
    fields = all_fields(kind)
    values = {}
    for field in fields:
        values[field["name"]] = _parse_value(field, request.form, request.files)
    conn = get_db(); cur = conn.cursor()
    try:
        # Lookup references isi company ke hon (cross-company leak rok)
        for field in fields:
            if field["lookup"] and values[field["name"]]:
                table = LOOKUP_TABLES[field["lookup"]]
                cur.execute(f"SELECT 1 FROM {table} WHERE id=%s AND company_id=%s",
                            (values[field["name"]], user["company_id"]))
                if not cur.fetchone():
                    raise ValueError(f"{field['label']} is company ka nahi hai")
        # Code: khali = auto agla number, duplicate = friendly error
        code_col = _code_field(kind)
        if code_col:
            values[code_col] = resolve_master_code(
                cur, meta["table"], user["company_id"], values.get(code_col),
                column=code_col, exclude_id=rid)
        cols = list(values.keys())
        if rid:
            cur.execute(f"SELECT id FROM {meta['table']} WHERE id=%s AND company_id=%s",
                        (rid, user["company_id"]))
            if not cur.fetchone():
                raise ValueError("Record nahi mila")
            cur.execute(
                f"UPDATE {meta['table']} SET " +
                ",".join(f"{c}=%s" for c in cols) +
                " WHERE id=%s AND company_id=%s",
                [values[c] for c in cols] + [rid, user["company_id"]])
            audit(cur, user, "UPDATE", meta["table"], rid, meta["title"])
            msg = f"{meta['title']} update ho gaya"
        else:
            cur.execute(
                f"INSERT INTO {meta['table']} (company_id,{','.join(cols)}) "
                f"VALUES (%s,{','.join(['%s'] * len(cols))}) RETURNING id",
                [user["company_id"]] + [values[c] for c in cols])
            rid = cur.fetchone()[0]
            audit(cur, user, "CREATE", meta["table"], rid, meta["title"])
            msg = f"{meta['title']}: naya record ban gaya"
        conn.commit()
        return rid, msg
    finally:
        cur.close(); conn.close()


@bp.route("/masters-pro")
def masters_pro_home():
    user = require(perm="master_manage")
    if not user:
        return forbidden() if current_user() else redirect(url_for("home"))
    track_recent("Masters", "/masters-pro")
    # Store ko sirf uske roz ke masters dikhenge; admin ko sab.
    visible = [(k, v["title"], v["icon"]) for k, v in MASTERS_PRO.items()
               if user["role"] == "admin" or k in STORE_OK_MASTERS]
    return render_template("masters_pro_home.html", masters=visible,
                           is_admin=user["role"] == "admin")


@bp.route("/masters-pro/<kind>")
def master_pro_list(kind):
    if kind == "customers":
        return redirect("/masters-pro/departments")
    if kind not in MASTERS_PRO:
        return "Unknown master", 404
    user, err = _master_user(kind)
    if err:
        return err
    meta = MASTERS_PRO[kind]
    track_recent(meta["title"], f"/masters-pro/{kind}")
    q = (request.args.get("q") or "").strip()
    conn = get_db(); cur = conn.cursor()
    cols = ["id"] + meta["list_cols"] + ["is_active"]
    sql = f"SELECT {','.join(cols)} FROM {meta['table']} WHERE company_id=%s"
    params = [user["company_id"]]
    if q:
        sql += " AND name ILIKE %s"
        params.append(f"%{q}%")
    sql += " ORDER BY id DESC LIMIT 500"
    cur.execute(sql, params)
    labels = {f["name"]: f["label"] for f in all_fields(kind)}
    rows = []
    for r in cur.fetchall():
        row = dict(zip(cols, r))
        for c in meta["list_cols"]:
            if c == "aadhar_no":
                row[c] = mask_aadhar(row[c])
        rows.append(row)
    cur.close(); conn.close()
    return render_template("masters_pro_list.html", kind=kind, meta=meta,
                           rows=rows, labels=labels, q=q,
                           is_admin=user["role"] == "admin")


@bp.route("/masters-pro/<kind>/new", methods=["GET", "POST"])
@bp.route("/masters-pro/<kind>/<int:rid>/edit", methods=["GET", "POST"])
def master_pro_form(kind, rid=None):
    if kind == "customers":
        return redirect("/masters-pro/departments")
    if kind not in MASTERS_PRO:
        return "Unknown master", 404
    user, err = _master_user(kind)
    if err:
        return err
    meta = MASTERS_PRO[kind]
    track_recent(meta["title"], f"/masters-pro/{kind}")
    if request.method == "POST":
        try:
            new_id, msg = _save(kind, user, rid)
            flash(msg)
            return redirect(url_for("masters_pro.master_pro_list", kind=kind))
        except Exception as exc:
            flash(friendly_error(exc))
            record = {f["name"]: request.form.get(f["name"], "")
                      for f in all_fields(kind)}
            return _render_form(kind, meta, user, record, rid)
    record = {}
    if not rid:
        code_col = _code_field(kind)
        if code_col:
            conn = get_db(); cur = conn.cursor()
            try:
                record[code_col] = next_master_code(
                    cur, meta["table"], user["company_id"], code_col)
            except Exception:
                record[code_col] = ""
            finally:
                cur.close(); conn.close()
    if rid:
        conn = get_db(); cur = conn.cursor()
        cols = [f["name"] for f in all_fields(kind)]
        cur.execute(f"SELECT {','.join(cols)} FROM {meta['table']} "
                    f"WHERE id=%s AND company_id=%s", (rid, user["company_id"]))
        row = cur.fetchone(); cur.close(); conn.close()
        if not row:
            flash("Record nahi mila")
            return redirect(url_for("masters_pro.master_pro_list", kind=kind))
        record = dict(zip(cols, row))
    return _render_form(kind, meta, user, record, rid)


def _render_form(kind, meta, user, record, rid):
    conn = get_db(); cur = conn.cursor()
    lookups = {}
    for field in all_fields(kind):
        if field["lookup"]:
            lookups[field["name"]] = _lookup_options(cur, user["company_id"],
                                                     field["lookup"])
    current_stock = None
    if kind == "items" and rid:
        cur.execute("SELECT qty FROM stock WHERE company_id=%s AND item_id=%s",
                    (user["company_id"], rid))
        row = cur.fetchone()
        current_stock = row[0] if row else 0
    cur.close(); conn.close()
    return render_template("masters_pro_form.html", kind=kind, meta=meta,
                           record=record, rid=rid, lookups=lookups,
                           current_stock=current_stock,
                           mode="Edit" if rid else "New")


@bp.route("/masters-pro/<kind>/<int:rid>")
def master_pro_view(kind, rid):
    if kind == "customers":
        return redirect("/masters-pro/departments")
    if kind not in MASTERS_PRO:
        return "Unknown master", 404
    user, err = _master_user(kind)
    if err:
        return err
    meta = MASTERS_PRO[kind]
    conn = get_db(); cur = conn.cursor()
    cols = [f["name"] for f in all_fields(kind)]
    cur.execute(f"SELECT {','.join(cols)} FROM {meta['table']} "
                f"WHERE id=%s AND company_id=%s", (rid, user["company_id"]))
    row = cur.fetchone(); cur.close(); conn.close()
    if not row:
        return "Record nahi mila", 404
    record = dict(zip(cols, row))
    for f in all_fields(kind):
        if f["masked"]:
            record[f["name"]] = mask_aadhar(record.get(f["name"]))
    return render_template("masters_pro_view.html", kind=kind, meta=meta,
                           record=record, rid=rid)


@bp.route("/masters-pro/<kind>/<int:rid>/delete", methods=["POST"])
def master_pro_delete(kind, rid):
    if kind == "customers":
        return redirect("/masters-pro/departments")
    if kind not in MASTERS_PRO:
        return "Unknown master", 404
    user = require_admin(perm="master_manage")
    if not user:
        return forbidden() if current_user() else redirect(url_for("home"))
    meta = MASTERS_PRO[kind]
    conn = get_db(); cur = conn.cursor()
    cur.execute(f"UPDATE {meta['table']} SET is_active=FALSE "
                f"WHERE id=%s AND company_id=%s", (rid, user["company_id"]))
    audit(cur, user, "DELETE", meta["table"], rid, meta["title"])
    conn.commit(); cur.close(); conn.close()
    flash(f"{meta['title']}: record band (inactive) kar diya")
    return redirect(url_for("masters_pro.master_pro_list", kind=kind))
