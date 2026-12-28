"""CashPilot AI API."""
import csv
import io
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import advisor, csv_import, demo, finance
from .auth import (DUMMY_HASH, current_user, end_session, hash_password, start_session, throttle,
                   verify_password)
from .db import connect, init_db


def today() -> date:
    return datetime.now(ZoneInfo(os.getenv("BUSINESS_TIMEZONE", "Asia/Kolkata"))).date()


# ---------- models ----------
Money = Field(gt=0, le=100_000_000_000)  # paise


class Strict(BaseModel):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}


class Credentials(Strict):
    email: str = Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)


class Register(Credentials):
    name: str = Field(min_length=1, max_length=80)
    business_name: str = Field("", max_length=120)


class Settings(Strict):
    name: str = Field(min_length=1, max_length=80)
    business_name: str = Field("", max_length=120)
    opening_balance: int = Field(ge=-100_000_000_000, le=100_000_000_000)
    opening_date: date
    alert_threshold: int = Field(ge=0, le=100_000_000_000)
    daily_sales_override: int | None = Field(None, ge=0, le=100_000_000_000)


class Transaction(Strict):
    date: date
    type: Literal["income", "expense"]
    amount: int = Money
    category: str = Field(min_length=1, max_length=40)
    description: str = Field("", max_length=200)


class Party(Strict):
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["customer", "supplier"]
    phone: str = Field("", max_length=30)
    email: str = Field("", max_length=200)


class Invoice(Strict):
    party_id: int
    kind: Literal["receivable", "payable"]
    number: str = Field(min_length=1, max_length=40)
    issue_date: date
    due_date: date
    expected_date: date | None = None
    amount: int = Money
    notes: str = Field("", max_length=300)


class Payment(Strict):
    amount: int = Money
    date: date


class Scheduled(Strict):
    name: str = Field(min_length=1, max_length=80)
    type: Literal["income", "expense"]
    amount: int = Money
    category: str = Field(min_length=1, max_length=40)
    frequency: Literal["once", "weekly", "monthly"]
    next_date: date


class Purchase(Strict):
    label: str = Field("Planned purchase", max_length=80)
    amount: int = Money
    date: date


class Simulation(Strict):
    sales_change_pct: float = Field(0, ge=-100, le=300)
    expense_change_pct: float = Field(0, ge=-100, le=300)
    daily_sales: int | None = Field(None, ge=0, le=100_000_000_000)
    customer_delay_days: int = Field(0, ge=-30, le=90)
    supplier_delay_days: int = Field(0, ge=-30, le=90)
    invoice_dates: dict[int, date] = Field(default_factory=dict, max_length=200)
    purchases: list[Purchase] = Field(default_factory=list, max_length=20)


class CsvRequest(Strict):
    model_config = {"str_strip_whitespace": False, "extra": "forbid"}
    content: str = Field(min_length=1, max_length=1_100_000)
    mapping: dict[str, str | None] = Field(default_factory=dict)
    day_first: bool = True
    include_duplicates: bool = False


class Question(Strict):
    question: str = Field(min_length=1, max_length=600)
    history: list[dict[str, str]] = Field(default_factory=list, max_length=12)

    @field_validator("history")
    @classmethod
    def shape(cls, value):
        if any(set(m) != {"role", "text"} or len(m["text"]) > 3000 for m in value):
            raise ValueError("invalid history")
        return value


# ---------- data helpers (every query is scoped by user_id) ----------
TABLES = {"transactions", "parties", "invoices", "scheduled"}


def rows(con, sql, *args) -> list[dict]:
    return [dict(r) for r in con.execute(sql, args)]


def owned(con, table: str, item_id: int, user_id: int) -> dict:
    assert table in TABLES
    row = con.execute(f"SELECT * FROM {table} WHERE id=? AND user_id=?", (item_id, user_id)).fetchone()
    if not row:
        raise HTTPException(404, "Not found.")
    return dict(row)


