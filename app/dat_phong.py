"""Room and booking API routes."""
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, StringConstraints

from . import db, db_ops
from .audit_ops import append_audit_log_conn
from .auth import current_owner

router = APIRouter(tags=["Phòng và đặt phòng"])


class BookingCreate(BaseModel, extra="forbid"):
    room_id: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
    ]
    start: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
    ]
    end: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
    ]


class RoomChange(BaseModel, extra="forbid"):
    from_room: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
    room_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


@router.post("/api/bookings/{booking_id}/change-room")
def change_room(booking_id: int, body: RoomChange, owner: Annotated[str, Depends(current_owner)]):
    with db.connection(write=True) as conn:
        result = db_ops.change_room(conn, owner, str(booking_id), body.from_room, body.room_id, execute=True)
        append_audit_log_conn(conn, "booking.room_changed", "booking", str(booking_id), actor_id=owner, details=result)
        return result


@router.get("/api/rooms")
def get_rooms():
    """List available rooms."""
    return db_ops.list_rooms()


@router.get("/api/rooms/busy")
def get_busy_slots(
    owner: Annotated[str, Depends(current_owner)],
    from_date: str,
    to_date: str,
    room_id: str | None = None,
):
    """Return anonymous busy slots for an inclusive date range in Vietnam time."""
    return db_ops.list_busy_slots(from_date, to_date, room_id=room_id)


@router.get("/api/bookings")
def get_bookings(
    owner: Annotated[str, Depends(current_owner)],
    room_id: str | None = None,
):
    """List the authenticated user's bookings."""
    return db_ops.list_bookings(room_id=room_id, owner=owner)


@router.post("/api/bookings", status_code=status.HTTP_201_CREATED)
def post_booking(
    body: BookingCreate,
    owner: Annotated[str, Depends(current_owner)],
):
    """Create a booking for the authenticated user."""
    return db_ops.create_booking(
        room_id=body.room_id,
        start=body.start,
        end=body.end,
        owner=owner,
    )
