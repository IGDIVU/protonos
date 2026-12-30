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

    # ---- v6: pro backend — staff/salary, KOT/table, PO, godown, audit,
    # accounts, CRM/loyalty, approvals (additive only, sab company-wise) ----
    cur.execute("SELECT to_regclass('companies')")
    if cur.fetchone()[0]:
        v6_tables = [
        # Staff + salary
        """CREATE TABLE IF NOT EXISTS staff (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            user_id INT REFERENCES users(id), name VARCHAR(150) NOT NULL,
            role VARCHAR(60), department_id INT REFERENCES departments(id),
            phone VARCHAR(30), joining_date DATE, salary_type VARCHAR(20) DEFAULT 'MONTHLY',
            monthly_salary NUMERIC(12,2) DEFAULT 0, daily_wage NUMERIC(12,2) DEFAULT 0,
            overtime_rate NUMERIC(12,2) DEFAULT 0, bank_name VARCHAR(100),
            bank_account VARCHAR(40), bank_ifsc VARCHAR(20), upi_id VARCHAR(80),
            is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW())""",
        """CREATE TABLE IF NOT EXISTS attendance (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            staff_id INT REFERENCES staff(id) ON DELETE CASCADE,
            att_date DATE NOT NULL, status VARCHAR(20) DEFAULT 'PRESENT',
            check_in TIME, check_out TIME, overtime_hours NUMERIC(6,2) DEFAULT 0,
            remarks VARCHAR(255), marked_by INT REFERENCES users(id),
            created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, staff_id, att_date))""",
        """CREATE TABLE IF NOT EXISTS salary_advances (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            staff_id INT REFERENCES staff(id) ON DELETE CASCADE,
            advance_date DATE DEFAULT CURRENT_DATE, amount NUMERIC(12,2) NOT NULL,
            recovered NUMERIC(12,2) DEFAULT 0, remarks VARCHAR(255),
            created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""",
        """CREATE TABLE IF NOT EXISTS salary_slips (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            staff_id INT REFERENCES staff(id) ON DELETE CASCADE,
            period_month INT NOT NULL, period_year INT NOT NULL,
            present_days NUMERIC(6,2) DEFAULT 0, absent_days NUMERIC(6,2) DEFAULT 0,
            half_days NUMERIC(6,2) DEFAULT 0, leave_days NUMERIC(6,2) DEFAULT 0,
            overtime_hours NUMERIC(8,2) DEFAULT 0, gross_amount NUMERIC(12,2) DEFAULT 0,
            overtime_amount NUMERIC(12,2) DEFAULT 0, advance_deduction NUMERIC(12,2) DEFAULT 0,
            other_deduction NUMERIC(12,2) DEFAULT 0, net_payable NUMERIC(12,2) DEFAULT 0,
            status VARCHAR(20) DEFAULT 'DRAFT', paid_date DATE, payment_mode VARCHAR(30),
            remarks VARCHAR(255), created_by INT REFERENCES users(id),
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(company_id, staff_id, period_month, period_year))""",
        # Tables / KOT / billing deep
        """CREATE TABLE IF NOT EXISTS dining_tables (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            name VARCHAR(60) NOT NULL, seats INT DEFAULT 4, area VARCHAR(60),
            status VARCHAR(20) DEFAULT 'FREE', is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, name))""",
        """CREATE TABLE IF NOT EXISTS kot_orders (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            kot_no VARCHAR(40), table_id INT REFERENCES dining_tables(id),
            department_id INT REFERENCES departments(id),
            order_type VARCHAR(20) DEFAULT 'DINE_IN', status VARCHAR(20) DEFAULT 'OPEN',
            bill_id INT REFERENCES sales_bills(id), remarks VARCHAR(255),
            created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW())""",
        """CREATE TABLE IF NOT EXISTS kot_items (
            id SERIAL PRIMARY KEY, kot_id INT REFERENCES kot_orders(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), recipe_id INT REFERENCES recipes(id),
            name VARCHAR(150), qty NUMERIC(12,2) NOT NULL, rate NUMERIC(12,2) DEFAULT 0,
            status VARCHAR(20) DEFAULT 'PENDING', remarks VARCHAR(255))""",
        """CREATE TABLE IF NOT EXISTS bill_payments (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            bill_id INT REFERENCES sales_bills(id) ON DELETE CASCADE,
            tender_mode VARCHAR(60) DEFAULT 'CASH', amount NUMERIC(12,2) NOT NULL,
            reference VARCHAR(100), created_by INT REFERENCES users(id),
            created_at TIMESTAMP DEFAULT NOW())""",
        """CREATE TABLE IF NOT EXISTS cashier_sessions (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            user_id INT REFERENCES users(id), shift_name VARCHAR(60) DEFAULT 'GENERAL',
            opened_at TIMESTAMP DEFAULT NOW(), closed_at TIMESTAMP,
            opening_cash NUMERIC(12,2) DEFAULT 0, closing_cash NUMERIC(12,2),
            expected_cash NUMERIC(12,2), difference NUMERIC(12,2),
            status VARCHAR(20) DEFAULT 'OPEN', remarks VARCHAR(255))""",
        # Purchase order + supplier ledger
        """CREATE TABLE IF NOT EXISTS purchase_orders (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            po_no VARCHAR(40), po_date DATE DEFAULT CURRENT_DATE,
            supplier_id INT REFERENCES suppliers(id), status VARCHAR(20) DEFAULT 'DRAFT',
            expected_date DATE, total_amount NUMERIC(12,2) DEFAULT 0,
            remarks VARCHAR(255), approved_by INT REFERENCES users(id),
            created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""",
        """CREATE TABLE IF NOT EXISTS purchase_order_items (
            id SERIAL PRIMARY KEY, po_id INT REFERENCES purchase_orders(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), qty NUMERIC(12,2) NOT NULL,
            received_qty NUMERIC(12,2) DEFAULT 0, rate NUMERIC(12,2) DEFAULT 0,
            tax_percent NUMERIC(5,2) DEFAULT 0, line_total NUMERIC(12,2) DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS supplier_payments (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            supplier_id INT REFERENCES suppliers(id), payment_date DATE DEFAULT CURRENT_DATE,
            amount NUMERIC(12,2) NOT NULL, payment_mode VARCHAR(30) DEFAULT 'BANK',
            reference VARCHAR(100), grn_id INT REFERENCES grn(id), remarks VARCHAR(255),
            created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""",
        # Godown / transfer / stock audit
        """CREATE TABLE IF NOT EXISTS godowns (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL, address TEXT, is_main BOOLEAN DEFAULT FALSE,
            is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(company_id, name))""",
        """CREATE TABLE IF NOT EXISTS godown_stock (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            godown_id INT REFERENCES godowns(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), qty NUMERIC(12,2) DEFAULT 0,
            updated_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, godown_id, item_id))""",
        """CREATE TABLE IF NOT EXISTS stock_transfers (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            transfer_date DATE DEFAULT CURRENT_DATE,
            from_godown_id INT REFERENCES godowns(id),
            to_godown_id INT REFERENCES godowns(id),
            to_department_id INT REFERENCES departments(id),
            status VARCHAR(20) DEFAULT 'DONE', remarks VARCHAR(255),
            created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""",
        """CREATE TABLE IF NOT EXISTS stock_transfer_items (
            id SERIAL PRIMARY KEY, transfer_id INT REFERENCES stock_transfers(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), qty NUMERIC(12,2) NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS stock_audits (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            audit_date DATE DEFAULT CURRENT_DATE, status VARCHAR(20) DEFAULT 'DRAFT',
            remarks VARCHAR(255), created_by INT REFERENCES users(id),
            approved_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""",
        """CREATE TABLE IF NOT EXISTS stock_audit_items (
            id SERIAL PRIMARY KEY, audit_id INT REFERENCES stock_audits(id) ON DELETE CASCADE,
            item_id INT REFERENCES items(id), system_qty NUMERIC(12,2) DEFAULT 0,
            physical_qty NUMERIC(12,2) DEFAULT 0, variance NUMERIC(12,2) DEFAULT 0,
            rate NUMERIC(12,2) DEFAULT 0, variance_value NUMERIC(12,2) DEFAULT 0)""",
        # Approvals (discount, wastage, price change, PO...)
        """CREATE TABLE IF NOT EXISTS approvals (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            approval_type VARCHAR(40) NOT NULL, entity VARCHAR(60), entity_id INT,
            title VARCHAR(200), details TEXT, amount NUMERIC(12,2) DEFAULT 0,
            status VARCHAR(20) DEFAULT 'PENDING',
            requested_by INT REFERENCES users(id), decided_by INT REFERENCES users(id),
            decided_at TIMESTAMP, created_at TIMESTAMP DEFAULT NOW())""",
        # Accounts
        """CREATE TABLE IF NOT EXISTS expense_categories (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL, is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, name))""",
        """CREATE TABLE IF NOT EXISTS expense_entries (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            entry_date DATE DEFAULT CURRENT_DATE, entry_type VARCHAR(20) DEFAULT 'EXPENSE',
            category_id INT REFERENCES expense_categories(id), category_name VARCHAR(100),
            amount NUMERIC(12,2) NOT NULL, payment_mode VARCHAR(30) DEFAULT 'CASH',
            paid_to VARCHAR(150), bill_no VARCHAR(80), remarks VARCHAR(255),
            created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW())""",
        """CREATE TABLE IF NOT EXISTS customer_ledger (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            customer_id INT REFERENCES customers(id) ON DELETE CASCADE,
            entry_date DATE DEFAULT CURRENT_DATE, entry_type VARCHAR(20) DEFAULT 'SALE',
            debit NUMERIC(12,2) DEFAULT 0, credit NUMERIC(12,2) DEFAULT 0,
            balance_after NUMERIC(12,2) DEFAULT 0, ref_type VARCHAR(40), ref_id INT,
            remarks VARCHAR(255), created_by INT REFERENCES users(id),
            created_at TIMESTAMP DEFAULT NOW())""",
        # CRM / loyalty / offers
        """CREATE TABLE IF NOT EXISTS coupons (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            code VARCHAR(40) NOT NULL, title VARCHAR(150),
            discount_type VARCHAR(20) DEFAULT 'PERCENT', discount_value NUMERIC(12,2) DEFAULT 0,
            min_bill NUMERIC(12,2) DEFAULT 0, max_discount NUMERIC(12,2) DEFAULT 0,
            valid_from DATE, valid_to DATE, usage_limit INT DEFAULT 0, used_count INT DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(company_id, code))""",
        """CREATE TABLE IF NOT EXISTS loyalty_transactions (
            id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
            customer_id INT REFERENCES customers(id) ON DELETE CASCADE,
            bill_id INT REFERENCES sales_bills(id), points_change INT NOT NULL,
            balance_after INT DEFAULT 0, remarks VARCHAR(255),
            created_at TIMESTAMP DEFAULT NOW())""",
        ]
        for ddl in v6_tables:
            cur.execute(ddl)
        # Additive columns on existing tables
        for col in ("birthday DATE", "anniversary DATE",
                    "wallet_balance NUMERIC(12,2) DEFAULT 0",
                    "loyalty_points INT DEFAULT 0"):
            cur.execute(f"ALTER TABLE customers ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "customers") else None
        for col in ("table_id INT", "kot_id INT", "coupon_code VARCHAR(40)",
                    "coupon_discount NUMERIC(12,2) DEFAULT 0",
                    "discount_approved_by INT", "session_id INT",
                    "merged_into INT", "split_from INT"):
            cur.execute(f"ALTER TABLE sales_bills ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "sales_bills") else None
        for col in ("po_id INT", "payment_status VARCHAR(20) DEFAULT 'UNPAID'",
                    "paid_amount NUMERIC(12,2) DEFAULT 0"):
            cur.execute(f"ALTER TABLE grn ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "grn") else None
        for col in ("opening_balance NUMERIC(12,2) DEFAULT 0",
                    "outstanding NUMERIC(12,2) DEFAULT 0"):
            cur.execute(f"ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "suppliers") else None
        for col in ("unit_conversion NUMERIC(12,3) DEFAULT 1",
                    "alternate_unit VARCHAR(20)", "min_margin_percent NUMERIC(5,2) DEFAULT 0"):
            cur.execute(f"ALTER TABLE items ADD COLUMN IF NOT EXISTS {col}") if _table_exists(cur, "items") else None
        # Default expense categories + main godown har company ke liye
        for cat in ("Rent", "Electricity", "Gas/Fuel", "Salary", "Transport",
                    "Repair/Maintenance", "Packing", "Marketing", "Miscellaneous"):
            cur.execute("""INSERT INTO expense_categories (company_id, name)
                           SELECT id, %s FROM companies ON CONFLICT DO NOTHING""", (cat,))
        cur.execute("""INSERT INTO godowns (company_id, name, is_main)
                       SELECT id, 'Main Store', TRUE FROM companies
                       ON CONFLICT DO NOTHING""")
        cur.execute("INSERT INTO app_schema_migrations (version) VALUES (6) ON CONFLICT DO NOTHING")
        conn.commit()

    # ---- v7: GoFrugal-style deep tabbed masters (additive only) ----
    # Boss: "customer or department create karenge tab sab chahiye" — har
    # master ke saare tabs/fields. Sirf naye columns/tables, data safe.
    cur.execute("SELECT to_regclass('companies')")
    if cur.fetchone()[0]:
        v7_columns = {
            "items": (
                "code VARCHAR(40)", "product_type VARCHAR(20) DEFAULT 'STANDARD'",
                "batch_expiry_details VARCHAR(20) DEFAULT 'NOT_REQUIRED'",
                "expiry_date_format VARCHAR(20) DEFAULT 'NONE'",
                "batch_expiry_optional VARCHAR(20) DEFAULT 'NOT_APPLICABLE'",
                "company_scope VARCHAR(20) DEFAULT 'ALL'",
                "division_scope VARCHAR(20) DEFAULT 'ALL'",
                "min_sale_qty NUMERIC(12,2) DEFAULT 0",
                "allow_rate_edit VARCHAR(5) DEFAULT 'YES'",
                "decimals_required VARCHAR(10) DEFAULT 'QTY'",
                "max_discount_percent NUMERIC(5,2) DEFAULT 0",
                "purchase_gst_on VARCHAR(20) DEFAULT 'PURCHASE_RATE'",
                "purchase_abatement NUMERIC(5,2) DEFAULT 0",
                "sales_gst_on VARCHAR(20) DEFAULT 'SELLING_RATE'",
                "sales_abatement NUMERIC(5,2) DEFAULT 0",
                "rate_inclusive_tax VARCHAR(5) DEFAULT 'YES'",
                "extra_cess NUMERIC(12,2) DEFAULT 0",
                "gst_uom VARCHAR(20) DEFAULT 'UNITS'",
                "price_maintain_by VARCHAR(20) DEFAULT 'MULTIPLE'",
                "rack_no VARCHAR(40)", "shelf_life_days INT DEFAULT 0",
                "remarks TEXT",
                "barcode_print_profile VARCHAR(80) DEFAULT 'Default Profile'",
                "barcode_manual_matrix VARCHAR(5) DEFAULT 'NO'",
                "barcode_gen_profile VARCHAR(80) DEFAULT 'Default Profile'",
                "barcode_label_required VARCHAR(5) DEFAULT 'YES'",
                "barcode_print_qty INT DEFAULT 1",
                "is_weighable VARCHAR(5) DEFAULT 'NO'",
                "sell_by VARCHAR(10) DEFAULT 'NONE'",
                "pack_size NUMERIC(12,2) DEFAULT 0",
                "image_data TEXT",
                "preparation_status VARCHAR(20) DEFAULT 'TRADE_AS_IS'",
                "parent_item_id INT", "repack_conversion VARCHAR(20) DEFAULT 'GRAMS'",
                "repack_qty NUMERIC(12,3) DEFAULT 0",
                "reorder_type VARCHAR(20) DEFAULT 'MANUAL'",
                "reorder_formula VARCHAR(20) DEFAULT 'NONE'",
                "avg_sales_days INT DEFAULT 0", "main_supplier_id INT",
                "attr_brand VARCHAR(100)", "attr_product VARCHAR(100)",
                "attr_product_type VARCHAR(100)", "attr_size VARCHAR(60)",
                "attr_colour VARCHAR(60)", "attr_flavour VARCHAR(60)",
                "activity_status VARCHAR(20) DEFAULT 'REGULAR'",
                "allow_purchase VARCHAR(5) DEFAULT 'YES'",
                "allow_sales VARCHAR(5) DEFAULT 'YES'",
                "allow_sales_return VARCHAR(5) DEFAULT 'YES'",
                "change_selling_allowed VARCHAR(5) DEFAULT 'YES'",
                "allow_matrix_price VARCHAR(5) DEFAULT 'YES'",
                "active_from DATE", "active_to DATE",
            ),
            "suppliers": (
                "address2 TEXT", "address3 TEXT", "contact_person VARCHAR(100)",
                "mobile VARCHAR(30)", "alt_phone VARCHAR(30)",
                "website VARCHAR(150)", "bank_name VARCHAR(100)",
                "bank_account VARCHAR(40)", "bank_ifsc VARCHAR(20)",
                "upi_id VARCHAR(80)", "remarks TEXT",
                "activity_status VARCHAR(20) DEFAULT 'ACTIVE'",
                "distributor_category_id INT",
                "gst_reg_type VARCHAR(20) DEFAULT 'REGULAR'",
                "aadhar_no VARCHAR(20)", "location_type VARCHAR(20) DEFAULT 'LOCAL'",
                "tds_tcs_rate NUMERIC(5,2) DEFAULT 0",
                "tds_from_first_bill VARCHAR(5) DEFAULT 'NO'",
                "tds_not_applicable VARCHAR(5) DEFAULT 'NO'",
                "tds_na_reason VARCHAR(255)",
                "credit_limit NUMERIC(12,2) DEFAULT 0",
            ),
            "customers": (
                "address2 TEXT", "address3 TEXT", "pincode VARCHAR(12)",
                "landmark VARCHAR(150)", "customer_category_id INT",
                "activity_status VARCHAR(20) DEFAULT 'ACTIVE'",
                "alt_phone VARCHAR(30)", "contact_person VARCHAR(100)",
                "remarks TEXT", "pan_no VARCHAR(20)", "state VARCHAR(100)",
                "gst_reg_type VARCHAR(20) DEFAULT 'REGULAR'",
                "aadhar_no VARCHAR(20)", "location_type VARCHAR(20) DEFAULT 'LOCAL'",
                "tds_tcs_rate NUMERIC(5,2) DEFAULT 0",
                "tds_from_first_bill VARCHAR(5) DEFAULT 'NO'",
                "tds_not_applicable VARCHAR(5) DEFAULT 'NO'",
                "tds_na_reason VARCHAR(255)",
                "credit_days INT DEFAULT 0",
                "discount_percent NUMERIC(5,2) DEFAULT 0",
                "price_level VARCHAR(20) DEFAULT 'RETAIL'",
            ),
            "departments": (
                "code VARCHAR(30)", "dept_type VARCHAR(20) DEFAULT 'KITCHEN'",
                "incharge_name VARCHAR(100)", "incharge_phone VARCHAR(30)",
                "location VARCHAR(150)", "godown_id INT",
                "indent_allowed VARCHAR(5) DEFAULT 'YES'",
                "indent_approval_required VARCHAR(5) DEFAULT 'NO'",
                "daily_indent_limit NUMERIC(12,2) DEFAULT 0", "remarks TEXT",
            ),
            "item_categories": (
                "code VARCHAR(30)", "parent_name VARCHAR(100)",
                "gst_percent NUMERIC(5,2) DEFAULT 0",
                "margin_percent NUMERIC(5,2) DEFAULT 0", "remarks TEXT",
            ),
            "manufacturers": (
                "code VARCHAR(30)", "address TEXT", "city VARCHAR(100)",
                "state VARCHAR(100)", "pincode VARCHAR(12)",
                "contact_person VARCHAR(100)", "mobile VARCHAR(30)",
                "email VARCHAR(150)", "website VARCHAR(150)",
                "gst_no VARCHAR(30)", "pan_no VARCHAR(20)",
            ),
            "areas": (
                "code VARCHAR(30)", "state VARCHAR(100)", "pincode VARCHAR(12)",
                "delivery_charge NUMERIC(12,2) DEFAULT 0",
                "min_order NUMERIC(12,2) DEFAULT 0", "remarks TEXT",
            ),
            "tender_modes": (
                "code VARCHAR(30)", "tender_type VARCHAR(20) DEFAULT 'CASH'",
                "surcharge_percent NUMERIC(5,2) DEFAULT 0",
            ),
            "godowns": (
                "code VARCHAR(30)", "city VARCHAR(100)", "state VARCHAR(100)",
                "pincode VARCHAR(12)", "incharge_name VARCHAR(100)",
                "incharge_phone VARCHAR(30)",
            ),
            "dining_tables": ("code VARCHAR(30)", "floor VARCHAR(40)"),
            "staff": (
                "code VARCHAR(30)", "email VARCHAR(150)", "address TEXT",
                "pan_no VARCHAR(20)", "aadhar_no VARCHAR(20)",
            ),
            "gst_masters": ("cess_percent NUMERIC(5,2) DEFAULT 0",),
        }
        for table, cols in v7_columns.items():
            if _table_exists(cur, table):
                for col in cols:
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col}")
        v7_tables = [
            """CREATE TABLE IF NOT EXISTS customer_categories (
                id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
                code VARCHAR(30), name VARCHAR(100) NOT NULL,
                discount_percent NUMERIC(5,2) DEFAULT 0,
                credit_limit NUMERIC(12,2) DEFAULT 0, credit_days INT DEFAULT 0,
                remarks TEXT, is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, name))""",
            """CREATE TABLE IF NOT EXISTS distributor_categories (
                id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
                code VARCHAR(30), name VARCHAR(100) NOT NULL,
                markup_percent NUMERIC(5,2) DEFAULT 0,
                discount_percent NUMERIC(5,2) DEFAULT 0, credit_days INT DEFAULT 0,
                remarks TEXT, is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, name))""",
            """CREATE TABLE IF NOT EXISTS unit_conversions (
                id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
                from_unit VARCHAR(20) NOT NULL, to_unit VARCHAR(20) NOT NULL,
                factor NUMERIC(14,4) NOT NULL, remarks TEXT,
                is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(),
                UNIQUE(company_id, from_unit, to_unit))""",
            """CREATE TABLE IF NOT EXISTS salesmen (
                id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
                code VARCHAR(30), name VARCHAR(150) NOT NULL, phone VARCHAR(30),
                email VARCHAR(150), area_id INT REFERENCES areas(id),
                commission_percent NUMERIC(5,2) DEFAULT 0,
                target_amount NUMERIC(12,2) DEFAULT 0,
                is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS counters (
                id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE,
                code VARCHAR(30), name VARCHAR(100) NOT NULL,
                counter_type VARCHAR(20) DEFAULT 'BILLING', location VARCHAR(150),
                is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(),
                UNIQUE(company_id, name))""",
        ]
        for ddl in v7_tables:
            cur.execute(ddl)
        cur.execute("INSERT INTO app_schema_migrations (version) VALUES (7) ON CONFLICT DO NOTHING")
        conn.commit()

    # ---- v8: Stock Transfer — departments hi customer hain (additive) ----
    # Boss: "sale ko stock transfer me convert kardo, departments hi customer
    # hai unko hi sale karna hai". Transfer sales_bills mein bill_type=
    # 'TRANSFER' + department_id ke saath save hoga, purani SALE entries
    # waise hi rahengi. Item search tez karne ke liye name par index.
    cur.execute("SELECT to_regclass('companies')")
    if cur.fetchone()[0]:
        if _table_exists(cur, "sales_bills"):
            # Bill Entry flow (Boss ke screenshot): tender popup, counter,
            # cash discount, salesman — sab additive.
            for col in ("department_id INT REFERENCES departments(id)",
                        "counter_name VARCHAR(60) DEFAULT 'Main Counter'",
                        "salesman_id INT",
                        "rrn VARCHAR(40)",
                        "surcharge_amount NUMERIC(12,2) DEFAULT 0",
                        "advance_amount NUMERIC(12,2) DEFAULT 0",
                        "cash_discount_percent NUMERIC(5,2) DEFAULT 0",
                        "cash_discount_amount NUMERIC(12,2) DEFAULT 0",
                        "shipping_details TEXT"):
                cur.execute(f"ALTER TABLE sales_bills ADD COLUMN IF NOT EXISTS {col}")
        if _table_exists(cur, "sales_bill_items"):
            for col in ("salesman_id INT", "mrp NUMERIC(12,2) DEFAULT 0",
                        "item_code VARCHAR(40)"):
                cur.execute(f"ALTER TABLE sales_bill_items ADD COLUMN IF NOT EXISTS {col}")
        if _table_exists(cur, "departments"):
            # Customer Details panel: department hi customer hai
            for col in ("door_flat VARCHAR(100)", "street VARCHAR(150)",
                        "landmark VARCHAR(150)", "city VARCHAR(100)",
                        "category VARCHAR(60)",
                        "credit_limit NUMERIC(12,2) DEFAULT 0",
                        "outstanding NUMERIC(12,2) DEFAULT 0",
                        "shipping_address TEXT"):
                cur.execute(f"ALTER TABLE departments ADD COLUMN IF NOT EXISTS {col}")
        if _table_exists(cur, "items"):
            cur.execute("CREATE INDEX IF NOT EXISTS items_company_name_idx "
                        "ON items (company_id, lower(name))")
        # Purchase Entry (Boss ke screenshot) — GRN header ke saare fields
        if _table_exists(cur, "grn"):
            for col in ("grn_type VARCHAR(30) DEFAULT 'DIRECT'",
                        "parcel_no VARCHAR(60)",
                        "tax_mode VARCHAR(20) DEFAULT 'EXCLUSIVE'",
                        "formula_id VARCHAR(40)",
                        "dist_code VARCHAR(30)",
                        "rate_deductions NUMERIC(12,2) DEFAULT 0",
                        "scheme_discount NUMERIC(12,2) DEFAULT 0",
                        "cash_discount NUMERIC(12,2) DEFAULT 0",
                        "round_off NUMERIC(12,2) DEFAULT 0",
                        "counter_name VARCHAR(60) DEFAULT 'Main Counter'",
                        "modified_by INT", "modified_at TIMESTAMP",
                        "narration TEXT", "is_temp BOOLEAN DEFAULT FALSE"):
                cur.execute(f"ALTER TABLE grn ADD COLUMN IF NOT EXISTS {col}")
        if _table_exists(cur, "grn_items"):
            for col in ("batch_no VARCHAR(60)", "expiry_date DATE",
                        "mrp NUMERIC(12,2) DEFAULT 0",
                        "selling_price NUMERIC(12,2) DEFAULT 0",
                        "item_code VARCHAR(40)", "hsn_code VARCHAR(20)"):
                cur.execute(f"ALTER TABLE grn_items ADD COLUMN IF NOT EXISTS {col}")
        if _table_exists(cur, "suppliers"):
            cur.execute("ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS "
                        "area VARCHAR(100)")
        if _table_exists(cur, "items"):
            cur.execute("ALTER TABLE items ADD COLUMN IF NOT EXISTS "
                        "alias_name VARCHAR(150)")
        cur.execute("INSERT INTO app_schema_migrations (version) VALUES (8) ON CONFLICT DO NOTHING")
        conn.commit()
    cur.close()
