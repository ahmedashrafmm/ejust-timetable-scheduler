// EJUST timetable viewer — static, reads data/index.json and data/<semester>.json.
// Layout follows the official CSIT timetable sheet: peach Year/Group/Section headers,
// days as row bands, 50-minute half rows, solid course blocks spanning the sections they serve.
"use strict";

const $ = (id) => document.getElementById(id);
const state = { semesters: [], docs: {}, sem: null, view: "year", id: null };
const VIEWS = ["year", "section", "professor", "ta", "room"];
const TA_ROLES = new Set(["teaching assistant", "ta", "pool"]);
const KIND = { lecture: "", tutorial: "TUT", lab: "LAB" };
// pastel fills like the printed sheet
const PALETTE = ["#c5e8a5", "#fde59a", "#ea9bd8", "#a9d2f5", "#b9adec", "#f4b98f", "#a3e4d2",
                 "#f6c7d9", "#ffc94d", "#d7df8f", "#9fc5e8", "#e6b8af", "#cfe2b3", "#f9d99b", "#c9b3e6"];

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}
function colour(code) {
  let h = 0;
  for (const c of code) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return PALETTE[h % PALETTE.length];
}
const spaced = (code) => code.replace(/^([A-Za-z]+)(\d)/, "$1 $2");          // CSC111 -> CSC 111
function clock(hhmm) {                                                        // "13:20" -> "1:20"
  const [h, m] = hhmm.split(":").map(Number);
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")}`;
}
const ordinal = (n) => n + ({ 1: "st", 2: "nd", 3: "rd" }[n] || "th");

async function getJSON(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}
function showError(msg) { $("error").textContent = msg; $("error").hidden = !msg; }

// ---- data helpers ------------------------------------------------------------------------
function prepare(doc) {
  doc._courses = Object.fromEntries(doc.courses.map((c) => [c.id, c.name]));
  doc._teachers = Object.fromEntries(doc.teachers.map((t) => [t.id, t.name]));
  const blockDay = Object.fromEntries(doc.blocks.map((b) => [b.id, b.day]));
  const blockIdx = Object.fromEntries(doc.blocks.map((b) => [b.id, b.index]));
  doc._halvesByDay = Object.fromEntries(doc.days.map((d) => [d, doc.halves.filter((h) => blockDay[h.block] === d)]));
  doc._pos = {};      // half id -> {day index, row index within day, block index}
  doc.days.forEach((d, di) => doc._halvesByDay[d].forEach((h, hi) => {
    doc._pos[h.id] = { di, hi, block: blockIdx[h.block] };
  }));
  doc._H = Math.max(...doc.days.map((d) => doc._halvesByDay[d].length));
  doc._sectionName = Object.fromEntries(doc.sections.map((s) => [s.key, s.key]));
  return doc;
}

function entities(doc, view) {
  if (view === "year") {
    const years = [...new Set(doc.sections.map((s) => s.year))].sort();
    return [{ id: "all", name: "All years (full sheet)" },
            ...years.map((y) => ({ id: String(y), name: `${ordinal(y)} Year` }))];
  }
  if (view === "section") {
    return doc.sections.map((s) => ({ id: s.key, name: s.key + (s.label && s.label !== s.program ? ` · ${s.label}` : "") }));
  }
  if (view === "room") {
    const used = new Set(doc.sessions.map((s) => s.room));
    return doc.rooms.filter((r) => used.has(r.id)).map((r) => ({ id: r.id, name: `${r.id} (${r.type}, ${r.capacity} seats)` }));
  }
  const wantTA = view === "ta";
  return doc.teachers.filter((t) => TA_ROLES.has(t.role.toLowerCase()) === wantTA)
    .map((t) => ({ id: t.id, name: t.name })).sort((a, b) => a.name.localeCompare(b.name));
}

function sessionsFor(doc, view, id) {
  if (view === "section") return doc.sessions.filter((s) => s.student_units.includes(id));
  if (view === "room") return doc.sessions.filter((s) => s.room === id);
  return doc.sessions.filter((s) => s.teachers.includes(id));
}

