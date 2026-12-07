"use strict";

const demoDate = "2026-12-07";
const rooms = [
  ["LAB01", "Hệ thống nhúng"],
  ["LAB02", "Mạng máy tính"],
  ["LAB03", "Điện tử"],
  ["LAB04", "Robot"],
  ["LAB05", "Trí tuệ nhân tạo"],
  ["LAB06", "Đo lường"],
  ["LAB07", "Thiết kế số"],
  ["LAB08", "Thực hành chung"],
];
const assets = [
  ["TS001", "Bộ phát triển ESP32", "LAB01", "Sẵn sàng", 1],
  ["TS002", "Máy hiện sóng", "LAB01", "Đang mượn", 8],
  ["TS003", "Đồng hồ vạn năng", "LAB01", "Sẵn sàng", 5],
  ["TS004", "Bộ định tuyến", "LAB02", "Sẵn sàng", 4],
  ["TS005", "Switch 24 cổng", "LAB02", "Bảo trì", 2],
  ["TS006", "Nguồn DC điều chỉnh", "LAB03", "Sẵn sàng", 0],
  ["TS007", "Cánh tay robot", "LAB04", "Đang mượn", 7],
  ["TS008", "Camera USB", "LAB05", "Sẵn sàng", 12],
  ["TS009", "Cảm biến nhiệt độ", "LAB06", "Sẵn sàng", 0],
  ["TS010", "Bảng mạch FPGA", "LAB07", "Sẵn sàng", 3],
  ["TS011", "Bộ dụng cụ cơ khí", "LAB08", "Đang mượn", 6],
  ["TS012", "Máy chiếu", "LAB08", "Sẵn sàng", 2],
].map(([code, name, room, condition, loans]) => ({ code, name, room, condition, loans }));
const loans = [
  { id: "PM001", asset: "TS002", date: "2026-12-03", reason: "Quá hạn trả" },
  { id: "PM002", asset: "TS007", date: "2026-12-05", reason: "Quá hạn trả" },
  { id: "PM003", asset: "TS005", date: "2026-12-09", reason: "Thiết bị cần kiểm tra" },
];
const initialBookings = [
  { room: "LAB01", date: demoDate, start: "08:00", end: "10:00", purpose: "Thực hành hệ thống nhúng" },
  { room: "LAB01", date: demoDate, start: "13:30", end: "15:30", purpose: "Thử nghiệm cảm biến" },
  { room: "LAB02", date: demoDate, start: "09:00", end: "11:00", purpose: "Thực hành định tuyến" },
  { room: "LAB04", date: demoDate, start: "14:00", end: "16:30", purpose: "Kiểm tra cánh tay robot" },
  { room: "LAB08", date: demoDate, start: "10:00", end: "11:30", purpose: "Thực hành nhóm" },
];
const storageKey = "ck10-tv4-demo-v1";
const $ = (selector) => document.querySelector(selector);
const bookingForm = $("#booking-form");
const inventoryForm = $("#inventory-form");
const scanned = new Set();
const scheduleDate = $("#schedule-date");
const reportDate = $("#report-date");
const role = $("#role");
const camera = $("#camera");
const pageSize = 6;
let demoNetworkFailure = new URLSearchParams(location.search).get("kiem-thu") === "loi-mang";
const bookingFields = $("#booking-fields");
let assetPage = 0;
let currentPage = "dat-phong";
let pendingInventory;
let cameraStream;
let cameraFrame;
let cameraSession = 0;

function loadState() {
  const fallback = { bookings: initialBookings, reviewed: [], reminders: [], borrowed: [], inventory: [] };
  try {
    const stored = JSON.parse(localStorage.getItem(storageKey));
    if (stored && Array.isArray(stored.bookings) && Array.isArray(stored.reviewed) && Array.isArray(stored.reminders)) {
      return {
        ...stored,
        borrowed: Array.isArray(stored.borrowed) ? stored.borrowed : [],
        inventory: Array.isArray(stored.inventory) ? stored.inventory : [],
      };
    }
  } catch {
    return fallback;
  }
  return fallback;
}

