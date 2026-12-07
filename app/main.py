"""Khung máy chủ FastAPI cho dự án nhóm — thay CK10 - Lab Asset Management và bổ sung API theo spec.md.

Chạy: uvicorn app.main:app --reload    → http://localhost:8000/docs
"""
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, StringConstraints

from . import agent, agent_store, config, llm, rag

app = FastAPI(title="CK10 - Lab Asset Management", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,  # không dùng "*"
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "Authorization"])


@app.get("/api/suc-khoe")
def suc_khoe():
    """Kiểm tra máy chủ sống và chế độ mô hình (ollama/offline)."""
    return {"ok": True, "llm": "ollama" if llm.co_ollama() else "offline"}


class AgentRequest(BaseModel):
    request: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class LookupRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ConfirmRequest(BaseModel, extra="forbid"):
    token: Annotated[str, StringConstraints(min_length=1, max_length=128)]


def current_owner(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]):
    if credentials is None:
        raise HTTPException(401, "Cần bearer token.", headers={"WWW-Authenticate": "Bearer"})
    return agent_store.authenticate(credentials.credentials)


@app.exception_handler(agent_store.StoreError)
async def store_error(request, exc):
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


@app.post("/api/agent/propose")
def propose(body: AgentRequest, owner: Annotated[str, Depends(current_owner)]):
    """Lưu phiếu chờ xác nhận, không ghi booking hoặc loan."""
    proposal = agent.propose(body.request, owner=owner)
    result = proposal.as_dict()
    if proposal.status == "proposed":
        result["token"] = agent.ConfirmationGate().issue(owner, proposal)
    return result


@app.post("/api/agent/confirm")
def confirm(body: ConfirmRequest, owner: Annotated[str, Depends(current_owner)]):
    """Chỉ người sở hữu token mới thực thi được đúng đề xuất đã lưu."""
    return agent_store.confirm(owner, body.token)


@app.post("/api/rag/ask")
def lookup(body: LookupRequest):
    """Tra cứu hoặc đếm phòng/tài sản; trả tối đa 5 nguồn minh họa."""
    try:
        return rag.answer(body.question)
    except (OSError, UnicodeError, KeyError) as exc:
        raise HTTPException(503, "Không đọc được danh mục mô phỏng.") from exc
