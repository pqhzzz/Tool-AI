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
