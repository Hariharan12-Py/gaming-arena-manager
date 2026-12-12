"use strict";

const grid = document.querySelector("#station-grid");
const notice = document.querySelector("#notice");
const dialog = document.querySelector("#station-dialog");
const form = document.querySelector("#station-form");
const saveButton = document.querySelector("#save-button");
const platformFilter = document.querySelector("#platform-filter");
let stations = [];
let editId = null;

function notify(message, isError = false) {
  notice.textContent = message;
  notice.classList.toggle("error", isError);
  notice.hidden = false;
}
function button(text, action, isDanger = false) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = text;
  if (isDanger) b.classList.add("danger");
  b.addEventListener("click", action);
  return b;
}
async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {"Content-Type":"application/json", ...(options.headers || {})}
  });
  let data = null;
  try { data = await response.json(); } catch (_) { /* no JSON body */ }
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Request failed";
    throw new Error(detail + " (HTTP " + response.status + ")");
  }
  return data;
}
function render() {
  for (const [id, count] of [
    ["total-count", stations.length],
    ["active-count", stations.filter(s => s.operational_status === "ACTIVE").length],
    ["maintenance-count", stations.filter(s => s.operational_status === "MAINTENANCE").length],
    ["retired-count", stations.filter(s => s.operational_status === "RETIRED").length],
  ]) document.getElementById(id).textContent = count;

  grid.replaceChildren();
  const visible = stations.filter(s => !platformFilter.value || s.platform === platformFilter.value);
  if (!visible.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No stations found. Click Add station to create one.";
    grid.append(empty);
    return;
  }
  for (const station of visible) {
    const card = document.createElement("article");
    card.className = "station-card";
    const top = document.createElement("div");
    top.className = "card-top";
    const icon = document.createElement("span");
    icon.className = "platform-icon";
    icon.textContent = station.platform === "PC" ? "🖥️" : station.platform === "XBOX" ? "🕹️" : "🎮";
    const pill = document.createElement("span");
    pill.className = "pill";
    pill.classList.add(station.operational_status);
    pill.textContent = station.operational_status === "ACTIVE" ? "Operational" : station.operational_status === "MAINTENANCE" ? "Maintenance" : "Retired";
    top.append(icon, pill);
    const heading = document.createElement("h3");
    heading.textContent = station.display_name;
    const code = document.createElement("p");
    code.className = "station-code";
    code.textContent = station.station_code + " · " + station.platform;
    const actions = document.createElement("div");
    actions.className = "card-actions";
    if (station.operational_status !== "RETIRED") {
      actions.append(button("Edit", () => openDialog(station)));
      const next = station.operational_status === "ACTIVE" ? "MAINTENANCE" : "ACTIVE";
      actions.append(button(next === "ACTIVE" ? "Mark operational" : "Maintenance", () => updateStatus(station, next)));
      actions.append(button("Retire", () => retire(station), true));
    }
    card.append(top, heading, code, actions);
    grid.append(card);
  }
}
async function refresh() {
  try {
    stations = await api("/api/stations");
    document.querySelector("#server-status").textContent = "● Local server connected";
    document.querySelector("#server-status").className = "server-status online";
    render();
  } catch (error) {
    document.querySelector("#server-status").textContent = "● Cannot reach server";
    document.querySelector("#server-status").className = "server-status offline";
    notify(error.message, true);
    grid.replaceChildren();
  }
}
function openDialog(station = null) {
  editId = station?.id ?? null;
  form.reset();
  document.querySelector("#dialog-title").textContent = editId === null ? "Add station" : "Edit station";
  form.elements.station_code.disabled = editId !== null;
  form.elements.platform.disabled = editId !== null;
  form.querySelector(".create-only").hidden = editId !== null;
  form.elements.station_code.parentElement.hidden = editId !== null;
  if (station) {
    form.elements.station_code.value = station.station_code;
    form.elements.display_name.value = station.display_name;
    form.elements.platform.value = station.platform;
  }
  dialog.showModal();
}
async function updateStatus(station, next) {
  try {
    await api("/api/stations/" + station.id, {
      method: "PATCH",
      body: JSON.stringify({operational_status: next})
    });
    notify(station.station_code + " updated.");
    await refresh();
  } catch (error) { notify(error.message, true); }
}
async function retire(station) {
  if (!window.confirm("Retire " + station.station_code + "? This action can't be undone using the current API.")) return;
  try {
    await api("/api/stations/" + station.id + "/retire", {method:"POST"});
    notify(station.station_code + " retired.");
    await refresh();
  } catch (error) { notify(error.message, true); }
}
form.addEventListener("submit", async event => {
  event.preventDefault();
  saveButton.disabled = true;
  try {
    const payload = editId === null
      ? {station_code: form.elements.station_code.value.trim(), display_name: form.elements.display_name.value.trim(), platform: form.elements.platform.value}
      : {display_name: form.elements.display_name.value.trim()};
    if (!payload.display_name || (editId === null && !payload.station_code)) throw new Error("Station code and name cannot be blank");
    await api(editId === null ? "/api/stations" : "/api/stations/" + editId, {
      method: editId === null ? "POST" : "PATCH",
      body: JSON.stringify(payload)
    });
    dialog.close();
    notify(editId === null ? "Station added successfully." : "Station updated successfully.");
    await refresh();
  } catch (error) { notify(error.message, true); }
  finally { saveButton.disabled = false; }
});
document.querySelector("#add-button").addEventListener("click", () => openDialog());
document.querySelector("#close-dialog").addEventListener("click", () => dialog.close());
document.querySelector("#cancel-dialog").addEventListener("click", () => dialog.close());
document.querySelector("#refresh-button").addEventListener("click", refresh);
platformFilter.addEventListener("change", render);
refresh();


