"""Loan requests stay separate from active loans until an independent admin approves."""
from contextlib import nullcontext

from . import db, db_ops
from .audit_ops import append_audit_log_conn


def submit(asset_id, owner, borrowed, due, *, connection=None):
    borrowed = db_ops._iso_date(borrowed, "borrowed")
    due = db_ops._iso_date(due, "due")
    if borrowed > due:
        raise db_ops.DataError(422, "Ngày mượn không được sau hạn trả.")
    with (db.connection(write=True) if connection is None else nullcontext(connection)) as conn:
        db_ops.check_loan_asset(conn, asset_id)
        if conn.execute("SELECT 1 FROM loan_requests WHERE owner=? AND asset_id=? AND status='pending'",
                        (owner, asset_id)).fetchone():
            raise db_ops.DataError(409, "Bạn đã gửi yêu cầu cho thiết bị này.")
        request_id = conn.execute("INSERT INTO loan_requests(asset_id,owner,borrowed,due) VALUES(?,?,?,?)",
                                  (asset_id, owner, borrowed, due)).lastrowid
        append_audit_log_conn(conn, "loan.requested", "loan_request", str(request_id), actor_id=owner)
    return {"request_id": request_id, "status": "pending"}


def review(request_id, admin, decision):
    with db.connection(write=True) as conn:
        row = conn.execute("SELECT * FROM loan_requests WHERE request_id=?", (request_id,)).fetchone()
        if row is None:
            raise db_ops.DataError(404, "Không tìm thấy yêu cầu.")
        if row["owner"] == admin:
            raise db_ops.DataError(403, "Cần quản trị viên khác xử lý yêu cầu của bạn.")
        if row["status"] != "pending":
            raise db_ops.DataError(409, "Yêu cầu đã được xử lý.")
        loan_id = None
        if decision == "approved":
            loan = db_ops.create_loan(row["asset_id"], row["owner"], row["borrowed"], row["due"], connection=conn)
            loan_id = loan["loan_id"]
        conn.execute("UPDATE loan_requests SET status=?, reviewed_by=?, loan_id=? WHERE request_id=?",
                     (decision, admin, loan_id, request_id))
        append_audit_log_conn(conn, "loan." + decision, "loan_request", str(request_id), actor_id=admin)
    return {"request_id": request_id, "status": decision, "loan_id": loan_id}
