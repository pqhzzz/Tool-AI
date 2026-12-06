"""API demo đặt phòng theo khoảng thời gian nửa mở."""
import csv
import sqlite3
from contextlib import closing
from datetime import timezone
from secrets import compare_digest

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel

from . import config

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


class BookingRequest(BaseModel):
    room_id: str
    start: AwareDatetime
    end: AwareDatetime


def require_demo_key(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    key = config.ADMIN_KEY
    if not key or not credentials or not compare_digest(
        credentials.credentials.encode("utf-8"), key.encode("utf-8")
    ):
        raise HTTPException(401, "Cần khóa demo hợp lệ", headers={"WWW-Authenticate": "Bearer"})


@router.post("/api/bookings", status_code=201, dependencies=[Depends(require_demo_key)])
def create_booking(booking: BookingRequest):
    start, end = (
        stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
        for stamp in (booking.start, booking.end)
    )
    if start >= end:
        raise HTTPException(422, "Giờ bắt đầu phải trước giờ kết thúc")
    with (config.DATA / "rooms.csv").open(encoding="utf-8-sig", newline="") as rooms:
        if not any(row["room_id"] == booking.room_id for row in csv.DictReader(rooms)):
            raise HTTPException(404, "Phòng không tồn tại")

    with closing(sqlite3.connect(config.DB_PATH, timeout=30)) as db, db:
        # Giữ khóa ghi đến khi kết thúc kiểm tra và chèn, kể cả với nhiều worker.
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY,
                room_id TEXT NOT NULL,
                start TEXT NOT NULL,
                end TEXT NOT NULL CHECK (start < end)
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS bookings_room_start ON bookings (room_id, start)
        """)
        db.execute("""
            CREATE TRIGGER IF NOT EXISTS bookings_no_overlap
            BEFORE INSERT ON bookings
            WHEN EXISTS (
                SELECT 1 FROM bookings
                WHERE room_id = NEW.room_id AND start < NEW.end AND end > NEW.start
            )
            BEGIN
                SELECT RAISE(ABORT, 'booking_overlap');
            END
        """)
        try:
            cursor = db.execute(
                "INSERT INTO bookings (room_id, start, end) VALUES (?, ?, ?)",
                (booking.room_id, start, end),
            )
        except sqlite3.IntegrityError as error:
            if str(error) == "booking_overlap":
                raise HTTPException(409, "Phòng đã có lịch trong khoảng này") from error
            raise

    return {"id": cursor.lastrowid, "room_id": booking.room_id,
            "start": booking.start.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "end": booking.end.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")}
