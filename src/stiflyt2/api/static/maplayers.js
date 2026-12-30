// Layers on the map that the front page and the route editor both have: the sign posts, the issues, the photos, the GPX
// tracks, the heritage sites, and DNT's trails without a route number. What they look like, what is said of them and
// the buttons that switch them are here, once; the choice (on or off) is one, kept in the browser. (The base maps are
// shared too: basemap.js.)
"use strict";
// ---- The buttons among the map's own that hide and show a layer. ----
const postMark = () => svg("svg", MARK,
  svg("path", { d: "M7 16V3", fill: "none", stroke: "currentColor", "stroke-width": 1.7, "stroke-linecap": "round" }),
  svg("path", { d: "M3.5 3.5h8.2l3 2.7-3 2.7H3.5z", fill: "none", stroke: "currentColor", "stroke-width": 1.5, "stroke-linejoin": "round" }));
const hutMark = () => svg("svg", MARK, svg("path", { d: "M9 2.6l6.4 4v8.6H2.6V6.6z", fill: "none", stroke: "currentColor", "stroke-width": 1.6, "stroke-linejoin": "round" }), svg("path", { d: "M2.6 13L15.4 7v8.2H2.6z", fill: "currentColor" }));
const MAP_SWITCHES = {
  huts: { key: "stiflyt2.huts", cls: "hut-switch", mark: () => hutMark(), hide: tx("Hide the huts on the map"), show: tx("Show the huts on the map") },
  posts: { key: "stiflyt2.posts", cls: "post-switch", mark: () => postMark(), hide: tx("Hide the sign posts on the map"), show: tx("Show the sign posts on the map") },
  photos: { key: "stiflyt2.photos", cls: "photo-switch", mark: () => photoMark(), hide: tx("Hide the photos on the map"), show: tx("Show the photos on the map") },
  tracks: { key: "stiflyt2.tracks", cls: "track-switch", mark: trackMark, hide: tx("Hide the GPX tracks on the map"), show: tx("Show the GPX tracks on the map") },
  heritage: { key: "stiflyt2.heritage", cls: "heritage-switch", mark: heritageMark, hide: tx("Hide the heritage sites on the map"), show: tx("Show the heritage sites on the map (drawn from zoom 12)") },
  unnumbered: { key: "stiflyt2.unnumbered", cls: "unnumbered-switch", mark: () => unnumberedMark(), hide: tx("Hide DNT's trails without a route number"), show: tx("Show DNT's trails without a route number") },
};
// A layer's button, and the control that puts it on the map (hidden until there is something to switch).
function mapSwitch(name, onclick) {
  const S = MAP_SWITCHES[name], button = el("button", { type: "button", class: S.cls, onclick }, S.mark());
  const control = { box: el("div", { class: "maplibregl-ctrl maplibregl-ctrl-group", hidden: "" }, button), onAdd() { return this.box; }, onRemove() { this.box.remove(); } };
  return [button, control];
}
function saySwitch(name, button, on) {
  button.setAttribute("aria-pressed", String(on));
  button.title = on ? MAP_SWITCHES[name].hide : MAP_SWITCHES[name].show;
  button.setAttribute("aria-label", button.title);
}

