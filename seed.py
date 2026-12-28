from db import get_db
from werkzeug.security import generate_password_hash

conn = get_db()
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS companies (id SERIAL PRIMARY KEY, code VARCHAR(20) UNIQUE NOT NULL, name VARCHAR(100) NOT NULL);
CREATE TABLE IF NOT EXISTS departments (id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE, name VARCHAR(100) NOT NULL, is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW());
CREATE TABLE IF NOT EXISTS users (id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE, user_id VARCHAR(50) NOT NULL, password_hash VARCHAR(255) NOT NULL, full_name VARCHAR(100), role VARCHAR(30) NOT NULL, is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, user_id));
CREATE TABLE IF NOT EXISTS user_permissions (id SERIAL PRIMARY KEY, user_id INT REFERENCES users(id) ON DELETE CASCADE, permission VARCHAR(50) NOT NULL, UNIQUE(user_id, permission));
CREATE TABLE IF NOT EXISTS items (id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE, name VARCHAR(150) NOT NULL, item_type VARCHAR(10) DEFAULT 'VEG', category VARCHAR(80), unit VARCHAR(20) DEFAULT 'KG', icon_url VARCHAR(255), is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW());
CREATE TABLE IF NOT EXISTS department_items (id SERIAL PRIMARY KEY, department_id INT REFERENCES departments(id) ON DELETE CASCADE, item_id INT REFERENCES items(id) ON DELETE CASCADE, fixed_qty NUMERIC(10,2), UNIQUE(department_id, item_id));
CREATE TABLE IF NOT EXISTS indents (id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE, department_id INT REFERENCES departments(id), indent_type VARCHAR(20) NOT NULL, indent_date DATE NOT NULL, status VARCHAR(20) DEFAULT 'PENDING', created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW(), authorized_by INT REFERENCES users(id), authorized_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS indent_items (id SERIAL PRIMARY KEY, indent_id INT REFERENCES indents(id) ON DELETE CASCADE, item_id INT REFERENCES items(id), qty NUMERIC(10,2) NOT NULL, approved_qty NUMERIC(10,2), issued_qty NUMERIC(10,2), remarks VARCHAR(255));
CREATE TABLE IF NOT EXISTS stock (id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE, item_id INT REFERENCES items(id), qty NUMERIC(12,2) DEFAULT 0, updated_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, item_id));
CREATE TABLE IF NOT EXISTS stock_ledger (id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE, item_id INT REFERENCES items(id), ref_type VARCHAR(20) NOT NULL, ref_id INT, department_id INT REFERENCES departments(id), qty_change NUMERIC(12,2) NOT NULL, balance_after NUMERIC(12,2), remarks VARCHAR(255), created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW());
CREATE TABLE IF NOT EXISTS suppliers (id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE, code VARCHAR(30), name VARCHAR(150) NOT NULL, phone VARCHAR(30), email VARCHAR(150), address TEXT, gst_no VARCHAR(30), state VARCHAR(100), discount_percent NUMERIC(5,2) DEFAULT 0, purchase_type VARCHAR(20) DEFAULT 'CREDIT', is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT NOW(), UNIQUE(company_id, code));
CREATE TABLE IF NOT EXISTS grn (id SERIAL PRIMARY KEY, company_id INT REFERENCES companies(id) ON DELETE CASCADE, grn_date DATE NOT NULL DEFAULT CURRENT_DATE, invoice_date DATE, supplier_id INT REFERENCES suppliers(id), supplier_name VARCHAR(150), invoice_no VARCHAR(100), gst_number VARCHAR(30), purchase_type VARCHAR(20) DEFAULT 'CREDIT', gross_amount NUMERIC(12,2) DEFAULT 0, discount_amount NUMERIC(12,2) DEFAULT 0, gst_amount NUMERIC(12,2) DEFAULT 0, freight NUMERIC(12,2) DEFAULT 0, invoice_amount NUMERIC(12,2) DEFAULT 0, remarks VARCHAR(255), created_by INT REFERENCES users(id), created_at TIMESTAMP DEFAULT NOW());
CREATE TABLE IF NOT EXISTS grn_items (id SERIAL PRIMARY KEY, grn_id INT REFERENCES grn(id) ON DELETE CASCADE, item_id INT REFERENCES items(id), qty NUMERIC(12,2) NOT NULL, free_qty NUMERIC(12,2) DEFAULT 0, rate NUMERIC(12,2), tax_percent NUMERIC(5,2) DEFAULT 0, discount_amount NUMERIC(12,2) DEFAULT 0, tax_amount NUMERIC(12,2) DEFAULT 0, line_total NUMERIC(12,2) DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS grn_supplier_invoice_unique ON grn (company_id, supplier_id, invoice_no) WHERE supplier_id IS NOT NULL AND invoice_no IS NOT NULL;
""")

# Migration: add fixed_qty column to existing department_items table
cur.execute("ALTER TABLE department_items ADD COLUMN IF NOT EXISTS fixed_qty NUMERIC(10,2);")
cur.execute("ALTER TABLE items ADD COLUMN IF NOT EXISTS item_type VARCHAR(10) DEFAULT 'VEG';")
cur.execute("UPDATE items SET item_type=CASE WHEN category IS NULL THEN 'STORE' ELSE 'VEG' END WHERE item_type IS NULL;")
cur.execute("INSERT INTO app_schema_migrations (version) VALUES (2) ON CONFLICT DO NOTHING;")

cur.execute("SELECT id FROM companies WHERE code='AMAR'")
row = cur.fetchone()
if row:
    company_id = row[0]
else:
    cur.execute("INSERT INTO companies (code, name) VALUES ('AMAR','Amar Restaurant') RETURNING id")
    company_id = cur.fetchone()[0]

dept_names = ['Tandoor','Chinese','Chaat','Juice','Bakery','Main Kitchen','Store','Bar']
cur.execute("SELECT COUNT(*) FROM departments WHERE company_id=%s", (company_id,))
if cur.fetchone()[0] == 0:
    for d in dept_names:
        cur.execute("INSERT INTO departments (company_id, name) VALUES (%s,%s)", (company_id, d))

cur.execute("SELECT id FROM users WHERE user_id='admin' AND company_id=%s", (company_id,))
row = cur.fetchone()
if row:
    admin_id = row[0]
else:
    pwd_hash = generate_password_hash("admin123")
    cur.execute("INSERT INTO users (company_id, user_id, password_hash, full_name, role) VALUES (%s,'admin',%s,'Admin','admin') RETURNING id", (company_id, pwd_hash))
    admin_id = cur.fetchone()[0]

cur.execute("SELECT COUNT(*) FROM user_permissions WHERE user_id=%s", (admin_id,))
if cur.fetchone()[0] == 0:
    for p in ['user_manage','dept_manage','indent_punch','indent_authorize','item_manage','stock_manage','veg_issue']:
        cur.execute("INSERT INTO user_permissions (user_id, permission) VALUES (%s,%s)", (admin_id, p))

sample_items = [
    ('Aata', 'Tandoor', 'KG'), ('Maida', 'Tandoor', 'KG'),
    ('Paneer', 'Main Kitchen', 'KG'), ('Tomato', 'Main Kitchen', 'KG'),
    ('Onion', 'Main Kitchen', 'KG'), ('Chicken', 'Main Kitchen', 'KG'),
    ('Mozzarella Cheese', 'Bakery', 'KG'), ('Sugar', 'Bakery', 'KG'),
    ('Orange', 'Juice', 'KG'), ('Apple', 'Juice', 'KG'), ('Mango Pulp', 'Juice', 'LTR'),
    ('Sev', 'Chaat', 'KG'), ('Papdi', 'Chaat', 'KG'), ('Dahi', 'Chaat', 'KG'),
    ('Schezwan Sauce', 'Chinese', 'LTR'), ('Soya Sauce', 'Chinese', 'LTR'), ('Vinegar', 'Chinese', 'LTR'),
    ('Lemon', 'Bar', 'KG'), ('Ice', 'Bar', 'KG'), ('Cola', 'Bar', 'LTR'),
    ('Detergent', 'Cleaning', 'KG'), ('Steel Scrubber', 'Cleaning', 'PCS'), ('Disposable Gloves', 'Packing', 'PCS'), ('Tissue Roll', 'Packing', 'PCS'), ('Aluminium Foil', 'Packing', 'ROLL'),
]

cur.execute("SELECT COUNT(*) FROM items WHERE company_id=%s", (company_id,))
if cur.fetchone()[0] == 0:
    for name, cat, unit in sample_items:
        item_type = 'VEG' if name not in ('Detergent', 'Steel Scrubber', 'Disposable Gloves', 'Tissue Roll', 'Aluminium Foil') else 'STORE'
        cur.execute("INSERT INTO items (company_id, name, item_type, category, unit) VALUES (%s,%s,%s,%s,%s) RETURNING id", (company_id, name, item_type, cat, unit))
        item_id = cur.fetchone()[0]
        if cat:
            cur.execute("SELECT id FROM departments WHERE company_id=%s AND name=%s", (company_id, cat))
            drow = cur.fetchone()
            if drow:
                cur.execute("INSERT INTO department_items (department_id, item_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (drow[0], item_id))

conn.commit()
cur.close()
conn.close()
print("Seed complete. Login: AMAR / admin / admin123")
