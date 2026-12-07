"""RAG trích xuất trên danh mục mô phỏng; không đọc giao dịch hay nhãn đánh giá."""
import csv
import json
import re
import unicodedata
from itertools import islice
from collections.abc import Iterator

import httpx

from . import config, llm


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c))))


# Chỉ diễn giải các mẫu rõ nghĩa; không bỏ qua điều kiện phụ để gợi ý phòng.
_CAPACITY = re.compile(
    r"(?:(?:tim|liet ke|can|co bao nhieu|bao nhieu|dem|so luong|tong so) )?"
    r"phong(?: (?P<room>lab[0-9]+))? "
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
    filename = "assets.csv" if want_assets else "rooms.csv"
    with (config.DATA / filename).open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            room = row["room_id"]
            if rooms and room not in rooms:
                continue
            if want_assets:
                code = row["asset_id"]
                if (assets and code not in assets or categories and normalize(row["category"]) not in categories
                        or status and row["status"] not in status):
                    continue
                fact = f"{code}: {row['category']}, phòng {room}, trạng thái {row['status']}."
            else:
                if capacity:
                    seats = int(row["capacity"])
                    if seats < minimum or (maximum is not None and seats > maximum):
                        continue
                code = room
                fact = f"{room}: sức chứa {row['capacity']} người."
            yield {"source": f"{filename}#{code}", "text": fact}


def retrieve(question: str, limit: int = 5) -> list[dict[str, str]]:
    return list(islice(_records(question), limit))


# Chỉ đếm khi hiểu toàn bộ bộ lọc, không bỏ qua điều kiện để trả số sai.
_COUNT = re.compile(
    r"(?:(?:co |tat ca co )?bao nhieu|dem|so luong|tong so) "
    r"(?P<subject>phong|thiet bi|tai san|laptop|may chieu|may do|kinh hien vi)"
    r"(?: (?:dang )?(?P<status>bao tri|kha dung|san sang|maintenance|available))?"
    r"(?: (?:o |tai |trong )?(?:phong )?(?P<room>lab[0-9]+))?"
)


def answer(question: str) -> dict:
    query = normalize(question)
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
        dataset = "rooms.csv" if count_rooms or match["subject"] == "phong" else "assets.csv"
        return {"answer": f"Có {total} bản ghi phù hợp trong {dataset}.",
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
