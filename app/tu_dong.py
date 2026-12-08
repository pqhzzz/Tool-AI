"""Reminder and exception management API routes."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, StringConstraints

from . import db_ops
from .auth import current_staff

router = APIRouter(tags=["Nhắc hạn và ngoại lệ"])


class ReminderRunRequest(BaseModel, extra="forbid"):
    as_of: Annotated[
        str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")
    ]


@router.post("/api/reminders/run")
def run_reminders(
    body: ReminderRunRequest,
    owner: Annotated[str, Depends(current_staff)],
):
    """Generate idempotent reminders and exceptions for overdue loans."""
    return db_ops.create_overdue_reminders(body.as_of)


@router.get("/api/reminders/pending")
def get_pending_reminders(
    owner: Annotated[str, Depends(current_staff)],
    limit: int = Query(default=100, ge=1, le=200),
):
    """List reminders waiting for delivery."""
    return db_ops.list_pending_reminders(limit=limit)


@router.post("/api/reminders/{reminder_id}/sent")
def mark_reminder_sent(
    reminder_id: int,
    owner: Annotated[str, Depends(current_staff)],
):
    """Mark a reminder sent after its notification has been delivered."""
    return db_ops.mark_reminder_sent(reminder_id)


@router.get("/api/exceptions")
def get_exceptions(
    owner: Annotated[str, Depends(current_staff)],
    exception_status: Annotated[str | None, Query(alias="status")] = None,
    limit: int = Query(default=100, ge=1, le=200),
):
    """List business exceptions."""
    return db_ops.list_exceptions(
        status=exception_status,
        limit=limit,
    )


@router.post("/api/exceptions/{exception_id}/resolve")
def post_resolve_exception(
    exception_id: int,
    owner: Annotated[str, Depends(current_staff)],
):
    """Resolve one open exception."""
    return db_ops.resolve_exception(exception_id)