def insert(con, table: str, values: dict) -> int:
    assert table in TABLES
    cols = ",".join(values)
    marks = ",".join("?" * len(values))
    return con.execute(f"INSERT INTO {table}({cols}) VALUES({marks})", list(values.values())).lastrowid


def update(con, table: str, item_id: int, values: dict) -> None:
    assert table in TABLES
    sets = ",".join(f"{k}=?" for k in values)
    con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*values.values(), item_id])


def plain(model: BaseModel) -> dict:
    return {k: v.isoformat() if isinstance(v, date) else v for k, v in model.model_dump().items()}


def load_invoices(con, user_id: int) -> list[dict]:
    items = rows(con, """SELECT i.*, p.name AS party_name,
        COALESCE((SELECT SUM(amount) FROM transactions t WHERE t.invoice_id=i.id),0) AS paid
        FROM invoices i JOIN parties p ON p.id=i.party_id WHERE i.user_id=? ORDER BY i.due_date""", user_id)
    now = today().isoformat()
    for i in items:
        i["outstanding"] = i["amount"] - i["paid"]
        i["status"] = ("paid" if i["outstanding"] <= 0 else "overdue" if i["due_date"] < now
                       else "partial" if i["paid"] else "open")
    return items


def load_books(user_id: int):
    with connect() as con:
        return (rows(con, "SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC, id DESC", user_id),
                load_invoices(con, user_id),
                rows(con, "SELECT * FROM scheduled WHERE user_id=? ORDER BY next_date", user_id))


def public_user(user: dict) -> dict:
    return {k: v for k, v in user.items() if k != "password_hash"}


# ---------- routes ----------
api = APIRouter(prefix="/api")
private = APIRouter(prefix="/api", dependencies=[Depends(current_user)])


def create_user(con, email, password, name, business) -> int:
    return con.execute("INSERT INTO users(email,name,business_name,password_hash,opening_date) VALUES(?,?,?,?,?)",
                       (email.lower(), name, business, hash_password(password),
                        (today() - timedelta(days=30)).isoformat())).lastrowid


@api.post("/auth/register", status_code=201)
def register(body: Register, request: Request, response: Response):
    throttle(f"register:{request.client.host}", 20, 3600)
    try:
        with connect() as con:
            uid = create_user(con, body.email, body.password, body.name, body.business_name)
            start_session(con, response, uid)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "An account with this email already exists.")
    return {"ok": True}


@api.post("/auth/login")
def login(body: Credentials, request: Request, response: Response):
    throttle(f"login:{request.client.host}:{body.email.lower()}")
    with connect() as con:
        user = con.execute("SELECT * FROM users WHERE email=?", (body.email.lower(),)).fetchone()
        valid = verify_password(body.password, user["password_hash"] if user else DUMMY_HASH)
        if not user or not valid:
            raise HTTPException(401, "Incorrect email or password.")
        start_session(con, response, user["id"])
    return {"ok": True}


@api.post("/auth/demo", status_code=201)
def demo_login(request: Request, response: Response):
    """Creates a private throwaway account filled with synthetic data."""
    if os.getenv("ENABLE_DEMO", "true").lower() != "true":
        raise HTTPException(404, "Demo is disabled.")
    throttle(f"demo:{request.client.host}", 30, 3600)
    with connect() as con:
        uid = create_user(con, f"demo-{secrets.token_hex(6)}@demo.local", secrets.token_urlsafe(24),
                          "Demo Owner", "Sharma General Store (demo)")
        demo.seed(con, uid, today())
        start_session(con, response, uid)
    return {"ok": True}


@api.post("/auth/logout")
def logout(request: Request, response: Response):
    end_session(request, response)
    return {"ok": True}


@api.get("/health")
def ping():
    return {"status": "ok"}


@private.get("/me")
def me(user=Depends(current_user)):
    with connect() as con:
        has_demo = bool(con.execute(
            "SELECT 1 FROM transactions WHERE user_id=? AND is_demo=1 LIMIT 1", (user["id"],)).fetchone())
    return {**public_user(user), "has_demo_data": has_demo, "today": today().isoformat(),
            "ai_configured": bool(os.getenv("GEMINI_API_KEY", "").strip())}


