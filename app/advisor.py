"""Tư vấn chỉ đọc. Mô hình nhận diện ý định, máy chủ tính số liệu và kiểm tra quyền."""
import re
from datetime import date, datetime, time, timedelta

from . import agent, auth, db_ops, phan_tich, rag
from .agent_tools import VIETNAM


def _answer(lines, sources):
    return agent.Proposal("answered", None, {"tool": "analysis", "sources": sources}, "\n".join(lines), False)


def _returns(owner, today):
    rows = db_ops.list_loans(owner=owner, active_only=True)
    rows.sort(key=lambda r: (r["due"] or "9999-12-31", r["loan_id"]))
    lines = [f"Bạn còn {len(rows)} phiếu mở. Ưu tiên trả theo hạn gần nhất." if rows
             else "Bạn không có thiết bị cần trả."]
    for row in rows[:3]:
        timing = "chưa có hạn, hãy hỏi chuyên viên"
        if row["due"]:
            days = (date.fromisoformat(row["due"]) - today).days
            timing = f"quá hạn {-days} ngày" if days < 0 else f"còn {days} ngày" if days else "đến hạn hôm nay"
        lines.append(f"#{row['loan_id']} · {row['asset_id']} · {timing}")
    if rows:
        lines.append("Khi bàn giao, quét QR hoặc gửi “Trả phiếu mượn #" + str(rows[0]["loan_id"]) + "”.")
    return _answer(lines, [f"Phiếu của bạn · {today:%d/%m/%Y}"])


def _period(text, query, today):
    dates = re.findall(r"\b\d{1,2}/\d{1,2}/\d{4}\b", text)
    relative = re.findall(r"\b(?:hom nay|hom qua|mai|tuan nay|tuan sau|tuan truoc|thang nay|thang truoc)\b", query)
    if len(dates) + len(relative) > 1:
        raise ValueError
    if dates:
        day = datetime.strptime(dates[0], "%d/%m/%Y").date()
        return day, day
    if "30 ngay qua" in query and not relative:
        return today - timedelta(days=29), today
    if "/" in text or re.search(r"\b\d+\b", query):
        raise ValueError
    when = relative[0] if relative else ""
    if when.startswith("tuan"):
        first = today - timedelta(days=today.weekday()) + timedelta(weeks={"tuan sau": 1, "tuan truoc": -1}.get(when, 0))
        return first, first + timedelta(days=6)
    if when.startswith("thang"):
        first = today.replace(day=1)
        if when == "thang truoc":
            last = first - timedelta(days=1)
            return last.replace(day=1), last
        return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    day = today + timedelta(days={"hom qua": -1, "mai": 1}.get(when, 0))
    return day, day


def _rooms(first, last):
    minutes = {r["room_id"]: 0 for r in db_ops.list_rooms()}
    days = (last - first).days + 1
    for row in db_ops.list_busy_slots(first.isoformat(), last.isoformat()):
        start, end = (datetime.fromisoformat(row[k]).astimezone(VIETNAM) for k in ("start", "end"))
        for i in range(max(0, (start.date() - first).days), min(days, (end.date() - first).days + 1)):
            opening = datetime.combine(first + timedelta(days=i), time(8), VIETNAM)
            overlap = min(end, opening + timedelta(hours=10)) - max(start, opening)
            minutes[row["room_id"]] += max(0, overlap.total_seconds()) / 60
    period = f"{first:%d/%m/%Y}" + (f" – {last:%d/%m/%Y}" if first != last else "")
    lines = [f"Lịch đặt {period} · 08:00–18:00 (giờ Việt Nam)"]
    if not any(minutes.values()):
        lines.append("Chưa có lịch trong giờ mở cửa. Chưa đủ dữ liệu để so sánh nhu cầu.")
    else:
        high, low = max(minutes.values()), min(minutes.values())
        for label, value in [("Nhiều nhất", high), ("Ít nhất", low)]:
            codes = ", ".join(k for k, v in minutes.items() if v == value)
            percent = round(value * 100 / (600 * days), 1)
            lines.append(f"{label}: {codes} · {value:g} phút/phòng ({percent:g}%).")
            if high == low:
                break
        lines.append(f"Ưu tiên kiểm tra {codes} cho lịch mới nếu đủ chỗ; cần kiểm tra lại khung giờ cụ thể."
                     if high > low else "Lượng đặt các phòng bằng nhau. Hãy chọn theo sức chứa.")
    return _answer(lines, ["Lịch phòng · phút đã đặt, không phải thời gian có mặt"])


