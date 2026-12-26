"""Lượt tra cứu và làm rõ có tham số được phân tích trên máy chủ."""
import json
import re
from dataclasses import replace
from datetime import datetime
from time import time

from . import advisor, agent, agent_store, booking_dialog, db_ops, rag, room_plans
from .agent_tools import VIETNAM, asset_room_plan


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


def _fit(room, size, *, alternatives=False):
    seats = {r["room_id"]: r["capacity"] for r in db_ops.list_rooms()}
    if room in seats:
        extra = seats[room] - size
        fit = "vừa đủ" if not extra else f"dư {extra} chỗ" if extra > 0 else f"thiếu {-extra} chỗ"
        summary = f"{room} có {seats[room]} chỗ, {fit} cho {size} người. "
    else:
        summary = f"Không tìm thấy phòng {room}. " if room else f"Nhóm cần {size} chỗ. "
    if alternatives and seats.get(room, 0) < size:
        eligible = [code for code in sorted(seats, key=seats.get) if seats[code] >= size]
        summary += ("Đủ sức chứa: " + ", ".join(eligible[:3]) + ". " if eligible
                    else "Không phòng nào đủ chỗ cho cả nhóm. ")
    return summary


def _booking(draft, owner, session, state):
    room = draft.get("room_id")
    missing = [label for key, label in (("date", "ngày"), ("start", "giờ bắt đầu"), ("end", "giờ kết thúc"))
               if key not in draft and not (key == "end" and "duration" in draft)]
    # Lệnh một lượt không có phiên: không thể ghép thêm ngày giờ từ lượt sau.
    if not session and room and missing and draft["intent"] == "book":
        return agent.Proposal("rejected", None, {}, f"Hãy gửi lại {room} cùng ngày và khung giờ muốn đặt.", False)
    state["draft"] = draft
    if missing:
        if size := draft.get("capacity"):
            summary = _fit(room, size, alternatives=True)
            return _clarify(summary + f"Để kiểm tra lịch trống, bạn cho mình {', '.join(missing)} nhé.")
        target = f" cho {room}" if room else ""
        if missing == ["ngày"] and "end" in draft:
            return _clarify(f"Mình đã ghi nhận khung giờ {draft['start']}–{draft['end']}{target}. "
                            "Bạn cần phòng vào ngày nào?")
        hint = "" if room else " Bạn có thể nêu mã phòng (ví dụ LAB01) hoặc để mình tìm phòng trống."
        return _clarify(f"Bạn cho biết {', '.join(missing)}{target} nhé (giờ Việt Nam)."
                        f" Ví dụ: ngày mai từ 8h đến 10h.{hint}")
    slot = booking_dialog.interval(draft)
    if draft["intent"] == "unspecified":
        return _clarify("Bạn muốn kiểm tra lịch hay đặt phòng? Ví dụ: “Đặt LAB01”.")
    now = datetime.now(VIETNAM)
    past = datetime.fromisoformat(slot["start"]) <= now
    if past and (draft["intent"] == "book" or draft.get("equipment")):
        draft.pop("date")
        return _clarify("Giờ bắt đầu đã qua. Bạn muốn chuyển sang ngày nào?")
    minimum = draft.get("capacity", 1)
    problem = ""
    searching = draft["intent"] == "search"
    equipped = room_plans.equipped_rooms(draft.get("equipment"))
    if room:
        args = {"room_id": room, **slot}
        check = _read("check_room_availability", args, owner)
        info = check.arguments["results"]
        if info["capacity"] < minimum:
            problem = f"{room} chỉ có {info['capacity']} chỗ, thiếu {minimum - info['capacity']} chỗ."
        elif equipped is not None and room not in equipped:
            problem = f"{room} chưa có đủ thiết bị sẵn sàng."
        elif not info["available"]:
            problem = f"{room} đã có lịch."
        elif searching:
            return check
        else:
            # Chỉ dùng lại để tra phòng thay thế, không nối vào lệnh đặt mới.
            state["last_offer"] = state.pop("draft")
            return agent.Proposal("proposed", "create_booking", args, "Xác nhận đặt phòng theo giờ Việt Nam.")
        draft.pop("room_id")
    result = _read("find_available_rooms", {**slot, "capacity": minimum}, owner)
    available = result.arguments["results"]
    if equipped is not None:
        available = [r for r in available if r["room_id"] in equipped]
    response = check if room and searching else result
    if past:
        return response
    options, explanation = room_plans.rank(slot, minimum, room, available, now, equipped)
    if options and session:
        draft["offered"] = True
        state["plans"] = options
        explanation += "\nChọn số phương án hoặc gửi mã phòng cho giờ ban đầu."
    details = {**response.arguments, "options": options, "sources": ["Lịch đặt phòng", "Sức chứa phòng"]}
    if equipped is not None:
        details["sources"].append("Thiết bị sẵn sàng: " + ", ".join(draft["equipment"]))
        if response is result:
            details["results"] = available
    return agent.Proposal("answered" if searching else "clarify", None, details,
                          f"{problem}\n{explanation}".strip(), False)


