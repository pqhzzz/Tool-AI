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
  showMessage("#reminder-result", `Đã ghi ${due.length} lượt nhắc mô phỏng. Không gửi thông báo ra ngoài.${saved ? "" : " Kết quả chỉ giữ đến khi tải lại."}`);
}

function minutes(time) {
  const [hours, minute] = time.split(":").map(Number);
  return hours * 60 + minute;
}

let reportRequest = 0;

async function renderReport() {
  if (liveMode && (currentPage !== "bao-cao" || !apiToken)) return;
  const request = ++reportRequest;
  if (liveMode) {
    for (const id of ["#usage-chart", "#loan-definition", "#loan-chart", "#transfer-definition", "#transfers"]) {
      $(id).replaceChildren();
    }
    showMessage("#report-definition", "Đang tải báo cáo…");
    try {
      const data = await apiRequest(`/api/reports/usage?day=${encodeURIComponent(reportDate.value)}`);
      if (request !== reportRequest) return;
      renderRoomUsage(data.rooms);
      renderDeviceReport(data);
    } catch (error) {
      if (request === reportRequest) showMessage("#report-definition", error.message, true);
    }
    return;
  }
  const bookings = getBookings(reportDate.value);
  renderRoomUsage(rooms.map(([code]) => {
    const duration = bookings.filter((booking) => booking.room === code)
      .reduce((sum, booking) => sum + minutes(booking.end) - minutes(booking.start), 0);
    return { code, minutes: duration, percent: Number((duration / 6).toFixed(1)) };
  }));
  renderDeviceReport();
}

function renderRoomUsage(reportRooms) {
  $("#report-definition").classList.remove("error");
  $("#report-definition").textContent = `Ngày ${formatDate(reportDate.value)} · n = ${reportRooms.length} phòng. Tỷ lệ = số phút đã đặt / 600 phút mở cửa (08:00–18:00).`;
  const chartNodes = [];
  for (const {code, minutes: duration, percent: percentage} of reportRooms) {
    const bar = element("meter");
    bar.title = `${duration} / 600 phút`;
    bar.min = 0;
    bar.max = 100;
    bar.value = percentage;
    bar.setAttribute("aria-label", `Tỷ lệ sử dụng phòng ${code}`);
    chartNodes.push(element("span", code), bar, element("span", `${percentage.toLocaleString("vi-VN")}%`));
  }
  const axis = element("div", undefined, "axis");
  ["0%", "25%", "50%", "75%", "100%"].forEach((label) => axis.append(element("span", label)));
  $("#usage-chart").replaceChildren(...chartNodes, axis);
}

function renderDeviceReport(data) {
  const assets = data ? data.top : demoAssets;
  $("#loan-definition").textContent = data
    ? `${formatDate(data.first)} – ${formatDate(data.day)} · ${data.total_loans} lượt mượn. ${data.borrowed_count}/${data.asset_count} thiết bị có lượt mượn. Hiển thị tối đa 10 thiết bị được mượn nhiều nhất.`
    : `Kỳ mẫu 08/11–07/12/2026 · n = ${assets.length} thiết bị. Mỗi cột biểu thị số lượt mượn của một thiết bị trong kỳ.`;
  const max = Math.max(4, Math.ceil(Math.max(...assets.map((asset) => asset.loans)) / 4) * 4);
  const rows = [...assets].sort((a, b) => b.loans - a.loans).flatMap((asset) => {
    const label = element("span", data ? `${asset.code} · ${asset.name}` : asset.name);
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
  if (data) {
    if (!rows.length) $("#loan-chart").textContent = "Không có lượt mượn trong kỳ.";
    $("#transfer-definition").textContent = `Hiển thị ${data.transfers.length}/${data.transfer_count} đề xuất. Thiết bị đang sẵn sàng, có tối đa 1 lượt mượn trong kỳ. So sánh lượt mượn bình quân mỗi thiết bị cùng loại tại hai phòng.`;
    const heading = $("#transfers").closest("table").querySelector("thead tr");
    heading.replaceChildren(...["Thiết bị", "Phòng hiện tại", "Lượt mượn", "Phòng đề xuất", "Bình quân từ → đến"].map(text => element("th", text)));
    const transfers = data.transfers.map(item => tableRow([
      `${item.code} · ${item.category}`, item.room, item.loans, item.target,
      `${item.local_rate.toLocaleString("vi-VN")} → ${item.target_rate.toLocaleString("vi-VN")}`,
    ]));
    $("#transfers").replaceChildren(...(transfers.length ? transfers : [emptyRow("Chưa có thiết bị phù hợp để điều chuyển.", 5)]));
    return;
  }
  const lowUse = assets.filter((asset) => (liveMode ? asset.condition : assetCondition(asset)) === "Sẵn sàng" && asset.loans <= 1);
  $("#transfers").replaceChildren(...lowUse.map((asset) => tableRow([asset.name, asset.room, String(asset.loans)])));
}
