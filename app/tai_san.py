"""Asset catalog and QR code API routes."""
from io import BytesIO
from typing import Annotated

import qrcode
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, StringConstraints

from . import audit_ops, db, db_ops
from .auth import current_owner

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
    """Create a loan for the authenticated user."""
    with db.connection(write=True) as conn:
        result = db_ops.create_loan(**body.model_dump(), owner=owner, connection=conn)
        audit_ops.append_audit_log_conn(conn, "loan.created", "loan", str(result["loan_id"]),
                                        actor_id=owner, details=body.model_dump())
        return result


@router.post("/api/loans/{loan_id}/return")
def post_return_loan(
    loan_id: int,
    owner: Annotated[str, Depends(current_owner)],
):
    """Return a loan owned by the authenticated user."""
    with db.connection(write=True) as conn:
        result = db_ops.return_loan(loan_id, owner, connection=conn)
        audit_ops.append_audit_log_conn(conn, "loan.returned", "loan", str(loan_id),
                                        actor_id=owner, details=result)
        return result