// ---- The signs: a post with a board at each sign site. ----
const kmText = km => km === null ? "" : `${km < 10 ? km.toFixed(1).replace(".", ",") : Math.round(km)} km`;      // as a sign says it
// A site with no name is told by its routes, and by what it lies near, where something near has a name.
const siteLabel = s => s.name || `${s.free ? tx("On") : tx("Junction of")} ${s.routes.join(", ")}${s.near ? tx`, by ${s.near.name}` : ""}`;
// What hangs at a site, in a line: for the map's tip and for an issue reported by it.
function signsSaid(s, most = 5) {
  if (s.no_signs) return tx("No signs here");
  const hang = s.posts.filter(p => !p.taken_out).flatMap(p => p.signs.filter(g => !g.taken_out));
  if (!hang.length) return tx("No signs");
  const told = hang.slice(0, most).map(g => `${g.text || tx("a place with no name")}${g.km !== null && g.km !== undefined ? ` ${kmText(g.km)}` : ""}`).join(", ");
  return `${many(hang.length, "sign", "signs")}: ${told}${hang.length > most ? tx`, and ${hang.length - most} more` : ""}`;
}
const onOrder = s => s.posts.reduce((n, p) => n + (p.taken_out ? 0 : (p.name_sign && p.name_sign.to_order ? 1 : 0) + p.signs.filter(g => g.to_order && !g.taken_out).length), 0);
const waiting = s => s.posts.reduce((n, p) => n + (p.taken_out ? 0 : (p.name_sign && p.name_sign.ordered && !p.name_sign.ordered.up ? 1 : 0) + p.signs.filter(g => g.ordered && !g.ordered.up && !g.taken_out).length), 0);
// A sign post, among the routes and what one looks at them through: a post with a board, standing on its spot and
// tall enough to show over the photos taken there and the issues reported there. Drawn here, as the map has no
// such sign. The board is coloured by what goes on at the site, as the circles among the signs are.
const POST_BOARDS = { "": "#fff", verified: "#bfe6cc", order: "#e65100", waiting: "#00796b", none: "#b9c1c7" };
function postImage(fill) {
  const k = document.createElement("canvas"), g = k.getContext("2d");
  k.width = 64; k.height = 80;
  const board = () => { g.beginPath(); g.moveTo(20, 7); g.lineTo(47, 7); g.lineTo(59, 18); g.lineTo(47, 29); g.lineTo(20, 29); g.closePath(); };
  const post = from => { g.beginPath(); g.moveTo(32, from); g.lineTo(32, 75); g.stroke(); };
  g.lineJoin = "round"; g.lineCap = "round";
  g.strokeStyle = "#fff"; g.lineWidth = 10; post(20);              // a white edge, to stand out from the lines of the map
  g.lineWidth = 8; board(); g.stroke();
  g.strokeStyle = css("--ink"); g.lineWidth = 5; post(26);
  g.fillStyle = fill; g.strokeStyle = css("--sign"); g.lineWidth = 3.5; board(); g.fill(); g.stroke();
  return g.getImageData(0, 0, k.width, k.height);
}
const POST_SIZES = [10, 0.6, 13, 0.85, 15, 1];       // zoom, size: the post grows as one comes nearer
// The sign post whose board the pointer is on, if any. The board stands over whatever else is at the spot (photos,
// an issue), so there it is the post that is meant; at its foot it is those, as they lie on the spot itself.
function postBoardAt(point) {
  if (!map.getLayer("site-posts") || map.getLayoutProperty("site-posts", "visibility") !== "visible") return null;
  const z = map.getZoom(), [z0, s0, z1, s1, z2, s2] = POST_SIZES;
  const size = z <= z0 ? s0 : z <= z1 ? s0 + (z - z0) / (z1 - z0) * (s1 - s0) : z <= z2 ? s1 + (z - z1) / (z2 - z1) * (s2 - s1) : s2;
  for (const f of map.queryRenderedFeatures(point, { layers: ["site-posts"] })) {
    const foot = map.project(f.geometry.coordinates), dx = (point.x - foot.x) / size, dy = (point.y - foot.y) / size;
    if (dx >= -8 && dx <= 15 && dy >= -39 && dy <= -23) return f;
  }
  return null;
}
function addPostImages() { for (const [state, fill] of Object.entries(POST_BOARDS)) map.addImage(`signpost-${state}`, postImage(fill), { pixelRatio: 2 }); }
const postLayer = () => ({ id: "site-posts", type: "symbol", source: "sites", minzoom: 10,
    layout: { visibility: "none", "icon-image": ["concat", "signpost-", ["get", "state"]], "icon-anchor": "bottom", "icon-allow-overlap": true, "icon-ignore-placement": true,
              "icon-size": ["interpolate", ["linear"], ["zoom"], ...POST_SIZES],
              "text-field": ["step", ["zoom"], "", 11, ["get", "name"]], "text-font": ["Open Sans Semibold"], "text-size": 11, "text-anchor": "top", "text-offset": [0, 0.3], "text-optional": true },
    paint: { "text-color": css("--ink"), "text-halo-color": "#fff", "text-halo-width": 1.5 } });
const sitePoints = (sites, open) => ({ type: "FeatureCollection", features: sites.map(s => ({ type: "Feature",
  properties: { key: s.key, name: s.name || (s.near ? tx`by ${s.near.name}` : ""), state: s.no_signs ? "none" : onOrder(s) ? "order" : waiting(s) ? "waiting" : s.posts.some(p => !p.taken_out && p.signs.length) && s.posts.every(p => p.taken_out || p.verified || !p.signs.length) ? "verified" : "", open: s.key === open },
  geometry: { type: "Point", coordinates: [s.lon, s.lat] } })) });

// ---- The huts (the feature `huts`): the symbols DNT and UT.no use for what kind a hut is, drawn here: red DNT's, blue
// the others'. A filled house is staffed, a half-filled one self-service, an open one unstaffed. ----
const HUT_KINDS = { staffed: tx("Staffed"), self_service: tx("Self-service"), unstaffed: tx("Unstaffed"), food: tx("Food served"), day: tx("Day hut"),
  emergency: tx("Emergency shelter"), rental: tx("For rent"), closed: txAs("Closed", "a hut"), unknown: tx("Kind not known") };
const HUT_WHOSE = { dnt: "DNT", statskog: "Statskog", private: tx("Private"), unknown: tx("Not known whose") };
const HUT_COLOURS = { dnt: "#e30613", other: "#1f6fff", unknown: "#75808a" };
const hutColour = whose => whose === "dnt" ? "dnt" : whose === "unknown" ? "unknown" : "other";
const HOUSE = "M12 4.2l7.6 4.7v10.3H4.4V8.9z";
// The parts of a symbol, on a field of 24 by 24: filled (`f`) and outlined (`o`) in its colour, and drawn in white (`w`).
const HUT_PARTS = {
  staffed: [["f", HOUSE]], self_service: [["o", HOUSE], ["f", "M4.4 17L19.6 9.6v9.6H4.4z"]], unstaffed: [["o", HOUSE]],
  food: [["f", HOUSE], ["w", "M9 9v8M7.4 9v2.4q0 1.4 1.6 1.4t1.6-1.4V9M15.2 17V9q-1.8 1.4-1.8 4.2h1.8"]],
  day: [["o", "M12 5l7.8 14H4.2z"]], emergency: [["f", "M12 4l5.4 14H6.6z"], ["o", "M3.8 18.8h16.4"], ["wf", "M12 11.4l2 6.2h-4z"]],
  rental: [["f", HOUSE], ["w", "M8.9 15.1a1.9 1.9 0 1 1 .01 0M10.8 13.2h6v2M14.6 13.2v1.7"]], closed: [["f", HOUSE], ["w", "M9.4 10.8l5.2 5.2M14.6 10.8l-5.2 5.2"]],
  unknown: [["o", HOUSE], ["o", "M10.2 11.2q.2-1.7 1.9-1.7t1.8 1.5q0 1-1.1 1.6-.8.5-.8 1.3M12 16.4v.1"]],
};
// A symbol among words: in a list, in a popup.
const hutSymbol = (kind, whose, size = 20) => { const colour = HUT_COLOURS[hutColour(whose)];
  return svg("svg", { class: "hut-symbol", width: size, height: size, viewBox: "0 0 24 24", role: "img", "aria-label": `${HUT_KINDS[kind] || kind}, ${HUT_WHOSE[whose] || whose}` },
    ...(HUT_PARTS[kind] || HUT_PARTS.unknown).map(([how, d]) => svg("path", { d, fill: how === "f" ? colour : how === "wf" ? "#fff" : "none", stroke: how[0] === "w" ? "#fff" : colour,
      "stroke-width": how === "f" || how === "wf" ? 0.6 : how === "w" ? 1.6 : 2, "stroke-linejoin": "round", "stroke-linecap": "round" }))); };
