
import os, sqlite3, datetime, hashlib
from functools import wraps
from urllib.parse import quote_plus
import requests
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory, abort

APP_NAME = "Argjendari Enklev – Inventar & Çmime"
DB_PATH = os.environ.get("ENKLEV_DB", os.path.join(os.path.dirname(__file__), "enklev.db"))
SECRET_KEY = os.environ.get("SECRET_KEY", "change-me")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:5000").rstrip("/")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "enklev123")  # change in env in production
GOLDAPI_KEY = os.environ.get("GOLDAPI_KEY", "")  # optional

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "static", "uploads")
ALLOWED_EXT = {"png","jpg","jpeg","webp"}

app = Flask(__name__)
app.secret_key = SECRET_KEY

def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            type TEXT NOT NULL,
            name TEXT NOT NULL,
            gold_weight_g REAL DEFAULT 0,
            gold_karat INTEGER DEFAULT 18,
            diamond_ct REAL DEFAULT 0,
            diamond_color TEXT DEFAULT "",
            diamond_clarity TEXT DEFAULT "",
            diamond_cost_eur REAL DEFAULT 0,
            labor_cost_eur REAL DEFAULT 0,
            notes TEXT DEFAULT "",
            photo_filename TEXT DEFAULT "",
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    conn.commit()

    # defaults
    def set_default(k, v):
        cur.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, str(v)))
    set_default("margin_default_percent", "35")
    set_default("gold_xau_eur_per_oz", "0")  # if 0 -> requires update or manual
    set_default("gold_updated_at", "")
    set_default("show_costs_public", "0")  # 0 hide costs on public page
    conn.commit()
    conn.close()

def setting(key, default=""):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else default

def set_setting(key, value):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
    conn.commit()
    conn.close()

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return wrapper

def compute_prices(product_row):
    # gold price
    try:
        xau_eur_oz = float(setting("gold_xau_eur_per_oz","0") or 0)
    except:
        xau_eur_oz = 0.0
    eur_per_g_24k = xau_eur_oz / 31.1034768 if xau_eur_oz > 0 else 0.0
    karat = int(product_row["gold_karat"] or 18)
    factor = 0.750 if karat == 18 else 0.585 if karat == 14 else (karat/24.0)
    eur_per_g = eur_per_g_24k * factor
    gold_cost = eur_per_g * float(product_row["gold_weight_g"] or 0)
    diamond_cost = float(product_row["diamond_cost_eur"] or 0)
    labor_cost = float(product_row["labor_cost_eur"] or 0)
    total_cost = gold_cost + diamond_cost + labor_cost
    # margin
    try:
        margin = float(setting("margin_default_percent","35") or 35)
    except:
        margin = 35.0
    sale_price = total_cost * (1.0 + margin/100.0)
    return {
        "xau_eur_oz": xau_eur_oz,
        "eur_per_g_24k": eur_per_g_24k,
        "eur_per_g": eur_per_g,
        "gold_cost": gold_cost,
        "total_cost": total_cost,
        "sale_price": sale_price,
        "margin": margin
    }

def gen_code(next_id: int) -> str:
    return f"ENK-PR-{next_id:05d}"

def allowed_file(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".",1)[1].lower()
    return ext in ALLOWED_EXT

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        pw = request.form.get("password","")
        if pw == ADMIN_PASSWORD:
            session["logged_in"] = True
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Fjalëkalimi gabim.")
    return render_template("login.html", app_name=APP_NAME)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required
def dashboard():
    xau = setting("gold_xau_eur_per_oz","0")
    updated = setting("gold_updated_at","")
    margin = setting("margin_default_percent","35")
    show_costs_public = setting("show_costs_public","0")
    # counts
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM products")
    c = cur.fetchone()["c"]
    conn.close()
    return render_template("dashboard.html", app_name=APP_NAME, xau=xau, updated=updated, margin=margin, count=c, show_costs_public=show_costs_public)

@app.route("/settings", methods=["GET","POST"])
@login_required
def settings_page():
    if request.method == "POST":
        margin = request.form.get("margin_default_percent","35").strip()
        xau = request.form.get("gold_xau_eur_per_oz","0").strip()
        show_costs_public = "1" if request.form.get("show_costs_public") == "on" else "0"
        set_setting("margin_default_percent", margin)
        set_setting("gold_xau_eur_per_oz", xau)
        set_setting("gold_updated_at", datetime.datetime.utcnow().isoformat(timespec="seconds")+"Z")
        set_setting("show_costs_public", show_costs_public)
        flash("U ruajtën cilësimet.")
        return redirect(url_for("settings_page"))
    return render_template(
        "settings.html",
        app_name=APP_NAME,
        margin=setting("margin_default_percent","35"),
        xau=setting("gold_xau_eur_per_oz","0"),
        updated=setting("gold_updated_at",""),
        show_costs_public=setting("show_costs_public","0")
    )

@app.route("/rate/update")
@login_required
def update_rate():
    # Try GoldAPI if key exists; else just redirect
    if not GOLDAPI_KEY:
        flash("S’ka GOLDAPI_KEY. Vendose çmimin manual te Settings.")
        return redirect(url_for("settings_page"))
    try:
        # GoldAPI docs use: https://www.goldapi.io/api/XAU/EUR
        url = "https://www.goldapi.io/api/XAU/EUR"
        r = requests.get(url, headers={"x-access-token": GOLDAPI_KEY}, timeout=15)
        r.raise_for_status()
        data = r.json()
        price = data.get("price")
        if price:
            set_setting("gold_xau_eur_per_oz", str(price))
            set_setting("gold_updated_at", datetime.datetime.utcnow().isoformat(timespec="seconds")+"Z")
            flash("U përditësua çmimi i arit (XAU/EUR).")
        else:
            flash("S’u gjet 'price' në përgjigje.")
    except Exception as e:
        flash(f"Gabim në përditësim: {e}")
    return redirect(url_for("dashboard"))

