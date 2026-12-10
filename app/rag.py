"""RAG có cấu trúc trên dữ liệu SQLite của hệ thống."""
import json
import re
import unicodedata
from datetime import datetime, timedelta
from itertools import islice
from collections.abc import Iterator

import httpx

from . import db_ops, llm
from .agent_tools import VIETNAM


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c))))


# Chỉ diễn giải các mẫu rõ nghĩa; không bỏ qua điều kiện phụ để gợi ý phòng.
_CAPACITY = re.compile(
    r"(?:(?:tim|liet ke|can|co bao nhieu|bao nhieu|dem|so luong|tong so) )?"
    r"phong(?: nao)?(?: (?P<room>lab[0-9]+))? "
    r"(?:cho |du cho |chua duoc |co suc chua |suc chua )?"
    r"(?P<qualifier>it nhat |toi thieu |toi da |nhieu nhat |dung )?"
    r"(?P<size>[0-9]+) (?:nguoi|cho)"
)
_SIZE_MENTION = re.compile(r"\b[0-9]+ (?:nguoi|cho)\b")


def _records(question: str) -> Iterator[dict[str, str]]:
    """Lọc theo mã nguyên vẹn, loại thiết bị và trạng thái; mọi điều kiện phải khớp."""
    query = normalize(question)
    capacity = _CAPACITY.fullmatch(query)
    if _SIZE_MENTION.search(query) and not capacity:
        return
    if capacity:
        size = int(capacity["size"])
        qualifier = (capacity["qualifier"] or "").strip()
        minimum = 0 if qualifier in {"toi da", "nhieu nhat"} else size
        maximum = size if qualifier in {"toi da", "nhieu nhat", "dung"} else None
    words = set(query.split())
    assets = {w.upper() for w in words if re.fullmatch(r"ts[0-9]+", w)}
    rooms = {w.upper() for w in words if re.fullmatch(r"lab[0-9]+", w)}
    categories = {
        name for name in ("laptop", "may do", "kinh hien vi", "may chieu")
        if f" {name} " in f" {query} "
    }
    status = {
        key for key, phrases in {"available": ("available", "kha dung", "san sang"),
                                 "maintenance": ("maintenance", "bao tri")}.items()
        if any(f" {phrase} " in f" {query} " for phrase in phrases)
    }
    want_assets = assets or categories or status or "thiet bi" in query or "tai san" in query
    if not (want_assets or rooms or "phong" in words):
        return
    rows = (db_ops.list_assets(limit=None, borrowable=status == {"available"})
            if want_assets else db_ops.list_rooms())
    for row in rows:
        room = row["room_id"]
        if rooms and room not in rooms:
            continue
        if want_assets:
            code = row["asset_id"]
            if (assets and code not in assets or categories and normalize(row["category"] or "") not in categories
                    or status and row["status"] not in status):
                continue
            availability = ("đang được mượn" if row["is_borrowed"] else
                            "có thể mượn" if row["status"] == "available" else "không thể mượn")
            fact = f"{code}: {row['category'] or 'chưa phân loại'}, phòng {room}, tình trạng kỹ thuật {row['status']}; {availability}."
            yield {"source": f"assets#{code}", "text": fact}
        elif not capacity or (row["capacity"] >= minimum and (maximum is None or row["capacity"] <= maximum)):
            yield _room_record(row)


def _room_record(row):
    room = row["room_id"]
    return {"source": f"rooms#{room}", "text": f"{room}: sức chứa {row['capacity']} người."}


def retrieve(question: str, limit: int = 5) -> list[dict[str, str]]:
    return list(islice(_records(question), limit))


# Chỉ đếm khi hiểu toàn bộ bộ lọc, không bỏ qua điều kiện để trả số sai.
_COUNT = re.compile(
    r"(?:(?:co |tat ca co )?bao nhieu|dem|so luong|tong so) "
    r"(?P<subject>phong|thiet bi|tai san|laptop|may chieu|may do|kinh hien vi)"
    r"(?: (?:dang )?(?P<status>bao tri|kha dung|san sang|maintenance|available))?"
    r"(?: (?:o |tai |trong )?(?:phong )?(?P<room>lab[0-9]+))?"
)


_LOAN_COUNT = re.compile(r"(?:co )?bao nhieu (?:thiet bi|tai san) (?:dang (?:duoc )?muon|da cho muon)")
_MY_LOANS = re.compile(r"toi dang muon (?:nhung )?(?:thiet bi|tai san) nao")
_MY_OVERDUE = re.compile(r"toi co (?:thiet bi|tai san) (?:nao )?qua han(?: khong)?")
_FREE_ROOM = re.compile(
    r"phong nao (?:dang |con )?trong"
    r"(?: (?:va chua duoc|cho) (?P<size>[0-9]+) nguoi)?"
    r"(?: tu (?P<start>[0-9]{1,2}(?:h[0-9]{0,2}| [0-9]{2}))"
    r" (?:den|toi) (?P<end>[0-9]{1,2}(?:h[0-9]{0,2}| [0-9]{2})))?"
)


