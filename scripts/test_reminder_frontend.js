// node scripts/test_reminder_frontend.js
"use strict";
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

function setup(result, failRefresh = false) {
  const calls = [], nodes = new Map();
  const $ = (id) => {
    if (!nodes.has(id)) nodes.set(id, {
      value: "all", textContent: "", disabled: false, hidden: true,
      replaceChildren() {}, scrollIntoView() {}, classList: { toggle() {} },
    });
    return nodes.get(id);
  };
  const context = vm.createContext({
    $, labStamp: () => ({ date: "2026-12-21", time: "09:05" }),
    showMessage(id, text, error) { Object.assign($(id), { textContent: text, error }); },
    emptyRow() {}, tableRow() {}, formatDate: d => d,
    async apiRequest(path, options) {
      calls.push({ path, options });
      if (path === "/api/reminders/run") {
        if (result instanceof Error) throw result;
        return result;
      }
      if (failRefresh) throw new Error("Mất kết nối");
      return path.includes("pending") ? [{ loan_id: 1 }] : [];
    },
  });
  vm.runInContext(readFileSync("web/tv4/operations-api.js", "utf8"), context);
  return { $, run: context.runApiReminders, calls, button: $("#run-reminders"), status: $("#reminder-result") };
}

test("phản hồi ngay, chống bấm trùng và hiện số nhắc chờ gửi", async () => {
  const ui = setup({ overdue_loans: 1, reminders_created: 1, exceptions_created: 1 });
  const running = ui.run();
  assert.equal(ui.button.disabled, true);
  assert.match(ui.status.textContent, /Đang/);
  await Promise.all([running, ui.run()]);
  assert.equal(ui.calls.filter(c => c.path.endsWith("/run")).length, 1);
  assert.equal(ui.calls[0].options.body.as_of, "2026-12-21");
  assert.match(ui.status.textContent, /1 nhắc trả/);
  assert.match(ui.$("#view-pending").textContent, /1/);
  assert.equal(ui.button.disabled, false);
});

test("phân biệt đã có nhắc với không có phiếu quá hạn", async () => {
  for (const count of [0, 21]) {
    const ui = setup({ overdue_loans: count, reminders_created: 0, exceptions_created: 0 });
    await ui.run();
    assert.match(ui.status.textContent, count ? /21 phiếu quá hạn đã có nhắc/ : /Không có phiếu.*quá hạn/);
  }
});

test("phân biệt lỗi tạo với đã tạo nhưng tải lại thất bại", async () => {
  const failed = setup(new Error("Không có quyền"));
  await failed.run();
  assert.equal(failed.status.error, true);
  assert.match(failed.status.textContent, /Không có quyền/);
  assert.equal(failed.button.disabled, false);
  const saved = setup({ overdue_loans: 2, reminders_created: 1, exceptions_created: 1 }, true);
  await saved.run();
  assert.match(saved.status.textContent, /1 nhắc trả/);
  assert.match(saved.status.textContent, /Chưa tải lại/);
  assert.equal(saved.status.error, true);
});