// Development monitor: server owns all prepaid timing and warning states.
// This polls, never subtracts time locally or auto-ends a console session.
let alertPolling = false;
const alertGrid = document.querySelector("#prepaid-alert-grid");
const alertStatus = document.querySelector("#alert-status");

async function refreshPrepaidAlerts() {
  if (alertPolling || document.hidden) return;
  alertPolling = true;
  try {
    const sessions = await api("/api/sessions/active");
    const snapshots = await Promise.all(sessions.map(async session => {
      // Existing active-sessions endpoint includes postpaid too.
      // A 409 means no purchased time and should not be displayed here.
      const response = await fetch("/api/sessions/" + session.session_id + "/remaining", {cache: "no-store"});
      if (response.status === 409 || response.status === 404) return null;
      if (!response.ok) throw new Error("Balance refresh failed (HTTP " + response.status + ")");
      return response.json();
    }));
    const prepaid = snapshots.filter(Boolean);
    alertGrid.replaceChildren();
    alertStatus.textContent = prepaid.length
      ? "Monitoring " + prepaid.length + " prepaid session(s) · updated from server"
      : "No active prepaid sessions";
    for (const balance of prepaid) {
      const card = document.createElement("article");
      const state = balance.alert_state;
      card.className = "alert-card " + state;
      const head = document.createElement("div");
      head.className = "alert-card-head";
      const title = document.createElement("strong");
      title.textContent = balance.station_code + " · Session #" + balance.session_id;
      const flag = document.createElement("span");
      flag.className = "alert-label";
      flag.textContent = balance.status === "PAUSED" ? "PAUSED" :
        state === "EXPIRED" ? "EXPIRED" :
        balance.warning_level === "ONE_MINUTE" ? "1 MIN LEFT" :
        state === "EXPIRING_SOON" ? "5 MIN WARNING" : "PLAYING";
      head.append(title, flag);
      const countdown = document.createElement("p");
      countdown.className = "alert-countdown";
      const seconds = balance.overtime_seconds > 0 ? balance.overtime_seconds : balance.remaining_seconds;
      countdown.textContent = (balance.overtime_seconds > 0 ? "Overtime + " : "Remaining ") +
        String(Math.floor(seconds / 3600)).padStart(2, "0") + ":" +
        String(Math.floor((seconds % 3600) / 60)).padStart(2, "0") + ":" +
        String(seconds % 60).padStart(2, "0");
      const detail = document.createElement("small");
      detail.textContent = "Purchased ₹" + balance.prepaid_amount +
        " · " + (balance.status === "PAUSED" ? "Timer paused" :
        state === "EXPIRED" ? "Ask staff to end or extend the session" : "Server-calculated balance");
      card.append(head, countdown, detail);
      alertGrid.append(card);
    }
  } catch (error) {
    alertStatus.textContent = "Prepaid alerts unavailable: " + error.message;
    alertGrid.replaceChildren();
  } finally {
    alertPolling = false;
  }
}
refreshPrepaidAlerts();
setInterval(refreshPrepaidAlerts, 15000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refreshPrepaidAlerts();
});
