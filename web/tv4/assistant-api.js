"use strict";

const assistantSessionId = globalThis.crypto?.randomUUID?.();

function configureApiAssistant() {
  $("#assistant-mode").hidden = false;
  $("#assistant-intent").querySelector('[value="action"]').textContent = "Kiểm tra lịch, đặt phòng, mượn hoặc trả";
  $("#assistant-description").textContent = "Tra cứu phòng và tài sản, đặt phòng, mượn hoặc trả thiết bị.";
  $("#assistant-message").placeholder = "Ví dụ: TS0001 ở phòng nào?";
  $("#assistant-intro").textContent =
    "Tra cứu danh mục hoặc gửi yêu cầu cho trợ lý. Máy chủ chỉ ghi thao tác sau khi bạn xác nhận.";
  const tomorrow = formatDate(labStamp(Date.now() + 86400000).date);
  const examples = [
    ["Thử đặt phòng", `Đặt LAB01 từ 08:00 đến 10:00 ngày ${tomorrow}, múi giờ +07:00.`],
    ["Thử mượn thiết bị", "Cho mình mượn một máy chiếu nhé."],
    ["Tra cứu tài sản", "TS0001 ở phòng nào?"],
  ];
  for (const [index, button] of [...$("#assistant-examples").children].entries()) {
    const [label, question] = examples[index];
    button.textContent = label;
    button.dataset.question = question;
  }
}

function describeApiProposal(proposal) {
  const args = proposal.arguments;
  switch (proposal.action) {
    case "create_booking": {
      const start = labStamp(args.start);
      const end = labStamp(args.end);
      return ["Đặt phòng thí nghiệm", `${args.room_id} · ${formatDate(start.date)} ${start.time} – ${formatDate(end.date)} ${end.time} (giờ Việt Nam)`];
    }
    case "create_loan":
      return ["Mượn thiết bị", `${args.asset_id} · Hạn trả sau ${proposal.loan_days} ngày kể từ ngày xác nhận (giờ Việt Nam).`];
    case "return_loan":
      return ["Trả thiết bị", `Phiếu mượn #${args.loan_id}`];
    default:
      return null;
  }
}

function isCatalogQuestion(text) {
  const words = text.toLocaleLowerCase("vi").normalize("NFD").replace(/\p{M}/gu, "").replaceAll("đ", "d");
  if (/\b(?:co the muon|muon duoc|con muon)\b/.test(words) && !/\bts\d+\b/.test(words)) return false;
  if (/\b(dat|tra phieu|tra luot|tra thiet bi|tra ts\d+|qua han|cua toi|ngay mai|con trong|tu \d+h)\b/.test(words)) return false;
  if (/\b(tra cuu|thong tin|tim|xem|kiem tra|o dau|phong nao|bao nhieu|tinh trang)\b/.test(words)) return true;
  if (/\bmuon\b/.test(words)) return /\bts\d+ (?:co |con )?(?:the )?muon (?:duoc )?khong\b/.test(words);
  return /\b(ts\d+|lab\d+|phong|thiet bi|tai san|laptop|may chieu|may do|kinh hien vi)\b/.test(words);
}

async function handleApiAssistant(text) {
  const form = $("#assistant-form");
  const button = form.querySelector('button[type="submit"]');
  const progress = $("#assistant-progress");
  if (button.disabled) return;
  const mode = $("#assistant-intent").value;
  const lookup = mode === "lookup" || (mode === "auto" && isCatalogQuestion(text));
  appendMessage("Bạn", text, true);
  form.setAttribute("aria-busy", "true");
  button.disabled = true;
  progress.textContent = lookup ? "Đang tra cứu dữ liệu…" : "Trợ lý đang phân tích yêu cầu…";
  try {
    if (lookup) {
      const response = await apiRequest("/api/rag/ask", { body: { question: text }, auth: Boolean(apiToken) });
      const message = appendMessage("Trợ lý", response.answer);
      const label = response.mode === "count" ? "Nguồn minh họa" : "Nguồn";
      for (const source of response.sources ?? []) {
        const details = element("details", undefined, "chat-source");
        details.append(element("summary", `${label}: ${source.source}`), element("p", source.text));
        message.append(details);
      }
      return;
    }
    const proposal = await apiRequest("/api/agent/propose", {
      body: { request: text, session_id: assistantSessionId },
    });
    const details = proposal.status === "proposed" && proposal.token && describeApiProposal(proposal);
    if (!details) {
      const unavailable = proposal.status === "unavailable";
      const reason = proposal.reason || "Máy chủ chưa tạo được đề xuất.";
      appendMessage("Trợ lý", unavailable
        ? `${reason} Bạn vẫn có thể dùng chế độ tra cứu dữ liệu.` : reason,
      false, unavailable || proposal.status === "rejected");
      if (unavailable) $("#assistant-message").value ||= text;
      return;
    }
    const [title, description] = details;
    showActionCard(title, description, async () => {
      let result;
      try {
        result = await apiRequest("/api/agent/confirm", { body: { token: proposal.token } });
      } catch (error) {
        if (error.status === 409) {
          return { ok: false, message: `Không thể ${title.toLowerCase()}. ${error.message}` };
        }
        throw error;
      }
      if (result.status === "pending") {
        return { ok: true, message: `Đã gửi yêu cầu #${result.request_id}. Đang chờ quản trị viên duyệt.` };
      }
      const updates = result.action === "create_booking"
        ? [refreshApiBookings()] : [loadApiLoans(), loadApiAssets()];
      const refreshed = (await Promise.allSettled(updates))
        .every((update) => update.status === "fulfilled" && update.value === true);
      const updated = result.action === "create_booking" ? "Lịch đã được cập nhật." :
        "Danh mục và phiếu mượn đã được cập nhật.";
      return { ok: true, message: `${title} thành công. ` +
        (refreshed ? updated : "Chưa tải lại được trạng thái. Mở lịch hoặc danh mục để tải lại.") };
    });
  } catch (error) {
    appendMessage("Trợ lý", error.message, false, true);
    $("#assistant-message").value ||= text;
  } finally {
    progress.textContent = "";
    form.removeAttribute("aria-busy");
    button.disabled = false;
  }
}
