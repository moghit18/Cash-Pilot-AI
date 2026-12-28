"""Deterministic cash-flow maths. Pure functions, amounts in integer paise, no AI."""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean, median, pstdev

LOOKBACK_DAYS = 28
OVERDUE_COLLECTION_LAG = 7
RANGE_PCT = 15


def d(value: str) -> date:
    return date.fromisoformat(value)


def next_occurrence(current: date, frequency: str, anchor_day: int) -> date | None:
    if frequency == "weekly":
        return current + timedelta(days=7)
    if frequency == "monthly":
        year, month = current.year + current.month // 12, current.month % 12 + 1
        return date(year, month, min(anchor_day, calendar.monthrange(year, month)[1]))
    return None


def current_balance(user: dict, transactions: list[dict], today: date) -> int:
    start = d(user["opening_date"])
    return user["opening_balance"] + sum(
        t["amount"] if t["type"] == "income" else -t["amount"]
        for t in transactions if start <= d(t["date"]) <= today
    )


def run_rates(user: dict, transactions: list[dict], scheduled: list[dict], today: date) -> dict:
    """Average daily sales and variable expenses, excluding items forecast separately."""
    if not transactions:
        return {"daily_sales": user["daily_sales_override"] or 0, "daily_expense": 0,
                "history_days": 0, "sales_source": "setting" if user["daily_sales_override"] else "none"}
    first = min(d(t["date"]) for t in transactions)
    days = max(1, min(LOOKBACK_DAYS, (today - first).days + 1))
    since = today - timedelta(days=days - 1)
    scheduled_categories = {s["category"] for s in scheduled if s["type"] == "expense" and s["frequency"] != "once"}
    sales = expense = 0
    for t in transactions:
        if not since <= d(t["date"]) <= today or t["invoice_id"] or t["from_schedule"]:
            continue
        if t["type"] == "income" and t["category"] == "Sales":
            sales += t["amount"]
        elif t["type"] == "expense" and t["category"] not in scheduled_categories:
            expense += t["amount"]
    override = user["daily_sales_override"]
    return {"daily_sales": override if override is not None else round(sales / days),
            "daily_expense": round(expense / days), "history_days": days,
            "sales_source": "setting" if override is not None else "history"}


@dataclass
class Scenario:
    sales_change_pct: float = 0
    expense_change_pct: float = 0
    daily_sales: int | None = None
    customer_delay_days: int = 0
    supplier_delay_days: int = 0
    invoice_dates: dict[int, date] = field(default_factory=dict)
    purchases: list[dict] = field(default_factory=list)  # {date, amount, label}


