"""SQLite cho demo agent. Khởi tạo tường minh: python -m app.agent_store."""
import csv
import hashlib
import json
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone

from . import agent_tools, config, rag, db as database, db_ops
from .audit_ops import append_audit_log_conn

class StoreError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


class Expired(StoreError):
    """Phiếu đã quá thời hạn xác nhận."""


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def utc(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("Thiếu múi giờ")
    return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")


@contextmanager
def connection(*, write=False):
    try:
        with database.connection(write=write) as db:
            yield db
    except sqlite3.OperationalError as exc:
        raise StoreError(503, "DB agent chưa sẵn sàng.") from exc


def initialize():
    """Initialize the Agent schema and apply shared database migrations."""
    def rows(name):
        with (config.DATA / name).open(encoding="utf-8-sig", newline="") as handle:
            yield from csv.DictReader(handle)

    with closing(sqlite3.connect(config.DB_PATH)) as db:
        # SQLite cannot rebuild a referenced table while FK enforcement is on.
        # Check all foreign keys before committing, then enable enforcement.
        db.execute("PRAGMA foreign_keys=OFF")
        with db:
            db.execute("BEGIN IMMEDIATE")
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE name=?",
                ("agent_schema_v1",),
            ).fetchone()

            if exists:
                database.migrate(db)
            else:
                for ddl in (
                    "CREATE TABLE rooms(id TEXT PRIMARY KEY,capacity INTEGER NOT NULL)",
                    "CREATE TABLE assets(id TEXT PRIMARY KEY,room TEXT REFERENCES rooms(id),status TEXT NOT NULL)",
                    "CREATE TABLE bookings(id INTEGER PRIMARY KEY,room TEXT REFERENCES rooms(id),start TEXT,end TEXT,owner TEXT,CHECK(start<end))",
                    "CREATE TABLE loans(id INTEGER PRIMARY KEY,asset TEXT REFERENCES assets(id),owner TEXT,borrowed TEXT,due TEXT,returned TEXT)",
                    "CREATE UNIQUE INDEX active_loan ON loans(asset) WHERE returned IS NULL",
                    "CREATE TABLE confirmations(hash TEXT PRIMARY KEY,owner TEXT NOT NULL,payload TEXT NOT NULL,expires REAL NOT NULL)",
                    "CREATE TABLE agent_credentials(hash TEXT PRIMARY KEY,owner TEXT NOT NULL)",
                    "CREATE TABLE agent_schema_v1(version INTEGER)",
                ):
                    db.execute(ddl)

                db.executemany(
                    "INSERT INTO rooms VALUES(?,?)",
                    ((r["room_id"], r["capacity"]) for r in rows("rooms.csv")),
                )
                db.executemany(
                    "INSERT INTO assets VALUES(?,?,?)",
                    ((r["asset_id"], r["room_id"], r["status"]) for r in rows("assets.csv")),
                )
                db.executemany(
                    "INSERT INTO bookings VALUES(?,?,?,?,?)",
                    (
                        (r["booking_id"], r["room_id"], utc(r["start"]),
                         utc(r["end"]), r["user_id"])
                        for r in rows("bookings.csv")
                    ),
                )
                db.executemany(
                    "INSERT INTO loans(id,asset,owner,returned) VALUES(?,?,?,?)",
                    (
                        (r["loan_id"], r["asset_id"], r["user_id"],
                         r["returned"] or None)
                        for r in rows("loans.csv")
                    ),
                )
                database.migrate(db)

            violations = db.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise sqlite3.IntegrityError(
                    f"Ph?t hi?n l?i kh?a ngo?i: {violations[:5]}"
                )

        db.execute("PRAGMA foreign_keys=ON")

def provision(owner):
    token = secrets.token_urlsafe(32)
    with connection(write=True) as db:
        db.execute(
            "INSERT OR IGNORE INTO users(user_id) VALUES(?)",
            (owner,),
        )
        db.execute(
            "INSERT INTO agent_credentials VALUES(?,?)",
            (digest(token), owner),
        )
    return token


def authenticate(token):
    with connection() as db:
        row = db.execute("SELECT owner FROM agent_credentials WHERE hash=?", (digest(token),)).fetchone()
    if not row:
        raise StoreError(401, "Thông tin xác thực không hợp lệ.")
    return row["owner"]


def inspect_action(db, action, args, owner):
    """Công cụ đọc cố định; không nhận SQL hoặc danh tính do mô hình cung cấp."""
    if action == "create_booking":
        room = args["room_id"]
        if not db.execute("SELECT 1 FROM rooms WHERE id=?", (room,)).fetchone():
            raise StoreError(404, "Phòng không tồn tại.")
        busy = db.execute("SELECT 1 FROM bookings WHERE room=? AND start<? AND end>? LIMIT 1",
                          (room, utc(args["end"]), utc(args["start"]))).fetchone()
        if busy:
            raise StoreError(409, "Phòng đã có lịch trong khoảng này.")
    elif action == "create_loan":
        asset = args["asset_id"]
        row = db.execute("SELECT status FROM assets WHERE id=?", (asset,)).fetchone()
        if not row:
            raise StoreError(404, "Tài sản không tồn tại.")
        if row["status"] != "available" or db.execute(
            "SELECT 1 FROM loans WHERE asset=? AND returned IS NULL", (asset,)
        ).fetchone():
            raise StoreError(409, "Tài sản chưa sẵn sàng để mượn.")
    elif action == "return_loan":
        row = db.execute("SELECT owner,returned FROM loans WHERE id=?", (args["loan_id"],)).fetchone()
        if not row or row["owner"] != owner:
            raise StoreError(403, "Không có quyền trả lượt mượn này.")
        if row["returned"] is not None:
            raise StoreError(409, "Lượt mượn đã trả.")
    else:
        raise StoreError(422, "Hành động không được hỗ trợ.")


