"""Shared SQLite connection and additive schema migration for CK10."""
import csv
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from . import config


@contextmanager
def connection(*, write=False):
    """Open the configured SQLite database with foreign keys enabled."""
    path = Path(config.DB_PATH).resolve()
    mode = "rw" if write else "ro"
    uri = path.as_uri() + f"?mode={mode}"

    with closing(sqlite3.connect(uri, uri=True, timeout=10)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn


def _columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _ensure_column(conn, table, column, declaration):
    if column not in _columns(conn, table):
        conn.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {declaration}"
        )



def _normalize_loan_columns(conn):
    """Rebuild legacy loans table while preserving rows and foreign keys."""
    expected = ["id", "asset", "owner", "borrowed", "due", "returned"]
    actual = [
        row[1] for row in conn.execute("PRAGMA table_info(loans)")
    ]
    if actual == expected:
        return
    if set(actual) != set(expected):
        raise RuntimeError(f"Schema loans kh?ng h?p l?: {actual}")
    if conn.execute("PRAGMA foreign_keys").fetchone()[0]:
        raise RuntimeError("C?n t?t foreign_keys trong transaction migration.")

    conn.execute("DROP INDEX IF EXISTS active_loan")
    conn.execute("""
        CREATE TABLE loans_rebuild (
            id INTEGER PRIMARY KEY,
            asset TEXT REFERENCES assets(id),
            owner TEXT,
            borrowed TEXT,
            due TEXT,
            returned TEXT
        )
    """)
    conn.execute("""
        INSERT INTO loans_rebuild
            (id, asset, owner, borrowed, due, returned)
        SELECT id, asset, owner, borrowed, due, returned
        FROM loans
    """)
    conn.execute("DROP TABLE loans")
    conn.execute("ALTER TABLE loans_rebuild RENAME TO loans")
    conn.execute("""
        CREATE UNIQUE INDEX active_loan
        ON loans(asset) WHERE returned IS NULL
    """)

