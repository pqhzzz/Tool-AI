"""Regression checks for password login, reminder roles and booking time."""
from datetime import datetime, timedelta, timezone
import secrets

import pytest
from fastapi.testclient import TestClient

from app import accounts, agent, agent_store, config, db, db_ops
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "labdesk.db"))
    agent_store.initialize()
    with TestClient(app) as api:
        yield api


@pytest.mark.parametrize("role,expected", [("member", 403), ("specialist", 200), ("admin", 200)])
def test_password_session_and_permissions(client, role, expected):
    password = secrets.token_urlsafe()
    accounts.set_account("qa", password, role)
    body = {"username": "qa", "password": password}
    assert client.post("/api/auth/login", json={**body, "password": "wrong"}).status_code == 401
    token = client.post("/api/auth/login", json=body).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=headers).json() == {"username": "qa", "role": role}
    result = client.post("/api/reminders/run", headers=headers, json={"as_of":"2026-12-10"})
    assert result.status_code == expected
    assert client.get("/api/inventory/seed-LAB01", headers=headers).status_code == expected
    assert client.post("/api/auth/logout", headers=headers).is_success
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_past_booking_and_recheck_at_confirmation(client, monkeypatch):
    headers = {"Authorization": "Bearer " + agent_store.provision("qa")}
    with db.connection(write=True) as conn:
        conn.execute("INSERT INTO rooms(id, capacity) VALUES (?, ?)", ("QA-BOOKING", 10))
    now = datetime.now(timezone.utc)
    args = {"room_id": "QA-BOOKING", "start": (now-timedelta(hours=1)).isoformat(),
            "end": (now+timedelta(hours=1)).isoformat()}
    assert client.post("/api/bookings", headers=headers, json=args).status_code == 422
    args.update(start=(now+timedelta(days=2)).isoformat(), end=(now+timedelta(days=3)).isoformat())
    ticket = agent_store.issue("qa", agent.Proposal("proposed", "create_booking", args, "test"))

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return now + timedelta(days=2, minutes=1)

    monkeypatch.setattr(db_ops, "datetime", Later)
    assert client.post("/api/agent/confirm", headers=headers, json={"token":ticket}).status_code == 422
    assert client.get("/api/bookings", headers=headers).json() == []


@pytest.mark.parametrize("question,expected", [
    ("Bạn cho mình mượn chiếc máy có mã ts0004 nhé!", "TS0004"),
    ("Em muốn đăng ký mượn TS0004 để học thực hành", "TS0004"),
    ("Không cho mình mượn TS0004", None),
    ("TS0004 có thể mượn không?", None),
    ("Cho mình mượn TS0004 hoặc TS0005", None),
])
def test_grounded_loan(question, expected):
    assert agent.requested_asset(question) == expected


def test_borrow_by_category_offers_available_ids_without_writing(client):
    from uuid import uuid4
    headers = {"Authorization": "Bearer " + agent_store.provision("qa")}
    result = client.post("/api/agent/propose", headers=headers, json={
        "request": "Bạn cho mình mượn một máy chiếu ở LAB04 nhé!",
        "session_id": str(uuid4()),
    }).json()
    assert result["status"] == "clarify" and "token" not in result
    assert "TS0004 · LAB04" in result["reason"]
    assert client.get("/api/loans", headers=headers).json() == []


def test_loan_dates_and_direct_audit(client):
    from unittest.mock import patch
    from app import audit_ops

    client.headers["Authorization"] = "Bearer " + agent_store.provision("qa")
    today = datetime.now(timezone(timedelta(hours=7))).date()
    tomorrow = (today + timedelta(days=1)).isoformat()
    body = {"asset_id": "TS0004", "borrowed": tomorrow, "due": tomorrow}
    assert client.post("/api/loans", json=body).status_code == 422
    body["borrowed"] = today.isoformat()
    loan = client.post("/api/loans", json=body).json()["loan_id"]
    path = f"/api/loans/{loan}/return"
    with db.connection(write=True) as conn:
        conn.execute("UPDATE loans SET borrowed=? WHERE id=?", (tomorrow, loan))
    assert client.post(path).status_code == 409
    with db.connection(write=True) as conn:
        conn.execute("UPDATE loans SET borrowed=? WHERE id=?", (body["borrowed"], loan))

    with patch.object(audit_ops, "append_audit_log_conn", side_effect=db_ops.DataError(503, "Audit unavailable")):
        assert client.post(path).status_code == 503
    assert client.post(path).status_code == 200
    assert client.post(path).status_code == 409
    events = audit_ops.list_audit_log(actor_id="qa", entity_type="loan", entity_id=str(loan))
    assert [e["action"] for e in events] == ["loan.returned", "loan.created"]


def test_inventory_excludes_borrowed_at_completion(client):
    client.headers["Authorization"] = "Bearer " + agent_store.provision("qa")
    with db.connection(write=True) as conn:
        conn.execute("INSERT INTO rooms(id,capacity) VALUES(?,?)", ("QA", 10))
        conn.executemany("INSERT INTO assets(id,room,status) VALUES(?,?,?)",
                         [(code, "QA", "available") for code in ("A", "B")])
    loan = db_ops.create_loan("A", "qa", "2020-01-01", "2020-01-02")
    session = client.post("/api/inventory", json={"room_id": "QA"}).json()["session_id"]
    path = f"/api/inventory/{session}"
    assert client.get(path).json()["missing_asset_ids"] == ["B"]
    result = client.post(path + "/complete").json()
    assert result["borrowed_asset_ids"] == ["A"]
    db_ops.return_loan(loan["loan_id"], "qa")
    assert client.get(path).json() == result
    history = client.get("/api/inventory").json()[0]
    assert history["missing"] == history["borrowed"] == 1


def test_qr_loan_lookup_is_private_and_read_only(client):
    path = "/api/assets/TS0004/loan"
    assert client.get(path).status_code == 401
    owner, other = ({"Authorization": "Bearer " + agent_store.provision(u)} for u in ("qa", "other"))
    assert client.get("/api/assets/UNKNOWN/loan", headers=owner).status_code == 404
    assert client.get("/api/assets/TS0002/loan", headers=owner).json()["status"] == "maintenance"
    assert client.get(path, headers=owner).json()["status"] == "available"
    assert not client.get("/api/loans", headers=owner).json()
    body = {"asset_id": "TS0004", "borrowed": "2020-01-01", "due": "2020-01-08"}
    loan = client.post("/api/loans", headers=owner, json=body).json()["loan_id"]
    assert client.get(path, headers=other).json() == {
        "asset_id": "TS0004", "room_id": "LAB04", "category": "May chieu", "status": "borrowed"}
    item = client.get(path, headers=owner).json()
    assert item["loan_id"] == loan and item["due"] == body["due"]
    assert client.post(f"/api/loans/{loan}/return", headers=owner).status_code == 200
    assert client.get(path, headers=owner).json()["status"] == "available"
