// Layers on the map that the front page and the route editor both have: the sign posts, the issues, the photos, the GPX
// tracks, the heritage sites, and DNT's trails without a route number. What they look like, what is said of them and
// the buttons that switch them are here, once; the choice (on or off) is one, kept in the browser. (The base maps are
// shared too: basemap.js.)
"use strict";
// ---- The buttons among the map's own that hide and show a layer. ----
const postMark = () => svg("svg", MARK,
  svg("path", { d: "M7 16V3", fill: "none", stroke: "currentColor", "stroke-width": 1.7, "stroke-linecap": "round" }),
  svg("path", { d: "M3.5 3.5h8.2l3 2.7-3 2.7H3.5z", fill: "none", stroke: "currentColor", "stroke-width": 1.5, "stroke-linejoin": "round" }));
const MAP_SWITCHES = {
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
const POST_BOARDS = { "": "#fff", order: "#e65100", waiting: "#00796b", none: "#b9c1c7" };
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
  properties: { key: s.key, name: s.name || (s.near ? tx`by ${s.near.name}` : ""), state: s.no_signs ? "none" : onOrder(s) ? "order" : waiting(s) ? "waiting" : "", open: s.key === open },
  geometry: { type: "Point", coordinates: [s.lon, s.lat] } })) });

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

// ---- DNT's trails without a route number (the feature `unnumbered`): on the map, and as a list of the area's. ----
const UNNUMBERED_VIOLET = "#6200ea";      // no other line on either map has it
const UNNUMBERED_LAYERS = ["unnumbered-chosen", "unnumbered"];
const UNNUMBERED_FIRST = 15;            // trails listed before one asks for more
const lost = { area: null, found: null, problem: null, box: null, open: false, localOpen: false, shown: UNNUMBERED_FIRST, chosen: null, seq: 0,
  route: null };                        // how a route is made here, where the page can make one
const unnumberedLayers = () => [
  { id: "unnumbered-chosen", type: "line", source: "unnumbered", filter: ["==", ["get", "trail"], ""], layout: { "line-cap": "round", "line-join": "round", visibility: "none" },
    paint: { "line-color": "#ffd54f", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 6, 15, 13], "line-opacity": 0.85 } },
  { id: "unnumbered", type: "line", source: "unnumbered", layout: { "line-join": "round", visibility: "none" },
    paint: { "line-color": UNNUMBERED_VIOLET, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 1.4, 15, 3.4], "line-dasharray": [3, 1] } },
];
const unnumberedMark = () => svg("svg", MARK,
  svg("path", { d: "M3 15c2-4 1-6 4-8", fill: "none", stroke: "currentColor", "stroke-width": 1.7, "stroke-linecap": "round", "stroke-dasharray": "3 2.2" }),
  svg("path", { d: "M9 5.6a3 3 0 1 1 4.4 2.7c-.9.5-1.4 1-1.4 2", fill: "none", stroke: "currentColor", "stroke-width": 1.6, "stroke-linecap": "round" }),
  svg("circle", { cx: 12, cy: 13.4, r: 1, fill: "currentColor" }));
