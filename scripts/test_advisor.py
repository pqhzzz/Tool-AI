"""Kiểm tra quyết định của trợ lý trên SQLite tạm, không gọi mô hình thật."""
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import agent_store, config, db, db_ops
from app.agent_tools import VIETNAM
from app.main import app


@pytest.fixture
def ask(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "plan.db"))
    monkeypatch.setattr(config, "LLM_MODE", "offline")
    agent_store.initialize()
    tokens = {user: agent_store.provision(user) for user in ("A", "B")}
    with db.connection(write=True) as conn:
        conn.execute("UPDATE users SET role=? WHERE user_id=?", ("specialist", "B"))
    with TestClient(app) as client:
        session = str(uuid4())

        def send(text, user="A", status=200):
            result = client.post("/api/agent/propose", headers={"Authorization": "Bearer " + tokens[user]},
                                 json={"session_id": session, "request": text})
            assert result.status_code == status, result.text
            return result.json()

        yield send


def test_class_size_and_room_in_one_turn(ask):
    result = ask("LAB03 và lớp tôi có khoảng 45 sinh viên")
    assert "vừa đủ cho 45 người" in result["reason"] and "token" not in result
    assert "phiếu" not in result["reason"] and "mã phòng" not in result["reason"]
    check = ask("Sáng mai từ 8h đến 10h")
    assert check["arguments"]["results"]["room_id"] == "LAB03" and "token" not in check
    larger = ask("Lớp em có 45 sinh viên và 1 giảng viên")
    assert "thiếu 1 chỗ" in larger["reason"]
    assert larger["arguments"]["options"][0]["room_id"] == "LAB04"


def test_change_with_group_size(ask):
    slot = ("2032-04-01T08:00+07:00", "2032-04-01T10:00+07:00")
    code = db_ops.create_booking("LAB01", *slot, "A")["booking_id"]
    db_ops.create_booking("LAB05", *slot, "A")
    ask("LAB03 và lớp tôi có khoảng 45 sinh viên")
    assert f"#{code}" in ask("tôi muốn đổi phòng")["reason"]
    assert "LAB02" not in ask(f"#{code}")["reason"]
    options = ask("Lớp em có tầm 40-45 sinh viên, phòng nào phù hợp?")
    assert f"#{code}" in options["reason"] and "LAB02" not in options["reason"]
    assert "LAB05" not in options["reason"] and "token" not in options
    check = ask("LAB03 có đủ chỗ cho 45 sinh viên không?")
    assert "vừa đủ" in check["reason"] and "còn trống" in check["reason"] and "token" not in check
    small = ask("LAB02")
    assert "thiếu 5 chỗ" in small["reason"] and "token" not in small
    assert "LAB03 (45 chỗ)" in small["reason"] and "LAB05" not in small["reason"]
    proposal = ask("LAB03 và lớp tôi có khoảng 45 sinh viên")
    assert proposal["action"] == "change_room" and "vừa đủ" in proposal["reason"]
    assert proposal["arguments"]["booking_id"] == str(code)
    assert db_ops.list_bookings(room_id="LAB01", owner="A")


def test_group_range_is_not_a_time_range(ask):
    result = ask("Tìm phòng có máy chiếu cho nhóm từ 40 đến 45 sinh viên sáng mai 8h-10h")
    assert result["arguments"]["query"]["capacity"] == 45
    assert result["arguments"]["options"][0]["start"] == "08:00"
    for q in ("Đặt LAB03 cho 45-40 sv", "Đặt LAB03 cho 30 người và 50 người"):
        reply = ask(q)
        assert "tổng số người" in reply["reason"] and "token" not in reply


