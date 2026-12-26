"""Core database operations for CK10."""
import json
import sqlite3
from contextlib import nullcontext
from uuid import uuid4
from datetime import date, datetime, time, timedelta, timezone

from . import db

VIETNAM = timezone(timedelta(hours=7))


class DataError(Exception):
    """Database operation error with an HTTP-compatible status."""
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def _utc_datetime(value, field):
    if not isinstance(value, str):
        raise DataError(422, f"{field} phải là chuỗi thời gian.")

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise ValueError
    except ValueError:
        raise DataError(422, f"{field} phải có múi giờ hợp lệ.")

    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _iso_date(value, field):
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise DataError(422, f"{field} phải có định dạng YYYY-MM-DD.")
    return parsed.isoformat()


def list_rooms():
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT id AS room_id, capacity FROM rooms ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


def list_assets(*, room_id=None, status=None, category=None,
                limit=100, offset=0, borrowable=False):
    if limit is not None and (not isinstance(limit, int) or not 1 <= limit <= 200):
        raise DataError(422, "limit phải từ 1 đến 200.")
    if not isinstance(offset, int) or offset < 0:
        raise DataError(422, "offset không được âm.")

    conditions = []
    params = []

    for column, value in (
        ("room", room_id),
        ("status", status),
        ("category", category),
    ):
        if value is not None:
            conditions.append(f"{column}=?")
            params.append(value)

    active_loan = "EXISTS (SELECT 1 FROM loans WHERE asset=assets.id AND returned IS NULL)"
    if borrowable:
        conditions.append("NOT " + active_loan)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    sql = """
        SELECT id AS asset_id, category, room AS room_id,
               status, owner_id, qr_code,
    """ + active_loan + """ AS is_borrowed
        FROM assets
    """ + where + " ORDER BY id LIMIT ? OFFSET ?"

    params.extend((-1 if limit is None else limit, offset))

    with db.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row, is_borrowed=bool(row["is_borrowed"])) for row in rows]


def get_asset(asset_id):
    with db.connection() as conn:
        row = conn.execute(
            """
            SELECT id AS asset_id, category, room AS room_id,
                   status, owner_id, qr_code
            FROM assets WHERE id=?
            """,
            (asset_id,),
        ).fetchone()

    if not row:
        raise DataError(404, "Không tìm thấy tài sản.")
    return dict(row)


def list_bookings(*, room_id=None, owner=None):
    conditions = []
    params = []

    if room_id is not None:
        conditions.append("room=?")
        params.append(room_id)
    if owner is not None:
        conditions.append("owner=?")
        params.append(owner)

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    sql = """
        SELECT id AS booking_id, room AS room_id,
               start, end, owner AS user_id
        FROM bookings
    """ + where + " ORDER BY start"

    with db.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def list_busy_slots(from_date, to_date, *, room_id=None):
    first = date.fromisoformat(_iso_date(from_date, "from_date"))
    last = date.fromisoformat(_iso_date(to_date, "to_date"))
    if last < first or first == date.min or last == date.max:
        raise DataError(422, "Khoảng ngày xem lịch không hợp lệ.")
    vietnam = timezone(timedelta(hours=7))
    start = datetime.combine(first, time.min, vietnam)
    end = datetime.combine(last + timedelta(days=1), time.min, vietnam)
    bounds = tuple(stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
                   for stamp in (start, end))
    return list_busy_intervals(*bounds, room_id=room_id)


def list_busy_intervals(start, end, *, room_id=None):
    sql = "SELECT room AS room_id, start, end FROM bookings WHERE start < ? AND end > ?"
    params = [end, start]
    if room_id is not None:
        sql += " AND room = ?"
        params.append(room_id)
    with db.connection() as conn:
        rows = conn.execute(sql + " ORDER BY start, room", params).fetchall()
    return [dict(row) for row in rows]


def check_booking(conn, room_id, start, end):
    if datetime.fromisoformat(start) <= datetime.now(timezone.utc):
        raise DataError(422, "Giờ bắt đầu đặt phòng phải ở tương lai.")
    if not conn.execute("SELECT 1 FROM rooms WHERE id=?", (room_id,)).fetchone():
        raise DataError(404, "Phòng không tồn tại.")
    if conn.execute("SELECT 1 FROM bookings WHERE room=? AND start<? AND end>?",
                    (room_id, end, start)).fetchone():
        raise DataError(409, "Phòng đã có lịch trong khoảng thời gian này.")


