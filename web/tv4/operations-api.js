"use strict";

let exceptionRequest = 0;
let loanRequest = 0;

function optionalDate(date) {
  return date ? formatDate(date.slice(0, 10)) : "—";
}

async function loadApiAudit() {
  try {
    const events = await apiRequest("/api/audit?limit=30");
    const rows = events.map((item) => tableRow([
      item.created_at, item.actor_id ?? "—", item.action, `${item.entity_type} #${item.entity_id}`,
    ]));
    $("#audit-rows").replaceChildren(...(rows.length ? rows : [emptyRow("Chưa có bản ghi.", 4)]));
  } catch (error) {
    $("#audit-rows").replaceChildren(emptyRow(error.message, 4));
  }
}

async function loadApiQueue() {
  const request = ++exceptionRequest;
  const filter = $("#queue-filter").value;
  const query = filter === "all" ? "" : `?status=${filter === "closed" ? "resolved" : "open"}`;
  try {
    const [exceptions, reminders] = await Promise.all([
      apiRequest(`/api/exceptions${query}`), apiRequest("/api/reminders/pending?limit=200"),
    ]);
    if (request !== exceptionRequest) return;
    const rows = exceptions.map((item) => {
      const resolved = item.status === "resolved";
      const control = element("button", resolved ? "Đã xử lý" : "Đánh dấu đã xử lý");
      control.type = "button";
      control.disabled = resolved;
      control.addEventListener("click", async () => {
        control.disabled = true;
        try {
          await apiRequest(`/api/exceptions/${encodeURIComponent(item.id)}/resolve`, { body: {} });
          await loadApiQueue();
          showMessage("#queue-status", `Đã xử lý ngoại lệ #${item.id}.`);
        } catch (error) {
          control.disabled = false;
          showMessage("#queue-status", error.message, true);
        }
      });
      const asset = item.details?.match(/(?:^|; )asset_id=([^;]+)/)?.[1];
      const due = item.details?.match(/(?:^|; )due=(\d{4}-\d{2}-\d{2})/)?.[1];
      const type = item.exception_type === "overdue" ? "Quá hạn trả" : item.exception_type;
      return tableRow([item.loan_id ?? "—", asset ?? "—", type, optionalDate(due), resolved ? "Hoàn tất" : "Chờ xử lý", control]);
    });
    $("#exceptions").replaceChildren(...(rows.length ? rows : [emptyRow("Không có ca ngoại lệ ở trạng thái này.", 6)]));
    const pending = reminders.map((item) => tableRow([item.loan_id, item.asset_id, optionalDate(item.due)]));
    $("#pending-reminder-rows").replaceChildren(...(pending.length ? pending : [emptyRow("Không có nhắc trả chờ gửi.", 3)]));
    $("#view-pending").textContent = `Xem nhắc chờ gửi (${pending.length === 200 ? "200+" : pending.length})`;
    $("#view-pending").disabled = false;
    showMessage("#queue-status", "");
    return true;
  } catch (error) {
    if (request !== exceptionRequest) return;
    $("#view-pending").textContent = "Xem nhắc chờ gửi";
    $("#view-pending").disabled = true;
    $("#exceptions").replaceChildren(emptyRow("Chưa tải được ngoại lệ.", 6));
    $("#pending-reminder-rows").replaceChildren(emptyRow("Chưa tải được nhắc trả.", 3));
    showMessage("#queue-status", error.message, true);
    return false;
  }
}

function reminderSummary({ overdue_loans: total, reminders_created: created, exceptions_created: exceptions }) {
  if (!total) return "Không có phiếu chưa trả nào quá hạn.";
  if (!created && !exceptions) return `Cả ${total} phiếu quá hạn đã có nhắc. Không tạo trùng.`;
  return `Đã tạo ${created} nhắc trả và ${exceptions} ngoại lệ mới trên ${total} phiếu quá hạn.`;
}