function hutImage(kind, colour) {
  const k = document.createElement("canvas"), g = k.getContext("2d");
  k.width = k.height = 64;
  g.beginPath(); g.arc(30, 33, 28, 0, 7); g.fillStyle = "rgba(20,30,40,.28)"; g.fill();
  g.beginPath(); g.arc(32, 31, 28, 0, 7); g.fillStyle = "#fff"; g.fill();
  g.translate(32 - 24, 31 - 24.6); g.scale(2, 2); g.lineJoin = g.lineCap = "round";
  for (const [how, d] of HUT_PARTS[kind]) {
    const part = new Path2D(d);
    g.fillStyle = how === "wf" ? "#fff" : colour; g.strokeStyle = how[0] === "w" ? "#fff" : colour; g.lineWidth = how === "w" ? 1.6 : how === "o" ? 2.1 : 0.6;
    if (how === "f" || how === "wf") g.fill(part);
    g.stroke(part);
  }
  return g.getImageData(0, 0, 64, 64);
}
function addHutImages() { for (const kind of Object.keys(HUT_PARTS)) for (const [name, colour] of Object.entries(HUT_COLOURS)) map.addImage(`hut-${kind}-${name}`, hutImage(kind, colour), { pixelRatio: 2 }); }
// Ours and DNT's from far off, the others from nearer. The symbol stands over its spot: the point there is the place.
const hutLayer = () => ({ id: "huts", type: "symbol", source: "huts", minzoom: 7,
  filter: ["any", ["has", "ours"], ["all", ["==", ["get", "whose"], "dnt"], [">=", ["zoom"], 8]], [">=", ["zoom"], 11]],
  layout: { visibility: "none", "icon-image": ["concat", "hut-", ["get", "kind"], "-", ["get", "colour"]], "icon-anchor": "bottom", "icon-offset": [0, -4],
            "icon-size": ["interpolate", ["linear"], ["zoom"], 7, 0.45, 10, 0.7, 13, 1], "icon-allow-overlap": ["step", ["zoom"], false, 11, true], "icon-ignore-placement": ["step", ["zoom"], false, 11, true],
            "symbol-sort-key": ["case", ["has", "ours"], 0, ["==", ["get", "whose"], "dnt"], 1, 2],
            "text-field": ["step", ["zoom"], "", 12, ["case", ["has", "ours"], "", ["coalesce", ["get", "name"], ""]]], "text-font": ["Open Sans Semibold"], "text-size": 11, "text-anchor": "top", "text-offset": [0, 0.3], "text-optional": true },
  paint: { "text-color": "#37474f", "text-halo-color": "#fff", "text-halo-width": 1.5 } });
const huts = { all: null, box: null, area: null, found: null, open: false, problem: null, popup: null,
  may: () => ({ say: false, make: false }), after: null };       // what each page sets: what one may, and what follows a place made