def remember(owner, session, request, summary, state=None):
    """Tối đa bốn cặp hỏi/đáp; không lưu token hay nội dung xác thực."""
    if state is None:
        if agent.invalid_request(request):
            return
        state = _context(owner, session)
        state.pop("last_offer", None)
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
    query = rag.normalize(text)
    plans, draft = state.get("plans", []), state.get("draft", {})
    if comparison := room_plans.compare(query, draft, plans):
        status, explanation = comparison
        details = {"tool": "find_available_rooms", "options": plans,
                   "sources": ["Các phương án vừa tra · kiểm tra lại khi chọn"]} if plans else {}
        return agent.Proposal(status, None, details, explanation, False)
    # Không đưa số liệu báo cáo và phiếu cá nhân vào lịch sử gửi cho mô hình.
    if analysis := advisor.analyze(text, owner):
        if session and state.pop("plans", None):
            state.pop("draft", None)
            _save(owner, session, state)
        return analysis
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


def _move_booking(text, owner, state):
    moving = state.get("moving", {})
    if not moving and not re.search(r"\b(?:doi|chuyen)\b", text):
        return
    try:
        text, size = booking_dialog.take_size(text)
    except ValueError:
        return _clarify("Bạn cho biết tổng số người cần chỗ, kể cả giảng viên, nhé.")
    size = size or moving.get("size")
    question = moving and re.fullmatch(
        r"(?:con )?(?:phong )?(lab\d+) (?:co )?(?:du(?: cho)?|chua duoc|vua|phu hop|duoc|thi sao|trong)(?: khong)?", text)
    if question:
        text = question[1]  # Dùng chính khung giờ của lịch đang đổi, không cấp phiếu.
    elif moving and re.fullmatch(r"(?:co |con )?phong nao(?: phu hop| du cho| con trong| trong)?(?: khong)?", text):
        text = ""
        moving.pop("target", None)
    state.pop("moving", None)
    command = re.fullmatch(
        r"(?:(?:toi|minh|em) (?:muon |can )?)?(?:doi|chuyen)"
        r"(?: (?:phong|lich)(?: da dat| da xac nhan| dat phong)?)?"
        r"(?: (?:tu )?(?:phong )?(?P<old>lab\d+))?(?: (?:lich |ma )?#?(?P<id>\d+))?"
        r"(?: (?:sang|qua|thanh) (?:phong )?(?P<new>lab\d+))?(?: nhe| giup toi)?", text)
    follow = moving and re.fullmatch(
        r"(?:(?:toi |minh |em )?(?:chon|lay) )?(?:(?:lich )?#?(?P<id>\d+))?"
        r"(?: ?(?:sang |qua )?(?:phong )?(?P<new>lab\d+))?(?: nhe)?", text)
    if not (command or follow) or text in {"doi", "chuyen"}:
        return
    draft = state.get("draft", {})
    capacity_only = draft.get("intent") == "search" and "capacity" in draft and not any(k in draft for k in ("date", "start", "end"))
    if capacity_only:
        size = size or draft["capacity"]
    if command and not moving and draft and not capacity_only and not (
            command["id"] or command["old"] or " da " in text or "lich" in text):
        return  # Đang chọn phòng trong bản nháp.
    match = command or follow
    code = match["id"] or moving.get("id")
    target = match["new"] or moving.get("target")
    old = (command and command["old"]) or moving.get("old")
    now = datetime.now(VIETNAM)
    rows = [r for r in db_ops.list_bookings(owner=owner, room_id=old.upper() if old else None)
            if datetime.fromisoformat(r["start"]) > now and (not code or str(r["booking_id"]) == code)]
    if not rows and capacity_only and not (code or old or " da " in text or "lich" in text):
        return
    if state.get("last_offer") and not (code or old or " da " in text or "lich" in text):
        last = state["last_offer"]
        slot = booking_dialog.interval(last)
        rows = [r for r in rows if r["room_id"] == last["room_id"] and
                all(agent_store.utc(r[k]) == agent_store.utc(slot[k]) for k in slot)]
        if not rows:
            return
    for key in ("draft", "last_offer", "plans", "assets", "awaiting"):
        state.pop(key, None)
    if not rows:
        return _clarify("Không tìm thấy lịch sắp tới phù hợp của bạn. Chỉ đổi được phòng trước giờ bắt đầu.")
    if len(rows) > 1:
        state["moving"] = {"target": None if question else target, "old": old, "size": size}
        lines = [f"#{r['booking_id']} · {r['room_id']} · {datetime.fromisoformat(r['start']).astimezone(VIETNAM):%d/%m/%Y %H:%M}"
                 for r in rows[:6]]
        return _clarify("Bạn muốn đổi lịch nào? Gửi mã lịch, ví dụ “#" + str(rows[0]["booking_id"]) + "”.\n" + "\n".join(lines))
    row = rows[0]
    code = str(row["booking_id"])
    slot = {k: row[k] for k in ("start", "end")}
    free = agent_store.read_tool("find_available_rooms", {**slot, "capacity": size or 1}, owner)
    rooms = [r["room_id"] for r in free]
    summary = _fit(target.upper(), size) if target and size else ""
    if question and target.upper() in rooms:
        state["moving"] = {"id": code, "old": row["room_id"], "size": size}
        return _clarify(summary + f"{target.upper()} còn trống cùng giờ với lịch #{code}. "
                        f"Nếu muốn đổi, hãy gửi “Chọn {target.upper()}”.")
    if not target or target.upper() not in rooms:
        state["moving"] = {"id": code, "old": row["room_id"], "size": size}
        need = f" cho {size} người" if size else ""
        options = (f"Chọn phòng mới{need}: " + ", ".join(f"{r['room_id']} ({r['capacity']} chỗ)" for r in free)
                   if rooms else f"Không có phòng trống cùng giờ{need}.")
        problem = summary + (f"Không thể chuyển sang {target.upper()}. " if target else "")
        start, end = (datetime.fromisoformat(slot[k]).astimezone(VIETNAM) for k in ("start", "end"))
        return _clarify(f"Lịch #{code} · {row['room_id']} · {start:%d/%m/%Y %H:%M} – {end:%d/%m/%Y %H:%M}. {problem}{options}")
    args = dict(slot, booking_id=code, from_room=row["room_id"], room_id=target.upper())
    return agent.Proposal("proposed", "change_room", args, summary + "Xác nhận đổi phòng, giữ nguyên ngày giờ.")


