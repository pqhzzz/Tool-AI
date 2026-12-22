"use strict";

function assetCondition(asset) {
  return !liveMode && state.borrowed.includes(asset.code) ? "Đang mượn" : asset.condition;
}

let qrObjectUrl;
let qrRequest = 0;

async function showQr(asset) {
  const request = ++qrRequest;
  const image = $("#qr-image");
  const print = $("#print-qr");
  const dialog = $("#qr-dialog");
  image.removeAttribute("src");
  $("#qr-image").alt = `Mã QR của ${asset.code}`;
  $("#qr-code").textContent = asset.code;
  $("#qr-caption").textContent = asset.name;
  $("#qr-room").textContent = asset.room;
  $("#qr-condition").textContent = assetCondition(asset);
  print.disabled = liveMode;
  image.hidden = liveMode;
  showMessage("#qr-status", liveMode ? "Đang tải tem QR…" : "");
  dialog.showModal();
  $("#qr-title").focus({ preventScroll: true });
  if (!liveMode) {
    image.src = `qr/${asset.code}.png`;
    return;
  }
  try {
    const blob = await apiRequest(`/api/assets/${encodeURIComponent(asset.code)}/qr`, { blob: true });
    if (!dialog.open || request !== qrRequest) return;
    qrObjectUrl = URL.createObjectURL(blob);
    image.src = qrObjectUrl;
    await image.decode();
    if (!dialog.open || request !== qrRequest) return;
    image.hidden = false;
    print.disabled = false;
    showMessage("#qr-status", "");
  } catch (error) {
    if (dialog.open && request === qrRequest) showMessage("#qr-status", error.message, true);
  }
}

function releaseQr() {
  qrRequest += 1;
  if (qrObjectUrl) URL.revokeObjectURL(qrObjectUrl);
  qrObjectUrl = undefined;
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
  const empty = liveMode && !apiToken ? "Kết nối bằng token để xem danh mục." : "Không tìm thấy tài sản.";
  $("#assets").replaceChildren(...(rows.length ? rows : [emptyRow(empty, 5)]));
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
  const borrowed = assets.filter((asset) => asset.room === room && !scanned.has(asset.code) &&
    assetCondition(asset) === "Đang mượn").map((asset) => asset.code);
  const missing = expected.filter((code) => !scanned.has(code) && !borrowed.includes(code));
  const outside = checked.filter((code) => !expected.includes(code));
  const extra = outside.filter((code) => assets.some((asset) => asset.code === code));
  const unexpected = outside.filter((code) => !extra.includes(code));
  pendingInventory = { room, found: found.length, missing: missing.length, borrowed: borrowed.length, misplaced: 0, extra: extra.length, unexpected: unexpected.length };
  $("#save-inventory").disabled = false;
  renderInventoryResults([["Đúng vị trí", found], ["Thiếu", missing], ["Đang cho mượn", borrowed], ["Sai vị trí", []], ["Tài sản dư", extra], ["Ngoài danh mục", unexpected]]);
}

function renderInventoryResults(results) {
  $("#inventory-result").replaceChildren(...results.map(([label, codes]) => {
    const card = element("div");
    card.append(element("strong", `${label} (${codes.length})`), element("p", codes.join(", ") || "Không có"));
    return card;
  }));
}

function renderInventoryHistory() {
  const formatter = new Intl.DateTimeFormat("vi-VN", {
    dateStyle: "short", timeStyle: "short", ...(liveMode && { timeZone: "Asia/Ho_Chi_Minh" }),
  });
  const entries = liveMode ? state.inventory : [...state.inventory].reverse();
  const rows = entries.map((item) => tableRow([
    formatter.format(new Date(item.date)), item.room, item.found, item.missing, item.borrowed ?? "—", item.misplaced, item.extra ?? "—", item.unexpected,
  ]));
  $("#inventory-history-rows").replaceChildren(...(rows.length ? rows : [emptyRow("Chưa lưu lượt kiểm kê nào.", 8)]));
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
