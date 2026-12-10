"use strict";

function bookingError(booking) {
  if (new Date(`${booking.date}T${booking.start}:00+07:00`).getTime() <= Date.now()) {
    return "Giờ bắt đầu đặt phòng phải ở tương lai.";
  }
  if (booking.start >= booking.end) {
    return "Giờ kết thúc phải sau giờ bắt đầu.";
  }
  if (!liveMode && (booking.start < "08:00" || booking.end > "18:00")) {
    return "Chọn khung giờ trong khoảng 08:00–18:00 của bản mô phỏng.";
  }
  const overlaps = getBookings(booking.date).some((existing) =>
    existing.room === booking.room && booking.start < existing.end && booking.end > existing.start);
  return overlaps ? "Phòng đã có lịch trong khung giờ này. Hãy chọn giờ hoặc phòng khác." : "";
}

function addBooking(booking) {
  state.bookings.push(booking);
  const saved = liveMode || saveState();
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

async function requestApiBooking(booking) {
  const { booking_id: id } = await apiRequest("/api/bookings", {
    body: {
      room_id: booking.room,
      start: `${booking.date}T${booking.start}:00+07:00`,
      end: `${booking.date}T${booking.end}:00+07:00`,
    },
  });
  addBooking({ ...booking, id, purpose: "Lượt đặt của bạn" });
  void refreshAvailability();
}

async function submitBooking(event) {
  event.preventDefault();
  if (bookingFields.disabled) return;
  const booking = Object.fromEntries(new FormData(bookingForm));
  booking.purpose = booking.purpose.trim();
  if (!liveMode && !booking.purpose) {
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
    if (liveMode) {
      await requestApiBooking(booking);
      showMessage("#booking-status", `Đã đặt ${booking.room} trên hệ thống.`);
      return;
    }
    const result = await requestDemoBooking(booking);
    if (result.message) {
      showMessage("#booking-status", result.message, true);
      return;
    }
    bookingForm.elements.purpose.value = "";
    showMessage("#booking-status", `Đã đặt ${booking.room} trong bản mô phỏng.${result.saved ? "" : " Trình duyệt chỉ giữ lịch đến khi tải lại."}`);
  } catch (error) {
    showMessage("#booking-status", error.message, true);
    if (error.status === 409) void refreshAvailability();
  } finally {
    bookingFields.disabled = false;
    bookingForm.removeAttribute("aria-busy");
    submit.textContent = "Đặt phòng";
  }
}
