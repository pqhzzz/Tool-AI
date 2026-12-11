"""Asset catalog and QR code API routes."""
from io import BytesIO
from typing import Annotated, Literal

import qrcode
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, StringConstraints

from . import db, db_ops, loan_requests
from .auth import current_admin, current_owner

router = APIRouter(tags=["Quản lý tài sản"])


@router.get("/api/assets")
def get_assets(
    owner: Annotated[str, Depends(current_owner)],
    room_id: str | None = None,
    asset_status: Annotated[str | None, Query(alias="status")] = None,
    category: str | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    """List and filter assets."""
    return db_ops.list_assets(
        room_id=room_id,
        status=asset_status,
        category=category,
        limit=limit,
        offset=offset,
    )


@router.get("/api/assets/{asset_id}/qr")
def get_asset_qr(
    asset_id: str,
    owner: Annotated[str, Depends(current_owner)],
):
    """Generate a PNG QR code containing the asset ID."""
    asset = db_ops.get_asset(asset_id)

    image = qrcode.make(asset["asset_id"])
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )

class LoanCreate(BaseModel, extra="forbid"):
    asset_id: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
    ]
    borrowed: Annotated[
        str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")
    ]
    due: Annotated[
        str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")
    ]


@router.get("/api/loans")
def get_loans(
    owner: Annotated[str, Depends(current_owner)],
    active_only: bool = False,
):
    """List the authenticated user's loans."""
    return db_ops.list_loans(owner=owner, active_only=active_only)


@router.post("/api/loans", status_code=status.HTTP_201_CREATED)
def post_loan(
    body: LoanCreate,
    owner: Annotated[str, Depends(current_owner)],
):
    """Submit a request; no active loan is created yet."""
    return loan_requests.submit(
        asset_id=body.asset_id,
        owner=owner,
        borrowed=body.borrowed,
        due=body.due,
    )


@router.post("/api/loans/{loan_id}/return")
def post_return_loan(
    loan_id: int,
    owner: Annotated[str, Depends(current_owner)],
):
    """Return a loan owned by the authenticated user."""
    return db_ops.return_loan(loan_id, owner)


@router.get("/api/loan-requests/mine")
def my_requests(owner: Annotated[str, Depends(current_owner)]):
    with db.connection() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM loan_requests WHERE owner=? ORDER BY request_id DESC", (owner,))]


@router.get("/api/loan-requests/pending")
def pending_requests(admin: Annotated[str, Depends(current_admin)]):
    with db.connection() as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM loan_requests WHERE status='pending' ORDER BY request_id")]


@router.post("/api/loan-requests/{request_id}/{decision}")
def review_request(request_id: int, decision: Literal["approved", "rejected"], admin: Annotated[str, Depends(current_admin)]):
    return loan_requests.review(request_id, admin, decision)
