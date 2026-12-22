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


@router.get("/api/assets/{asset_id}/loan")
def scan_asset(asset_id: str, owner: Annotated[str, Depends(current_owner)]):
    """Tra cứu tem QR; chỉ trả chi tiết phiếu đang mở của chính người quét."""
    with db.connection() as conn:
        row = conn.execute("""
            SELECT a.id, a.category, a.room, a.status, l.id AS loan_id,
                   l.owner=? AS mine, l.borrowed, l.due
            FROM assets a LEFT JOIN loans l ON l.asset=a.id AND l.returned IS NULL
            WHERE a.id=?
        """, (owner, asset_id)).fetchone()
    if not row:
        raise db_ops.DataError(404, "Không tìm thấy tài sản trong danh mục.")
    result = dict(asset_id=row["id"], category=row["category"], room_id=row["room"],
                  status="borrowed" if row["loan_id"] is not None else row["status"])
    if row["mine"]:
        result.update(loan_id=row["loan_id"], borrowed=row["borrowed"], due=row["due"])
    return result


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
