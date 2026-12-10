"use strict";

let workspaceSlots = [];
let workspaceDate = "";
let workspaceLoaded = false;
let workspaceRequest = 0;

function workspaceBookingLink(roomId) {
  const link = document.createElement("a");
  link.href = "#dat-phong";
  link.textContent = "Đặt phòng";
  link.addEventListener("click", () => {
    bookingForm.elements.room.value = roomId;
    renderBookingSuggestions();
  });
  return link;
}

function renderWorkspace() {
  const now = Date.now();
  const busy = new Set(workspaceSlots.filter(slot => Date.parse(slot.start) <= now && now < Date.parse(slot.end)).map(slot => slot.room_id));
  const query = $("#room-search").value.trim().toLowerCase();
  const filter = $("#room-filter").value;
  const rows = rooms.filter(([id]) => id.toLowerCase().includes(query) &&
    (!filter || (busy.has(id) ? "busy" : "free") === filter));
  $("#room-total").textContent = rooms.length;
  $("#room-free").textContent = workspaceLoaded ? rooms.filter(([id]) => !busy.has(id)).length : "—";
  $("#room-busy").textContent = workspaceLoaded ? rooms.filter(([id]) => busy.has(id)).length : "—";
  $("#room-count").textContent = rooms.length + " phòng";
  const table = $("#workspace-rooms");
  table.replaceChildren();
  for (const [id, capacity] of rows) {
    const row = table.insertRow();
    const icon = document.createElement("img");
    icon.src = "labspace-assets/1-imgBiuTngRoom1.svg";
    icon.alt = "";
    row.insertCell().append(icon, id);
    row.insertCell().textContent = capacity;
    const status = document.createElement("span");
    status.className = busy.has(id) ? "room-state busy" : "room-state";
    status.textContent = workspaceLoaded ? (busy.has(id) ? "Đang sử dụng" : "Đang trống") : "Chưa xác định";
    row.insertCell().append(status);
    row.insertCell().append(workspaceBookingLink(id));
  }
  $("#today-date").textContent = new Intl.DateTimeFormat("vi-VN", {
    dateStyle: "full", timeZone: "Asia/Ho_Chi_Minh",
  }).format(new Date());
  $("#today-count").textContent = workspaceLoaded ? workspaceSlots.length + " lượt đặt phòng" : "Chưa có dữ liệu lịch";
  const today = $("#today-bookings");
  today.replaceChildren();
  for (const slot of workspaceSlots) {
    const item = document.createElement("li");
    const time = document.createElement("time");
    time.dateTime = slot.start;
    time.textContent = labStamp(slot.start).time + " – " + labStamp(slot.end).time;
    const title = document.createElement("strong");
    title.textContent = slot.room_id;
    item.append(time, title);
    today.append(item);
  }
  if (workspaceLoaded) $("#workspace-status").textContent = rows.length ? "Hiển thị " + rows.length + " / " + rooms.length + " phòng" : "Không tìm thấy phòng phù hợp.";
}

async function loadWorkspace() {
  const request = ++workspaceRequest;
  const date = labStamp().date;
  if (workspaceDate !== date) workspaceSlots = [];
  workspaceDate = date;
  workspaceLoaded = false;
  renderWorkspace();
  if (!liveMode) {
    workspaceLoaded = true;
    workspaceSlots = state.bookings.filter(booking => booking.date === date).map(booking => ({
      room_id: booking.room,
      start: booking.date + "T" + booking.start + ":00+07:00",
      end: (booking.endDate || booking.date) + "T" + booking.end + ":00+07:00",
    }));
    renderWorkspace();
    return;
  }
  $("#workspace-status").textContent = "Đang tải lịch sử dụng…";
  try {
    if (!rooms.length) await loadApiRooms();
    const slots = await apiRequest("/api/rooms/busy?from_date=" + date + "&to_date=" + date);
    if (request !== workspaceRequest) return;
    workspaceSlots = slots;
    workspaceLoaded = true;
    renderWorkspace();
  } catch (error) {
    if (request === workspaceRequest) showMessage("#workspace-status", error.message, true);
  }
}

for (const selector of ["#room-search", "#room-filter"]) {
  document.querySelector(selector).addEventListener("input", renderWorkspace);
}
