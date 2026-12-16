"""Khung máy chủ FastAPI cho dự án nhóm — thay CK10 - Lab Asset Management và bổ sung API theo spec.md.

Chạy: uvicorn app.main:app --reload    → http://localhost:8000/docs
"""
import sqlite3
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, StringConstraints

from . import agent, agent_store, agent_turns, config, llm, rag, dat_phong, tai_san, kiem_ke, tu_dong
from .db_ops import DataError
from .audit_ops import append_audit_log, list_audit_log
from .auth import current_owner, current_staff
from . import accounts, phan_tich
app = FastAPI(title="CK10 - Lab Asset Management", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,  # không dùng "*"
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "Authorization"])


app.include_router(dat_phong.router)
app.include_router(accounts.router)
app.include_router(phan_tich.router)
app.include_router(tai_san.router)
app.include_router(kiem_ke.router)
app.include_router(tu_dong.router)


@app.get("/api/suc-khoe")
def suc_khoe():
    """Kiểm tra máy chủ sống và chế độ mô hình (ollama/offline)."""
    try:
        ready = llm.co_ollama()
    except llm.OllamaError:
        ready = False
    return {"ok": True, "llm": "ollama" if ready else "offline"}


class AgentRequest(BaseModel):
    request: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    session_id: uuid.UUID | None = None


class LookupRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    session_id: uuid.UUID | None = None


class ConfirmRequest(BaseModel, extra="forbid"):
    token: Annotated[str, StringConstraints(min_length=1, max_length=128)]


@app.exception_handler(agent_store.StoreError)
async def store_error(request, exc):
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


@app.exception_handler(DataError)
async def data_error(request, exc):
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


@app.post("/api/agent/propose")
def propose(body: AgentRequest, owner: Annotated[str, Depends(current_owner)]):
    """Lưu phiếu chờ xác nhận, không ghi booking hoặc loan."""
    session = str(body.session_id) if body.session_id else None
    proposal = agent_turns.handle(body.request, owner, session) or agent.propose(body.request, owner=owner)
    result = proposal.as_dict()

    if proposal.status == "proposed":
        result["token"] = agent.ConfirmationGate().issue(owner, proposal)
        if proposal.action == "create_loan":
            result["loan_days"] = agent_store.AGENT_LOAN_DAYS

    elif proposal.status in {"rejected", "unavailable"}:
        append_audit_log(
            action=f"agent.{proposal.status}",
            entity_type="agent_proposal",
            entity_id=uuid.uuid4().hex,
            actor_id=owner,
            details={
                "status": proposal.status,
                "request_fingerprint": agent_store.digest(body.request),
            },
        )

    return result


@app.post("/api/agent/confirm")
def confirm(body: ConfirmRequest, owner: Annotated[str, Depends(current_owner)]):
    """Chỉ người sở hữu token mới thực thi được đúng đề xuất đã lưu."""
    try:
        return agent_store.confirm(owner, body.token)

    except agent_store.StoreError as exc:
        append_audit_log(
            action="agent.confirm_failed",
            entity_type="agent_confirmation",
            entity_id=agent_store.digest(body.token),
            actor_id=owner,
            details={
                "http_status": exc.status,
                "error_type": type(exc).__name__,
            },
        )
        raise

@app.get("/api/audit")
def get_audit(
    owner: Annotated[str, Depends(current_staff)],
    actor_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=200),
):
    """Chỉ chuyên viên và quản trị viên được xem nhật ký audit."""
    return list_audit_log(
        actor_id=actor_id,
        entity_type=entity_type,
        entity_id=entity_id,
        limit=limit,
    )


@app.post("/api/rag/ask")
def lookup(body: LookupRequest, credentials: Annotated[
    HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
]):
    """Tra cứu dữ liệu hiện hành, dùng danh tính đã xác thực cho lượt mượn."""
    try:
        owner = agent_store.authenticate(credentials.credentials) if credentials else None
        answer = rag.answer(body.question, owner=owner)
        if owner and body.session_id and answer.get("sources"):
            agent_turns.remember(owner, str(body.session_id), body.question, answer["answer"])
        return answer
    except sqlite3.OperationalError as exc:
        raise HTTPException(503, "Cơ sở dữ liệu chưa sẵn sàng.") from exc


app.mount("/labdesk", StaticFiles(directory=Path(__file__).resolve().parents[1] / "web", html=True), name="labdesk")
