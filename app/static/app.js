const $ = selector => document.querySelector(selector);
const canvas = $("#layoutCanvas");
const ctx = canvas.getContext("2d");

let zone = null;
let boxes = [];
let selectedBoxId = null;
let drag = null;
let activeImage = null;

async function api(path, options = {}) {
  const response = await fetch(path, options);
  let data = {};
  try { data = await response.json(); } catch {}
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function setStatus(message) {
  $("#statusMsg").textContent = message;
}

function cellRect(box) {
  const margin = 28;
  const top = 34;
  const cols = zone?.cols || 4;
  const rows = zone?.rows || 20;
  const cellWidth = (canvas.width - margin * 2) / cols;
  const cellHeight = (canvas.height - top - 16) / rows;
  return {
    x: margin + (box.col_start - 1) * cellWidth,
    y: top + (box.row_start - 1) * cellHeight,
    width: (box.col_end - box.col_start + 1) * cellWidth,
    height: (box.row_end - box.row_start + 1) * cellHeight,
  };
}

function drawLayout() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#dde5dc";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (activeImage) {
    ctx.globalAlpha = .42;
    const scale = Math.min(canvas.width / activeImage.width, canvas.height / activeImage.height);
    const width = activeImage.width * scale;
    const height = activeImage.height * scale;
    ctx.drawImage(activeImage, (canvas.width - width) / 2, (canvas.height - height) / 2, width, height);
    ctx.globalAlpha = 1;
  }

  const cols = zone?.cols || 4;
  const rows = zone?.rows || 20;
  ctx.strokeStyle = "#aebdad";
  ctx.lineWidth = 1;
  const margin = 28;
  const top = 34;
  const cellWidth = (canvas.width - margin * 2) / cols;
  const cellHeight = (canvas.height - top - 16) / rows;
  for (let col = 0; col <= cols; col++) {
    const x = margin + col * cellWidth;
    ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, canvas.height - 16); ctx.stroke();
  }
  for (let row = 0; row <= rows; row++) {
    const y = top + row * cellHeight;
    ctx.beginPath(); ctx.moveTo(margin, y); ctx.lineTo(canvas.width - margin, y); ctx.stroke();
  }

  for (const box of boxes) {
    const rect = cellRect(box);
    ctx.fillStyle = box.id === selectedBoxId ? "rgba(220,168,92,.55)" : "rgba(49,91,69,.42)";
    ctx.strokeStyle = box.id === selectedBoxId ? "#dca85c" : "#315b45";
    ctx.lineWidth = 3;
    ctx.fillRect(rect.x + 3, rect.y + 3, rect.width - 6, rect.height - 6);
    ctx.strokeRect(rect.x + 3, rect.y + 3, rect.width - 6, rect.height - 6);
    ctx.fillStyle = "#1f2925";
    ctx.font = "12px Arial";
    ctx.fillText(box.label || box.kind || "Shelf", rect.x + 8, rect.y + 18);
    ctx.fillStyle = "#dca85c";
    ctx.fillRect(rect.x + rect.width - 12, rect.y + rect.height - 12, 9, 9);
  }
}

function canvasPoint(event) {
  const rect = canvas.getBoundingClientRect();
  return {
    x: (event.clientX - rect.left) * (canvas.width / rect.width),
    y: (event.clientY - rect.top) * (canvas.height / rect.height),
  };
}

canvas.addEventListener("pointerdown", event => {
  if (!boxes.length) return;
  const point = canvasPoint(event);
  for (let i = boxes.length - 1; i >= 0; i--) {
    const rect = cellRect(boxes[i]);
    const handle = point.x >= rect.x + rect.width - 18 && point.y >= rect.y + rect.height - 18;
    if (point.x >= rect.x && point.x <= rect.x + rect.width && point.y >= rect.y && point.y <= rect.y + rect.height) {
      selectedBoxId = boxes[i].id;
      drag = { type: handle ? "resize" : "move", box: boxes[i], point, original: { ...boxes[i] } };
      canvas.setPointerCapture(event.pointerId);
      drawLayout();
      return;
    }
  }
  selectedBoxId = null;
  drawLayout();
});

