"""Lượt tra cứu và làm rõ có tham số được phân tích trên máy chủ."""
import json
import re
from datetime import datetime, timedelta
from time import time

from . import agent, agent_store, rag
from .agent_tools import VIETNAM

_ROOM = r"LAB[0-9]+"
_DAY = r"(ngày mai|ngày \d{1,2}/\d{1,2}(?:/\d{4})?)"
_HOUR = r"(\d{1,2}(?:h\d{0,2}|:\d{2}))"
_INTERVAL = rf"từ {_HOUR} (?:đến|tới) {_HOUR}"
_SLOT = _DAY + rf"[,]? {_INTERVAL}"
_ZONE = r"(?:,? (?:múi giờ )?(?:utc)?\+07:00)?"
_BOOKING = agent._REQUEST_PREFIX + rf"đặt (?:phòng )?({_ROOM})"
_UNKNOWN_ROOM = "?"


def _slot(day, start, end):
    today = datetime.now(VIETNAM).date()
    if day == "ngày mai":
        date = today + timedelta(days=1)
    else:
        parts = day.removeprefix("ngày ").split("/")
        date = datetime(int(parts[2]) if len(parts) == 3 else today.year,
                        int(parts[1]), int(parts[0])).date()
    times = []
    for value in (start, end):
        hour, minute = re.split("[h:]", value)
        times.append(datetime(date.year, date.month, date.day, int(hour),
                              int(minute or "0"), tzinfo=VIETNAM))
    if times[0] >= times[1]:
        raise ValueError
    return dict(zip(("start", "end"), (stamp.isoformat() for stamp in times)))


def _context(owner, session):
    with agent_store.connection() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", ("agent_booking_context",)).fetchone():
            row = db.execute(
                "SELECT * FROM agent_booking_context WHERE owner=? AND session=? AND expires>?",
                (owner, session, time()),
            ).fetchone()
            if row:
                state = json.loads(row["state"]) if "state" in row.keys() else {}
                if row["room"] and row["room"] != "?":
                    state["draft"] = {**state.get("draft", {}), "room_id": row["room"]}
                    state["draft"].setdefault("intent", "book")
                return state
    return {}