@private.put("/settings")
def save_settings(body: Settings, user=Depends(current_user)):
    if body.opening_date > today():
        raise HTTPException(422, "Opening date cannot be in the future.")
    values = plain(body)
    with connect() as con:
        con.execute(f"UPDATE users SET {','.join(f'{k}=?' for k in values)} WHERE id=?", [*values.values(), user["id"]])
    return {"ok": True}


@private.post("/demo/load")
def load_demo(user=Depends(current_user)):
    with connect() as con:
        for table in sorted(TABLES):
            if con.execute(f"SELECT 1 FROM {table} WHERE user_id=? LIMIT 1", (user["id"],)).fetchone():
                raise HTTPException(409, "Demo data can only be loaded into an empty account.")
        demo.seed(con, user["id"], today())
    return {"ok": True}


@private.delete("/demo")
def clear_demo(user=Depends(current_user)):
    with connect() as con:
        for table in ("transactions", "invoices", "scheduled"):
            con.execute(f"DELETE FROM {table} WHERE user_id=? AND is_demo=1", (user["id"],))
        con.execute("DELETE FROM parties WHERE user_id=? AND is_demo=1 AND id NOT IN (SELECT party_id FROM invoices)",
                    (user["id"],))
        con.execute("UPDATE users SET opening_balance=0, alert_threshold=0, opening_date=? WHERE id=?",
                    ((today() - timedelta(days=30)).isoformat(), user["id"]))
    return {"ok": True}


# transactions
def check_past(when: date):
    if when > today():
        raise HTTPException(422, "Future-dated money belongs under Scheduled, not Transactions.")


def filtered(user_id, start: date | None, end: date | None, q: str, type_: str, category: str):
    sql, args = "SELECT * FROM transactions WHERE user_id=?", [user_id]
    for clause, value in (("date>=?", start and start.isoformat()), ("date<=?", end and end.isoformat()),
                          ("type=?", type_), ("category=?", category)):
        if value:
            sql += f" AND {clause}"
            args.append(value)
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += " AND (description LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\')"
        args += [like, like]
    with connect() as con:
        return rows(con, sql + " ORDER BY date DESC, id DESC", *args)


@private.get("/transactions")
def list_transactions(start: date | None = None, end: date | None = None, q: str = "", type: str = "",
                      category: str = "", user=Depends(current_user)):
    return filtered(user["id"], start, end, q, type, category)


def safe_cell(value):
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@private.get("/transactions/export")
def export_transactions(start: date | None = None, end: date | None = None, q: str = "", type: str = "",
                        category: str = "", user=Depends(current_user)):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["date", "type", "category", "description", "amount"])
    for t in filtered(user["id"], start, end, q, type, category):
        writer.writerow([t["date"], t["type"], safe_cell(t["category"]), safe_cell(t["description"]),
                         f'{t["amount"] / 100:.2f}'])
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=cashpilot-transactions.csv"})


@private.post("/transactions", status_code=201)
def add_transaction(body: Transaction, user=Depends(current_user)):
    check_past(body.date)
    with connect() as con:
        return {"id": insert(con, "transactions", {**plain(body), "user_id": user["id"]})}


@private.put("/transactions/{item_id}")
def edit_transaction(item_id: int, body: Transaction, user=Depends(current_user)):
    check_past(body.date)
    with connect() as con:
        if owned(con, "transactions", item_id, user["id"])["invoice_id"]:
            raise HTTPException(409, "This is an invoice payment. Delete it and record the payment again.")
        update(con, "transactions", item_id, plain(body))
    return {"ok": True}


@private.delete("/transactions/{item_id}")
def delete_transaction(item_id: int, user=Depends(current_user)):
    with connect() as con:
        owned(con, "transactions", item_id, user["id"])
        con.execute("DELETE FROM transactions WHERE id=?", (item_id,))
    return {"ok": True}