async function runApiReminders() {
  const button = $("#run-reminders");
  if (button.disabled) return;
  button.disabled = true;
  button.textContent = "Đang kiểm tra…";
  showMessage("#reminder-result", "Đang kiểm tra các phiếu quá hạn…");
  try {
    const result = await apiRequest("/api/reminders/run", { body: { as_of: labStamp().date } });
    const time = new Date().toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });
    const summary = `${time} · ${reminderSummary(result)}`;
    showMessage("#reminder-result", summary);
    if (await loadApiQueue() === false) {
      showMessage("#reminder-result", summary + " Chưa tải lại được danh sách. Hãy thử lại.", true);
    }
  } catch (error) {
    showMessage("#reminder-result", "Chưa xác nhận được kết quả. " + error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Tạo nhắc trả";
    if (!$("#ngoai-le").hidden) $("#reminder-result").scrollIntoView({ block: "nearest" });
  }
}

function showReturnReceipt(item) {
  const returned = item.returned.includes("T") ? labStamp(item.returned) : null;
  $("#receipt-loan").textContent = `#${item.loan_id}`;
  $("#receipt-asset").textContent = item.asset_id;
  $("#receipt-borrowed").textContent = optionalDate(item.borrowed);
  $("#receipt-due").textContent = optionalDate(item.due);
  $("#receipt-returned").textContent = returned ?
    `${formatDate(returned.date)} · ${returned.time} (giờ Việt Nam)` : optionalDate(item.returned);
  $("#return-receipt").showModal();
}

async function loadApiLoans() {
  if (!apiToken) return;
  const request = ++loanRequest;
  try {
    const rows = await apiRequest("/api/loans");
    if (request !== loanRequest) return;
    const list = rows.map((item) => {
      const button = element("button", item.returned ? "Xem phiếu trả" : "Trả thiết bị");
      button.type = "button";
      button.addEventListener("click", async () => {
        if (item.returned) {
          showReturnReceipt(item);
          return;
        }
        button.disabled = true;
        let result;
        try {
          result = await apiRequest(`/api/loans/${encodeURIComponent(item.loan_id)}/return`, { body: {} });
        } catch (error) {
          showMessage("#loan-status", error.message, true);
          button.disabled = false;
          return;
        }
        item.returned = result.returned;
        button.textContent = "Xem phiếu trả";
        button.disabled = false;
        showMessage("#loan-status", `Đã trả ${item.asset_id}.`);
        showReturnReceipt(item);
        void loadApiAssets();
      });
      return tableRow([item.loan_id, item.asset_id, optionalDate(item.borrowed), optionalDate(item.due), button]);
    });
    $("#loan-rows").replaceChildren(...(list.length ? list : [emptyRow("Bạn chưa có phiếu mượn.", 5)]));
    return true;
  } catch (error) {
    if (request === loanRequest) showMessage("#loan-status", error.message, true);
    return false;
  }
}

async function createApiLoan(event) {
  event.preventDefault();
  const form = event.target;
  const button = form.querySelector("button");
  if (button.disabled) return;
  const data = Object.fromEntries(new FormData(form));
  data.asset_id = data.asset_id.trim().toUpperCase();
  button.disabled = true;
  try {
    await apiRequest("/api/loans", { body: data });
    await Promise.all([loadApiLoans(), loadApiAssets()]);
    showMessage("#loan-status", `Đã tạo phiếu mượn ${data.asset_id} trên máy chủ.`);
    form.elements.asset_id.value = "";
  } catch (error) {
    showMessage("#loan-status", error.message, true);
  } finally {
    button.disabled = false;
  }
}

function setupApiOperations() {
  $("#print-receipt").addEventListener("click", () => window.print());
  $("#my-loans").hidden = false;
  $("#pending-reminder-panel").hidden = false;
  $("#audit-panel").hidden = false;
  $("#run-reminders").textContent = "Tạo nhắc trả";
  $("#view-pending").hidden = false;
  $("#view-pending").addEventListener("click", () => {
    const title = $("#pending-reminder-title");
    title.focus({ preventScroll: true });
    title.scrollIntoView({ block: "start" });
  });
  const loanForm = $("#loan-form");
  const { borrowed, due } = loanForm.elements;
  borrowed.value = borrowed.max = due.min = labStamp().date;
  borrowed.addEventListener("focus", () => { borrowed.max = labStamp().date; });
  borrowed.addEventListener("input", () => { due.min = borrowed.value; });
  loanForm.addEventListener("submit", createApiLoan);
}
