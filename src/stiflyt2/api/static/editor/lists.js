// The lists at the side: a route's row, the search, the season, the areas and whose routes they are, the report
// of them all, and what was found in an area.
"use strict";
// One row in any route list.
function routeRow(r) {
  return el("li", { class: "hit", tabindex: 0, "data-route": r.id, onclick: () => selectRoute(r.id),
                    onkeydown: e => { if (e.key === "Enter") selectRoute(r.id); } },
    el("span", { class: "code" }, r.label),
    el("span", { class: "grow", title: `${r.name || ""}, ${r.maintainer}` }, r.name || el("span", { class: "sub" }, r.maintainer || tx("no name"))),
    shapeTag(r), el("span", { class: "num" }, km(r.length_km)));
}
// A route of ours in the search: opened in its own season. It says where it is of the winter, discontinued or not
// published: such a route is in no list of the routes in use, and is found here.
function ownRow(r) {
  const open = async () => { if (r.season !== season) await chooseSeason(r.season); openOwnedRoute(r.id, true); };
  return el("li", { class: "hit", tabindex: 0, "data-route": r.id, onclick: open, onkeydown: e => { if (e.key === "Enter") open(); } },
    el("span", { class: "code" }, r.code), el("span", { class: "grow" }, r.name || el("span", { class: "sub" }, tx("no name"))),
    r.season === "winter" ? el("span", { class: "tag none" }, tx("Winter")) : "",
    r.discontinued ? el("span", { class: "tag none" }, tx("Discontinued")) : "",
    r.unpublished ? el("span", { class: "tag none" }, tx("Not published")) : "");
}
// Responsibility belongs to the stretch, so a route can have several maintainers.
function whoMaintains(list) {
  if (!list || !list.length) return [tx("not stated")];
  if (list.length === 1) return [whoLink(list[0].name)];
  return list.map(m => el("div", {}, whoLink(m.name), el("span", { class: "sub" }, `, ${km(m.length_m / 1000)}`)));
}
function shapeText(sh) {
  if (!sh || !sh.shape) return null;
  return { line: tx("one line"), loop: tx("loop"), branched: tx`${sh.ends} ends`, pieces: tx`${sh.pieces} pieces` }[sh.shape];
}
function shapeTag(r) {
  return r.shape && r.shape !== "line" ? el("span", { class: "tag" }, shapeText(r)) : null;
}
function spotsText(a) {
  if (a.ends === 1) return a.spread_m > 1 ? tx`one route end, ${a.spread_m} m away` : tx("one route end");
  return a.spots === 1 ? tx`${a.ends} route ends at one spot` + (a.spread_m > 1 ? tx`, ${a.spread_m} m away` : "")
                       : tx`${a.ends} route ends at ${a.spots} spots, up to ${a.spread_m} m away`;
}
const KIND = { hut: tx("Hut"), parking: tx("Parking"), junction: tx("Junction"), "dead end": tx("Dead end") };
function anchorRow(a) {
  return el("li", { class: "hit", tabindex: 0, onclick: () => showAnchor(a), onkeydown: e => { if (e.key === "Enter") showAnchor(a); } },
    el("span", { class: "grow", title: spotsText(a) }, a.name || KIND[a.kind], " ", el("span", { class: "sub" }, KIND[a.kind].toLowerCase())),
    el("span", { class: a.spots > 1 ? "tag" : "tag ok" }, a.spots > 1 ? tx`${a.spots} spots` : tx("one spot")));
}
function showAnchor(a) {
  go([a.lon, a.lat], 14.5);
  openAnchor(a.id, [a.lon, a.lat]);
}
async function openAnchor(id, lngLat, finding) {
  const body = el("div", { class: "pop" }, tx("Loading…"));
  new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(lngLat).setDOMContent(body).addTo(map);
  try {
    const a = await get(`anchors/${encodeURIComponent(id)}`);
    const spots = new Map();
    for (const e of a.route_ends) spots.set(e.spot, [...(spots.get(e.spot) || []), e]);
    // A hut or parking place has its own name. A junction or dead end has only the nearest place name, so it is asked for.
    const nameInput = el("input", { type: "text", value: a.name || "", maxlength: 120, "aria-label": tx("Name of the place"), placeholder: tx("Name of the place") });
    const make = async e => {
      e.preventDefault();
      const button = e.target.querySelector("button"); button.disabled = true;
      try { await adoptAnchor(a.id, nameInput.value.trim()); } catch (err) { body.append(el("div", { class: "error" }, tx`Not made a place: ${err.message}`)); button.disabled = false; }
    };
    body.replaceChildren(el("h3", {}, KIND[a.kind]),
      finding ? el("div", { style: "margin-bottom:5px" }, `${finding.label}: ${finding.text}`) : "",
      el("div", {}, el("strong", {}, a.name || tx("No name")),
        a.named ? "" : el("span", { class: "sub" }, tx(" (nearest place name)"))),
      el("div", { class: "sub" }, spotsText(a)),
      ...[...spots.values()].map(list => el("div", { style: "margin-top:5px" },
        el("span", { class: "sub" }, `${list[0].offset_m} m: `),
        ...list.flatMap((e, i) => [i ? ", " : "", el("button", { class: "link", title: e.name || "", onclick: () => selectRoute(e.route_id) }, e.label)]))),
      a.place_id ? el("div", { class: "actions" }, el("button", { class: "btn main", onclick: () => openPlace(a.place_id) }, tx("Open your place")))
        : LINES ? el("form", { onsubmit: make, style: "margin-top:8px" },
            a.named ? "" : el("label", { class: "sub" }, tx("Called"), nameInput),
            el("div", { class: "actions" }, el("button", { class: "btn main" }, tx("Make this a place")))) : "");
  } catch (err) { body.replaceChildren(el("div", { class: "error" }, tx`Could not load: ${err.message}`)); }
}

