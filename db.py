import logging
import os
import time

import psycopg2
from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger(__name__)

# Migrations process mein ek hi baar chalti hain. Pehle har get_db() par
# poori DDL chalti thi — ek bhi statement fail ho to HAR page 500 deta tha
# (v5 mein name[] = text[] wali galti se bilkul yahi hua tha). Ab migration
# fail ho to log hota hai, app chalta rehta hai, aur 30 second baad dobara
# try hota hai (deploy/restart par turant).
_migration_state = {"done": False, "last_try": 0.0}


def get_db():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    conn = psycopg2.connect(database_url)
    if not _migration_state["done"] and time.time() - _migration_state["last_try"] > 30:
        _migration_state["last_try"] = time.time()
        try:
            _run_migrations(conn)
            _migration_state["done"] = True
        except Exception:
            log.exception("Schema migration fail hui — app purane schema par "
                          "chalta rahega, 30s baad dobara try hoga")
            try:
                conn.rollback()
            except Exception:
                pass
    return conn


def _table_exists(cur, name):
    cur.execute("SELECT to_regclass(%s)", (name,))
    return bool(cur.fetchone()[0])


def _run_migrations(conn):
    cur = conn.cursor()
    cur.execute("SELECT to_regclass('items')")
    if cur.fetchone()[0]:
        cur.execute("ALTER TABLE items ADD COLUMN IF NOT EXISTS item_type VARCHAR(10)")
        cur.execute("UPDATE items SET item_type=CASE WHEN category IS NULL THEN 'STORE' ELSE 'VEG' END WHERE item_type IS NULL")
        cur.execute("ALTER TABLE items ALTER COLUMN item_type SET DEFAULT 'VEG'")
        conn.commit()
    cur.execute("SELECT to_regclass('app_schema_migrations')")
    if not cur.fetchone()[0]:
        cur.execute("""CREATE TABLE IF NOT EXISTS app_schema_migrations (
            version INT PRIMARY KEY,
            applied_at TIMESTAMP DEFAULT NOW()
        )""")
    cur.execute("SELECT EXISTS (SELECT 1 FROM app_schema_migrations WHERE version=2)")
    grn_migration_applied = cur.fetchone()[0]
    cur.execute("SELECT to_regclass('companies')")
    if cur.fetchone()[0] and not grn_migration_applied:
        cur.execute("""CREATE TABLE IF NOT EXISTS suppliers (
        id SERIAL PRIMARY KEY,
        company_id INT REFERENCES companies(id) ON DELETE CASCADE,
        code VARCHAR(30),
        name VARCHAR(150) NOT NULL,
        phone VARCHAR(30),
        email VARCHAR(150),
        address TEXT,
        gst_no VARCHAR(30),
        state VARCHAR(100),
        discount_percent NUMERIC(5,2) DEFAULT 0,
        purchase_type VARCHAR(20) DEFAULT 'CREDIT',
        is_active BOOLEAN DEFAULT TRUE,
        created_at TIMESTAMP DEFAULT NOW(),
        UNIQUE(company_id, code)
        )""")
        cur.execute("SELECT to_regclass('grn')")
        if cur.fetchone()[0]:
            for column in (
                "supplier_id INT REFERENCES suppliers(id)",
                "invoice_date DATE",
                "gst_number VARCHAR(30)",
                "purchase_type VARCHAR(20) DEFAULT 'CREDIT'",
                "gross_amount NUMERIC(12,2) DEFAULT 0",
                "discount_amount NUMERIC(12,2) DEFAULT 0",
                "gst_amount NUMERIC(12,2) DEFAULT 0",
                "freight NUMERIC(12,2) DEFAULT 0",
                "invoice_amount NUMERIC(12,2) DEFAULT 0",
            ):
                cur.execute(f"ALTER TABLE grn ADD COLUMN IF NOT EXISTS {column}")
            cur.execute("""CREATE UNIQUE INDEX IF NOT EXISTS grn_supplier_invoice_unique
                           ON grn (company_id, supplier_id, invoice_no)
                           WHERE supplier_id IS NOT NULL AND invoice_no IS NOT NULL""")
        cur.execute("SELECT to_regclass('grn_items')")
        if cur.fetchone()[0]:
            for column in (
                "free_qty NUMERIC(12,2) DEFAULT 0",
                "tax_percent NUMERIC(5,2) DEFAULT 0",
                "discount_amount NUMERIC(12,2) DEFAULT 0",
                "tax_amount NUMERIC(12,2) DEFAULT 0",
                "line_total NUMERIC(12,2) DEFAULT 0",
            ):
                cur.execute(f"ALTER TABLE grn_items ADD COLUMN IF NOT EXISTS {column}")
        cur.execute("SELECT to_regclass('stock_ledger')")
        if cur.fetchone()[0]:
            cur.execute("ALTER TABLE stock_ledger ADD COLUMN IF NOT EXISTS department_id INT REFERENCES departments(id)")
            cur.execute("ALTER TABLE stock_ledger ADD COLUMN IF NOT EXISTS balance_after NUMERIC(12,2)")
        cur.execute("INSERT INTO app_schema_migrations (version) VALUES (2) ON CONFLICT DO NOTHING")
    conn.commit()
    cur.execute("SELECT to_regclass('department_items')")
    if cur.fetchone()[0]:
        cur.execute("ALTER TABLE department_items ADD COLUMN IF NOT EXISTS fixed_qty NUMERIC(10,2)")
        conn.commit()

    # ---- v3: retail/billing/inventory expansion (additive only) ----
    cur.execute("SELECT to_regclass('companies')")
    if cur.fetchone()[0]:
        for col in ("hsn_code VARCHAR(20)","gst_percent NUMERIC(5,2) DEFAULT 0","mrp NUMERIC(12,2) DEFAULT 0",
                    "selling_price NUMERIC(12,2) DEFAULT 0","purchase_price NUMERIC(12,2) DEFAULT 0",
                    "reorder_min NUMERIC(12,2) DEFAULT 0","reorder_max NUMERIC(12,2) DEFAULT 0",
                    "barcode VARCHAR(60)","batch_required BOOLEAN DEFAULT FALSE",
                    "expiry_required BOOLEAN DEFAULT FALSE","category_id INT","manufacturer_id INT"):
            cur.execute(f"ALTER TABLE items ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "items") else None
        for col in ("pan_no VARCHAR(20)","credit_days INT DEFAULT 0","city VARCHAR(100)","pincode VARCHAR(12)"):
            cur.execute(f"ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "suppliers") else None
        cur.execute("""CREATE TABLE IF NOT EXISTS item_categories (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL, is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(company_id,name))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS gst_masters (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            hsn_code VARCHAR(20) NOT NULL, description VARCHAR(200), gst_percent NUMERIC(5,2) DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id,hsn_code))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS manufacturers (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            name VARCHAR(150) NOT NULL, phone VARCHAR(30), is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id,name))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS areas (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL, city VARCHAR(100), is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id,name))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS customers (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            code VARCHAR(30), name VARCHAR(150) NOT NULL, phone VARCHAR(30), email VARCHAR(150),
            address TEXT, city VARCHAR(100), area_id INT REFERENCES areas(id), gst_no VARCHAR(30),
            credit_limit NUMERIC(12,2) DEFAULT 0, outstanding NUMERIC(12,2) DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id,code))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS tender_modes (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            name VARCHAR(60) NOT NULL, is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(company_id,name))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS stock_batches (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), batch_no VARCHAR(60), expiry_date DATE,
            qty NUMERIC(12,2) DEFAULT 0, rate NUMERIC(12,2) DEFAULT 0, created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS purchase_returns (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            return_type VARCHAR(20) DEFAULT 'PURCHASE', return_date DATE DEFAULT CURRENT_DATE,
            supplier_id INT REFERENCES suppliers(id), grn_id INT REFERENCES grn(id),
            reason VARCHAR(255), total_amount NUMERIC(12,2) DEFAULT 0, gst_amount NUMERIC(12,2) DEFAULT 0,
            created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS purchase_return_items (
            id SERIAL PRIMARY KEY, return_id INT REFERENCES purchase_returns(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), qty NUMERIC(12,2) NOT NULL, rate NUMERIC(12,2) DEFAULT 0,
            tax_percent NUMERIC(5,2) DEFAULT 0, line_total NUMERIC(12,2) DEFAULT 0,
            batch_no VARCHAR(60), expiry_date DATE)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS stock_adjustments (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            adj_type VARCHAR(20) DEFAULT 'ADJUSTMENT', adj_date DATE DEFAULT CURRENT_DATE,
            reason VARCHAR(255), created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS stock_adjustment_items (
            id SERIAL PRIMARY KEY, adjustment_id INT REFERENCES stock_adjustments(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), qty_change NUMERIC(12,2) NOT NULL,
            rate NUMERIC(12,2) DEFAULT 0, batch_no VARCHAR(60), expiry_date DATE)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS price_history (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), old_price NUMERIC(12,2), new_price NUMERIC(12,2),
            changed_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS sales_bills (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            bill_no VARCHAR(40), bill_type VARCHAR(20) DEFAULT 'SALE', bill_date DATE DEFAULT CURRENT_DATE,
            customer_id INT REFERENCES customers(id), customer_name VARCHAR(150),
            status VARCHAR(20) DEFAULT 'FINAL', gross_amount NUMERIC(12,2) DEFAULT 0,
            discount_amount NUMERIC(12,2) DEFAULT 0, gst_amount NUMERIC(12,2) DEFAULT 0,
            round_off NUMERIC(12,2) DEFAULT 0, total_amount NUMERIC(12,2) DEFAULT 0,
            tender_mode VARCHAR(60) DEFAULT 'CASH', tender_amount NUMERIC(12,2) DEFAULT 0,
            change_amount NUMERIC(12,2) DEFAULT 0, remarks VARCHAR(255),
            created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS sales_bill_items (
            id SERIAL PRIMARY KEY, bill_id INT REFERENCES sales_bills(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), qty NUMERIC(12,2) NOT NULL, rate NUMERIC(12,2) DEFAULT 0,
            discount_percent NUMERIC(5,2) DEFAULT 0, tax_percent NUMERIC(5,2) DEFAULT 0,
            discount_amount NUMERIC(12,2) DEFAULT 0, tax_amount NUMERIC(12,2) DEFAULT 0,
            line_total NUMERIC(12,2) DEFAULT 0)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS cash_handovers (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            handover_date DATE DEFAULT CURRENT_DATE, amount NUMERIC(12,2) DEFAULT 0,
            handed_by INT REFERENCES users(id), received_by VARCHAR(100), remarks VARCHAR(255),
            created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS audit_log (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            user_id INT REFERENCES users(id), action VARCHAR(80), entity VARCHAR(80),
            entity_id INT, details TEXT, created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS user_favourites (
            id SERIAL PRIMARY KEY, user_id INT REFERENCES users(id) ON DELETE CASCADE,
            label VARCHAR(100), url VARCHAR(200), created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(user_id,url))""")
        for tender in ("CASH","UPI","CARD","CREDIT"):
            cur.execute("""INSERT INTO tender_modes (company_id,name)
                           SELECT id,%s FROM companies ON CONFLICT DO NOTHING""",(tender,))
        cur.execute("INSERT INTO app_schema_migrations (version) VALUES (3) ON CONFLICT DO NOTHING")
        conn.commit()

    # ---- v4: multi-company platform, master admin, unified indent/sale/transfer ----
    cur.execute("SELECT to_regclass('companies')")
    if cur.fetchone()[0]:
        for col in ("is_blocked BOOLEAN DEFAULT FALSE",
                    "membership_plan VARCHAR(50) DEFAULT 'TRIAL'",
                    "membership_start DATE", "membership_end DATE",
                    "user_limit INT DEFAULT 0",
                    "brand_name VARCHAR(100)", "brand_color VARCHAR(20) DEFAULT '#6366f1'",
                    "announcement TEXT", "contact_email VARCHAR(150)",
                    "contact_phone VARCHAR(30)", "city VARCHAR(100)",
                    "gst_no VARCHAR(30)", "created_at TIMESTAMP DEFAULT NOW()"):
            cur.execute(f"ALTER TABLE companies ADD COLUMN IF NOT EXISTS {col}")
        # Existing companies (e.g. Amar) stay fully active: no block, no expiry.
        cur.execute("UPDATE companies SET is_blocked=FALSE WHERE is_blocked IS NULL")
        for col in ("doc_type VARCHAR(20) DEFAULT 'INDENT'",
                    "customer_id INT", "customer_name VARCHAR(150)",
                    "total_amount NUMERIC(12,2) DEFAULT 0",
                    "tender_mode VARCHAR(60)", "remarks VARCHAR(255)"):
            cur.execute(f"ALTER TABLE indents ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "indents") else None
        for col in ("rate NUMERIC(12,2) DEFAULT 0", "amount NUMERIC(12,2) DEFAULT 0"):
            cur.execute(f"ALTER TABLE indent_items ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "indent_items") else None
        for col in ("rate NUMERIC(12,2) DEFAULT 0", "amount NUMERIC(12,2) DEFAULT 0"):
            cur.execute(f"ALTER TABLE stock_ledger ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "stock_ledger") else None
        cur.execute("ALTER TABLE items ADD COLUMN IF NOT EXISTS avg_cost NUMERIC(12,2) DEFAULT 0") if _table_exists(cur, "items") else None
        cur.execute("ALTER TABLE items ADD COLUMN IF NOT EXISTS last_grn_date DATE") if _table_exists(cur, "items") else None
        cur.execute("""CREATE TABLE IF NOT EXISTS master_admins (
            id SERIAL PRIMARY KEY, user_id VARCHAR(60) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL, full_name VARCHAR(100),
            is_active BOOLEAN DEFAULT TRUE, last_login TIMESTAMP,
            created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS system_settings (
            key VARCHAR(80) PRIMARY KEY, value TEXT,
            updated_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS company_features (
            id SERIAL PRIMARY KEY,
            company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            feature_key VARCHAR(60) NOT NULL, is_enabled BOOLEAN DEFAULT FALSE,
            updated_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, feature_key))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS company_memberships (
            id SERIAL PRIMARY KEY,
            company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            plan VARCHAR(50), start_date DATE, end_date DATE,
            amount NUMERIC(12,2) DEFAULT 0, note VARCHAR(255),
            created_at TIMESTAMP DEFAULT NOW())""")
        # Hidden-feature tables (code ready, OFF by default via company_features)
        cur.execute("""CREATE TABLE IF NOT EXISTS recipes (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            name VARCHAR(150) NOT NULL, selling_price NUMERIC(12,2) DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS recipe_items (
            id SERIAL PRIMARY KEY, recipe_id INT REFERENCES recipes(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), qty NUMERIC(12,3) NOT NULL)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS loyalty_members (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            customer_id INT REFERENCES customers(id), points INT DEFAULT 0,
            created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, customer_id))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS aggregator_orders (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            platform VARCHAR(50), order_no VARCHAR(80), amount NUMERIC(12,2) DEFAULT 0,
            status VARCHAR(30) DEFAULT 'NEW', order_date DATE DEFAULT CURRENT_DATE,
            created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS message_queue (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            channel VARCHAR(30) DEFAULT 'WHATSAPP', recipient VARCHAR(60),
            message TEXT, status VARCHAR(20) DEFAULT 'QUEUED',
            created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS invoice_scan_drafts (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            supplier_name VARCHAR(150), invoice_no VARCHAR(100),
            amount NUMERIC(12,2) DEFAULT 0, raw_text TEXT,
            status VARCHAR(20) DEFAULT 'DRAFT', created_by INT REFERENCES users(id),
            created_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("INSERT INTO app_schema_migrations (version) VALUES (4) ON CONFLICT DO NOTHING")
        conn.commit()

    # ---- v5: company-wise user_id + PIN login ----
    # Boss ki dikkat: nayi company banate time "admin already exists" error,
    # kyunki purani DB mein users.user_id par GLOBAL unique tha. Har company
    # ka admin "admin" hi rahega — unique ab (company_id, user_id) par hai.
    cur.execute("SELECT to_regclass('users')")
    if cur.fetchone()[0]:
        # Sirf user_id wali purani global unique constraints hatao (safe:
        # pehle composite unique pakka karo, data bilkul nahi chhuta).
        cur.execute("""SELECT con.conname FROM pg_constraint con
                       JOIN pg_class rel ON rel.oid=con.conrelid
                       WHERE rel.relname='users' AND con.contype='u'
                         AND (SELECT array_agg(att.attname::text ORDER BY att.attname::text)
                              FROM unnest(con.conkey) k
                              JOIN pg_attribute att
                                ON att.attrelid=rel.oid AND att.attnum=k)
                             = ARRAY['user_id']""")
        old_constraints = [r[0] for r in cur.fetchall()]
        # Sirf user_id par bane purane unique index bhi (constraint wale nahi)
        cur.execute("""SELECT indexname FROM pg_indexes
                       WHERE tablename='users'
                         AND indexdef ILIKE 'CREATE UNIQUE INDEX%'
                         AND indexdef ILIKE '%(user_id)%'
                         AND indexname NOT IN
                             (SELECT conname FROM pg_constraint
                              WHERE conrelid='users'::regclass)""")
        old_indexes = [r[0] for r in cur.fetchall()]
        for name in old_constraints:
            cur.execute(f'ALTER TABLE users DROP CONSTRAINT IF EXISTS "{name}"')
        for name in old_indexes:
            cur.execute(f'DROP INDEX IF EXISTS "{name}"')
        cur.execute("""CREATE UNIQUE INDEX IF NOT EXISTS users_company_user_unique
                       ON users (company_id, user_id)""")
        # PIN login columns (additive)
        for col in ("pin_hash VARCHAR(255)",
                    "pin_failed_attempts INT DEFAULT 0",
                    "pin_locked_until TIMESTAMP"):
            cur.execute(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col}")
        cur.execute("""CREATE TABLE IF NOT EXISTS pin_login_attempts (
            id SERIAL PRIMARY KEY,
            company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            success BOOLEAN DEFAULT FALSE,
            attempted_at TIMESTAMP DEFAULT NOW())""")
        cur.execute("""CREATE INDEX IF NOT EXISTS pin_attempts_company_time
                       ON pin_login_attempts (company_id, attempted_at)""")
        cur.execute("INSERT INTO app_schema_migrations (version) VALUES (5) ON CONFLICT DO NOTHING")
        conn.commit()
    cur.close()