const state = loadState();

function saveState() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(state));
    return true;
  } catch {
    return false;
  }
}

function showMessage(selector, message, error = false) {
  const element = $(selector);
  element.textContent = message;
  element.classList.toggle("error", error);
}

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function tableRow(values, header = false) {
  const row = element("tr");
  values.forEach((value, index) => {
    const cell = element(header && index === 0 ? "th" : "td");
    if (cell.tagName === "TH") cell.scope = "row";
    if (value instanceof Node) cell.append(value);
    else cell.textContent = value;
    row.append(cell);
  });
  return row;
}

function emptyRow(message, columns) {
  const row = tableRow([message]);
  row.firstChild.colSpan = columns;
  return row;
}

function fillRooms(select, placeholder) {
  if (placeholder) select.add(new Option(placeholder, ""));
  for (const [code, name] of rooms) select.add(new Option(`${code} · ${name}`, code));
}

function formatDate(date) {
  return date.split("-").reverse().join("/");
}

function getBookings(date) {
  return state.bookings.filter((booking) => booking.date === date);
}

function datesInWeek(date) {
  const monday = new Date(`${date}T00:00:00Z`);
  monday.setUTCDate(monday.getUTCDate() - (monday.getUTCDay() + 6) % 7);
  return Array.from({ length: 7 }, (_, index) => {
    const day = new Date(monday);
    day.setUTCDate(day.getUTCDate() + index);
    return day.toISOString().slice(0, 10);
  });
}

function timeText(value) {
  return `${String(Math.floor(value / 60)).padStart(2, "0")}:${String(value % 60).padStart(2, "0")}`;
}

function selectRoomForBooking(code) {
  if (bookingFields.disabled) return;
  bookingForm.elements.room.value = code;
  bookingForm.elements.date.value = scheduleDate.value;
  showMessage("#booking-status", "");
  renderBookingSuggestions();
  bookingForm.elements.start.focus();
}

function renderBookingSuggestions() {
  const room = bookingForm.elements.room.value;
  const date = bookingForm.elements.date.value;
  $("#booking-suggestions").hidden = !room || !date;
  if (!room || !date) return;
  const bookings = getBookings(date).filter((booking) => booking.room === room);
  const options = [];
  for (let start = 8 * 60; start < 18 * 60; start += 60) {
    const end = start + 60;
    if (bookings.some((booking) => start < minutes(booking.end) && end > minutes(booking.start))) continue;
    options.push([timeText(start), timeText(end)]);
    if (options.length === 3) break;
  }
  const buttons = options.map(([start, end]) => {
    const button = element("button", `${start}–${end}`);
    button.type = "button";
    button.addEventListener("click", () => {
      bookingForm.elements.start.value = start;
      bookingForm.elements.end.value = end;
      showMessage("#booking-status", "");
      bookingForm.elements.purpose.focus();
    });
    return button;
  });
  $("#booking-slots").replaceChildren(...(buttons.length ? buttons : [element("span", "Không còn khung nguyên giờ trong ngày.")]));
}

function scheduleTimeline(bookings) {
  const track = element("div", undefined, "timeline");
  if (!bookings.length) track.append(element("span", "Chưa có lịch", "timeline-empty"));
  for (const booking of bookings) {
    const slot = element("span", `${booking.start}–${booking.end} · ${booking.purpose}`, "timeline-slot");
    slot.title = slot.textContent;
    const left = (minutes(booking.start) - 480) / 6;
    const width = (minutes(booking.end) - minutes(booking.start)) / 6;
    slot.style.setProperty("--slot-left", `${left}%`);
    slot.style.setProperty("--slot-width", `${width}%`);
    track.append(slot);
  }
  return track;
}