// ---- one course block's text, like the printed sheet ---------------------------------------
function optionHTML(doc, s, view) {
  const title = `${spaced(s.course)} ${s.label && s.label.includes("/") ? "" : doc._courses[s.course] || ""}`.trim();
  const teachers = s.teachers.map((t) => doc._teachers[t] || t).join(" / ");
  const sections = s.section ? s.section : s.groups.join(", ");
  let who = "";
  if (view === "year" || view === "section") who = s.kind === "lecture" ? `(${teachers})` : teachers;
  else if (view === "room") who = `${sections} · ${teachers}`;
  else who = sections;
  const code = s.label && s.label.includes("/") ? s.label : spaced(s.course);
  return `<span class="opt"><span class="code">${esc(code)}</span>` +
    `<span class="title">${esc(s.label && s.label.includes("/") ? s.label : title)}</span>` +
    (KIND[s.kind] ? `<span class="kind">${KIND[s.kind]}</span>` : "") +
    `<span class="who">${esc(who)}</span>` +
    (view === "room" ? "" : `<span class="room">${esc(s.room)}</span>`) + `</span>`;
}

function place(row, rowSpan, col, colSpan, cls, html, style = "") {
  return `<div class="${cls}" style="grid-row:${row} / span ${rowSpan};grid-column:${col} / span ${colSpan};${style}">${html}</div>`;
}

function blockHTML(doc, list, view, row, col, colSpan) {
  const s0 = list[0];
  const span = s0.length === "full" ? 2 : 1;
  const tip = list.map((s) => [
    `${spaced(s.course)} ${doc._courses[s.course] || ""} — ${KIND[s.kind] || "Lecture"}`,
    s.teachers.map((t) => doc._teachers[t] || t).join(" / "),
    s.room,
  ].filter(Boolean).join("\n")).join("\n\n");
  return place(row, span, col, colSpan, "s", list.map((s) => optionHTML(doc, s, view)).join(""),
               `--c:${colour(s0.course)}" title="${esc(tip)}`);
}

function timeCells(doc, rowOf, col) {
  let html = "";
  for (const d of doc.days) {
    doc._halvesByDay[d].forEach((h) => {
      const p = doc._pos[h.id];
      html += place(rowOf(p.di, p.hi), 1, col, 1, `time b${p.block}`, `${clock(h.start)} -<br>${clock(h.end)}`);
    });
  }
  return html;
}

// ---- whole-year sheet (like the PDF) -------------------------------------------------------
function renderYear(doc, year) {
  const secs = doc.sections.filter((s) => String(s.year) === year);
  const colOf = Object.fromEntries(secs.map((s, i) => [s.key, 3 + i]));
  const H = doc._H, n = secs.length;
  const rowOf = (di, hi) => 4 + di * (H + 1) + hi;

  let html = "";
  html += place(1, 1, 1, 2, "hd label", "Faculty") + place(1, 1, 3, n, "hd year", `${ordinal(Number(year))} Year`);
  html += place(2, 1, 1, 2, "hd label", "Group");
  for (let i = 0; i < n;) {
    const label = secs[i].label || secs[i].program || secs[i].group;
    let j = i;
    while (j + 1 < n && (secs[j + 1].label || secs[j + 1].program || secs[j + 1].group) === label) j++;
    html += place(2, 1, 3 + i, j - i + 1, "hd", esc(label.replace(/^CSIT Group (\d+)$/, "CSIT (Group $1)")));
    i = j + 1;
  }
  html += place(3, 1, 1, 2, "hd label", "Section");
  secs.forEach((s, i) => { html += place(3, 1, 3 + i, 1, "hd", s.key.split("-S").pop()); });

  doc.days.forEach((d, di) => {
    const k = doc._halvesByDay[d].length;
    html += place(rowOf(di, 0), k, 1, 1, "day", `<span>${esc(d)}</span>`);
    for (let hi = 0; hi < k; hi++) {
      const end = hi % 2 === 1 ? " end" : "";
      for (let c = 0; c < n; c++) html += place(rowOf(di, hi), 1, 3 + c, 1, `blank${end}`, "");
    }
    html += place(rowOf(di, H), 1, 1, n + 2, "bar", "");
  });
  html += timeCells(doc, rowOf, 2);

  // course blocks: one per contiguous run of the sections a session serves; parallel options merge
  const cells = new Map();
  for (const s of doc.sessions) {
    const cols = s.student_units.filter((u) => u in colOf).map((u) => colOf[u]).sort((a, b) => a - b);
    if (!cols.length) continue;
    const p = doc._pos[s.start];
    for (let i = 0; i < cols.length;) {
      let j = i;
      while (j + 1 < cols.length && cols[j + 1] === cols[j] + 1) j++;
      const key = `${s.start}|${s.length}|${cols[i]}|${cols[j]}`;
      if (!cells.has(key)) cells.set(key, { row: rowOf(p.di, p.hi), col: cols[i], span: cols[j] - cols[i] + 1, list: [] });
      cells.get(key).list.push(s);
      i = j + 1;
    }
  }
  for (const c of cells.values()) html += blockHTML(doc, c.list, "year", c.row, c.col, c.span);

  const rows = `repeat(3, auto) ` + doc.days.map(() => `repeat(${H}, minmax(2.9rem, auto)) .55rem`).join(" ");
  return `<div class="sheet" style="flex:${n} 0 calc(var(--side) + ${n} * var(--col));min-width:calc(var(--side) + ${n} * var(--col));grid-template-columns:var(--dcol) var(--tcol) repeat(${n}, minmax(0, 1fr));grid-template-rows:${rows}">${html}</div>`;
}