// Search: places and routes together, as you type.
const results = document.getElementById("results");
let searchTimer, searchSeq = 0, marker;
document.getElementById("q").addEventListener("input", e => {
  clearTimeout(searchTimer);
  const text = e.target.value.trim();
  if (text.length < 2) { results.hidden = true; return; }
  searchTimer = setTimeout(() => search(text), 250);
});
async function search(text) {
  const seq = ++searchSeq, c = map.getCenter();
  try {
    // Your own routes first, whatever their state and season: one laid out here is not in Turrutebasen at all.
    const [places, routes, ours] = await Promise.all([
      get("placenames", { q: text, lon: c.lng.toFixed(5), lat: c.lat.toFixed(5), limit: 8 }),
      get("routes", { q: text, limit: 8 }),
      get("search/ours", { q: text, limit: 8 }),
    ]);
    if (seq !== searchSeq) return;  // a newer search has been started
    results.replaceChildren();
    results.hidden = false;
    if (ours.length) results.append(el("h2", {}, tx("Your routes")), el("ul", { id: "found-ours" }, ...ours.map(ownRow)));
    if (routes.length) results.append(el("h2", { class: ours.length ? "next" : null }, tx("Routes in Turrutebasen")), el("ul", {}, ...routes.map(routeRow)));
    if (places.length) results.append(el("h2", { class: routes.length || ours.length ? "next" : null }, tx("Place names")),
      el("ul", {}, ...places.map(p => el("li", { class: "hit", tabindex: 0, onclick: () => showPlace(p),
          onkeydown: e => { if (e.key === "Enter") showPlace(p); } },
        el("span", { class: "grow" }, p.name, " ", el("span", { class: "sub" }, p.type || "")),
        el("span", { class: "num" }, p.municipality || "")))));
    if (!routes.length && !places.length && !ours.length) results.append(el("div", { class: "empty" }, tx`Nothing found for “${text}”.`));
  } catch (err) {
    results.hidden = false;
    results.replaceChildren(el("div", { class: "error" }, tx`Search failed: ${err.message}`));
  }
}
function showPlace(p) {
  if (marker) marker.remove();
  marker = new maplibregl.Marker({ color: C.selected }).setLngLat([p.lon, p.lat]).addTo(map);
  go([p.lon, p.lat], 13);
}

// The season: the summer's routes, or DNT's winter routes, which are routes of their own (ADR-006). What is listed,
// drawn, made and laid out is of it; Turrutebasen's own lines of the season are the ones shown.
let season = seasonAsked();
function showSeason() {
  document.body.classList.toggle("winter", season === "winter");
  document.getElementById("season").replaceChildren(seasonSwitch(season, chooseSeason));
  whenStyled(() => {
    // A winter route of yours: blue, thicker, on its white edge. The legend says so too.
    for (const id of ["yours-marked", "yours-unmarked"]) {
      map.setPaintProperty(id, "line-color", season === "winter" ? WINTER_COLOUR : C.sign);
      map.setPaintProperty(id, "line-width", ROUTE_WIDTH[season]);
    }
    map.setPaintProperty("yours-edge", "line-width", ROUTE_EDGE[season]);
    for (const g of GROUPS) if (g.seasonal) g.swatch_el.style.borderColor = season === "winter" ? WINTER_COLOUR : C.sign;
    for (const g of GROUPS) {
      const winterLine = g.ids.includes("winter-trails"), summerLine = g.ids.some(id => id.startsWith("trails-"));
      if (!g.box || !(winterLine || summerLine)) continue;
      g.box.checked = winterLine === (season === "winter");
      for (const id of g.ids) map.setLayoutProperty(id, "visibility", g.box.checked ? "visible" : "none");
    }
  });
}
async function chooseSeason(to) {
  if (openRoute || !selected.hidden) clearRoute();
  // The season is the new one once its areas and lines are here (meanwhile its sign turns at the top): the lines on
  // the map are never of one season in the other's colour.
  const areasOf = await get("areas", { season: to }).catch(() => []);
  season = to;
  seasonChosen(season);
  everyArea = areasOf;
  showSeason();
  await Promise.all([refreshOwned().catch(() => {}), chooseWho(whoSelect.value)]);
  if (areaSelect.value) loadArea(false);
}