def _save(owner, session, state):
    with agent_store.connection(write=True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS agent_booking_context (
            owner TEXT NOT NULL, session TEXT NOT NULL, room TEXT NOT NULL,
            expires REAL NOT NULL, state TEXT NOT NULL DEFAULT '{}', PRIMARY KEY(owner, session))""")
        # Tương thích CSDL cũ chỉ lưu phòng.
        if "state" not in {row["name"] for row in db.execute("PRAGMA table_info(agent_booking_context)")}:
            db.execute("ALTER TABLE agent_booking_context ADD COLUMN state TEXT NOT NULL DEFAULT '{}'")
        db.execute("DELETE FROM agent_booking_context WHERE expires<=?", (time(),))
        if state:
            db.execute("INSERT OR REPLACE INTO agent_booking_context(owner,session,room,expires,state) "
                       "VALUES(?,?,?,?,?)", (owner, session, state.get("draft", {}).get("room_id", ""),
                                            time() + 600, json.dumps(state, ensure_ascii=False)))
        else:
            db.execute("DELETE FROM agent_booking_context WHERE owner=? AND session=?", (owner, session))


def _read(name, args, owner):
    rows = agent_store.read_tool(name, args, owner)
    return agent.read_answer([(name, args, rows)])


def _clarify(reason):
    return agent.Proposal("clarify", None, {}, reason, False)


def remember(owner, session, request, summary, state=None):
    """Tối đa bốn cặp hỏi/đáp; không lưu token hay nội dung xác thực."""
    if state is None:
        if agent.invalid_request(request):
            return
        state = _context(owner, session)
    state["history"] = state.get("history", [])[-6:] + [
        {"role": "user", "content": request[:300]},
        {"role": "assistant", "content": summary[:400]},
    ]
    _save(owner, session, state)


def handle(request, owner, session):
    if agent.invalid_request(request):
        return None  # Để agent.propose trả lý do từ chối như trước.
    state = _context(owner, session) if session else {}
    if rag.normalize(request) in ("huy", "huy yeu cau", "bo qua", "thoi", "lam lai", "bat dau lai"):
        if session:
            _save(owner, session, {})
        return agent.Proposal("answered", None, {}, "Đã xóa ngữ cảnh trò chuyện. Lịch đã đặt không thay đổi.", False)

    text = " ".join(request.strip().rstrip(".!?").lower().split())
    history = state.get("history", [])
    result = _route(text, owner, session, state)
    if result is None:
        result = agent.propose(request, owner=owner, history=history)
    if session and result.status not in {"rejected", "unavailable"}:
        # Không lưu phiếu xác nhận. Lịch sử chỉ giúp mô hình hiểu câu tra cứu tiếp theo.
        summary = (f"Chờ xác nhận: {result.action} {result.arguments}"
                   if result.status == "proposed" else result.reason)
        remember(owner, session, request, summary, state)
    return result


def _route(text, owner, session, state):
    query = rag.normalize(text)
    if re.fullmatch(r"(?:con )?phong (?:do|nay|ay) (?:co |chua duoc )?(?:bao nhieu (?:cho|nguoi)|may cho)", query):
        history = state.get("history")
        rooms = set(re.findall(r"\bLAB\d+\b", history[-1]["content"])) if history else set()
        if len(rooms) == 1:
            return _read("lookup_room", {"room_id": rooms.pop()}, owner)
        state["awaiting"] = "capacity"
        return _clarify("Bạn muốn xem sức chứa của phòng nào?")
    pending = state.pop("draft", {})
    awaiting = state.pop("awaiting", None)
    if awaiting == "capacity" and (room := re.fullmatch(r"(?:phong )?(lab\d+)", query)):
        return _read("lookup_room", {"room_id": room[1].upper()}, owner)
    if session and re.fullmatch(agent._REQUEST_PREFIX + r"đặt(?: phòng)?", text):
        state["draft"] = {"intent": "book"}
        return agent.Proposal("clarify", None, {},
            "Bạn muốn đặt phòng nào, ngày nào và từ mấy giờ đến mấy giờ? "
            "Ví dụ: Đặt LAB01 ngày mai từ 8h đến 10h.", False)
    match = re.fullmatch(_BOOKING, text, re.I)
    if session and match:
        state["draft"] = {"intent": "book", "room_id": match[1].upper()}
        return agent.Proposal("clarify", None, {}, "Bạn muốn đặt phòng vào ngày nào và khung giờ nào?", False)

    try:
        # For interactive sessions, explicit booking requests do not depend on
        # the model's JSON. Full matches prevent inferred IDs or extra actions.
        if session:
            match = re.fullmatch(_BOOKING + " " + _SLOT + _ZONE, text, re.I)
            if match:
                room, day, start, end = match.groups()
            else:
                match = re.fullmatch(_BOOKING + " " + _INTERVAL + " " + _DAY + _ZONE, text, re.I)
                if match:
                    room, start, end, day = match.groups()
            if match:
                arguments = {"room_id": room.upper(), **_slot(day, start, end)}
                state["draft"] = {"intent": "book"}
                return agent.Proposal("proposed", "create_booking", arguments,
                    "Vui lòng xác nhận đặt phòng theo khung giờ đã nêu (giờ Việt Nam).")
        if match := re.fullmatch(_SLOT + r" có phòng nào còn trống(?: cho (\d{1,9}) người)?(?: không)?", text):
            return _read("find_available_rooms", {**_slot(*match.groups()[:3]),
                                                 "capacity": int(match[4] or 1)}, owner)
        if match := re.fullmatch(rf"(?:phòng )?({_ROOM}) {_SLOT} (?:có )?còn trống(?: không)?", text, re.I):
            return _read("check_room_availability", {"room_id": match[1].upper(),
                         **_slot(*match.groups()[1:])}, owner)
        if session and (match := re.fullmatch(_SLOT, text)):
            room = pending.get("room_id")
            if room and room != _UNKNOWN_ROOM:
                arguments = {"room_id": room, **_slot(*match.groups())}
                state["draft"] = {"intent": "book"}
                return agent.Proposal("proposed", "create_booking", arguments, "Xác nhận đặt phòng theo khung giờ đã nêu.")
            return agent.Proposal("clarify", None, {}, "Bạn muốn đặt phòng nào? Vui lòng nêu mã phòng.", False)
    except (ValueError, OverflowError):
        return agent.Proposal("clarify", None, {}, "Vui lòng cung cấp ngày và giờ bắt đầu, kết thúc hợp lệ.", False)

    # Khi người dùng chỉ biết loại máy, đưa lựa chọn thật thay vì để
    # mô hình tự chọn mã để mượn. Đây chỉ là một lượt đọc.
    query = rag.normalize(text)
    if session and not re.search(r"\bts\d+\b", query) and re.search(
        r"\bmuon (?:mot (?:chiec |cai )?)?(?:laptop|may chieu|may do|kinh hien vi)\b", query
    ):
        categories = [name for name in ("Laptop", "May chieu", "May do", "Kinh hien vi")
                      if re.search(r"\b" + name.lower() + r"\b", query)]
        rooms = re.findall(r"\blab\d+\b", query)
        if len(categories) == 1 and len(rooms) <= 1:
            args = {"category": categories[0]}
            if rooms:
                args["room_id"] = rooms[0].upper()
            result = _read("find_available_assets", args, owner)
            choices = result.arguments["results"][:5]
            if choices:
                options = "\n".join(f"{row['asset_id']} · {row['room_id']}" for row in choices)
                return agent.Proposal("clarify", None, {}, "Bạn muốn mượn máy nào? "
                    "Hãy gửi yêu cầu mượn kèm mã thiết bị:\n" + options, False)
            return result

    if match := re.fullmatch(r"(?:tìm )?(?:thiết bị|tài sản) (?:nào )?có thể mượn(?: (?:ở|tại) (lab[0-9]+))?", text):
        return _read("find_available_assets", {"room_id": match[1].upper()} if match[1] else {}, owner)
    if re.fullmatch(r"(?:xem )?(?:thiết bị|lượt mượn) (?:đang mượn|chưa trả) của tôi", text):
        return _read("get_my_loans", {}, owner)
    if re.fullmatch(r"(?:xem )?(?:thiết bị|lượt mượn) quá hạn của tôi", text):
        return _read("get_my_overdue_loans", {}, owner)
    return None
