from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from pathlib import Path
import os, re
from zoneinfo import ZoneInfo

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")
DB = Path(os.environ.get("RODANIKA_DB_PATH", str(Path(__file__).with_name("rodanika.db"))))
DB.parent.mkdir(parents=True, exist_ok=True)

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('employee','kitchen','admin'))
        );
        CREATE TABLE IF NOT EXISTS dishes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            price REAL NOT NULL DEFAULT 0,
            category TEXT DEFAULT 'Основное',
            ingredients TEXT DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            lunch_date TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Новый'
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            dish_id INTEGER NOT NULL REFERENCES dishes(id),
            quantity INTEGER NOT NULL CHECK(quantity > 0)
        );
        """)
        columns = [row["name"] for row in con.execute("PRAGMA table_info(dishes)").fetchall()]
        if "ingredients" not in columns:
            con.execute("ALTER TABLE dishes ADD COLUMN ingredients TEXT DEFAULT ''")
        count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            con.executemany(
                "INSERT INTO users(name,username,password,role) VALUES(?,?,?,?)",
                [
                    ("Администратор", "admin", generate_password_hash("admin123"), "admin"),
                    ("Кухня", "kitchen", generate_password_hash("kitchen123"), "kitchen"),
                    ("Сотрудник", "employee", generate_password_hash("employee123"), "employee"),
                ],
            )
            con.executemany(
                "INSERT INTO dishes(name,description,price,category,ingredients) VALUES(?,?,?,?,?)",
                [
                    ("Борщ со сметаной", "Домашний борщ, подаётся со сметаной.", 180, "Первое", "Свёкла, капуста, картофель, морковь, лук, томаты, говядина, сметана, зелень."),
                    ("Куриная котлета с пюре", "Куриная котлета и картофельное пюре.", 290, "Основное", "Куриное филе, лук, яйцо, панировочные сухари, картофель, молоко, сливочное масло."),
                    ("Паста с сыром", "Паста в сливочном соусе.", 260, "Основное", "Паста из твёрдых сортов пшеницы, сливки, сыр, чеснок, сливочное масло, зелень."),
                    ("Овощной салат", "Свежие сезонные овощи.", 120, "Салат", "Томаты, огурцы, сладкий перец, листья салата, оливковое масло, зелень."),
                    ("Компот", "Домашний ягодный компот.", 60, "Напитки", "Вода, ягоды, сахар."),
                ],
            )

def now():
    # время сервера в облаке обычно UTC, поэтому берём пояс организации
    return datetime.now(ZoneInfo(os.environ.get("APP_TZ", "Europe/Moscow"))).replace(tzinfo=None)

def migrate():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS menus (lunch_date TEXT PRIMARY KEY, deadline TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS menu_items (
            lunch_date TEXT NOT NULL REFERENCES menus(lunch_date) ON DELETE CASCADE,
            dish_id INTEGER NOT NULL REFERENCES dishes(id), price INTEGER NOT NULL,
            PRIMARY KEY (lunch_date, dish_id));
        """)
        cols = lambda t: [r["name"] for r in con.execute(f"PRAGMA table_info({t})")]
        if "code" not in cols("users"):
            con.execute("ALTER TABLE users ADD COLUMN code TEXT")
        con.execute("UPDATE users SET code = 'EMP-' || printf('%03d', id) WHERE code IS NULL")
        if "price" not in cols("order_items"):
            con.execute("ALTER TABLE order_items ADD COLUMN price INTEGER")
            con.execute("UPDATE order_items SET price = (SELECT CAST(price AS INTEGER) FROM dishes WHERE id = dish_id)")
        # для новой установки сразу составляем меню на завтра
        if not con.execute("SELECT 1 FROM menus").fetchone() and not con.execute("SELECT 1 FROM orders").fetchone():
            d = now().date() + timedelta(days=1)
            con.execute("INSERT INTO menus VALUES (?,?)", (d.isoformat(), f"{now().date().isoformat()}T23:59"))
            con.execute("INSERT INTO menu_items SELECT ?, id, CAST(price AS INTEGER) FROM dishes WHERE active=1", (d.isoformat(),))