function renderSchedule() {
  const weekView = $("#schedule-mode").value === "week";
  const dates = weekView ? datesInWeek(scheduleDate.value) : [scheduleDate.value];
  const bookings = dates.flatMap(getBookings);
  const bookedRooms = new Set(bookings.map((booking) => booking.room));
  const period = weekView ? `${formatDate(dates[0])} – ${formatDate(dates.at(-1))}` : formatDate(dates[0]);
  const label = weekView ? "tuần" : "ngày";
  const metrics = [
    ["Phòng thí nghiệm", rooms.length],
    [`Lượt đặt trong ${label}`, bookings.length],
    [`Phòng chưa có lịch trong ${label}`, rooms.length - bookedRooms.size],
  ].map(([name, value]) => {
    const metric = element("div");
    metric.append(element("dt", name), element("dd", value));
    return metric;
  });
  $("#schedule-metrics").replaceChildren(...metrics);
  $("#schedule-summary").textContent = period;
  const header = element("tr");
  const makeHeading = (title) => {
    const cell = element("th", title);
    cell.scope = "col";
    header.append(cell);
    return cell;
  };
  makeHeading("Phòng");
  if (weekView) {
    for (const date of dates) makeHeading(formatDate(date).slice(0, 5));
  } else {
    const timelineHeading = makeHeading();
    const axis = element("div", undefined, "timeline-axis");
    for (const time of ["08:00", "10:00", "12:00", "14:00", "16:00", "18:00"]) axis.append(element("span", time));
    timelineHeading.setAttribute("aria-label", "Lịch từ 08:00 đến 18:00");
    timelineHeading.append(axis);
  }
  $("#schedule-header").replaceChildren(header);
  $("#schedule").closest("table").classList.toggle("schedule-week", weekView);
  $("#schedule").closest("table").classList.toggle("schedule-day", !weekView);
  const roomFilter = $("#schedule-room").value;
  const rows = rooms.filter(([code]) => !roomFilter || code === roomFilter).map(([code, name]) => {
    const roomLabel = element("div");
    const button = element("button", code, "room-pick");
    button.type = "button";
    button.setAttribute("aria-label", `Chọn phòng ${code}`);
    button.addEventListener("click", () => selectRoomForBooking(code));
    roomLabel.append(button, element("small", name));
    const dayCells = dates.map((date) => {
      const daily = bookings.filter((booking) => booking.room === code && booking.date === date);
      daily.sort((a, b) => a.start.localeCompare(b.start));
      if (!weekView) return scheduleTimeline(daily);
      const times = element("div");
      for (const booking of daily) {
        const time = `${booking.start}–${booking.end}`;
        const slot = element("span", time, "slot");
        slot.title = booking.purpose;
        times.append(slot);
      }
      if (!daily.length) times.textContent = "—";
      return times;
    });
    return tableRow([roomLabel, ...dayCells], true);
  });
  $("#schedule").replaceChildren(...rows);
}

function bookingError(booking) {
  if (booking.start >= booking.end) {
    return "Giờ kết thúc phải sau giờ bắt đầu.";
  }
  if (booking.start < "08:00" || booking.end > "18:00") {
    return "Chọn khung giờ trong khoảng 08:00–18:00 của bản mô phỏng.";
  }
  const overlaps = getBookings(booking.date).some((existing) =>
    existing.room === booking.room && booking.start < existing.end && booking.end > existing.start);
  return overlaps ? "Phòng đã có lịch trong khung giờ này. Hãy chọn giờ hoặc phòng khác." : "";
}

function addBooking(booking) {
  state.bookings.push(booking);
  const saved = saveState();
  scheduleDate.value = booking.date;
  bookingForm.elements.date.value = booking.date;
  renderSchedule();
  renderBookingSuggestions();
  renderReport();
  return saved;
}

