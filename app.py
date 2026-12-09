from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import date, datetime, timedelta
import sqlite3, os, math

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")
DB = os.path.join(os.path.dirname(__file__), "telecomx.db")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
      phone TEXT, password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'customer',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS plans(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, price REAL NOT NULL,
      data_gb REAL NOT NULL, voice_minutes INTEGER NOT NULL, validity_days INTEGER NOT NULL,
      description TEXT, active INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS subscriptions(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, plan_id INTEGER NOT NULL,
      start_date TEXT NOT NULL, end_date TEXT NOT NULL, status TEXT DEFAULT 'active',
      FOREIGN KEY(user_id) REFERENCES users(id), FOREIGN KEY(plan_id) REFERENCES plans(id)
    );
    CREATE TABLE IF NOT EXISTS usage_records(
      id INTEGER PRIMARY KEY AUTOINCREMENT, subscription_id INTEGER NOT NULL,
      usage_date TEXT NOT NULL, data_gb REAL DEFAULT 0, voice_minutes INTEGER DEFAULT 0,
      FOREIGN KEY(subscription_id) REFERENCES subscriptions(id)
    );
    CREATE TABLE IF NOT EXISTS invoices(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, subscription_id INTEGER NOT NULL,
      billing_month TEXT NOT NULL, plan_charge REAL NOT NULL, extra_charge REAL NOT NULL,
      total REAL NOT NULL, status TEXT DEFAULT 'unpaid', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(user_id) REFERENCES users(id), FOREIGN KEY(subscription_id) REFERENCES subscriptions(id)
    );
    CREATE TABLE IF NOT EXISTS payments(
      id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id INTEGER NOT NULL, amount REAL NOT NULL,
      method TEXT NOT NULL, reference TEXT UNIQUE NOT NULL, status TEXT DEFAULT 'success',
      paid_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(invoice_id) REFERENCES invoices(id)
    );
    """)
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        con.execute("INSERT INTO users(name,email,phone,password,role) VALUES(?,?,?,?,?)",
                    ("TelecomX Admin","admin@telecomx.com","9999999999",generate_password_hash("Admin@123"),"admin"))
        con.execute("INSERT INTO users(name,email,phone,password,role) VALUES(?,?,?,?,?)",
                    ("Demo Customer","customer@telecomx.com","9876543210",generate_password_hash("Customer@123"),"customer"))
    if con.execute("SELECT COUNT(*) FROM plans").fetchone()[0] == 0:
        con.executemany("INSERT INTO plans(name,price,data_gb,voice_minutes,validity_days,description) VALUES(?,?,?,?,?,?)", [
          ("Starter",199,2,100,28,"For light everyday usage"),
          ("Smart",399,2,unlimited if False else 500,28,"Balanced data and calling"),
          ("Unlimited Plus",699,3,1000,56,"High-usage plan with extended validity"),
          ("Business Max",999,5,2000,84,"For professionals and teams")
        ])
    # Demo subscription
    if con.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0] == 0:
        plan = con.execute("SELECT id,validity_days FROM plans WHERE name='Smart'").fetchone()
        start = date.today() - timedelta(days=8)
        end = start + timedelta(days=plan["validity_days"])
        con.execute("INSERT INTO subscriptions(user_id,plan_id,start_date,end_date) VALUES(?,?,?,?)",
                    (2,plan["id"],start.isoformat(),end.isoformat()))
        sid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.executemany("INSERT INTO usage_records(subscription_id,usage_date,data_gb,voice_minutes) VALUES(?,?,?,?)", [
          (sid,(date.today()-timedelta(days=3)).isoformat(),0.45,18),
          (sid,(date.today()-timedelta(days=2)).isoformat(),0.62,24),
          (sid,(date.today()-timedelta(days=1)).isoformat(),0.38,12)
        ])
    con.commit()
    con.close()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

def current_user():
    if not session.get("user_id"): return None
    con=db(); user=con.execute("SELECT * FROM users WHERE id=?",(session["user_id"],)).fetchone(); con.close()
    return user

@app.context_processor
def inject_user():
    return {"logged_user": current_user()}

@app.route("/")
def home():
    con=db()
    plans=con.execute("SELECT * FROM plans WHERE active=1 ORDER BY price").fetchall()
    con.close()
    return render_template("home.html", plans=plans)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="POST":
        name=request.form["name"].strip(); email=request.form["email"].strip().lower()
        phone=request.form.get("phone","").strip(); password=request.form["password"]
        if len(password)<8:
            flash("Password must contain at least 8 characters.","error")
        else:
            con=db()
            try:
                con.execute("INSERT INTO users(name,email,phone,password) VALUES(?,?,?,?)",
                            (name,email,phone,generate_password_hash(password)))
                con.commit(); flash("Account created. Please sign in.","success"); return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("An account with that email already exists.","error")
            finally: con.close()
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        con=db(); user=con.execute("SELECT * FROM users WHERE email=?",(request.form["email"].lower(),)).fetchone(); con.close()
        if user and check_password_hash(user["password"],request.form["password"]):
            session.clear(); session["user_id"]=user["id"]; session["role"]=user["role"]; session["name"]=user["name"]
            return redirect(url_for("admin_dashboard" if user["role"]=="admin" else "dashboard"))
        flash("Invalid email or password.","error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("home"))

@app.route("/dashboard")
@login_required
def dashboard():
    con=db()
    subs=con.execute("""SELECT s.*,p.name plan_name,p.price,p.data_gb,p.voice_minutes
      FROM subscriptions s JOIN plans p ON p.id=s.plan_id WHERE s.user_id=? ORDER BY s.id DESC""",(session["user_id"],)).fetchall()
    invoices=con.execute("SELECT * FROM invoices WHERE user_id=? ORDER BY id DESC LIMIT 8",(session["user_id"],)).fetchall()
    usage=[]
    for s in subs:
        u=con.execute("SELECT COALESCE(SUM(data_gb),0) data,COALESCE(SUM(voice_minutes),0) voice FROM usage_records WHERE subscription_id=?",(s["id"],)).fetchone()
        usage.append({"subscription":s,"data":round(u["data"],2),"voice":u["voice"]})
    con.close()
    return render_template("dashboard.html", subs=subs, invoices=invoices, usage=usage)

@app.route("/plans")
@login_required
def plans():
    con=db(); rows=con.execute("SELECT * FROM plans WHERE active=1 ORDER BY price").fetchall(); con.close()
    return render_template("plans.html", plans=rows)

@app.route("/subscribe/<int:plan_id>", methods=["POST"])
@login_required
def subscribe(plan_id):
    con=db(); plan=con.execute("SELECT * FROM plans WHERE id=? AND active=1",(plan_id,)).fetchone()
    if not plan: con.close(); abort(404)
    start=date.today(); end=start+timedelta(days=plan["validity_days"])
    con.execute("UPDATE subscriptions SET status='expired' WHERE user_id=? AND status='active'",(session["user_id"],))
    con.execute("INSERT INTO subscriptions(user_id,plan_id,start_date,end_date) VALUES(?,?,?,?)",
                (session["user_id"],plan_id,start.isoformat(),end.isoformat()))
    con.commit(); con.close(); flash("Your plan is now active.","success")
    return redirect(url_for("dashboard"))

@app.route("/usage", methods=["GET","POST"])
@login_required
def usage():
    con=db()
    subs=con.execute("""SELECT s.id,p.name FROM subscriptions s JOIN plans p ON p.id=s.plan_id
                        WHERE s.user_id=? AND s.status='active'""",(session["user_id"],)).fetchall()
    if request.method=="POST":
        sid=int(request.form["subscription_id"])
        valid=con.execute("SELECT id FROM subscriptions WHERE id=? AND user_id=? AND status='active'",(sid,session["user_id"])).fetchone()
        if not valid: con.close(); abort(403)
        data=max(0,float(request.form["data_gb"])); voice=max(0,int(request.form["voice_minutes"]))
        con.execute("INSERT INTO usage_records(subscription_id,usage_date,data_gb,voice_minutes) VALUES(?,?,?,?)",
                    (sid,date.today().isoformat(),data,voice))
        con.commit(); con.close(); flash("Usage record added.","success"); return redirect(url_for("usage"))
    records=con.execute("""SELECT u.*,p.name plan_name FROM usage_records u
      JOIN subscriptions s ON s.id=u.subscription_id JOIN plans p ON p.id=s.plan_id
      WHERE s.user_id=? ORDER BY u.usage_date DESC,u.id DESC""",(session["user_id"],)).fetchall()
    totals=con.execute("""SELECT s.id,p.name,p.data_gb,p.voice_minutes,
      COALESCE(SUM(u.data_gb),0) used_data,COALESCE(SUM(u.voice_minutes),0) used_voice
      FROM subscriptions s JOIN plans p ON p.id=s.plan_id LEFT JOIN usage_records u ON u.subscription_id=s.id
      WHERE s.user_id=? AND s.status='active' GROUP BY s.id""",(session["user_id"],)).fetchall()
    con.close()
    return render_template("usage.html", subs=subs, records=records, totals=totals)

@app.route("/billing")
@login_required
def billing():
    con=db(); rows=con.execute("SELECT * FROM invoices WHERE user_id=? ORDER BY id DESC",(session["user_id"],)).fetchall(); con.close()
    return render_template("billing.html", invoices=rows)

@app.route("/billing/generate", methods=["POST"])
@login_required
def generate_bill():
    con=db()
    sub=con.execute("""SELECT s.*,p.price FROM subscriptions s JOIN plans p ON p.id=s.plan_id
      WHERE s.user_id=? AND s.status='active' ORDER BY s.id DESC LIMIT 1""",(session["user_id"],)).fetchone()
    if not sub: con.close(); flash("Subscribe to a plan before generating a bill.","error"); return redirect(url_for("billing"))
    month=date.today().strftime("%Y-%m")
    exists=con.execute("SELECT id FROM invoices WHERE subscription_id=? AND billing_month=?",(sub["id"],month)).fetchone()
    if exists: con.close(); flash("An invoice already exists for this subscription this month.","error"); return redirect(url_for("billing"))
    used=con.execute("SELECT COALESCE(SUM(data_gb),0) d FROM usage_records WHERE subscription_id=?",(sub["id"],)).fetchone()["d"]
    # Additional data is charged at Rs. 50 per GB beyond the included allowance.
    plan=con.execute("SELECT data_gb FROM plans WHERE id=?",(sub["plan_id"],)).fetchone()
    extra=round(max(0,used-plan["data_gb"])*50,2)
    total=round(sub["price"]+extra,2)
    con.execute("INSERT INTO invoices(user_id,subscription_id,billing_month,plan_charge,extra_charge,total) VALUES(?,?,?,?,?,?)",
                (session["user_id"],sub["id"],month,sub["price"],extra,total))
    con.commit(); con.close(); flash("Invoice generated successfully.","success"); return redirect(url_for("billing"))

@app.route("/pay/<int:invoice_id>", methods=["POST"])
@login_required
def pay(invoice_id):
    con=db(); inv=con.execute("SELECT * FROM invoices WHERE id=? AND user_id=?",(invoice_id,session["user_id"])).fetchone()
    if not inv: con.close(); abort(404)
    if inv["status"]=="paid": con.close(); flash("Invoice is already paid.","success"); return redirect(url_for("billing"))
    import uuid
    ref="TXN-"+uuid.uuid4().hex[:10].upper()
    method=request.form.get("method","UPI")
    con.execute("INSERT INTO payments(invoice_id,amount,method,reference) VALUES(?,?,?,?)",(invoice_id,inv["total"],method,ref))
    con.execute("UPDATE invoices SET status='paid' WHERE id=?",(invoice_id,))
    con.commit(); con.close(); flash("Demo payment successful. Reference: "+ref,"success"); return redirect(url_for("billing"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    con=db()
    metrics={
      "customers":con.execute("SELECT COUNT(*) FROM users WHERE role='customer'").fetchone()[0],
      "subscriptions":con.execute("SELECT COUNT(*) FROM subscriptions WHERE status='active'").fetchone()[0],
      "revenue":con.execute("SELECT COALESCE(SUM(total),0) FROM invoices WHERE status='paid'").fetchone()[0],
      "unpaid":con.execute("SELECT COUNT(*) FROM invoices WHERE status='unpaid'").fetchone()[0]
    }
    recent=con.execute("""SELECT i.*,u.name customer FROM invoices i JOIN users u ON u.id=i.user_id
                          ORDER BY i.id DESC LIMIT 10""").fetchall()
    popular=con.execute("""SELECT p.name,COUNT(s.id) count FROM plans p LEFT JOIN subscriptions s ON s.plan_id=p.id
                           GROUP BY p.id ORDER BY count DESC""").fetchall()
    customers=con.execute("""SELECT u.id,u.name,u.email,u.phone,COUNT(s.id) subscriptions
      FROM users u LEFT JOIN subscriptions s ON s.user_id=u.id WHERE u.role='customer'
      GROUP BY u.id ORDER BY u.id DESC LIMIT 20""").fetchall()
    con.close()
    return render_template("admin.html",metrics=metrics,recent=recent,popular=popular,customers=customers)

@app.route("/admin/plans", methods=["GET","POST"])
@admin_required
def admin_plans():
    con=db()
    if request.method=="POST":
        con.execute("INSERT INTO plans(name,price,data_gb,voice_minutes,validity_days,description) VALUES(?,?,?,?,?,?)",
          (request.form["name"],float(request.form["price"]),float(request.form["data_gb"]),
           int(request.form["voice_minutes"]),int(request.form["validity_days"]),request.form.get("description","")))
        con.commit(); flash("Plan created.","success")
    rows=con.execute("SELECT * FROM plans ORDER BY id DESC").fetchall(); con.close()
    return render_template("admin_plans.html",plans=rows)

@app.route("/admin/plans/<int:pid>/toggle",methods=["POST"])
@admin_required
def toggle_plan(pid):
    con=db(); con.execute("UPDATE plans SET active=1-active WHERE id=?",(pid,)); con.commit(); con.close()
    return redirect(url_for("admin_plans"))

@app.route("/admin/customers")
@admin_required
def admin_customers():
    con=db(); rows=con.execute("""SELECT u.*,COUNT(s.id) sub_count FROM users u
      LEFT JOIN subscriptions s ON s.user_id=u.id WHERE u.role='customer' GROUP BY u.id ORDER BY u.id DESC""").fetchall(); con.close()
    return render_template("admin_customers.html",customers=rows)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