canvas.addEventListener("pointermove", event => {
  if (!drag) return;
  const point = canvasPoint(event);
  const margin = 28;
  const top = 34;
  const cols = zone?.cols || 4;
  const rows = zone?.rows || 20;
  const cellWidth = (canvas.width - margin * 2) / cols;
  const cellHeight = (canvas.height - top - 16) / rows;
  const box = drag.box;
  if (drag.type === "move") {
    const dx = Math.round((point.x - drag.point.x) / cellWidth);
    const dy = Math.round((point.y - drag.point.y) / cellHeight);
    const width = drag.original.col_end - drag.original.col_start;
    const height = drag.original.row_end - drag.original.row_start;
    box.col_start = Math.max(1, Math.min(cols - width, drag.original.col_start + dx));
    box.col_end = box.col_start + width;
    box.row_start = Math.max(1, Math.min(rows - height, drag.original.row_start + dy));
    box.row_end = box.row_start + height;
  } else {
    const endCol = Math.round((point.x - margin) / cellWidth) + 1;
    const endRow = Math.round((point.y - top) / cellHeight) + 1;
    box.col_end = Math.max(box.col_start, Math.min(cols, endCol));
    box.row_end = Math.max(box.row_start, Math.min(rows, endRow));
  }
  drawLayout();
});

canvas.addEventListener("pointerup", () => { drag = null; });
canvas.addEventListener("pointercancel", () => { drag = null; });

async function checkAccount() {
  try {
    const account = await api("/api/auth/me");
    $("#authPanel").hidden = true;
    $("#workspace").hidden = false;
    $("#logoutBtn").hidden = false;
    await loadKitchen();
  } catch {
    $("#authPanel").hidden = false;
    $("#workspace").hidden = true;
  }
}

async function loadKitchen() {
  const data = await api("/api/kitchen");
  if (!data.kitchen) {
    $("#kitchenStatus").textContent = "Demo scope: 1 kitchen and 1 drawer/pantry/counter zone.";
    $("#layoutPanel").hidden = true;
    $("#itemPanel").hidden = true;
    return;
  }
  $("#kitchenStatus").textContent = `${data.kitchen.name} — demo limited to one kitchen and one zone.`;
  const zones = await api("/api/zones");
  if (!zones.length) {
    $("#layoutPanel").hidden = true;
    $("#itemPanel").hidden = true;
    return;
  }
  zone = zones[0];
  $("#layoutPanel").hidden = false;
  $("#itemPanel").hidden = false;
  $("#zoneTitle").textContent = zone.name;
  $("#zoneSetup").hidden = true;
  boxes = zone.layout_alpha?.boxes ? JSON.parse(JSON.stringify(zone.layout_alpha.boxes)) : (zone.layout || []);

  activeImage = null;
  const photoUrl = zone.final_photo_url || zone.before_photo_url;
  if (photoUrl) {
    const image = new Image();
    image.onload = () => { activeImage = image; drawLayout(); };
    image.src = photoUrl;
  }
  drawLayout();
  await loadItems();
}

$("#registerBtn").addEventListener("click", async () => {
  try {
    await api("/api/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: $("#emailInput").value, password: $("#passwordInput").value }) });
    await checkAccount();
  } catch (error) { setStatus(error.message); }
});

$("#loginBtn").addEventListener("click", async () => {
  try {
    await api("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: $("#emailInput").value, password: $("#passwordInput").value }) });
    await checkAccount();
  } catch (error) { setStatus(error.message); }
});

$("#logoutBtn").addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST" });
  location.reload();
});

async function ensureKitchen() {
  const data = await api("/api/kitchen");
  if (!data.kitchen) {
    await api("/api/kitchen", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: "My Kitchen" }) });
  }
}

$("#createZoneBtn").addEventListener("click", async () => {
  try {
    await ensureKitchen();
    await api("/api/zones", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind: $("#zoneKind").value, name: $("#zoneName").value }) });
    await loadKitchen();
  } catch (error) { setStatus(error.message); }
});

$("#beforePhotoInput").addEventListener("change", async event => {
  const file = event.target.files[0];
  if (!zone || !file) return;
  const form = new FormData(); form.append("kind", "before"); form.append("photo", file);
  try {
    await api(`/api/zones/${zone.id}/photo`, { method: "POST", body: form });
    setStatus("Before photo saved.");
    await loadKitchen();
  } catch (error) { setStatus(error.message); }
});

$("#finalPhotoInput").addEventListener("change", async event => {
  const file = event.target.files[0];
  if (!zone || !file) return;
  const form = new FormData(); form.append("kind", "final"); form.append("photo", file);
  try {
    await api(`/api/zones/${zone.id}/photo`, { method: "POST", body: form });
    await api("/api/layout/alpha", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ zone_id: zone.id, layout: boxes, captured_at: new Date().toISOString() }) });
    setStatus("Final photo + Layout Alpha saved. Reload-safe layout enabled.");
    await loadKitchen();
  } catch (error) { setStatus(error.message); }
});

