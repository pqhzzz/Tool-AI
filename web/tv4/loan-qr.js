"use strict";

function setupLoanQr() {
  const dialog = $("#loan-qr"), source = $("#scan-source"), review = $("#scan-review");
  const confirm = $("#scan-confirm"), again = $("#scan-again"), close = dialog.querySelector(".dialog-close");
  const due = review.elements.due, status = "#scan-status";
  const scanner = { onCode: lookup, status, video: $("#scan-video"), trigger: $("#scan-camera"), photo: $("#scan-photo") };
  let item, borrowed;

  function reset() {
    stopCamera();
    item = null;
    source.reset();
    source.hidden = false;
    review.hidden = true;
    showMessage(status, "");
  }
  function open() {
    reset();
    dialog.showModal();
    scanner.trigger.focus();
  }
  async function lookup(raw) {
    stopCamera();
    const session = cameraSession;
    const code = raw.trim().toUpperCase();
    if (!/^[A-Z0-9_-]{1,32}$/.test(code)) return showMessage(status, "Tem không hợp lệ. Hãy quét mã tài sản Labspace.", true);
    source.hidden = true;
    showMessage(status, "Đang kiểm tra " + code + "…");
    try {
      const row = await apiRequest(`/api/assets/${encodeURIComponent(code)}/loan`);
      if (!dialog.open || session !== cameraSession) return;
      item = row;
      const mine = row.loan_id != null;
      borrowed = labStamp().date;
      $("#scan-asset").textContent = [code, row.category, row.room_id].filter(Boolean).join(" · ");
      $("#scan-info").textContent = mine ?
        `Phiếu #${row.loan_id} · Mượn ${optionalDate(row.borrowed)} · Hạn trả ${optionalDate(row.due)}` :
        row.status === "available" ? "Sẵn sàng · Ngày mượn " + formatDate(borrowed) :
        row.status === "borrowed" ? "Thiết bị đang được người khác mượn." : "Thiết bị đang bảo trì.";
      confirm.hidden = !mine && row.status !== "available";
      confirm.textContent = mine ? "Xác nhận trả" : "Xác nhận mượn";
      due.parentElement.hidden = due.disabled = mine || confirm.hidden;
      due.min = borrowed;
      due.value = new Date(Date.parse(borrowed) + 7 * 86400000).toISOString().slice(0, 10);
      review.hidden = false;
      showMessage(status, "");
      again.focus();
    } catch (error) {
      if (session !== cameraSession) return;
      source.hidden = false;
      showMessage(status, error.message, true);
    }
  }
  review.onsubmit = async (event) => {
    event.preventDefault();
    if (!item || confirm.hidden || confirm.disabled) return;
    const { asset_id, loan_id } = item;
    const returning = loan_id != null;
    confirm.disabled = close.disabled = again.disabled = true;
    due.readOnly = true;
    showMessage(status, "Đang ghi nhận…");
    try {
      const result = returning ? await apiRequest(`/api/loans/${loan_id}/return`, { body: {} }) :
        await apiRequest("/api/loans", { body: { asset_id, borrowed, due: due.value } });
      void loadApiLoans();
      void loadApiAssets();
      if (returning) {
        dialog.close();
        showReturnReceipt({ ...item, ...result });
      } else {
        reset();
        showMessage(status, `Đã mượn ${asset_id} · Phiếu #${result.loan_id} · Hạn trả ${formatDate(due.value)}.`);
      }
    } catch (error) {
      confirm.hidden = true;
      showMessage(status, error.status === 0 ? "Mất kết nối. Kiểm tra phiếu mượn trước khi thử lại." : error.message, true);
    } finally {
      confirm.disabled = close.disabled = again.disabled = due.readOnly = false;
    }
  };
  for (const button of document.querySelectorAll("[data-loan-qr]")) {
    button.hidden = false;
    button.onclick = open;
  }
  $("#scan-preview").hidden = false;
  $("#scan-preview").onclick = () => { $("#qr-dialog").close(); open(); lookup($("#qr-code").textContent); };
  source.onsubmit = (event) => { event.preventDefault(); lookup(source.elements.code.value); };
  scanner.trigger.onclick = () => startCamera(scanner);
  $("#scan-stop").onclick = () => { stopCamera(); showMessage(status, "Đã dừng camera."); };
  scanner.photo.onclick = () => { stopCamera(); $("#scan-file").click(); };
  $("#scan-file").onchange = (event) => readQrPhoto(event, scanner);
  again.onclick = () => { reset(); scanner.trigger.focus(); };
  dialog.oncancel = (event) => { if (confirm.disabled) event.preventDefault(); };
  dialog.onclose = reset;
  window.addEventListener("hashchange", () => { if (dialog.open && !confirm.disabled) dialog.close(); });
}
