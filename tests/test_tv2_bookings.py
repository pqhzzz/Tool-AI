import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import agent_store, config
from app.main import app

START = "2099-12-08T09:00:00+07:00"
END = "2099-12-08T10:00:00+07:00"


@pytest.fixture
def booking_env(tmp_path, monkeypatch):
    db_path = tmp_path / "bookings.db"
    monkeypatch.setattr(config, "DB_PATH", str(db_path))

    agent_store.initialize()
    token = agent_store.provision("F2_TEST_USER")

    return db_path, {"Authorization": f"Bearer {token}"}


def book(client, headers, start=START, end=END, room="LAB01"):
    return client.post(
        "/api/bookings",
        json={"room_id": room, "start": start, "end": end},
        headers=headers,
    )


def test_booking_created_and_requires_authentication(booking_env):
    _, headers = booking_env

    with TestClient(app) as client:
        unauthenticated = client.post(
            "/api/bookings",
            json={"room_id": "LAB01", "start": START, "end": END},
        )
        created = book(client, headers)

    assert unauthenticated.status_code == 401
    assert created.status_code == 201


@pytest.mark.parametrize(
    ("start", "end", "room", "expected"),
    [
        pytest.param(START, END, "LAB01", 409, id="exact-overlap"),
        pytest.param(
            "2099-12-08T09:30:00+07:00",
            "2099-12-08T10:30:00+07:00",
            "LAB01", 409, id="partial-overlap",
        ),
        pytest.param(
            END, "2099-12-08T11:00:00+07:00",
            "LAB01", 201, id="adjacent-after",
        ),
        pytest.param(
            "2099-12-08T08:00:00+07:00",
            START, "LAB01", 201, id="adjacent-before",
        ),
        pytest.param(START, END, "LAB02", 201, id="different-room"),
    ],
)
def test_booking_overlap_rules(booking_env, start, end, room, expected):
    _, headers = booking_env

    with TestClient(app) as client:
        assert book(client, headers).status_code == 201
        response = book(client, headers, start, end, room)

    assert response.status_code == expected


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(START, START, id="zero-length"),
        pytest.param(END, START, id="reverse-interval"),
    ],
)
def test_booking_rejects_invalid_interval(booking_env, start, end):
    _, headers = booking_env

    with TestClient(app) as client:
        response = book(client, headers, start, end)

    assert response.status_code == 422


def test_booking_unknown_room_returns_404(booking_env):
    _, headers = booking_env

    with TestClient(app) as client:
        response = book(client, headers, room="UNKNOWN_ROOM")

    assert response.status_code == 404


def test_booking_concurrent_50_requests_no_overlap(booking_env):
    db_path, headers = booking_env
    barrier = Barrier(50)

    def submit(_):
        with TestClient(app) as client:
            barrier.wait(timeout=30)
            response = book(client, headers)
            return response.status_code

    with ThreadPoolExecutor(max_workers=50) as pool:
        statuses = list(pool.map(submit, range(50)))

    assert sorted(statuses) == [201] + [409] * 49

    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            """
            SELECT COUNT(*) FROM bookings
            WHERE room=? AND start=? AND end=?
            """,
            (
                "LAB01",
                "2099-12-08T02:00:00.000000+00:00",
                "2099-12-08T03:00:00.000000+00:00",
            ),
        ).fetchone()[0]

    assert count == 1

def test_booking_authentication_precedes_unknown_room(booking_env):
    with TestClient(app) as client:
        response = client.post(
            "/api/bookings",
            json={
                "room_id": "UNKNOWN_ROOM",
                "start": START,
                "end": END,
            },
        )

    assert response.status_code == 401