def valid_date(value, default):
    try:
        return date.fromisoformat(value or "").isoformat()
    except ValueError:
        return default

def is_open(menu):
    return bool(menu) and now() < datetime.fromisoformat(menu["deadline"])

@app.context_processor
def inject_code():
    if "user_id" not in session:
        return {}
    with db() as con:
        row = con.execute("SELECT code FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return {"my_code": row["code"] if row else ""}

@app.context_processor
def inject_globals():
    return {"today": date.today().isoformat()}

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

def roles(*allowed):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") not in allowed:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator

@app.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))
    role = session["role"]
    return redirect(url_for({"employee":"menu", "kitchen":"kitchen", "admin":"admin"}[role]))

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username","").strip()
        password = request.form.get("password","")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            return redirect(url_for("index"))
        flash("Неверный логин или пароль.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/menu")
@roles("employee")
def menu():
    lunch_date = valid_date(request.args.get("date"), (now().date()+timedelta(days=1)).isoformat())
    with db() as con:
        day = con.execute("SELECT * FROM menus WHERE lunch_date=?", (lunch_date,)).fetchone()
        dishes = con.execute("""
            SELECT d.id, d.name, d.description, d.ingredients, m.price
            FROM menu_items m JOIN dishes d ON d.id=m.dish_id
            WHERE m.lunch_date=? AND d.active=1 ORDER BY d.category, d.name""", (lunch_date,)).fetchall()
        orders = con.execute("""
            SELECT o.id, o.status, d.id AS dish_id, d.name, oi.price, oi.quantity
            FROM orders o JOIN order_items oi ON oi.order_id=o.id JOIN dishes d ON d.id=oi.dish_id
            WHERE o.user_id=? AND o.lunch_date=? AND o.status!='Отменён'""",
            (session["user_id"], lunch_date)).fetchall()
    return render_template("menu.html", dishes=dishes, lunch_date=lunch_date, orders=orders,
        day=day, is_open=is_open(day), chosen={o["dish_id"]: o["quantity"] for o in orders},
        order_total=sum(o["price"]*o["quantity"] for o in orders))

@app.route("/order", methods=["POST"])
@roles("employee")
def place_order():
    lunch_date = valid_date(request.form.get("lunch_date"), "")
    def fail(message):
        flash(message, "error")
        return redirect(url_for("menu", date=lunch_date or None))
    with db() as con:
        con.execute("BEGIN IMMEDIATE")  # два одновременных нажатия не создадут два заказа
        day = con.execute("SELECT * FROM menus WHERE lunch_date=?", (lunch_date,)).fetchone()
        if not day:
            return fail("На эту дату меню не составлено.")
        if not is_open(day):
            return fail("Приём заказов на эту дату окончен, изменить заказ нельзя.")
        prices = {str(r["dish_id"]): r["price"] for r in con.execute(
            "SELECT m.dish_id, m.price FROM menu_items m JOIN dishes d ON d.id=m.dish_id WHERE m.lunch_date=? AND d.active=1", (lunch_date,))}
        items = []
        for field, raw in request.form.items():
            if not field.startswith("dish_"):
                continue
            dish_id, raw = field[5:], raw.strip() or "0"
            if not re.fullmatch(r"[0-9]{1,2}", raw) or int(raw) > 30:
                return fail("Количество должно быть целым числом от 0 до 30. Заказ не сохранён.")
            if int(raw):
                if dish_id not in prices:
                    return fail("Этого блюда нет в меню на выбранную дату.")
                items.append((int(dish_id), int(raw), prices[dish_id]))
        if not items:
            return fail("Пустой заказ не сохраняется. Добавьте хотя бы одну порцию.")
        old = con.execute("SELECT id FROM orders WHERE user_id=? AND lunch_date=?", (session["user_id"], lunch_date)).fetchall()
        for row in old:
            con.execute("DELETE FROM orders WHERE id=?", (row["id"],))
        order_id = con.execute("INSERT INTO orders(user_id,lunch_date,created_at) VALUES(?,?,?)",
            (session["user_id"], lunch_date, now().strftime("%Y-%m-%d %H:%M"))).lastrowid
        con.executemany("INSERT INTO order_items(order_id,dish_id,quantity,price) VALUES(?,?,?,?)",
            [(order_id, *item) for item in items])
    flash("Заказ изменён: прежняя версия заменена." if old else "Заказ оформлен.", "success")
    return redirect(url_for("menu", date=lunch_date))