@app.route("/products")
@login_required
def products():
    q = (request.args.get("q","") or "").strip()
    conn = get_db()
    cur = conn.cursor()
    if q:
        like = f"%{q}%"
        cur.execute("""
            SELECT * FROM products
            WHERE code LIKE ? OR name LIKE ? OR type LIKE ?
            ORDER BY updated_at DESC
        """, (like, like, like))
    else:
        cur.execute("SELECT * FROM products ORDER BY updated_at DESC")
    rows = cur.fetchall()
    conn.close()
    return render_template("products.html", app_name=APP_NAME, rows=rows, q=q)

@app.route("/product/new", methods=["GET","POST"])
@login_required
def product_new():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT IFNULL(MAX(id),0)+1 AS nid FROM products")
    nid = cur.fetchone()["nid"]
    conn.close()
    code = gen_code(nid)

    if request.method == "POST":
        return save_product(is_new=True, code=code)
    return render_template("product_form.html", app_name=APP_NAME, mode="new", code=code, p=None)

@app.route("/product/<code>/edit", methods=["GET","POST"])
@login_required
def product_edit(code):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products WHERE code=?", (code,))
    p = cur.fetchone()
    conn.close()
    if not p:
        abort(404)
    if request.method == "POST":
        return save_product(is_new=False, code=code)
    return render_template("product_form.html", app_name=APP_NAME, mode="edit", code=code, p=p)

def save_product(is_new: bool, code: str):
    form = request.form
    ptype = form.get("type","Unazë").strip()
    name = form.get("name","").strip() or ptype
    gold_weight_g = float(form.get("gold_weight_g","0") or 0)
    gold_karat = int(form.get("gold_karat","18") or 18)
    diamond_ct = float(form.get("diamond_ct","0") or 0)
    diamond_color = (form.get("diamond_color","") or "").strip()
    diamond_clarity = (form.get("diamond_clarity","") or "").strip()
    diamond_cost_eur = float(form.get("diamond_cost_eur","0") or 0)
    labor_cost_eur = float(form.get("labor_cost_eur","0") or 0)
    notes = (form.get("notes","") or "").strip()

    photo_filename = ""
    file = request.files.get("photo")
    if file and file.filename:
        if not allowed_file(file.filename):
            flash("Foto duhet të jetë PNG/JPG/WEBP.")
            return redirect(request.url)
        ext = file.filename.rsplit(".",1)[1].lower()
        photo_filename = f"{code}.{ext}"
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        file.save(os.path.join(UPLOAD_DIR, photo_filename))

    now = datetime.datetime.utcnow().isoformat(timespec="seconds")+"Z"
    conn = get_db()
    cur = conn.cursor()
    if is_new:
        cur.execute("""
            INSERT INTO products(code,type,name,gold_weight_g,gold_karat,diamond_ct,diamond_color,diamond_clarity,diamond_cost_eur,labor_cost_eur,notes,photo_filename,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (code, ptype, name, gold_weight_g, gold_karat, diamond_ct, diamond_color, diamond_clarity, diamond_cost_eur, labor_cost_eur, notes, photo_filename, now, now))
        conn.commit()
        conn.close()
        flash("U krijua produkti.")
    else:
        # keep old photo if not replaced
        if not photo_filename:
            cur.execute("SELECT photo_filename FROM products WHERE code=?", (code,))
            photo_filename = cur.fetchone()["photo_filename"]
        cur.execute("""
            UPDATE products SET
                type=?, name=?, gold_weight_g=?, gold_karat=?, diamond_ct=?, diamond_color=?, diamond_clarity=?,
                diamond_cost_eur=?, labor_cost_eur=?, notes=?, photo_filename=?, updated_at=?
            WHERE code=?
        """, (ptype, name, gold_weight_g, gold_karat, diamond_ct, diamond_color, diamond_clarity,
              diamond_cost_eur, labor_cost_eur, notes, photo_filename, now, code))
        conn.commit()
        conn.close()
        flash("U përditësua produkti.")
    return redirect(url_for("product_view", code=code))

@app.route("/product/<code>")
@login_required
def product_view(code):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products WHERE code=?", (code,))
    p = cur.fetchone()
    conn.close()
    if not p:
        abort(404)
    prices = compute_prices(p)
    qr_data = f"{BASE_URL}/p/{quote_plus(code)}"
    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=220x220&data={quote_plus(qr_data)}"
    return render_template("product_view.html", app_name=APP_NAME, p=p, prices=prices, qr_url=qr_url, qr_data=qr_data)

@app.route("/p/<code>")
def product_public(code):
    # public view for QR scan
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products WHERE code=?", (code,))
    p = cur.fetchone()
    conn.close()
    if not p:
        abort(404)
    prices = compute_prices(p)
    show_costs = setting("show_costs_public","0") == "1"
    return render_template("product_public.html", app_name=APP_NAME, p=p, prices=prices, show_costs=show_costs)

@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(UPLOAD_DIR, filename)

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT","5000")), debug=True)
