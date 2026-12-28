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
    cur.execute("SELECT to_regclass('department_items')")
    if cur.fetchone()[0]:
        cur.execute("ALTER TABLE department_items ADD COLUMN IF NOT EXISTS fixed_qty NUMERIC(10,2)")
        conn.commit()
    cur.close()
    return conn