@app.route("/admin/menu", methods=["GET","POST"])
@roles("admin")
def day_menu():
    lunch_date = valid_date(request.values.get("date"), (now().date()+timedelta(days=1)).isoformat())
    with db() as con:
        dishes = con.execute("SELECT * FROM dishes WHERE active=1 ORDER BY category,name").fetchall()
        if request.method == "POST":
            chosen, error = [], ""
            for d in dishes:
                if request.form.get(f"use_{d['id']}"):
                    price = request.form.get(f"price_{d['id']}", "").strip()
                    if not re.fullmatch(r"[0-9]{1,6}", price):
                        error = "Цена должна быть целым числом рублей."
                    else:
                        chosen.append((lunch_date, d["id"], int(price)))
            try:
                deadline = datetime.fromisoformat(request.form.get("deadline","")).strftime("%Y-%m-%dT%H:%M")
            except ValueError:
                error = "Укажите время окончания приёма."
            if not chosen:
                error = error or "Выберите хотя бы одно блюдо."
            if error:
                flash(error, "error")
            else:
                con.execute("INSERT INTO menus VALUES (?,?) ON CONFLICT(lunch_date) DO UPDATE SET deadline=excluded.deadline", (lunch_date, deadline))
                con.execute("DELETE FROM menu_items WHERE lunch_date=?", (lunch_date,))
                con.executemany("INSERT INTO menu_items VALUES (?,?,?)", chosen)
                flash("Меню сохранено. Уже оформленные заказы остаются с прежними ценами.", "success")
                return redirect(url_for("day_menu", date=lunch_date))
        day = con.execute("SELECT * FROM menus WHERE lunch_date=?", (lunch_date,)).fetchone()
        prices = {r["dish_id"]: r["price"] for r in con.execute("SELECT * FROM menu_items WHERE lunch_date=?", (lunch_date,))}
    return render_template("day_menu.html", dishes=dishes, lunch_date=lunch_date, prices=prices,
        deadline=day["deadline"] if day else f"{lunch_date}T09:00", exists=bool(day))

@app.route("/my-orders")
@roles("employee")
def my_orders():
    with db() as con:
        orders=con.execute("""
        SELECT o.id,o.lunch_date,o.created_at,o.status,
               SUM(oi.quantity) AS portions, SUM(oi.quantity*oi.price) AS total
        FROM orders o JOIN order_items oi ON oi.order_id=o.id
        JOIN dishes d ON d.id=oi.dish_id
        WHERE o.user_id=? GROUP BY o.id ORDER BY o.lunch_date DESC,o.id DESC
        """,(session["user_id"],)).fetchall()
    return render_template("my_orders.html", orders=orders)

