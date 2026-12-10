"use strict";

function appendMessage(author, text, isPerson = false, isError = false) {
  const message = element("div", undefined, isPerson ? "chat-message person" : "chat-message");
  message.append(element("strong", author), element("p", text, isError ? "message error" : undefined));
  const thread = $("#assistant-thread");
  thread.append(message);
  thread.scrollTop = thread.scrollHeight;
  return message;
}

function showActionCard(title, description, confirmAction) {
  const card = element("div", undefined, "chat-card");
  const status = element("p", "Chờ xác nhận.", "message");
  status.setAttribute("role", "status");
  const actions = element("div", undefined, "chat-actions");
  const confirm = element("button", "Xác nhận", "primary");
  const cancel = element("button", "Hủy");
  confirm.type = cancel.type = "button";
  card.append(element("strong", title), element("p", description), actions, status);
  actions.append(confirm, cancel);
  confirm.addEventListener("click", async () => {
    if (confirm.disabled) return;
    confirm.disabled = cancel.disabled = true;
    status.textContent = "Đang xác nhận…";
    try {
      const result = await confirmAction();
      status.textContent = result.message;
      status.classList.toggle("error", !result.ok);
    } catch (error) {
      status.textContent = error.status === 0 ?
        "Mất kết nối khi xác nhận. Kiểm tra lịch hoặc phiếu mượn trước khi tạo yêu cầu mới." : error.message;
      status.classList.add("error");
    }
    $("#assistant-message").focus();
  });
  cancel.addEventListener("click", () => {
    if (cancel.disabled) return;
    status.textContent = "Đã hủy yêu cầu.";
    confirm.disabled = cancel.disabled = true;
    $("#assistant-message").focus();
  });
  const thread = $("#assistant-thread");
  thread.append(card);
  thread.scrollTop = thread.scrollHeight;
}

function parseBookingRequest(text) {
  const match = text.match(/^đặt\s+(?:phòng\s+)?(LAB\d{2})\s+ngày\s+(\d{2})\/(\d{2})\/(\d{4})\s+từ\s+([0-2]\d:[0-5]\d)\s+đến\s+([0-2]\d:[0-5]\d)[.!]?$/iu);
  if (!match) return null;
  const [, room, day, month, year, start, end] = match;
  const date = `${year}-${month}-${day}`;
  const parsed = new Date(date);
  if (Number.isNaN(parsed.valueOf()) || parsed.toISOString().slice(0, 10) !== date) return null;
  return { room: room.toUpperCase(), date, start, end, purpose: "Đặt qua trợ lý" };
}

function handleAssistantMessage(text) {
  appendMessage("Bạn", text, true);
  const roomRequest = parseBookingRequest(text);
  if (roomRequest) {
    if (!rooms.some(([code]) => code === roomRequest.room)) {
      appendMessage("Trợ lý", "Không tìm thấy phòng trong danh mục.");
      return;
    }
    const error = bookingError(roomRequest);
    if (error) {
      appendMessage("Trợ lý", error);
      return;
    }
    const { room, date, start, end } = roomRequest;
    showActionCard("Đặt phòng thí nghiệm", `${room} · ${formatDate(date)} · ${start}–${end}`, () => {
      const conflict = bookingError(roomRequest);
      if (conflict) return { ok: false, message: conflict };
      const saved = addBooking(roomRequest);
      return { ok: true, message: `Đã đặt ${room} trong bản mô phỏng.${saved ? "" : " Lịch chỉ giữ đến khi tải lại."}` };
    });
    return;
  }
  const borrow = text.match(/^mượn\s+(?:thiết bị\s+)?(TS\d{3})[.!]?$/iu);
  if (borrow) {
    const asset = assets.find(({ code }) => code === borrow[1].toUpperCase());
    if (!asset || assetCondition(asset) !== "Sẵn sàng") {
      appendMessage("Trợ lý", "Thiết bị không có trong danh mục hoặc hiện chưa sẵn sàng để mượn.");
      return;
    }
    showActionCard("Mượn thiết bị", `${asset.code} · ${asset.name} · ${asset.room}`, () => {
      if (assetCondition(asset) !== "Sẵn sàng") return { ok: false, message: "Thiết bị vừa đổi trạng thái và không còn sẵn sàng." };
      state.borrowed.push(asset.code);
      const saved = saveState();
      renderAssets();
      renderDeviceReport();
      return { ok: true, message: `Đã ghi nhận mượn ${asset.code} trong bản mô phỏng.${saved ? "" : " Thay đổi chỉ giữ đến khi tải lại."}` };
    });
    return;
  }
  if (/^(?:nội quy(?: sử dụng phòng lab là gì)?|phòng lab mở cửa khi nào|giờ mở cửa)\s*[?.!]?$/iu.test(text)) {
    const message = appendMessage("Trợ lý", "Trong bản mô phỏng, phòng mở từ 08:00 đến 18:00. Kiểm tra thiết bị trước khi dùng và báo chuyên viên nếu phát hiện hư hỏng.");
    const source = element("details", undefined, "chat-source");
    source.append(
      element("summary", "Nguồn: Nội quy phòng lab (mẫu) · Mục 1"),
      element("p", "Mục 1. Giờ sử dụng là 08:00–18:00. Người dùng kiểm tra thiết bị khi nhận phòng và báo chuyên viên khi phát hiện hư hỏng."),
    );
    message.append(source);
    return;
  }
  appendMessage("Trợ lý", "Bản mô phỏng chỉ xử lý các mẫu đặt phòng, mượn thiết bị và hỏi nội quy. Hãy chọn một câu mẫu để thử.");
}
