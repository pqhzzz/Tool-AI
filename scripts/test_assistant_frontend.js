// Chạy từ thư mục gốc bằng node scripts/test_assistant_frontend.js.
"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

function node(tag, textContent, className) {
  return {
    tag, textContent, className, children: [], attributes: {}, disabled: false,
    append(...items) { this.children.push(...items); },
    remove() { this.removed = true; },
    focus() {},
    setAttribute(name, value) { this.attributes[name] = value; },
    removeAttribute(name) { delete this.attributes[name]; },
    addEventListener(type, listener) { this[type] = listener; },
    classList: new Set(),
  };
}

const proposal = {
  status: "proposed", token: "ticket", action: "create_booking",
  arguments: { room_id: "LAB01", start: "2027-12-08T01:00Z", end: "2027-12-08T03:00Z" },
};

function setup({ refresh = true, mode = "action" } = {}) {
  const submit = node("button");
  const form = node("form");
  form.querySelector = () => submit;
  const thread = node("div");
  const progress = node("p");
  const input = { ...node("input"), value: "" };
  const calls = [];
  const responses = [];
  const refreshed = [];
  const context = vm.createContext({
    crypto: require("node:crypto").webcrypto,
    $: (selector) => ({
      "#assistant-form": form, "#assistant-progress": progress, "#assistant-thread": thread,
      "#assistant-intent": { value: mode }, "#assistant-message": input,
    })[selector],
    element: (...args) => {
      const item = node(...args);
      item.classList.toggle = (name, on) => on ? item.classList.add(name) : item.classList.delete(name);
      return item;
    },
    formatDate: (date) => date,
    fetch: async (path, init) => {
      calls.push({ path, init });
      const [status, payload] = await responses.shift();
      return { ok: status < 400, status, json: async () => payload };
    },
  });
  for (const file of ["api", "assistant", "assistant-api"]) {
    vm.runInContext(readFileSync(`web/tv4/${file}.js`, "utf8"), context);
  }
  if (mode !== "lookup") vm.runInContext('apiToken = "user-token";', context);
  const loader = (name) => async () => { refreshed.push(name); return refresh; };
  Object.assign(context, {
    refreshApiBookings: loader("bookings"), loadApiLoans: loader("loans"), loadApiAssets: loader("assets"),
  });
  return {
    send: (text = "Đặt LAB01") => context.handleApiAssistant(text),
    last: () => thread.children.at(-1), calls, responses, refreshed, progress, form, submit, input,
  };
}

test("chế độ tự nhận biết phân biệt tra cứu với đề nghị mượn", async () => {
  const ui = setup({ mode: "auto" });
  ui.responses.push([200, { answer: "TS0004 ở LAB04", sources: [] }]);
  await ui.send("Mình muốn biết TS0004 đang ở phòng nào?");
  ui.responses.push([200, { status: "clarify", reason: "Bạn muốn mượn máy nào?" }]);
  await ui.send("Bạn cho mình mượn một chiếc máy chiếu nhé!");
  assert.deepEqual(ui.calls.map(({ path }) => path), ["/api/rag/ask", "/api/agent/propose"]);
});

test("đổi phòng đi vào hội thoại thay vì tra danh mục", async () => {
  for (const text of ["Đổi phòng", "Chuyển sang phòng LAB02", "Tôi muốn đặt phognf",
    "LAB03 và lớp tôi có khoảng 45 sinh viên", "LAB03 có đủ chỗ cho 45 người không?"]) {
    const ui = setup({ mode: "auto" });
    ui.responses.push([200, { status: "clarify", reason: "Bạn cần phòng vào ngày nào?" }]);
    await ui.send(text);
    assert.equal(ui.calls[0].path, "/api/agent/propose");
  }
});

test("chế độ tự nhận biết giữ mã phòng và mã máy trong hội thoại", async () => {
  const ui = setup({ mode: "auto" });
  for (const [question, reply] of [["Tôi muốn đặt phòng", "LAB02"], ["Cho mình mượn máy chiếu", "TS0004"]]) {
    ui.responses.push([200, { status: "clarify", reason: "Chọn mã" }], [200, proposal]);
    await ui.send(question);
    await ui.send(reply);
  }
  ui.responses.push([200, { status: "answered", reason: "LAB04 · 50 chỗ" }]);
  await ui.send("TS0004 ở phòng nào và phòng đó có bao nhiêu chỗ?");
  assert.equal(ui.calls.length, 5);
  assert.ok(ui.calls.every(({ path }) => path === "/api/agent/propose"));
});

test("tư vấn có nguồn và chọn phòng chỉ tạo đề xuất", async () => {
  const ui = setup({ mode: "auto" });
  ui.responses.push([200, { status: "answered", reason: "Còn trống", arguments: {
    sources: ["Lịch phòng"], options: [{ room_id: "LAB01", start: "08:00", end: "10:00" }],
  }}], [200, proposal]);
  await ui.send("Gợi ý phòng cho 35 người");
  const [, , source, choices] = ui.last().children;
  assert.match(source.textContent, /Lịch phòng/);
  await choices.children[0].click();
  assert.deepEqual(ui.calls.map(c => c.path), ["/api/agent/propose", "/api/agent/propose"]);
  assert.equal(choices.removed, true);
  assert.equal(ui.last().children[2].children[0].textContent, "Xác nhận");
});

