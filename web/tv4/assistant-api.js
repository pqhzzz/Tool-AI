"use strict";

const assistantSessionId = globalThis.crypto?.randomUUID?.();

function configureApiAssistant() {
  $("#assistant-mode").hidden = false;
  $("#assistant-intent").querySelector('[value="action"]').textContent = "Kiểm tra lịch, đặt phòng, mượn hoặc trả";
  $("#assistant-description").textContent = "Tra cứu phòng và tài sản, đặt phòng, mượn hoặc trả thiết bị.";
  $("#assistant-message").placeholder = "Ví dụ: TS0001 ở phòng nào?";
  $("#assistant-intro").textContent =
    "Tra cứu danh mục hoặc gửi yêu cầu cho trợ lý. Máy chủ chỉ ghi thao tác sau khi bạn xác nhận.";
  const examples = [
    ["Thử đặt phòng", "Đặt LAB01 từ 08:00 đến 10:00 ngày 10/12/2026, múi giờ +07:00.", "action"],
    ["Thử mượn thiết bị", "Cho tôi mượn thiết bị TS0004.", "action"],
    ["Tra cứu tài sản", "TS0001 ở phòng nào?", "lookup"],
  ];
  for (const [index, button] of [...$("#assistant-examples").children].entries()) {
    const [label, question, intent] = examples[index];
    button.textContent = label;
    button.dataset.question = question;
    button.dataset.intent = intent;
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
      return ["Mượn thiết bị", `${args.asset_id} · Phiếu từ trợ lý hiện chưa có hạn trả. Dùng biểu mẫu mượn trực tiếp nếu cần đặt hạn.`];
    case "return_loan":
      return ["Trả thiết bị", `Phiếu mượn #${args.loan_id}`];
    default:
      return null;
  }
}

async function handleApiAssistant(text) {
  const button = $("#assistant-form").querySelector('button[type="submit"]');
  if (button.disabled) return;
  const lookup = $("#assistant-intent").value === "lookup";
  appendMessage("Bạn", text, true);
  button.disabled = true;
  button.textContent = "Đang gửi…";
  try {
    if (lookup) {
      const response = await apiRequest("/api/rag/ask", { body: { question: text }, auth: Boolean(apiToken) });
      const message = appendMessage("Trợ lý", response.answer);
      for (const source of response.sources ?? []) {
        const details = element("details", undefined, "chat-source");
        details.append(element("summary", source.source), element("p", source.text));
        message.append(details);
      }
      return;
    }
    const proposal = await apiRequest("/api/agent/propose", {
      body: { request: text, session_id: assistantSessionId },
    });
    const details = proposal.status === "proposed" && proposal.token && describeApiProposal(proposal);
    if (!details) {
      appendMessage("Trợ lý", proposal.reason || "Máy chủ chưa tạo được đề xuất.");
      return;
    }
    const [title, description] = details;
    showActionCard(title, description, async () => {
      const result = await apiRequest("/api/agent/confirm", { body: { token: proposal.token } });
      const update = result.action === "create_booking" ? refreshApiBookings : loadApiLoans;
      await update().catch(() => {});
      return { ok: true, message: `Đã xác nhận trên máy chủ. Mã kết quả #${result.id}.` };
    });
  } catch (error) {
    appendMessage("Trợ lý", error.message);
    $("#assistant-message").value ||= text;
  } finally {
    button.disabled = false;
    button.textContent = "Gửi";
  }
}
