"use strict";

function openPage() {
  const requested = location.hash.slice(1);
  const links = [...document.querySelectorAll("nav [data-page]")];
  const staff = role.value !== "nguoi-dung";
  for (const link of links) {
    link.hidden = !staff && ["ngoai-le", "bao-cao"].includes(link.dataset.page);
  }
  const page = links.some((link) => link.dataset.page === requested && !link.hidden) ? requested : "dat-phong";
  if (page !== currentPage && currentPage === "tai-san") stopCamera();
  if (!staff) stopCamera();
  currentPage = page;
  $("#inventory").hidden = !staff;
  $("#inventory-history").hidden = !staff;
  for (const link of links) {
    const active = link.dataset.page === page;
    document.getElementById(link.dataset.page).hidden = !active;
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

fillRooms(bookingForm.elements.room, "Chọn phòng");
if (demoNetworkFailure) $("#mode-text").textContent = "Dữ liệu mô phỏng · thử lỗi mạng";
fillRooms($("#schedule-room"), "Tất cả phòng");
fillRooms($("#asset-room"), "Tất cả phòng");
fillRooms($("#inventory-room"));
scheduleDate.value = reportDate.value = bookingForm.elements.date.value = demoDate;
scheduleDate.addEventListener("change", () => {
  if (!scheduleDate.value) scheduleDate.value = demoDate;
  if (!bookingFields.disabled) bookingForm.elements.date.value = scheduleDate.value;
  renderSchedule();
  renderBookingSuggestions();
});
$("#schedule-mode").addEventListener("change", renderSchedule);
$("#schedule-room").addEventListener("change", renderSchedule);
for (const [selector, direction] of [["#schedule-prev", -1], ["#schedule-next", 1]]) {
  $(selector).addEventListener("click", () => {
    const date = new Date(`${scheduleDate.value}T00:00:00Z`);
    const step = $("#schedule-mode").value === "week" ? 7 : 1;
    date.setUTCDate(date.getUTCDate() + direction * step);
    scheduleDate.value = date.toISOString().slice(0, 10);
    scheduleDate.dispatchEvent(new Event("change"));
  });
}
bookingForm.elements.room.addEventListener("change", renderBookingSuggestions);
bookingForm.elements.date.addEventListener("change", renderBookingSuggestions);
reportDate.addEventListener("change", () => {
  if (!reportDate.value) reportDate.value = demoDate;
  renderReport();
});
bookingForm.addEventListener("submit", submitBooking);
for (const id of ["#asset-search", "#asset-room", "#asset-condition"]) {
  $(id).addEventListener("input", () => {
    assetPage = 0;
    renderAssets();
  });
}
$("#asset-prev").addEventListener("click", () => { assetPage -= 1; renderAssets(); });
$("#asset-next").addEventListener("click", () => { assetPage += 1; renderAssets(); });
$("#print-qr").addEventListener("click", () => window.print());
inventoryForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const field = inventoryForm.elements.code;
  if (!addCode(field.value) && scanned.has(field.value.trim().toUpperCase())) {
    showMessage("#inventory-status", "Mã này đã có trong lượt kiểm kê.", true);
  }
  field.select();
});
$("#inventory-room").addEventListener("change", () => {
  scanned.clear();
  renderScanned();
  showMessage("#inventory-status", "Đã đổi phòng kiểm kê.");
});
$("#reconcile").addEventListener("click", reconcile);
$("#save-inventory").addEventListener("click", saveInventory);
$("#camera-start").addEventListener("click", startCamera);
$("#camera-stop").addEventListener("click", stopCamera);
$("#qr-photo-start").addEventListener("click", () => $("#qr-photo").click());
$("#qr-photo").addEventListener("change", readQrPhoto);
$("#run-reminders").addEventListener("click", runReminders);
$("#queue-filter").addEventListener("change", renderExceptions);
$("#assistant-examples").addEventListener("click", (event) => {
  const question = event.target.closest("[data-question]")?.dataset.question;
  if (question) {
    $("#assistant-message").value = question;
    $("#assistant-message").focus();
  }
});
$("#assistant-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("#assistant-message");
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  handleAssistantMessage(text);
});
role.addEventListener("change", openPage);
window.addEventListener("hashchange", openPage);
window.addEventListener("pagehide", stopCamera);
renderSchedule();
renderAssets();
renderScanned();
renderInventoryHistory();
renderExceptions();
renderReport();
appendMessage("Trợ lý", "Bạn muốn đặt phòng, mượn thiết bị hay hỏi nội quy?");
openPage();
