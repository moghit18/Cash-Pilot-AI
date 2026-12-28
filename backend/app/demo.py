"""Synthetic demo business. Every row is flagged is_demo and labelled in the UI."""
import random
from datetime import date, timedelta


def R(rupees: float) -> int:
    return int(round(rupees * 100))


def seed(con, user_id: int, today: date) -> None:
    rng = random.Random(7)
    start = today - timedelta(days=150)

    def tx(when, kind, amount, category, desc, from_schedule=0):
        con.execute("INSERT INTO transactions(user_id,date,type,amount,category,description,from_schedule,is_demo)"
                    " VALUES(?,?,?,?,?,?,?,1)", (user_id, when.isoformat(), kind, amount, category, desc, from_schedule))

    for i in range(151):
        day = start + timedelta(days=i)
        weekend = 1.3 if day.weekday() >= 5 else 1.0
        tx(day, "income", R(rng.randint(8500, 12500) * weekend), "Sales", "Counter and UPI sales")
        tx(day, "expense", R(rng.randint(4800, 6600)), "Inventory", "Daily stock purchase")
        if i % 3 == 0:
            tx(day, "expense", R(rng.randint(500, 900)), "Transport", "Delivery and freight")
        if i % 7 == 2:
            tx(day, "expense", R(rng.randint(1100, 1600)), "Utilities", "Power, water and internet")
        if day.day == 1:
            tx(day, "expense", R(35000), "Rent", "Shop rent", 1)
        if day.day == 3:
            tx(day, "expense", R(62000), "Salaries", "Staff salaries", 1)
    tx(today - timedelta(days=9), "expense", R(9800), "Utilities", "Cold-storage repair and power bill")
    opening = R(95000)
    con.execute("UPDATE users SET opening_balance=?, opening_date=?, alert_threshold=? WHERE id=?",
                (opening, start.isoformat(), R(50000), user_id))

    def party(name, kind):
        return con.execute("INSERT INTO parties(user_id,name,kind,is_demo) VALUES(?,?,?,1)",
                           (user_id, name, kind)).lastrowid

    def invoice(pid, kind, number, issued, due, amount):
        con.execute("INSERT INTO invoices(user_id,party_id,kind,number,issue_date,due_date,amount,is_demo)"
                    " VALUES(?,?,?,?,?,?,?,1)", (user_id, pid, kind, number, (today + timedelta(issued)).isoformat(),
                                               (today + timedelta(due)).isoformat(), R(amount)))

    cafe, hostel = party("Blue Lotus Café (demo)", "customer"), party("Sunrise Hostel (demo)", "customer")
    mills, dairy = party("Ganga Wholesale (demo)", "supplier"), party("Amrit Dairy (demo)", "supplier")
    invoice(cafe, "receivable", "INV-104", -30, -6, 28500)
    invoice(hostel, "receivable", "INV-107", -8, 17, 46000)
    balance = opening + sum(
        r["amount"] if r["type"] == "income" else -r["amount"]
        for r in con.execute("SELECT type, amount FROM transactions WHERE user_id=?", (user_id,)))
    # Size the big supplier bill from the generated cash so the demo shows a shortage to act on.
    invoice(mills, "payable", "GW-5521", -22, 8, round(balance / 100 * 1.05, -3))
    invoice(dairy, "payable", "AD-889", -10, 14, 38000)

    def sched(name, kind, amount, category, day_of_month):
        nxt = today + timedelta(days=1)
        while nxt.day != day_of_month:
            nxt += timedelta(days=1)
        con.execute("INSERT INTO scheduled(user_id,name,type,amount,category,frequency,next_date,anchor_day,is_demo)"
                    " VALUES(?,?,?,?,?,'monthly',?,?,1)", (user_id, name, kind, R(amount), category, nxt.isoformat(), day_of_month))

    sched("Shop rent", "expense", 35000, "Rent", 1)
    sched("Staff salaries", "expense", 62000, "Salaries", 3)
