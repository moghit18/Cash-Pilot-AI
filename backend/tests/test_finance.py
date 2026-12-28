"""Hand-calculated expectations for the forecast engine."""
from datetime import date, timedelta

from app import finance
from app.advisor import inr, unverified_amounts

TODAY = date(2026, 3, 31)
USER = {"opening_balance": 100_000, "opening_date": "2026-03-01", "alert_threshold": 0, "daily_sales_override": None}


def tx(i, days_ago, kind, amount, category="Sales", invoice_id=None, from_schedule=0):
    return {"id": i, "date": (TODAY - timedelta(days=days_ago)).isoformat(), "type": kind, "amount": amount,
            "category": category, "description": "", "invoice_id": invoice_id, "from_schedule": from_schedule}


def inv(kind, outstanding, due_in, i=1):
    due = (TODAY + timedelta(days=due_in)).isoformat()
    return {"id": i, "kind": kind, "outstanding": outstanding, "due_date": due, "expected_date": None,
            "party_name": "X", "number": str(i)}


def history():
    # 28 days: 1000 sales and 400 expense each day
    out = []
    for n in range(28):
        out += [tx(2 * n, n, "income", 1000), tx(2 * n + 1, n, "expense", 400, "Inventory")]
    return out


def test_balance_ignores_rows_before_opening_date():
    assert finance.current_balance(USER, [tx(1, 0, "income", 500), tx(2, 60, "income", 999)], TODAY) == 100_500


def test_thirty_day_projection():
    fc = finance.forecast(USER, history(), [], [], TODAY)
    assert fc["opening_balance"] == 100_000 + 28 * 600
    assert fc["closing_balance"] == fc["opening_balance"] + 30 * 600
    assert len(fc["daily"]) == 30 and len(fc["weekly"]) == 5
    assert sum(w["net"] for w in fc["weekly"]) == 30 * 600
    assert fc["shortage_date"] is None


def test_shortage_date_and_minimum():
    fc = finance.forecast(USER, history(), [inv("payable", 130_000, 5)], [], TODAY)
    assert fc["shortage_date"] == "2026-04-05"
    assert fc["min_balance"] == 116_800 + 5 * 600 - 130_000
    assert fc["shortage_amount"] == -fc["min_balance"]


def test_overdue_assumptions():
    fc = finance.forecast(USER, [], [inv("receivable", 700, -3), inv("payable", 300, -3, 2)], [], TODAY)
    assert fc["daily"][0]["outflow"] == 300
    assert fc["daily"][6]["inflow"] == 700


def test_monthly_schedule_keeps_anchor_day():
    jan = date(2026, 1, 31)
    feb = finance.next_occurrence(jan, "monthly", 31)
    assert feb == date(2026, 2, 28)
    assert finance.next_occurrence(feb, "monthly", 31) == date(2026, 3, 31)
    assert finance.next_occurrence(date(2026, 12, 15), "monthly", 15) == date(2027, 1, 15)


def test_scheduled_category_not_double_counted():
    rent = {"name": "Rent", "type": "expense", "amount": 2800, "category": "Rent", "frequency": "monthly",
            "next_date": "2026-04-05", "anchor_day": 5}
    fc = finance.forecast(USER, history() + [tx(99, 2, "expense", 2800, "Rent")], [], [rent], TODAY)
    assert fc["rates"]["daily_expense"] == 400
    assert fc["daily"][4]["outflow"] == 400 + 2800


def test_scenario_shifts_and_purchases():
    bills = [inv("payable", 130_000, 5)]
    sc = finance.Scenario(supplier_delay_days=10, sales_change_pct=10,
                          purchases=[{"date": TODAY + timedelta(days=2), "amount": 5000, "label": "Fridge"}])
    fc = finance.forecast(USER, history(), bills, [], TODAY, scenario=sc)
    assert fc["daily"][1]["outflow"] == 400 + 5000
    assert fc["daily"][14]["outflow"] == 400 + 130_000
    assert fc["closing_balance"] == 116_800 + 30 * (1100 - 400) - 130_000 - 5000


def test_health_score_factors_sum():
    fc = finance.forecast(USER, history(), [], [], TODAY)
    health = finance.health_score(USER, history(), [], fc, TODAY)
    assert health["score"] == sum(f["points"] for f in health["factors"])
    assert sum(f["max"] for f in health["factors"]) == 100
    assert finance.health_score(USER, [], [], fc, TODAY)["score"] is None


def test_unusual_expense():
    items = [tx(n, 40 + n, "expense", 1000, "Utilities") for n in range(6)] + [tx(50, 1, "expense", 9000, "Utilities")]
    assert [u["id"] for u in finance.unusual_expenses(items, TODAY)] == [50]


def test_inr_and_grounding():
    assert inr(12345678900) == "₹12,34,56,789"
    assert inr(-105050) == "-₹1,050.50"
    assert unverified_amounts("You have ₹1,050.", "balance ₹1,050") == []
    assert unverified_amounts("You have ₹9,999 or 2 lakh.", "balance ₹1,050") == [2.0, 9999.0]
