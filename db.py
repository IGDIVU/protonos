import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

def get_db():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    conn = psycopg2.connect(database_url)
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
    cur.close()
    return conn