async function loadHuts() {
  try { huts.all = await get("huts.geojson"); } catch { return; }
  const source = map.getSource("huts");
  if (source) source.setData({ type: "FeatureCollection", features: huts.all.features.map(f => ({ ...f,
    properties: { ...Object.fromEntries(Object.entries(f.properties).filter(([, v]) => v !== null)), colour: hutColour(f.properties.whose), ...(f.properties.place ? { ours: true } : {}) } })) });
}
const hutAt = point => map.getLayer("huts") && map.getLayoutProperty("huts", "visibility") === "visible" ? map.queryRenderedFeatures(point, { layers: ["huts"] })[0] || null : null;
const hutDay = d => new Date(`${d}T12:00:00`).toLocaleDateString(DATES, { day: "numeric", month: "short", year: "numeric" });
async function showHut({ place, number }, at) {
  if (huts.popup) huts.popup.remove();
  const box = el("div", { class: "hut-said" }, tx("Loading…"));
  huts.popup = new maplibregl.Popup({ maxWidth: "340px", offset: 8 }).setLngLat(at).setDOMContent(box).addTo(map);
  const fill = (h, problem) => box.replaceChildren(...hutSaid(h, fill, problem));
  try { fill(await get("huts/one", place ? { place } : { number })); } catch (err) { box.replaceChildren(el("div", { class: "error" }, err.message)); }
}
function hutSaid(h, fill, problem) {
  const may = huts.may(), U = h.utno, change = async request => {
    try { const now = await request(); await loadHuts(); if (huts.area) loadHutList(huts.area); if (now) fill(now); else huts.popup.remove(); }
    catch (err) { fill(h, err.message); }
  };
  const say = said => change(() => send("PUT", `huts/places/${h.place}`, said));
  const pick = (label, value, names, key) => el("label", { class: "sub", style: "display:block;margin-top:4px" }, label, " ",
    el("select", { onchange: e => say({ [key]: e.target.value || null }) }, el("option", { value: "" }, tx("As UT.no has it")),
      ...Object.entries(names).filter(([k]) => k !== "unknown").map(([k, word]) => el("option", { value: k, selected: h.said_by === "hand" && value === k ? "" : false }, word))));
  return [el("strong", { style: "display:flex;gap:6px;align-items:center" }, hutSymbol(h.kind, h.whose, 24), h.name || tx("A hut")),
    el("div", {}, `${HUT_KINDS[h.kind]}, ${HUT_WHOSE[h.whose]}`, h.said_by === "hand" ? el("span", { class: "sub" }, " ", tx("(said here)")) : ""),
    U && U.owner ? el("div", { class: "sub" }, U.owner) : "",
    U && U.open.length ? el("ul", { class: "sub", style: "margin:4px 0;padding-left:16px" }, ...U.open.map(o => el("li", o.now ? { style: "font-weight:600;color:var(--ink)" } : {}, o.now ? `${tx`Now: ${HUT_KINDS[o.kind].toLowerCase()}`}, ` : `${HUT_KINDS[o.kind]}: `,
      o.all_year ? tx("all year") : o.now && o.to ? tx`until ${hutDay(o.to)}` : o.from && o.to ? `${hutDay(o.from)} – ${hutDay(o.to)}` : tx("no days said"), o.beds ? `, ${many(o.beds, "bed", "beds")}` : "",
      o.key === "dnt-key" ? tx(", the DNT key") : ""))) : "",
    U && U.open_ended ? el("div", { class: "sub" }, tx`UT.no says nothing of its openings after ${hutDay(U.open_ended)}.`) : "",
    U ? el("div", { class: "sub" }, el("a", { href: U.address, target: "_blank", rel: "noopener" }, tx("Its page on UT.no")), U.booking ? " · " : "",
      U.booking ? el("a", { href: U.booking, target: "_blank", rel: "noopener" }, tx("Booking")) : "", U.changed ? tx`. Changed there ${hutDay(U.changed)}` : "") : "",
    U && U.gone_at ? el("div", { class: "error" }, tx("No longer on UT.no's list of huts.")) : "",
    h.maybe && may.say ? el("div", { style: "margin-top:6px" }, tx`Is it ${h.maybe.name || tx("the hut")} on UT.no?`, " ",
      el("a", { href: h.maybe.address, target: "_blank", rel: "noopener" }, tx("Look")), el("div", { class: "actions" },
        el("button", { class: "btn main", onclick: () => say({ number: h.maybe.number }) }, tx("Yes, it is that one")), el("button", { class: "btn", onclick: () => say({ number: null }) }, tx("No, another")))) : "",
    h.place && may.say ? el("details", { class: "how" }, el("summary", { class: "sub" }, tx("Say otherwise")), pick(tx("Kind"), h.kind, HUT_KINDS, "kind"), pick(tx("Whose"), h.whose, HUT_WHOSE, "whose")) : "",
    !h.place && may.make && h.name ? el("div", { class: "actions" }, el("button", { class: "btn main", title: tx("A route can then end at it, and signs point to it"),
      onclick: () => change(async () => { const made = await send("POST", `huts/${U.number}/place`); if (huts.after) huts.after(); return made; }) }, tx("Make it a place of ours"))) : "",
    !h.place && may.say && h.whose === "dnt" ? el("div", { class: "actions" }, el("button", { class: "btn", onclick: () => change(() => send("PUT", `huts/${U.number}/skip`, { skip: !h.skip })) }, h.skip ? tx("List it again") : tx("Not on our routes"))) : "",
    problem ? el("div", { class: "error" }, problem) : ""];
}
// What there is to settle of an area's huts, where a page has put the box.
async function loadHutList(area) {
  if (huts.area !== area) Object.assign(huts, { area, found: null });
  if (area) try { const got = await get("huts", { area }); if (huts.area !== area) return; huts.found = got; } catch { return; }
  if (huts.box) fillHutList(huts.box);
}
function hutBox() { huts.box = el("div", { id: "hut-list" }); fillHutList(huts.box); return huts.box; }
function fillHutList(box) {
  const F = huts.found, n = F ? F.unsure.length + F.unknown.length + F.new.length : 0;
  if (!n) { box.replaceChildren(); return; }
  const row = h => { const look = () => { go([h.lon, h.lat], 13); showHut(h.place ? { place: h.place } : { number: h.number }, [h.lon, h.lat]); };
    return el("li", { class: "hit", tabindex: 0, onclick: look, onkeydown: e => { if (e.key === "Enter") look(); } }, hutSymbol(h.kind || "unknown", h.whose || "unknown", 18),
      el("span", { class: "grow" }, h.name || tx`Hut ${h.number}`, h.maybe && h.maybe.name ? el("span", { class: "sub" }, ` ${h.maybe.name}?`) : h.owner ? el("span", { class: "sub" }, ` ${h.owner}`) : "")); };
  const part = (list, title, says) => list.length ? [el("div", { style: "font-weight:500;margin-top:6px" }, `${title} (${list.length})`), el("div", { class: "sub" }, says), el("ul", {}, ...list.map(row))] : [];
  box.replaceChildren(el("details", { class: "how", open: huts.open ? "" : false, ontoggle: e => { huts.open = e.target.open; } }, el("summary", {}, tx`Huts to look at (${n})`),
    ...part(F.unsure, tx("The same hut?"), tx("A hut on UT.no lies there under another name.")),
    ...part(F.unknown, tx("Kind not known"), tx("UT.no has no hut there: say what it is, or that it is no hut.")),
    ...part(F.new, tx("DNT's, and no place of ours"), tx("On UT.no, and not here: make it a place where a route goes to it."))));
}