# CSV import
def run_import(body: CsvRequest, user_id: int):
    with connect() as con:
        existing = rows(con, "SELECT date,type,amount,description FROM transactions WHERE user_id=?", user_id)
    try:
        headers, raw = csv_import.read_csv(body.content)
        mapping = body.mapping or csv_import.suggest_mapping(headers)
        try:
            result = csv_import.process(body.content, mapping, body.day_first, existing, today())
        except csv_import.CsvError as exc:
            if body.mapping:
                raise
            result = {"rows": [], "errors": [{"row": 1, "message": str(exc)}]}
    except csv_import.CsvError as exc:
        raise HTTPException(422, str(exc))
    return headers, raw, mapping, result


@private.post("/import/preview")
def import_preview(body: CsvRequest, user=Depends(current_user)):
    headers, raw, mapping, result = run_import(body, user["id"])
    return {"headers": headers, "mapping": mapping, "total": len(raw), **result}


@private.post("/import/commit")
def import_commit(body: CsvRequest, user=Depends(current_user)):
    *_, result = run_import(body, user["id"])
    chosen = [r for r in result["rows"] if body.include_duplicates or not r["duplicate"]]
    with connect() as con:
        for r in chosen:
            insert(con, "transactions", {"user_id": user["id"], **{k: r[k] for k in
                   ("date", "type", "amount", "category", "description")}})
    return {"imported": len(chosen), "skipped": len(result["rows"]) - len(chosen), "failed": len(result["errors"])}


# parties
@private.get("/parties")
def list_parties(user=Depends(current_user)):
    with connect() as con:
        return rows(con, "SELECT * FROM parties WHERE user_id=? ORDER BY name", user["id"])


@private.post("/parties", status_code=201)
def add_party(body: Party, user=Depends(current_user)):
    with connect() as con:
        return {"id": insert(con, "parties", {**plain(body), "user_id": user["id"]})}


@private.put("/parties/{item_id}")
def edit_party(item_id: int, body: Party, user=Depends(current_user)):
    with connect() as con:
        old = owned(con, "parties", item_id, user["id"])
        if old["kind"] != body.kind and con.execute("SELECT 1 FROM invoices WHERE party_id=?", (item_id,)).fetchone():
            raise HTTPException(409, "Type cannot change while invoices exist.")
        update(con, "parties", item_id, plain(body))
    return {"ok": True}


@private.delete("/parties/{item_id}")
def delete_party(item_id: int, user=Depends(current_user)):
    with connect() as con:
        owned(con, "parties", item_id, user["id"])
        if con.execute("SELECT 1 FROM invoices WHERE party_id=?", (item_id,)).fetchone():
            raise HTTPException(409, "Delete this contact's invoices first.")
        con.execute("DELETE FROM parties WHERE id=?", (item_id,))
    return {"ok": True}


# invoices
def check_invoice(con, body: Invoice, user_id: int):
    party = owned(con, "parties", body.party_id, user_id)
    if party["kind"] != ("customer" if body.kind == "receivable" else "supplier"):
        raise HTTPException(422, "Customer invoices need a customer; supplier bills need a supplier.")
    if body.due_date < body.issue_date:
        raise HTTPException(422, "Due date cannot be before the issue date.")


@private.get("/invoices")
def list_invoices(user=Depends(current_user)):
    with connect() as con:
        return load_invoices(con, user["id"])


@private.post("/invoices", status_code=201)
def add_invoice(body: Invoice, user=Depends(current_user)):
    try:
        with connect() as con:
            check_invoice(con, body, user["id"])
            return {"id": insert(con, "invoices", {**plain(body), "user_id": user["id"]})}
    except sqlite3.IntegrityError:
        raise HTTPException(409, "That invoice number already exists for this contact.")


