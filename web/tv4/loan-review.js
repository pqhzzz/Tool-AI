"use strict";

const requestLabels = { pending: "Chờ duyệt", approved: "Đã duyệt", rejected: "Từ chối" };

async function showRequests(review) {
  const list = $(review ? "#review-requests" : "#my-requests");
  try {
    const rows = await apiRequest("/api/loan-requests/" + (review ? "pending" : "mine"));
    const items = rows.map(row => {
      const item = document.createElement("li");
      item.textContent = `#${row.request_id} · ${row.owner} · ${row.asset_id} · ${optionalDate(row.borrowed)} – ${optionalDate(row.due)} · ${requestLabels[row.status]}`;
      if (review && row.owner === $("#workspace-user").textContent) item.append(" · Cần quản trị viên khác duyệt");
      else if (review) {
        for (const decision of ["approved", "rejected"]) {
          const button = element("button", decision === "approved" ? "Duyệt" : "Từ chối");
          button.type = "button";
          button.onclick = async () => {
            for (const control of item.querySelectorAll("button")) control.disabled = true;
            try {
              await apiRequest(`/api/loan-requests/${row.request_id}/${decision}`, { body: {} });
              showMessage("#review-status", `#${row.request_id}: ${requestLabels[decision]}.`);
            } catch (error) {
              showMessage("#review-status", error.message, true);
            }
            await showRequests(true);
          };
          item.append(" ", button);
        }
      }
      return item;
    });
    list.replaceChildren(...(items.length ? items : [element("li", "Không có yêu cầu.")]));
  } catch (error) {
    list.textContent = error.message;
  }
}

document.querySelector("#refresh-requests").onclick = () => showRequests(true);
document.querySelector("#new-account").onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    const account = await apiRequest("/api/auth/accounts", { body: Object.fromEntries(new FormData(form)) });
    form.reset();
    showMessage("#account-status", `Đã tạo tài khoản ${account.username}.`);
  } catch (error) {
    showMessage("#account-status", error.message, true);
  } finally {
    button.disabled = false;
  }
};
