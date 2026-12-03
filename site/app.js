// EJUST timetable viewer: static, reads data/index.json and data/<semester>.json.
"use strict";

const $ = (id) => document.getElementById(id);
const state = { semesters: [], docs: {}, sem: null, view: "section", id: null };
const TA_ROLES = new Set(["teaching assistant", "pool"]);
const KIND = { lecture: "Lecture", tutorial: "Tutorial", lab: "Lab" };

function hue(s) {
  let h = 0;
  for (const c of s) h = (h * 31 + c.charCodeAt(0)) % 360;
  return h;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

async function getJSON(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

function showError(msg) {
  $("error").textContent = msg;
  $("error").hidden = !msg;
}

// ---- entities per view -------------------------------------------------------------------
function entities(doc, view) {
  if (view === "section") {
    return doc.sections.map((s) => ({ id: s.key, name: s.key + (s.label ? ` · ${s.label}` : "") }));
  }
  if (view === "room") {
    const used = new Set(doc.sessions.map((s) => s.room));
    return doc.rooms.filter((r) => used.has(r.id)).map((r) => ({ id: r.id, name: `${r.id} (${r.type}, ${r.capacity})` }));
  }
  const wantTA = view === "ta";
  return doc.teachers
    .filter((t) => TA_ROLES.has(t.role.toLowerCase()) === wantTA)
    .map((t) => ({ id: t.id, name: t.name }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

function sessionsFor(doc, view, id) {
  if (view === "section") return doc.sessions.filter((s) => s.student_units.includes(id));
  if (view === "room") return doc.sessions.filter((s) => s.room === id);
  return doc.sessions.filter((s) => s.teachers.includes(id));
}

// ---- rendering ---------------------------------------------------------------------------
function card(doc, s, view) {
  const course = doc._courses[s.course] || s.course;
  const teachers = s.teachers.map((t) => doc._teachers[t] || t).join(", ");
  const who = view === "section"
    ? teachers
    : (s.section || s.groups.join(", ")) + (view === "room" ? ` · ${teachers}` : "");
  const where = view === "room" ? "" : s.room;
  return `<div class="card" style="--h:${hue(s.course)}">
    <span class="code">${esc(s.course)}</span><span class="badge ${s.kind}">${KIND[s.kind]}</span>
    <span class="name">${esc(s.label || course)}</span>
    <span class="meta">${esc([where, who].filter(Boolean).join(" · "))}</span>
  </div>`;
}

function blockCell(doc, list, view) {
  const full = list.filter((s) => s.length === "full");
  const a = list.filter((s) => s.length === "half" && s.start.endsWith("a"));
  const b = list.filter((s) => s.length === "half" && s.start.endsWith("b"));
  let html = "";
  if (full.length) html += `<div class="row">${full.map((s) => card(doc, s, view)).join("")}</div>`;
  if (a.length || b.length) {
    html += `<div class="half">${a.map((s) => card(doc, s, view)).join("")}</div>`;
    html += `<div class="half">${b.map((s) => card(doc, s, view)).join("")}</div>`;
  }
  return `<div class="cell">${html}</div>`;
}

function render() {
  const doc = state.docs[state.sem];
  if (!doc) return;
  const ents = entities(doc, state.view);
  const ent = ents.find((e) => e.id === state.id) || ents[0];
  state.id = ent ? ent.id : null;
  $("entity").innerHTML = ents.map((e) => `<option value="${esc(e.id)}">${esc(e.name)}</option>`).join("");
  if (ent) $("entity").value = ent.id;
  $("title").textContent = ent ? `${doc.semester.name} — ${ent.name}` : doc.semester.name;
  $("generated").textContent = `Generated ${new Date(doc.generated_at).toLocaleString()}`;
  location.replace(`#${state.sem}/${state.view}/${encodeURIComponent(state.id || "")}`);

  const list = ent ? sessionsFor(doc, state.view, ent.id) : [];
  if (!list.length) {
    $("timetable").innerHTML = `<p class="empty">No sessions.</p>`;
    return;
  }
  const blockOf = Object.fromEntries(doc.halves.map((h) => [h.id, h.block]));
  const byBlock = {};
  for (const s of list) (byBlock[blockOf[s.start]] ||= []).push(s);
  const indices = [...new Set(doc.blocks.map((b) => b.index))].sort((x, y) => x - y);
  const blockAt = (day, i) => doc.blocks.find((b) => b.day === day && b.index === i);

  // desktop grid: days as columns, blocks as rows
  let g = `<div class="grid" style="grid-template-columns: 4.5rem repeat(${doc.days.length}, minmax(0, 1fr))">`;
  g += `<div></div>` + doc.days.map((d) => `<div class="head">${esc(d)}</div>`).join("");
  for (const i of indices) {
    const ref = doc.blocks.find((b) => b.index === i);
    g += `<div class="time">${ref.start}<br>${ref.end}</div>`;
    for (const d of doc.days) {
      const b = blockAt(d, i);
      g += b ? blockCell(doc, byBlock[b.id] || [], state.view) : `<div></div>`;
    }
  }
  g += `</div>`;

  // phones: per-day list
  const halfTime = Object.fromEntries(doc.halves.map((h) => [h.id, h]));
  let l = `<div class="days">`;
  for (const d of doc.days) {
    const items = list
      .filter((s) => doc.blocks.find((b) => b.id === blockOf[s.start]).day === d)
      .sort((x, y) => halfTime[x.start].start.localeCompare(halfTime[y.start].start));
    if (!items.length) continue;
    l += `<div class="day"><h3>${esc(d)}</h3>`;
    for (const s of items) {
      const h = halfTime[s.start];
      const end = s.length === "full" ? doc.blocks.find((b) => b.id === h.block).end : h.end;
      l += `<div class="item"><div class="when">${h.start}–${end}</div>${card(doc, s, state.view)}</div>`;
    }
    l += `</div>`;
  }
  l += `</div>`;
  $("timetable").innerHTML = g + l;
}

async function loadSemester(id) {
  if (!state.docs[id]) {
    const doc = await getJSON(`data/${id}.json`);
    doc._courses = Object.fromEntries(doc.courses.map((c) => [c.id, c.name]));
    doc._teachers = Object.fromEntries(doc.teachers.map((t) => [t.id, t.name]));
    state.docs[id] = doc;
  }
  state.sem = id;
}

function readHash() {
  const [sem, view, id] = location.hash.replace(/^#/, "").split("/");
  return { sem, view, id: id ? decodeURIComponent(id) : null };
}

async function init() {
  try {
    state.semesters = await getJSON("data/index.json");
    if (!state.semesters.length) throw new Error("No semesters are published yet.");
    $("semester").innerHTML = state.semesters.map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join("");
    const h = readHash();
    const sem = state.semesters.some((s) => s.id === h.sem) ? h.sem : state.semesters[0].id;
    if (["section", "professor", "ta", "room"].includes(h.view)) state.view = h.view;
    state.id = h.id;
    await loadSemester(sem);
    $("semester").value = sem;
    $("view").value = state.view;
    render();
  } catch (e) {
    showError(`Could not load the timetable (${e.message}).`);
  }
}

$("semester").addEventListener("change", async (e) => {
  try { await loadSemester(e.target.value); state.id = null; render(); } catch (err) { showError(err.message); }
});
$("view").addEventListener("change", (e) => { state.view = e.target.value; state.id = null; render(); });
$("entity").addEventListener("change", (e) => { state.id = e.target.value; render(); });
window.addEventListener("hashchange", () => {
  const h = readHash();
  if (h.sem === state.sem && h.view === state.view && h.id === state.id) return;
  init();
});
init();
