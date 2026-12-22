"use strict";

function openPage() {
  if (liveMode) {
    const signedOut = !apiToken;
    document.body.classList.toggle("signed-out", signedOut);
    $("#api-access").hidden = !signedOut;
    $(".topbar").hidden = signedOut;
    document.querySelector(".sidebar nav").hidden = role.parentElement.hidden = signedOut;
    if (signedOut) {
      document.querySelectorAll(".content > section:not(#api-access)").forEach(section => { section.hidden = true; });
      return;
    }
  }
  const requested = location.hash.slice(1);
  const links = [...document.querySelectorAll("nav [data-page]")];
  const staff = role.value !== "nguoi-dung";
  for (const link of links) {
    link.hidden = !staff && ["ngoai-le", "bao-cao"].includes(link.dataset.page);
  }
  const page = links.some((link) => link.dataset.page === requested && !link.hidden) ? requested : "phong-lab";
  if (page !== currentPage && currentPage === "tai-san") stopCamera();
  const canInventory = liveMode ? Boolean(apiToken) : staff;
  if (!canInventory) stopCamera();
  currentPage = page;
  $("#inventory").hidden = !canInventory;
  $("#inventory-history").hidden = !canInventory;
  for (const link of links) {
    const active = link.dataset.page === page;
    document.getElementById(link.dataset.page).hidden = !active;
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (liveMode && page === "tai-san") {
    inventoryControls();
    if (apiToken) {
      void loadApiAssets();
      void loadApiLoans();
      if (canInventory) void loadApiInventoryHistory();
    }
  }
  if (page === "phong-lab") void loadWorkspace();
  if (liveMode && page === "bao-cao") renderReport();
  if (liveMode && page === "dat-phong" && apiToken) {
    if (rooms.length) updateSchedule();
    else void loadApiRooms().then(updateSchedule).catch(error => showMessage("#booking-status", error.message, true));
  }
  if (liveMode && page === "ngoai-le") {
    void loadApiQueue();
    void loadApiAudit();
  }
}

function fillRoomSelectors() {
  fillRooms(bookingForm.elements.room, "Chọn phòng");
  fillRooms($("#schedule-room"), "Tất cả phòng");
  fillRooms($("#asset-room"), "Tất cả phòng");
  fillRooms($("#inventory-room"));
}

fillRoomSelectors();
if (!liveMode && demoNetworkFailure) $("#mode-text").textContent = "Dữ liệu mô phỏng · thử lỗi mạng";
const firstScheduleDate = labStamp().date;
bookingForm.elements.date.min = firstScheduleDate;
if (!liveMode) {
  const tomorrow = formatDate(labStamp(Date.now() + 86400000).date);
  $("#assistant-examples [data-question]").dataset.question = `Đặt LAB01 ngày ${tomorrow} từ 10:00 đến 11:00`;
}
scheduleDate.value = bookingForm.elements.date.value = firstScheduleDate;
reportDate.value = liveMode ? firstScheduleDate : demoDate;
scheduleDate.addEventListener("change", () => {
  if (!scheduleDate.value) scheduleDate.value = firstScheduleDate;
  if (!bookingFields.disabled) bookingForm.elements.date.value = scheduleDate.value;
  updateSchedule();
});
$("#schedule-mode").addEventListener("change", updateSchedule);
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
bookingForm.elements.date.addEventListener("change", updateSchedule);
reportDate.addEventListener("change", () => {
  if (!reportDate.value) reportDate.value = liveMode ? firstScheduleDate : demoDate;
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
$("#qr-dialog").addEventListener("close", releaseQr);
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
$("#reconcile").addEventListener("click", liveMode ? reconcileApiInventory : reconcile);
$("#save-inventory").addEventListener("click", liveMode ? saveApiInventory : saveInventory);
$("#new-inventory").addEventListener("click", resetApiInventory);
$("#inventory-history-more").addEventListener("click", () => void loadApiInventoryHistory(false));
$("#camera-start").addEventListener("click", startCamera);
$("#camera-stop").addEventListener("click", stopCamera);
$("#qr-photo-start").addEventListener("click", () => $("#qr-photo").click());
$("#qr-photo").addEventListener("change", readQrPhoto);
$("#run-reminders").addEventListener("click", liveMode ? runApiReminders : runReminders);
$("#queue-filter").addEventListener("change", liveMode ? loadApiQueue : renderExceptions);
$("#assistant-examples").addEventListener("click", (event) => {
  const example = event.target.closest("[data-question]");
  if (example) {
    if (liveMode) $("#assistant-intent").value = "auto";
    $("#assistant-message").value = example.dataset.question;
    $("#assistant-message").focus();
  }
});
$("#assistant-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("#assistant-message");
  const text = input.value.trim();
  if (!text || event.currentTarget.getAttribute("aria-busy") === "true") return;
  input.value = "";
  if (liveMode) void handleApiAssistant(text);
  else handleAssistantMessage(text);
});
role.addEventListener("change", openPage);
window.addEventListener("hashchange", openPage);
window.addEventListener("pagehide", stopCamera);
renderSchedule();
renderAssets();
renderScanned();
renderInventoryHistory();
if (!liveMode) renderExceptions();
renderReport();
if (liveMode) {
  setupApiMode();
  setupApiOperations();
  setupLoanQr();
  configureApiAssistant();
  appendMessage("Trợ lý", "Bạn cần phòng cho bao nhiêu người, vào lúc nào? Mình sẽ so sánh các lựa chọn và giải thích vì sao nên chọn.");
} else {
  appendMessage("Trợ lý", "Bạn muốn đặt phòng, mượn thiết bị hay hỏi nội quy?");
}
openPage();
