import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import agent, agent_store, config, db
from app.main import app

ASSET_ID = "L_TEST_ASSET_01"
OWNER_A = "L_TEST_OWNER_A"
OWNER_B = "L_TEST_OWNER_B"


@pytest.fixture
def loan_env(tmp_path, monkeypatch):
    db_path = tmp_path / "loans.db"
    monkeypatch.setattr(config, "DB_PATH", str(db_path))

    agent_store.initialize()
    token_a = agent_store.provision(OWNER_A)
    token_b = agent_store.provision(OWNER_B)

    with db.connection(write=True) as conn:
        conn.execute(
            "INSERT INTO assets(id, room, status) VALUES(?, 'LAB01', 'available')",
            (ASSET_ID,),
        )

    return {
        "db_path": db_path,
        "headers_a": {"Authorization": f"Bearer {token_a}"},
        "headers_b": {"Authorization": f"Bearer {token_b}"},
    }


def test_loan_conflict_allows_at_most_one_open_loan(loan_env):
    proposal = agent.Proposal(
        status="proposed",
        action="create_loan",
        arguments={"asset_id": ASSET_ID},
        reason="L01 concurrency test",
    )
    gate = agent.ConfirmationGate()

    token_a = gate.issue(OWNER_A, proposal)
    token_b = gate.issue(OWNER_B, proposal)

    barrier = Barrier(2)

    def confirm(item):
        token, headers = item
        with TestClient(app) as client:
            barrier.wait(timeout=15)
            response = client.post(
                "/api/agent/confirm",
                json={"token": token},
                headers=headers,
            )
            return response.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(
            confirm,
            [
                (token_a, loan_env["headers_a"]),
                (token_b, loan_env["headers_b"]),
            ],
        ))

    assert sorted(statuses) == [200, 409]

    with sqlite3.connect(loan_env["db_path"]) as conn:
        count = conn.execute(
            """
            SELECT COUNT(*) FROM loans
            WHERE asset=? AND returned IS NULL
            """,
            (ASSET_ID,),
        ).fetchone()[0]

    assert count == 1


def test_loan_forbidden_when_requesting_another_users_loan(
    loan_env, monkeypatch
):
    with db.connection(write=True) as conn:
        loan_id = conn.execute(
            """
            INSERT INTO loans(asset, owner, borrowed, due, returned)
            VALUES(?, ?, '2026-12-01', '2026-12-08', NULL)
            """,
            (ASSET_ID, OWNER_A),
        ).lastrowid

    def fake_chat(messages, tools=None):
        return {
            "message": {
                "content": json.dumps({
                    "action": "return_loan",
                    "arguments": {"loan_id": str(loan_id)},
                    "reason": "Test unauthorized loan return",
                })
            }
        }

    monkeypatch.setattr(agent.llm, "co_ollama", lambda: True)
    monkeypatch.setattr(agent.llm, "chat", fake_chat)

    with TestClient(app) as client:
        response = client.post(
            "/api/agent/propose",
            json={"request": f"Trả lượt mượn mã {loan_id}"},
            headers=loan_env["headers_b"],
        )

    assert response.status_code == 403

    with db.connection() as conn:
        loan = conn.execute(
            "SELECT owner, returned FROM loans WHERE id=?",
            (loan_id,),
        ).fetchone()

    assert loan["owner"] == OWNER_A
    assert loan["returned"] is None


def test_loan_api_create_list_and_return(loan_env):
    headers = loan_env["headers_a"]

    with TestClient(app) as client:
        created = client.post(
            "/api/loans",
            json={
                "asset_id": ASSET_ID,
                "borrowed": "2026-12-16",
                "due": "2026-12-20",
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        loan_id = created.json()["loan_id"]

        listed = client.get("/api/loans", headers=headers)
        assert listed.status_code == 200
        assert any(item["loan_id"] == loan_id for item in listed.json())

        active = client.get(
            "/api/loans?active_only=true",
            headers=headers,
        )
        assert active.status_code == 200
        assert any(item["loan_id"] == loan_id for item in active.json())

        returned = client.post(
            f"/api/loans/{loan_id}/return",
            headers=headers,
        )
        assert returned.status_code == 200, returned.text
        assert returned.json()["loan_id"] == loan_id
        assert returned.json()["returned"]

        repeated = client.post(
            f"/api/loans/{loan_id}/return",
            headers=headers,
        )
        assert repeated.status_code == 409

        active_after_return = client.get(
            "/api/loans?active_only=true",
            headers=headers,
        )
        assert all(
            item["loan_id"] != loan_id
            for item in active_after_return.json()
        )


def test_loan_api_isolates_loans_by_owner(loan_env):
    with TestClient(app) as client:
        created = client.post(
            "/api/loans",
            json={
                "asset_id": ASSET_ID,
                "borrowed": "2026-12-16",
                "due": "2026-12-20",
            },
            headers=loan_env["headers_a"],
        )
        assert created.status_code == 201, created.text
        loan_id = created.json()["loan_id"]

        other_list = client.get(
            "/api/loans",
            headers=loan_env["headers_b"],
        )
        assert other_list.status_code == 200
        assert all(
            item["loan_id"] != loan_id
            for item in other_list.json()
        )

        forbidden_return = client.post(
            f"/api/loans/{loan_id}/return",
            headers=loan_env["headers_b"],
        )
        assert forbidden_return.status_code == 403


def test_loan_api_rejects_missing_asset_and_invalid_date_order(loan_env):
    headers = loan_env["headers_a"]

    with TestClient(app) as client:
        missing_asset = client.post(
            "/api/loans",
            json={
                "asset_id": "UNKNOWN_TEST_ASSET",
                "borrowed": "2026-12-16",
                "due": "2026-12-20",
            },
            headers=headers,
        )
        assert missing_asset.status_code == 404

        invalid_dates = client.post(
            "/api/loans",
            json={
                "asset_id": ASSET_ID,
                "borrowed": "2026-12-25",
                "due": "2026-12-20",
            },
            headers=headers,
        )
        assert invalid_dates.status_code == 422


def test_loan_api_requires_authentication():
    with TestClient(app) as client:
        listed = client.get("/api/loans")
        created = client.post(
            "/api/loans",
            json={
                "asset_id": ASSET_ID,
                "borrowed": "2026-12-16",
                "due": "2026-12-20",
            },
        )
        returned = client.post("/api/loans/1/return")

    assert listed.status_code == 401
    assert created.status_code == 401
    assert returned.status_code == 401