@private.put("/invoices/{item_id}")
def edit_invoice(item_id: int, body: Invoice, user=Depends(current_user)):
    try:
        with connect() as con:
            old = owned(con, "invoices", item_id, user["id"])
            check_invoice(con, body, user["id"])
            paid = con.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE invoice_id=?", (item_id,)).fetchone()[0]
            if body.amount < paid or (paid and body.kind != old["kind"]):
                raise HTTPException(409, "This conflicts with payments already recorded.")
            update(con, "invoices", item_id, plain(body))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "That invoice number already exists for this contact.")
    return {"ok": True}


@private.delete("/invoices/{item_id}")
def delete_invoice(item_id: int, user=Depends(current_user)):
    with connect() as con:
        owned(con, "invoices", item_id, user["id"])
        con.execute("DELETE FROM invoices WHERE id=?", (item_id,))  # payments cascade
    return {"ok": True}


@private.post("/invoices/{item_id}/payments", status_code=201)
def pay_invoice(item_id: int, body: Payment, user=Depends(current_user)):
    """Records money already received or paid. CashPilot never moves money."""
    check_past(body.date)
    with connect() as con:
        con.execute("BEGIN IMMEDIATE")  # two requests cannot both overpay
        owned(con, "invoices", item_id, user["id"])
        inv = next(i for i in load_invoices(con, user["id"]) if i["id"] == item_id)
        if body.amount > inv["outstanding"]:
            raise HTTPException(422, "Payment is larger than the outstanding amount.")
        receivable = inv["kind"] == "receivable"
        insert(con, "transactions", {
            "user_id": user["id"], "date": body.date.isoformat(), "type": "income" if receivable else "expense",
            "amount": body.amount, "category": "Invoice Receipt" if receivable else "Supplier Payment",
            "description": f'{inv["party_name"]} · {inv["number"]}', "invoice_id": item_id, "is_demo": inv["is_demo"]})
    return {"ok": True}


# scheduled (recurring and expected one-off money)
def schedule_values(body: Scheduled) -> dict:
    return {**plain(body), "anchor_day": body.next_date.day}


@private.get("/scheduled")
def list_scheduled(user=Depends(current_user)):
    with connect() as con:
        return rows(con, "SELECT * FROM scheduled WHERE user_id=? ORDER BY next_date", user["id"])


@private.post("/scheduled", status_code=201)
def add_scheduled(body: Scheduled, user=Depends(current_user)):
    with connect() as con:
        return {"id": insert(con, "scheduled", {**schedule_values(body), "user_id": user["id"]})}


@private.put("/scheduled/{item_id}")
def edit_scheduled(item_id: int, body: Scheduled, user=Depends(current_user)):
    with connect() as con:
        old = owned(con, "scheduled", item_id, user["id"])
        values = schedule_values(body)
        if values["next_date"] == old["next_date"]:
            values["anchor_day"] = old["anchor_day"]
        update(con, "scheduled", item_id, values)
    return {"ok": True}


@private.delete("/scheduled/{item_id}")
def delete_scheduled(item_id: int, user=Depends(current_user)):
    with connect() as con:
        owned(con, "scheduled", item_id, user["id"])
        con.execute("DELETE FROM scheduled WHERE id=?", (item_id,))
    return {"ok": True}


@private.post("/scheduled/{item_id}/record")
def record_scheduled(item_id: int, user=Depends(current_user)):
    """Turn the next occurrence into a real transaction dated today (or its date, if earlier)."""
    with connect() as con:
        con.execute("BEGIN IMMEDIATE")
        item = owned(con, "scheduled", item_id, user["id"])
        due = date.fromisoformat(item["next_date"])
        insert(con, "transactions", {
            "user_id": user["id"], "date": min(due, today()).isoformat(), "type": item["type"],
            "amount": item["amount"], "category": item["category"], "description": item["name"],
            "from_schedule": 1, "is_demo": item["is_demo"]})
        following = finance.next_occurrence(due, item["frequency"], item["anchor_day"])
        if following:
            update(con, "scheduled", item_id, {"next_date": following.isoformat()})
        else:
            con.execute("DELETE FROM scheduled WHERE id=?", (item_id,))
    return {"ok": True}


