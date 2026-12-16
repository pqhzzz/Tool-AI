"""Công cụ nghiệp vụ chỉ đọc của Agent."""
import re
from datetime import datetime, timedelta, timezone

from . import db_ops

VIETNAM = timezone(timedelta(hours=7))
SLOT = {"start": "string", "end": "string"}
TOOLS = {
    "find_available_rooms": ("Tìm phòng trống theo giờ ISO có múi giờ và sức chứa.", SLOT, {"capacity": "integer"}),
    "check_room_availability": ("Kiểm tra lịch phòng theo giờ ISO có múi giờ.", {**SLOT, "room_id": "string"}, {}),
    "find_available_assets": ("Tìm tài sản có thể mượn, lọc theo phòng hoặc loại.", {}, {"room_id": "string", "category": "string"}),
    "get_my_loans": ("Liệt kê lượt mượn chưa trả của người dùng hiện tại.", {}, {}),
    "get_my_overdue_loans": ("Liệt kê lượt mượn quá hạn của người dùng hiện tại.", {}, {}),
}
SCHEMAS = [
    {"type": "function", "function": {"name": name, "description": description,
     "parameters": {"type": "object", "required": list(required), "additionalProperties": False,
                    "properties": {key: ({"type": kind, "minimum": 1} if kind == "integer" else
                                         {"type": kind, "minLength": 1, "maxLength": 64})
                                   for key, kind in (required | optional).items()}}}}
    for name, (description, required, optional) in TOOLS.items()
]


def read(name, args, owner):
    if not isinstance(name, str) or name not in TOOLS:
        raise db_ops.DataError(422, "Công cụ tra cứu không hợp lệ.")
    _, required, optional = TOOLS[name]
    if not owner or not isinstance(args, dict) or not required.keys() <= args.keys() <= (required | optional).keys():
        raise db_ops.DataError(422, "Tham số tra cứu không hợp lệ.")
    for field, value in args.items():
        kind = (required | optional)[field]
        if not (type(value) is int and value > 0 if kind == "integer"
                else isinstance(value, str) and len(value) <= 64 and value.strip()):
            raise db_ops.DataError(422, f"Tham số {field} không hợp lệ.")
    if name == "find_available_assets":
        rows = db_ops.list_assets(**args, status="available", borrowable=True, limit=20)
        return [{key: row[key] for key in ("asset_id", "room_id", "category")} for row in rows]
    if name in ("get_my_loans", "get_my_overdue_loans"):
        cutoff = datetime.now(VIETNAM).date().isoformat() if name == "get_my_overdue_loans" else None
        return db_ops.list_loans(owner=owner, active_only=True, due_before=cutoff, limit=20)

    try:
        start = db_ops._utc_datetime(args["start"], "start")
        end = db_ops._utc_datetime(args["end"], "end")
    except OverflowError as exc:
        raise db_ops.DataError(422, "Khoảng giờ không hợp lệ.") from exc
    if start >= end:
        raise db_ops.DataError(422, "Giờ kết thúc phải sau giờ bắt đầu.")
    room = args.get("room_id")
    rooms = [row for row in db_ops.list_rooms() if not room or row["room_id"] == room]
    if room and not rooms:
        raise db_ops.DataError(404, "Phòng không tồn tại.")
    busy = {row["room_id"] for row in db_ops.list_busy_intervals(start, end, room_id=room)}
    if room:
        return {**rooms[0], "available": room not in busy}
    return [row for row in rooms if row["capacity"] >= args.get("capacity", 1) and row["room_id"] not in busy][:20]


def asset_room_plan(query, read_tool):
    """Ghép hai tra cứu phụ thuộc nhau thay vì để model đoán sức chứa."""
    ids = set(re.findall(r"\bts\d+\b", query))
    if (len(ids) == 1 and not re.search(r"\blab\d+\b", query)
            and re.search(r"\b(?:suc chua|bao nhieu (?:cho|nguoi)|may cho)\b", query)):
        args = {"asset_id": ids.pop().upper()}
        asset = read_tool("lookup_asset", args)
        results = [("lookup_asset", args, asset)]
        if asset:
            room = {"room_id": asset["room"]}
            results.append(("lookup_room", room, read_tool("lookup_room", room)))
        return results


def describe(name, args, rows):
    if not rows:
        return "Không tìm thấy kết quả phù hợp."
    if name == "search_catalog":
        return "\n".join(f"{row['text']} ({row['source']})" for row in rows)
    if name == "lookup_asset":
        return f"{rows['id']} · phòng {rows['room']} · tình trạng kỹ thuật: {rows['status']}"
    if name == "lookup_room":
        return f"{rows['id']} · {rows['capacity']} chỗ"
    if name == "lookup_my_loan":
        status = "đã trả" if rows["returned"] else "chưa trả"
        return f"Phiếu #{rows['id']} · {rows['asset']} · {status}"
    if name in ("check_room_availability", "find_available_rooms"):
        start, end = (datetime.fromisoformat(args[key].replace("Z", "+00:00")) for key in SLOT)
        period = f"{start:%d/%m/%Y %H:%M %z} – {end:%d/%m/%Y %H:%M %z}"
    if isinstance(rows, dict):
        state = "còn trống" if rows["available"] else "đã có lịch"
        answer = f'{rows["room_id"]} · {rows["capacity"]} chỗ · {state}\n{period}'
    elif name == "find_available_rooms":
        answer = period + "\n" + "\n".join(
            f'{row["room_id"]} · {row["capacity"]} chỗ · Còn trống' for row in rows
        )
        answer += "\nBạn muốn đặt phòng nào? Hãy chọn một mã trong danh sách."
    elif name == "find_available_assets":
        answer = "\n".join(f'{row["asset_id"]} · {row["category"]} · {row["room_id"]}' for row in rows)
    else:
        answer = "\n".join(f'#{row["loan_id"]} · {row["asset_id"]} · Hạn trả {row["due"] or "chưa có"}' for row in rows)
    return answer
