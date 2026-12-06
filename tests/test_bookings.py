import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app

AUTH = {"Authorization": "Bearer f2-test-key"}
START = "2026-12-08T09:00:00+07:00"
END = "2026-12-08T10:00:00+07:00"


@pytest.fixture
def booking_db(tmp_path, monkeypatch):
    path = tmp_path / "bookings.db"
    monkeypatch.setattr(config, "DB_PATH", str(path))
    monkeypatch.setattr(config, "ADMIN_KEY", "f2-test-key")
    return path


@pytest.fixture
def client(booking_db):
    with TestClient(app) as session:
        yield session


def book(client, start=START, end=END, room="LAB01", headers=AUTH):
    return client.post(
        "/api/bookings",
        json={"room_id": room, "start": start, "end": end},
        headers=headers,
    )


def test_booking_created(client):
    response = book(client)
    assert response.status_code == 201, response.text
    assert response.json()["room_id"] == "LAB01"
    assert response.json()["start"] == "2026-12-08T02:00:00Z"
    assert response.json()["end"] == "2026-12-08T03:00:00Z"


@pytest.mark.parametrize(
    ("start", "end", "room", "expected"),
    [
        pytest.param(START, END, "LAB01", 409, id="B02-exact"),
        pytest.param("2026-12-08T02:30:00Z", "2026-12-08T03:30:00Z", "LAB01", 409, id="B03-partial"),
        pytest.param(END, "2026-12-08T11:00:00+07:00", "LAB01", 201, id="B04-adjacent"),
        pytest.param("2026-12-08T08:00:00+07:00", START, "LAB01", 201, id="B05-before"),
        pytest.param(START, END, "LAB02", 201, id="B06-other-room"),
    ],
)
def test_booking_overlap_rules(client, start, end, room, expected):
    assert book(client).status_code == 201
    response = book(client, start, end, room)
    assert response.status_code == expected, response.text


@pytest.mark.parametrize(
    ("start", "end"),
    [pytest.param(START, START, id="B07-zero"), pytest.param(END, START, id="B08-reverse")],
)
def test_booking_invalid_interval(client, start, end):
    assert book(client, start, end).status_code == 422


def test_booking_concurrent(booking_db):
    start_together = Barrier(50)

    def submit(_):
        with TestClient(app) as client:
            start_together.wait(timeout=20)
            return book(client).status_code

    with ThreadPoolExecutor(max_workers=50) as workers:
        statuses = list(workers.map(submit, range(50)))

    assert sorted(statuses) == [201] + [409] * 49
    with sqlite3.connect(booking_db) as db:
        count = db.execute("SELECT COUNT(*) FROM bookings WHERE room_id = ?", ("LAB01",))
        assert count.fetchone() == (1,)


def test_booking_unknown_room(client):
    assert book(client, room="UNKNOWN").status_code == 404


@pytest.mark.parametrize(
    ("room", "end", "headers"),
    [
        pytest.param("LAB01", END, {}, id="B11-missing"),
        pytest.param("LAB01", END, {"Authorization": "Bearer wrong"}, id="B11-invalid"),
        pytest.param("UNKNOWN", END, {}, id="B12-unknown-room"),
        pytest.param("UNKNOWN", START, {}, id="B12-invalid-interval"),
    ],
)
def test_booking_requires_authentication(client, room, end, headers):
    assert book(client, end=end, room=room, headers=headers).status_code == 401