def test_move_booking(ask):
    slot = ("2032-04-01T08:00+07:00", "2032-04-01T10:00+07:00")
    code = db_ops.create_booking("LAB01", *slot, "A")["booking_id"]
    db_ops.create_booking("LAB04", *slot, "A")
    before = db_ops.list_bookings(owner="A")
    assert f"#{code}" in ask("Tôi muốn đổi phòng đã đặt")["reason"]
    assert "LAB02" in ask(f"#{code}")["reason"]
    proposal = ask("LAB02")
    assert proposal["action"] == "change_room" and db_ops.list_bookings(owner="A") == before
    assert "token" not in ask(f"Đổi lịch #{code} sang LAB03", "B")
    with TestClient(app) as client:
        def move(user, room):
            return client.post(f"/api/bookings/{code}/change-room", json={"from_room": "LAB01", "room_id": room},
                               headers={"Authorization": "Bearer " + agent_store.provision(user)})
        assert move("B", "LAB02").status_code == 404
        assert move("A", "LAB04").status_code == 409
        assert move("A", "LAB03").is_success
        with pytest.raises(agent_store.StoreError, match="đã thay đổi"):
            agent_store.confirm("A", proposal["token"])
    assert db_ops.list_bookings(room_id="LAB03", owner="A")[0]["booking_id"] == code
    proposal = ask(f"Đổi lịch #{code} sang LAB02")
    agent_store.confirm("A", proposal["token"])
    next(r for r in before if r["booking_id"] == code)["room_id"] = "LAB02"
    assert db_ops.list_bookings(owner="A") == before
    proposal = ask("Đổi phòng LAB02 sang LAB03")
    db_ops.create_booking("LAB03", *slot, "B")
    with pytest.raises(agent_store.StoreError, match="đã có lịch"):
        agent_store.confirm("A", proposal["token"])
    assert db_ops.list_bookings(owner="A") == before


def test_clear_loan_request_without_model(ask):
    for text in ("Mượn TS0004", "Cho tôi mượn thiết bị TS0004", "Bạn cho mình mượn chiếc máy có mã TS0004 nhé!"):
        proposal = ask(text)
        assert proposal["action"] == "create_loan" and proposal["token"]
        assert proposal["arguments"] == {"asset_id": "TS0004"}
    for text in ("Tôi muốn TS0004", "TS0004 mượn được không?", "Đừng mượn TS0004", "Mượn TS0004 hoặc TS0005"):
        assert "token" not in ask(text)
    assert not db_ops.list_loans(owner="A", active_only=True)


def test_change_unfinished_booking(ask):
    start = ask("tôi muốn đặt phognf")
    assert start["status"] == "clarify" and "giờ bắt đầu" in start["reason"]
    hours = ask("tôi muốn đặt phòng lab từ 8h đến 10h")
    assert "08:00–10:00" in hours["reason"] and "ngày nào" in hours["reason"]
    assert "đổi sang phòng nào" in ask("tôi muốn đổi phòng")["reason"]
    assert "LAB02" in ask("LAB02")["reason"]
    check = ask("ngày mai")
    assert check["status"] == "answered" and "token" not in check
    assert check["arguments"]["results"]["room_id"] == "LAB02"
    assert "08:00" in check["reason"] and "10:00" in check["reason"]
    assert ask("Đặt phòng đó")["arguments"]["room_id"] == "LAB02"
    assert not db_ops.list_bookings(owner="A")


def test_change_with_new_time_requires_one_room(ask):
    assert "token" not in ask("Đổi sang LAB01 hoặc LAB02 ngày mai 8h-10h")
    result = ask("Đổi phòng sang LAB02 ngày mai 8h-10h")
    assert result["status"] == "answered" and "token" not in result
    assert "LAB02" in result["reason"] and "08:00" in result["reason"]


def test_compare_after_proposal_does_not_rebook(ask):
    proposed = ask("Đặt LAB01 ngày mai 8h-10h")
    assert proposed["status"] == "proposed"
    check = ask("Đổi sang LAB02")
    assert check["status"] == "answered" and "token" not in check
    assert check["arguments"]["query"] == {**proposed["arguments"], "room_id": "LAB02"}
    assert "không hủy" in check["reason"] and not db_ops.list_bookings(owner="A")