def _loan_answer(query, owner):
    if not owner:
        raise db_ops.DataError(401, "Cần bearer token để tra cứu lượt mượn.")
    if _LOAN_COUNT.fullmatch(query):
        total = len(db_ops.list_loans(active_only=True))
        return {"answer": f"Có {total} thiết bị đang được mượn.", "sources": [],
                "mode": "count", "total": total, "dataset": "loans"}
    overdue = _MY_OVERDUE.fullmatch(query)
    cutoff = datetime.now(VIETNAM).date().isoformat() if overdue else None
    rows = db_ops.list_loans(owner=owner, active_only=True, due_before=cutoff)
    hits = [{"source": f"loans#{row['loan_id']}",
             "text": f"{row['asset_id']}: hạn trả {row['due'] or 'chưa có'}."} for row in rows]
    empty = "Bạn không có thiết bị quá hạn." if overdue else "Bạn không có thiết bị đang mượn."
    return _result(hits, empty)


def _result(hits, empty, prefix=""):
    return {"answer": prefix + ("\n".join(hit["text"] for hit in hits) if hits else empty),
            "sources": hits[:5], "mode": "extractive" if hits else "no_match"}


def _free_rooms(match):
    now = datetime.now(VIETNAM)
    start, end = now, now + timedelta(microseconds=1)
    if match["start"]:
        def stamp(value):
            hour, minute = re.split("[h ]", value)
            return now.replace(hour=int(hour), minute=int(minute or 0), second=0, microsecond=0)

        try:
            start, end = stamp(match["start"]), stamp(match["end"])
        except ValueError as exc:
            raise db_ops.DataError(422, "Giờ tra cứu không hợp lệ.") from exc
        if start >= end:
            raise db_ops.DataError(422, "Giờ kết thúc phải sau giờ bắt đầu.")
    bounds = [db_ops._utc_datetime(value.isoformat(), "giờ") for value in (start, end)]
    busy = {row["room_id"] for row in db_ops.list_busy_intervals(*bounds)}
    minimum = int(match["size"] or 1)
    hits = [_room_record(row) for row in db_ops.list_rooms()
            if row["capacity"] >= minimum and row["room_id"] not in busy]
    period = f"{start:%d/%m/%Y %H:%M}" + (f"–{end:%H:%M}" if match["start"] else "")
    return _result(hits, "Không có phòng trống phù hợp.", f"{period} (giờ Việt Nam)\n")


def answer(question: str, *, owner: str | None = None) -> dict:
    query = normalize(question)
    query = re.sub(r"^(?:toi|minh|em) muon (?:biet|hoi|xem|tra cuu|tim hieu) ", "", query)
    if re.fullmatch(r"(?:thiet bi )?ts\d+ (?:co |con )?(?:the )?muon (?:duoc )?khong", query):
        return _result(retrieve(question), "Không tìm thấy thiết bị này.")
    if any(pattern.fullmatch(query) for pattern in (_LOAN_COUNT, _MY_LOANS, _MY_OVERDUE)):
        return _loan_answer(query, owner)
    free_room = _FREE_ROOM.fullmatch(query)
    if free_room:
        return _free_rooms(free_room)
    if re.search(r"\b(muon|qua han|trong tu|con trong|dang trong)\b", query):
        return {"answer": "Chưa hỗ trợ bộ lọc này.", "sources": [], "mode": "unsupported"}
    match = _COUNT.fullmatch(query)
    capacity = _CAPACITY.fullmatch(query)
    if not capacity and _SIZE_MENTION.search(query):
        return {"answer": "Chưa hỗ trợ bộ lọc này. Ví dụ: Tìm phòng cho ít nhất 40 người.",
                "sources": [], "mode": "unsupported"}
    count_rooms = capacity and query.startswith(("co bao nhieu ", "bao nhieu ", "dem ", "so luong ", "tong so "))
    if count_rooms or (match and not (match["subject"] == "phong" and match["status"])):
        samples = []
        total = 0
        for hit in _records(query):
            total += 1
            if len(samples) < 5:
                samples.append(hit)
        dataset = "rooms" if count_rooms or match["subject"] == "phong" else "assets"
        return {"answer": f"Có {total} bản ghi phù hợp.",
                "sources": samples, "mode": "count", "total": total, "dataset": dataset}
    if re.search(r"\b(bao nhieu|dem|so luong|tong so)\b", query) and "bao nhieu nguoi" not in query:
        return {"answer": "Chưa hỗ trợ cách đếm này. Ví dụ: Có bao nhiêu laptop đang bảo trì tại LAB01?",
                "sources": [], "mode": "unsupported"}
    hits = retrieve(question)
    if not hits:
        return {"answer": "Không tìm thấy bản ghi phù hợp trong danh mục.", "sources": [], "mode": "no_match"}

    # Model chỉ được chọn trong các nguồn đã lấy. Nội dung trả về do server
    # dựng từ bản ghi, không hiển thị số liệu hoặc trích dẫn model tự tạo.
    mode = "extractive"
    try:
        if llm.co_ollama():
            response = llm.chat([
                {"role": "system", "content": "Chọn bản ghi liên quan đến câu hỏi từ danh mục. "
                 'Chỉ trả JSON {"sources":["tên nguồn"]}. Không tạo nguồn mới.'},
                {"role": "user", "content": json.dumps({"question": question, "records": hits}, ensure_ascii=False)},
            ])
            selected = json.loads(response["message"]["content"])["sources"]
            known = {hit["source"] for hit in hits}
            if isinstance(selected, list) and selected and all(isinstance(s, str) and s in known for s in selected):
                hits = [hit for hit in hits if hit["source"] in selected]
                mode = "ollama"
    except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError, RecursionError):
        pass  # Ollama không khả dụng hoặc trả sai hợp đồng: giữ nguyên kết quả tra cứu.
    return {"answer": "\n".join(hit["text"] for hit in hits), "sources": hits, "mode": mode}
