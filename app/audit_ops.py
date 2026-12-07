"""Append-only audit log operations for CK10."""
import json

from . import db
from .db_ops import DataError


def append_audit_log_conn(
    conn,
    action,
    entity_type,
    entity_id,
    *,
    actor_id=None,
    details=None,
):
    """Append an audit event using the caller's existing connection.

    The caller owns the transaction. This allows audit events to commit
    or roll back together with the business operation.
    """
    for field, value in (
        ("action", action),
        ("entity_type", entity_type),
        ("entity_id", entity_id),
    ):
        if not isinstance(value, str) or not value.strip():
            raise DataError(422, f"{field} không được để trống.")

    if actor_id is not None and (
        not isinstance(actor_id, str) or not actor_id.strip()
    ):
        raise DataError(422, "actor_id không hợp lệ.")

    if details is None:
        details = {}
    if not isinstance(details, dict):
        raise DataError(422, "details phải là một object.")

    try:
        details_json = json.dumps(
            details,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise DataError(422, "details không thể chuyển thành JSON.") from exc

    if actor_id is not None:
        exists = conn.execute(
            "SELECT 1 FROM users WHERE user_id=?",
            (actor_id,),
        ).fetchone()
        if not exists:
            raise DataError(404, "Người thực hiện không tồn tại.")

    result = conn.execute(
        """
        INSERT INTO audit_log
            (actor_id, action, entity_type, entity_id, details_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (actor_id, action, entity_type, entity_id, details_json),
    )

    return {"audit_id": result.lastrowid}


def append_audit_log(
    action,
    entity_type,
    entity_id,
    *,
    actor_id=None,
    details=None,
):
    """Append one audit event using its own transaction."""
    with db.connection(write=True) as conn:
        return append_audit_log_conn(
            conn,
            action,
            entity_type,
            entity_id,
            actor_id=actor_id,
            details=details,
        )


def list_audit_log(
    *,
    actor_id=None,
    entity_type=None,
    entity_id=None,
    limit=100,
):
    """Read audit events with optional filters."""
    if (
        not isinstance(limit, int)
        or isinstance(limit, bool)
        or not 1 <= limit <= 200
    ):
        raise DataError(422, "limit phải từ 1 đến 200.")

    conditions = []
    params = []

    for column, value in (
        ("actor_id", actor_id),
        ("entity_type", entity_type),
        ("entity_id", entity_id),
    ):
        if value is not None:
            if not isinstance(value, str) or not value.strip():
                raise DataError(422, f"{column} không hợp lệ.")
            conditions.append(f"{column}=?")
            params.append(value)

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    params.append(limit)

    with db.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, actor_id, action, entity_type, entity_id,
                   details_json, created_at
            FROM audit_log
            """ + where + """
            ORDER BY id DESC LIMIT ?
            """,
            params,
        ).fetchall()

    result = []
    for row in rows:
        item = dict(row)
        item["details"] = json.loads(item.pop("details_json"))
        result.append(item)

    return result