def test_change_room_is_read_only_and_scoped(ask):
    ask("Đặt LAB01 ngày 01/04/2032 cho 45 người")
    assert "Không tìm thấy lịch" in ask("Đổi phòng", "B")["reason"]
    assert "LAB01" in ask("Đổi phòng")["reason"]
    assert "token" not in ask("Chuyển sang phòng LAB 2")
    result = ask("8h-10h")
    assert "chỉ có 40 chỗ" in result["reason"] and "token" not in result
    check = ask("Còn LAB03 thì sao?")
    assert check["status"] == "answered" and "01/04/2032" in check["reason"]
    assert check["arguments"]["results"]["room_id"] == "LAB03"
    assert "Không tìm thấy lịch" in ask("Tôi muốn đổi phòng đã đặt")["reason"]
    assert not db_ops.list_bookings(owner="A")


@pytest.mark.parametrize("question", [
    "LAB01 trống từ 8h đến 10h ngày mai không?",
    "Tôi cần một phòng cho 40 người ngày mai 8h-10h",
    "Mình đặt LAB01 ngày mai 8h-10h được không?",
])
def test_ask_availability_not_booking(ask, question):
    answer = ask(question)
    assert answer["status"] == "answered" and "token" not in answer
    assert answer["arguments"]["tool"] in {"check_room_availability", "find_available_rooms"}


def test_explain_room_choice_recheck_and_confirm(ask):
    db_ops.create_booking("LAB02", "2032-04-01T08:00+07:00", "2032-04-01T10:00+07:00", "B")
    question = "Gợi ý phòng cho 40 người ngày 01/04/2032 từ 8h đến 10h"
    result = ask(question)
    assert result["status"] == "answered" and "token" not in result
    assert result["arguments"]["options"][0]["room_id"] == "LAB03"
    assert "dư 5 chỗ" in result["reason"]
    assert "token" not in ask("Chọn phương án 1", "B")
    db_ops.create_booking("LAB03", "2032-04-01T08:00+07:00", "2032-04-01T10:00+07:00", "B")
    changed = ask("Chọn phương án 1")
    assert "đã có lịch" in changed["reason"] and "token" not in changed
    assert any(p["room_id"] == "LAB03" and p["start"] == "10:00" for p in changed["arguments"]["options"])
    proposal = ask("Chọn phương án 1")
    assert proposal["status"] == "proposed" and proposal["arguments"]["room_id"] == "LAB04"
    assert db_ops.list_bookings(owner="A") == []


def test_equipment_filter_and_time(ask):
    with db.connection(write=True) as conn:
        conn.execute("UPDATE assets SET status=? WHERE category=? AND id<>?", ("maintenance", "May chieu", "TS0004"))
    result = ask("Gợi ý phòng có máy chiếu cho 40 người ngày 1/4/2032 từ 8h đến 10h")
    choices = result["arguments"]["options"]
    assert [(p["room_id"], p["start"]) for p in choices] == [("LAB04", "08:00")]
    db_ops.create_loan("TS0004", "B", "2020-01-01", "2020-01-08")
    assert "token" not in ask("1")


def test_explain_compare_and_resize_without_booking(ask):
    initial = ask("Gợi ý phòng cho 40 người có máy chiếu ngày 01/04/2032 từ 8h đến 10h")
    for q in ("Vì sao chọn phương án 1?", "So sánh hai phương án", "So sánh phương án 1 và 3"):
        reply = ask(q)
        assert reply["status"] == "answered" and "token" not in reply
        assert "LAB02" in reply["reason"] and "40" in reply["reason"]
        assert initial["arguments"]["options"] == reply["arguments"]["options"]
    assert "LAB02" not in ask("Vì sao chọn phương án 1?", "B")["reason"]
    assert ask("Vì sao chọn phương án 9?")["status"] == "clarify"
    bigger = ask("Nếu tăng lên 55 người thì sao?")
    assert bigger["arguments"]["options"][0]["room_id"] == "LAB05"
    assert "01/04/2032" in bigger["reason"] and "08:00" in bigger["reason"]
    assert "thiết bị" in bigger["reason"].lower() and "token" not in bigger
    smaller = ask("Giảm đi 10 người")
    assert smaller["arguments"]["options"][0]["room_id"] == "LAB03"
    assert ask("Làm lại")["status"] == "answered"
    assert ask("So sánh các phương án")["status"] == "clarify"
    assert not db_ops.list_bookings(owner="A")


