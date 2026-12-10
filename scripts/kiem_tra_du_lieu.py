"""Kiểm tra dữ liệu mô phỏng trước khi dùng làm bằng chứng đánh giá.

Đối chiếu CSV và SQLite, kiểm tra thao tác AI trên DB tạm và chấm tập độc lập.
"""
import argparse
import csv
import json
import os
import sqlite3
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import agent, agent_store, config, db, db_ops
from scripts import sinh_du_lieu_mau

AS_OF = date(2026, 12, 6)



DATA_FILES = {
    "rooms": ("rooms.csv", {"room_id", "capacity"}),
    "assets": ("assets.csv", {"asset_id", "category", "room_id", "status", "owner_id"}),
    "bookings": ("bookings.csv", {"booking_id", "room_id", "start", "end", "user_id"}),
    "loans": ("loans.csv", {"loan_id", "asset_id", "user_id", "borrowed", "due", "returned", "planted_overdue"}),
    "inventory_scans": ("inventory_scans.csv", {"asset_id", "scanned_room", "planted_error"}),
    "inventory_truth": ("inventory_truth.csv", {"asset_id", "discrepancy"}),
}


def load_data(data_dir: Path) -> tuple[dict[str, list[dict[str, str]]], list[str]]:
    tables: dict[str, list[dict[str, str]]] = {}
    errors: list[str] = []
    for table, (filename, required) in DATA_FILES.items():
        path = data_dir / filename
        if not path.is_file():
            errors.append(f"{filename}: không tồn tại")
            continue
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = set(reader.fieldnames or [])
            if len(headers) != len(reader.fieldnames or []):
                errors.append(f"{filename}: tên cột trùng")
            missing = required - headers
            if missing:
                errors.append(f"{filename}: thiếu cột {sorted(missing)}")
            tables[table] = list(reader)
            if not tables[table]:
                errors.append(f"{filename}: không có bản ghi")
            for row_number, row in enumerate(tables[table], start=2):
                if None in row or None in row.values():
                    errors.append(f"{filename}:{row_number}: số ô không khớp số cột")
                for field in required:
                    if table == "loans" and field == "returned":
                        continue
                    if not (row.get(field) or "").strip():
                        errors.append(f"{filename}:{row_number}: ô bắt buộc {field} đang trống")
    return tables, errors


def duplicate_ids(rows: list[dict[str, str]], key: str) -> set[str]:
    counts = Counter(row.get(key) for row in rows)
    return {value for value, count in counts.items() if value and count > 1}


def parse_datetime(value: str, label: str, errors: list[str]) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.utcoffset() is None:
            raise ValueError
        return parsed
    except ValueError:
        errors.append(f"{label}: thời gian không hợp lệ {value!r}")
        return None