def _change_room(text, owner, session, state):
    """Ưu tiên lịch đã đặt; đổi lựa chọn trong bản nháp chỉ là tra cứu."""
    if move := _move_booking(text, owner, state):
        return move
    recent = state.pop("last_offer", None)
    pending = state.get("draft") or recent or {}
    other = re.fullmatch(r"con (?:phong )?(lab\d+)(?: thi sao)?", text)
    if not (other and pending) and not re.search(
        r"\b(?:(?:doi|chuyen) (?:sang )?(?:phong|lab\d+)|phong khac)\b", text
    ):
        return None
    change = other or re.fullmatch(
        r"(?:(?:toi|minh|em) (?:muon |can )?|(?:giup|cho) (?:toi|minh|em) )?"
        r"(?:(?:doi|chuyen)(?: phong)?(?: sang(?: phong)?)?|(?:tim )?phong khac)"
        r"(?: (lab\d+\b.*))?(?: nhe| nha| giup (?:toi|minh|em))?", text)
    if not change:
        return _clarify("Bạn muốn đổi lịch nào? Ví dụ: “Đổi lịch #42 sang LAB02”.")
    draft = {**pending, "intent": "search"}
    draft.pop("offered", None)
    old = draft.pop("room_id", None)
    if change[1]:
        try:
            draft = booking_dialog.parse(change[1], draft, datetime.now(VIETNAM).date())
        except (ValueError, OverflowError):
            draft = None
        if not draft or draft["intent"] != "search":
            return _clarify("Bạn kiểm tra lại phòng và thời gian nhé. Ví dụ: “Đổi sang LAB02 ngày mai 8h–10h”.")
    for key in ("plans", "assets", "awaiting"):
        state.pop(key, None)
    notice = "Mình chỉ tra lịch, không hủy đề xuất hay thay đổi lịch đã xác nhận. " if recent or not pending else ""
    if not pending and not change[1]:
        state["draft"] = draft
        return _clarify("Để tìm phòng khác, bạn cho mình ngày và khung giờ nhé.")
    if not change[1]:
        state["draft"] = draft
        target = f"thay {old} bằng" if old else "đổi sang"
        return _clarify(notice + f"Bạn muốn {target} phòng nào? Hãy gửi mã phòng mới. "
                        "Mình sẽ giữ các điều kiện còn lại và kiểm tra lịch.")
    result = _booking(draft, owner, session, state)
    return replace(result, reason=notice + result.reason)


