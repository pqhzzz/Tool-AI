"use strict";

const liveMode = location.pathname.startsWith("/labdesk/") &&
  location.protocol !== "file:" && document.getElementById("api-access") !== null;
const demoDate = "2026-12-07";
const demoRooms = [
  ["LAB01", "Hệ thống nhúng"],
  ["LAB02", "Mạng máy tính"],
  ["LAB03", "Điện tử"],
  ["LAB04", "Robot"],
  ["LAB05", "Trí tuệ nhân tạo"],
  ["LAB06", "Đo lường"],
  ["LAB07", "Thiết kế số"],
  ["LAB08", "Thực hành chung"],
];
const demoAssets = [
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
let rooms = liveMode ? [] : demoRooms;
let assets = liveMode ? [] : demoAssets;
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

const state = liveMode ? { bookings: [], borrowed: [], inventory: [] } : loadState();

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
  const selected = select.value;
  select.replaceChildren();
  if (placeholder) select.add(new Option(placeholder, ""));
  for (const [code, name] of rooms) select.add(new Option(`${code} · ${name}`, code));
  if (rooms.some(([code]) => code === selected)) select.value = selected;
}

function formatDate(date) {
  return date.split("-").reverse().join("/");
}

function getBookings(date) {
  return bookingsOnDate(state.bookings, date);
}

function bookingsOnDate(bookings, date) {
  return bookings.filter((booking) => booking.date <= date && (booking.endDate || booking.date) >= date)
    .map((booking) => ({
      ...booking,
      start: booking.date === date ? booking.start : "00:00",
      end: (booking.endDate || booking.date) === date ? booking.end : "24:00",
    })).filter((booking) => booking.start < booking.end);
}