def check_tables(tables: dict[str, list[dict[str, str]]]) -> list[str]:
    errors: list[str] = []
    for table, key in (
        ("rooms", "room_id"),
        ("assets", "asset_id"),
        ("bookings", "booking_id"),
        ("loans", "loan_id"),
        ("inventory_scans", "asset_id"),
        ("inventory_truth", "asset_id"),
    ):
        duplicates = duplicate_ids(tables.get(table, []), key)
        if duplicates:
            errors.append(f"{table}: khóa trùng {sorted(duplicates)}")

    room_ids = {row.get("room_id", "") for row in tables.get("rooms", [])}
    asset_ids = {row.get("asset_id", "") for row in tables.get("assets", [])}
    for row_number, row in enumerate(tables.get("rooms", []), start=2):
        try:
            capacity = int(row["capacity"])
        except ValueError:
            capacity = 0
        if capacity <= 0:
            errors.append(f"rooms:{row_number}: capacity phải là số nguyên dương")
    for table, field, allowed in (
        ("assets", "room_id", room_ids),
        ("bookings", "room_id", room_ids),
        ("loans", "asset_id", asset_ids),
        ("inventory_scans", "asset_id", asset_ids),
        ("inventory_scans", "scanned_room", room_ids),
        ("inventory_truth", "asset_id", asset_ids),
    ):
        for row_number, row in enumerate(tables.get(table, []), start=2):
            if row.get(field) not in allowed:
                errors.append(f"{table}:{row_number}: {field} không tồn tại {row.get(field)!r}")

    for row_number, row in enumerate(tables.get("assets", []), start=2):
        if row.get("status") not in {"available", "maintenance"}:
            errors.append(f"assets:{row_number}: status không hợp lệ {row.get('status')!r}")

    bookings_by_room: dict[str, list[tuple[datetime, datetime, int]]] = {}
    for row_number, row in enumerate(tables.get("bookings", []), start=2):
        start = parse_datetime(row.get("start", ""), f"bookings:{row_number}: start", errors)
        end = parse_datetime(row.get("end", ""), f"bookings:{row_number}: end", errors)
        if start and end:
            if start >= end:
                errors.append(f"bookings:{row_number}: start phải trước end")
            bookings_by_room.setdefault(row.get("room_id", ""), []).append((start, end, row_number))
    for room_id, bookings in bookings_by_room.items():
        bookings.sort()
        for previous, current in zip(bookings, bookings[1:]):
            if current[0] < previous[1]:
                errors.append(f"bookings:{current[2]}: chồng lịch với dòng {previous[2]} tại {room_id}")

    for row_number, row in enumerate(tables.get("loans", []), start=2):
        try:
            borrowed = date.fromisoformat(row.get("borrowed", ""))
            due = date.fromisoformat(row.get("due", ""))
            returned = date.fromisoformat(row["returned"]) if row.get("returned") else None
        except ValueError:
            errors.append(f"loans:{row_number}: ngày không hợp lệ")
            continue
        if borrowed > due or (returned and returned < borrowed):
            errors.append(f"loans:{row_number}: thứ tự borrowed/due/returned không hợp lệ")
        overdue = returned is None and due < AS_OF
        if row.get("planted_overdue") != str(int(overdue)):
            errors.append(f"loans:{row_number}: nhãn quá hạn không khớp tại 06/12/2026")

    assets = {row["asset_id"]: row for row in tables.get("assets", [])}
    expected = {asset_id for asset_id, row in assets.items() if row.get("room_id") == "LAB01"}
    scans = tables.get("inventory_scans", [])
    for row_number, row in enumerate(scans, start=2):
        if row["scanned_room"] != "LAB01":
            errors.append(f"inventory_scans:{row_number}: phiên kiểm kê dành cho LAB01")
    scanned = {row.get("asset_id") for row in scans}
    missing = expected - scanned
    wrong_room = {
        row.get("asset_id")
        for row in scans
        if row.get("asset_id") in assets and assets[row["asset_id"]].get("room_id") != row.get("scanned_room")
    }
    observed = {(asset_id, "missing") for asset_id in missing} | {
        (asset_id, "wrong_room") for asset_id in wrong_room
    }
    truth = {(row.get("asset_id"), row.get("discrepancy")) for row in tables.get("inventory_truth", [])}
    for row_number, row in enumerate(scans, start=2):
        label = "wrong_room" if row["asset_id"] in wrong_room else "none"
        if row["planted_error"] != label:
            errors.append(f"inventory_scans:{row_number}: nhãn lỗi không khớp vị trí")
    if observed != truth:
        errors.append(f"inventory: kết quả chênh lệch {sorted(observed)} khác truth {sorted(truth)}")
    return errors


QUERIES = {
    "rooms": "SELECT id, capacity FROM rooms",
    "assets": "SELECT id, category, room, status, owner_id FROM assets",
    "bookings": "SELECT id, room, start, end, owner FROM bookings",
    "loans": "SELECT id, asset, owner, borrowed, due, returned FROM loans",
    "inventory_scans": "SELECT asset_id, scanned_room, session_id FROM inventory_scans",
}


def utc(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc).isoformat(timespec="microseconds")


