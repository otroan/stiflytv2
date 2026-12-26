// The route editor's map: its colours, its sources and layers, and the switches for them. A fault in the page
// is told to the server from here on.
"use strict";
translatePage();
document.getElementById("lang").replaceChildren(langSwitch());
const C = { trail: css("--trail"), path: css("--path"), road: css("--road"), heritage: css("--heritage"),
            parcel: css("--parcel"), selected: css("--selected"), together: css("--together"),
            apart: css("--apart"), meeting: css("--meeting"), sign: css("--sign"), osm: css("--osm"),
            water: css("--water"), ice: css("--ice"), gpx: css("--gpx") };
const MANUAL = "#ff1fce";      // a route on the manual list, for a person to look at: a glaring magenta band under it
const GONE = "#7a8691", IN_USE = ["!=", ["get", "discontinued"], true];    // a discontinued route is drawn apart
// A fault in this page is told to the server, where what the tool refuses is kept too. Each fault
// once, and not what the server has itself answered or a lost connection.
const toldFaults = new Set();
function tellFault(message, trace) {
  try {
    message = String(message || tx("a fault in the page")).slice(0, 2000);
    if (!EDITOR || toldFaults.size >= 10 || toldFaults.has(message)
        || /^[45]\d\d |Failed to fetch|NetworkError|Load failed/.test(message)) return;
    toldFaults.add(message);
    send("POST", "feedback", { kind: "failed", what: "page", message, trace: trace ? String(trace).slice(0, 8000) : null,
                               context: whereNow() }).catch(() => {});
  } catch {}
}
window.addEventListener("error", e => tellFault(e.message, e.error && e.error.stack));
window.addEventListener("unhandledrejection", e => tellFault(e.reason && e.reason.message || e.reason, e.reason && e.reason.stack));

const vector = (layer, minzoom) => ({
  type: "vector", minzoom, maxzoom: 15, tiles: [`${API}tiles/${layer}/{z}/{x}/{y}.mvt`],
  attribution: layer === "heritage" ? tx("© Riksantikvaren") : layer === "osm" ? tx("© OpenStreetMap contributors") : tx("© Kartverket"),
});
const width = (a, b) => ["interpolate", ["linear"], ["zoom"], 8, a, 15, b];

