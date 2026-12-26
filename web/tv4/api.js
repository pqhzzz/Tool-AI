"use strict";

let apiToken = "";
let assetRequest = 0;
const labClock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

function labStamp(value = new Date()) {
  const parts = Object.fromEntries(labClock.formatToParts(new Date(value)).map(({ type, value }) => [type, value]));
  return { date: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` };
}

class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function apiRequest(path, { body, auth = true, token = apiToken, blob = false } = {}) {
  if (auth && !token) throw new ApiError(401, "Vui lòng đăng nhập trước.");
  const headers = {};
  if (auth) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers, body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Mất kết nối với backend. Kiểm tra FastAPI rồi thử lại.");
  }
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const messages = {
      401: "Token thiếu, hết hiệu lực hoặc không hợp lệ. Hãy kết nối lại.",
      403: "Tài khoản không có quyền thực hiện thao tác này.",
      422: "Dữ liệu gửi lên không hợp lệ. Hãy kiểm tra thông tin đã nhập.",
    };
    if (response.status === 401 && auth) throw new ApiError(401, messages[401]);
    throw new ApiError(response.status, typeof error.detail === "string" ? error.detail :
      (messages[response.status] || `Máy chủ trả lỗi ${response.status}.`));
  }
  return blob ? response.blob() : response.json();
}

function apiBooking(row) {
  const start = labStamp(row.start);
  const end = labStamp(row.end);
  return {
    id: row.booking_id, room: row.room_id, date: start.date, start: start.time,
    endDate: end.date, end: end.time, purpose: "Lượt đặt của bạn",
  };
}

function replaceApiBookings(rows) {
  $("#change-room").open = false;
  state.bookings = rows.map(apiBooking);
  renderSchedule();
}

async function refreshApiBookings() {
  replaceApiBookings(await apiRequest("/api/bookings"));
  return refreshAvailability();
}

async function loadApiRooms() {
  const rows = await apiRequest("/api/rooms", { auth: false });
  rooms = rows.map(({ room_id: id, capacity }) => [id, `${capacity} chỗ`]);
  fillRoomSelectors();
  renderSchedule();
}

async function loadApiAssets() {
  const request = ++assetRequest;
  showMessage("#asset-status", "Đang tải danh mục tài sản…");
  try {
    const pageLimit = 200;
    const rows = [];
    for (let offset = 0; ; offset += pageLimit) {
      const batch = await apiRequest(`/api/assets?limit=${pageLimit}&offset=${offset}`);
      if (request !== assetRequest) return;
      rows.push(...batch);
      if (batch.length < pageLimit) break;
    }
    const labels = { available: "Sẵn sàng", maintenance: "Bảo trì", borrowed: "Đang mượn" };
    assets = rows.map((row) => ({
      code: row.asset_id, name: row.category, room: row.room_id,
      condition: row.is_borrowed ? labels.borrowed : (labels[row.status] || row.status),
    }));
    renderAssets();
    showMessage("#asset-status", "");
    return true;
  } catch (error) {
    if (request === assetRequest) showMessage("#asset-status", error.message, true);
    return false;
  }
}

async function connectApi(event) {
  event.preventDefault();
  const form = event.target;
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  showMessage("#api-status", "Đang xác thực với backend…");
  try {
    const token = form.id === "api-login" ? $("#api-token").value.trim() :
      (await apiRequest("/api/auth/login", { auth: false, body: Object.fromEntries(new FormData(form)) })).token;
    const [profile, bookings] = await Promise.all([
      apiRequest("/api/auth/me", { token }), apiRequest("/api/bookings", { token }),
    ]);
    apiToken = token;
    for (const example of document.querySelectorAll("#assistant-examples [data-staff]")) {
      example.hidden = !["specialist", "admin"].includes(profile.role);
    }
    $("#workspace-user").textContent = profile.username;
    $("#workspace-role").textContent = { admin: "Quản trị viên", specialist: "Chuyên viên tài sản", member: "Thành viên" }[profile.role];
    $("#workspace-profile").hidden = false;
    form.reset();
    $("#account-login").hidden = $("#token-access").hidden = true;
    role.value = { admin: "van-phong", specialist: "chuyen-vien" }[profile.role] || "nguoi-dung";
    $("#api-logout").hidden = false;
    replaceApiBookings(bookings);
    showMessage("#api-status", `Đã đăng nhập: ${profile.username}.`);
    if (!rooms.length) await loadApiRooms().catch(error => showMessage("#booking-status", error.message, true));
    openPage();

  } catch (error) {
    showMessage("#api-status", error.message, true);
  } finally {
    button.disabled = false;
  }
}

function setupApiMode() {
  setupRoomChange();
  $("#toggle-password").addEventListener("click", (event) => {
    const password = $("#login-password");
    const show = password.type === "password";
    password.type = show ? "text" : "password";
    event.currentTarget.setAttribute("aria-pressed", show);
    event.currentTarget.setAttribute("aria-label", show ? "Ẩn mật khẩu" : "Hiện mật khẩu");
  });
  $("#mode-text").textContent = "Đang dùng backend";
  $("#role-label").textContent = "Vai trò";
  role.disabled = true;
  role.value = "nguoi-dung";
  role.querySelector('[value="van-phong"]').textContent = "Quản trị viên";
  $("#booking-intro").textContent = "Xem lịch bận chung theo ngày hoặc tuần. Khung giờ hiển thị theo giờ Việt Nam.";
  showMessage("#availability-status", "Đăng nhập để xem lịch bận chung.");
  $("#booking-purpose").hidden = true;
  bookingForm.elements.purpose.required = false;
  $("#history-scope").hidden = false;
  showMessage("#inventory-history-status", "Đăng nhập để xem lịch sử kiểm kê.");
  inventoryForm.elements.code.placeholder = "Ví dụ: TS0001";
  $("#report-intro").textContent = "Lịch phòng theo ngày và lượt mượn trong 30 ngày tính đến ngày chọn.";
  $("#api-login").addEventListener("submit", connectApi);
  $("#account-login").addEventListener("submit", connectApi);
  $("#api-logout").addEventListener("click", async () => {
    try {
      await apiRequest("/api/auth/logout", { body: {} });
      location.reload();
    } catch (error) {
      showMessage("#logout-status", error.message, true);
    }
  });
  showMessage("#api-status", "Đăng nhập để sử dụng LabDesk.");

}
