"""Kiểm tra dữ liệu mô phỏng trước khi dùng làm bằng chứng đánh giá.

Chỉ đọc CSV, không sửa dữ liệu. Mã thoát khác 0 khi phát hiện lỗi.
"""
import argparse
import csv
import os
from collections import Counter
from datetime import date, datetime
from pathlib import Path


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
        overdue = returned is None and due < date(2026, 12, 6)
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default=os.getenv("DATA_DIR", Path(__file__).resolve().parents[1] / "data"), type=Path)
    args = parser.parse_args()
    tables, errors = load_data(args.data_dir)
    if not errors:
        errors.extend(check_tables(tables))
    if errors:
        print("FAIL")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(f"OK: {sum(len(rows) for rows in tables.values())} bản ghi, 6 bảng, không phát hiện lỗi")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
