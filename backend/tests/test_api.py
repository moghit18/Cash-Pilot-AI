from datetime import timedelta

import httpx
import pytest

from app.main import create_app, today


def day(offset=0):
    return (today() + timedelta(days=offset)).isoformat()


def add_tx(c, **over):
    body = {"date": day(), "type": "income", "amount": 50000, "category": "Sales", "description": "Till", **over}
    return c.post("/api/transactions", json=body)


def supplier_bill(c, amount=10000):
    pid = c.post("/api/parties", json={"name": "Mills", "kind": "supplier"}).json()["id"]
    r = c.post("/api/invoices", json={"party_id": pid, "kind": "payable", "number": "B1",
                                      "issue_date": day(-2), "due_date": day(5), "amount": amount})
    assert r.status_code == 201, r.text
    return pid, r.json()["id"]


def test_auth_required_and_login(make_client):
    anon = make_client(email=None)
    for path in ("/api/me", "/api/transactions", "/api/overview", "/api/invoices"):
        assert anon.get(path).status_code == 401
    make_client("a@example.com")
    assert anon.post("/api/auth/login", json={"email": "a@example.com", "password": "wrongpass1"}).status_code == 401
    assert anon.post("/api/auth/login", json={"email": "A@example.com", "password": "password123"}).status_code == 200
    assert "password_hash" not in anon.get("/api/me").json()
    anon.post("/api/auth/logout")
    assert anon.get("/api/me").status_code == 401


