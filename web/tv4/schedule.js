"use strict";

let availability = new Map();
let availabilityRequest = 0;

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

function scheduleDates() {
  return $("#schedule-mode").value === "week" ? datesInWeek(scheduleDate.value) : [scheduleDate.value];
}

function scheduleBookings(date) {
  return liveMode ? availability.get(date) || [] : getBookings(date);
}

function updateSchedule() {
  if (liveMode && apiToken) {
    void refreshAvailability();
    return;
  }
  renderSchedule();
  renderBookingSuggestions();
}

async function refreshAvailability() {
  const request = ++availabilityRequest;
  const dates = scheduleDates();
  const formDate = bookingForm.elements.date.value;
  const ranges = [dates];
  if (formDate && !dates.includes(formDate)) ranges.push([formDate]);
  availability = new Map();
  showMessage("#availability-status", "Đang tải lịch bận chung…");
  renderSchedule();
  renderBookingSuggestions();
  try {
    const batches = await Promise.all(ranges.map((range) => {
      const query = new URLSearchParams({ from_date: range[0], to_date: range.at(-1) });
      return apiRequest(`/api/rooms/busy?${query}`);
    }));
    if (request !== availabilityRequest) return;
    for (const [index, range] of ranges.entries()) {
      const slots = batches[index].map((row) => ({
        ...apiBooking(row), purpose: "Đã có lịch", slotKey: `${row.room_id}/${row.start}/${row.end}`,
      }));
      for (const date of range) availability.set(date, bookingsOnDate(slots, date));
    }
    showMessage("#availability-status", "");
  } catch (error) {
    if (request !== availabilityRequest) return;
    showMessage("#availability-status", `Không tải được lịch bận. ${error.message}`, true);
    return false;
  }
  renderSchedule();
  renderBookingSuggestions();
  return true;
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
  const ready = room && date && (!liveMode || availability.has(date));
  $("#booking-suggestions").hidden = !ready;
  if (!ready) return;
  const bookings = scheduleBookings(date).filter((booking) => booking.room === room);
  const options = [];
  for (let start = 8 * 60; start < 18 * 60; start += 60) {
    if (Date.parse(`${date}T${timeText(start)}:00+07:00`) <= Date.now()) continue;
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
      (liveMode ? bookingForm.elements.start : bookingForm.elements.purpose).focus();
    });
    return button;
  });
  $("#booking-slots").replaceChildren(...(buttons.length ? buttons : [element("span", "Không còn khung nguyên giờ trong ngày.")]));
}

function scheduleTimeline(bookings, loaded) {
  const track = element("div", undefined, "timeline");
  const emptyLabel = loaded ? "Chưa có lịch" : "Chưa có dữ liệu lịch";
  if (!bookings.length) track.append(element("span", emptyLabel, "timeline-empty"));
  const firstMinute = liveMode ? 0 : 480;
  const minutesPerPercent = liveMode ? 14.4 : 6;
  for (const booking of bookings) {
    const slot = element("span", `${booking.start}–${booking.end} · ${booking.purpose}`, "timeline-slot");
    slot.title = slot.textContent;
    const left = (minutes(booking.start) - firstMinute) / minutesPerPercent;
    const width = (minutes(booking.end) - minutes(booking.start)) / minutesPerPercent;
    slot.style.setProperty("--slot-left", `${left}%`);
    slot.style.setProperty("--slot-width", `${width}%`);
    track.append(slot);
  }
  return track;
}

function renderSchedule() {
  const weekView = $("#schedule-mode").value === "week";
  const dates = scheduleDates();
  const bookings = dates.flatMap(scheduleBookings);
  const loaded = !liveMode || dates.every((date) => availability.has(date));
  const bookedRooms = new Set(bookings.map((booking) => booking.room));
  const period = weekView ? `${formatDate(dates[0])} – ${formatDate(dates.at(-1))}` : formatDate(dates[0]);
  const label = weekView ? "tuần" : "ngày";
  const metrics = [
    ["Phòng thí nghiệm", rooms.length],
    [`Lượt đặt trong ${label}`, loaded ? (liveMode ? new Set(bookings.map((booking) => booking.slotKey)).size : bookings.length) : "—"],
    [`Phòng chưa có lịch trong ${label}`, loaded ? rooms.length - bookedRooms.size : "—"],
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
    const times = liveMode ? ["00:00", "06:00", "12:00", "18:00", "24:00"] :
      ["08:00", "10:00", "12:00", "14:00", "16:00", "18:00"];
    for (const time of times) axis.append(element("span", time));
    timelineHeading.setAttribute("aria-label", `Lịch từ ${times[0]} đến ${times.at(-1)}`);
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
      const daily = scheduleBookings(date).filter((booking) => booking.room === code);
      daily.sort((a, b) => a.start.localeCompare(b.start));
      if (!weekView) return scheduleTimeline(daily, loaded);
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
