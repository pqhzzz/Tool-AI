import pytest
from fastapi.testclient import TestClient

from app import agent_store, config, db
from app.main import app

ROOM_A = "F1_TEST_ROOM_A"
ROOM_B = "F1_TEST_ROOM_B"
ASSET_1 = "F1_TEST_ASSET_01"
ASSET_2 = "F1_TEST_ASSET_02"
ASSET_3 = "F1_TEST_ASSET_03"
ASSET_4 = "F1_TEST_ASSET_04"
ASSET_5 = "F1_TEST_ASSET_05"


@pytest.fixture
def inventory_env(tmp_path, monkeypatch):
    db_path = tmp_path / "inventory.db"
    monkeypatch.setattr(config, "DB_PATH", str(db_path))

    agent_store.initialize()
    token = agent_store.provision("F1_TEST_USER")
    other_token = agent_store.provision("F1_OTHER_USER")

    with db.connection(write=True) as conn:
        conn.executemany(
            "INSERT INTO rooms(id, capacity) VALUES(?, ?)",
            [(ROOM_A, 10), (ROOM_B, 10)],
        )
        conn.executemany(
            "INSERT INTO assets(id, room, status) VALUES(?, ?, 'available')",
            [
                (ASSET_1, ROOM_A),
                (ASSET_2, ROOM_A),
                (ASSET_3, ROOM_A),
                (ASSET_4, ROOM_A),
                (ASSET_5, ROOM_B),
            ],
        )

    return {
        "headers": {"Authorization": f"Bearer {token}"},
        "other_headers": {"Authorization": f"Bearer {other_token}"},
    }


def create_session(client, headers, room_id=ROOM_A):
    return client.post(
        "/api/inventory",
        json={"room_id": room_id},
        headers=headers,
    )


def scan_asset(client, headers, session_id, asset_id, scanned_room=ROOM_A):
    return client.post(
        f"/api/inventory/{session_id}/scans",
        json={"asset_id": asset_id, "scanned_room": scanned_room},
        headers=headers,
    )


def test_inventory_session_creation_and_authentication(inventory_env):
    headers = inventory_env["headers"]

    with TestClient(app) as client:
        unauthenticated = create_session(client, {})
        unknown_room = create_session(client, headers, "UNKNOWN_ROOM")
        created = create_session(client, headers)

    assert unauthenticated.status_code == 401
    assert unknown_room.status_code == 404
    assert created.status_code == 201
    assert created.json()["room_id"] == ROOM_A
    assert created.json()["status"] == "open"


def test_inventory_summary_detects_missing_and_wrong_room(inventory_env):
    headers = inventory_env["headers"]

    with TestClient(app) as client:
        created = create_session(client, headers)
        assert created.status_code == 201
        session_id = created.json()["session_id"]

        wrong_scan = scan_asset(
            client, headers, session_id, ASSET_1, ROOM_B
        )
        correct_scan = scan_asset(
            client, headers, session_id, ASSET_2
        )
        summary = client.get(
            f"/api/inventory/{session_id}",
            headers=headers,
        )

    assert wrong_scan.status_code == 201
    assert correct_scan.status_code == 201
    assert summary.status_code == 200

    result = summary.json()
    assert result["scanned_count"] == 2
    assert set(result["missing_asset_ids"]) == {ASSET_3, ASSET_4}
    assert result["wrong_room"] == [
        {
            "asset_id": ASSET_1,
            "expected_room": ROOM_A,
            "scanned_room": ROOM_B,
        }
    ]


def test_inventory_duplicate_scan_returns_409(inventory_env):
    headers = inventory_env["headers"]

    with TestClient(app) as client:
        created = create_session(client, headers)
        session_id = created.json()["session_id"]

        first = scan_asset(client, headers, session_id, ASSET_1)
        duplicate = scan_asset(client, headers, session_id, ASSET_1)

    assert first.status_code == 201
    assert duplicate.status_code == 409


def test_inventory_completed_session_rejects_new_scans(inventory_env):
    headers = inventory_env["headers"]

    with TestClient(app) as client:
        created = create_session(client, headers)
        session_id = created.json()["session_id"]

        scanned = scan_asset(client, headers, session_id, ASSET_1)
        completed = client.post(
            f"/api/inventory/{session_id}/complete",
            headers=headers,
        )
        after_complete = scan_asset(
            client, headers, session_id, ASSET_2
        )

    assert scanned.status_code == 201
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert after_complete.status_code == 409


def test_inventory_session_is_private_to_creator(inventory_env):
    headers = inventory_env["headers"]
    other_headers = inventory_env["other_headers"]

    with TestClient(app) as client:
        created = create_session(client, headers)
        session_id = created.json()["session_id"]

        other_read = client.get(
            f"/api/inventory/{session_id}",
            headers=other_headers,
        )
        other_scan = scan_asset(
            client, other_headers, session_id, ASSET_1
        )

    assert other_read.status_code == 403
    assert other_scan.status_code == 403


def test_inventory_summary_classifies_extra_assets_without_overlap(inventory_env):
    headers = inventory_env["headers"]

    with TestClient(app) as client:
        created = create_session(client, headers)
        assert created.status_code == 201
        session_id = created.json()["session_id"]

        correct_scan = scan_asset(
            client, headers, session_id, ASSET_1, ROOM_A
        )
        wrong_scan = scan_asset(
            client, headers, session_id, ASSET_2, ROOM_B
        )
        extra_scan = scan_asset(
            client, headers, session_id, ASSET_5, ROOM_A
        )
        summary = client.get(
            f"/api/inventory/{session_id}",
            headers=headers,
        )

    assert correct_scan.status_code == 201
    assert wrong_scan.status_code == 201
    assert extra_scan.status_code == 201
    assert summary.status_code == 200

    result = summary.json()
    assert result["scanned_count"] == 3
    assert set(result["missing_asset_ids"]) == {ASSET_3, ASSET_4}
    assert set(result["extra_asset_ids"]) == {ASSET_5}
    assert result["wrong_room"] == [
        {
            "asset_id": ASSET_2,
            "expected_room": ROOM_A,
            "scanned_room": ROOM_B,
        }
    ]

    groups = [
        set(result["missing_asset_ids"]),
        set(result["extra_asset_ids"]),
        {item["asset_id"] for item in result["wrong_room"]},
    ]
    for index, first in enumerate(groups):
        for second in groups[index + 1:]:
            assert first.isdisjoint(second)