def forecast(user: dict, transactions: list[dict], invoices: list[dict], scheduled: list[dict],
             today: date, days: int = 30, scenario: Scenario | None = None) -> dict:
    sc = scenario or Scenario()
    rates = run_rates(user, transactions, scheduled, today)
    base_sales = sc.daily_sales if sc.daily_sales is not None else rates["daily_sales"]
    sales = round(base_sales * (1 + sc.sales_change_pct / 100))
    expense = round(rates["daily_expense"] * (1 + sc.expense_change_pct / 100))
    first, last = today + timedelta(days=1), today + timedelta(days=days)
    events: dict[date, list[dict]] = {first + timedelta(days=i): [] for i in range(days)}

    def add(when: date, label: str, amount: int, kind: str) -> None:
        if first <= when <= last and amount:
            events[when].append({"label": label, "amount": amount, "kind": kind})

    for day in events:
        add(day, "Expected daily sales", sales, "sales")
        add(day, "Typical daily expenses", -expense, "operating")

    for inv in invoices:
        if inv["outstanding"] <= 0:
            continue
        incoming = inv["kind"] == "receivable"
        planned = d(inv["expected_date"] or inv["due_date"])
        if planned <= today:  # overdue: collect late (cautious), pay immediately (cautious)
            planned = today + timedelta(days=OVERDUE_COLLECTION_LAG) if incoming else first
        planned += timedelta(days=sc.customer_delay_days if incoming else sc.supplier_delay_days)
        if inv["id"] in sc.invoice_dates:
            planned = sc.invoice_dates[inv["id"]]
        add(max(planned, first), f'{inv["party_name"]} · {inv["number"]}',
            inv["outstanding"] if incoming else -inv["outstanding"], inv["kind"])

    for item in scheduled:
        sign = 1 if item["type"] == "income" else -1
        when: date | None = d(item["next_date"])
        while when and when <= last:
            if when > today:
                add(when, item["name"], sign * item["amount"], "scheduled")
            elif sign < 0:  # unrecorded past-due outflow is still owed
                add(first, f'{item["name"]} (past due)', -item["amount"], "scheduled")
            when = next_occurrence(when, item["frequency"], item["anchor_day"])

    for p in sc.purchases:
        add(p["date"], p["label"], -p["amount"], "purchase")

    opening = current_balance(user, transactions, today)
    balance, rows = opening, []
    for day, items in events.items():
        inflow = sum(i["amount"] for i in items if i["amount"] > 0)
        outflow = -sum(i["amount"] for i in items if i["amount"] < 0)
        balance += inflow - outflow
        rows.append({"date": day.isoformat(), "inflow": inflow, "outflow": outflow,
                     "balance": balance, "items": items})

    weekly = []
    for i in range(0, days, 7):
        chunk = rows[i:i + 7]
        inflow, outflow = sum(r["inflow"] for r in chunk), sum(r["outflow"] for r in chunk)
        weekly.append({"start": chunk[0]["date"], "end": chunk[-1]["date"], "inflow": inflow,
                       "outflow": outflow, "net": inflow - outflow, "closing": chunk[-1]["balance"]})

    lowest = min(rows, key=lambda r: r["balance"])
    shortage = next((r["date"] for r in rows if r["balance"] < 0), None)
    below = next((r["date"] for r in rows if r["balance"] < user["alert_threshold"]), None)
    return {
        "opening_balance": opening, "closing_balance": balance,
        "total_inflow": sum(r["inflow"] for r in rows), "total_outflow": sum(r["outflow"] for r in rows),
        "min_balance": lowest["balance"], "min_balance_date": lowest["date"],
        "shortage_date": shortage, "shortage_amount": max(0, -lowest["balance"]),
        "below_threshold_date": below, "daily": rows, "weekly": weekly,
        "rates": {**rates, "daily_sales": sales, "daily_expense": expense},
    }


def forecast_with_range(user, transactions, invoices, scheduled, today, days=30) -> dict:
    base = forecast(user, transactions, invoices, scheduled, today, days)
    low = forecast(user, transactions, invoices, scheduled, today, days, Scenario(sales_change_pct=-RANGE_PCT))
    high = forecast(user, transactions, invoices, scheduled, today, days, Scenario(sales_change_pct=RANGE_PCT))
    for row, lo, hi in zip(base["daily"], low["daily"], high["daily"]):
        row["low"], row["high"] = lo["balance"], hi["balance"]
    base["low_case_shortage_date"] = low["shortage_date"]
    history = base["rates"]["history_days"]
    base["confidence"] = "low" if history < 14 else "moderate"
    sales_note = ("your Settings value" if base["rates"]["sales_source"] == "setting"
                  else f"the average of the last {history} days of 'Sales' income")
    base["assumptions"] = [
        f"Daily sales use {sales_note}, applied to every day.",
        f"Typical daily expenses average the last {history} days, leaving out invoice payments and scheduled categories.",
        "Open invoices settle on their expected date, or the due date if none is set.",
        f"Overdue receivables arrive in {OVERDUE_COLLECTION_LAG} days; overdue payables are paid tomorrow.",
        f"The shaded range moves daily sales by ±{RANGE_PCT}%. It is a scenario range, not a probability.",
        "Past-due scheduled payments are counted tomorrow; past-due scheduled income is left out until recorded.",
        "Seasonality, festivals and unplanned costs are not modelled.",
    ]
    if history < 14:
        base["assumptions"].insert(0, "Less than 14 days of history, so treat this forecast as rough.")
    return base