test("RAG hiện nguồn có thể mở và dọn trạng thái đang tra cứu", async () => {
  const ui = setup({ mode: "lookup" });
  ui.responses.push([200, {
    answer: "Có 1 bản ghi phù hợp.", mode: "count",
    sources: [{ source: "rooms#LAB01", text: "Sức chứa 35 người." }],
  }]);
  const pending = ui.send();
  assert.match(ui.progress.textContent, /Đang tra cứu/);
  await pending;
  const source = ui.last().children[2];
  assert.equal(source.tag, "details");
  assert.equal(source.children[0].textContent, "Nguồn minh họa: rooms#LAB01");
  assert.equal(source.children[1].textContent, "Sức chứa 35 người.");
  assert.equal(ui.calls[0].init.headers.Authorization, undefined);
  assert.equal(ui.progress.textContent, "");
  assert.equal(ui.submit.disabled, false);
});

test("đang phân tích rồi chờ xác nhận, hủy không gửi yêu cầu ghi", async () => {
  const ui = setup();
  ui.responses.push([200, proposal]);
  const pending = ui.send();
  assert.match(ui.progress.textContent, /đang phân tích/);
  assert.equal(ui.form.attributes["aria-busy"], "true");
  await ui.send();
  await pending;
  const [, description, actions, status] = ui.last().children;
  assert.match(description.textContent, /LAB01.*08:00.*10:00/);
  assert.equal(status.textContent, "Chờ xác nhận.");
  const [confirm, cancel] = actions.children;
  cancel.click();
  await confirm.click();
  assert.equal(status.textContent, "Đã hủy yêu cầu.");
  assert.equal(ui.form.attributes["aria-busy"], undefined);
  assert.equal(ui.calls.length, 1);
  assert.deepEqual(ui.refreshed, []);
});

for (const scenario of [
  { name: "đặt thành công", status: 200, action: "create_booking", loads: ["bookings"], message: /Lịch đã được cập nhật/ },
  { name: "đổi phòng thành công", status: 200, action: "change_room", loads: ["bookings"], message: /Đổi phòng thành công/ },
  { name: "trùng lịch", status: 409, action: "create_booking", loads: [], message: /Phòng đã có lịch/ },
  { name: "mượn thành công", status: 200, action: "create_loan", loads: ["loans", "assets"], message: /phiếu mượn đã được cập nhật/ },
  { name: "trả thành công", status: 200, action: "return_loan", loads: ["loans", "assets"], message: /Trả thiết bị thành công/ },
  { name: "đã ghi nhưng tải lại thất bại", status: 200, action: "create_booking", loads: ["bookings"],
    refresh: false, message: /thành công.*Chưa tải lại/ },
  { name: "mất mạng lúc xác nhận", action: "create_booking", loads: [], message: /Mất kết nối khi xác nhận/ },
]) {
  test(scenario.name, async () => {
    const ui = setup({ refresh: scenario.refresh });
    ui.responses.push([200, { ...proposal, action: scenario.action,
      arguments: { ...proposal.arguments, asset_id: "TS0004", loan_id: "3" }, loan_days: 7 }]);
    await ui.send();
    const [, , actions, status] = ui.last().children;
    const [confirm, cancel] = actions.children;
    let resolve;
    ui.responses.push(new Promise((done, reject) => {
      resolve = () => scenario.status ? done([scenario.status, {
        action: scenario.action, id: 1, detail: "Phòng đã có lịch trong khoảng thời gian này.",
      }]) : reject(new Error("offline"));
    }));
    const pending = confirm.click();
    assert.equal(status.textContent, "Đang xác nhận…");
    assert.equal(confirm.disabled && cancel.disabled, true);
    await confirm.click();
    resolve();
    await pending;
    assert.match(status.textContent, scenario.message);
    assert.equal(status.classList.has("error"), scenario.status !== 200);
    assert.equal(ui.calls.filter(({ path }) => path === "/api/agent/confirm").length, 1);
    assert.deepEqual(ui.refreshed, scenario.loads);
  });
}

test("mô hình offline giữ yêu cầu để thử lại và gợi ý tra cứu", async () => {
  const ui = setup();
  ui.responses.push([200, { status: "unavailable", reason: "Ollama không khả dụng." }]);
  await ui.send();
  assert.match(ui.last().children[1].textContent, /Ollama không khả dụng.*tra cứu/);
  assert.equal(ui.input.value, "Đặt LAB01");
  assert.equal(ui.progress.textContent, "");
  assert.equal(ui.calls.length, 1);
});

test("lỗi xác thực khi gửi được hiển thị và giữ yêu cầu để thử lại", async () => {
  const ui = setup();
  ui.responses.push([401, { detail: "Unauthorized" }]);
  await ui.send();
  assert.match(ui.last().children[1].textContent, /Token thiếu, hết hiệu lực hoặc không hợp lệ/);
  assert.equal(ui.last().children[1].className, "message error");
  assert.equal(ui.input.value, "Đặt LAB01");
  assert.equal(ui.submit.disabled, false);
});
