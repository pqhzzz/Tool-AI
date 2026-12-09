"use strict";

function renderExceptions() {
  const filter = $("#queue-filter").value;
  const matching = loans.filter((loan) => filter === "all" || state.reviewed.includes(loan.id) === (filter === "closed"));
  const rows = matching.map((loan) => {
    const reviewed = state.reviewed.includes(loan.id);
    const control = element("button", reviewed ? "Đã duyệt" : "Đánh dấu đã xử lý");
    control.type = "button";
    control.disabled = reviewed;
    control.addEventListener("click", () => {
      state.reviewed.push(loan.id);
      const saved = saveState();
      renderExceptions();
      showMessage("#queue-status", `Đã xử lý ${loan.id}.${saved ? "" : " Thay đổi chỉ giữ đến khi tải lại."}`);
      $("#run-reminders").focus();
    });
    return tableRow([loan.id, loan.asset, loan.reason, formatDate(loan.date), reviewed ? "Hoàn tất" : "Chờ xử lý", control]);
  });
  $("#exceptions").replaceChildren(...(rows.length ? rows : [emptyRow("Không có ca ngoại lệ ở trạng thái này.", 6)]));
}

function runReminders() {
  const due = loans.filter((loan) => loan.date < demoDate &&
    !state.reviewed.includes(loan.id) && !state.reminders.includes(loan.id));
  state.reminders.push(...due.map((loan) => loan.id));
  const saved = saveState();
  showMessage("#queue-status", `Đã ghi ${due.length} lượt nhắc mô phỏng. Không gửi thông báo ra ngoài.${saved ? "" : " Kết quả chỉ giữ đến khi tải lại."}`);
}

function minutes(time) {
  const [hours, minute] = time.split(":").map(Number);
  return hours * 60 + minute;
}

function renderReport() {
  const bookings = liveMode ? initialBookings.filter((item) => item.date === reportDate.value) : getBookings(reportDate.value);
  const reportRooms = liveMode ? demoRooms : rooms;
  const totalMinutes = 10 * 60;
  $("#report-definition").textContent = `Ngày ${formatDate(reportDate.value)} · n = ${reportRooms.length} phòng. Tỷ lệ = số phút đã đặt / 600 phút mở cửa (08:00–18:00).`;
  const chartNodes = [];
  for (const [code] of reportRooms) {
    const duration = bookings.filter((booking) => booking.room === code)
      .reduce((sum, booking) => sum + minutes(booking.end) - minutes(booking.start), 0);
    const percentage = Number((duration / totalMinutes * 100).toFixed(1));
    const bar = element("meter");
    bar.min = 0;
    bar.max = 100;
    bar.value = percentage;
    bar.setAttribute("aria-label", `Tỷ lệ sử dụng phòng ${code}`);
    chartNodes.push(element("span", code), bar, element("span", `${percentage.toLocaleString("vi-VN")}%`));
  }
  const axis = element("div", undefined, "axis");
  ["0%", "25%", "50%", "75%", "100%"].forEach((label) => axis.append(element("span", label)));
  $("#usage-chart").replaceChildren(...chartNodes, axis);
  renderDeviceReport();
}

function renderDeviceReport() {
  const assets = demoAssets;
  $("#loan-definition").textContent = `Kỳ mẫu 08/11–07/12/2026 · n = ${assets.length} thiết bị. Mỗi cột biểu thị số lượt mượn của một thiết bị trong kỳ.`;
  const max = Math.max(4, Math.ceil(Math.max(...assets.map((asset) => asset.loans)) / 4) * 4);
  const rows = [...assets].sort((a, b) => b.loans - a.loans).flatMap((asset) => {
    const label = element("span", asset.name);
    label.title = asset.code;
    const bar = element("meter");
    bar.min = 0;
    bar.max = max;
    bar.value = asset.loans;
    bar.setAttribute("aria-label", `Số lượt mượn ${asset.name}`);
    return [label, bar, element("span", String(asset.loans))];
  });
  const axis = element("div", undefined, "axis");
  for (let step = 0; step <= 4; step += 1) axis.append(element("span", String(step * max / 4)));
  $("#loan-chart").replaceChildren(...rows, axis);
  const lowUse = assets.filter((asset) => (liveMode ? asset.condition : assetCondition(asset)) === "Sẵn sàng" && asset.loans <= 1);
  $("#transfers").replaceChildren(...lowUse.map((asset) => tableRow([asset.name, asset.room, String(asset.loans)])));
}
