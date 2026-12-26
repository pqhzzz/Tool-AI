"""Tách thông tin đặt phòng tiếng Việt; không dùng giờ do mô hình suy đoán."""
import re
import unicodedata
from datetime import date, datetime, time, timedelta

from .agent_tools import VIETNAM

_WEEKDAYS = ("hai", "ba", "tu", "nam", "sau", "bay")
_DAY = re.compile(
    r"\b(?:(?:ngay )?(\d{1,2}/\d{1,2}(?:/\d{4})?)|hom nay|(?:ngay )?mai|"
    r"(?:ngay )?kia|mot ngay nua|ngay mot|(?:sau )?(\d{1,3}) ngay nua|"
    r"(thu (?:[2-7]|hai|ba|tu|nam|sau|bay)|chu nhat)( tuan sau| tuan nay| nay| toi)?)\b"
)
_CLOCK = r"\d{1,2}(?:\s*(?:h|gio)\s*(?:ruoi|\d{1,2}(?: phut)?)?|:\d{2})?"
_RANGE = re.compile(rf"\b(?:tu |luc )?({_CLOCK})\s*(?:-|den|toi)\s*({_CLOCK})\b")
_SINGLE = re.compile(rf"\b(?:(tu|luc|bat dau|den|ket thuc|toi) )?({_CLOCK})\b")
_PERIOD = re.compile(r"\b(?:buoi )?(sang|chieu|buoitoi|trua)\b")
_SIZE = re.compile(
    r"(?<![/:])\b(?:(?:va|cho) )?(?:(?:si so )?(?:lop|nhom|doan)(?: cua)?(?: (?:toi|minh|em))? )?"
    r"(?:(?:co|gom|la) )?(?:(?:khoang|tam|toi thieu|it nhat) )?"
    r"(?:tu )?(\d{1,4})(?:\s*(?:-|den)\s*(\d{1,4}))?\s*"
    r"(?:nguoi|sinh vien|sv|hoc sinh|hoc vien|ban|cho(?! (?:lop|nhom|doan|khoang|tam|\d+ (?:nguoi|sinh vien|sv))))\b"
    r"(?: (?:va|cong|them|\+) (\d{1,3}) (?:giang vien|giao vien|tro giang)\b)?"
)


def take_size(text):
    """Tách sĩ số khỏi câu trước khi đọc giờ; chọn cận trên để cả lớp đủ chỗ."""
    sizes = list(_SIZE.finditer(text))
    if not sizes:
        return text, None
    size = sizes[0]
    minimum, maximum = int(size[1]), int(size[2] or size[1])
    rest = " ".join((text[:size.start()] + " " + text[size.end():]).split())
    if len(sizes) != 1 or not 0 < minimum <= maximum or re.search(r"\d+ (?:giang vien|giao vien|tro giang)\b", rest):
        raise ValueError("size")
    return rest, maximum + int(size[3] or 0)


_BOOK = re.compile(r"\b(?:dat|book|dang ky|giu cho|giu|muon) (?:(?:giup|cho) (?:toi|minh|em) )?"
                   r"(?:mot |1 )?(?:phong\b|(?=lab\d+\b))")
_SEARCH = re.compile(r"\b(?:con trong|trong khong|ranh|co lich|"
                     r"(?:phong(?: nao)?|lab\d+) (?:co |dang )?trong(?! \d+ (?:tieng|gio|phut))|"
                     r"con phong nao|can (?:mot |1 )?phong|(?:dat|book) .+ duoc khong|"
                     r"(?:tim|goi y|de xuat|tu van) (?:giup \w+ )?phong|kiem tra lich|xem lich|co the dat|dat duoc khong)\b")
