// HotelOS dashboard client — vanilla JS, no external libraries.
//
// Connects to the dashboard WebSocket with a token, renders the initial
// snapshot, then applies live updates in real time. Each message is an envelope
//   { "type": "snapshot" | "update", "state": { rooms, orders, issues, stats } }
// "snapshot" arrives once on connect; "update" arrives on every change and
// briefly highlights the cards that differ from the previous render.
"use strict";

// ---- metadata describing how each domain value is shown -------------------
const STATUS = {
  clean: { label: "Clean", cls: "clean" },
  occupied: { label: "Occupied", cls: "occupied" },
  dirty: { label: "Dirty", cls: "dirty" },
  cleaning: { label: "Cleaning", cls: "cleaning" },
  maintenance: { label: "Maintenance", cls: "maintenance" },
};

const URGENCY = {
  critical: { label: "Critical", cls: "crit" },
  high: { label: "High", cls: "high" },
  normal: { label: "Normal", cls: "normal" },
  low: { label: "Low", cls: "low" },
};

const ORDER_STEPS = ["received", "preparing", "delivering", "delivered"];

const STAT_CARDS = [
  { key: "total_rooms", label: "Total Rooms", cls: "total" },
  { key: "occupied", label: "Occupied", cls: "occupied" },
  { key: "available", label: "Available", cls: "clean" },
  { key: "dirty_or_cleaning", label: "Dirty + Cleaning", cls: "dirty" },
  { key: "open_issues", label: "Open Issues", cls: "warn" },
  { key: "active_orders", label: "Active Orders", cls: "info" },
];

const MAX_BACKOFF_MS = 15000;

// ---- DOM handles ----------------------------------------------------------
const el = {
  pill: document.getElementById("pill"),
  token: document.getElementById("token"),
  connect: document.getElementById("connect"),
  stats: document.getElementById("stats"),
  rooms: document.getElementById("rooms"),
  legend: document.getElementById("legend"),
  orders: document.getElementById("orders"),
  issues: document.getElementById("issues"),
  toast: document.getElementById("toast"),
};

// ---- connection state -----------------------------------------------------
let socket = null;
let token = "";
let backoff = 1000;
let reconnectTimer = null;
const prev = { rooms: {}, orders: {}, issues: {} };

// ---- small helpers --------------------------------------------------------
function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

function cap(value) {
  const s = String(value);
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function relTime(iso) {
  if (!iso) return "—";
  const sec = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (sec < 60) return "hozirgina";
  const min = Math.floor(sec / 60);
  if (min < 60) return min + " daqiqa oldin";
  const hr = Math.floor(min / 60);
  if (hr < 24) return hr + " soat oldin";
  return Math.floor(hr / 24) + " kun oldin";
}

function setPill(cls, text) {
  el.pill.className = "pill " + cls;
  el.pill.textContent = text;
}

let toastTimer = null;
function toast(message) {
  el.toast.textContent = message;
  el.toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.toast.classList.remove("show"), 3500);
}

// ---- connection lifecycle -------------------------------------------------
function connect() {
  token = el.token.value.trim();
  if (!token) {
    toast("Iltimos, API tokenni kiriting.");
    setPill("off", "Disconnected");
    return;
  }
  backoff = 1000;
  openSocket();
}

function openSocket() {
  clearTimeout(reconnectTimer);
  if (socket) {
    socket._replaced = true; // ignore the close event from the old socket
    try {
      socket.close();
    } catch (e) {
      /* already closing */
    }
  }
  setPill("connecting", "Connecting…");
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const url = `${scheme}://${location.host}/ws?token=${encodeURIComponent(token)}`;
  const ws = new WebSocket(url);
  socket = ws;
  let opened = false;

  ws.onopen = () => {
    opened = true;
    backoff = 1000;
    setPill("on", "Connected");
  };
  ws.onmessage = (event) => handleMessage(event.data);
  ws.onclose = () => {
    if (ws._replaced) return;
    setPill("off", "Disconnected");
    if (!opened) toast("Ulanib bo'lmadi — token yoki serverni tekshiring.");
    scheduleReconnect();
  };
  ws.onerror = () => {
    /* the close handler runs next and drives reconnection */
  };
}

function scheduleReconnect() {
  if (!token) return;
  const secs = Math.round(backoff / 1000);
  setPill("off", `Reconnecting in ${secs}s…`);
  reconnectTimer = setTimeout(openSocket, backoff);
  backoff = Math.min(backoff * 2, MAX_BACKOFF_MS);
}

function handleMessage(raw) {
  let msg;
  try {
    msg = JSON.parse(raw);
  } catch (e) {
    return;
  }
  if (!msg || !msg.state) return;
  render(msg.state, msg.type === "update");
}