def change_room(conn, owner, booking_id, from_room, room_id, *, start=None, end=None, execute=False):
    """Đọc lại lịch trong giao dịch ghi; giữ nguyên mã lịch, chủ và hai mốc giờ."""
    row = conn.execute("SELECT room,start,end FROM bookings WHERE id=? AND owner=?",
                       (booking_id, owner)).fetchone()
    if not row:
        raise DataError(404, "Không tìm thấy lịch của bạn.")
    if row["room"] != from_room or (start is not None and (row["start"], row["end"]) != (start, end)):
        raise DataError(409, "Lịch đã thay đổi. Hãy kiểm tra lại trước khi đổi phòng.")
    if room_id == from_room:
        raise DataError(422, "Bạn cần chọn phòng khác phòng hiện tại.")
    check_booking(conn, room_id, row["start"], row["end"])
    if execute:
        conn.execute("UPDATE bookings SET room=? WHERE id=? AND owner=?", (room_id, booking_id, owner))
    return {"booking_id": int(booking_id), "from_room": from_room, "room_id": room_id}


def create_booking(room_id, start, end, owner, *, connection=None):
    start_utc = _utc_datetime(start, "start")
    end_utc = _utc_datetime(end, "end")

    if start_utc >= end_utc:
        raise DataError(422, "Thời điểm bắt đầu phải trước thời điểm kết thúc.")
    if not isinstance(owner, str) or not owner.strip():
        raise DataError(422, "Thiếu người đặt phòng.")

    try:
        with (db.connection(write=True) if connection is None else nullcontext(connection)) as conn:
            check_booking(conn, room_id, start_utc, end_utc)
            result = conn.execute(
                """
                INSERT INTO bookings(room, start, end, owner)
                VALUES (?, ?, ?, ?)
                """,
                (room_id, start_utc, end_utc, owner),
            )
            booking_id = result.lastrowid
    except sqlite3.IntegrityError as exc:
        if "booking_overlap" in str(exc):
            raise DataError(409, "Phòng đã có lịch trong khoảng thời gian này.")
        raise

    return {"booking_id": booking_id}


def list_loans(*, owner=None, active_only=False, due_before=None, limit=None):
    conditions = []
    params = []

    if owner is not None:
        conditions.append("owner=?")
        params.append(owner)
    if active_only:
        conditions.append("returned IS NULL")
    if due_before is not None:
        conditions.append("due < ?")
        params.append(due_before)

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    sql = """
        SELECT id AS loan_id, asset AS asset_id, owner AS user_id,
               borrowed, due, returned
        FROM loans
    """ + where + " ORDER BY id DESC"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)

    with db.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def check_loan_asset(conn, asset_id):
    asset = conn.execute("SELECT status FROM assets WHERE id=?", (asset_id,)).fetchone()
    if not asset:
        raise DataError(404, "Không tìm thấy tài sản.")
    if asset["status"] != "available":
        raise DataError(409, "Tài sản chưa sẵn sàng để mượn.")
    if conn.execute("SELECT 1 FROM loans WHERE asset=? AND returned IS NULL", (asset_id,)).fetchone():
        raise DataError(409, "Tài sản đang có lượt mượn chưa trả.")


def create_loan(asset_id, owner, borrowed, due, *, connection=None):
    borrowed_date = _iso_date(borrowed, "borrowed")
    due_date = _iso_date(due, "due")

    if borrowed_date > due_date:
        raise DataError(422, "Ngày mượn không được sau ngày đến hạn.")
    if borrowed_date > datetime.now(VIETNAM).date().isoformat():
        raise DataError(422, "Không thể tạo phiếu mượn trước ngày nhận thiết bị.")
    if not isinstance(owner, str) or not owner.strip():
        raise DataError(422, "Thiếu người mượn.")

    try:
        with (db.connection(write=True) if connection is None else nullcontext(connection)) as conn:
            check_loan_asset(conn, asset_id)
            result = conn.execute(
                """
                INSERT INTO loans(asset, owner, borrowed, due, returned)
                VALUES (?, ?, ?, ?, NULL)
                """,
                (asset_id, owner, borrowed_date, due_date),
            )
            loan_id = result.lastrowid
    except sqlite3.IntegrityError as exc:
        if "active_loan" in str(exc) or "loans.asset" in str(exc):
            raise DataError(409, "Tài sản đang được người khác mượn.")
        raise

    return {"loan_id": loan_id}


def check_return_loan(conn, loan_id, owner):
    row = conn.execute("SELECT owner, borrowed, returned FROM loans WHERE id=?", (loan_id,)).fetchone()
    if not row:
        raise DataError(404, "Không tìm thấy lượt mượn.")
    if row["owner"] != owner:
        raise DataError(403, "Bạn không có quyền trả lượt mượn này.")
    if row["returned"] is not None:
        raise DataError(409, "Lượt mượn đã được trả.")
    if row["borrowed"] and row["borrowed"] > datetime.now(VIETNAM).date().isoformat():
        raise DataError(409, "Không thể trả thiết bị trước ngày mượn.")