# Không bỏ qua điều kiện chưa hiểu khi lập đề xuất.
_FILLER = re.compile(r"\b(?:toi|minh|em|to|ban|anh|chi|vui long|lam on|cho|giup|ho|muon|can|xin|"
                     r"phong|lab|thi nghiem|thuc hanh|vao|luc|tu|ngay|nhe|nha|a|voi|o|tai|"
                     r"chon|lay|ma|la|doi sang|doi thanh|chuyen sang|khung gio|buoi|duoc khong)\b")


def _day(match, today):
    value, count, weekday, week = match.groups()
    if value:
        d, m, *year = map(int, value.split("/"))
        return date(year[0] if year else today.year, m, d)
    if weekday:
        key = weekday.split()[-1]
        index = 6 if key == "nhat" else int(key) - 2 if key.isdigit() else _WEEKDAYS.index(key)
        delta = index - today.weekday()
        if week == " tuan sau":
            delta += 7
        elif week not in (" tuan nay", " nay"):
            delta = delta % 7 or 7
    elif count:
        delta = int(count)
    else:
        delta = {"hom nay": 0, "mai": 1, "ngay mai": 1, "mot ngay nua": 1}.get(match[0], 2)
    return today + timedelta(days=delta)


def _clock(value, period):
    numbers = re.findall(r"\d+", value)
    hour = int(numbers[0])
    minute = 30 if "ruoi" in value else int(numbers[1]) if len(numbers) > 1 else 0
    if period in ("chieu", "buoitoi", "trua") and 1 <= hour < 12:
        hour += 12
    if period == "sang" and hour > 12:
        raise ValueError
    return time(hour, minute).isoformat(timespec="minutes")


def normalize(request):
    text = unicodedata.normalize("NFC", request.casefold())
    text = re.sub(r"\btối\b(?! thiểu| đa)", "buoitoi", text).replace("đ", "d")
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    text = " ".join(re.sub(r"[,!?;.]", " ", text.replace("–", "-").replace("—", "-")).split())
    # Lỗi đảo chữ và dấu Telex còn sót; không sửa gần đúng mã phòng hay con số.
    text = re.sub(r"\b(?:phognf?|phongf|phongg|phongff)\b", "phong", text)
    return re.sub(r"\blab *(\d+)\b", lambda m: "lab" + m[1].zfill(2), text)