// all years side by side, separated by black bars — the layout of the printed sheet
function renderSheet(doc, years) {
  const cols = years.map((y) => doc.sections.filter((s) => String(s.year) === String(y)).length);
  const minW = `calc(${years.length} * var(--side) + ${cols.reduce((a, b) => a + b, 0)} * var(--col) + ${years.length - 1} * 10px)`;
  return `<div class="sheet-wrap"><div class="panels" style="min-width:${minW}">${years.map((y) => renderYear(doc, y)).join(`<div class="gap"></div>`)}</div></div>`;
}

// ---- one section / teacher / room: days across, halves down -------------------------------
function renderWeek(doc, list, view) {
  const H = doc._H, D = doc.days.length;
  const rowOf = (_di, hi) => 2 + hi;
  let html = place(1, 1, 1, 1, "hd label", "Time");
  doc.days.forEach((d, di) => { html += place(1, 1, 2 + di, 1, "hd dayhead", esc(d)); });
  doc.days.forEach((d, di) => {
    doc._halvesByDay[d].forEach((h, hi) => {
      html += place(rowOf(di, hi), 1, 2 + di, 1, `blank${hi % 2 ? " end" : ""}`, "");
    });
  });
  const ref = doc.days.find((d) => doc._halvesByDay[d].length === H);
  doc._halvesByDay[ref].forEach((h, hi) => {
    html += place(rowOf(0, hi), 1, 1, 1, `time b${doc._pos[h.id].block}`, `${clock(h.start)} -<br>${clock(h.end)}`);
  });
  const cells = new Map();
  for (const s of list) {
    const p = doc._pos[s.start];
    const key = `${s.start}|${s.length}`;
    if (!cells.has(key)) cells.set(key, { row: rowOf(p.di, p.hi), col: 2 + p.di, list: [] });
    cells.get(key).list.push(s);
  }
  for (const c of cells.values()) html += blockHTML(doc, c.list, view, c.row, c.col, 1);
  const grid = `<div class="sheet-wrap personal"><div class="sheet week" style="min-width:calc(4.6rem + ${D} * 8.5rem);grid-template-columns:4.6rem repeat(${D}, minmax(0, 1fr));grid-template-rows:auto repeat(${H}, minmax(3.1rem, auto))">${html}</div></div>`;

  // phones: list per day
  let days = `<div class="days">`;
  doc.days.forEach((d) => {
    const items = list.filter((s) => doc._pos[s.start] && doc.days[doc._pos[s.start].di] === d)
      .sort((a, b) => doc._pos[a.start].hi - doc._pos[b.start].hi);
    if (!items.length) return;
    days += `<h3>${esc(d)}</h3>`;
    for (const s of items) {
      const h = doc.halves.find((x) => x.id === s.start);
      const end = s.length === "full" ? doc.blocks.find((b) => b.id === h.block).end : h.end;
      days += `<div class="item"><div class="when">${clock(h.start)} – ${clock(end)}</div>` +
        `<div class="card" style="--c:${colour(s.course)}">${optionHTML(doc, s, view)}</div></div>`;
    }
  });
  return grid + days + `</div>`;
}

