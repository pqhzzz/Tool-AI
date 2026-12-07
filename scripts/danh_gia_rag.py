"""Đánh giá API qua ASGI, không cần chạy máy chủ hoặc tải model.

Chạy: python -m scripts.danh_gia_rag
"""
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


def main():
    with TestClient(app) as client, patch("app.llm.co_ollama", return_value=False):
        def ask(question):
            response = client.post("/api/rag/ask", json={"question": question})
            response.raise_for_status()
            return response.json()

        result = ask("TS0001 ở đâu?")
        assert result["mode"] == "extractive"
        assert result["sources"] == [{"source": "assets.csv#TS0001", "text": result["answer"]}]
        assert "LAB06" in result["answer"] and "QL01" not in result["answer"]
        assert "35 người" in ask("Sức chứa phòng LAB01?")["answer"]
        assert ask("Thông tin TS00010")["sources"] == []
        assert ask("Xin chào")["mode"] == "no_match"
        with patch("app.llm.co_ollama", side_effect=AssertionError("Đếm không cần model")):
            count = ask("Có bao nhiêu thiết bị?")
            assert count["mode"] == "count" and count["total"] == 1500
            assert len(count["sources"]) == 5 and count["dataset"] == "assets.csv"
            assert ask("Đếm thiết bị tại phòng LAB01")["total"] == 179
            assert ask("Có bao nhiêu laptop đang bảo trì tại LAB01?")["total"] == 9
            assert ask("Số lượng phòng")["total"] == 8
            assert ask("Đếm laptop đang bảo trì tại LAB99")["total"] == 0
            assert ask("Có bao nhiêu thiết bị đã cho mượn?")["mode"] == "unsupported"
        results = ask("Máy chiếu đang bảo trì")["sources"]
        assert 0 < len(results) <= 5
        assert all("May chieu" in r["text"] and "maintenance" in r["text"] for r in results)
        assert client.post("/api/rag/ask", json={"question": "  "}).status_code == 422
        assert client.post("/api/agent/propose", json={"request": "Mượn TS0001"}).status_code == 401

        with patch("app.llm.co_ollama", return_value=True), patch("app.llm.chat") as chat:
            chat.return_value = {"message": {"content": '{"sources":["rooms.csv#LAB01"]}'}}
            assert ask("Phòng LAB01")["mode"] == "ollama"
            chat.return_value = {"message": {"content": '{"sources":["invented"]}'}}
            fallback = ask("Phòng LAB01")
            assert fallback["mode"] == "extractive" and "invented" not in str(fallback)
    print("OK: API đề xuất, bộ lọc RAG, trích dẫn, offline và phản hồi model giả lập.")


if __name__ == "__main__":
    main()