# insights
def overview(user: dict) -> dict:
    now = today()
    tx, invoices, scheduled = load_books(user["id"])
    fc = finance.forecast_with_range(user, tx, invoices, scheduled, now)
    total = lambda kind, items: sum(t["amount"] for t in items if t["type"] == kind)
    month = [t for t in tx if t["date"][:7] == now.isoformat()[:7]]
    monthly = []
    y, m = now.year, now.month
    for _ in range(6):
        key = f"{y}-{m:02d}"
        items = [t for t in tx if t["date"][:7] == key]
        monthly.append({"month": key, "income": total("income", items), "expense": total("expense", items)})
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    history = [{"date": (now - timedelta(days=i)).isoformat(),
                "balance": finance.current_balance(user, tx, now - timedelta(days=i))}
               for i in range(29, -1, -1) if (now - timedelta(days=i)).isoformat() >= user["opening_date"]]
    since = (now - timedelta(days=29)).isoformat()
    categories: dict[str, int] = {}
    for t in tx:
        if t["type"] == "expense" and t["date"] >= since:
            categories[t["category"]] = categories.get(t["category"], 0) + t["amount"]
    open_inv = [i for i in invoices if i["outstanding"] > 0]
    soon = (now + timedelta(days=14)).isoformat()
    return {
        "balance": fc["opening_balance"], "total_income": total("income", tx), "total_expenses": total("expense", tx),
        "monthly_revenue": total("income", month), "monthly_expenses": total("expense", month),
        "receivables": sum(i["outstanding"] for i in open_inv if i["kind"] == "receivable"),
        "payables": sum(i["outstanding"] for i in open_inv if i["kind"] == "payable"),
        "monthly": monthly[::-1], "history": history, "forecast": fc,
        "health": finance.health_score(user, tx, invoices, fc, now),
        "categories": sorted(({"category": k, "amount": v} for k, v in categories.items()), key=lambda c: -c["amount"]),
        "unusual": finance.unusual_expenses(tx, now),
        "reminders": [i for i in open_inv if i["due_date"] <= soon],
        "has_data": bool(tx or invoices or scheduled),
    }


@private.get("/overview")
def get_overview(user=Depends(current_user)):
    return overview(user)


@private.post("/simulate")
def simulate(body: Simulation, user=Depends(current_user)):
    now = today()
    tx, invoices, scheduled = load_books(user["id"])
    scenario = finance.Scenario(**{**body.model_dump(exclude={"purchases"}),
                                   "purchases": [p.model_dump() for p in body.purchases]})
    base = finance.forecast(user, tx, invoices, scheduled, now)
    sim = finance.forecast(user, tx, invoices, scheduled, now, scenario=scenario)
    return {"baseline": base, "simulated": sim,
            "difference": sim["closing_balance"] - base["closing_balance"],
            "min_difference": sim["min_balance"] - base["min_balance"],
            "shortage_dates": [r["date"] for r in sim["daily"] if r["balance"] < 0]}


@private.get("/report")
def report(start: date, end: date, user=Depends(current_user)):
    if start > end:
        raise HTTPException(422, "Start date must be before end date.")
    tx, *_ = load_books(user["id"])
    chosen = [t for t in tx if start.isoformat() <= t["date"] <= end.isoformat()]

    def group(kind):
        totals: dict[str, int] = {}
        for t in chosen:
            if t["type"] == kind:
                totals[t["category"]] = totals.get(t["category"], 0) + t["amount"]
        return sorted(({"category": k, "amount": v} for k, v in totals.items()), key=lambda c: -c["amount"])

    income, expense = group("income"), group("expense")
    total_in, total_out = sum(c["amount"] for c in income), sum(c["amount"] for c in expense)
    tracked = start.isoformat() >= user["opening_date"] and end <= today()
    return {"income": income, "expense": expense, "total_income": total_in, "total_expense": total_out,
            "net": total_in - total_out, "count": len(chosen),
            "opening": finance.current_balance(user, tx, start - timedelta(days=1)) if tracked else None,
            "closing": finance.current_balance(user, tx, end) if tracked else None}