// ---- rendering ------------------------------------------------------------
function render(state, highlight) {
  renderStats(state.stats || {});
  renderRooms(state.rooms || [], highlight);
  renderOrders(state.orders || [], highlight);
  renderIssues(state.issues || [], highlight);
}

function renderStats(stats) {
  el.stats.innerHTML = STAT_CARDS.map(
    (c) =>
      `<div class="stat stat-${c.cls}">` +
      `<div class="stat-num">${stats[c.key] ?? 0}</div>` +
      `<div class="stat-label">${c.label}</div></div>`
  ).join("");
}

function renderRooms(rooms, highlight) {
  const next = {};
  el.rooms.innerHTML = "";
  rooms.forEach((r) => {
    const sig = JSON.stringify(r);
    next[r.room_no] = sig;
    const changed = highlight && prev.rooms[r.room_no] && prev.rooms[r.room_no] !== sig;
    const meta = STATUS[r.status] || { label: r.status, cls: "maintenance" };
    const sub =
      r.status === "occupied" && r.guest_name
        ? `<div class="room-guest">👤 ${esc(r.guest_name)}</div>`
        : `<div class="room-sub">🧹 ${relTime(r.last_cleaned_at)}</div>`;
    const lift = r.near_elevator ? " · 🛗" : "";
    const card = document.createElement("div");
    card.className = `room s-${r.status}${changed ? " flash" : ""}`;
    card.innerHTML =
      `<div class="room-top"><span class="room-no">${r.room_no}</span>` +
      `<span class="badge badge-${meta.cls}">${meta.label}</span></div>` +
      `<div class="room-meta">${cap(r.room_type)} · ${r.floor}-floor${lift}</div>${sub}`;
    el.rooms.appendChild(card);
  });
  prev.rooms = next;
}

function renderOrders(orders, highlight) {
  if (!orders.length) {
    el.orders.innerHTML = '<div class="empty">No active orders</div>';
    prev.orders = {};
    return;
  }
  const next = {};
  el.orders.innerHTML = "";
  orders.forEach((o) => {
    const sig = JSON.stringify(o);
    next[o.order_id] = sig;
    const changed = highlight && prev.orders[o.order_id] && prev.orders[o.order_id] !== sig;
    const idx = ORDER_STEPS.indexOf(o.status);
    const steps = ORDER_STEPS.map(
      (st, i) =>
        `<span class="step${i <= idx ? " done" : ""}${i === idx ? " current" : ""}">${cap(st)}</span>`
    ).join('<span class="step-sep"></span>');
    const total = Number(o.total || 0).toFixed(2);
    const card = document.createElement("div");
    card.className = `order${changed ? " flash" : ""}`;
    card.innerHTML =
      `<div class="order-top"><span class="tag">${esc(o.order_id)}</span>` +
      `<span class="muted">Room ${o.room_no}</span>` +
      `<span class="order-total">$${total}</span></div>` +
      `<div class="order-items">${o.items.map(esc).join(", ")}</div>` +
      `<div class="steps">${steps}</div>`;
    el.orders.appendChild(card);
  });
  prev.orders = next;
}

function renderIssues(issues, highlight) {
  if (!issues.length) {
    el.issues.innerHTML = '<div class="empty">No open issues</div>';
    prev.issues = {};
    return;
  }
  const next = {};
  el.issues.innerHTML = "";
  issues.forEach((i) => {
    const sig = JSON.stringify(i);
    next[i.issue_id] = sig;
    const changed = highlight && prev.issues[i.issue_id] && prev.issues[i.issue_id] !== sig;
    const u = URGENCY[i.urgency] || { label: i.urgency, cls: "normal" };
    const tech = i.technician ? `🔧 ${esc(i.technician)}` : "unassigned";
    const card = document.createElement("div");
    card.className = `issue${changed ? " flash" : ""}`;
    card.innerHTML =
      `<span class="badge urg-${u.cls}">${u.label}</span>` +
      `<span class="tag">${esc(i.issue_id)}</span>` +
      `<span class="muted">Room ${i.room_no}</span>` +
      `<span class="issue-status">${cap(String(i.status).replace("_", " "))}</span>` +
      `<span class="issue-tech">${tech}</span>`;
    el.issues.appendChild(card);
  });
  prev.issues = next;
}

function renderLegend() {
  el.legend.innerHTML = Object.values(STATUS)
    .map((m) => `<span class="leg"><span class="dot dot-${m.cls}"></span>${m.label}</span>`)
    .join("");
}

// ---- bootstrap ------------------------------------------------------------
renderLegend();
el.connect.addEventListener("click", connect);
el.token.addEventListener("keydown", (e) => {
  if (e.key === "Enter") connect();
});
