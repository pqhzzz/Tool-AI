"use strict";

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