// ---- The areas: their names on the map from far off, and the area whose routes lie nearest a spot. An area is its
// routes, not a piece of land: no border is drawn, and off the routes the nearest within AREA_REACH is meant. ----
const AREA_REACH = [5, 14, 30, 60];      // pixels: how near a route, tried from the nearest
const areaNamesLayer = () => ({ id: "area-names", type: "symbol", source: "area-names", maxzoom: 9.5,
  layout: { "text-field": ["get", "name"], "text-font": ["Open Sans Semibold"], "text-size": ["interpolate", ["linear"], ["zoom"], 4, 10, 8, 15], "text-max-width": 9, "text-padding": 4, "symbol-sort-key": ["-", 0, ["get", "routes"]] },
  paint: { "text-color": css("--ink"), "text-halo-color": "#fff", "text-halo-width": 2 } });
const areaNames = areas => ({ type: "FeatureCollection", features: (areas || []).filter(a => a.middle).map(a => ({ type: "Feature",
  properties: { area: a.area, name: a.name || a.area, routes: a.routes }, geometry: { type: "Point", coordinates: a.middle } })) });
// The letters of the area at a spot: by its name there, else by the routes nearest (`layers`: the layers they are drawn
// in, each with the areas it is of). One of `not` is passed over.
function areaAt(point, layers, { reach = AREA_REACH, not = null } = {}) {
  const on = layers.filter(id => map.getLayer(id)), named = map.getLayer("area-names") && map.queryRenderedFeatures(point, { layers: ["area-names"] })[0];
  if (named && named.properties.area !== not) return named.properties.area;
  for (const r of reach) {
    const near = new Map();
    for (const f of map.queryRenderedFeatures([[point.x - r, point.y - r], [point.x + r, point.y + r]], { layers: on })) {
      const of = (f.properties.areas || "").split("|").filter(Boolean);
      if (not && of.includes(not)) { if (r <= reach[0]) return null; continue; }
      if (of.length) near.set(of[0], (near.get(of[0]) || 0) + 1);
    }
    if (near.size) return [...near].sort((a, b) => b[1] - a[1])[0][0];
  }
  return null;
}
// What an area is called, and the small box that offers the way to it.
const areaCalled = a => a.name || a.area.toUpperCase();
function offerArea(a, at, go) {
  const popup = new maplibregl.Popup({ closeButton: false, maxWidth: "280px" }).setLngLat(at).setDOMContent(el("div", { class: "area-offer" },
    el("strong", {}, areaCalled(a)), el("div", { class: "sub" }, `${a.area}, ${many(a.routes, "route", "routes")}`),
    el("div", { class: "actions", style: "margin-top:6px" }, el("button", { class: "btn main", onclick: () => { popup.remove(); go(); } }, tx`Go to ${areaCalled(a)}`)))).addTo(map);
  return popup;
}

// ---- The issues (the feature `issues`): a spot, or a band along the parts of a route. ----
const NOTICE_RED = "#c62828", ISSUE_AMBER = "#ef8f00", ISSUE_DONE = "#9aa5ad";     // an issue: a notice to walkers, work, done
const ISSUE_KINDS = { clearing: tx("Clearing"), marking: tx("Marking"), sign: tx("Sign or post"), bridge: tx("Bridge"), wet: tx("Wet ground"), other: tx("Other"), closed: tx("Closed"), warning: tx("Warning") };
const isNotice = kind => kind === "closed" || kind === "warning";
const kindTag = e => el("span", { class: `tag issue ${isNotice(e.kind) ? "notice" : ""} ${e.open ? "" : "shut"}` }, ISSUE_KINDS[e.kind] || e.kind);
const entryLineLayer = () => ({ id: "entry-lines", type: "line", source: "entry-lines", layout: { visibility: "none", "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["case", ["!", ["get", "open"]], ISSUE_DONE, ["get", "notice"], NOTICE_RED, ISSUE_AMBER],
                 "line-width": ["interpolate", ["linear"], ["zoom"], 8, 5, 15, 14], "line-opacity": ["case", ["get", "chosen"], 0.7, 0.4] } });
const entryPointLayer = () => ({ id: "entries", type: "circle", source: "entries", layout: { visibility: "none" },
        paint: { "circle-radius": ["case", ["get", "chosen"], 9, ["get", "open"], 6.5, 4.5],
                 "circle-color": ["case", ["!", ["get", "open"]], ISSUE_DONE, ["get", "notice"], NOTICE_RED, ISSUE_AMBER],
                 "circle-stroke-color": ["case", ["get", "chosen"], css("--ink"), "#fff"], "circle-stroke-width": ["case", ["get", "chosen"], 3, 1.5] } });
const entrySays = (e, chosen) => ({ id: e.id, notice: e.notice, open: e.open, chosen: e.id === chosen });
const entryPoints = (list, chosen) => ({ type: "FeatureCollection", features: list.filter(e => e.lon !== null && e.about !== "part").map(e => ({ type: "Feature",
  properties: entrySays(e, chosen), geometry: { type: "Point", coordinates: [e.lon, e.lat] } })) });
const entryLines = (list, chosen) => ({ type: "FeatureCollection", features: list.flatMap(e => e.lines.map(coordinates => ({ type: "Feature",
  properties: entrySays(e, chosen), geometry: { type: "LineString", coordinates } }))) });

