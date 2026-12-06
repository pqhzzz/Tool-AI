"""Test mẫu. Mỗi dòng của bảng đặc tả trong spec.md phải có một test tương ứng."""
from fastapi.testclient import TestClient

from app.main import app


def test_may_chu_song():
    r = TestClient(app).get("/api/suc-khoe")
    assert r.status_code == 200 and r.json()["llm"] == "offline"