def return_loan(loan_id, owner, *, connection=None):
    with (db.connection(write=True) if connection is None else nullcontext(connection)) as conn:
        check_return_loan(conn, loan_id, owner)
        returned_at = datetime.now(timezone.utc).isoformat(
            timespec="microseconds"
        )
        conn.execute(
            "UPDATE loans SET returned=? WHERE id=? AND returned IS NULL",
            (returned_at, loan_id),
        )

    return {"loan_id": loan_id, "returned": returned_at}

def create_inventory_session(room_id, created_by=None):
    """Create an inventory session for one room."""
    if not isinstance(room_id, str) or not room_id.strip():
        raise DataError(422, "Mã phòng không hợp lệ.")

    session_id = uuid4().hex

    with db.connection(write=True) as conn:
        if not conn.execute(
            "SELECT 1 FROM rooms WHERE id=?", (room_id,)
        ).fetchone():
            raise DataError(404, "Phòng không tồn tại.")

        if created_by is not None:
            if not conn.execute(
                "SELECT 1 FROM users WHERE user_id=?", (created_by,)
            ).fetchone():
                raise DataError(404, "Người thực hiện không tồn tại.")

        conn.execute(
            """
            INSERT INTO inventory_sessions
                (session_id, room_id, created_by, status, source)
            VALUES (?, ?, ?, 'open', 'manual')
            """,
            (session_id, room_id, created_by),
        )

    return {"session_id": session_id, "room_id": room_id, "status": "open"}


def add_inventory_scan(session_id, asset_id, scanned_room):
    """Record one asset scan in an open inventory session."""
    try:
        with db.connection(write=True) as conn:
            session = conn.execute(
                "SELECT status FROM inventory_sessions WHERE session_id=?",
                (session_id,),
            ).fetchone()

            if not session:
                raise DataError(404, "Phiên kiểm kê không tồn tại.")
            if session["status"] != "open":
                raise DataError(409, "Phiên kiểm kê đã đóng.")

            if not conn.execute(
                "SELECT 1 FROM assets WHERE id=?", (asset_id,)
            ).fetchone():
                raise DataError(404, "Tài sản không tồn tại.")

            if not conn.execute(
                "SELECT 1 FROM rooms WHERE id=?", (scanned_room,)
            ).fetchone():
                raise DataError(404, "Phòng quét không tồn tại.")

            conn.execute(
                """
                INSERT INTO inventory_scans
                    (session_id, asset_id, scanned_room)
                VALUES (?, ?, ?)
                """,
                (session_id, asset_id, scanned_room),
            )
    except sqlite3.IntegrityError as exc:
        if "inventory_scans.session_id" in str(exc):
            raise DataError(409, "Tài sản đã được quét trong phiên này.")
        raise

    return {
        "session_id": session_id,
        "asset_id": asset_id,
        "scanned_room": scanned_room,
    }


def _inventory_summary(conn, session_id):
    session = conn.execute(
        """
        SELECT session_id, room_id, status, summary_json
        FROM inventory_sessions WHERE session_id=?
        """,
        (session_id,),
    ).fetchone()

    if not session:
        raise DataError(404, "Phiên kiểm kê không tồn tại.")

    if session["summary_json"]:
        return json.loads(session["summary_json"])

    # Only open sessions use live loans. Do not reinterpret historical CSV scans.
    unscanned = conn.execute(
        """
        SELECT a.id, EXISTS (
            SELECT 1 FROM loans l WHERE l.asset=a.id AND l.returned IS NULL
              AND l.borrowed <= ? AND ? = 'open'
        ) AS borrowed
        FROM assets a
        WHERE a.room=?
          AND NOT EXISTS (
              SELECT 1 FROM inventory_scans s
              WHERE s.session_id=? AND s.asset_id=a.id
          )
        ORDER BY a.id
        """,
        (datetime.now(VIETNAM).date().isoformat(), session["status"], session["room_id"], session_id),
    ).fetchall()

    wrong_room = conn.execute(
        """
        SELECT s.asset_id, a.room AS expected_room, s.scanned_room
        FROM inventory_scans s
        JOIN assets a ON a.id=s.asset_id
        WHERE s.session_id=? AND a.room=? AND a.room<>s.scanned_room
        ORDER BY s.asset_id
        """,
        (session_id, session["room_id"]),
    ).fetchall()

    # Assets scanned in this room but registered to another room.
    extra_assets = conn.execute(
        """
        SELECT s.asset_id
        FROM inventory_scans s
        JOIN assets a ON a.id=s.asset_id
        WHERE s.session_id=?
          AND s.scanned_room=?
          AND a.room<>?
        ORDER BY s.asset_id
        """,
        (session_id, session["room_id"], session["room_id"]),
    ).fetchall()

    scanned_count = conn.execute(
        "SELECT COUNT(*) FROM inventory_scans WHERE session_id=?",
        (session_id,),
    ).fetchone()[0]

    return {
        "session_id": session["session_id"],
        "room_id": session["room_id"],
        "status": session["status"],
        "scanned_count": scanned_count,
        "extra_asset_ids": [row["asset_id"] for row in extra_assets],
        "missing_asset_ids": [row["id"] for row in unscanned if not row["borrowed"]],
        "borrowed_asset_ids": [row["id"] for row in unscanned if row["borrowed"]],
        "wrong_room": [dict(row) for row in wrong_room],
    }