async function requestDemoBooking(booking) {
  await new Promise((resolve) => setTimeout(resolve, 450));
  if (demoNetworkFailure) {
    demoNetworkFailure = false;
    return { message: "Mất kết nối (mô phỏng). Thông tin đã nhập vẫn được giữ. Bạn có thể gửi lại." };
  }
  const conflict = bookingError(booking);
  if (conflict) return { message: conflict };
  return { saved: addBooking(booking) };
}

async function submitBooking(event) {
  event.preventDefault();
  if (bookingFields.disabled) return;
  const booking = Object.fromEntries(new FormData(bookingForm));
  booking.purpose = booking.purpose.trim();
  if (!booking.purpose) {
    showMessage("#booking-status", "Nhập mục đích sử dụng.", true);
    bookingForm.elements.purpose.focus();
    return;
  }
  const error = bookingError(booking);
  if (error) {
    showMessage("#booking-status", error, true);
    return;
  }
  const submit = $("#booking-submit");
  bookingFields.disabled = true;
  bookingForm.setAttribute("aria-busy", "true");
  submit.textContent = "Đang gửi…";
  showMessage("#booking-status", "Đang gửi yêu cầu đặt phòng.");
  try {
    const result = await requestDemoBooking(booking);
    if (result.message) {
      showMessage("#booking-status", result.message, true);
      return;
    }
    bookingForm.elements.purpose.value = "";
    showMessage("#booking-status", `Đã đặt ${booking.room} trong bản mô phỏng.${result.saved ? "" : " Trình duyệt chỉ giữ lịch đến khi tải lại."}`);
  } finally {
    bookingFields.disabled = false;
    bookingForm.removeAttribute("aria-busy");
    submit.textContent = "Đặt phòng";
  }
}

function assetCondition(asset) {
  return state.borrowed.includes(asset.code) ? "Đang mượn" : asset.condition;
}

function showQr(asset) {
  $("#qr-image").src = `qr/${asset.code}.png`;
  $("#qr-image").alt = `Mã QR của ${asset.code}`;
  $("#qr-code").textContent = asset.code;
  $("#qr-caption").textContent = asset.name;
  $("#qr-room").textContent = asset.room;
  $("#qr-condition").textContent = assetCondition(asset);
  $("#qr-dialog").showModal();
  $("#qr-title").focus({ preventScroll: true });
}

function renderAssets() {
  const query = $("#asset-search").value.trim().toLocaleLowerCase("vi");
  const room = $("#asset-room").value;
  const condition = $("#asset-condition").value;
  const filtered = assets.filter((asset) =>
    `${asset.code} ${asset.name}`.toLocaleLowerCase("vi").includes(query) &&
    (!room || asset.room === room) && (!condition || assetCondition(asset) === condition));
  assetPage = Math.min(assetPage, Math.max(0, Math.ceil(filtered.length / pageSize) - 1));
  const start = assetPage * pageSize;
  const rows = filtered.slice(start, start + pageSize).map((asset) => {
    const button = element("button", "Xem QR");
    button.type = "button";
    button.setAttribute("aria-label", `Xem mã QR ${asset.code}`);
    button.addEventListener("click", () => showQr(asset));
    return tableRow([asset.code, asset.name, asset.room, assetCondition(asset), button]);
  });
  $("#assets").replaceChildren(...(rows.length ? rows : [emptyRow("Không tìm thấy tài sản.", 5)]));
  $("#asset-count").textContent = filtered.length ? `${start + 1}–${start + rows.length} / ${filtered.length} tài sản` : "0 tài sản";
  $("#asset-prev").disabled = assetPage === 0;
  $("#asset-next").disabled = start + pageSize >= filtered.length;
}

function renderScanned() {
  pendingInventory = undefined;
  $("#save-inventory").disabled = true;
  const controls = [...scanned].map((code) => {
    const button = element("button", `${code} ×`);
    button.type = "button";
    button.setAttribute("aria-label", `Bỏ mã ${code}`);
    button.addEventListener("click", () => {
      scanned.delete(code);
      renderScanned();
    });
    return button;
  });
  $("#scan-list").replaceChildren(...controls);
  $("#inventory-result").replaceChildren();
  $("#reconcile").disabled = !scanned.size;
}