// ---- The GPX tracks (the feature `tracks`): the area's, thin and green; the one open is drawn apart. ----
const TRACK_GREEN = "#1a9641";     // a track somebody walked: green, the route editor's too (its --gpx)
const trackLayer = (id, source, visibility) => ({ id, type: "line", source, layout: { visibility, "line-cap": "round", "line-join": "round" },
  paint: { "line-color": TRACK_GREEN, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 1.5, 15, 3], "line-opacity": ["case", ["==", ["get", "open"], true], 0, 0.75] } });

// ---- The heritage sites, Riksantikvaren's, from zoom 12: a site filled, its edge, and the zone kept clear round it dashed. ----
const HERITAGE_PURPLE = "#7b1fa2", HERITAGE_LAYERS = ["heritage-fill", "heritage-line", "heritage-zone"];
const heritageSource = () => ({ type: "vector", minzoom: 12, maxzoom: 15, tiles: [`${API}tiles/heritage/{z}/{x}/{y}.mvt`], attribution: tx("© Riksantikvaren") });
function heritageLayers(visibility) {
  const of = { source: "heritage", "source-layer": "heritage", layout: { visibility } }, site = ["!=", ["get", "kind"], "sikringssone"];
  return [{ id: "heritage-fill", type: "fill", ...of, filter: site, paint: { "fill-color": HERITAGE_PURPLE, "fill-opacity": 0.3 } },
    { id: "heritage-line", type: "line", ...of, filter: site, paint: { "line-color": HERITAGE_PURPLE, "line-width": 1.2 } },
    { id: "heritage-zone", type: "line", ...of, filter: ["==", ["get", "kind"], "sikringssone"], paint: { "line-color": HERITAGE_PURPLE, "line-width": 1, "line-dasharray": [2, 2] } }];
}

// ---- The photos (the feature `photos`): where each was taken; those near each other are one circle. ----
const PHOTO_BLUE = "#3949ab";
const PHOTO_LAYERS = ["photos", "photo-groups", "photo-counts"];
const photoSource = () => ({ type: "geojson", data: { type: "FeatureCollection", features: [] }, cluster: true, clusterRadius: 42, clusterMaxZoom: 17 });
const photoLayers = () => [
  { id: "photo-groups", type: "circle", source: "photos", filter: ["has", "point_count"], layout: { visibility: "none" },
    paint: { "circle-radius": ["step", ["get", "point_count"], 11, 10, 14, 50, 18], "circle-color": PHOTO_BLUE, "circle-opacity": 0.9,
             "circle-stroke-color": "#fff", "circle-stroke-width": 2 } },
  { id: "photo-counts", type: "symbol", source: "photos", filter: ["has", "point_count"], layout: { visibility: "none",
      "text-field": ["get", "point_count_abbreviated"], "text-font": ["Open Sans Semibold"], "text-size": 12, "text-allow-overlap": true },
    paint: { "text-color": "#fff" } },
  { id: "photos", type: "circle", source: "photos", filter: ["!", ["has", "point_count"]], layout: { visibility: "none" },
    paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 4, 16, 6.5], "circle-color": PHOTO_BLUE, "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } },
];
const photoMark = () => svg("svg", MARK,
  svg("path", { d: "M2.5 6.2c0-.9.7-1.6 1.6-1.6h1.8l1.2-1.8h3.8l1.2 1.8h1.8c.9 0 1.6.7 1.6 1.6v6.6c0 .9-.7 1.6-1.6 1.6H4.1c-.9 0-1.6-.7-1.6-1.6z", fill: "none", stroke: "currentColor", "stroke-width": 1.5, "stroke-linejoin": "round" }),
  svg("circle", { cx: 9, cy: 9.4, r: 2.6, fill: "none", stroke: "currentColor", "stroke-width": 1.5 }));
