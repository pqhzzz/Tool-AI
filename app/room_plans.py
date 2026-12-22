"""Xếp phương án theo chỗ dư, sau đó tìm khung gần nhất cùng thời lượng."""
from datetime import datetime, timedelta
from itertools import combinations

from . import db_ops
from .agent_tools import VIETNAM


def _nearest(start, duration, intervals, now):
    # Trong một khoảng trống, vị trí gần giờ gốc nhất nằm ở một trong hai biên.
    opening = start.replace(hour=8, minute=0)
    closing = opening + timedelta(hours=10)
    gaps, cursor = [], max(opening, now.replace(second=0, microsecond=0) + timedelta(minutes=1))
    for left, right in intervals + [(closing, closing)]:
        left = min(left, closing).replace(second=0, microsecond=0)
        if cursor.second or cursor.microsecond:
            cursor = cursor.replace(second=0, microsecond=0) + timedelta(minutes=1)
        if cursor + duration <= left:
            gaps.append(min(max(cursor, start), left - duration))
        cursor = max(cursor, right)
    if gaps:
        return min(gaps, key=lambda t: (abs(t - start), t < start))


def equipped_rooms(categories):
    if not categories:
        return None
    return set.intersection(*({r["room_id"] for r in db_ops.list_assets(
        category=category, status="available", borrowable=True, limit=None)} for category in categories))


def _split(rooms, total, start, end):
    busy = {row["room_id"] for row in db_ops.list_busy_intervals(
        db_ops._utc_datetime(start.isoformat(), "start"), db_ops._utc_datetime(end.isoformat(), "end"))}
    free = sorted((r for r in rooms if r["room_id"] not in busy), key=lambda r: r["capacity"])
    pairs = [(a, b) for a, b in combinations(free, 2) if a["capacity"] + b["capacity"] >= total]
    if not pairs:
        return "Không có cặp phòng trống đủ chỗ cùng giờ. Hãy thử đổi giờ hoặc chia thêm nhóm."
    a, b = min(pairs, key=lambda pair: (sum(r["capacity"] for r in pair), pair[1]["capacity"]))
    size = min(total // 2, a["capacity"])
    return (f"Có thể chia nhóm lúc {start:%H:%M}–{end:%H:%M} ngày {start:%d/%m/%Y}: "
            f"{a['room_id']} ({size}/{a['capacity']} chỗ) và {b['room_id']} ({total-size}/{b['capacity']} chỗ). "
            "Đây là gợi ý, chưa giữ chỗ. Cần đặt từng phòng riêng.")


def rank(slot, minimum, preferred, available, now, equipped):
    start, end = (datetime.fromisoformat(slot[k]) for k in ("start", "end"))
    duration = end - start
    options = []

    def add(row, when):
        options.append({**row, "start": when.strftime("%H:%M"), "end": (when + duration).strftime("%H:%M")})

    for row in sorted(available, key=lambda r: (r["capacity"], r["room_id"]))[:3]:
        add(row, start)
    rooms = db_ops.list_rooms()
    if equipped is not None:
        rooms = [r for r in rooms if r["room_id"] in equipped]
        if not rooms:
            return [], "Chưa có phòng nào đủ các loại thiết bị sẵn sàng. Bạn có muốn tìm phòng không kèm thiết bị?"
    maximum = max((r["capacity"] for r in rooms), default=0)
    if not maximum:
        return [], "Chưa có dữ liệu sức chứa phòng."
    if minimum > maximum:
        reason = f"Phòng lớn nhất có {maximum} chỗ, không đủ cho {minimum} người. "
        return [], reason + _split(rooms, minimum, start, end)
    if (preferred or not options) and start.date() != datetime.max.date():
        day = start.date().isoformat()
        busy = db_ops.list_busy_slots(day, day)
        alternatives = []
        for row in rooms:
            if row["capacity"] < minimum or (options and row["room_id"] != preferred):
                continue
            intervals = [(datetime.fromisoformat(b["start"]).astimezone(VIETNAM),
                          datetime.fromisoformat(b["end"]).astimezone(VIETNAM))
                         for b in busy if b["room_id"] == row["room_id"]]
            when = _nearest(start, duration, intervals, now)
            if when and when != start:
                key = (abs(when - start), when < start, row["room_id"] != preferred, row["capacity"])
                alternatives.append((key, row, when))
        if alternatives:
            _, row, when = min(alternatives, key=lambda entry: entry[0])
            options = options[:2]
            add(row, when)
    if not options:
        return [], "Không có khung phù hợp trong 08:00–18:00 cùng ngày. Bạn muốn đổi ngày nào?"
    lines = [f"Lịch ngày {start:%d/%m/%Y} · giờ Việt Nam. Ưu tiên đúng giờ, sau đó ít chỗ dư nhất."]
    if equipped is not None:
        lines.append("Thiết bị đang sẵn sàng lúc tra cứu. Đặt phòng không giữ thiết bị.")
    for i, p in enumerate(options, 1):
        spare = p["capacity"] - minimum
        fit = f"dư {spare} chỗ" if spare else "vừa đủ chỗ"
        timing = "đúng giờ" if p["start"] == start.strftime("%H:%M") else "đổi giờ, giữ thời lượng"
        lines.append(f"{i}. {p['room_id']} · {p['start']}–{p['end']} · {p['capacity']} chỗ · {timing}"
                     + (f", {fit}" if minimum > 1 else ""))
    return options, "\n".join(lines)