$("#autoDrawBtn").addEventListener("click", async () => {
  try {
    const draft = await api("/api/layout/draft", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ zone_id: zone.id }) });
    boxes = draft.boxes.map((box, index) => ({ ...box, id: box.id || `box-${index + 1}`, label: box.kind === "D" ? "Drawer" : "Shelf" }));
    selectedBoxId = boxes[0]?.id || null;
    drawLayout();
    setStatus("Auto-Draw suggestion added. You can move, resize, add, or delete it.");
  } catch (error) { setStatus(error.message); }
});

$("#addShelfBtn").addEventListener("click", () => {
  const index = boxes.length + 1;
  boxes.push({ id: `box-${index}`, kind: "S", label: `Shelf ${index}`, col_start: 1, col_end: zone.cols, row_start: index, row_end: index });
  selectedBoxId = `box-${index}`;
  drawLayout();
});

$("#deleteBoxBtn").addEventListener("click", () => {
  if (!selectedBoxId) return;
  boxes = boxes.filter(box => box.id !== selectedBoxId);
  selectedBoxId = null;
  drawLayout();
});

$("#saveLayoutBtn").addEventListener("click", async () => {
  try {
    await api("/api/layout/alpha", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ zone_id: zone.id, layout: boxes }) });
    setStatus("Layout Alpha saved.");
  } catch (error) { setStatus(error.message); }
});

$("#itemFormat").addEventListener("change", event => {
  const fill = event.target.value === "fill";
  $("#quantityLabel").hidden = fill;
  $("#fillLabel").hidden = !fill;
});

async function loadItems() {
  if (!zone) return;
  const data = await api(`/api/items?zone_id=${zone.id}`);
  $("#reorderBadge").textContent = `Reorder: ${data.reorder.length}`;
  $("#itemList").innerHTML = "";
  $("#reorderList").innerHTML = "";
  for (const item of data.items) {
    const card = document.createElement("div");
    card.className = `item-card${item.reorder ? " reorder" : ""}`;
    const detail = item.format === "fill" ? `Fill ${item.fill_level}` : `Qty ${item.quantity}`;
    card.innerHTML = `<strong>${item.name}</strong><span>${detail} · ${item.placement_type}</span><button type="button">Remove</button>`;
    card.querySelector("button").addEventListener("click", async () => {
      await api(`/api/items/${item.id}`, { method: "DELETE" });
      await loadItems();
    });
    $("#itemList").appendChild(card);
  }
  for (const item of data.reorder) {
    const card = document.createElement("div");
    card.className = "item-card reorder";
    card.innerHTML = `<strong>${item.name}</strong><span>${item.slot_code || "Assign slot"}</span>`;
    $("#reorderList").appendChild(card);
  }
}

$("#itemName").addEventListener("input", event => {
  const name = event.target.value;
  let suggestion = "Store in matching shelf/drawer category";
  if (/spice|pepper|salt|season/i.test(name)) suggestion = "Spices & seasonings together";
  if (/can|beans|tomato|soup/i.test(name)) suggestion = "Canned goods grouped together";
  if (/oil|flour|sugar|baking/i.test(name)) suggestion = "Baking supplies and oils separated";
  $("#placementSuggestion").textContent = `Suggested placement: ${suggestion}`;
});

$("#addItemBtn").addEventListener("click", async () => {
  if (!zone) return;
  const format = $("#itemFormat").value;
  const payload = { zone_id: zone.id, name: $("#itemName").value, format, slot_code: $("#slotCode").value };
  if (format === "count") payload.quantity = Number($("#itemQuantity").value);
  else payload.fill_level = $("#fillLevel").value;
  try {
    const item = await api("/api/items", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    $("#itemName").value = "";
    setStatus(`Added ${item.name}${item.reorder ? " — Reorder" : ""}.`);
    await loadItems();
  } catch (error) { setStatus(error.message); }
});

$("#exportCsvBtn").addEventListener("click", () => location.href = "/api/export?format=csv");
$("#exportJsonBtn").addEventListener("click", () => location.href = "/api/export?format=json");
$("#backupBtn").addEventListener("click", async () => {
  try {
    const response = await fetch("/api/backup", { method: "POST" });
    if (!response.ok) throw new Error("Backup failed");
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a"); link.href = url; link.download = "kitchen-inventory-backup.zip"; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) { setStatus(error.message); }
});

$("#restoreInput").addEventListener("change", async event => {
  const file = event.target.files[0];
  if (!file) return;
  if (!confirm("Restore this backup and overwrite this account's current kitchen data?")) { event.target.value = ""; return; }
  const form = new FormData(); form.append("backup", file);
  try {
    const response = await fetch("/api/restore", { method: "POST", body: form });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Restore failed");
    setStatus(`Restored ${data.restored_items} items and ${data.restored_layouts} layout zones.`);
    location.reload();
  } catch (error) { setStatus(error.message); }
  finally { event.target.value = ""; }
});

checkAccount();
drawLayout();
