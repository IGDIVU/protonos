from db import get_db
from werkzeug.security import generate_password_hash

conn = get_db()
cur = conn.cursor()

# ---------- TABLES ----------
cur.execute("""
CREATE TABLE IF NOT EXISTS companies (
    id SERIAL PRIMARY KEY,
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL
);

CREATE TABLE IF NOT EXISTS departments (
    id SERIAL PRIMARY KEY,
    company_id INT REFERENCES companies(id),
    name VARCHAR(100) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    company_id INT REFERENCES companies(id),
    user_id VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100),
    role VARCHAR(30) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS user_permissions (
    id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(id) ON DELETE CASCADE,
    permission VARCHAR(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS items (
    id SERIAL PRIMARY KEY,
    company_id INT REFERENCES companies(id),
    name VARCHAR(150) NOT NULL,
    icon_url VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS item_departments (
    id SERIAL PRIMARY KEY,
    item_id INT REFERENCES items(id) ON DELETE CASCADE,
    department_id INT REFERENCES departments(id) ON DELETE CASCADE,
    UNIQUE(item_id, department_id)
);

CREATE TABLE IF NOT EXISTS indents (
    id SERIAL PRIMARY KEY,
    company_id INT REFERENCES companies(id),
    department_id INT REFERENCES departments(id),
    indent_type VARCHAR(20) NOT NULL,
    indent_date DATE NOT NULL,
    status VARCHAR(20) DEFAULT 'PENDING',
    created_by INT REFERENCES users(id),
    created_at TIMESTAMP DEFAULT NOW(),
    authorized_by INT REFERENCES users(id),
    authorized_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS indent_items (
    id SERIAL PRIMARY KEY,
    indent_id INT REFERENCES indents(id) ON DELETE CASCADE,
    item_id INT REFERENCES items(id),
    qty NUMERIC(10,2) NOT NULL,
    approved_qty NUMERIC(10,2),
    remarks VARCHAR(255)
);
""")

# ---------- COMPANY ----------
cur.execute("SELECT id FROM companies WHERE code='AMAR'")
row = cur.fetchone()
if row:
    company_id = row[0]
else:
    cur.execute("INSERT INTO companies (code, name) VALUES ('AMAR','Amar Restaurant') RETURNING id")
    company_id = cur.fetchone()[0]

# ---------- DEPARTMENTS (8) ----------
dept_names = ['Tandoor','Chinese','Chaat','Juice','Bakery','Main Kitchen','Store','Bar']
cur.execute("SELECT COUNT(*) FROM departments WHERE company_id=%s", (company_id,))
if cur.fetchone()[0] == 0:
    for d in dept_names:
        cur.execute("INSERT INTO departments (company_id, name) VALUES (%s,%s)", (company_id, d))

# ---------- ADMIN USER ----------
cur.execute("SELECT id FROM users WHERE user_id='admin'")
row = cur.fetchone()
if row:
    admin_id = row[0]
else:
    pwd_hash = generate_password_hash("admin123")
    cur.execute("""INSERT INTO users (company_id, user_id, password_hash, full_name, role)
                   VALUES (%s,'admin',%s,'Admin','admin') RETURNING id""",
                (company_id, pwd_hash))
    admin_id = cur.fetchone()[0]

# ---------- ADMIN PERMISSIONS ----------
cur.execute("SELECT COUNT(*) FROM user_permissions WHERE user_id=%s", (admin_id,))
if cur.fetchone()[0] == 0:
    for p in ['user_manage','dept_manage','indent_punch','indent_authorize']:
        cur.execute("INSERT INTO user_permissions (user_id, permission) VALUES (%s,%s)", (admin_id, p))

# ---------- SAMPLE ITEMS ----------
cur.execute("SELECT COUNT(*) FROM items WHERE company_id=%s", (company_id,))
if cur.fetchone()[0] == 0:
    sample_items = [
        ('Aata', 'Tandoor'),
        ('Maida', 'Tandoor'),
        ('Paneer', 'Main Kitchen'),
        ('Tomato', 'Main Kitchen'),
        ('Onion', 'Main Kitchen'),
        ('Chicken', 'Main Kitchen'),
        ('Mozzarella Cheese', 'Bakery'),
        ('Sugar', 'Bakery'),
        ('Orange', 'Juice'),
        ('Apple', 'Juice'),
        ('Mango Pulp', 'Juice'),
        ('Sev', 'Chaat'),
        ('Papdi', 'Chaat'),
        ('Dahi', 'Chaat'),
        ('Schezwan Sauce', 'Chinese'),
        ('Soya Sauce', 'Chinese'),
        ('Vinegar', 'Chinese'),
        ('Lemon', 'Bar'),
        ('Ice', 'Bar'),
        ('Cola', 'Bar'),
    ]
    for name, dept in sample_items:
        cur.execute("INSERT INTO items (company_id, name) VALUES (%s,%s) RETURNING id",
                    (company_id, name))
        item_id = cur.fetchone()[0]
        cur.execute("SELECT id FROM departments WHERE company_id=%s AND name=%s",
                    (company_id, dept))
        drow = cur.fetchone()
        if drow:
            cur.execute("INSERT INTO item_departments (item_id, department_id) VALUES (%s,%s)",
                        (item_id, drow[0]))

conn.commit()
cur.close()
conn.close()
print("Seed done! Login: AMAR / admin / admin123")