const photoUrl = (p, size) => new URL(`photos/${p.id}/${size}`, API).href;
const whenTaken = p => p.taken_at ? new Date(p.taken_at).toLocaleString(DATES, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : null;
const photoPoints = list => ({ type: "FeatureCollection", features: list.filter(p => p.lon !== null && freshPhoto(p)).map(p => ({ type: "Feature",
  properties: { id: p.id }, geometry: { type: "Point", coordinates: [p.lon, p.lat] } })) });
// How old the photos and tracks shown may be (decided 2026-12-23: nothing is deleted; older ones can be left out of
// what is shown): every one, or those of the last years. One's own choice, kept in the browser.
let newerThan = Number(localStorage.getItem("stiflyt2.newer")) || 0;
function fresh(iso) {
  if (!newerThan || !iso) return true;
  const since = new Date(); since.setFullYear(since.getFullYear() - newerThan);
  return new Date(iso) >= since;
}
const freshPhoto = p => fresh(p.taken_at || p.made_at);
// A circle of photos: a click comes nearer, until they part; photos taken at one spot are shown together. (Each page
// has the photos, `photosAll`, and shows them its own way, `showPhoto`.)
async function openGroup(group) {
  const source = map.getSource("photos"), id = group.properties.cluster_id;
  try {
    const zoom = await source.getClusterExpansionZoom(id);
    if (zoom <= 17 && zoom > map.getZoom()) { map.easeTo({ center: group.geometry.coordinates, zoom, animate: !calm }); return; }
    const leaves = await source.getClusterLeaves(id, 200, 0);
    const list = leaves.map(f => (photosAll || []).find(p => p.id === f.properties.id)).filter(Boolean);
    if (list.length) showPhoto(list, 0);
  } catch { /* the map is as it was */ }
}

// ---- DNT's trails without a route number (the feature `unnumbered`): on the map, and as a list, of an area or of an
// association. Each can be made a route of (in the route editor), or said to be a near route, or not ours. ----
const UNNUMBERED_VIOLET = "#6200ea";      // no other line on either map has it
const UNNUMBERED_LAYERS = ["unnumbered-chosen", "unnumbered-near", "unnumbered"];
const UNNUMBERED_FIRST = 15;            // trails listed before one asks for more
const lost = { of: null, found: null, problem: null, box: null, open: false, shown: UNNUMBERED_FIRST, chosen: null, seq: 0, unfolded: new Set(),
  wanted: null, areas: null,            // the trail the address asks for; and how far they go by association, once asked
  route: null };                        // how a route is made here, where the page can make one
const unnumberedLayers = () => {
  const width = ["interpolate", ["linear"], ["zoom"], 8, 1.4, 15, 3.4], near = ["==", ["get", "kind"], "near"];
  return [
    { id: "unnumbered-chosen", type: "line", source: "unnumbered", filter: ["==", ["get", "trail"], ""], layout: { "line-cap": "round", "line-join": "round", visibility: "none" },
      paint: { "line-color": "#ffd54f", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 6, 15, 13], "line-opacity": 0.85 } },
    { id: "unnumbered-near", type: "line", source: "unnumbered", filter: near, layout: { "line-cap": "round", "line-join": "round", visibility: "none" }, paint: { "line-color": UNNUMBERED_VIOLET, "line-width": width } },
    { id: "unnumbered", type: "line", source: "unnumbered", filter: ["!", near], layout: { "line-join": "round", visibility: "none" },
      paint: { "line-color": UNNUMBERED_VIOLET, "line-width": width, "line-dasharray": [3, 1] } },
  ];
};
const unnumberedMark = () => svg("svg", MARK,
  svg("path", { d: "M3 15c2-4 1-6 4-8", fill: "none", stroke: "currentColor", "stroke-width": 1.7, "stroke-linecap": "round", "stroke-dasharray": "3 2.2" }),
  svg("path", { d: "M9 5.6a3 3 0 1 1 4.4 2.7c-.9.5-1.4 1-1.4 2", fill: "none", stroke: "currentColor", "stroke-width": 1.6, "stroke-linecap": "round" }),
  svg("circle", { cx: 12, cy: 13.4, r: 1, fill: "currentColor" }));
