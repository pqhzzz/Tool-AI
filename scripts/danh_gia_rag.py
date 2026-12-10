"""Đánh giá API qua ASGI, không cần chạy máy chủ hoặc tải model.

Chạy: python -m scripts.danh_gia_rag
"""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import agent_store, config, db_ops, rag
from app.agent_tools import VIETNAM
from app.main import app


def main():
    now = datetime(2040, 1, 1, 9, tzinfo=VIETNAM)
    with (TemporaryDirectory() as tmp, patch.object(config, "DB_PATH", str(Path(tmp) / "rag.db")),
          TestClient(app) as client, patch("app.llm.co_ollama", return_value=False),
          patch.object(rag, "datetime") as clock):
        clock.now.return_value = now
        agent_store.initialize()
        owner, other = ({"Authorization": f"Bearer {agent_store.provision(user)}"} for user in ("A", "B"))

        def post(question, headers=None):
            return client.post("/api/rag/ask", json={"question": question}, headers=headers)

        def ask(question, headers=None):
            response = post(question, headers)
            response.raise_for_status()
            return response.json()

        result = ask("TS0001 ở đâu?")
        assert result["mode"] == "extractive"
        assert result["sources"] == [{"source": "assets#TS0001", "text": result["answer"]}]
        assert "LAB06" in result["answer"] and "QL01" not in result["answer"]
        assert "LAB07" in ask("Phòng nào có sức chứa 65 người?")["answer"]
        assert "35 người" in ask("Sức chứa phòng LAB01?")["answer"]
        assert ask("Thông tin TS00010")["sources"] == []
        assert ask("Xin chào")["mode"] == "no_match"
        with patch("app.llm.co_ollama", side_effect=AssertionError("Đếm không cần model")):
            count = ask("Có bao nhiêu thiết bị?")
            assert count["mode"] == "count" and count["total"] == 1500
            assert len(count["sources"]) == 5 and count["dataset"] == "assets"
            assert ask("Đếm thiết bị tại phòng LAB01")["total"] == 179
            assert ask("Có bao nhiêu laptop đang bảo trì tại LAB01?")["total"] == 9
            assert ask("Số lượng phòng")["total"] == 8
            assert ask("Đếm laptop đang bảo trì tại LAB99")["total"] == 0

        results = ask("Máy chiếu đang bảo trì")["sources"]
        assert 0 < len(results) <= 5
        assert all("May chieu" in r["text"] and "maintenance" in r["text"] for r in results)
        assert client.post("/api/rag/ask", json={"question": "  "}).status_code == 422
        assert client.post("/api/agent/propose", json={"request": "Mượn TS0001"}).status_code == 401

        count = "Có bao nhiêu thiết bị đang được mượn?"
        mine = "Tôi đang mượn những thiết bị nào?"
        overdue = "Tôi có thiết bị nào quá hạn không?"
        for question in (count, mine, overdue):
            assert post(question).status_code == 401
            assert post(question, {"Authorization": "Bearer invalid"}).status_code == 401
        before = ask(count, owner)["total"]
        asset = db_ops.list_assets(status="available", borrowable=True, limit=1)[0]["asset_id"]
        loan = db_ops.create_loan(asset, "A", "2000-01-01", "2000-01-02")
        assert ask(count, owner)["total"] == before + 1
        for question in (mine, overdue):
            assert asset in ask(question, owner)["answer"]
            assert ask(question, other)["sources"] == []
        db_ops.return_loan(loan["loan_id"], "A")
        assert ask(count, owner)["total"] == before
        assert ask(mine, owner)["sources"] == []

        today = now.date().isoformat()
        window = "Phòng nào đang trống từ 8h đến 10h?"
        before = ask(window)["sources"]
        booked = before[1]
        room = booked["source"].split("#")[1]
        db_ops.create_booking(room, today + "T08:00:00+07:00", today + "T10:00:00+07:00", "A")
        assert booked not in ask(window)["sources"]
        assert room in ask("Phòng nào đang trống từ 10h đến 11h?")["answer"]
        capacity = ask("Phòng nào còn trống và chứa được 40 người?")
        assert "LAB01" not in capacity["answer"] and room not in capacity["answer"] and capacity["sources"]

        with patch("app.llm.co_ollama", return_value=True), patch("app.llm.chat") as chat:
            chat.return_value = {"message": {"content": '{"sources":["rooms#LAB01"]}'}}
            assert ask("Phòng LAB01")["mode"] == "ollama"
            chat.return_value = {"message": {"content": '{"sources":["invented"]}'}}
            fallback = ask("Phòng LAB01")
            assert fallback["mode"] == "extractive" and "invented" not in str(fallback)
    print("OK: RAG SQLite, lịch phòng, xác thực, phạm vi phiếu mượn và phản hồi model giả lập.")


if __name__ == "__main__":
    main()
