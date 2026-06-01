// HotelOS dashboard client: opens an authenticated WebSocket and renders every
// live snapshot pushed by the server in real time (no manual refresh).
"use strict";

let socket = null;

const els = {
  token: document.getElementById("token"),
  connect: document.getElementById("connect"),
  status: document.getElementById("status"),
  rooms: document.getElementById("rooms"),
  orders: document.getElementById("orders"),
  issues: document.getElementById("issues"),
};

// Human labels for the numeric urgency priority (1 = most urgent).
const PRIORITY_LABELS = { 1: "critical", 2: "high", 3: "normal", 4: "low" };

function setStatus(text, online) {
  els.status.textContent = text;
  els.status.className = "status " + (online ? "on" : "off");
}

function connect() {
  const token = els.token.value.trim();
  if (!token) {
    setStatus("token required", false);
    return;
  }
  if (socket) {
    socket.close();
  }
  const url = `ws://${location.host}/ws?token=${encodeURIComponent(token)}`;
  socket = new WebSocket(url);
  socket.onopen = () => setStatus("connected", true);
  socket.onclose = () => setStatus("disconnected", false);
  socket.onerror = () => setStatus("connection error", false);
  socket.onmessage = (event) => render(JSON.parse(event.data));
}

function render(state) {
  renderRooms(state.rooms || [], indexGuests(state.guests || []));
  renderOrders(state.orders || []);
  renderIssues(state.issues || []);
}

// Build a room_no -> guest display name map for quick lookup.
function indexGuests(guests) {
  const map = {};
  guests.forEach((g) => {
    map[g.room_no] = g.display_name || "";
  });
  return map;
}

function renderRooms(rooms, guestByRoom) {
  els.rooms.innerHTML = "";
  rooms.forEach((room) => {
    const card = document.createElement("div");
    card.className = `room ${room.status}`;
    const guest = room.status === "occupied" ? guestByRoom[room.room_no] : "";
    card.innerHTML = `
      <div class="room-no">${room.room_no}</div>
      <div class="room-type">${room.room_type}</div>
      <div class="room-status">${room.status}</div>
      <div class="room-guest">${guest ? "👤 " + guest : ""}</div>`;
    els.rooms.appendChild(card);
  });
}

function renderOrders(orders) {
  els.orders.innerHTML = "";
  if (!orders.length) {
    els.orders.innerHTML = '<li class="empty">No active orders</li>';
    return;
  }
  orders.forEach((order) => {
    const li = document.createElement("li");
    li.innerHTML =
      `<span class="tag">${order.order_id}</span> room ${order.room_no} — ` +
      `${(order.items || []).join(", ")} ` +
      `<span class="badge ${order.status}">${order.status}</span>`;
    els.orders.appendChild(li);
  });
}

function renderIssues(issues) {
  els.issues.innerHTML = "";
  if (!issues.length) {
    els.issues.innerHTML = '<li class="empty">No open issues</li>';
    return;
  }
  issues.forEach((issue) => {
    const label = PRIORITY_LABELS[issue.priority] || issue.urgency;
    const tech = issue.technician ? ` · ${issue.technician}` : " · unassigned";
    const li = document.createElement("li");
    li.innerHTML =
      `<span class="tag">${issue.issue_id}</span> room ${issue.room_no} ` +
      `<span class="prio prio-${issue.priority}">${label}</span> ` +
      `<span class="badge ${issue.status}">${issue.status}</span>${tech}`;
    els.issues.appendChild(li);
  });
}

els.connect.addEventListener("click", connect);
els.token.addEventListener("keydown", (e) => {
  if (e.key === "Enter") connect();
});