def parse(request, pending, today):
    """Trả về bản nháp mới hoặc None để chuyển sang nghiệp vụ khác."""
    text = normalize(request)
    # ISO và múi giờ tường minh dùng bộ đối chiếu riêng trong agent.
    if re.search(r"\b(?:utc|gmt|mui gio)\b|\+\d\d:\d\d\b|\d{2}t\d{2}:", text):
        return None
    booking = _BOOK.search(text)
    search = _SEARCH.search(text) and re.search(r"\b(?:phong|lab\d+)\b", text)
    group = _SIZE.search(text) and re.search(r"\b(?:phong|lab\d+|lop|nhom|doan)\b", text)
    if group and re.search(r"\b(?:phong nao|du cho|co du|vua khong|chua duoc|phu hop|thi sao|khong$)\b", text):
        search = True
        text = text.replace("chua duoc", "du cho")
    if not (booking or search or pending or group or _DAY.search(text) or _RANGE.search(text)):
        return None
    if re.search(r"\b(?:huy|dung|chua|neu|hoac|khong (?:muon|can|dat|book)|ts\d+)\b", text):
        return None
    reference = re.search(r"\bphong (?:do|nay|ay)\b", text)
    if reference:
        if "room_id" not in pending:
            raise ValueError
        text = text.replace(reference[0], "phong")
    keep_slot = group and pending and not re.search(r"\b(?:tim|goi y|can) (?:mot )?phong\b", text)
    if not reference and ((search and not keep_slot) or (booking and not re.search(r"\blab\d+\b", text))):
        pending = {}
    if search:
        intent = "search"
    elif booking or (pending.get("offered") and re.search(r"\blab\d+\b", text)):
        intent = "book"
    else:
        intent = pending.get("intent", "search" if group else "unspecified")
    parts = {}
    if booking:
        text = _BOOK.sub(" ", text, count=1)
    if search and re.search(r"\b(?:may tinh|dieu hoa|man hinh|loa|micro|tivi|bang tu)\b", text):
        raise ValueError("equipment")
    if search or booking or (pending and not re.search(r"\bmuon (?:mot )?(?:may|laptop|kinh)", text)):
        equipment = re.findall(r"\b(?:may chieu|laptop|may do|kinh hien vi)\b", text)
        if equipment:
            if re.search(r"\b(?:khong (?:co|can|kem)|hoac|\d+ (?:may|laptop|kinh))\b", text):
                raise ValueError("equipment")
            parts["equipment"] = list(dict.fromkeys(item.capitalize() for item in equipment))
            for item in equipment:
                text = re.sub(rf"\b(?:(?:co|va|kem|can) )?{item}\b", " ", text)
    rooms = re.findall(r"\blab\d+\b", text)
    if rooms:
        if len(rooms) != 1:
            raise ValueError
        parts["room_id"] = rooms[0].upper()
        text = text.replace(rooms[0], " ")
    # Tách ngày trước sức chứa để không hiểu “01/04/2032 cho 45 người” là 2032 chỗ.
    text = re.sub(r"\b(\d{1,2}) thang (\d{1,2})(?: nam (\d{4}))?\b",
                  lambda m: f"{m[1]}/{m[2]}" + (f"/{m[3]}" if m[3] else ""), text)
    days = list(_DAY.finditer(text))
    if days:
        if len(days) != 1:
            raise ValueError
        parts["date"] = _day(days[0], today).isoformat()
        text = _DAY.sub(" ", text)
    text, size = take_size(text)
    if size:
        parts["capacity"] = size
    text = text.replace("doi sang ", "").replace("chuyen sang ", "")
    periods = _PERIOD.findall(text)
    if len(set(periods)) > 1:
        raise ValueError
    period = periods[0] if periods else pending.get("period")
    text = " ".join(_PERIOD.sub(" ", text).split())
    if duration := re.search(r"\btrong (\d{1,3}) (tieng|gio|phut)\b", text):
        parts["duration"] = int(duration[1]) * (1 if duration[2] == "phut" else 60)
        text = text.replace(duration[0], " ")
    if interval := _RANGE.search(text):
        parts["start"], parts["end"] = (_clock(v, period) for v in interval.groups())
        text = text.replace(interval[0], " ", 1)
    elif single := _SINGLE.search(text):
        if not single[1] and single[2].strip().isdigit():
            return None
        is_end = single[1] in ("den", "toi", "ket thuc") or (
            not single[1] and "start" in pending and "end" not in pending)
        parts["end" if is_end else "start"] = _clock(single[2], period)
        text = text.replace(single[0], " ", 1)
    if periods:
        parts["period"] = period
    if re.search(r"\d|[:/+-]", text) or ("duration" in parts and "end" in parts):
        raise ValueError
    if not search and _FILLER.sub("", text).strip():
        if not (booking or "room_id" in parts or ("date" in parts and "start" in parts)):
            return None
        intent = "interpret"
    if not (parts or booking or search):
        return None
    draft = pending.copy()
    draft.pop("offered", None)
    draft.update(parts, intent=intent)
    if "duration" in draft and "start" in draft:
        end = datetime.combine(today, time.fromisoformat(draft["start"])) + timedelta(minutes=draft.pop("duration"))
        if end.date() != today:
            raise ValueError
        draft["end"] = end.strftime("%H:%M")
    if "start" in draft and "end" in draft and draft["start"] >= draft["end"]:
        raise ValueError
    return draft


def interval(draft):
    day = date.fromisoformat(draft["date"])
    return {key: datetime.combine(day, time.fromisoformat(draft[key]), VIETNAM).isoformat()
            for key in ("start", "end")}