function addCode(value) {
  const code = value.trim().toUpperCase();
  if (!/^[A-Z0-9-]{1,48}$/.test(code)) {
    showMessage("#inventory-status", "Mã tài sản chỉ gồm chữ, số hoặc gạch ngang.", true);
    return false;
  }
  if (scanned.has(code)) return false;
  scanned.add(code);
  renderScanned();
  showMessage("#inventory-status", `Đã ghi nhận ${scanned.size} mã.`);
  return true;
}

function reconcile() {
  const room = $("#inventory-room").value;
  const expected = assets.filter((asset) => asset.room === room).map((asset) => asset.code);
  const checked = [...scanned];
  const found = expected.filter((code) => scanned.has(code));
  const missing = expected.filter((code) => !scanned.has(code));
  const outside = checked.filter((code) => !expected.includes(code));
  const misplaced = outside.filter((code) => assets.some((asset) => asset.code === code));
  const unexpected = outside.filter((code) => !misplaced.includes(code));
  pendingInventory = { room, found: found.length, missing: missing.length, misplaced: misplaced.length, unexpected: unexpected.length };
  $("#save-inventory").disabled = false;
  const results = [["Đúng vị trí", found], ["Thiếu", missing], ["Sai vị trí", misplaced], ["Ngoài danh mục", unexpected]];
  $("#inventory-result").replaceChildren(...results.map(([label, codes]) => {
    const card = element("div");
    card.append(element("strong", `${label} (${codes.length})`), element("p", codes.join(", ") || "Không có"));
    return card;
  }));
}

function renderInventoryHistory() {
  const formatter = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });
  const rows = [...state.inventory].reverse().map((item) => tableRow([
    formatter.format(new Date(item.date)), item.room, item.found, item.missing, item.misplaced, item.unexpected,
  ]));
  $("#inventory-history-rows").replaceChildren(...(rows.length ? rows : [emptyRow("Chưa lưu lượt kiểm kê nào.", 6)]));
}

function saveInventory() {
  if (!pendingInventory) return;
  state.inventory.push({ ...pendingInventory, date: new Date().toISOString() });
  pendingInventory = undefined;
  $("#save-inventory").disabled = true;
  const saved = saveState();
  renderInventoryHistory();
  showMessage("#inventory-status", saved ? "Đã lưu vào lịch sử kiểm kê mô phỏng." : "Kết quả chỉ giữ đến khi tải lại.");
}

function stopCamera() {
  cameraSession += 1;
  cancelAnimationFrame(cameraFrame);
  cameraStream?.getTracks().forEach((track) => track.stop());
  cameraStream = undefined;
  camera.srcObject = null;
  $("#camera-panel").hidden = true;
  $("#camera-start").disabled = false;
}

function qrReader() {
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true });
  return (source, width, height) => {
    if (!width || !height) return undefined;
    const scale = Math.min(1, 800 / Math.max(width, height));
    const frameWidth = Math.max(1, Math.round(width * scale));
    const frameHeight = Math.max(1, Math.round(height * scale));
    if (canvas.width !== frameWidth) canvas.width = frameWidth;
    if (canvas.height !== frameHeight) canvas.height = frameHeight;
    context.drawImage(source, 0, 0, canvas.width, canvas.height);
    const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
    return window.jsQR(data, canvas.width, canvas.height, { inversionAttempts: "dontInvert" })?.data;
  };
}