// Area list.
const areaSelect = document.getElementById("area"), areaRoutes = document.getElementById("arearoutes");
// Whose routes: everybody's, or what one maintainer looks after. The choice narrows the list of areas and
// the report of every area side by side, and is remembered in this browser.
const whoSelect = document.getElementById("who"), reportBox = document.getElementById("report");
let everyArea = [], sideBySide = null;      // sideBySide: { maintainer, areas, all } as last fetched
const WHOSE = "stiflyt2.maintainer";
// Whether a route is this maintainer's, as the server compares names (domain/whose.py): no case, no "DNT | " in
// front. A route that says only "DNT" is DNT Oslo og omegn's where the server says so by the routes it meets
// ("home"); one of yours that says only "DNT" and meets other associations' routes is listed too, to be judged.
const whoseName = n => (n || "").trim().replace(/\s+/g, " ").replace(/^dnt ?\| ?/i, "").toLowerCase();
const looksAfter = (r, who) => (r.maintainers || []).some(m => whoseName(m) === whoseName(who))
  || (whoseName(who) === "dnt oslo og omegn" && (r.dnt === "home" || (r.dnt === "bare" && r.kind === "yours")));
function listAreas() {
  const chosen = areaSelect.value, mine = sideBySide && sideBySide.maintainer ? new Map(sideBySide.areas.map(a => [a.area, a.turrutebasen])) : null;
  areaSelect.replaceChildren(el("option", { value: "" }, tx("Choose an area prefix…")),
    ...everyArea.filter(a => !mine || mine.has(a.prefix)).map(a => {
      const t = mine && mine.get(a.prefix);
      const named = a.name ? `${a.prefix} – ${a.name}` : a.prefix;
      return el("option", { value: a.prefix }, t ? tx`${named}  (${t.routes} routes, ${Math.round(t.ground_m / 1000).toLocaleString(NUMBERS)} km of ground)`
                                                 : tx`${named}  (${a.routes} routes, ${a.km.toLocaleString(NUMBERS)} km)`); }));
  areaSelect.value = chosen;
}
// The areas side by side, per season and maintainer, as last read: coming back to one, shown at once and read anew.
const reportsKept = {};
async function chooseWho(name) {
  localStorage.setItem(WHOSE, name);
  for (const s of document.querySelectorAll("select.who, #who")) s.value = name;
  const key = `${season}|${name}`, kept = reportsKept[key];
  const reading = get("report", { ...(name ? { maintainer: name } : {}), season }).then(r => (reportsKept[key] = r)).catch(() => null);
  sideBySide = kept || await reading;
  if (kept) reading.then(r => {
    if (!r || `${season}|${whoSelect.value}` !== key) return;
    sideBySide = r; listAreas();
    if (!reportBox.hidden) showReport();
  });
  // An area the one chosen looks after nothing in is let go of: it is not among theirs, and its list would be empty.
  if (areaSelect.value && sideBySide && sideBySide.maintainer && !sideBySide.areas.some(a => a.area === areaSelect.value)) areaSelect.value = "";
  listAreas();
  othersToo = false;
  if (areaSelect.value) loadArea(true, true);       // the list of the area that is open follows the choice
  else loadArea(false);
  if (!reportBox.hidden) showReport();
}
function closeReport() { reportBox.hidden = true; document.getElementById("openreport").focus(); }
function showReport() {
  reportBox.hidden = false;
  if (!sideBySide) { reportBox.replaceChildren(el("p", {}, tx("Working it out…"))); return; }
  const k = m => m ? (m / 1000).toLocaleString(NUMBERS, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : "–";
  const n = v => v ? v.toLocaleString(NUMBERS) : "–";
  const cell = (text, more = "") => el("td", { class: (text === "–" ? "none " : "") + more }, text);
  const cells = r => { const t = r.turrutebasen, y = r.yours; return [
    cell(n(t.routes), "first"), cell(k(t.ground_m)), cell(k(t.marked_m)),
    cell(n(y.routes), "first"), cell(n(y.done)), cell(k(y.ground_m)), cell(k(y.marked_m), "strong"), cell(k(y.unmarked_m)), cell(k(y.unknown_m)), cell(k(y.glacier_m)), cell(k(y.water_m))]; };
  const open = a => { areaSelect.value = a; if (areaSelect.value !== a) { listAreas(); areaSelect.value = a; } areaSelect.dispatchEvent(new Event("change")); closeReport(); };
  const who = el("select", { class: "who", "aria-label": tx("Whose routes to show"), onchange: e => chooseWho(e.target.value) },
    ...[...whoSelect.options].map(o => el("option", { value: o.value, selected: o.value === whoSelect.value }, o.textContent)));
  const whom = sideBySide.maintainer;
  reportBox.replaceChildren(
    el("header", {}, el("h2", { id: "reporttitle" }, tx("Every area side by side")), who,
      el("button", { class: "btn", onclick: closeReport, title: tx("Escape does the same") }, tx("Back to the map"))),
    el("p", {}, tx("Kilometres of ground that routes cover. A stretch that several routes share is counted once in an area, and once in the sum where routes of two areas share it. "),
      whom ? tx`Only the ground ${whom} is said to maintain, in the areas where that is any. ` : "",
      tx("Ours is the routes in use: discontinued ones are left out. Choose an area to open it.")),
    el("table", {},
      el("thead", {},
        el("tr", {}, el("th", {}, ""), el("th", { colspan: 3, class: "first" }, tx("In Turrutebasen")), el("th", { colspan: 8, class: "first" }, tx("Ours, in use"))),
        el("tr", {}, el("th", { style: "text-align:left" }, tx("Area")),
          el("th", { class: "first" }, tx("routes")), el("th", {}, tx("ground")), el("th", {}, tx("marked")),
          el("th", { class: "first" }, tx("routes")), el("th", {}, tx("done")), el("th", {}, tx("ground")), el("th", {}, tx("marked")), el("th", {}, tx("not marked")), el("th", {}, tx("not said")), el("th", {}, tx("glacier")), el("th", {}, tx("water")))),
      el("tbody", {}, ...sideBySide.areas.map(r => el("tr", { tabindex: 0, title: tx`Open ${r.area}`, onclick: () => open(r.area), onkeydown: e => { if (e.key === "Enter") open(r.area); } },
        el("th", { scope: "row" }, r.area), ...cells(r)))),
      el("tfoot", {}, el("tr", {}, el("th", { scope: "row" }, sideBySide.areas.length === 1 ? "" : tx`All ${sideBySide.areas.length}`), ...cells(sideBySide.all)))),
    sideBySide.areas.length ? "" : el("p", {}, whom ? tx`${whom} is not said to maintain anything.` : tx("No routes are loaded.")));
}
document.getElementById("openreport").addEventListener("click", showReport);
whoSelect.addEventListener("change", e => chooseWho(e.target.value));
document.addEventListener("keydown", e => { if (e.key === "Escape" && !reportBox.hidden) { e.stopImmediatePropagation(); closeReport(); } }, true);
const PROBLEMS = { shape: tx("Not one line"), network: tx("Not joined in the network"), geometry: tx("Far from any mapped path or road"),
                   name: tx("Without a name"), place: tx("Places with several arrival spots"), code: tx("Temporary codes"), end: tx("Ends at no place") };
let findingPopup = null;
function showFinding(f, move = true) {
  if (findingPopup) findingPopup.remove();
  const settle = async accepted => {
    try {
      if (accepted) await send("DELETE", `findings/accepted?key=${encodeURIComponent(f.key)}`);
      else await send("POST", "findings/accepted", { key: f.key, kind: f.kind || "", label: f.label, text: f.text });
      findingPopup.remove(); loadArea(true);
    } catch (err) { sayTop(tx`Not saved: ${err.message}`); }
  };
  findingPopup = new maplibregl.Popup({ maxWidth: "300px" }).setLngLat([f.lon, f.lat])
    .setDOMContent(el("div", { class: "pop" }, el("h3", {}, f.label), el("div", {}, f.text),
      EDITOR && f.key ? el("div", { class: "actions" }, f.accepted
        ? el("button", { class: "btn", onclick: () => settle(true) }, tx("List it as a finding again"))
        : el("button", { class: "btn", title: tx("It is not listed as something to do any more"), onclick: () => settle(false) }, tx("This is right as it is"))) : "")).addTo(map);
  // A part that stands apart as a whole has no spot to go to: all of it is shown.
  if (move && f.bbox) map.fitBounds([[f.bbox[0], f.bbox[1]], [f.bbox[2], f.bbox[3]]], { padding: 90, maxZoom: 15, animate: !calm });
  else if (move) go([f.lon, f.lat], 15.5);
}
areaSelect.addEventListener("change", () => loadArea(false).then(() => { if (lost.wanted) lost.wanted = null; else showArea(); }, () => {}));