def health_score(user, transactions, invoices, fc: dict, today: date) -> dict:
    """0-100 from five published factors. A planning aid, not a credit rating."""
    if not transactions:
        return {"score": None, "label": "Not enough data", "factors": []}
    since = today - timedelta(days=29)
    recent = [t for t in transactions if since <= d(t["date"]) <= today]
    income = sum(t["amount"] for t in recent if t["type"] == "income")
    spent = sum(t["amount"] for t in recent if t["type"] == "expense")
    balance = fc["opening_balance"]
    factors = []

    def add(key, label, points, maximum, detail):
        factors.append({"key": key, "label": label, "points": round(max(0, min(points, maximum))),
                        "max": maximum, "detail": detail})

    first = min(d(t["date"]) for t in transactions)
    window = max(1, min(30, (today - first).days + 1))
    runway = max(0, balance) / (spent / window) if spent else (999 if balance > 0 else 0)
    add("cash", "Cash availability", 25 * runway / 45, 25,
        f"Cash covers {'over 999' if runway >= 999 else round(runway)} days of recent spending (45+ earns full marks).")
    ratio = spent / income if income else (2 if spent else 1)
    add("ratio", "Expense-to-income", 20 * (1.1 - ratio) / 0.35, 20,
        f"Spending is {ratio:.0%} of income over 30 days (75% or less earns full marks)."
        if income else "No income recorded in the last 30 days.")
    due = sum(i["outstanding"] for i in invoices
              if i["kind"] == "payable" and d(i["due_date"]) <= today + timedelta(days=30))
    cover = max(0, balance) / due if due else None
    add("obligations", "Upcoming obligations", 25 if cover is None else 25 * cover / 1.5, 25,
        "No supplier invoices due within 30 days." if cover is None
        else f"Cash is {cover:.1f}× supplier invoices due within 30 days (1.5× earns full marks).")
    nets = []
    for week in range(4):
        hi = today - timedelta(days=7 * week)
        lo = hi - timedelta(days=6)
        nets.append(sum(t["amount"] if t["type"] == "income" else -t["amount"]
                        for t in transactions if lo <= d(t["date"]) <= hi))
    positive = sum(n > 0 for n in nets)
    stability = 9 * positive / 4 + (6 if fc["min_balance"] >= user["alert_threshold"] and fc["min_balance"] >= 0 else 0)
    add("stability", "Cash-flow stability", stability, 15,
        f"{positive} of the last 4 weeks were cash positive; forecast "
        f"{'stays above' if fc['min_balance'] >= max(0, user['alert_threshold']) else 'dips below'} your safety level.")
    open_rec = [i for i in invoices if i["kind"] == "receivable" and i["outstanding"] > 0]
    total = sum(i["outstanding"] for i in open_rec)
    overdue = sum(i["outstanding"] for i in open_rec if d(i["due_date"]) < today)
    share = overdue / total if total else 0
    add("receivables", "Receivables quality", 15 * (1 - share), 15,
        f"{share:.0%} of outstanding customer money is overdue." if total else "No customer money outstanding.")
    score = sum(f["points"] for f in factors)
    label = "Strong" if score >= 75 else "Fair" if score >= 55 else "Needs attention" if score >= 35 else "At risk"
    return {"score": score, "label": label, "factors": factors}


def unusual_expenses(transactions: list[dict], today: date) -> list[dict]:
    """Recent expenses far above the median of earlier ones in the same category."""
    out = []
    for t in transactions:
        if t["type"] != "expense" or not today - timedelta(days=30) <= d(t["date"]) <= today:
            continue
        prior = [p["amount"] for p in transactions if p["type"] == "expense"
                 and p["category"] == t["category"] and p["id"] != t["id"] and p["date"] <= t["date"]]
        if len(prior) < 5:
            continue
        typical = median(prior)
        if t["amount"] > max(2 * typical, mean(prior) + 2 * pstdev(prior)):
            out.append({"id": t["id"], "date": t["date"], "category": t["category"],
                        "description": t["description"], "amount": t["amount"],
                        "typical": round(typical), "multiple": round(t["amount"] / typical, 1)})
    return sorted(out, key=lambda x: x["date"], reverse=True)
