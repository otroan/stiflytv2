// Working on the routes: one's places, whether one may change lines, what others change meanwhile, what ran at
// night, the lines the map holds, what could not be done, the item of work, undo, and what one tells of the tool.
"use strict";
// ---- Your places (ADR-002): adopt a proposed anchor, then edit the place. ----
const placeBox = document.getElementById("place"), hintBox = document.getElementById("hint");
let EDITOR = null, pick = null, adopted = [], building = null;
// Whether one may change where the routes go too (the feature `lines`): their lines, ends and junctions, where places
// lie, and which routes there are. One who may change only what is said of them gets none of those handles.
let LINES = false;
// While a place is open, a small diamond marks its reference point (the building).
function markBuilding(place) {
  if (building) { building.remove(); building = null; }
  if (!place) return;
  const mark = el("div", { title: tx("Reference point: the building"), style: `width:11px;height:11px;transform:rotate(45deg);background:#fff;border:2px solid ${C.sign}` });
  building = new maplibregl.Marker({ element: el("div", {}, mark) }).setLngLat([place.lon, place.lat]).addTo(map);
}
function closePlace() { placeBox.hidden = true; markBuilding(null); }

afterChange = () => { seenSeq = null; };     // a change of your own: what the page shows is brought up to date by whoever made it
// The revision of a stretch as this map has it. Sent with a change to its line, so that a change
// somebody else made in the meantime is not written over unseen.
const asSeen = edge => { const f = ownedLines.features.find(f => f.properties.edge_id === edge);
  return f && f.properties.rev ? { "X-Stiflyt-Seen-Rev": String(f.properties.rev) } : {}; };
