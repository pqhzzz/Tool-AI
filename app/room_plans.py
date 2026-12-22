"""Xếp phương án theo chỗ dư, sau đó tìm khung gần nhất cùng thời lượng."""
import re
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


def compare(query, draft, plans):
    """Giải thích đúng thứ tự đã hiển thị; không xếp lại hoặc tạo phiếu ở lượt này."""
    why = re.match(r"(?:vi sao|tai sao|giai thich|ly do)", query)
    if not (why or query.startswith("so sanh") or query.startswith("phuong an nao")):
        return
    if "phuong an" not in query and "lua chon" not in query:
        return
    if not plans:
        return "clarify", "Mình chưa có danh sách để so sánh. Hãy gửi số người, ngày và giờ cần phòng."
    numbers = [int(n) for n in re.findall(r"\b[0-9]{1,4}\b", query)]
    if any(n < 1 or n > len(plans) for n in numbers):
        return "clarify", f"Bạn chọn số từ 1 đến {len(plans)} trong danh sách nhé."
    limit = 2 if "hai" in query else len(plans)
    indices = list(dict.fromkeys(numbers)) or ([1] if why else list(range(1, min(len(plans), limit) + 1)))
    size = draft.get("capacity")
    lines = [f"Theo lịch đã tra ngày {datetime.fromisoformat(draft['date']):%d/%m/%Y}, "
             f"giờ yêu cầu là {draft['start']}–{draft['end']}" + (f" cho {size} người." if size else ".")]
    for n in indices:
        p = plans[n - 1]
        shift = datetime.strptime(p["start"], "%H:%M") - datetime.strptime(draft["start"], "%H:%M")
        delta = int(shift.total_seconds() / 60)
        timing = "giữ nguyên giờ" if not delta else f"{'muộn' if delta > 0 else 'sớm'} hơn {abs(delta)} phút"
        space = f", dư {p['capacity'] - size} chỗ" if size else ""
        if size == p["capacity"]:
            space = ", vừa đủ chỗ"
        lines.append(f"{n}. {p['room_id']} ({p['capacity']} chỗ): {timing}{space}.")
    best = plans[min(indices) - 1]
    if len(indices) > 1 or min(indices) == 1:
        lines.append(f"Ưu tiên {best['room_id']} vì khớp giờ và hạn chế chỗ dư." if best["start"] == draft["start"]
                     else f"{best['room_id']} cho phép giữ thời lượng với mức đổi giờ nhỏ nhất đã tìm được.")
    else:
        lines.append(f"Đây là phương án dự phòng. Nếu giữ yêu cầu ban đầu, ưu tiên {plans[0]['room_id']}.")
    if len(indices) > 1:
        larger = max((plans[i - 1] for i in indices), key=lambda p: p["capacity"])
        if larger["capacity"] > best["capacity"]:
            lines.append(f"Nếu nhóm có thể tăng, {larger['room_id']} có thêm "
                         f"{larger['capacity'] - best['capacity']} chỗ so với {best['room_id']}.")
    return "answered", "\n".join(lines)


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