// ---- page --------------------------------------------------------------------------------
function render() {
  const doc = state.docs[state.sem];
  if (!doc) return;
  const ents = entities(doc, state.view);
  const ent = ents.find((e) => e.id === state.id) || ents[0];
  state.id = ent ? ent.id : null;
  $("entity").innerHTML = ents.map((e) => `<option value="${esc(e.id)}">${esc(e.name)}</option>`).join("");
  if (ent) $("entity").value = ent.id;
  $("view").value = state.view;
  $("title").textContent = ent ? `${doc.semester.name} — ${ent.name}` : doc.semester.name;
  document.title = `${$("title").textContent} · EJUST Timetable`;
  $("generated").textContent = `Generated ${new Date(doc.generated_at).toLocaleString()}`;
  history.replaceState(null, "", `#${state.sem}/${state.view}/${encodeURIComponent(state.id || "")}`);

  if (!ent) { $("timetable").innerHTML = `<p class="empty">No sessions.</p>`; return; }
  if (state.view === "year") {
    const years = ent.id === "all" ? ents.filter((e) => e.id !== "all").map((e) => e.id) : [ent.id];
    $("timetable").innerHTML = renderSheet(doc, years);
  } else {
    const list = sessionsFor(doc, state.view, ent.id);
    $("timetable").innerHTML = list.length ? renderWeek(doc, list, state.view) : `<p class="empty">No sessions.</p>`;
  }
  fit();
}

// ---- fit to window: shrink a sheet that is wider than the window, instead of scrolling sideways ----
state.fit = localStorage.getItem("ejust-fit") !== "off";

function fit() {
  $("fit").textContent = state.fit ? "Actual size" : "Fit to window";
  $("fit").setAttribute("aria-pressed", String(state.fit));
  for (const wrap of document.querySelectorAll(".sheet-wrap")) {
    const inner = wrap.firstElementChild;
    if (!inner) continue;
    inner.style.zoom = "";
    wrap.classList.remove("fitted");
    const avail = wrap.clientWidth;
    if (!state.fit || avail === 0 || inner.scrollWidth <= avail) continue;
    // Too wide: switch to compact cells (code, type, room; details on hover) in a larger font,
    // then shrink what is left to the window width.
    if (inner.classList.contains("panels")) wrap.classList.add("fitted");   // year sheets only
    const need = inner.scrollWidth;
    if (need > avail) inner.style.zoom = String(avail / need);
  }
}

async function loadSemester(id) {
  if (!state.docs[id]) state.docs[id] = prepare(await getJSON(`data/${id}.json`));
  state.sem = id;
}

function readHash() {
  const [sem, view, id] = location.hash.replace(/^#/, "").split("/");
  let decoded = null;
  try { decoded = id ? decodeURIComponent(id) : null; } catch { decoded = null; }
  return { sem, view, id: decoded };
}

async function init() {
  try {
    showError("");
    state.semesters = await getJSON("data/index.json");
    if (!state.semesters.length) throw new Error("no semesters are published yet");
    $("semester").innerHTML = state.semesters.map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join("");
    const h = readHash();
    const sem = state.semesters.some((s) => s.id === h.sem) ? h.sem : state.semesters[0].id;
    state.view = VIEWS.includes(h.view) ? h.view : "year";
    state.id = h.id;
    await loadSemester(sem);
    $("semester").value = sem;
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
$("print").addEventListener("click", () => window.print());
$("fit").addEventListener("click", () => {
  state.fit = !state.fit;
  localStorage.setItem("ejust-fit", state.fit ? "on" : "off");
  fit();
});
let resizeTimer;
window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(fit, 100); });
// Print on a portrait page like the official sheet: shrink the timetable to the page width.
const PRINT_WIDTH_PX = 1060;   // A3 portrait minus margins, at 96 dpi
window.addEventListener("beforeprint", () => {
  const el = document.querySelector(".sheet-wrap .panels") || document.querySelector(".sheet-wrap .sheet");
  if (!el) return;
  el.style.zoom = "";
  el.parentElement.classList.remove("fitted");   // the printout keeps full cell text
  const w = el.scrollWidth;
  document.body.style.zoom = w > PRINT_WIDTH_PX ? String(PRINT_WIDTH_PX / w) : "";
});
window.addEventListener("afterprint", () => { document.body.style.zoom = ""; fit(); });
window.addEventListener("hashchange", () => {
  const h = readHash();
  if (h.sem === state.sem && h.view === state.view && h.id === state.id) return;
  init();
});
init();
