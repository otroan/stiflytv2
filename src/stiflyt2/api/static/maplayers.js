// Layers on the map that the front page and the route editor both have: the photos, and DNT's trails without a route
// number. What they look like and what is said of them is here, once; each page has its own switches for them, and
// the choice (on or off) is one.
"use strict";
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
const UNNUMBERED_TEAL = "#00838f";
const UNNUMBERED_LAYERS = ["unnumbered-chosen", "unnumbered"];
const UNNUMBERED_FIRST = 15;            // trails listed before one asks for more
const lost = { area: null, found: null, problem: null, box: null, open: false, localOpen: false, shown: UNNUMBERED_FIRST, chosen: null, seq: 0,
  route: null };                        // how a route is made here, where the page can make one
const unnumberedLayers = () => [
  { id: "unnumbered-chosen", type: "line", source: "unnumbered", filter: ["==", ["get", "trail"], ""], layout: { "line-cap": "round", "line-join": "round", visibility: "none" },
    paint: { "line-color": "#ffd54f", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 6, 15, 13], "line-opacity": 0.85 } },
  { id: "unnumbered", type: "line", source: "unnumbered", layout: { "line-join": "round", visibility: "none" },
    paint: { "line-color": UNNUMBERED_TEAL, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 1.4, 15, 3.4], "line-dasharray": [3, 1] } },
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
