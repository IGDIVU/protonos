"""Pehla Master (Super Admin) banao — ek baar chalao.

Usage (password code mein kabhi mat likho):
  MASTER_ADMIN_USER=boss MASTER_ADMIN_PASSWORD='strong-password' python create_master.py
Ya bina env ke chalao, terminal mein poochhega.
"""
import getpass
import os
import sys

from werkzeug.security import generate_password_hash

from db import get_db


def main():
    user_id = os.getenv("MASTER_ADMIN_USER") or input("Master user id: ").strip()
    password = os.getenv("MASTER_ADMIN_PASSWORD") or getpass.getpass("Master password: ")
    if not user_id or len(password) < 8:
        print("User id zaroori hai, password kam se kam 8 character rakho.")
        return 1
    conn = get_db(); cur = conn.cursor()
    cur.execute("""INSERT INTO master_admins (user_id,password_hash,full_name)
                   VALUES (%s,%s,%s)
                   ON CONFLICT (user_id) DO UPDATE
                   SET password_hash=EXCLUDED.password_hash, is_active=TRUE""",
                (user_id, generate_password_hash(password),
                 os.getenv("MASTER_ADMIN_NAME", "Master Admin")))
    conn.commit(); cur.close(); conn.close()
    print(f"Master admin '{user_id}' ready hai. Login: /master/login")
    return 0


if __name__ == "__main__":
    sys.exit(main())