@app.route("/kitchen")
@roles("kitchen","admin")
def kitchen():
    lunch_date=request.args.get("date", date.today().isoformat())
    try: date.fromisoformat(lunch_date)
    except ValueError: lunch_date=date.today().isoformat()
    with db() as con:
        summary=con.execute("""
        SELECT d.name, oi.price, SUM(oi.quantity) AS portions, SUM(oi.quantity*oi.price) AS total
        FROM orders o JOIN order_items oi ON oi.order_id=o.id
        JOIN dishes d ON d.id=oi.dish_id
        WHERE o.lunch_date=? AND o.status!='Отменён'
        GROUP BY d.id, oi.price ORDER BY d.category,d.name
        """,(lunch_date,)).fetchall()
        orders=con.execute("""
        SELECT o.id,o.created_at,o.status,u.name || ' · ' || u.code AS employee,
               d.name AS dish,oi.quantity
        FROM orders o JOIN users u ON u.id=o.user_id
        JOIN order_items oi ON oi.order_id=o.id
        JOIN dishes d ON d.id=oi.dish_id
        WHERE o.lunch_date=? ORDER BY o.id DESC,d.name
        """,(lunch_date,)).fetchall()
    grouped={}
    for row in orders:
        grouped.setdefault(row["id"], {"id":row["id"],"created_at":row["created_at"],
            "status":row["status"],"employee":row["employee"],"items":[]})
        grouped[row["id"]]["items"].append(row)
    return render_template("kitchen.html", lunch_date=lunch_date, summary=summary, orders=grouped.values(),
        total=sum(r["total"] for r in summary), portions=sum(r["portions"] for r in summary))

@app.route("/kitchen/status/<int:order_id>", methods=["POST"])
@roles("kitchen","admin")
def update_status(order_id):
    status=request.form.get("status")
    if status not in ("Новый","Готовится","Готов","Отменён"):
        abort(400)
    with db() as con:
        con.execute("UPDATE orders SET status=? WHERE id=?", (status,order_id))
    return redirect(url_for("kitchen", date=request.form.get("lunch_date",date.today().isoformat())))

@app.route("/admin")
@roles("admin")
def admin():
    with db() as con:
        dishes=con.execute("SELECT * FROM dishes ORDER BY active DESC,category,name").fetchall()
        users=con.execute("SELECT id,name,username,role,code FROM users ORDER BY role,name").fetchall()
        stats=con.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    return render_template("admin.html", dishes=dishes, users=users, order_count=stats)

@app.route("/admin/dish", methods=["POST"])
@roles("admin")
def add_dish():
    name=request.form.get("name","").strip()
    description=request.form.get("description","").strip()
    ingredients=request.form.get("ingredients","").strip()
    category=request.form.get("category","Основное").strip()
    try: price=float(request.form.get("price","0"))
    except ValueError: price=-1
    if not name or price < 0:
        flash("Введите название и корректную цену.", "error")
    else:
        with db() as con:
            con.execute("INSERT INTO dishes(name,description,price,category,ingredients) VALUES(?,?,?,?,?)",
                        (name,description,price,category))
        flash("Блюдо добавлено.", "success")
    return redirect(url_for("admin"))

@app.route("/admin/dish/<int:dish_id>/toggle", methods=["POST"])
@roles("admin")
def toggle_dish(dish_id):
    with db() as con:
        con.execute("UPDATE dishes SET active=1-active WHERE id=?", (dish_id,))
    return redirect(url_for("admin"))

@app.route("/admin/user", methods=["POST"])
@roles("admin")
def add_user():
    name=request.form.get("name","").strip()
    username=request.form.get("username","").strip()
    password=request.form.get("password","")
    role=request.form.get("role","employee")
    if not name or not username or len(password)<6 or role not in ("employee","kitchen","admin"):
        flash("Проверьте данные. Пароль должен содержать минимум 6 символов.", "error")
    else:
        try:
            with db() as con:
                con.execute("INSERT INTO users(name,username,password,role) VALUES(?,?,?,?)",
                            (name,username,generate_password_hash(password),role))
                con.execute("UPDATE users SET code = 'EMP-' || printf('%03d', id) WHERE code IS NULL")
            flash("Пользователь создан.", "success")
        except sqlite3.IntegrityError:
            flash("Такой логин уже существует.", "error")
    return redirect(url_for("admin"))

@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", message="У вас нет доступа к этому разделу."),403

init_db()
migrate()  # Initialize SQLite when started by Gunicorn as well as locally.

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