// ---- Others at work: every few seconds the page asks whether anything has been changed, by anyone. ----
let seenSeq = null;
const othersBox = document.getElementById("others");
async function lookForChanges() {
  if (document.hidden || drag || draft || routing || settling || pick) return;
  let latest;
  try { latest = await get("latest"); } catch { return; }
  if (!latest) return;
  if (seenSeq === null) { seenSeq = latest.seq; return; }
  if (latest.seq === seenSeq) return;
  seenSeq = latest.seq;
  const who = latest.author + (latest.through === "mcp" ? tx(" (through an assistant)") : latest.through === "api" ? tx(" (through a script)") : "");
  await refreshOwned(); refreshUndo(); refreshArea();
  othersBox.textContent = tx`${who} changed something at ${new Date(latest.at).toLocaleTimeString(DATES, { hour: "2-digit", minute: "2-digit" })}. The map shows it as it is now.`;
  if (!openRoute) return;
  try {
    const now = await get(`owned/routes/${openRoute.id}`);
    const typing = document.activeElement && selected.contains(document.activeElement) && ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
    if (!typing && (now.version !== openRoute.version || now.length.on_foot_m !== openRoute.length.on_foot_m))
      renderOwnedRoute(now, null, tx`${who} changed this route just now. This is how it is.`);
  } catch { clearRoute(); othersBox.textContent = tx`${who} took away the route you had open.`; }
}
setInterval(lookForChanges, 8000);
// What runs by itself at night, and has not: said to whoever works here, since nothing else tells anyone.
async function lookAtNight() {
  try {
    const h = await get("health"), told = EDITOR ? h.warnings : [];
    document.getElementById("nightly").replaceChildren(...told.map(w => el("div", {}, w)));
    document.getElementById("footwarn").textContent = told.length ? tx` · ${many(told.length, "thing", "things")} to know about last night` : "";
  } catch {}
}
setInterval(lookAtNight, 30 * 60 * 1000);
// The map shows what is yours on top, and hides the proposals it was made from. It holds the lines of the areas
// worked in (`linesOfAreas`): the area chosen, the open route's, and from LINES_FROM those the map shows; below that
// it draws all the routes from tiles (`yours-overview`).
let ownedLines = { features: [] };
let routeNames = {};      // what routes are called, by id: here, before the first reading of the map's lines empties it
let ownedAreas = [], ownedAreasOf = null;      // the areas with routes of yours, with where they are, of a season
let linesFor = new Set();                      // the areas whose lines the map holds
function wantedAreas() {
  const want = new Set(), box = b => ownedAreas.filter(a => a.bbox && overlaps(a.bbox, b)).map(a => a.area);
  if (areaSelect.value) want.add(areaSelect.value.toLowerCase());
  if (openRoute) {
    want.add((openRoute.code || "").slice(0, 3).toLowerCase());
    if (openRoute.bbox) for (const a of box(openRoute.bbox)) want.add(a);
  }
  if (map.getZoom() >= LINES_FROM) { const b = map.getBounds(); for (const a of box([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()])) want.add(a); }
  return [...want].filter(a => ownedAreas.some(o => o.area === a));
}
let tilesShown = null;
// The lines of an area the map comes to, or of the route or area chosen, read when they are wanted.
function ensureLines() { return wantedAreas().some(a => !linesFor.has(a)) ? refreshOwned().catch(() => {}) : Promise.resolve(); }
map.on("moveend", () => { ensureLines(); });
areaSelect.addEventListener("change", () => { ensureLines(); });
async function refreshOwned() {
  routeNames = {};      // a route may be called something else after a change
  if (ownedAreasOf !== season) { ownedAreas = await get("owned/areas", { season }); ownedAreasOf = season; whenStyled(() => map.getSource("area-names").setData(areaNames(ownedAreas))); }
  const areas = wantedAreas();
  const [data, lines, mark] = await Promise.all([get("places.geojson"), linesOfAreas(season, areas), get("owned/routes.version")]);
  adopted = data.features.filter(f => f.properties.type === "place").flatMap(f => [f.properties.adopted_from, ...(f.properties.taken_in || [])]).filter(Boolean);
  // The areas' lines: all of them the first time, after that only the stretches that have changed (linesOfArea).
  ownedLines = lines;
  linesFor = new Set(areas);
  if (tilesShown !== `${season}/${mark.v}`) { tilesShown = `${season}/${mark.v}`; whenStyled(() => map.getSource("ownedtiles").setTiles([routeTilesUrl(season, mark.v)])); }
  whenStyled(() => {
    map.getSource("ownedroutes").setData(lines);
    map.getSource("owned").setData(data);
    const fresh = ["!", ["in", ["get", "id"], ["literal", adopted]]];
    for (const id of ["anchors", "anchor-names", "meetings"]) map.setFilter(id, fresh);
    map.setFilter("end_links", ["!", ["in", ["get", "anchor_id"], ["literal", adopted]]]);
  });
}
// ---- Undo: your own latest change made here in the map, whatever it was. What others have done, or an
// assistant acting for you, is not what this takes back. The server keeps what every change replaced. ----
// What could not be done, said at the top of the map and put away by a click or by itself.
const topSaid = document.getElementById("topsaid");
function sayTop(message) {
  topSaid.textContent = message; topSaid.hidden = false;
  clearTimeout(sayTop.timer); sayTop.timer = setTimeout(() => { topSaid.hidden = true; }, 15000);
}
topSaid.addEventListener("click", () => { topSaid.hidden = true; });
const undoButton = document.getElementById("undo"), redoButton = document.getElementById("redo");
const moreLatest = document.getElementById("morelatest"), latestBox = document.getElementById("latest");
let undoNext = null, redoNext = null;
let undoAsked = 0;
async function refreshUndo() {
  // An answer that comes in after something newer is known (an undo or redo made meanwhile) is not shown.
  const asked = ++undoAsked;
  let got = [null, null];
  try { if (EDITOR) got = await Promise.all([get("undo"), get("redo")]); } catch {}
  if (asked === undoAsked) showUndo(...got);
}
function showUndo(next, again) {
  undoAsked++;
  [undoNext, redoNext] = [next, again];
  undoButton.hidden = moreLatest.hidden = !undoNext;
  redoButton.hidden = !redoNext;
  if (undoNext) undoButton.replaceChildren(el("strong", {}, tx("Undo")), undoNext.what);
  if (redoNext) redoButton.replaceChildren(el("strong", {}, tx("Redo")), redoNext.what);
  if (!undoNext) showLatest(false); else if (!latestBox.hidden) showLatest(true);
  refreshUnsaved();
}
// ---- Save or discard: an item of work. Every change is in the data the moment it is made, for others too.
// What you have changed since you last saved is your item of work, kept on the server (your open changeset):
// usually one route, sometimes two that are joined. Save says it stays; Discard takes all of it back in one go.
// Leaving a route asks which, or whether the next route is part of the same job (`beforeLeaving`). ----
const unsavedBox = document.getElementById("unsaved");
let unsaved = { changes: [], in_the_way: null, routes: [] }, unsavedAsked = 0, unsavedRead = false;
const countOf = n => many(n, "change", "changes");
const toRoutes = routes => routes.length ? tx`, to ${routes.slice(0, 3).map(r => r.code).join(routes.length === 2 ? tx(" and ") : ", ")}${routes.length > 3 ? tx` and ${routes.length - 3} more` : ""}` : "";
async function refreshUnsaved(said) {
  if (!EDITOR) { unsavedBox.hidden = true; return; }
  const asked = ++unsavedAsked;
  let found;
  try { found = await get("work"); } catch { return; }
  if (asked !== unsavedAsked) return;
  // A change made with no route open, and nothing else waiting (a place renamed, proposals approved, a route
  // made yours), is no item of work to come back to: it is saved as it is made. Undo still takes it back.
  if (unsavedRead && found.changes.length && !unsaved.changes.length && !openRoute) {
    try { await send("POST", "work/save"); } catch { /* it stays as not saved, and is shown */ }
    if (asked !== unsavedAsked) return;
    try { found = await get("work"); } catch { return; }
  }
  unsavedRead = true;
  const more = found.changes.length > unsaved.changes.length || (found.changes[0] && unsaved.changes[0] && found.changes[0].txid !== unsaved.changes[0].txid && found.changes.length >= unsaved.changes.length);
  unsaved = found;
  const n = found.changes.length;
  unsavedBox.hidden = !n && !said;
  if (!n) { unsavedBox.replaceChildren(said || ""); if (said) setTimeout(() => { if (!unsaved.changes.length) unsavedBox.hidden = true; }, 2500); return; }
  unsavedBox.replaceChildren(
    el("button", { class: "count", title: tx("Show them"), onclick: () => showLatest(true) }, tx`${countOf(n)} not saved${toRoutes(found.routes)}`),
    el("span", { class: "last" }, tx`latest: ${found.changes[0].what}`),
    el("button", { class: "btn main", title: tx("Says these changes are to stay, and ends this item of work. They are in the data already, for others too."), onclick: saveAll }, tx("Save")),
    found.in_the_way
      ? el("span", { class: "sub" }, tx`Cannot be discarded as a whole: ${found.in_the_way} came after.`)
      : el("button", { class: "btn", title: tx("Takes all of them back, in one go. Redo brings them back one at a time."), onclick: discardAll }, tx("Discard")));
  if (more) { unsavedBox.classList.remove("new"); void unsavedBox.offsetWidth; unsavedBox.classList.add("new"); }      // seen to take
}
async function saveAll() {
  try { const r = await send("POST", "work/save"); await refreshUnsaved(tx`Saved: ${countOf(r.saved)}.`); return true; }
  catch (err) { sayTop(tx`Could not save: ${err.message}`); return false; }
}
async function discardAll() {
  const n = unsaved.changes.length;
  if (!n) return true;
  if (n > 3 && !confirm(tx`Discard your ${n} changes since you last saved${toRoutes(unsaved.routes)}? Redo brings them back one at a time.`)) return false;
  for (const b of unsavedBox.querySelectorAll("button")) b.disabled = true;
  let done = true;
  try {
    const r = await send("POST", "work/discard");
    showUndo(r.next, r.again);
    await afterTakingBack((n === 1 ? tx`Discarded ${countOf(n)}: ${r.undone.slice(0, 4).join("; ")}. Redo brings it back.` : tx`Discarded ${countOf(n)}: ${r.undone.slice(0, 4).join("; ")}${n > 4 ? "…" : ""}. Redo brings them back.`));
  } catch (err) { done = false; sayTop(tx`Could not discard them: ${err.message}`); }
  refreshEditing();
  return done;
}
// After something was taken back or brought back: the map, the open route and the lists as they are now.
async function afterTakingBack(note) {
  closePopups();
  await refreshOwned();
  if (openRoute) {
    try { renderOwnedRoute(await get(`owned/routes/${openRoute.id}`), null, note); }
    catch { clearRoute(); }      // the route itself was what was taken back
  }
  if (!placeBox.hidden) closePlace();
  refreshArea();
}
async function undoLast() {
  if (!undoNext || undoButton.disabled) return;
  undoButton.disabled = true;
  try {
    const r = await send("POST", "undo", { txid: undoNext.txid });
    showUndo(r.next, r.again);      // at once: pressed again right away, it is the next one that goes
    await afterTakingBack(tx`Taken back: ${r.undone}.`);
  } catch (err) { sayTop(tx`Could not undo: ${err.message}`); }
  undoButton.disabled = false;
  refreshEditing();
}
async function redoLast() {
  if (!redoNext || redoButton.disabled) return;
  redoButton.disabled = true;
  try {
    const r = await send("POST", "redo", { txid: redoNext.txid });
    showUndo(r.next, r.again);
    await afterTakingBack(tx`Brought back: ${r.redone}.`);
  } catch (err) { sayTop(tx`Could not bring it back: ${err.message}`); }
  redoButton.disabled = false;
  refreshEditing();
}
// Your latest changes, newest first: any of them can be gone back to, which takes it and all after it back.
async function showLatest(open) {
  if (open && latestBox.hidden) latestBox.replaceChildren(el("div", { class: "sub" }, tx("Reading your changes…")));     // not the list as it was last time
  latestBox.hidden = !open;
  moreLatest.setAttribute("aria-expanded", String(open));
  if (!open) return;
  let list;
  try { list = await get("undo/recent"); } catch (err) { latestBox.replaceChildren(el("div", { class: "error" }, tx`Could not read your changes: ${err.message}`)); return; }
  const time = at => new Date(at).toLocaleTimeString(DATES, { hour: "2-digit", minute: "2-digit" });
  const today = at => new Date(at).toDateString() === new Date().toDateString();
  latestBox.replaceChildren(
    el("h2", {}, tx("Your latest changes in the map")),
    el("div", { class: "sub" }, tx("Go back to before any of them: it and every change of yours after it are taken back, in one go. Redo brings them back, one at a time. What others changed in between stays.")),
    el("ol", {}, ...list.map((c, i) => el("li", { style: c.in_the_way ? "color:var(--muted)" : "" },
      el("span", { class: "when" }, today(c.at) ? time(c.at) : new Date(c.at).toLocaleDateString(DATES, { day: "numeric", month: "short" })),
      el("span", {}, c.what),
      c.in_the_way ? "" : el("button", { class: "btn", onclick: e => backTo(c, e.target) }, c.with === 1 ? tx("Take back") : tx`Back to before this (${c.with})`),
      c.in_the_way && !(list[i - 1] || {}).in_the_way ? el("span", { class: "sub" }, tx`From here on they cannot be taken back in one go: ${c.in_the_way} came after, by somebody else or another way in, and touches the same stretches or junctions.`) : ""))),
    el("div", { class: "actions" }, el("button", { class: "btn", onclick: () => showLatest(false) }, tx("Close"))));
}
async function backTo(change, button) {
  if (change.with > 3 && !confirm(tx`Take back your ${change.with} latest changes, back to before “${change.what}”? Redo brings them back one at a time.`)) return;
  button.disabled = true;
  try {
    const r = await send("POST", "undo/back", { txid: change.txid });
    showUndo(r.next, r.again);
    showLatest(false);
    await afterTakingBack(r.undone.length === 1 ? tx`Taken back: ${r.undone[0]}.` : tx`Taken back, ${r.undone.length} changes: ${r.undone.join("; ")}. Redo brings them back one at a time.`);
  } catch (err) { sayTop(tx`Could not go back: ${err.message}`); button.disabled = false; }
  refreshEditing();
}
undoButton.addEventListener("click", undoLast);
redoButton.addEventListener("click", redoLast);
moreLatest.addEventListener("click", () => showLatest(latestBox.hidden));
document.addEventListener("keydown", e => {
  if (!(e.metaKey || e.ctrlKey) || ["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
  const key = e.key.toLowerCase();
  if (key === "z" && !e.shiftKey) { e.preventDefault(); undoLast(); }
  else if ((key === "z" && e.shiftKey) || key === "y") { e.preventDefault(); redoLast(); }
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && !latestBox.hidden) { e.stopImmediatePropagation(); showLatest(false); } }, true);
async function refreshEditing() {
  const footer = document.getElementById("editing");
  try {
    const e = await get("editing");
    EDITOR = e.editor; LINES = Boolean(e.editor && e.lines);
    document.getElementById("footwho").textContent = EDITOR ? (e.sign_in ? tx`Signed in as ${EDITOR}` : tx`Changes are recorded as ${EDITOR}`) : e.sign_in ? tx`Signed in as ${e.reader}, to look` : tx("Read-only");
    const out = e.sign_in ? el("button", { class: "link", onclick: async () => { await send("POST", "auth/logout"); location.reload(); } }, tx("Sign out")) : "";
    if (!EDITOR) { footer.replaceChildren(e.sign_in ? tx`Signed in as ${e.reader}, to look. Changing routes needs the editor role. ` : tx("Read-only: no editor is set on the server."), out); return; }
    if (!tellBox.hasChildNodes()) { renderTell(); lookAtNight(); }
    footer.replaceChildren((e.sign_in ? tx`Signed in as ${EDITOR}. Your changes are recorded under that name. ` : tx`Changes are recorded as ${EDITOR}. `), mayChangeSaid(e.may_change), out);
  } catch { footer.textContent = ""; }
  refreshUndo();
}
// What is wrong or missing, in the person's own words. Kept on the server with where they were looking.
const tellBox = document.getElementById("tell");
function whereNow() {
  try {
    const c = map.getCenter();
    return { area: areaSelect.value || null, route: openRoute ? openRoute.code : null, fixing_the_line: fixing,
             centre: [Number(c.lng.toFixed(5)), Number(c.lat.toFixed(5))], zoom: Number(map.getZoom().toFixed(1)) };
  } catch { return {}; }
}
function renderTell(open = false, said = null, problem = null) {
  if (!open) {
    tellBox.replaceChildren(said ? `${said} ` : "",
      el("button", { class: "link", onclick: () => renderTell(true) }, said ? tx("Say something more") : tx("Something wrong or missing here?")));
    return;
  }
  const text = el("textarea", { rows: 4, maxlength: 2000, required: true, "aria-label": tx("What is wrong or missing"),
    placeholder: tx("What did you want to do, and what happened instead?") });
  tellBox.replaceChildren(el("form", { onsubmit: async e => {
      e.preventDefault();
      const message = text.value.trim();
      if (!message) return;
      try {
        await send("POST", "feedback", { message, context: whereNow(),
          ...(openRoute ? { about_type: "route", about_id: openRoute.id } : {}) });
        renderTell(false, tx("Kept for whoever looks after the tool."));
      } catch (err) { renderTell(true, null, err.message); tellBox.querySelector("textarea").value = message; }
    } },
    text,
    el("div", { style: "margin-top:4px" }, openRoute ? tx`${openRoute.code} and this part of the map are noted with it.` : tx("This part of the map is noted with it.")),
    problem ? el("div", { class: "error", role: "alert" }, tx`That was not kept: ${problem}`) : "",
    el("div", { class: "actions" }, el("button", { class: "btn main", type: "submit" }, tx("Send")),
      el("button", { class: "btn quiet", type: "button", onclick: () => renderTell() }, tx("Cancel")))));
  text.focus();
}
function startPick(hint, done) {
  pick = done;
  hintBox.textContent = tx`${hint} Press Esc to cancel.`;
  hintBox.hidden = false;
  map.getCanvas().style.cursor = "crosshair";
}
function endPick() { pick = null; hintBox.hidden = true; map.getCanvas().style.cursor = ""; }