def _route(text, owner, session, state):
    query = rag.normalize(text)
    if change := _change_room(booking_dialog.normalize(text), owner, session, state):
        return change
    if re.fullmatch(r"(?:con )?phong (?:do|nay|ay) (?:co |chua duoc )?(?:bao nhieu (?:cho|nguoi)|may cho)", query):
        history = state.get("history")
        rooms = set(re.findall(r"\bLAB\d+\b", history[-1]["content"])) if history else set()
        if len(rooms) == 1:
            return _read("lookup_room", {"room_id": rooms.pop()}, owner)
        state["awaiting"] = "capacity"
        return _clarify("Bạn muốn xem sức chứa của phòng nào?")
    resize = re.fullmatch(r"(?:neu )?(?:so nguoi |nhom )?(tang len|giam con|doi thanh|tang them|them|giam di|bot|con) "
                          r"(\d{1,4}) (?:nguoi|sinh vien|ban)(?: thi sao| nhe)?", query)
    if resize:
        draft = state.get("draft", {})
        if not draft:
            return _clarify("Bạn muốn tìm phòng vào ngày nào, từ mấy giờ đến mấy giờ và cho bao nhiêu người?")
        count = int(resize[2])
        if resize[1] in ("tang them", "them", "giam di", "bot"):
            if "capacity" not in draft:
                return _clarify("Sau khi thay đổi, nhóm có tổng cộng bao nhiêu người?")
            count = draft["capacity"] + (count if resize[1] in ("them", "tang them") else -count)
        if not 1 <= count <= 9999:
            return _clarify("Số người cần là số dương và không vượt quá 9999.")
        state.pop("plans", None)
        return _booking({**draft, "intent": "search", "capacity": count}, owner, session, state)
    plans = state.pop("plans", [])
    if plans and re.fullmatch(r"(?:chon )?\d{1,2}", query):
        query = "phuong an " + query.split()[-1]
    if pick := re.fullmatch(r"(?:toi |minh )?(?:chon |lay )?(?:phuong an|lua chon) (?:so )?(\d{1,2})", query):
        number = int(pick[1])
        if not 1 <= number <= len(plans):
            state["plans"] = plans
            return _clarify("Phương án không có hoặc đã hết hạn. Hãy kiểm tra lại danh sách phòng.")
        choice = plans[number - 1]
        draft = {**state["draft"], "intent": "book", **{k: choice[k] for k in ("room_id", "start", "end")}}
        return _booking(draft, owner, session, state)
    pending = state.pop("draft", {})
    choices = state.pop("assets", [])
    awaiting = state.pop("awaiting", None)
    if awaiting == "capacity" and (room := re.fullmatch(r"(?:phong )?(lab\d+)", query)):
        return _read("lookup_room", {"room_id": room[1].upper()}, owner)
    if results := asset_room_plan(query, lambda name, args: agent_store.read_tool(name, args, owner)):
        return agent.read_answer(results)
    if awaiting == "return" and re.fullmatch(r"(?:phiếu (?:mượn )?)?#?\d{1,18}", text):
        return agent.Proposal("proposed", "return_loan", {"loan_id": query.split()[-1]}, "Xác nhận trả thiết bị.")
    if session and (match := re.fullmatch(r"(?:(?:toi|minh|em) (?:muon |can )?)?tra "
                                         r"(?:luot|phieu) muon (?:ma )?(\d{1,18})(?: nhe)?", query)):
        return agent.Proposal("proposed", "return_loan", {"loan_id": match[1]}, "Xác nhận trả thiết bị.")
    # Chỉ xử lý lệnh trọn vẹn. Dùng cả câu gốc để phân biệt “tôi muốn” và “tôi mượn”.
    asset = None
    if session and re.fullmatch(
        r"(?:(?:ban )?cho (?:toi|minh|em) |(?:toi|minh|em) (?:(?:muon|can|xin) )?)?"
        r"muon (?:mot )?(?:(?:chiec )?may |thiet bi |tai san )?(?:(?:co )?ma )?ts\d+(?: nhe| nha)?", query
    ):
        asset = agent.requested_asset(text)
    elif (choices or awaiting == "borrow") and (
            match := re.fullmatch(r"(?:(?:toi |minh )?chon )?(ts\d+)(?: nhe)?", query)):
        asset = match[1].upper()
    if asset:
        if not choices or asset in choices:
            return agent.Proposal("proposed", "create_loan", {"asset_id": asset}, f"Mượn {asset}.")
        state["assets"] = choices
        return _clarify("Vui lòng chọn một mã đã gợi ý: " + ", ".join(choices))
    if session and re.fullmatch(agent._REQUEST_PREFIX + "đặt", text):
        text += " phòng"
    # Giữ luồng nhập giờ Việt Nam tường minh của LabDesk, không cần Ollama.
    zoned = session and re.fullmatch(
        agent._REQUEST_PREFIX + r"đặt (?:phòng )?lab[0-9]+ .+?(?:,? (?:múi giờ )?(?:utc)?\+07:00)", text)
    if zoned:
        text = re.sub(r",? (?:múi giờ )?(?:utc)?\+07:00$", "", text)
        pending = {}
    try:
        draft = booking_dialog.parse(text, pending, datetime.now(VIETNAM).date())
    except (ValueError, OverflowError) as error:
        if str(error) == "size":
            if pending:
                state["draft"] = pending
            return _clarify("Bạn cho biết tổng số người cần chỗ, kể cả giảng viên, nhé.")
        if str(error) == "equipment":
            return _clarify("Mình lọc theo loại thiết bị đang sẵn sàng: máy chiếu, laptop, máy đo hoặc kính hiển vi. "
                            "Chưa hỗ trợ lọc theo số lượng. Bạn cần loại nào?")
        if pending:
            state["draft"] = pending
        return _clarify("Bạn kiểm tra lại ngày, mã phòng và khoảng giờ nhé. Ví dụ: ngày mai 8h–10h.")
    if draft:
        if draft["intent"] == "interpret":
            intent = agent.classify_room_request(text)
            if not intent:
                return _clarify("Bạn muốn tìm phòng trống hay đặt phòng? Hãy nêu rõ ngày và khung giờ nhé.")
            # Khi chỉ mô hình nhận ra ý định, không tự cấp phiếu dù đã đủ dữ liệu.
            draft["intent"] = intent
            if intent == "book" and all(k in draft for k in ("room_id", "date", "start", "end")):
                draft["intent"] = "unspecified"
        return _booking(draft, owner, session, state)

    if re.fullmatch(r"(?:(?:toi|minh|em) (?:muon |can )?|cho (?:toi|minh|em) )?"
                    r"muon(?: mot)? (?:thiet bi|tai san|may)", query):
        state["awaiting"] = "borrow"
        return _clarify("Bạn muốn mượn thiết bị nào? Hãy nêu mã TS hoặc loại máy, ví dụ “Mượn máy chiếu”.")
    if re.fullmatch(r"(?:(?:toi|minh|em) (?:muon |can )?)?tra (?:thiet bi|tai san|phieu muon)", query):
        state["awaiting"] = "return"
        return _clarify("Bạn muốn trả phiếu mượn số mấy? Ví dụ: “Trả phiếu mượn #42”.")
    if "muon" in query.split() and "hoac" in query.split() and len(set(re.findall(r"\bts\d+\b", query))) > 1:
        return _clarify("Bạn chọn một thiết bị và gửi lại yêu cầu mượn kèm mã TS nhé.")

    # Khi người dùng chỉ biết loại máy, đưa lựa chọn thật thay vì để
    # mô hình tự chọn mã để mượn. Đây chỉ là một lượt đọc.
    if awaiting == "borrow" and re.fullmatch(r"(?:laptop|may chieu|may do|kinh hien vi)(?: (?:o |tai )?lab\d+)?", query):
        query = "muon " + query
    if session and not re.search(r"\b(?:ts\d+|khong|dung|chua|neu|huy)\b", query) and re.search(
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
                state["assets"] = [row["asset_id"] for row in choices]
                return _clarify("Bạn muốn mượn máy nào? Hãy chọn một mã thiết bị:\n" + options)
            return result

    if match := re.fullmatch(r"(?:tìm )?(?:thiết bị|tài sản) (?:nào )?có thể mượn(?: (?:ở|tại) (lab[0-9]+))?", text):
        return _read("find_available_assets", {"room_id": match[1].upper()} if match[1] else {}, owner)
    if re.fullmatch(r"(?:xem )?(?:thiết bị|lượt mượn) (?:đang mượn|chưa trả) của tôi", text):
        return _read("get_my_loans", {}, owner)
    if re.fullmatch(r"(?:xem )?(?:thiết bị|lượt mượn) quá hạn của tôi", text):
        return _read("get_my_overdue_loans", {}, owner)
    return None