def advisor_data(user: dict) -> dict:
    o, inr = overview(user), advisor.inr
    fc = o["forecast"]
    _, invoices, scheduled = load_books(user["id"])

    def brief(i):
        return {"party": i["party_name"], "number": i["number"], "due": i["due_date"], "outstanding": inr(i["outstanding"])}

    opened = [i for i in invoices if i["outstanding"] > 0]
    return {
        "today": today().isoformat(), "current_balance": inr(o["balance"]),
        "this_month": {"income": inr(o["monthly_revenue"]), "expenses": inr(o["monthly_expenses"])},
        "monthly_history": [{"month": m["month"], "income": inr(m["income"]), "expenses": inr(m["expense"])} for m in o["monthly"]],
        "expenses_last_30_days": [{"category": c["category"], "amount": inr(c["amount"])} for c in o["categories"]],
        "forecast_30_days": {
            "closing_balance": inr(fc["closing_balance"]), "inflow": inr(fc["total_inflow"]),
            "outflow": inr(fc["total_outflow"]), "lowest_balance": inr(fc["min_balance"]),
            "lowest_date": fc["min_balance_date"], "shortage_date": fc["shortage_date"],
            "shortage_amount": inr(fc["shortage_amount"]), "confidence": fc["confidence"],
            "weekly": [{"from": w["start"], "to": w["end"], "inflow": inr(w["inflow"]), "outflow": inr(w["outflow"]),
                        "closing": inr(w["closing"])} for w in fc["weekly"]],
            "assumptions": fc["assumptions"]},
        "receivables_total": inr(o["receivables"]), "payables_total": inr(o["payables"]),
        "overdue_receivables": [brief(i) for i in opened if i["kind"] == "receivable" and i["status"] == "overdue"],
        "open_customer_invoices": [brief(i) for i in opened if i["kind"] == "receivable"][:20],
        "open_supplier_bills": [brief(i) for i in opened if i["kind"] == "payable"][:20],
        "scheduled": [{"name": s["name"], "amount": inr(s["amount"]), "type": s["type"], "next": s["next_date"],
                       "frequency": s["frequency"]} for s in scheduled][:20],
        "unusual_expenses": [{"date": u["date"], "category": u["category"], "amount": inr(u["amount"]),
                              "typical": inr(u["typical"])} for u in o["unusual"][:5]],
        "health": {"score": o["health"]["score"], "factors": [f["detail"] for f in o["health"]["factors"]]},
    }


@private.post("/advisor")
async def ask_advisor(body: Question, user=Depends(current_user)):
    throttle(f"advisor:{user['id']}", 20, 300)
    return await advisor.ask(body.question, advisor_data(user), body.history)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="CashPilot AI", lifespan=lifespan)
    frontend_origins = [
        origin.strip().rstrip("/")
        for origin in os.getenv("FRONTEND_ORIGINS", "").split(",")
        if origin.strip()
    ]
    if frontend_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=frontend_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Content-Type"],
        )

    @app.middleware("http")
    async def harden(request: Request, call_next):
        if request.method in ("POST", "PUT") and int(request.headers.get("content-length") or 0) > 2_500_000:
            return JSONResponse({"detail": "Request is too large."}, 413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        elif not request.url.path.startswith(("/docs", "/openapi")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        name = str(first["loc"][-1]).replace("_", " ")
        return JSONResponse({"detail": f"{name}: {first['msg']}"}, 422)

    app.include_router(api)
    app.include_router(private)

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}")
        def spa(path: str):
            if path.startswith("api/"):
                raise HTTPException(404, "Not found.")
            return FileResponse(dist / "index.html")
    return app


app = create_app()
