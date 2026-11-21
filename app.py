from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import check_password_hash, generate_password_hash
import psycopg2, os
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

def get_db():
    return psycopg2.connect(os.getenv("DATABASE_URL"))

@app.route("/", methods=["GET"])
def index():
    return redirect(url_for("login_page"))

@app.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        code = request.form["company_code"].strip().upper()
        uid  = request.form["user_id"].strip()
        pwd  = request.form["password"]
        conn = get_db(); cur = conn.cursor()
        cur.execute("""SELECT u.id, u.password_hash, u.role, c.id
                       FROM users u JOIN companies c ON c.id=u.company_id
                       WHERE c.code=%s AND u.user_id=%s AND u.is_active=TRUE""",
                    (code, uid))
        row = cur.fetchone()
        cur.close(); conn.close()
        if row and check_password_hash(row[1], pwd):
            session["user_pk"] = row[0]
            session["role"] = row[2]
            session["company_id"] = row[3]
            return redirect(url_for("home"))
        flash("Invalid company code / user id / password")
    return render_template("login.html")