def test_configured_frontend_origin_can_use_session_cookie(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "cors.db"))
    monkeypatch.setenv("FRONTEND_ORIGINS", "https://cash-pilot-ai.vercel.app")
    monkeypatch.setenv("COOKIE_SAMESITE", "none")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    with TestClient(create_app()) as client:
        origin = "https://cash-pilot-ai.vercel.app"
        preflight = client.options(
            "/api/auth/register",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == origin
        assert preflight.headers["access-control-allow-credentials"] == "true"

        response = client.post(
            "/api/auth/register",
            headers={"Origin": origin},
            json={"email": "cors@example.com", "password": "password123", "name": "Owner"},
        )
        assert response.status_code == 201
        cookie = response.headers["set-cookie"].lower()
        assert "samesite=none" in cookie
        assert "secure" in cookie


def test_cross_site_cookie_requires_secure(monkeypatch):
    from app.auth import _cookie_options

    monkeypatch.setenv("COOKIE_SAMESITE", "none")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    with pytest.raises(ValueError, match="COOKIE_SECURE must be true"):
        _cookie_options()


def test_login_is_throttled(make_client):
    c = make_client(email=None)
    codes = [c.post("/api/auth/login", json={"email": "z@example.com", "password": "password123"}).status_code
             for _ in range(11)]
    assert codes[-1] == 429


def test_transaction_crud_filters_export(client):
    tid = add_tx(client, description="=cmd()").json()["id"]
    add_tx(client, type="expense", category="Rent", description="50% deposit", amount=100)
    assert len(client.get("/api/transactions", params={"q": "%"}).json()) == 1
    assert len(client.get("/api/transactions", params={"type": "expense"}).json()) == 1
    assert "'=cmd()" in client.get("/api/transactions/export").text
    body = {"date": day(), "type": "income", "amount": 700, "category": "Sales"}
    assert client.put(f"/api/transactions/{tid}", json=body).status_code == 200
    assert client.get("/api/overview").json()["balance"] == 600
    assert client.delete(f"/api/transactions/{tid}").status_code == 200
    assert add_tx(client, date=day(1)).status_code == 422
    assert add_tx(client, amount=-5).status_code == 422
    assert add_tx(client, amount=10.5).status_code == 422


def test_users_are_isolated(make_client):
    a, b = make_client("a@example.com"), make_client("b@example.com")
    tid = add_tx(a).json()["id"]
    pid, iid = supplier_bill(a)
    assert b.get("/api/transactions").json() == []
    assert b.delete(f"/api/transactions/{tid}").status_code == 404
    assert b.delete(f"/api/invoices/{iid}").status_code == 404
    assert b.post(f"/api/invoices/{iid}/payments", json={"amount": 1, "date": day()}).status_code == 404
    r = b.post("/api/invoices", json={"party_id": pid, "kind": "payable", "number": "X",
                                      "issue_date": day(), "due_date": day(), "amount": 5})
    assert r.status_code == 404


def test_invoice_payments(client):
    pid, iid = supplier_bill(client)
    pay = lambda n: client.post(f"/api/invoices/{iid}/payments", json={"amount": n, "date": day()})
    assert pay(4000).status_code == 201
    inv = client.get("/api/invoices").json()[0]
    assert (inv["paid"], inv["outstanding"], inv["status"]) == (4000, 6000, "partial")
    assert pay(6001).status_code == 422
    payment = client.get("/api/transactions").json()[0]
    assert client.put(f"/api/transactions/{payment['id']}", json={
        "date": day(), "type": "expense", "amount": 1, "category": "x"}).status_code == 409
    assert client.delete(f"/api/parties/{pid}").status_code == 409
    client.delete(f"/api/transactions/{payment['id']}")
    assert client.get("/api/invoices").json()[0]["outstanding"] == 10000


def test_scheduled_record(client):
    sid = client.post("/api/scheduled", json={"name": "Rent", "type": "expense", "amount": 900, "category": "Rent",
                                              "frequency": "weekly", "next_date": day()}).json()["id"]
    assert client.post(f"/api/scheduled/{sid}/record").status_code == 200
    assert client.get("/api/scheduled").json()[0]["next_date"] == day(7)
    assert client.get("/api/transactions").json()[0]["amount"] == 900


def test_csv_import(client):
    content = (f"Txn Date,Narration,Debit,Credit\n{today():%d/%m/%Y},Stock,\"1,200.50\",\n"
               f"{today():%d/%m/%Y},UPI sales,,₹900\nnot-a-date,Bad,1,\n{today():%d/%m/%Y},Both,1,1\n")
    preview = client.post("/api/import/preview", json={"content": content}).json()
    assert preview["mapping"]["debit"] == "Debit"
    assert [r["amount"] for r in preview["rows"]] == [120050, 90000]
    assert [e["row"] for e in preview["errors"]] == [4, 5]
    body = {"content": content, "mapping": preview["mapping"]}
    assert client.post("/api/import/commit", json=body).json() == {"imported": 2, "skipped": 0, "failed": 2}
    assert client.post("/api/import/commit", json=body).json()["skipped"] == 2
    assert client.post("/api/import/preview", json={"content": "a,b\n\x00,1"}).status_code == 422


def test_demo_overview_simulate_report(make_client):
    c = make_client(email=None)
    assert c.post("/api/auth/demo").status_code == 201
    assert c.get("/api/me").json()["has_demo_data"] is True
    o = c.get("/api/overview").json()
    assert o["forecast"]["shortage_date"], "demo should show a shortage to act on"
    assert 0 <= o["health"]["score"] <= 100
    assert o["unusual"]
    same = c.post("/api/simulate", json={}).json()
    assert same["difference"] == 0
    better = c.post("/api/simulate", json={"sales_change_pct": 20}).json()
    assert better["difference"] > 0
    rep = c.get("/api/report", params={"start": day(-30), "end": day()}).json()
    assert rep["closing"] - rep["opening"] == rep["net"]
    assert c.post("/api/demo/load").status_code == 409
    assert c.delete("/api/demo").status_code == 200
    assert c.get("/api/overview").json()["has_data"] is False


def test_advisor_without_key(client):
    r = client.post("/api/advisor", json={"question": "How am I doing?"}).json()
    assert r["source"] == "calculated" and "not configured" in r["notice"]


def test_advisor_sends_computed_data_and_flags_invented_amounts(client, monkeypatch):
    add_tx(client)
    sent = {}

    async def fake_post(self, url, headers=None, json=None):
        sent.update(url=url, headers=headers, body=json)
        return httpx.Response(200, request=httpx.Request("POST", url), json={"candidates": [{"content": {
            "parts": [{"text": "Balance is ₹500. You will earn ₹77,777."}]}}]})

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    r = client.post("/api/advisor", json={"question": "Balance?"}).json()
    assert r["source"] == "gemini" and r["unverified"] == [77777.0]
    assert "₹500" in sent["body"]["contents"][-1]["parts"][0]["text"]
    assert sent["headers"]["x-goog-api-key"] == "test-key" and "test-key" not in sent["url"]
