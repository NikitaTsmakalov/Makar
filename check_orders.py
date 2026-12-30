"""Проверка заказов на временной базе: python check_orders.py"""
import os, tempfile
from datetime import timedelta
os.environ["RODANIKA_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "check.db")
from app import app, db, now

def login(user, password="test123"):
    c = app.test_client(); c.post("/login", data={"username": user, "password": password}); return c

admin = login("admin", "admin123")
for u in ("ivan", "olga", "petr"):
    admin.post("/admin/user", data={"name": u, "username": u, "password": "test123", "role": "employee"})
with db() as con:
    ids = {r["name"]: r["id"] for r in con.execute("SELECT * FROM dishes")}
B, K, P, S, C = [ids[n] for n in ("Борщ со сметаной","Куриная котлета с пюре","Паста с сыром","Овощной салат","Компот")]
price = {B: 180, K: 290, P: 260, S: 120, C: 60}
day1 = (now().date()+timedelta(days=2)).isoformat(); day2 = (now().date()+timedelta(days=3)).isoformat()

def set_menu(day, deadline):
    data = {"date": day, "deadline": deadline.strftime("%Y-%m-%dT%H:%M")}
    for d, p in price.items():
        data[f"use_{d}"] = "on"; data[f"price_{d}"] = str(p)
    admin.post("/admin/menu", data=data)

def order(client, items, day=day1):
    client.post("/order", data={"lunch_date": day, **{f"dish_{d}": str(q) for d, q in items.items()}})

def summary():
    with db() as con:
        rows = con.execute("""SELECT oi.dish_id d, SUM(oi.quantity) q, SUM(oi.quantity*oi.price) s FROM orders o
            JOIN order_items oi ON oi.order_id=o.id WHERE o.lunch_date=? GROUP BY d""", (day1,)).fetchall()
    return {r["d"]: r["q"] for r in rows}, sum(r["s"] for r in rows)

def menu_of(day):
    with db() as con:
        return [tuple(r) for r in con.execute("SELECT * FROM menus JOIN menu_items USING(lunch_date) WHERE lunch_date=? ORDER BY dish_id", (day,))]

def check(title, got, expected):
    print(("OK  " if got == expected else "ОШИБКА  ") + f"{title}: {got}")
    assert got == expected, f"ожидалось {expected}"

set_menu(day1, now()+timedelta(hours=5)); set_menu(day2, now()+timedelta(hours=5))
other = menu_of(day2)
ivan, olga, petr = login("ivan"), login("olga"), login("petr")
order(ivan, {B: 1, K: 1, C: 1})   # 180+290+60 = 530
order(olga, {P: 2, S: 1})         # 520+120   = 640
order(petr, {B: 2, C: 2})         # 360+120   = 480
check("три заказа: порции", summary()[0], {B: 3, K: 1, P: 2, S: 1, C: 3})
check("три заказа: сумма, руб.", summary()[1], 1650)
order(olga, {P: 1, K: 1, S: 0})   # 260+290 = 550 вместо 640
check("после изменения: порции", summary()[0], {B: 3, K: 2, P: 1, C: 3})
check("после изменения: сумма, руб.", summary()[1], 1560)
before = summary()
for title, items in (("пустой", {B: 0}), ("отрицательный", {B: -1}), ("дробный", {B: "1.5"})):
    order(olga, items); check(f"{title} заказ не сохранён", summary(), before)
kitchen = login("kitchen", "kitchen123").get(f"/kitchen?date={day1}").get_data(as_text=True)
check("кухня видит общую сумму", "1560 ₽" in kitchen, True)
set_menu(day1, now()-timedelta(minutes=1))
order(olga, {B: 10})
check("после окончания приёма заказ не изменился", summary(), before)
check("меню другого дня не изменилось", menu_of(day2), other)
print("Все проверки пройдены.")
