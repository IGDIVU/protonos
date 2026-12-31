"""User ko saaf Hinglish error dikhane ke helpers.

Raw DB error (constraint naam, SQL detail) kabhi user ko mat dikhao —
server log mein rakho, user ko samajh aane wala message do.
"""
import logging
import re

log = logging.getLogger(__name__)

_CONSTRAINT_MESSAGES = (
    (r"users.*user_id|users_company_user",
     "This User ID already exists in this company. Choose a different ID."),
    (r"companies.*code",
     "This Company Code already exists. Choose a different code."),
    (r"master_admins.*user_id",
     "This Master ID already exists."),
    (r"grn_supplier_invoice",
     "This bill number is already entered for this supplier."),
    (r"stock.*company_id.*item_id|stock_company",
     "A stock record already exists for this item."),
    (r"unique|duplicate key",
     "This record already exists — duplicate entry is not allowed."),
    (r"foreign key|violates foreign",
     "This record is linked to other data, so this action cannot be completed."),
    (r"not-null|null value",
     "Some required information is missing. Fill in all required fields."),
    (r"check constraint|invalid input|out of range",
     "The value entered is not valid. Check it and try again."),
)

_DB_HINTS = ("duplicate key", "unique constraint", "foreign key",
             "violates", "psycopg2", "relation \"", "column \"",
             "syntax error", "does not exist", "DETAIL:", "HINT:")


def friendly_error(exc):
    """Exception ko user-friendly Hinglish message mein badlo."""
    text = str(exc)
    low = text.lower()
    for pattern, message in _CONSTRAINT_MESSAGES:
        if re.search(pattern, low):
            log.warning("DB constraint error shown friendly: %s", type(exc).__name__)
            return message
    if any(hint.lower() in low for hint in _DB_HINTS):
        log.exception("Database error (user ko generic message diya)")
        return ("Something went wrong and the changes were not saved. "
                "Please try again shortly.")
    if isinstance(exc, ValueError) and text:
        return text  # apne validation messages pehle se saaf hain
    log.exception("Unexpected error (user ko generic message diya)")
    return "Something went wrong. Try again, and contact the admin if it still fails."