def snapshot():
    with db.connection() as conn:
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite có khóa ngoại không hợp lệ.")
        schema = " ".join(row[0] for row in conn.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL"))
        if any(label in schema.casefold() for label in ("inventory_truth", "planted_error", "planted_overdue")):
            raise ValueError("SQLite chứa cột hoặc bảng dành cho đánh giá.")
        return {name: set(map(tuple, conn.execute(query))) for name, query in QUERIES.items()}


def compare_snapshot(tables):
    expected = {
        "rooms": {(r["room_id"], int(r["capacity"])) for r in tables["rooms"]},
        "assets": {(r["asset_id"], r["category"], r["room_id"], r["status"], r["owner_id"])
                   for r in tables["assets"]},
        "bookings": {(int(r["booking_id"]), r["room_id"], utc(r["start"]), utc(r["end"]), r["user_id"])
                     for r in tables["bookings"]},
        "loans": {(int(r["loan_id"]), r["asset_id"], r["user_id"], r["borrowed"], r["due"], r["returned"] or None)
                  for r in tables["loans"]},
        "inventory_scans": {(r["asset_id"], r["scanned_room"], f'seed-{r["scanned_room"]}')
                            for r in tables["inventory_scans"]},
    }
    actual = snapshot()
    for name, rows in expected.items():
        if actual[name] != rows:
            raise ValueError(f"{name}: SQLite thiếu {len(rows - actual[name])}, thừa hoặc lệch {len(actual[name] - rows)} dòng.")
    return expected


def confirm_action(expected, prompt, action, arguments):
    owner = "DATA-QA"
    message = {"message": {"content": json.dumps({"action": action, "arguments": arguments, "reason": "QA"})}}
    with patch("app.llm.co_ollama", return_value=True), patch("app.llm.chat", return_value=message):
        proposal = agent.propose(prompt, owner=owner)
    token = agent.ConfirmationGate().issue(owner, proposal)
    if snapshot() != expected:
        raise ValueError(f"{action}: dữ liệu nghiệp vụ đổi trước xác nhận.")
    result = agent_store.confirm(owner, token)
    try:
        agent_store.confirm(owner, token)
    except agent_store.StoreError as exc:
        if exc.status != 409:
            raise
    else:
        raise ValueError(f"{action}: xác nhận lại cùng token đã thành công.")
    return result["id"]


def check_agent_writes(expected):
    agent_store.provision("DATA-QA")
    start, end = "2040-01-01T08:00:00+07:00", "2040-01-01T10:00:00+07:00"
    booking = confirm_action(expected, "Đặt LAB01 từ 08:00 đến 10:00 ngày 01/01/2040, múi giờ +07:00.",
                             "create_booking", {"room_id": "LAB01", "start": start, "end": end})
    expected["bookings"].add((booking, "LAB01", utc(start), utc(end), "DATA-QA"))
    asset = db_ops.list_assets(status="available", borrowable=True, limit=1)[0]["asset_id"]
    borrowed = datetime(2040, 1, 1, 9, tzinfo=agent_store.agent_tools.VIETNAM)
    with patch("app.agent_store.datetime", wraps=datetime) as clock:
        clock.now.return_value = borrowed
        loan = confirm_action(expected, f"Cho tôi mượn thiết bị {asset}.", "create_loan", {"asset_id": asset})
    due = borrowed.date() + timedelta(days=7)
    active = (loan, asset, "DATA-QA", borrowed.date().isoformat(), due.isoformat(), None)
    expected["loans"].add(active)
    confirm_action(expected, f"Tôi muốn trả lượt mượn mã {loan}.", "return_loan", {"loan_id": str(loan)})
    expected["loans"].remove(active)
    actual = snapshot()
    returned, = actual["loans"] - expected["loans"]
    if returned[:-1] != active[:-1] or not returned[-1] or datetime.fromisoformat(returned[-1]).utcoffset() is None:
        raise ValueError("Trả thiết bị: dòng được cập nhật hoặc dấu thời gian sai.")
    expected["loans"].add(returned)
    if actual != expected:
        raise ValueError("Đặt, mượn hoặc trả làm đổi bản ghi ngoài dự kiến.")


def evaluate(tables):
    summary = db_ops.get_inventory_summary("seed-LAB01")
    predicted = {(code, "missing") for code in summary["missing_asset_ids"]}
    predicted.update((row["asset_id"], "wrong_room") for row in summary["wrong_room"])
    predicted.update((code, "wrong_room") for code in summary["extra_asset_ids"])
    truth = {(r["asset_id"], r["discrepancy"]) for r in tables["inventory_truth"]}
    overdue = {r["loan_id"] for r in db_ops.list_loans(active_only=True, due_before=AS_OF.isoformat())}
    overdue_truth = {int(r["loan_id"]) for r in tables["loans"] if r["planted_overdue"] == "1"}
    for label, actual, expected in (("kiểm kê", predicted, truth), ("quá hạn", overdue, overdue_truth)):
        print(f"Tập độc lập, {label}: đúng {len(actual & expected)}/{len(expected)}, "
              f"dương tính giả {len(actual - expected)}.")
        if actual != expected:
            raise ValueError(f"Kết quả {label} khác tập nhãn độc lập.")


def validate(data_dir):
    tables, errors = load_data(data_dir)
    errors = errors or check_tables(tables)
    if errors:
        raise ValueError("\n".join(errors))
    return tables


def run(data_dir, evaluation_seed):
    baseline = validate(data_dir)
    with TemporaryDirectory(prefix="ck10-data-") as tmp:
        root = Path(tmp)
        sinh_du_lieu_mau.main(root / "held-out", evaluation_seed)
        held_out = validate(root / "held-out")
        if held_out["assets"] == baseline["assets"]:
            raise ValueError("Tập độc lập trùng danh mục baseline. Chọn seed đánh giá khác.")
        for name, tables in (("baseline", baseline), ("held-out", held_out)):
            runtime = root / f"{name}-runtime"
            sinh_du_lieu_mau.write_runtime_snapshot(runtime, tables)
            with patch.object(config, "DATA", runtime), patch.object(config, "DB_PATH", str(root / f"{name}.db")):
                agent_store.initialize()
                expected = compare_snapshot(tables)
                print(f"{name}: {sum(map(len, tables.values()))} dòng CSV, "
                      f"{sum(map(len, expected.values()))} dòng nghiệp vụ khớp SQLite.")
                if name == "baseline":
                    check_agent_writes(expected)
                    print("Đặt, mượn, trả: 3/3 thao tác giữ đúng dữ liệu và chặn xác nhận lặp.")
                else:
                    evaluate(tables)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default=os.getenv("DATA_DIR", Path(__file__).resolve().parents[1] / "data"), type=Path)
    parser.add_argument("--evaluation-seed", type=int, default=2027)
    args = parser.parse_args()
    try:
        run(args.data_dir, args.evaluation_seed)
    except (OSError, ValueError, sqlite3.Error, agent_store.StoreError, db_ops.DataError) as exc:
        print(f"FAIL: {exc}")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
