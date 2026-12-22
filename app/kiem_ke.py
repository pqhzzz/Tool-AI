"""Inventory session API routes."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, StringConstraints

from . import db, db_ops
from .auth import current_owner, current_staff

router = APIRouter(tags=["Kiểm kê tài sản"])


class InventoryCreate(BaseModel, extra="forbid"):
    room_id: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
    ]


class InventoryScanCreate(BaseModel, extra="forbid"):
    asset_id: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
    ]
    scanned_room: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
    ]


def require_session_access(session_id, owner, *, write=False):
    with db.connection() as conn:
        row = conn.execute(
            "SELECT created_by FROM inventory_sessions WHERE session_id=?",
            (session_id,),
        ).fetchone()

    if not row:
        raise db_ops.DataError(404, "Phiên kiểm kê không tồn tại.")

    if row["created_by"] is not None and row["created_by"] != owner:
        raise db_ops.DataError(403, "Bạn không có quyền truy cập phiên kiểm kê.")

    if write and row["created_by"] is None:
        raise db_ops.DataError(403, "Phiên kiểm kê không thuộc người dùng này.")
    if row["created_by"] is None:
        current_staff(owner)


@router.get("/api/inventory")
def list_inventory(
    owner: Annotated[str, Depends(current_owner)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """List the authenticated user's completed inventory sessions."""
    return db_ops.list_completed_inventory(owner, limit=limit, offset=offset)


@router.post("/api/inventory", status_code=status.HTTP_201_CREATED)
def post_inventory(
    body: InventoryCreate,
    owner: Annotated[str, Depends(current_owner)],
):
    """Create an inventory session."""
    return db_ops.create_inventory_session(
        room_id=body.room_id,
        created_by=owner,
    )


@router.post(
    "/api/inventory/{session_id}/scans",
    status_code=status.HTTP_201_CREATED,
)
def post_inventory_scan(
    session_id: str,
    body: InventoryScanCreate,
    owner: Annotated[str, Depends(current_owner)],
):
    """Record an asset scan."""
    require_session_access(session_id, owner, write=True)
    return db_ops.add_inventory_scan(
        session_id=session_id,
        asset_id=body.asset_id,
        scanned_room=body.scanned_room,
    )


@router.get("/api/inventory/{session_id}")
def get_inventory(
    session_id: str,
    owner: Annotated[str, Depends(current_owner)],
):
    """Get inventory reconciliation results."""
    require_session_access(session_id, owner)
    return db_ops.get_inventory_summary(session_id)


@router.post("/api/inventory/{session_id}/complete")
def post_inventory_complete(
    session_id: str,
    owner: Annotated[str, Depends(current_owner)],
):
    """Complete an inventory session."""
    require_session_access(session_id, owner, write=True)
    return db_ops.complete_inventory_session(session_id)
