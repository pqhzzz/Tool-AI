"use strict";

let apiInventory;
let inventoryBusy = false;
let historyRequest = 0;

async function loadApiInventoryHistory(reset = true) {
  const request = ++historyRequest;
  const more = $("#inventory-history-more");
  const limit = 25;
  const offset = reset ? 0 : state.inventory.length;
  more.disabled = true;
  showMessage("#inventory-history-status", "Đang tải lịch sử kiểm kê…");
  try {
    const rows = await apiRequest(`/api/inventory?limit=${limit}&offset=${offset}`);
    if (request !== historyRequest) return;
    const entries = rows.map((row) => ({
      date: row.completed_at, room: row.room_id, found: row.found,
      missing: row.missing, borrowed: row.borrowed, misplaced: row.misplaced, extra: row.extra, unexpected: "—",
    }));
    state.inventory = reset ? entries : [...state.inventory, ...entries];
    $("#inventory-history-actions").hidden = rows.length < limit;
    renderInventoryHistory();
    showMessage("#inventory-history-status", "");
  } catch (error) {
    if (request !== historyRequest) return;
    showMessage("#inventory-history-status", `Không tải được lịch sử. ${error.message}`, true);
  } finally {
    if (request === historyRequest) more.disabled = false;
  }
}

function inventoryControls() {
  const locked = inventoryBusy || Boolean(apiInventory);
  for (const control of inventoryForm.elements) control.disabled = locked;
  for (const button of $("#scan-list").querySelectorAll("button")) button.disabled = locked;
  $("#reconcile").disabled = inventoryBusy || !scanned.size || Boolean(apiInventory?.complete);
  $("#save-inventory").disabled = inventoryBusy || !apiInventory?.summary || apiInventory.complete;
  $("#new-inventory").hidden = !apiInventory?.complete;
}

function inventorySummary(summary) {
  const misplaced = summary.wrong_room.map((row) => row.asset_id);
  const extra = summary.extra_asset_ids ?? [];
  const missing = summary.missing_asset_ids;
  const unexpected = [...apiInventory.unknown];
  const discrepancies = new Set([...misplaced, ...extra]);
  const found = [...apiInventory.sent].filter((code) => !discrepancies.has(code));
  renderInventoryResults([
    ["Đúng vị trí", found], ["Thiếu", missing], ["Sai vị trí", misplaced], ["Tài sản dư", extra],
    ["Đang cho mượn", summary.borrowed_asset_ids ?? []],
    ["Ngoài danh mục (ghi nhận tại UI)", unexpected],
  ]);
}

async function reconcileApiInventory() {
  if (inventoryBusy || apiInventory?.complete || !scanned.size) return;
  if (!apiToken) {
    showMessage("#inventory-status", "Kết nối bằng token trước khi gửi phiên kiểm kê.", true);
    return;
  }
  stopCamera();
  inventoryBusy = true;
  inventoryControls();
  showMessage("#inventory-status", "Đang gửi dữ liệu kiểm kê…");
  try {
    if (!apiInventory) {
      const room = $("#inventory-room").value;
      const { session_id: id } = await apiRequest("/api/inventory", { body: { room_id: room } });
      apiInventory = { id, room, sent: new Set(), unknown: new Set(), complete: false };
    }
    const path = `/api/inventory/${encodeURIComponent(apiInventory.id)}`;
    for (const code of scanned) {
      if (apiInventory.sent.has(code) || apiInventory.unknown.has(code)) continue;
      try {
        await apiRequest(`${path}/scans`, { body: { asset_id: code, scanned_room: apiInventory.room } });
      } catch (error) {
        if (error.status === 404) {
          apiInventory.unknown.add(code);
          continue;
        }
        if (error.status !== 409 || (await apiRequest(path)).status !== "open") throw error;
      }
      apiInventory.sent.add(code);
    }
    apiInventory.summary = await apiRequest(path);
    inventorySummary(apiInventory.summary);
    showMessage("#inventory-status", "Đã đối chiếu trên máy chủ. Bấm Lưu kết quả để hoàn tất phiên.");
  } catch (error) {
    showMessage("#inventory-status", error.message, true);
  } finally {
    inventoryBusy = false;
    inventoryControls();
  }
}

async function saveApiInventory() {
  if (inventoryBusy || !apiInventory?.summary || apiInventory.complete) return;
  inventoryBusy = true;
  inventoryControls();
  showMessage("#inventory-status", "Đang hoàn tất phiên kiểm kê…");
  const path = `/api/inventory/${encodeURIComponent(apiInventory.id)}`;
  try {
    let summary;
    try {
      summary = await apiRequest(`${path}/complete`, { body: {} });
    } catch (error) {
      if (error.status !== 409) throw error;
      summary = await apiRequest(path);
      if (summary.status !== "completed") throw error;
    }
    inventorySummary(summary);
    apiInventory.complete = true;
    void loadApiInventoryHistory();
    showMessage("#inventory-status", `Đã hoàn tất phiên ${apiInventory.id} trên máy chủ.`);
  } catch (error) {
    showMessage("#inventory-status", error.message, true);
  } finally {
    inventoryBusy = false;
    inventoryControls();
  }
}

function resetApiInventory() {
  apiInventory = undefined;
  scanned.clear();
  renderScanned();
  inventoryControls();
  showMessage("#inventory-status", "Đã bắt đầu danh sách kiểm kê mới.");
}