def _read_csv(filename):
    path = Path(config.DATA) / filename
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _import_extended_snapshot(conn):
    """Import useful CSV fields once; never import evaluation labels."""
    assets = _read_csv("assets.csv")
    bookings = _read_csv("bookings.csv")
    loans = _read_csv("loans.csv")
    scans = _read_csv("inventory_scans.csv")

    user_ids = set()
    for rows, field in (
        (assets, "owner_id"),
        (bookings, "user_id"),
        (loans, "user_id"),
    ):
        user_ids.update(
            (row.get(field) or "").strip()
            for row in rows
            if (row.get(field) or "").strip()
        )

    conn.executemany(
        "INSERT OR IGNORE INTO users(user_id) VALUES(?)",
        ((user_id,) for user_id in sorted(user_ids)),
    )

    for row in assets:
        asset_id = row.get("asset_id")
        if not asset_id:
            continue
        conn.execute(
            """
            UPDATE assets
            SET category=COALESCE(category, ?),
                owner_id=COALESCE(owner_id, ?),
                qr_code=COALESCE(qr_code, ?)
            WHERE id=?
            """,
            (
                row.get("category") or None,
                row.get("owner_id") or None,
                asset_id,
                asset_id,
            ),
        )

    for row in loans:
        loan_id = row.get("loan_id")
        if not loan_id:
            continue
        conn.execute(
            """
            UPDATE loans
            SET borrowed=COALESCE(borrowed, ?),
                due=COALESCE(due, ?)
            WHERE id=?
            """,
            (
                row.get("borrowed") or None,
                row.get("due") or None,
                loan_id,
            ),
        )

    scans_by_room = {}
    for row in scans:
        room_id = (row.get("scanned_room") or "").strip()
        asset_id = (row.get("asset_id") or "").strip()
        if room_id and asset_id:
            scans_by_room.setdefault(room_id, []).append(asset_id)

    for room_id, asset_ids in scans_by_room.items():
        exists = conn.execute(
            "SELECT 1 FROM rooms WHERE id=?", (room_id,)
        ).fetchone()
        if not exists:
            continue

        session_id = f"seed-{room_id}"
        conn.execute(
            """
            INSERT OR IGNORE INTO inventory_sessions
                (session_id, room_id, status, source, completed_at)
            VALUES (?, ?, 'completed', 'csv_snapshot', CURRENT_TIMESTAMP)
            """,
            (session_id, room_id),
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO inventory_scans
                (session_id, asset_id, scanned_room)
            VALUES (?, ?, ?)
            """,
            ((session_id, asset_id, room_id) for asset_id in asset_ids),
        )


def migrate(conn):
    """Apply additive schema migration. Caller owns the write transaction."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Extend Agent's existing tables without renaming its columns.
    _ensure_column(conn, "assets", "category", "TEXT")
    _ensure_column(conn, "assets", "owner_id", "TEXT")
    _ensure_column(conn, "assets", "qr_code", "TEXT")
    _ensure_column(conn, "loans", "borrowed", "TEXT")
    _ensure_column(conn, "loans", "due", "TEXT")

    statements = [
        """CREATE TABLE IF NOT EXISTS loan_requests (
            request_id INTEGER PRIMARY KEY, asset_id TEXT NOT NULL REFERENCES assets(id),
            owner TEXT NOT NULL REFERENCES users(user_id), borrowed TEXT NOT NULL, due TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
            reviewed_by TEXT REFERENCES users(user_id), loan_id INTEGER UNIQUE REFERENCES loans(id)
        )""",
        """CREATE UNIQUE INDEX IF NOT EXISTS pending_request_per_owner
           ON loan_requests(owner,asset_id) WHERE status='pending'""",
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            display_name TEXT,
            role TEXT NOT NULL DEFAULT 'member',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS inventory_sessions (
            session_id TEXT PRIMARY KEY,
            room_id TEXT NOT NULL REFERENCES rooms(id),
            created_by TEXT REFERENCES users(user_id),
            status TEXT NOT NULL
                CHECK(status IN ('open', 'completed', 'cancelled')),
            source TEXT NOT NULL DEFAULT 'manual',
            started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            completed_at TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS inventory_scans (
            session_id TEXT NOT NULL
                REFERENCES inventory_sessions(session_id),
            asset_id TEXT NOT NULL REFERENCES assets(id),
            scanned_room TEXT NOT NULL REFERENCES rooms(id),
            scanned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(session_id, asset_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_id INTEGER NOT NULL REFERENCES loans(id),
            reminder_type TEXT NOT NULL,
            idempotency_key TEXT NOT NULL UNIQUE,
            scheduled_at TEXT NOT NULL,
            sent_at TEXT,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending', 'sent', 'failed')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS exceptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_id INTEGER REFERENCES loans(id),
            exception_type TEXT NOT NULL,
            details TEXT,
            idempotency_key TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'open'
                CHECK(status IN ('open', 'resolved')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id TEXT REFERENCES users(user_id),
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
    ]

    for statement in statements:
        conn.execute(statement)

    # Preserve accounts and their history when upgrading older installations.
    conn.execute("UPDATE users SET role='specialist' WHERE role='admin' AND user_id<>?", ("LAB-ADMIN",))
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_single_admin ON users(role) WHERE role='admin'")

    conn.execute("""CREATE TABLE IF NOT EXISTS account_passwords (
        owner TEXT PRIMARY KEY REFERENCES users(user_id), salt BLOB NOT NULL, hash BLOB NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS login_sessions (
        hash TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(user_id), expires REAL NOT NULL)""")

    indexes_and_triggers = [
        """
        CREATE UNIQUE INDEX IF NOT EXISTS assets_qr_code_uq
        ON assets(qr_code) WHERE qr_code IS NOT NULL
        """,
        """
        CREATE INDEX IF NOT EXISTS bookings_room_time_idx
        ON bookings(room, start, end)
        """,
        """
        CREATE INDEX IF NOT EXISTS loans_due_idx
        ON loans(due) WHERE returned IS NULL
        """,
        """
        CREATE TRIGGER IF NOT EXISTS bookings_no_overlap_insert
        BEFORE INSERT ON bookings
        WHEN EXISTS (
            SELECT 1 FROM bookings
            WHERE room=NEW.room
              AND start < NEW.end
              AND end > NEW.start
        )
        BEGIN
            SELECT RAISE(ABORT, 'booking_overlap');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS bookings_no_overlap_update
        BEFORE UPDATE OF room, start, end ON bookings
        WHEN EXISTS (
            SELECT 1 FROM bookings
            WHERE room=NEW.room
              AND start < NEW.end
              AND end > NEW.start
              AND id <> OLD.id
        )
        BEGIN
            SELECT RAISE(ABORT, 'booking_overlap');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS assets_status_insert
        BEFORE INSERT ON assets
        WHEN NEW.status NOT IN ('available', 'maintenance')
        BEGIN
            SELECT RAISE(ABORT, 'invalid_asset_status');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS assets_status_update
        BEFORE UPDATE OF status ON assets
        WHEN NEW.status NOT IN ('available', 'maintenance')
        BEGIN
            SELECT RAISE(ABORT, 'invalid_asset_status');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS audit_log_no_update
        BEFORE UPDATE ON audit_log
        BEGIN
            SELECT RAISE(ABORT, 'audit_log_is_append_only');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
        BEFORE DELETE ON audit_log
        BEGIN
            SELECT RAISE(ABORT, 'audit_log_is_append_only');
        END
        """,
    ]

    for statement in indexes_and_triggers:
        conn.execute(statement)

    applied = conn.execute(
        "SELECT 1 FROM schema_migrations WHERE version=2"
    ).fetchone()

    if not applied:
        _import_extended_snapshot(conn)
        conn.execute(
            "INSERT INTO schema_migrations(version) VALUES(2)"
        )

    applied_v3 = conn.execute(
        "SELECT 1 FROM schema_migrations WHERE version=3"
    ).fetchone()
    if not applied_v3:
        _normalize_loan_columns(conn)
        conn.execute(
            "INSERT INTO schema_migrations(version) VALUES(3)"
        )
