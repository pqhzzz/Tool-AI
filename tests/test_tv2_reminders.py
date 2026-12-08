import pytest
from fastapi.testclient import TestClient

from app import agent_store, config, db
from app.main import app

AS_OF = "2026-10-01"
DUE_DATE = "2026-09-01"


@pytest.fixture
def reminder_env(tmp_path, monkeypatch):
    db_path = tmp_path / "reminders.db"
    monkeypatch.setattr(config, "DB_PATH", str(db_path))

    agent_store.initialize()
    member_token = agent_store.provision("F4_MEMBER")
    staff_token = agent_store.provision("F4_SPECIALIST")

    open_asset = "F4_TEST_OPEN_ASSET"
    returned_asset = "F4_TEST_RETURNED_ASSET"

    with db.connection(write=True) as conn:
        conn.execute(
            "UPDATE users SET role='specialist' WHERE user_id=?",
            ("F4_SPECIALIST",),
        )
        conn.executemany(
            "INSERT INTO assets(id, room, status) VALUES(?, 'LAB01', 'available')",
            [(open_asset,), (returned_asset,)],
        )

        open_loan_id = conn.execute(
            """
            INSERT INTO loans(asset, owner, borrowed, due, returned)
            VALUES(?, ?, '2026-08-01', ?, NULL)
            """,
            (open_asset, "F4_MEMBER", DUE_DATE),
        ).lastrowid

        returned_loan_id = conn.execute(
            """
            INSERT INTO loans(asset, owner, borrowed, due, returned)
            VALUES(?, ?, '2026-08-01', ?, '2026-09-15')
            """,
            (returned_asset, "F4_MEMBER", DUE_DATE),
        ).lastrowid

    return {
        "member": {"Authorization": f"Bearer {member_token}"},
        "staff": {"Authorization": f"Bearer {staff_token}"},
        "open_loan_id": open_loan_id,
        "returned_loan_id": returned_loan_id,
    }


def run_reminders(client, headers, as_of=AS_OF):
    return client.post(
        "/api/reminders/run",
        json={"as_of": as_of},
        headers=headers,
    )


def test_reminder_api_requires_staff_role(reminder_env):
    with TestClient(app) as client:
        unauthenticated = run_reminders(client, {})
        member = run_reminders(client, reminder_env["member"])
        specialist = run_reminders(client, reminder_env["staff"])

    assert unauthenticated.status_code == 401
    assert member.status_code == 403
    assert specialist.status_code == 200


def test_reminders_are_idempotent_and_ignore_returned_loans(reminder_env):
    headers = reminder_env["staff"]

    with TestClient(app) as client:
        first = run_reminders(client, headers)
        second = run_reminders(client, headers)
        pending = client.get("/api/reminders/pending", headers=headers)
        exceptions = client.get(
            "/api/exceptions?status=open",
            headers=headers,
        )

    assert first.status_code == 200
    assert first.json() == {
        "as_of": AS_OF,
        "overdue_loans": 1,
        "reminders_created": 1,
        "exceptions_created": 1,
    }

    assert second.status_code == 200
    assert second.json()["reminders_created"] == 0
    assert second.json()["exceptions_created"] == 0

    assert pending.status_code == 200
    assert len(pending.json()) == 1
    assert pending.json()[0]["loan_id"] == reminder_env["open_loan_id"]

    assert all(
        item["loan_id"] != reminder_env["returned_loan_id"]
        for item in pending.json()
    )

    assert exceptions.status_code == 200
    assert len(exceptions.json()) == 1
    assert exceptions.json()[0]["loan_id"] == reminder_env["open_loan_id"]


def test_reminder_can_be_marked_sent(reminder_env):
    headers = reminder_env["staff"]

    with TestClient(app) as client:
        run = run_reminders(client, headers)
        assert run.status_code == 200

        pending = client.get("/api/reminders/pending", headers=headers)
        reminder_id = pending.json()[0]["reminder_id"]

        sent = client.post(
            f"/api/reminders/{reminder_id}/sent",
            headers=headers,
        )
        remaining = client.get(
            "/api/reminders/pending",
            headers=headers,
        )

    assert sent.status_code == 200
    assert sent.json()["status"] == "sent"
    assert remaining.status_code == 200
    assert remaining.json() == []


def test_exception_can_be_resolved(reminder_env):
    headers = reminder_env["staff"]

    with TestClient(app) as client:
        run = run_reminders(client, headers)
        assert run.status_code == 200

        opened = client.get(
            "/api/exceptions?status=open",
            headers=headers,
        )
        exception_id = opened.json()[0]["id"]

        resolved = client.post(
            f"/api/exceptions/{exception_id}/resolve",
            headers=headers,
        )
        remaining_open = client.get(
            "/api/exceptions?status=open",
            headers=headers,
        )
        resolved_list = client.get(
            "/api/exceptions?status=resolved",
            headers=headers,
        )

    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert remaining_open.json() == []
    assert len(resolved_list.json()) == 1


def test_reminder_rejects_invalid_calendar_date(reminder_env):
    with TestClient(app) as client:
        response = run_reminders(
            client,
            reminder_env["staff"],
            as_of="2026-13-40",
        )

    assert response.status_code == 422