def get_inventory_summary(session_id):
    """Read missing, extra and wrong-room assets without evaluation labels."""
    with db.connection() as conn:
        conn.execute("BEGIN")
        return _inventory_summary(conn, session_id)


def list_completed_inventory(owner, *, limit=50, offset=0):
    """List completed sessions owned by the caller, with reconciliation counts."""
    sql = """
        WITH recent AS (
            SELECT session_id, room_id, completed_at, summary_json
            FROM inventory_sessions
            WHERE created_by = ? AND status = 'completed'
            ORDER BY completed_at DESC, session_id DESC
            LIMIT ? OFFSET ?
        )
        SELECT r.session_id, r.room_id, r.completed_at,
               COUNT(CASE WHEN a.room = r.room_id AND s.scanned_room = r.room_id THEN 1 END) AS found,
               COUNT(CASE WHEN a.room = r.room_id AND s.scanned_room <> r.room_id THEN 1 END) AS misplaced,
               COUNT(CASE WHEN a.room <> r.room_id AND s.scanned_room = r.room_id THEN 1 END) AS extra,
               COALESCE(json_array_length(r.summary_json, '$.borrowed_asset_ids'), 0) AS borrowed,
               COALESCE(json_array_length(r.summary_json, '$.missing_asset_ids'),
               (SELECT COUNT(*) FROM assets expected
                WHERE expected.room = r.room_id AND NOT EXISTS (
                    SELECT 1 FROM inventory_scans seen
                    WHERE seen.session_id = r.session_id AND seen.asset_id = expected.id
                ))) AS missing
        FROM recent r
        LEFT JOIN inventory_scans s ON s.session_id = r.session_id
        LEFT JOIN assets a ON a.id = s.asset_id
        GROUP BY r.session_id, r.room_id, r.completed_at
        ORDER BY r.completed_at DESC, r.session_id DESC
    """
    with db.connection() as conn:
        rows = conn.execute(sql, (owner, limit, offset)).fetchall()
    return [dict(row) for row in rows]


def complete_inventory_session(session_id):
    """Close an open session and return its reconciliation result."""
    with db.connection(write=True) as conn:
        session = conn.execute(
            "SELECT status FROM inventory_sessions WHERE session_id=?",
            (session_id,),
        ).fetchone()

        if not session:
            raise DataError(404, "Phiên kiểm kê không tồn tại.")
        if session["status"] != "open":
            raise DataError(409, "Phiên kiểm kê đã đóng.")

        completed_at = datetime.now(timezone.utc).isoformat(
            timespec="microseconds"
        )
        result = _inventory_summary(conn, session_id)
        result.update(status="completed", completed_at=completed_at)
        conn.execute(
            """
            UPDATE inventory_sessions
            SET status='completed', completed_at=?, summary_json=?
            WHERE session_id=? AND status='open'
            """,
            (completed_at, json.dumps(result), session_id),
        )
    return result