// Those of an area ({ area }) or of an association ({ association }), asked for; `of` null: none.
async function loadUnnumbered(of) {
  const same = JSON.stringify(of) === JSON.stringify(lost.of), seq = ++lost.seq;
  if (!same) Object.assign(lost, { of, found: null, problem: null, shown: UNNUMBERED_FIRST, chosen: null });
  drawUnnumbered();
  if (!of) return;
  try { const got = await get("unnumbered", of); if (seq !== lost.seq) return; lost.found = got; lost.problem = null; }
  catch (err) { if (seq !== lost.seq) return; lost.problem = err.message; }
  drawUnnumbered();
  const asked = lost.wanted && trailsFound().find(t => t.id === lost.wanted);
  if (asked) lookAtTrail(asked);
}
const trailsFound = () => lost.found ? [...lost.found.trails, ...lost.found.near] : [];
// What a trail is called: its name in Turrutebasen, else the huts it reaches, else the nearest name.
const trailCalled = t => t.name || (t.huts.length ? tx`To ${t.huts.join(", ")}` : t.near ? tx`By ${t.near}` : tx("A trail with no name"));
// What more there is to say of where it goes: a building it passes may be a hut nobody has made a place of ours.
const trailReaches = t => [t.name && t.huts.length ? tx`Reaches ${t.huts.join(", ")}` : "", t.buildings.length && !t.huts.length ? tx`Passes ${t.buildings.slice(0, 4).join(", ")}: a hut?` : ""].filter(Boolean).join(". ");
const trailWhose = t => (t.maintainer || "DNT").replace(/^DNT ?\| ?/i, "") + (t.parent ? ` (${t.parent})` : "");
function drawUnnumbered() {
  const source = map.getSource("unnumbered");
  if (source) {
    source.setData({ type: "FeatureCollection", features: trailsFound().flatMap(t => t.segments.map(s => (
      { type: "Feature", properties: { trail: t.id, kind: t.kind || "", segment: s.id }, geometry: s.geometry }))) });
    map.setFilter("unnumbered-chosen", ["==", ["get", "trail"], lost.chosen || ""]);
  }
  if (lost.box) fillUnnumbered(lost.box);
}
function lookAtTrail(t) {
  lost.chosen = t.id;
  if (!t.kind) lost.open = true;        // the list says what can be done with it
  drawUnnumbered();
  const at = t.segments.flatMap(s => s.geometry.type === "LineString" ? s.geometry.coordinates : s.geometry.coordinates.flat());
  const lon = at.map(c => c[0]), lat = at.map(c => c[1]);
  map.fitBounds([[Math.min(...lon), Math.min(...lat)], [Math.max(...lon), Math.max(...lat)]], { padding: 60, maxZoom: 15, animate: !calm });
}
async function sayTrail(segments, kind) {
  try { await send("PUT", "unnumbered/said", { segments, kind }); lost.problem = null; }
  catch (err) { lost.problem = err.message; drawUnnumbered(); return; }
  lost.areas = null;
  await loadUnnumbered(lost.of);
}
// The ways there are with a trail, as buttons. On the front page the way to make a route of it leads to the editor.
function trailWays(t, segments, before = () => {}) {
  const say = kind => e => { e.stopPropagation(); e.target.disabled = true; before(); sayTrail(segments.map(s => s.id), kind); };
  if (t.kind) return [el("button", { class: "btn", title: tx("It is listed again, among those nobody has said anything of"), onclick: say(null) }, tx("Put it back on the list"))];
  const area = t.areas[0];
  return [lost.route ? el("button", { class: "btn main", title: tx("Click where the route starts and where it goes: it is laid along this trail"), onclick: e => { e.stopPropagation(); before(); lookAtTrail(t); lost.route(t); } }, tx("Make a route here"))
      : area ? el("a", { class: "btn main", href: `/ruter?area=${area}&trail=${t.id}`, title: tx("In the route editor"), onclick: e => e.stopPropagation() }, tx("Make a route of it")) : "",
    el("button", { class: "btn", title: tx("DNT's, with its name and association, but with no route number, and in no area's numbers"), onclick: say("near") }, tx("Near route")),
    el("button", { class: "btn", title: tx("It is not listed again. This can be taken back."), onclick: say("not_ours") }, tx("Not ours"))];
}
// The list, where a page has put its box (`unnumberedBox`); filled anew when what it says changes.
function unnumberedBox() { lost.box = el("div", { id: "unnumbered-list" }); fillUnnumbered(lost.box); return lost.box; }
function fillUnnumbered(box) {
  const F = lost.found;
  if (!lost.of || (!F && !lost.problem) || (F && !F.trails.length && !F.near.length && !F.not_ours.length)) { box.replaceChildren(); return; }
  const row = t => {
    const look = () => lookAtTrail(t), reaches = trailReaches(t);
    return el("li", { class: "hit" + (lost.chosen === t.id ? " current" : ""), "data-trail": t.id, tabindex: 0, title: tx("Show it on the map"), onclick: look, onkeydown: e => { if (e.key === "Enter" && e.target === e.currentTarget) look(); } },
      el("span", { class: "grow", style: "white-space:normal" }, t.huts.length ? el("strong", {}, trailCalled(t)) : trailCalled(t),
        reaches ? el("div", { class: "sub" }, reaches) : "",
        el("div", { class: "sub" }, [`${km(t.length_m / 1000)}`, trailWhose(t), F.association ? (t.areas.length ? t.areas.join(", ") : tx("in no area")) : ""].filter(Boolean).join(", ")),
        lost.chosen === t.id || t.kind === "not_ours" ? el("div", { class: "actions" }, ...trailWays(t, t.segments)) : ""));
  };
  const said = (kind, title) => F && F[kind].length ? el("details", { open: lost.unfolded.has(kind) ? "" : false, ontoggle: e => { if (e.target.open) lost.unfolded.add(kind); else lost.unfolded.delete(kind); } },
    el("summary", { style: "font-weight:500" }, title(F[kind].length)), el("ul", {}, ...F[kind].map(row))) : "";
  box.replaceChildren(el("details", { class: "how", open: lost.open ? "" : false, ontoggle: e => { if (e.target === e.currentTarget) lost.open = e.target.open; } },
    el("summary", {}, F ? tx`DNT trails without a route number (${F.trails.length})` : tx("DNT trails without a route number")),
    lost.problem ? el("div", { class: "error" }, lost.problem) : "",
    F ? el("div", { class: "sub" }, tx`${km(F.length_m / 1000)} that Turrutebasen says is DNT's, under no route number, and that none of your routes runs over. Those that reach a hut come first. Choose one to say what it is: a route that is missing, a near route, or not ours.`) : "",
    F ? el("ul", {}, ...F.trails.slice(0, lost.shown).map(row)) : "",
    F && F.trails.length > lost.shown ? el("div", { class: "actions" }, el("button", { class: "btn", onclick: () => { lost.shown += 50; drawUnnumbered(); } }, tx`Show more (${F.trails.length - lost.shown} left)`)) : "",
    said("near", n => tx`Near routes (${n})`), said("not_ours", n => tx`Not ours (${n})`)));
}
// The trail at a spot on the map, where they are shown, and what is said of it there.
function trailAt(box) {
  if (!lost.found || !map.getLayer("unnumbered") || map.getLayoutProperty("unnumbered", "visibility") !== "visible") return null;
  const hit = map.queryRenderedFeatures(box, { layers: ["unnumbered", "unnumbered-near"] })[0], t = hit && trailsFound().find(x => x.id === hit.properties.trail);
  return t ? { trail: t, segment: t.segments.find(s => s.id === hit.properties.segment) } : null;
}
const trailKind = t => t.kind === "near" ? tx("Near route") : tx("DNT trail without a route number");
function trailSaid({ trail: t, segment: s }, done) {
  const reaches = trailReaches(t), one = el("input", { type: "checkbox" }), ways = el("div", { class: "actions" });
  const fill = () => ways.replaceChildren(...trailWays(t, one.checked ? [s] : t.segments, done));
  one.addEventListener("change", fill);
  fill();
  return el("div", { class: "trail-said" }, el("strong", {}, trailKind(t)), el("div", {}, trailCalled(t)), reaches ? el("div", { class: "sub" }, reaches) : "",
    el("div", { class: "sub" }, tx`${trailWhose(t)}. ${km(t.length_m / 1000)} in all. In Turrutebasen: ${t.codes.join(", ")}.`),
    t.segments.length > 1 ? el("label", { class: "sub", style: "display:block;margin-top:6px" }, one, " ", tx`Say it of this stretch only (${Math.round(s.length_m)} m)`) : "",
    ways, el("div", { class: "actions" }, el("button", { class: "btn", onclick: () => { done(); lookAtTrail(t); } }, tx("Show all of it"))));
}