def test_no_feasible_plan(ask):
    result = ask("Gợi ý phòng cho 90 người ngày mai 9h-11h")
    assert "token" not in result and not result["arguments"].get("options")
    assert "70 chỗ" in result["reason"]
    assert "nhóm" in result["reason"] and "LAB" in result["reason"]


def test_personal_priority_and_access(ask):
    today = datetime.now(VIETNAM).date()
    for code, offset in (("TS0004", -3), ("TS0005", 2)):
        db_ops.create_loan(code, "A", (today - timedelta(days=7)).isoformat(),
                           (today + timedelta(days=offset)).isoformat())
    result = ask("Tôi nên trả thiết bị nào trước?")
    assert "token" not in result and "quá hạn 3 ngày" in result["reason"]
    assert result["reason"].index("TS0004") < result["reason"].index("TS0005")
    assert "TS0004" not in ask("Tôi nên trả thiết bị nào trước?", "B")["reason"]
    assert len(db_ops.list_loans(owner="A", active_only=True)) == 2
    ask("Phân tích sử dụng phòng tuần này", status=403)


def test_usage_and_transfer_evidence(ask):
    db_ops.create_booking("LAB02", "2032-04-01T07:30+07:00", "2032-04-01T10:00+07:00", "B")
    result = ask("Phân tích sử dụng phòng ngày 1/4/2032", "B")
    assert "LAB02" in result["reason"] and "20%" in result["reason"]
    assert "token" not in result and "sources" in result["arguments"]
    assert "chưa có" in ask("Phân tích sử dụng phòng ngày 2/4/2032", "B")["reason"].lower()
    transfers = ask("Đề xuất điều chuyển thiết bị ngày 8/12/2026", "B")
    assert "lượt/máy" in transfers["reason"] and "token" not in transfers
    assert ask("Phân tích sử dụng phòng ngày 31/2/2032", "B")["status"] == "clarify"
    targeted = ask("Nên chuyển thiết bị nào sang LAB03 ngày 8/12/2026?", "B")
    moves = [line for line in targeted["reason"].splitlines() if "lượt/máy" in line]
    assert moves and all("đến LAB03" in line for line in moves)


def test_model_only_classifies_never_authorizes(ask, monkeypatch):
    from app import llm
    monkeypatch.setattr(llm, "co_ollama", lambda: True)
    monkeypatch.setattr(llm, "chat", lambda *a, **kw: {"message": {"content": '{"intent":"rooms"}'}})
    ask("Tư vấn nơi kín chỗ nhất tuần này", status=403)
    monkeypatch.setattr(llm, "chat", lambda *a, **kw: {"message": {"content": '{"intent":"rooms","action":"create_booking"}'}})
    assert ask("Tư vấn nơi kín chỗ nhất tuần này", "B")["status"] == "clarify"


def test_all_rooms_busy_keep_duration(ask):
    for room in db_ops.list_rooms():
        db_ops.create_booking(room["room_id"], "2032-04-01T08:00+07:00", "2032-04-01T11:15+07:00", "B")
    suggestion = ask("Tìm phòng cho 40 người ngày 1/4/2032 9h-10h30")
    assert "11:15–12:45" in suggestion["reason"] and "token" not in suggestion
    chosen = ask("Chọn phương án 1")
    assert chosen["arguments"]["start"] == "2032-04-01T11:15:00+07:00"
    assert not db_ops.list_bookings(owner="A")
    agent_store.confirm("A", chosen["token"])
    assert len(db_ops.list_bookings(owner="A")) == 1