def create_overdue_reminders(as_of):
    """Create one reminder and one exception for each overdue open loan."""
    as_of_date = _iso_date(as_of, "as_of")
    generated_at = datetime.now(timezone.utc).isoformat(
        timespec="microseconds"
    )

    reminders_created = 0
    exceptions_created = 0

    with db.connection(write=True) as conn:
        overdue_loans = conn.execute(
            """
            SELECT id, asset, owner, due
            FROM loans
            WHERE returned IS NULL AND due < ?
            ORDER BY due, id
            """,
            (as_of_date,),
        ).fetchall()

        for loan in overdue_loans:
            loan_id = loan["id"]

            reminder = conn.execute(
                """
                INSERT OR IGNORE INTO reminders
                    (loan_id, reminder_type, idempotency_key,
                     scheduled_at, status)
                VALUES (?, 'overdue', ?, ?, 'pending')
                """,
                (
                    loan_id,
                    f"overdue-reminder:{loan_id}",
                    generated_at,
                ),
            )
            reminders_created += reminder.rowcount

            exception = conn.execute(
                """
                INSERT OR IGNORE INTO exceptions
                    (loan_id, exception_type, details, idempotency_key)
                VALUES (?, 'overdue', ?, ?)
                """,
                (
                    loan_id,
                    f"asset_id={loan['asset']}; due={loan['due']}",
                    f"overdue-exception:{loan_id}",
                ),
            )
            exceptions_created += exception.rowcount

    return {
        "as_of": as_of_date,
        "overdue_loans": len(overdue_loans),
        "reminders_created": reminders_created,
        "exceptions_created": exceptions_created,
    }


def list_pending_reminders(*, limit=100):
    """List pending reminders only for loans that remain unreturned."""
    if not isinstance(limit, int) or not 1 <= limit <= 200:
        raise DataError(422, "limit phải từ 1 đến 200.")

    with db.connection() as conn:
        rows = conn.execute(
            """
            SELECT r.id AS reminder_id, r.loan_id, r.reminder_type,
                   r.scheduled_at, l.asset AS asset_id,
                   l.owner AS user_id, l.due
            FROM reminders r
            JOIN loans l ON l.id=r.loan_id
            WHERE r.status='pending' AND l.returned IS NULL
            ORDER BY r.scheduled_at, r.id
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


def mark_reminder_sent(reminder_id):
    """Mark a pending reminder as sent only if its loan is still open."""
    sent_at = datetime.now(timezone.utc).isoformat(
        timespec="microseconds"
    )

    with db.connection(write=True) as conn:
        result = conn.execute(
            """
            UPDATE reminders
            SET status='sent', sent_at=?
            WHERE id=?
              AND status='pending'
              AND EXISTS (
                  SELECT 1 FROM loans
                  WHERE loans.id=reminders.loan_id
                    AND loans.returned IS NULL
              )
            """,
            (sent_at, reminder_id),
        )

        if result.rowcount == 0:
            row = conn.execute(
                """
                SELECT r.status, l.returned
                FROM reminders r
                JOIN loans l ON l.id=r.loan_id
                WHERE r.id=?
                """,
                (reminder_id,),
            ).fetchone()

            if not row:
                raise DataError(404, "Không tìm thấy nhắc hạn.")
            if row["returned"] is not None:
                raise DataError(409, "Thiết bị đã được trả.")
            raise DataError(409, "Nhắc hạn không còn ở trạng thái chờ.")

    return {"reminder_id": reminder_id, "status": "sent",
            "sent_at": sent_at}


def list_exceptions(*, status=None, limit=100):
    """List overdue and other business exceptions."""
    if not isinstance(limit, int) or not 1 <= limit <= 200:
        raise DataError(422, "limit phải từ 1 đến 200.")
    if status not in (None, "open", "resolved"):
        raise DataError(422, "Trạng thái ngoại lệ không hợp lệ.")

    if status is None:
        sql = """
            SELECT id, loan_id, exception_type, details,
                   status, created_at, resolved_at
            FROM exceptions
            ORDER BY created_at DESC, id DESC LIMIT ?
        """
        params = (limit,)
    else:
        sql = """
            SELECT id, loan_id, exception_type, details,
                   status, created_at, resolved_at
            FROM exceptions
            WHERE status=?
            ORDER BY created_at DESC, id DESC LIMIT ?
        """
        params = (status, limit)

    with db.connection() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [dict(row) for row in rows]


def resolve_exception(exception_id):
    """Resolve one open exception."""
    resolved_at = datetime.now(timezone.utc).isoformat(
        timespec="microseconds"
    )

    with db.connection(write=True) as conn:
        result = conn.execute(
            """
            UPDATE exceptions
            SET status='resolved', resolved_at=?
            WHERE id=? AND status='open'
            """,
            (resolved_at, exception_id),
        )

        if result.rowcount == 0:
            exists = conn.execute(
                "SELECT 1 FROM exceptions WHERE id=?",
                (exception_id,),
            ).fetchone()

            if not exists:
                raise DataError(404, "Không tìm thấy ngoại lệ.")
            raise DataError(409, "Ngoại lệ đã được xử lý.")

    return {
        "exception_id": exception_id,
        "status": "resolved",
        "resolved_at": resolved_at,
    }