def _equipment(day, destination):
    report = phan_tich.usage_report(day, destination)
    lines = [f"{report['first']:%d/%m/%Y} – {day:%d/%m/%Y}: {report['total_loans']} lượt mượn, "
             f"{report['borrowed_count']}/{report['asset_count']} thiết bị có lượt mượn."]
    if report["top"]:
        peak = report["top"][0]
        lines.append(f"Trong nhóm cao nhất: {peak['code']} · {peak['name']} · {peak['loans']} lượt mượn.")
    if destination:
        lines.append(f"Phòng nhận đề xuất: {destination}.")
    if report["total_loans"] == 1:
        lines.append("Mới có một lượt mượn. Nên theo dõi thêm trước khi chuyển thiết bị.")
        return _answer(lines, ["Báo cáo sử dụng · 30 ngày"])
    for row in report["transfers"][:3]:
        lines.append(f"Cân nhắc chuyển {row['code']} ({row['category']}) từ {row['room']} đến {row['target']}: "
                     f"nhu cầu cùng loại {row['local_rate']} → {row['target_rate']} lượt/máy.")
    lines.append("Các phương án độc lập. Kiểm tra nhu cầu thực tế trước khi chuyển." if report["transfers"]
                 else "Chưa có căn cứ để điều chuyển. Nên giữ nguyên phân bổ hiện tại.")
    return _answer(lines, ["Báo cáo sử dụng · 30 ngày · chỉ đề xuất máy đang sẵn sàng"])


def analyze(text, owner):
    q = rag.normalize(text)
    today = datetime.now(VIETNAM).date()
    if re.search(r"\b(?:nen tra|uu tien tra|tra (?:thiet bi|may|phieu|mon) .*truoc|sap (?:den|toi) han|phan tich phieu muon cua toi)\b", q):
        return _returns(owner, today)
    if re.search(r"\b(?:it nhat|nhieu nhat) \d+ (?:nguoi|cho)\b", q):
        return None
    if not re.search(r"\b(?:phan tich|thong ke|dieu chuyen|nen chuyen|su dung nhieu|su dung it|hieu suat|tom tat|"
                     r"ban nhat|nhieu nhat|it nhat|phan bo lai|toi uu|bao cao|tu van|de xuat phuong an)\b", q):
        return None
    if re.search(r"\b(?:tim|goi y|tu van|de xuat) phong\b|\bdat phong .*?(?:nguoi|cho|sinh vien|\d+h)\b", q):
        return None
    if re.search(r"\b(?:thiet bi|tai san|dieu chuyen|phan bo lai|nen chuyen)\b", q):
        intent = "equipment"
    elif re.search(r"\b(?:phong|lich|lab)\b", q):
        intent = "rooms"
    else:
        intent = agent.classify_intent(text, {
            "rooms": "phòng, chỗ học, nơi kín chỗ, thời lượng sử dụng, phân tích lịch, room occupancy",
            "equipment": "điều chuyển, phân bổ thiết bị, máy móc, tài sản, reallocate devices",
            "returns": "nên hoàn trả món nào trước, hạn trả, prioritize my loans"})
        if intent == "returns":
            return _returns(owner, today)
        if not intent:
            return agent.Proposal("clarify", None, {}, "Bạn muốn so sánh lịch phòng, phân bổ thiết bị hay ưu tiên trả phiếu của mình?", False)
    auth.current_staff(owner)
    try:
        first, last = _period(text, q, today)
        ids = re.findall(r"\b(?:lab|ts)\d+\b", q)
        if intent == "rooms" and not ids:
            return _rooms(first, last)
        target = re.search(r"\b(?:sang|den|toi|cho) (?:phong )?(lab\d+)\b", q)
        if intent != "equipment" or (first != last and "30 ngay qua" not in q) or ids != ([target[1]] if target else []):
            raise ValueError
        destination = target[1].upper() if target else None
        if destination and destination not in {r["room_id"] for r in db_ops.list_rooms()}:
            raise ValueError
        return _equipment(last, destination)
    except (ValueError, OverflowError):
        return agent.Proposal("clarify", None, {}, "Hãy chọn một ngày (dd/mm/yyyy) hoặc kiểm tra lại mã phòng nhận thiết bị. "
                              "Lịch phòng hỗ trợ cả tuần hoặc tháng; thiết bị dùng 30 ngày đến ngày chọn.", False)