_LOOKUPS = {
    "lookup_room": ("room_id", "SELECT id,capacity FROM rooms WHERE id=?"),
    "lookup_asset": ("asset_id", "SELECT id,room,status FROM assets WHERE id=?"),
    "lookup_my_loan": ("loan_id", "SELECT id,asset,returned FROM loans WHERE id=? AND owner=?"),
}
READ_TOOLS = [
    {"type": "function", "function": {"name": name, "description": "Read one CK10 record by ID.",
     "parameters": {"type": "object", "properties": {field: {"type": "string"}},
                    "required": [field], "additionalProperties": False}}}
    for name, (field, _) in _LOOKUPS.items()
] + [{
    "type": "function",
    "function": {
        "name": "search_catalog",
        "description": "Tra cứu tối đa 5 bản ghi danh mục mô phỏng theo mã, phòng, loại hoặc trạng thái; không kiểm tra lượt mượn.",
        "parameters": {
            "type": "object", "properties": {"question": {"type": "string", "maxLength": 1000}},
            "required": ["question"], "additionalProperties": False,
        },
    },
}] + agent_tools.SCHEMAS


def read_tool(name, arguments, owner):
    if isinstance(name, str) and name in agent_tools.TOOLS:
        try:
            return agent_tools.read(name, arguments, owner)
        except sqlite3.OperationalError as exc:
            raise StoreError(503, "DB agent chưa sẵn sàng.") from exc
        except db_ops.DataError as exc:
            raise StoreError(exc.status, str(exc)) from exc
    if name == "search_catalog":
        if not isinstance(arguments, dict) or set(arguments) != {"question"}:
            raise StoreError(422, "Cần một câu hỏi tra cứu.")
        question = arguments["question"]
        if not isinstance(question, str) or not question.strip() or len(question) > 1000:
            raise StoreError(422, "Câu hỏi tra cứu không hợp lệ.")
        try:
            return rag.retrieve(question)
        except (OSError, UnicodeError, KeyError) as exc:
            raise StoreError(503, "Không đọc được danh mục mô phỏng.") from exc
    if not isinstance(name, str) or name not in _LOOKUPS:
        raise StoreError(422, "Chỉ cho phép công cụ đọc danh mục và lượt mượn của mình.")
    field, sql = _LOOKUPS[name]
    if not isinstance(arguments, dict) or set(arguments) != {field} or not isinstance(arguments[field], str):
        raise StoreError(422, "Tham số công cụ không hợp lệ.")
    params = (arguments[field], owner) if name == "lookup_my_loan" else (arguments[field],)
    with connection() as db:
        row = db.execute(sql, params).fetchone()
    return dict(row) if row else None


def issue(owner, proposal, ttl=300, clock=time.time):
    token = secrets.token_urlsafe(32)
    key = digest(token)
    with connection(write=True) as db:
        inspect_action(db, proposal.action, proposal.arguments, owner)
        now = clock()

        db.execute(
            "DELETE FROM confirmations WHERE expires<=?",
            (now,),
        )
        db.execute(
            "INSERT INTO confirmations VALUES(?,?,?,?)",
            (
                key,
                owner,
                json.dumps(proposal.as_dict()),
                now + ttl,
            ),
        )

        append_audit_log_conn(
            db,
            action="agent.proposed",
            entity_type="agent_proposal",
            entity_id=key,
            actor_id=owner,
            details={
                "agent_action": proposal.action,
                "arguments": proposal.arguments,
            },
        )

    return token

def confirm(owner, token, *, execute=True, clock=time.time):
    with connection(write=True) as db:
        key = digest(token)
        row = db.execute(
            "SELECT * FROM confirmations WHERE hash=?", (key,)
        ).fetchone()

        if not row:
            raise StoreError(409, "Token không tồn tại hoặc đã dùng.")
        if row["owner"] != owner:
            raise StoreError(403, "Token không thuộc người dùng này.")
        if row["expires"] <= clock():
            raise Expired(409, "Token hết hạn.")

        proposal = json.loads(row["payload"])
        action, args = proposal["action"], proposal["arguments"]

        inspect_action(db, action, args, owner)

        db.execute("DELETE FROM confirmations WHERE hash=?", (key,))

        if not execute:
            return proposal

        if action == "create_booking":
            result = db.execute(
                "INSERT INTO bookings(room,start,end,owner) VALUES(?,?,?,?)",
                (args["room_id"], utc(args["start"]), utc(args["end"]), owner),
            )
            entity_type = "booking"
            entity_id = result.lastrowid

        elif action == "create_loan":
            result = db.execute(
                "INSERT INTO loans(asset,owner) VALUES(?,?)",
                (args["asset_id"], owner),
            )
            entity_type = "loan"
            entity_id = result.lastrowid

        else:
            db.execute(
                "UPDATE loans SET returned=? WHERE id=?",
                (datetime.now(timezone.utc).isoformat(), args["loan_id"]),
            )
            entity_type = "loan"
            entity_id = int(args["loan_id"])

        append_audit_log_conn(
            db,
            action="agent.confirmed",
            entity_type=entity_type,
            entity_id=str(entity_id),
            actor_id=owner,
            details={
                "agent_action": action,
                "arguments": args,
            },
        )

        return {"action": action, "id": entity_id}
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", help="Cấp bearer token mới cho mã người dùng demo")
    args = parser.parse_args()
    initialize()
    if args.user:
        print(provision(args.user))
