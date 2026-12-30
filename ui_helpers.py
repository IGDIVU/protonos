"""User ko saaf Hinglish error dikhane ke helpers.

Raw DB error (constraint naam, SQL detail) kabhi user ko mat dikhao —
server log mein rakho, user ko samajh aane wala message do.
"""
import logging
import re

log = logging.getLogger(__name__)

_CONSTRAINT_MESSAGES = (
    (r"users.*user_id|users_company_user",
     "Ye User ID is company mein pehle se hai. Dusri ID rakho."),
    (r"companies.*code",
     "Ye Company Code pehle se hai. Dusra code rakho."),
    (r"master_admins.*user_id",
     "Ye Master ID pehle se hai."),
    (r"grn_supplier_invoice",
     "Is supplier ka ye bill number pehle se entry hai."),
    (r"stock.*company_id.*item_id|stock_company",
     "Is item ka stock record pehle se hai."),
    (r"unique|duplicate key",
     "Ye record pehle se hai — duplicate entry nahi hogi."),
    (r"foreign key|violates foreign",
     "Ye record kisi aur data se juda hai, isliye ye kaam nahi ho sakta."),
    (r"not-null|null value",
     "Kuch zaroori jaankari khaali reh gayi hai. Saare zaroori box bharo."),
    (r"check constraint|invalid input|out of range",
     "Daali gayi value sahi nahi hai. Check karke dobara try karo."),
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
        return ("Kuch gadbad ho gayi, kaam save nahi hua. "
                "Thodi der baad dobara try karo.")
    if isinstance(exc, ValueError) and text:
        return text  # apne validation messages pehle se saaf hain
    log.exception("Unexpected error (user ko generic message diya)")
    return "Kuch gadbad ho gayi. Dobara try karo, phir bhi na ho to admin ko batao."
