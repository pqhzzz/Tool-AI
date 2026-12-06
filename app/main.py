"""Khung máy chủ FastAPI cho dự án nhóm — thay CK10 - Lab Asset Management và bổ sung API theo spec.md.

Chạy: uvicorn app.main:app --reload    → http://localhost:8000/docs
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import bookings, config, llm

app = FastAPI(title="CK10 - Lab Asset Management", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,  # không dùng "*"
                   allow_methods=["GET", "POST", "DELETE"],
                   allow_headers=["Content-Type", "Authorization"])
app.include_router(bookings.router)


@app.get("/api/suc-khoe")
def suc_khoe():
    """Kiểm tra máy chủ sống và chế độ mô hình (ollama/offline)."""
    return {"ok": True, "llm": "ollama" if llm.co_ollama() else "offline"}