const LINES_FROM = 10;       // from this zoom the map holds the lines of the areas it shows (`refreshOwned`)
const map = new maplibregl.Map({
  container: "map", hash: true, center: [7.5, 61.7], zoom: 9, maxZoom: 18,
  style: {
    version: 8,
    glyphs: `${location.origin}/static/vendor/glyphs-1/{fontstack}/{range}.pbf`,
    sources: {
      ...baseSources(),
      trails: vector("trails", 7), winter: vector("winter", 7), paths: vector("paths", 11), roads: vector("roads", 11), osm: vector("osm", 11), info_points: vector("info_points", 10),
      heritage: vector("heritage", 12), parcels: vector("parcels", 13),
      anchors: vector("anchors", 8), meetings: vector("meetings", 11), end_links: vector("end_links", 12),
      selected: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      owned: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      ownedroutes: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      // All the routes of ours, as tiles: what the map shows of them below LINES_FROM, where it holds no lines.
      ownedtiles: { type: "vector", tiles: [routeTilesUrl(seasonAsked(), "")], maxzoom: 14 },
      findings: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      draft: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      held: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      corners: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      gpx: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      gpxpreview: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
    },
    layers: [
      ...baseLayers(),
      { id: "parcels", type: "line", source: "parcels", "source-layer": "parcels",
        paint: { "line-color": C.parcel, "line-width": 0.8, "line-opacity": 0.7 } },
      { id: "heritage-fill", type: "fill", source: "heritage", "source-layer": "heritage",
        filter: ["!=", ["get", "kind"], "sikringssone"],
        paint: { "fill-color": C.heritage, "fill-opacity": 0.3 } },
      { id: "heritage-line", type: "line", source: "heritage", "source-layer": "heritage",
        filter: ["!=", ["get", "kind"], "sikringssone"],
        paint: { "line-color": C.heritage, "line-width": 1.2 } },
      { id: "heritage-zone", type: "line", source: "heritage", "source-layer": "heritage",
        filter: ["==", ["get", "kind"], "sikringssone"],
        paint: { "line-color": C.heritage, "line-width": 1, "line-dasharray": [2, 2] } },
      { id: "selected-halo", type: "line", source: "selected",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": C.selected, "line-width": width(9, 16), "line-opacity": 0.75 } },
      // The route is a wide translucent band and the mapped path a thin line on
      // top of it, so that where the two coincide both can still be seen.
      // DNT's winter routes in Turrutebasen: a line staked for the season, over lakes and bogs as the ice lies.
      { id: "winter-trails", type: "line", source: "winter", "source-layer": "winter", layout: { "line-cap": "round" },
        paint: { "line-color": WINTER_COLOUR, "line-width": width(1.4, 2.8), "line-opacity": 0.85, "line-dasharray": [2, 1.2] } },
      { id: "trails-water", type: "line", source: "trails", "source-layer": "trails",
        filter: ["==", ["get", "water"], true],
        paint: { "line-color": C.water, "line-width": width(1.5, 3), "line-opacity": 0.8, "line-dasharray": [0.6, 1.6] } },
      { id: "trails-unmarked", type: "line", source: "trails", "source-layer": "trails",
        filter: ["all", ["!=", ["get", "marked"], true], ["!=", ["get", "water"], true]],
        paint: { "line-color": C.trail, "line-width": width(1.5, 5), "line-opacity": 0.7,
                 "line-dasharray": [2, 1.5] } },
      { id: "trails-marked", type: "line", source: "trails", "source-layer": "trails",
        filter: ["==", ["get", "marked"], true], layout: { "line-cap": "round" },
        paint: { "line-color": C.trail, "line-width": width(1.5, 5), "line-opacity": 0.7 } },
      // OpenStreetMap, to compare with: off until switched on. Not something the routes are laid on.
      { id: "osm-roads", type: "line", source: "osm", "source-layer": "osm", filter: ["!=", ["get", "on_foot"], true],
        layout: { "line-cap": "round", visibility: "none" },
        paint: { "line-color": C.osm, "line-width": width(0.8, 1.8), "line-opacity": 0.75, "line-dasharray": [3, 1] } },
      { id: "osm-paths", type: "line", source: "osm", "source-layer": "osm", filter: ["==", ["get", "on_foot"], true],
        layout: { "line-cap": "round", visibility: "none" },
        paint: { "line-color": C.osm, "line-width": width(1, 2.2) } },
      { id: "roads", type: "line", source: "roads", "source-layer": "roads",
        layout: { "line-cap": "round" },
        paint: { "line-color": C.road, "line-width": width(0.8, 1.8), "line-dasharray": [3, 1] } },
      { id: "paths", type: "line", source: "paths", "source-layer": "paths",
        layout: { "line-cap": "round" },
        paint: { "line-color": ["match", ["get", "kind"], "traktorveg", C.road, C.path],
                 "line-width": width(0.8, 1.8) } },
      { id: "info_points", type: "circle", source: "info_points", "source-layer": "info_points",
        paint: { "circle-radius": 3.5, "circle-color": "#ffffff", "circle-stroke-color": C.trail,
                 "circle-stroke-width": 1.5 } },
      // Where routes end: a line from each end to the anchor it belongs to.
      { id: "end_links", type: "line", source: "end_links", "source-layer": "end_links",
        paint: { "line-color": C.apart, "line-width": 1.6 } },
      { id: "meetings", type: "circle", source: "meetings", "source-layer": "meetings",
        paint: { "circle-radius": ["case", ["==", ["get", "kind"], "junction"], 3.5, 4.5],
                 "circle-color": ["case", [">", ["get", "spots"], 1], C.apart,
                                  ["==", ["get", "kind"], "junction"], C.meeting, "#ffffff"],
                 "circle-stroke-color": ["case", ["==", ["get", "kind"], "junction"], "#ffffff", C.meeting],
                 "circle-stroke-width": 1.5 } },
      { id: "anchors", type: "circle", source: "anchors", "source-layer": "anchors",
        paint: { "circle-radius": ["interpolate", ["linear"], ["get", "routes"], 1, 5, 10, 10],
                 "circle-color": ["case", [">", ["get", "spots"], 1], C.apart, C.together],
                 "circle-stroke-color": "#ffffff", "circle-stroke-width": 2 } },
      { id: "anchor-names", type: "symbol", source: "anchors", "source-layer": "anchors", minzoom: 10,
        layout: { "text-field": ["get", "name"], "text-font": ["Open Sans Semibold"], "text-size": 12,
                  "text-offset": [0, 1.1], "text-anchor": "top", "text-max-width": 9, "text-optional": true },
        paint: { "text-color": "#12222c", "text-halo-color": "#ffffff", "text-halo-width": 1.6 } },
      // GPX tracks walked here (the feature `tracks`): under your routes, to compare them with and to lay a stretch on.
      { id: "gpx-tracks", type: "line", source: "gpx", layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": C.gpx, "line-width": width(1.4, 2.8), "line-opacity": 0.8 } },
      // Your routes: solid where marked, dashed where not; crossings in their own colours.
      // The routes on the manual list, for a person to look at: a wide magenta band under them.
      { id: "yours-manual-overview", type: "line", source: "ownedtiles", "source-layer": "routes", maxzoom: LINES_FROM + 1,
        filter: ["!=", ["get", "manual_ids"], "||"], layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": MANUAL, "line-width": width(5, 9), "line-opacity": 0.6 } },
      { id: "yours-manual", type: "line", source: "ownedroutes", minzoom: LINES_FROM, filter: ["==", ["get", "manual"], true],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": MANUAL, "line-width": width(8, 16), "line-opacity": 0.55 } },
      { id: "yours-overview", type: "line", source: "ownedtiles", "source-layer": "routes", maxzoom: LINES_FROM + 1,
        filter: ["!=", ["get", "unused"], true], layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": C.sign, "line-width": width(1.2, 2.4) } },
      // A route that is discontinued and kept: there, and plainly not one to walk.
      { id: "yours-discontinued", type: "line", source: "ownedroutes", filter: ["==", ["get", "discontinued"], true],
        paint: { "line-color": GONE, "line-width": width(1.4, 2.6), "line-dasharray": [0.8, 2.2] } },
      // A route of yours on a white edge (showSeason): apart from the roads, the rivers and the mapped paths; a winter
      // route's edge wider, under a blue and thicker line.
      { id: "yours-edge", type: "line", source: "ownedroutes",
        filter: ["all", IN_USE, ["!", ["in", ["get", "kind"], ["literal", ["water", "glacier"]]]]],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#ffffff", "line-width": ROUTE_EDGE.summer, "line-opacity": 0.9 } },
      { id: "yours-unmarked", type: "line", source: "ownedroutes",
        filter: ["all", IN_USE, ["!", ["in", ["get", "kind"], ["literal", ["water", "glacier"]]]], ["!=", ["get", "marked"], true]],
        paint: { "line-color": C.sign, "line-width": ROUTE_WIDTH.summer, "line-dasharray": [2, 1.5] } },
      { id: "yours-marked", type: "line", source: "ownedroutes",
        filter: ["all", IN_USE, ["!", ["in", ["get", "kind"], ["literal", ["water", "glacier"]]]], ["==", ["get", "marked"], true]],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": C.sign, "line-width": ROUTE_WIDTH.summer } },
      { id: "yours-water", type: "line", source: "ownedroutes", filter: ["all", IN_USE, ["==", ["get", "kind"], "water"]],
        paint: { "line-color": C.water, "line-width": width(2, 3.5), "line-dasharray": [3, 1.2] } },
      { id: "yours-glacier", type: "line", source: "ownedroutes", filter: ["all", IN_USE, ["==", ["get", "kind"], "glacier"]],
        paint: { "line-color": C.ice, "line-width": width(2, 3.5), "line-dasharray": [3, 1.2] } },
      // The open route's nodes: where one stretch stops and the next begins.
      // A line being drawn by hand.
      { id: "draft-line", type: "line", source: "draft", filter: ["==", ["geometry-type"], "LineString"],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": C.sign, "line-width": 3, "line-dasharray": [0.5, 1.5] } },
      // A stretch as it would be laid on a GPX track, while the track is being chosen.
      { id: "gpx-preview", type: "line", source: "gpxpreview", layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": C.gpx, "line-width": 4, "line-dasharray": [1, 1.2] } },
      { id: "draft-points", type: "circle", source: "draft", filter: ["==", ["geometry-type"], "Point"],
        paint: { "circle-radius": 4, "circle-color": C.sign, "circle-stroke-color": "#ffffff", "circle-stroke-width": 1.5 } },
      // What is yours: places, their access points and the connectors between them.
      { id: "owned-connectors", type: "line", source: "owned", filter: ["==", ["get", "type"], "connector"],
        paint: { "line-color": C.sign, "line-width": 1, "line-opacity": 0.5, "line-dasharray": [1, 2.5] } },    // a link, not a route: drawn lightly
      { id: "owned-access", type: "circle", source: "owned", filter: ["==", ["get", "type"], "access"],
        paint: { "circle-radius": 4.5, "circle-color": "#ffffff",
                 "circle-stroke-color": C.sign, "circle-stroke-width": 2 } },
      { id: "owned-places", type: "circle", source: "owned", filter: ["==", ["get", "type"], "place"],
        paint: { "circle-radius": ["case", ["get", "reviewed"], 8, 6.5],
                 "circle-color": ["case", ["get", "reviewed"], C.sign, [">", ["get", "access_points"], 1], C.apart, "#ffffff"],
                 "circle-stroke-color": ["case", ["get", "reviewed"], "#ffffff", C.sign], "circle-stroke-width": 2.5 } },
      { id: "owned-names", type: "symbol", source: "owned", filter: ["==", ["get", "type"], "place"],
        layout: { "text-field": ["get", "name"], "text-font": ["Open Sans Semibold"], "text-size": 13,
                  "text-offset": [0, 1.1], "text-anchor": "top", "text-max-width": 9, "text-optional": true },
        paint: { "text-color": C.sign, "text-halo-color": "#ffffff", "text-halo-width": 2 } },
      // Arrival points of places, lit up while an end of a route is dragged: let go on one and the route ends there.
      { id: "glue", type: "circle", source: "owned", filter: ["in", ["get", "type"], ["literal", ["place", "access"]]],
        layout: { visibility: "none" },
        paint: { "circle-radius": 13, "circle-opacity": 0, "circle-stroke-color": C.sign, "circle-stroke-width": 2, "circle-stroke-opacity": 0.7 } },
      // The open route's nodes, where one stretch stops and the next begins: the handles to drag.
      // Drawn above the place markers, so that an end at a hut can be seen and taken hold of.
      { id: "selected-nodes", type: "circle", source: "selected", filter: ["==", ["geometry-type"], "Point"],
        paint: { "circle-radius": ["case", ["get", "end"], 6.5, 2.5], "circle-color": "#ffffff", "circle-stroke-color": C.sign,
                 "circle-stroke-width": ["case", ["get", "end"], 2.5, 1.2] } },
      // The corners of a stretch of the open route drawn by hand (over a glacier, through the terrain), to take hold of.
      { id: "selected-corners", type: "circle", source: "corners",
        paint: { "circle-radius": 3.5, "circle-color": "#ffffff", "circle-stroke-color": GONE, "circle-stroke-width": 1.5 } },
      // What the pointer has hold of, or would take hold of: the line as it is being pulled, and its handle.
      { id: "held-line", type: "line", source: "held", filter: ["==", ["geometry-type"], "LineString"],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": C.sign, "line-width": width(2.6, 4.2) } },
      { id: "held-handle", type: "circle", source: "held", filter: ["==", ["geometry-type"], "Point"],
        paint: { "circle-radius": ["match", ["get", "state"], "join", 11, "snap", 9, "held", 8, "no", 8, 7],
                 "circle-color": ["match", ["get", "state"], "join", C.sign, "snap", C.sign, "no", "#9aa3aa", "#ffffff"],
                 "circle-stroke-color": ["match", ["get", "state"], "join", "#ffffff", "snap", "#ffffff", C.sign],
                 "circle-stroke-width": 3 } },
      // Where the chosen area's network is not joined: a ring to look inside. Smaller for plain ends.
      { id: "findings", type: "circle", source: "findings",
        paint: { "circle-radius": ["case", ["==", ["get", "problem"], "end"], 7, 11], "circle-opacity": 0,
                 "circle-stroke-color": C.apart, "circle-stroke-width": ["case", ["==", ["get", "problem"], "end"], 2, 3.5] } },
    ],
  },
});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new BaseControl(), "top-right");
map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");

// What one may do (the features), as the server says when asked who one is (start.js): nothing till then.
let myFeatures = [];
// Layer switches, with the legend as their labels.
const GROUPS = [
  { name: tx("Your route, marked"), ids: ["yours-edge", "yours-marked", "yours-unmarked", "yours-water", "yours-glacier"], swatch: "", color: C.sign, from: 0, seasonal: true },
  { name: tx("Your route, not marked"), ids: [], swatch: "dash", color: C.sign, from: 0, seasonal: true },
  { name: tx("Crossing over water"), ids: [], swatch: "dash", color: C.water, from: 0 },
  { name: tx("Crossing over glacier"), ids: [], swatch: "dash", color: C.ice, from: 0 },
  { name: tx("Your route, discontinued"), ids: ["yours-discontinued"], swatch: "dash", color: GONE, from: 0 },
  // The manual list: on unless turned off; the choice is the front page's too, and is remembered.
  { name: tx("Your route, for a person to look at (manual)"), ids: ["yours-manual", "yours-manual-overview"], swatch: "", color: MANUAL, from: 0,
    remember: "stiflyt2.manual", off: localStorage.getItem("stiflyt2.manual") === "off" },
  // For one who has the feature; the choice is the front page's too, and is remembered.
  { name: tx("GPX track walked here"), ids: ["gpx-tracks"], swatch: "", color: C.gpx, from: 0, feature: "tracks", remember: "stiflyt2.tracks",
    off: localStorage.getItem("stiflyt2.tracks") === "off" },
  { name: tx("Place of yours, reviewed"), ids: ["owned-connectors", "owned-access", "owned-places", "owned-names"], swatch: "ring", color: C.sign, from: 0 },
  { name: tx("Place of yours, not reviewed yet"), ids: [], swatch: "ring", color: "#ffffff", stroke: C.sign, from: 0 },
  { name: tx("Place of yours, routes arrive at several spots"), ids: [], swatch: "ring", color: C.apart, stroke: C.sign, from: 0 },
  { name: tx("Network finding in the chosen area"), ids: ["findings"], swatch: "ring", color: "#ffffff", stroke: C.apart, from: 0 },
  { name: tx("Turrutebasen, marked"), ids: ["trails-marked"], swatch: "", color: C.trail, from: 7 },
  { name: tx("Turrutebasen, not marked"), ids: ["trails-unmarked"], swatch: "dash", color: C.trail, from: 7 },
  { name: tx("Turrutebasen, over water"), ids: ["trails-water"], swatch: "dash", color: C.water, from: 10 },
  { name: tx("Turrutebasen, winter route (staked each winter)"), ids: ["winter-trails"], swatch: "dash", color: WINTER_COLOUR, from: 7, off: true },
  { name: tx("Mapped path (FKB)"), ids: ["paths"], swatch: "", color: C.path, from: 11 },
  { name: tx("Mapped tractor road (FKB)"), ids: [], swatch: "", color: C.road, from: 11 },
  { name: tx("Road centre line (NVDB)"), ids: ["roads"], swatch: "dash", color: C.road, from: 11 },
  { name: tx("OpenStreetMap, path or track"), ids: ["osm-paths"], swatch: "", color: C.osm, from: 11, off: true },
  { name: tx("OpenStreetMap, road"), ids: ["osm-roads"], swatch: "dash", color: C.osm, from: 11, off: true },
  { name: tx("Hut or parking that is not a place of yours yet"), ids: ["anchors", "anchor-names"], swatch: "ring", color: C.together, from: 8 },
  { name: tx("Same, routes end at several spots"), ids: [], swatch: "ring", color: C.apart, from: 8 },
  { name: tx("Junction or dead end"), ids: ["meetings"], swatch: "ring", color: C.meeting, from: 11 },
  { name: tx("Route end to its anchor"), ids: ["end_links"], swatch: "", color: C.apart, from: 12 },
  { name: tx("Route info point"), ids: ["info_points"], swatch: "dot", color: C.trail, from: 10, off: true },
  { name: tx("Heritage site"), ids: ["heritage-fill", "heritage-line", "heritage-zone"], swatch: "box", color: C.heritage, from: 12,
    remember: "stiflyt2.heritage", off: localStorage.getItem("stiflyt2.heritage") === "off" },      // the front page's choice too
  { name: tx("Property parcel"), ids: ["parcels"], swatch: "box", color: C.parcel, from: 13, off: true },
];
const layersBox = document.getElementById("layers");
for (const g of GROUPS) {
  const sw = el("span", { class: `swatch ${g.swatch}` });
  if (g.swatch === "dot" || g.swatch === "ring") sw.style.background = g.color; else sw.style.borderColor = g.color;
  if (g.stroke) sw.style.borderColor = g.stroke;
  const box = g.ids.length ? el("input", { type: "checkbox", checked: !g.off, onchange: e => {
    for (const id of g.ids) map.setLayoutProperty(id, "visibility", e.target.checked ? "visible" : "none");
    if (g.remember) localStorage.setItem(g.remember, e.target.checked ? "on" : "off");
  } }) : el("span", { style: "width:13px;margin:0 3px 0 4px" });
  if (g.ids.length) g.box = box;
  g.swatch_el = sw;
  g.row = el("label", { class: "layer", hidden: g.feature ? "" : false }, box, sw, g.name, el("span", { class: "zoomnote" }, g.from ? tx`zoom ${g.from}+` : ""));
  layersBox.append(g.row);
}
// The tracks and the heritage sites have a button among the map's own as well, as on the front page: the same
// choice as their row among the layers, which follows it.
for (const [key, cls, mark, hide, show] of [
    ["stiflyt2.tracks", "track-switch", trackMark, tx("Hide the GPX tracks on the map"), tx("Show the GPX tracks on the map")],
    ["stiflyt2.heritage", "heritage-switch", heritageMark, tx("Hide the heritage sites on the map"), tx("Show the heritage sites on the map (drawn from zoom 12)")]]) {
  const g = GROUPS.find(g => g.remember === key);
  const button = el("button", { type: "button", class: cls, onclick: () => g.box.click() }, mark());
  const said = () => { button.setAttribute("aria-pressed", String(g.box.checked)); button.title = g.box.checked ? hide : show; button.setAttribute("aria-label", button.title); };
  g.box.addEventListener("change", said);
  said();
  g.button = el("div", { class: "maplibregl-ctrl maplibregl-ctrl-group", hidden: g.feature ? "" : false }, button);
  map.addControl({ onAdd: () => g.button, onRemove: () => g.button.remove() }, "top-right");
}
// The map has loaded: what is off is hidden. The season is shown then too, by start.js, which comes when every part
// of the editor is there.
const mapLoaded = new Promise(done => map.on("load", () => {
  for (const g of GROUPS) if (g.off) for (const id of g.ids) map.setLayoutProperty(id, "visibility", "none");
  done();
}));