async function readQrPhoto(event) {
  const input = event.target;
  const file = input.files[0];
  input.value = "";
  if (!file) return;
  const room = $("#inventory-room").value;
  const button = $("#qr-photo-start");
  button.disabled = true;
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    if (currentPage !== "tai-san" || $("#inventory").hidden || $("#inventory-room").value !== room) return;
    const code = qrReader()(image, image.naturalWidth, image.naturalHeight);
    if (!code) {
      showMessage("#inventory-status", "Không tìm thấy QR trong ảnh. Chọn ảnh rõ, có trọn mã QR.", true);
    } else if (scanned.has(code.trim().toUpperCase())) {
      showMessage("#inventory-status", "Mã này đã có trong lượt kiểm kê.");
    } else {
      addCode(code);
    }
  } catch {
    showMessage("#inventory-status", "Không đọc được ảnh. Hãy chọn lại ảnh hoặc nhập mã.", true);
  } finally {
    URL.revokeObjectURL(url);
    button.disabled = false;
  }
}

async function startCamera() {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    showMessage("#inventory-status", "Trang này chưa truy cập được camera. Hãy mở LabDesk qua HTTPS trên điện thoại hoặc chọn ảnh QR.", true);
    return;
  }
  if (typeof window.jsQR !== "function") {
    showMessage("#inventory-status", "Thiếu bộ đọc QR. Hãy tải lại trang hoặc nhập mã tài sản.", true);
    return;
  }
  const session = ++cameraSession;
  $("#camera-start").disabled = true;
  showMessage("#inventory-status", "Đang mở camera…");
  try {
    const readQr = qrReader();
    const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } } });
    if (session !== cameraSession) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    cameraStream = stream;
    camera.srcObject = stream;
    $("#camera-panel").hidden = false;
    await camera.play();
    if (session !== cameraSession) return;
    showMessage("#inventory-status", "Đưa mã QR vào khung camera.");
    let lastRead = 0;
    function readFrame(now) {
      if (session !== cameraSession) return;
      try {
        if (now - lastRead > 260 && camera.readyState >= 2) {
          lastRead = now;
          const code = readQr(camera, camera.videoWidth, camera.videoHeight);
          if (code) addCode(code);
        }
        cameraFrame = requestAnimationFrame(readFrame);
      } catch {
        if (session !== cameraSession) return;
        stopCamera();
        showMessage("#inventory-status", "Không đọc được hình từ camera. Bạn có thể chọn ảnh QR hoặc nhập mã.", true);
      }
    }
    cameraFrame = requestAnimationFrame(readFrame);
  } catch (error) {
    if (session !== cameraSession) return;
    stopCamera();
    const messages = {
      NotAllowedError: "Chưa có quyền camera. Hãy cho phép trong trình duyệt hoặc chọn ảnh QR.",
      NotFoundError: "Không tìm thấy camera trên thiết bị. Bạn có thể chọn ảnh QR.",
      NotReadableError: "Camera đang bận hoặc không mở được. Hãy đóng ứng dụng đang dùng camera hoặc chọn ảnh QR.",
    };
    showMessage("#inventory-status", messages[error.name] || "Không mở được camera. Bạn có thể chọn ảnh QR hoặc nhập mã.", true);
  }
}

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
  const bookings = getBookings(reportDate.value);
  const totalMinutes = 10 * 60;
  $("#report-definition").textContent = `Ngày ${formatDate(reportDate.value)} · n = ${rooms.length} phòng. Tỷ lệ = số phút đã đặt / 600 phút mở cửa (08:00–18:00).`;
  const chartNodes = [];
  for (const [code] of rooms) {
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
  const lowUse = assets.filter((asset) => assetCondition(asset) === "Sẵn sàng" && asset.loans <= 1);
  $("#transfers").replaceChildren(...lowUse.map((asset) => tableRow([asset.name, asset.room, String(asset.loans)])));
}

function appendMessage(author, text, isPerson = false) {
  const message = element("div", undefined, isPerson ? "chat-message person" : "chat-message");
  message.append(element("strong", author), element("p", text));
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
  confirm.addEventListener("click", () => {
    const result = confirmAction();
    status.textContent = result.message;
    status.classList.toggle("error", !result.ok);
    confirm.disabled = cancel.disabled = true;
    $("#assistant-message").focus();
  });
  cancel.addEventListener("click", () => {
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
