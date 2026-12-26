"""Kiểm tra đường lui và phục hồi của backend mà không cần tải model."""
import httpx
from fastapi.testclient import TestClient

from app import agent_store, config, llm
from app.main import app


def test_qwen_structured_output(monkeypatch):
    monkeypatch.setattr(config, "MO_HINH_SINH", "qwen3.5:4b")
    monkeypatch.setattr(llm, "_request", lambda path, validate, *, body: body)
    for options in ({"tools": agent_store.READ_TOOLS}, {"schema": {"type": "object"}}, {}):
        body = llm.chat([], **options)
        assert body["model"] == "qwen3.5:4b" and body["think"] is False


def test_backend_recovers_after_ollama_restart(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "rag.db"))
    agent_store.initialize()
    clock, online, loaded, chat_status = 100, True, False, "ok"

    def ollama(request):
        if not online:
            raise httpx.ConnectError("connection refused", request=request)
        if request.url.path == "/api/tags":
            models = [{"name": config.MO_HINH_SINH}] if loaded else []
            return httpx.Response(200, json={"models": models})
        assert request.extensions["timeout"]["read"] == config.OLLAMA_READ_TIMEOUT
        if chat_status == "slow":
            raise httpx.ReadTimeout("slow model", request=request)
        if chat_status == "json":
            return httpx.Response(200, text="<html>")
        if chat_status == "shape":
            return httpx.Response(200, json={"message": []})
        return httpx.Response(200, json={"message": {"content": '{"sources":["rooms#LAB01"]}'}})

    with httpx.Client(transport=httpx.MockTransport(ollama)) as model, TestClient(app) as api:
        monkeypatch.setattr(llm, "_readiness", None)
        monkeypatch.setattr(llm, "monotonic", lambda: clock)
        monkeypatch.setattr(config, "LLM_MODE", "ollama")
        monkeypatch.setattr(llm.httpx, "get", model.get)
        monkeypatch.setattr(llm.httpx, "post", model.post)

        def health(mode):
            assert api.get("/api/suc-khoe").json() == {"ok": True, "llm": mode}

        def ask():
            return api.post("/api/rag/ask", json={"question": "Phòng LAB01"}).json()["mode"]

        health("offline")
        loaded, clock = True, clock + 3
        health("ollama")
        online = False
        assert ask() == "extractive"
        health("offline")
        online, clock = True, clock + 3
        health("ollama")
        for chat_status in ("slow", "json", "shape"):
            assert ask() == "extractive"
        chat_status = "ok"
        assert ask() == "ollama"

    for reason in ("model_not_loaded", "ConnectError", "ReadTimeout", "invalid_json", "invalid_response"):
        assert f"error={reason}" in caplog.text