// The area's, asked for; none for an area of the winter, or for one without the feature.
async function loadUnnumbered(area, may) {
  const wanted = may && /^[a-z]{3}$/.test(area || "") ? area : null, seq = ++lost.seq;
  if (wanted !== lost.area) Object.assign(lost, { area: wanted, found: null, problem: null, shown: UNNUMBERED_FIRST, chosen: null });
  drawUnnumbered();
  if (!wanted) return;
  try { const got = await get("unnumbered", { area: wanted }); if (seq !== lost.seq) return; lost.found = got; lost.problem = null; }
  catch (err) { if (seq !== lost.seq) return; lost.problem = err.message; }
  drawUnnumbered();
}
// Where a trail is: the huts it reaches, else the nearest name.
const trailCalled = t => t.huts.length ? t.huts.join(", ") : t.near ? tx`By ${t.near}` : tx("A trail with no name");
const trailWhose = t => (t.maintainer || "DNT").replace(/^DNT ?\| ?/i, "");
function drawUnnumbered() {
  const source = map.getSource("unnumbered");
  if (source) {
    source.setData({ type: "FeatureCollection", features: (lost.found ? lost.found.trails : []).flatMap(t => t.segments.map(s => (
      { type: "Feature", properties: { trail: t.id, segment: s.id, length_m: s.length_m }, geometry: s.geometry }))) });
    map.setFilter("unnumbered-chosen", ["==", ["get", "trail"], lost.chosen || ""]);
  }
  if (lost.box) fillUnnumbered(lost.box);
}
function lookAtTrail(t) {
  lost.chosen = t.id;
  if (!t.local) lost.open = true;         // the list says what can be done with it
  drawUnnumbered();
  const at = t.segments.flatMap(s => s.geometry.type === "LineString" ? s.geometry.coordinates : s.geometry.coordinates.flat());
  const lon = at.map(c => c[0]), lat = at.map(c => c[1]);
  map.fitBounds([[Math.min(...lon), Math.min(...lat)], [Math.max(...lon), Math.max(...lat)]], { padding: 60, maxZoom: 15, animate: !calm });
}
async function sayLocal(segments, local) {
  try { await send("PUT", "unnumbered/local", { segments, local }); lost.problem = null; }
  catch (err) { lost.problem = err.message; drawUnnumbered(); return; }
  await loadUnnumbered(lost.area, true);
}
// The list, where a page has put its box (`unnumberedBox`); filled anew when what it says changes.
function unnumberedBox() { lost.box = el("div", { id: "unnumbered-list" }); fillUnnumbered(lost.box); return lost.box; }
function fillUnnumbered(box) {
  const F = lost.found;
  if (!lost.area || (!F && !lost.problem) || (F && !F.trails.length && !F.local.length)) {
    box.replaceChildren(); return;
  }
  const row = t => {
    const look = () => lookAtTrail(t);
    return el("li", { class: "hit" + (lost.chosen === t.id ? " current" : ""), "data-trail": t.id, tabindex: 0, title: tx("Show it on the map"), onclick: look, onkeydown: e => { if (e.key === "Enter" && e.target === e.currentTarget) look(); } },
      el("span", { class: "grow", style: "white-space:normal" }, t.huts.length ? el("strong", {}, trailCalled(t)) : trailCalled(t),
        el("div", { class: "sub" }, `${km(t.length_m / 1000)}, ${trailWhose(t)}`),
        lost.chosen === t.id || t.local ? el("div", { class: "actions" },
          !t.local && lost.route ? el("button", { class: "btn main", title: tx("Click where the route starts and where it goes: it is laid along this trail"), onclick: e => { e.stopPropagation(); lookAtTrail(t); lost.route(t); } }, tx("Make a route here")) : "",
          el("button", { class: "btn", title: t.local ? tx("It is listed again") : tx("A local trail, not a numbered route: it is not asked about again. This can be taken back."),
            onclick: e => { e.stopPropagation(); e.target.disabled = true; sayLocal(t.segments.map(s => s.id), !t.local); } }, t.local ? tx("Not local after all") : tx("Local, not ours"))) : ""));
  };
  box.replaceChildren(el("details", { class: "how", open: lost.open ? "" : false, ontoggle: e => { if (e.target === e.currentTarget) lost.open = e.target.open; } },
    el("summary", {}, F ? tx`DNT trails without a route number (${F.trails.length})` : tx("DNT trails without a route number")),
    lost.problem ? el("div", { class: "error" }, lost.problem) : "",
    F ? el("div", { class: "sub" }, tx`${km(F.length_m / 1000)} that Turrutebasen says is DNT's, under no route number, and that none of your routes runs over. Those that reach a hut come first. Many are local trails; some may be a route that is missing.`) : "",
    F ? el("ul", {}, ...F.trails.slice(0, lost.shown).map(row)) : "",
    F && F.trails.length > lost.shown ? el("div", { class: "actions" }, el("button", { class: "btn", onclick: () => { lost.shown += 50; drawUnnumbered(); } }, tx`Show more (${F.trails.length - lost.shown} left)`)) : "",
    F && F.local.length ? el("details", { open: lost.localOpen ? "" : false, ontoggle: e => { e.stopPropagation(); lost.localOpen = e.target.open; } },
      el("summary", { style: "font-weight:500" }, tx`Said to be local (${F.local.length})`), el("ul", {}, ...F.local.map(row))) : ""));
}
// The trail at a spot on the map, where they are shown, and what is said of it there.
function trailAt(box) {
  if (!lost.found || !map.getLayer("unnumbered") || map.getLayoutProperty("unnumbered", "visibility") !== "visible") return null;
  const hit = map.queryRenderedFeatures(box, { layers: ["unnumbered"] })[0], t = hit && lost.found.trails.find(x => x.id === hit.properties.trail);
  return t ? { trail: t, segment: t.segments.find(s => s.id === hit.properties.segment) } : null;
}
function trailSaid({ trail: t, segment: s }, done) {
  const say = ids => () => { done(); sayLocal(ids, true); };
  return el("div", { class: "trail-said" }, el("strong", {}, tx("DNT trail without a route number")),
    el("div", {}, trailCalled(t)),
    el("div", { class: "sub" }, tx`${trailWhose(t)}. ${km(t.length_m / 1000)} hangs together here. In Turrutebasen: ${t.codes.join(", ")}.`),
    el("div", { class: "actions" },
      lost.route ? el("button", { class: "btn main", onclick: () => { done(); lost.route(t); } }, tx("Make a route here")) : "",
      el("button", { class: "btn", onclick: () => { done(); lookAtTrail(t); } }, tx("Show all of it")),
      t.segments.length > 1 ? el("button", { class: "btn", onclick: say([s.id]) }, tx`This stretch is local (${Math.round(s.length_m)} m)`) : "",
      el("button", { class: "btn", onclick: say(t.segments.map(x => x.id)) }, t.segments.length > 1 ? tx("All of it is local") : tx("Local, not ours"))));
}
