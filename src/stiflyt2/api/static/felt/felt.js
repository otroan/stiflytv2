// The field page (stiflyt2.field): the map where one stands, the route of ours there, and an issue or a photo said
// there. What is said waits on the phone, in an outbox, until it can be sent. The page, the routes and the map are
// kept on the phone by the service worker (felt/sw.js); an area's map can be taken along before a trip.
"use strict";
translatePage();

const $ = id => document.getElementById(id);
const empty = { type: "FeatureCollection", features: [] };
const FIELD_KINDS = ["clearing", "marking", "sign", "bridge", "wet", "other"];     // notices are not said from here
const KIND_SAYS = { clearing: tx("Clearing"), marking: tx("Marking"), sign: tx("Sign or post"), bridge: tx("Bridge"), wet: tx("Wet ground"), other: tx("Other") };
const ALL_KINDS = { ...KIND_SAYS, closed: tx("Closed"), warning: tx("Warning") };
const GRADING = { G: tx("Green, easy"), B: tx("Blue, medium"), R: tx("Red, demanding"), S: tx("Black, expert"), I: tx("Not graded") };
const NEAR_M = 150;           // a route this near is one an issue may be said of
const ON_M = 25;              // this near, or within how sure the position is, one is on it
const STALE_MS = 120000;      // a position older than this is said to be old
const TILE_URL = "/api/v1/basemap/topo/{z}/{x}/{y}.webp";      // put together as text: URL() would write the braces as %7B
const VIEW_KEY = "stiflyt2.felt.view", ME_KEY = "stiflyt2.felt.me", AREA_KEY = a => `stiflyt2.felt.area.${a}`, WALK_KEY = "stiflyt2.felt.walk";
const REPORT_KINDS = { inspection: tx("Inspection"), work: tx("Work party") };
const DONE_WORDS = { clearing: tx("Clearing"), marking: tx("Marking"), signs: tx("Signs"), bridges: tx("Bridges"), boards: tx("Boards"), drainage: tx("Drainage"), other: tx("Other") };
const CONDITION_WORDS = { good: tx("Good"), fair: tx("Fair"), poor: tx("Poor") };

let me = JSON.parse(localStorage.getItem(ME_KEY) || "null");     // who one was when last asked: the page works on without
let season = seasonAsked(), here = null, problem = null, signedOut = false, shown = [];
const names = {}, areaKept = {}, areaNow = {};        // an area's data as it is coming, and once it has come
// A fault in the field page is told to the server as well (`watchFaults`), by one who may say what is wrong.
watchFaults(() => Boolean(me) && (me.features || []).includes("routes"), () => ({ page: location.pathname }));
const NEARBY_M = 2000;        // the open issues this near are listed

// --- asking the service ----------------------------------------------------------------------------------------------

class Failed extends Error { constructor(kind, message) { super(message); this.kind = kind; } }   // away, out, refused
async function call(method, path, opts = {}) {
  let r;
  try { r = await fetch(new URL(path, API), { method, ...opts, headers: { ...THROUGH, ...(opts.headers || {}) } }); }
  catch { throw new Failed("away", tx("No connection")); }
  if (r.status === 401) { signedOutNow(); throw new Failed("out", tx("You are signed out")); }
  if (r.status >= 500 || r.status === 408 || r.status === 429) throw new Failed("away", tx("The service did not answer"));
  if (!r.ok) {
    let message = `${r.status} ${r.statusText}`;
    try { const d = (await r.json()).detail; message = typeof d === "string" ? d : JSON.stringify(d); } catch {}
    throw new Failed("refused", message);
  }
  return r.status === 204 ? null : r.json();
}
const ask = (path, params = {}) => {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== null && v !== undefined));
  return call("GET", `${path}${[...q].length ? `?${q}` : ""}`);
};
const mayReport = () => Boolean(me && (me.edits || me.operates) && (me.features || []).includes("issues"));
const mayPhoto = () => Boolean(me && (me.edits || me.operates) && (me.features || []).includes("photos"));
const has = feature => Boolean(me && (me.features || []).includes(feature));
const mayInspect = () => Boolean(me && (me.edits || me.operates) && has("reports"));
const areaOf = code => code.slice(0, 3).toLowerCase();

// --- the map ---------------------------------------------------------------------------------------------------------

const kept = JSON.parse(localStorage.getItem(VIEW_KEY) || "null");
const map = new maplibregl.Map({
  container: "map", center: kept ? kept.c : [8.6, 61.6], zoom: kept ? kept.z : 6, maxZoom: 18, attributionControl: { compact: true },
  style: {
    version: 8,
    sources: {
      base: { type: "raster", tileSize: 256, maxzoom: 15, attribution: tx("© Kartverket"), tiles: [location.origin + TILE_URL] },
      routes: { type: "geojson", data: empty }, places: { type: "geojson", data: empty },
      overview: { type: "vector", tiles: [routeTilesUrl(seasonAsked(), "")], maxzoom: 14 },
      issues: { type: "geojson", data: empty }, photos: { type: "geojson", data: empty }, signs: { type: "geojson", data: empty },
    },
    layers: [
      { id: "base", type: "raster", source: "base", paint: { "raster-saturation": -0.3, "raster-brightness-min": 0.1 } },
      // Below LINES_FROM, where the page holds no lines, all the routes from tiles (with a connection).
      { id: "routes-overview", type: "line", source: "overview", "source-layer": "routes", maxzoom: 9, filter: ["!=", ["get", "unused"], true],
        paint: { "line-color": "#7a1e2c", "line-width": 1.6 } },
      { id: "routes-edge", type: "line", source: "routes", layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#fff", "line-opacity": 0.9, "line-width": ROUTE_EDGE.summer } },
      { id: "routes", type: "line", source: "routes", layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#7a1e2c", "line-width": ROUTE_WIDTH.summer } },
      { id: "places", type: "circle", source: "places", minzoom: 9, paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 3.5, 14, 6], "circle-color": "#fff", "circle-stroke-color": "#16242e", "circle-stroke-width": 2 } },
      // The photos taken here, small and blue; the open issues over them, amber, and a notice to walkers red.
      { id: "photos", type: "circle", source: "photos", minzoom: 11, paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 3, 16, 6], "circle-color": "#1565c0", "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } },
      // The sign posts, from zoom 12: green as a sign is, a post that is to be ordered with a red ring.
      { id: "signs", type: "circle", source: "signs", minzoom: 12, paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 12, 3.5, 16, 7], "circle-color": "#114232",
        "circle-stroke-color": ["case", ["get", "to_order"], "#d3161b", "#ffffff"], "circle-stroke-width": ["case", ["get", "to_order"], 2.5, 1.5] } },
      { id: "issues", type: "circle", source: "issues", minzoom: 8, paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 4, 15, 8], "circle-color": ["case", ["get", "notice"], "#b3261e", "#e0a100"], "circle-stroke-color": "#fff", "circle-stroke-width": 2 } },
    ],
  },
});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
const locate = new maplibregl.GeolocateControl({ positionOptions: { enableHighAccuracy: true, timeout: 30000, maximumAge: 5000 },
  trackUserLocation: true, showAccuracyCircle: true, fitBoundsOptions: { maxZoom: 15 } });
map.addControl(locate, "top-right");
map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
map.on("moveend", () => {
  const c = map.getCenter(); localStorage.setItem(VIEW_KEY, JSON.stringify({ c: [c.lng, c.lat], z: map.getZoom() }));
  if (areasAround().some(a => !linesHeld.has(`${season}/${a}`))) showRoutes().then(drawAreas); else drawAreas();
});
map.on("load", () => locate.trigger());
const loaded = new Promise(r => map.once("load", r));

locate.on("geolocate", p => {
  here = { lon: p.coords.longitude, lat: p.coords.latitude, accuracy: p.coords.accuracy, at: p.timestamp || Date.now() };
  problem = null;
  if (areasAround().some(a => !linesHeld.has(`${season}/${a}`))) showRoutes();
  sayWhere();
});
locate.on("error", e => {
  problem = e.code === 1 ? tx("Stiflyt may not know where you are. Allow it in the phone's settings, under Location.")
                         : tx("Your position cannot be found just now.");
  sayWhere();
});

// A tap on the map opens what is under the finger: an issue, a photo, a place, or the route (asked which, where
// several run on the line).
map.on("click", async e => {
  const hit = map.queryRenderedFeatures([[e.point.x - 12, e.point.y - 12], [e.point.x + 12, e.point.y + 12]], { layers: ["issues", "signs", "photos", "places", "routes"] });
  const first = layer => hit.find(h => h.layer.id === layer);
  const issue = first("issues"), post = first("signs"), photo = first("photos"), place = first("places"), line = first("routes");
  if (issue) { issueSheet(await findIn("issues", issue.properties.id)); return; }
  if (post) { siteSheet(await findSite(post.properties.site)); return; }
  if (photo) { photoView(await findIn("photos", photo.properties.id)); return; }
  if (place) { new maplibregl.Popup({ closeButton: false, maxWidth: "260px" }).setLngLat(e.lngLat).setDOMContent(el("strong", {}, place.properties.name || tx("A place"))).addTo(map); return; }
  if (!line) return;
  const routes = JSON.parse(line.properties.routes || "[]").filter(r => r.in_use && !r.discontinued);
  if (routes.length === 1) routeSheet(routes[0]);
  else if (routes.length) askOpen(el("h2", {}, tx("Which route?")), el("ul", { class: "items" }, ...routes.map(r => el("li", {},
    el("button", { type: "button", class: "pick", onclick: () => routeSheet(r) }, routeSaid(r))))), row(button(tx("Close"), askClose, "big second")));
});

// The routes of the season in use, of the areas around: where one stands (within NEAR_AREA_M) and what the map shows
// (from LINES_FROM). Each area's lines are asked for on their own, at an address that stays the same, so that the
// phone keeps them for where there is no connection. With what is needed to find the nearest quickly.
const LINES_FROM = 8, NEAR_AREA_M = 20000;
let routeAreas = [], routeAreasOf = null;       // the areas with routes of ours, with where they are, of a season
const linesHeld = new Map();                    // `${season}/${area}` → the area's lines as read
function areasAround() {
  const want = new Set();
  const box = b => routeAreas.filter(a => a.bbox && overlaps(a.bbox, b)).map(a => a.area);
  if (here) {
    const dx = NEAR_AREA_M / (111320 * Math.cos(here.lat * Math.PI / 180)), dy = NEAR_AREA_M / 110574;
    for (const a of box([here.lon - dx, here.lat - dy, here.lon + dx, here.lat + dy])) want.add(a);
  }
  if (map.getZoom() >= LINES_FROM) { const b = map.getBounds(); for (const a of box([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()])) want.add(a); }
  return [...want];
}
async function showRoutes(again = false) {
  try {
    if (routeAreasOf !== season || again) { routeAreas = await ask("owned/areas", { season }); routeAreasOf = season; }
  } catch (e) { if (e.kind !== "out") notice(tx("The routes could not be read: open the page once with a connection.")); return; }
  const wanted = areasAround(), missing = wanted.filter(a => again || !linesHeld.has(`${season}/${a}`));
  await Promise.all(missing.map(a => ask("owned/routes.geojson", { season, area: a }).then(l => linesHeld.set(`${season}/${a}`, l)).catch(() => {})));
  const seen = new Map();
  for (const [key, lines] of linesHeld) if (key.startsWith(`${season}/`)) for (const f of lines.features) seen.set(f.properties.edge_id, f);
  shown = [];
  const features = [];
  for (const f of seen.values()) {
    const routes = (f.properties.routes || []).filter(r => r.in_use && !r.discontinued);
    if (!routes.length || !f.geometry) continue;
    const parts = f.geometry.type === "LineString" ? [f.geometry.coordinates] : f.geometry.type === "MultiLineString" ? f.geometry.coordinates : [];
    const b = [180, 90, -180, -90];
    for (const p of parts) for (const [x, y] of p) { if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y; }
    shown.push({ routes, parts, b });
    features.push(f);
  }
  await loaded;
  map.getSource("routes").setData({ type: "FeatureCollection", features });
  map.setPaintProperty("routes", "line-color", season === "winter" ? WINTER_COLOUR : "#7a1e2c");
  map.setPaintProperty("routes", "line-width", ROUTE_WIDTH[season]);
  map.setPaintProperty("routes-edge", "line-width", ROUTE_EDGE[season]);
  map.setPaintProperty("routes-overview", "line-color", season === "winter" ? WINTER_COLOUR : "#7a1e2c");
  ask("owned/routes.version").then(({ v }) => map.getSource("overview").setTiles([routeTilesUrl(season, v)])).catch(() => {});
  document.body.classList.toggle("winter", season === "winter");
  sayWhere();
}
async function showPlaces() {
  try {
    const all = await ask("places.geojson");
    await loaded;
    map.getSource("places").setData({ type: "FeatureCollection", features: all.features.filter(f => f.properties.type === "place") });
  } catch {}
}

// The routes of ours within `within` metres of a spot, nearest first, each with the nearest point of its line.
function near(at, within) {
  const kx = 111320 * Math.cos(at.lat * Math.PI / 180), ky = 110574, dx = within / kx, dy = within / ky, best = new Map();
  for (const s of shown) {
    if (at.lon < s.b[0] - dx || at.lon > s.b[2] + dx || at.lat < s.b[1] - dy || at.lat > s.b[3] + dy) continue;
    for (const p of s.parts) for (let i = 1; i < p.length; i++) {
      const ax = (p[i - 1][0] - at.lon) * kx, ay = (p[i - 1][1] - at.lat) * ky, vx = (p[i][0] - p[i - 1][0]) * kx, vy = (p[i][1] - p[i - 1][1]) * ky;
      const len = vx * vx + vy * vy, t = len ? Math.max(0, Math.min(1, -(ax * vx + ay * vy) / len)) : 0;
      const px = ax + t * vx, py = ay + t * vy, m = Math.hypot(px, py);
      if (m > within) continue;
      for (const r of s.routes) {
        const had = best.get(r.id);
        if (!had || m < had.m) best.set(r.id, { id: r.id, code: r.code, m, at: [+(at.lon + px / kx).toFixed(7), +(at.lat + py / ky).toFixed(7)] });
      }
    }
  }
  return [...best.values()].sort((a, b) => a.m - b.m);
}

// What is known of an area in the season: its routes with their names and lengths, the issues and the photos there,
// and when each route was last inspected and had a work party (each part for one who has its feature). Read once, and
// again after something has been sent.
function areaData(area) {
  const key = `${season}/${area}`;
  if (!areaKept[key]) areaKept[key] = Promise.all([
    ask(`owned/areas/${area}`, { season }).catch(() => null),
    has("issues") ? ask("issues", { area, season }).catch(() => []) : [],
    has("photos") ? ask("photos", { area, season }).catch(() => []) : [],
    has("reports") ? ask("reports/status", { area, season }).catch(() => []) : [],
    ask("signs", { area }).then(d => d.sites || []).catch(() => []),
  ]).then(([over, issues, photos, status, sites]) => {
    if (!over) delete areaKept[key];                  // not to be had just now: asked again later
    for (const r of (over && over.routes) || []) names[r.code] = r.name;
    areaNow[key] = { over, issues, photos, status, sites };
    return areaNow[key];
  });
  return areaKept[key];
}
function nameArea(area) { if (!areaKept[`${season}/${area}`]) areaData(area).then(sayWhere); }
async function findIn(kind, id) {
  for (const [key, kept] of Object.entries(areaKept)) {
    if (!key.startsWith(`${season}/`)) continue;
    const found = ((await kept)[kind] || []).find(x => x.id === id);
    if (found) return found;
  }
  return null;
}
// The first point of whatever an issue's place is given as: a spot, or the first of its lines.
function firstPoint(x) {
  while (Array.isArray(x) && Array.isArray(x[0])) x = x[0];
  return Array.isArray(x) && typeof x[0] === "number" ? x.slice(0, 2) : x && x.coordinates ? firstPoint(x.coordinates) : x && x.geometry ? firstPoint(x.geometry) : null;
}
const spotOf = e => e.lon !== null && e.lon !== undefined ? [e.lon, e.lat] : firstPoint(e.lines && e.lines[0]);

// The open issues near a spot, nearest first, with how far and which way.
const WAYS = [tx("north"), tx("northeast"), tx("east"), tx("southeast"), tx("south"), tx("southwest"), tx("west"), tx("northwest")];
function nearIssues(at, within = NEARBY_M) {
  const kx = 111320 * Math.cos(at.lat * Math.PI / 180), ky = 110574, found = new Map();
  for (const [key, d] of Object.entries(areaNow)) {
    if (!key.startsWith(`${season}/`)) continue;
    for (const e of d.issues || []) {
      const spot = e.open && spotOf(e);
      if (!spot || found.has(e.id)) continue;
      const dx = (spot[0] - at.lon) * kx, dy = (spot[1] - at.lat) * ky, m = Math.hypot(dx, dy);
      if (m <= within) found.set(e.id, { e, m, way: WAYS[Math.round(((Math.atan2(dx, dy) * 180 / Math.PI) + 360) % 360 / 45) % 8] });
    }
  }
  return [...found.values()].sort((a, b) => a.m - b.m);
}
const far = m => m < 1000 ? `${Math.round(m / 10) * 10} m` : km(m / 1000);
function openNearby() {
  if (!here) return;
  const list = nearIssues(here);
  askOpen(el("h2", {}, tx("Open issues near you")),
    list.length ? el("ul", { class: "items" }, ...list.map(({ e, m, way }) => el("li", { class: e.notice ? "notice" : "" },
      el("button", { type: "button", class: "pick", onclick: () => issueSheet(e) },
        el("strong", {}, ALL_KINDS[e.kind] || e.kind), e.route ? ` · ${e.route.code}` : "", `: ${short(e.text, 90)}`,
        el("div", { class: "faint" }, tx`${far(m)} ${way}`)))))
      : el("p", {}, tx`No open issue within ${far(NEARBY_M)}.`),
    row(button(tx("Close"), askClose, "big second")));
}

// The open issues and the photos of the areas on the map, drawn when the map has stopped.
async function drawAreas() {
  if (map.getZoom() < 9 || !shown.length) return;
  const b = map.getBounds(), areas = new Set();
  for (const s of shown) if (s.b[0] <= b.getEast() && s.b[2] >= b.getWest() && s.b[1] <= b.getNorth() && s.b[3] >= b.getSouth()) for (const r of s.routes) areas.add(areaOf(r.code));
  if (areas.size > 8) return;
  await Promise.all([...areas].map(areaData));
  const issues = new Map(), photos = new Map(), posts = new Map();
  for (const [key, kept] of Object.entries(areaKept)) {
    if (!key.startsWith(`${season}/`)) continue;
    const d = await kept;
    for (const site of d.sites || []) if (!site.no_signs) for (const p of site.posts || []) if (!p.taken_out && p.lon !== null && p.lon !== undefined)
      posts.set(p.key, { type: "Feature", geometry: { type: "Point", coordinates: [p.lon, p.lat] },
                         properties: { site: site.key, to_order: (p.signs || []).some(g => g.to_order && !g.taken_out) } });
    for (const x of d.issues || []) { const at = spotOf(x); if (x.open && at) issues.set(x.id, { type: "Feature", geometry: { type: "Point", coordinates: at }, properties: { id: x.id, notice: Boolean(x.notice) } }); }
    for (const x of d.photos || []) if (x.lon !== null && x.lon !== undefined) photos.set(x.id, { type: "Feature", geometry: { type: "Point", coordinates: [x.lon, x.lat] }, properties: { id: x.id } });
  }
  await loaded;
  map.getSource("issues").setData({ type: "FeatureCollection", features: [...issues.values()] });
  map.getSource("photos").setData({ type: "FeatureCollection", features: [...photos.values()] });
  map.getSource("signs").setData({ type: "FeatureCollection", features: [...posts.values()] });
}

// --- a route, an issue, a photo --------------------------------------------------------------------------------------

const photoUrl = (p, size) => new URL(`photos/${p.id}/${size}`, API).href;
const madeOn = at => at ? new Date(at).toLocaleDateString(NUMBERS, { day: "numeric", month: "short", year: "numeric" }) : "";
const hm = minutes => tx`${Math.floor(minutes / 60)} h ${minutes % 60} min`;
const short = (text, most = 120) => text && text.length > most ? `${text.slice(0, most - 1)}…` : text || "";
const newest = list => [...list].sort((a, b) => String(b.taken_at || b.made_at).localeCompare(String(a.taken_at || a.made_at)));
function thumbs(list, most = 12) {
  return el("div", { class: "thumbs" }, ...newest(list).slice(0, most).map(p => el("button", { type: "button", onclick: () => photoView(p), "aria-label": p.caption || tx("A photo") },
    el("img", { src: photoUrl(p, "thumb"), alt: "", loading: "lazy" }))), list.length > most ? el("span", { class: "faint" }, tx`and ${list.length - most} more`) : null);
}
function upkeep(said, x) {
  if (!x) return el("div", {}, `${said}: `, el("span", { class: "faint" }, tx("none recorded")));
  return el("div", { class: x.due ? "due" : "" }, `${said}: ${x.year_only ? String(x.done_on).slice(0, 4) : madeOn(x.done_on)}`,
    x.all_of_it ? "" : tx(", part of it"), x.due ? el("strong", {}, ` · ${tx("due")}`) : "");
}

// A route: how long and how hard, who looks after it, what is open on it, when it was last seen to, what is said of
// it, and its photos. What was read before is shown without a connection.
async function routeSheet(ref) {
  const area = areaOf(ref.code), facts = el("div", { class: "facts" }, el("p", { class: "faint" }, tx("Loading…")));
  // The route as GPX, read at once: the button then hands it to the phone at the tap (sharing a file asks for that).
  let gpxFile = null;
  const gpxRead = fetch(new URL(`owned/routes/${ref.id}/gpx`, API), { headers: THROUGH }).then(r => r.ok ? r.blob() : null)
    .then(b => { gpxFile = b ? new File([b], `${ref.code}.gpx`, { type: "application/gpx+xml" }) : null; }).catch(() => {});
  const toApp = button(tx("To a navigation app (GPX)"), () => giveGpx(gpxFile, ref), "big");
  askOpen(el("h2", {}, routeSaid(ref)), facts, row(toApp), row(button(tx("Close"), askClose, "big second")));
  ASK.dataset.route = ref.id;
  gpxRead.then(() => { if (!gpxFile) toApp.disabled = true; });
  const [data, detail, photos] = await Promise.all([areaData(area), ask(`owned/routes/${ref.id}`).catch(() => null),
    has("photos") ? ask("photos", { route: ref.id, season }).catch(() => null) : null]);
  if (!ASK.open || ASK.dataset.route !== ref.id) return;          // closed, or another opened meanwhile
  const o = ((data.over && data.over.routes) || []).find(x => x.id === ref.id) || {}, said = [];
  ASK.querySelector("h2").replaceChildren(routeSaid(ref));
  const sizes = [o.on_foot_m ? km(o.on_foot_m / 1000) : null, o.up_m !== undefined && o.up_m !== null ? `↑ ${o.up_m} m  ↓ ${o.down_m} m` : null,
                 o.minutes ? hm(o.minutes) : null].filter(Boolean);
  if (sizes.length) said.push(el("p", { class: "sizes" }, sizes.join(" · ")));
  if (o.grading) said.push(el("p", {}, el("span", { class: `grade ${o.grading}`, "aria-hidden": "true" }), GRADING[o.grading] || o.grading));
  const who = detail && (detail.maintainers || []).map(m => m.name).join(", ");
  if (who) said.push(el("p", { class: "faint" }, tx`Maintained by ${who}`));
  if (has("issues")) {
    const open = (data.issues || []).filter(e => e.open && (e.routes || []).some(x => x.id === ref.id)).sort((a, b) => Number(b.notice) - Number(a.notice));
    said.push(el("h3", {}, tx("Open issues and notices")), open.length ? el("ul", { class: "items" }, ...open.map(e => el("li", { class: e.notice ? "notice" : "" },
      el("button", { type: "button", class: "pick", onclick: () => issueSheet(e) }, el("strong", {}, ALL_KINDS[e.kind] || e.kind), `: ${short(e.text)}`,
        el("div", { class: "faint" }, madeOn(e.made_at))))))
      : el("p", { class: "faint" }, tx("None")));
  }
  const kept = (data.status || []).find(x => x.id === ref.id);
  if (kept) said.push(el("h3", {}, tx("Looked after")), upkeep(tx("Inspection"), kept.inspection), upkeep(tx("Work party"), kept.work));
  if (detail && detail.description) said.push(el("details", {}, el("summary", {}, tx("Description")), el("p", { class: "described" }, detail.description)));
  if (photos && photos.length) said.push(el("h3", {}, tx("Photos")), thumbs(photos));
  if (mayInspect()) {
    const walk = walking();
    said.push(walk && walk.route.id === ref.id
      ? row(button(tx("End the inspection"), () => reportSheet(walk)))
      : row(button(tx("Start an inspection here"), () => startWalk(ref), "big second"), button(tx("Report an inspection or work party"), () => reportSheet({ route: ref, from: null }), "big second")));
  }
  said.push(el("p", {}, el("a", { href: `/?area=${area}&route=${encodeURIComponent(ref.code)}${season === "winter" ? "&season=winter" : ""}` }, tx("Open it in the full pages"))));
  facts.replaceChildren(...said);
}

// --- an inspection or a work party, from the phone ------------------------------------------------------------------

// An inspection under way: the route, and where on it one began (kept on the phone, so that the page may be closed
// in between). Ended, it is a report of the part from there to where one stands, or of all of the route.
const walking = () => JSON.parse(localStorage.getItem(WALK_KEY) || "null");
const onRoute = (route, within = 300) => here ? near(here, within).find(r => r.id === route.id) || null : null;
function startWalk(route) {
  const at = onRoute(route);
  localStorage.setItem(WALK_KEY, JSON.stringify({ route: { id: route.id, code: route.code }, from: at ? at.at : null, started: Date.now() }));
  askClose();
  toast(at ? tx`Inspection of ${route.code} begun here` : tx`Inspection of ${route.code} begun; where you are is not known, so it will be of all of the route`);
  sayWhere();
}
function walkBand() {
  const walk = walking();
  if (!walk) return null;
  const since = new Date(walk.started).toLocaleTimeString(NUMBERS, { hour: "2-digit", minute: "2-digit" });
  return el("div", { class: "walking" }, tx`Inspection of ${walk.route.code} since ${since}`, " ",
    el("button", { type: "button", onclick: () => reportSheet(walk) }, tx("End it")));
}

async function reportSheet(walk) {
  const route = walk.route, data = await areaData(areaOf(route.code)), end = walk.from ? onRoute(route) : null;
  let shots = [];
  const kind = el("select", { id: "f-rkind" }, ...Object.entries(REPORT_KINDS).map(([k, v]) => el("option", { value: k }, v)));
  const day = el("input", { type: "date", id: "f-day", value: localDay(), max: localDay() });
  const part = walk.from && end ? el("select", { id: "f-part" }, el("option", { value: "part" }, tx("From where you began to where you stand")), el("option", { value: "all" }, tx("All of the route"))) : null;
  const state = el("select", { id: "f-state" }, el("option", { value: "" }, "—"), ...Object.entries(CONDITION_WORDS).map(([k, v]) => el("option", { value: k }, v)));
  const done = Object.entries(DONE_WORDS).map(([k, v]) => el("label", { class: "tick" }, el("input", { type: "checkbox", value: k }), ` ${v}`));
  const persons = el("input", { type: "number", id: "f-persons", min: "0", max: "999", inputmode: "numeric" });
  const hours = el("input", { type: "number", id: "f-hours", min: "0", step: "0.5", inputmode: "decimal" });
  const text = el("textarea", { id: "f-rtext", maxlength: "4000", placeholder: tx("What was found or done") });
  const open = (data.issues || []).filter(e => e.open && !e.notice && (e.routes || []).some(x => x.id === route.id));
  const closes = open.map(e => el("label", { class: "tick" }, el("input", { type: "checkbox", value: e.id }), " ", el("strong", {}, ALL_KINDS[e.kind] || e.kind), `: ${short(e.text, 80)}`));
  const forWork = el("div", {}, el("label", {}, tx("What was done")), el("div", { class: "ticks" }, ...done),
    el("div", { class: "pair" }, el("label", { for: "f-persons" }, tx("People")), persons, el("label", { for: "f-hours" }, tx("Hours")), hours));
  const forLook = el("div", {}, el("label", { for: "f-state" }, tx("The state found")), state);
  const show = () => { forWork.hidden = kind.value !== "work"; forLook.hidden = kind.value !== "inspection"; };
  kind.addEventListener("change", show);
  const previews = el("div", { class: "thumbs" }), add = $("addphoto");
  add.onchange = () => { for (const f of add.files) { shots.push(f); previews.append(el("img", { src: URL.createObjectURL(f), alt: "" })); } add.value = ""; };
  askOpen(el("h2", {}, tx`Report on ${route.code}`),
    walk.from && !end ? el("p", { class: "due" }, tx("You are not on the route now: the report is of all of it.")) : null,
    el("label", { for: "f-rkind" }, tx("What")), kind,
    el("label", { for: "f-day" }, tx("Day")), day,
    part ? el("label", { for: "f-part" }, tx("Of")) : el("p", { class: "faint" }, tx("Of all of the route.")), part,
    forLook, forWork,
    el("label", { for: "f-rtext" }, tx("Said")), text,
    open.length ? el("div", {}, el("label", {}, tx("Issues put right on the way")), el("div", { class: "ticks" }, ...closes)) : null,
    mayPhoto() ? row(button(tx("Add photos"), () => add.click(), "big second")) : null, previews,
    row(button(tx("Keep and send"), async () => {
      const whole = !part || part.value === "all";
      await outbox.put({ id: newId(), what: "report", made: Date.now(), kind: kind.value, done_on: day.value || localDay(), route: route.id, code: route.code,
        parts: whole ? null : [{ from_point: walk.from, to_point: end.at }], text: text.value.trim() || null,
        condition: kind.value === "inspection" ? state.value || null : null,
        done: kind.value === "work" ? done.map(l => l.querySelector("input")).filter(i => i.checked).map(i => i.value) : [],
        persons: kind.value === "work" && persons.value !== "" ? Number(persons.value) : null,
        hours: kind.value === "work" && hours.value !== "" ? Number(hours.value) : null,
        closes: closes.map(l => l.querySelector("input")).filter(i => i.checked).map(i => i.value),
        lon: here ? here.lon : null, lat: here ? here.lat : null, area: areaOf(route.code),
        photos: await Promise.all(shots.map(asStored)) });
      if (walking() && walking().route.id === route.id) localStorage.removeItem(WALK_KEY);
      askClose();
      afterKept();
      sayWhere();
    }), button(tx("Cancel"), askClose, "big second")));
  show();
}

// --- signs on the spot ------------------------------------------------------------------------------------------------

async function findSite(key) {
  for (const kept of Object.values(areaKept)) { const site = ((await kept).sites || []).find(x => x.key === key); if (site) return site; }
  return null;
}
const ARROW = { venstre: "←", "høyre": "→" };
const signSaid = g => `${ARROW[g.direction] || "↑"} ${g.text || tx("No name")}${g.km !== null && g.km !== undefined ? ` ${g.km.toLocaleString(NUMBERS, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} km` : ""}`;
const SIGN_WRONG = { missing: tx("missing"), damaged: tx("damaged"), wrong: tx("says the wrong name or distance"), turned: tx("points the wrong way"), other: tx("something else") };

// A sign site: its posts, and what each sign on them says (worked out from the routes, with what has been decided laid
// over), so that it can be held up against what hangs there. A sign that is wrong is reported as an issue.
function siteSheet(site) {
  if (!site) return;
  const posts = (site.posts || []).filter(p => !p.taken_out);
  const named = site.name || (site.near ? tx`by ${site.near.name}` : tx("Sign site"));
  askOpen(el("h2", {}, named),
    site.routes && site.routes.length ? el("p", { class: "faint" }, site.routes.join(", ")) : null,
    ...posts.flatMap(p => [
      posts.length > 1 ? el("h3", {}, tx`Post ${p.no}`) : null,
      el("ul", { class: "items signs" }, ...(p.signs || []).filter(g => !g.taken_out).map(g => el("li", {},
        el("div", { class: `plate ${g.colour || ""}` }, signSaid(g)),
        g.ordered ? el("span", { class: "faint" }, ` ${tx("ordered")}`) : g.to_order ? el("span", { class: "due" }, ` ${tx("to be ordered")}`) : null,
        mayReport() ? el("button", { type: "button", onclick: () => signWrong(site, p, g) }, tx("Report it wrong")) : null))),
      mayReport() ? el("p", {}, el("button", { type: "button", class: "big second", onclick: () => signWrong(site, p, null) }, posts.length > 1 ? tx`Something wrong with post ${p.no}` : tx("Something wrong with the post"))) : null]),
    row(button(tx("Close"), askClose, "big second")));
}

function signWrong(site, post, sign) {
  const at = { lon: post.lon, lat: post.lat }, onIt = near(at, 150).filter(r => (site.routes || []).includes(r.code));
  if (!onIt.length) { toast(tx("No route of the site is near enough to say it of")); return; }
  let shot = null;
  const what = el("select", { id: "f-wrong" }, ...Object.entries(SIGN_WRONG).map(([k, v]) => el("option", { value: k }, v)));
  const note = el("textarea", { id: "f-sign-note", maxlength: "1500", placeholder: tx("What is wrong, if you like more") });
  const preview = el("div"), add = $("addphoto");
  const more = mayPhoto() ? button(tx("Add a photo"), () => add.click(), "big second") : null;
  add.onchange = () => {
    shot = add.files[0] || shot; add.value = "";
    preview.replaceChildren(shot ? el("img", { class: "shot", src: URL.createObjectURL(shot), alt: tx("The photo") }) : "");
    if (more) more.textContent = tx("Another photo");
  };
  const which = sign ? `“${signSaid(sign)}”` : tx("The post");
  const where = site.name || (site.near ? site.near.name : "");
  askOpen(el("h2", {}, tx("A sign that is wrong")),
    el("p", {}, el("strong", {}, which), where ? ` · ${where}` : "", post && (site.posts || []).length > 1 ? ` · ${tx`post ${post.no}`}` : ""),
    el("label", { for: "f-wrong" }, tx("It is")), what,
    el("label", { for: "f-sign-note" }, tx("More")), note,
    more ? row(more) : null, preview,
    row(button(tx("Keep and send"), async () => {
      const r = onIt[0], said = `${tx`Sign ${which} at ${where || tx("the site")}`}${(site.posts || []).length > 1 ? `, ${tx`post ${post.no}`}` : ""}: ${SIGN_WRONG[what.value]}.${note.value.trim() ? ` ${note.value.trim()}` : ""}`;
      await outbox.put({ id: newId(), what: "issue", made: Date.now(), route: r.id, code: r.code, kind: "sign", text: said, point: r.at,
                         lon: here ? here.lon : post.lon, lat: here ? here.lat : post.lat, accuracy: here ? here.accuracy : null, area: areaOf(r.code),
                         photo: shot ? await asStored(shot) : null });
      askClose();
      afterKept();
    }), button(tx("Cancel"), askClose, "big second")));
}

// A route's GPX handed on: to the phone's share sheet (a navigation app, Files, mail), or downloaded where a file
// cannot be shared.
function giveGpx(file, ref) {
  if (!file) { toast(tx("The route's GPX is not on the phone: open the route once with a connection")); return; }
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    navigator.share({ files: [file], title: `${ref.code}${names[ref.code] ? ` ${names[ref.code]}` : ""}` }).catch(() => {});
    return;
  }
  const a = el("a", { href: URL.createObjectURL(file), download: file.name });
  document.body.append(a); a.click(); a.remove();
}

async function issueSheet(e) {
  if (!e) return;
  const data = e.area ? await areaData(e.area) : { photos: [] }, pics = (data.photos || []).filter(p => p.entry === e.id), at = spotOf(e);
  askOpen(el("h2", { class: e.notice ? "notice" : "" }, ALL_KINDS[e.kind] || e.kind),
    e.says ? el("p", { class: "faint" }, e.says) : null,
    el("p", { class: "described" }, e.text),
    el("p", { class: "faint" }, tx`Reported ${madeOn(e.made_at)} by ${e.made_by || "?"}`),
    pics.length ? thumbs(pics) : null,
    e.open && !e.notice && mayReport() ? row(button(tx("Done: it is put right"), () => doneSheet(e))) : null,
    row(...(e.route ? [button(e.route.code, () => routeSheet(e.route), "big second")] : []),
        ...(at ? [button(tx("Show on the map"), () => { askClose(); map.flyTo({ center: at, zoom: Math.max(map.getZoom(), 15) }); }, "big second")] : [])),
    row(button(tx("Close"), askClose, "big second")));
}

// An issue put right, said where one stands: what was done if one likes, and a photo of it. It waits in the outbox
// as all else does; sent, the issue is done, what was done is added to what it says, and the photo is the issue's.
function doneSheet(e) {
  let shot = null;
  const note = el("textarea", { id: "f-done", maxlength: "1000", placeholder: tx("What was done, if you like") });
  const preview = el("div"), add = $("addphoto");
  const more = mayPhoto() ? button(tx("Add a photo"), () => add.click(), "big second") : null;
  add.onchange = () => {
    shot = add.files[0] || shot; add.value = "";
    preview.replaceChildren(shot ? el("img", { class: "shot", src: URL.createObjectURL(shot), alt: tx("The photo") }) : "");
    if (more) more.textContent = tx("Another photo");
  };
  const fix = here && Date.now() - here.at < STALE_MS ? { ...here } : null, at = spotOf(e);
  askOpen(el("h2", {}, tx("Done: it is put right")),
    el("p", {}, el("strong", {}, ALL_KINDS[e.kind] || e.kind), e.route ? ` · ${e.route.code}` : "", `: ${short(e.text, 160)}`),
    el("label", { for: "f-done" }, tx("What was done")), note,
    more ? row(more) : null, preview,
    row(button(tx("Keep and send"), async () => {
      await outbox.put({ id: newId(), what: "done", made: Date.now(), entry: e.id, kind: e.kind, code: e.route ? e.route.code : null,
                         text: short(e.text, 80), note: note.value.trim() || null, area: e.area || null,
                         lon: fix ? fix.lon : at ? at[0] : null, lat: fix ? fix.lat : at ? at[1] : null,
                         photo: shot ? await asStored(shot) : null });
      askClose();
      afterKept();
    }), button(tx("Cancel"), askClose, "big second")));
}

function photoView(p) {
  if (!p) return;
  const img = el("img", { class: "whole", src: photoUrl(p, "1600"), alt: p.caption || tx("A photo") });
  img.addEventListener("error", () => { if (!img.dataset.small) { img.dataset.small = "1"; img.src = photoUrl(p, "thumb"); } });   // not on the phone: the small one
  askOpen(el("h2", {}, p.caption || tx("A photo")), img,
    el("p", { class: "faint" }, [p.taken_at ? madeOn(p.taken_at) : null, p.made_by].filter(Boolean).join(" · ")),
    row(...(p.entry ? [button(tx("The issue"), async () => issueSheet(await findIn("issues", p.entry)), "big second")] : []), button(tx("Close"), askClose, "big second")));
}
const routeSaid = r => el("span", {}, el("span", { class: "code" }, r.code), names[r.code] ? ` ${names[r.code]}` : "");

function sayWhere() {
  const box = $("where");
  $("report").disabled = !mayReport();
  $("snap").disabled = !mayPhoto();
  const band = walkBand();
  if (!here) { box.replaceChildren(problem || tx("Waiting for your position…"), band || ""); return; }
  const close = near(here, NEAR_M), on = close.filter(r => r.m <= Math.max(ON_M, Math.min(here.accuracy, 60)));
  for (const r of close) nameArea(areaOf(r.code));
  const old = Date.now() - here.at > STALE_MS ? tx`, ${Math.round((Date.now() - here.at) / 60000)} min ago` : "";
  const sure = el("span", { class: "faint" }, ` · ±${Math.round(here.accuracy)} m${old}`);
  if (on.length) box.replaceChildren(tx("On "), ...on.flatMap((r, i) => [i ? tx(" and ") : "", routeSaid(r)]), sure);
  else if (close.length) box.replaceChildren(tx`${Math.round(close[0].m)} m from `, routeSaid(close[0]), sure);
  else box.replaceChildren(tx`No route of ours within ${NEAR_M} m`, sure);
  if (problem) box.append(el("div", { class: "faint" }, problem));
  if (band) box.append(band);
  const nearby = has("issues") ? nearIssues(here).length : 0;
  if (nearby) box.append(el("div", {}, el("button", { type: "button", class: "nearby", onclick: openNearby },
    nearby === 1 ? tx`1 open issue within ${far(NEARBY_M)}` : tx`${nearby} open issues within ${far(NEARBY_M)}`)));
}
setInterval(sayWhere, 30000);

// --- what one says ---------------------------------------------------------------------------------------------------

const ASK = $("ask");
// A part that is not there (null) is left out, not written as text.
function askOpen(...children) { ASK.replaceChildren(...children.filter(c => c !== null && c !== undefined && c !== false)); if (!ASK.open) ASK.showModal(); }
function askClose() { if (ASK.open) ASK.close(); }
ASK.addEventListener("click", e => { if (e.target === ASK) askClose(); });         // a tap beside the sheet
const button = (says, onclick, cls = "big") => el("button", { type: "button", class: cls, onclick }, says);
const row = (...b) => el("div", { class: "row" }, ...b);
let toastTimer = null;
function toast(says) {
  let t = $("toast");
  if (!t) { t = el("div", { id: "toast", role: "status" }); document.body.append(t); }
  t.textContent = says; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 4000);
}
function notice(says, ...more) { const n = $("notice"); n.replaceChildren(says, ...more); n.hidden = false; }
const asStored = async file => ({ type: file.type || "image/jpeg", name: file.name || "photo.jpg", data: await file.arrayBuffer() });
const newId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

$("report").addEventListener("click", () => {
  if (!here) { toast(tx("Wait until your position is known")); return; }
  const fix = { ...here }, close = near(fix, NEAR_M);
  if (!close.length) {
    askOpen(el("h2", {}, tx("No route here")),
      el("p", {}, tx`An issue is said of a route, and there is no route of ours within ${NEAR_M} m. A photo is kept where you stand.`),
      row(...(mayPhoto() ? [button(tx("Take a photo instead"), () => { askClose(); $("camera").click(); })] : []), button(tx("Close"), askClose, "big second")));
    return;
  }
  let shot = null;
  const route = el("select", { id: "f-route" }, ...close.map((r, i) => el("option", { value: String(i) }, `${r.code}${names[r.code] ? ` ${names[r.code]}` : ""} (${Math.round(r.m)} m)`)));
  const kind = el("select", { id: "f-kind" }, ...FIELD_KINDS.map(k => el("option", { value: k }, KIND_SAYS[k])));
  const text = el("textarea", { id: "f-text", maxlength: "2000", required: "required", placeholder: tx("What is wrong, and what is needed") });
  const preview = el("div");
  const add = $("addphoto");
  const more = mayPhoto() ? button(tx("Add a photo"), () => add.click(), "big second") : null;
  add.onchange = () => {
    shot = add.files[0] || shot; add.value = "";
    preview.replaceChildren(shot ? el("img", { class: "shot", src: URL.createObjectURL(shot), alt: tx("The photo") }) : "");
    if (more) more.textContent = tx("Another photo");
  };
  askOpen(el("h2", {}, tx("Report an issue here")),
    el("p", { class: "faint" }, tx`Where you stand, ±${Math.round(fix.accuracy)} m: said of the route where it comes nearest.`),
    el("label", { for: "f-route" }, tx("Route")), route,
    el("label", { for: "f-kind" }, tx("What it is about")), kind,
    el("label", { for: "f-text" }, tx("What is wrong")), text,
    more ? row(more) : null, preview,
    row(button(tx("Keep and send"), async () => {
      if (!text.value.trim()) { text.focus(); return; }
      const r = close[Number(route.value)];
      await outbox.put({ id: newId(), what: "issue", made: Date.now(), route: r.id, code: r.code, kind: kind.value, text: text.value.trim(),
                         point: r.at, lon: fix.lon, lat: fix.lat, accuracy: fix.accuracy, area: r.code.slice(0, 3).toLowerCase(),
                         photo: shot ? await asStored(shot) : null });
      askClose();
      afterKept();
    }), button(tx("Cancel"), askClose, "big second")));
});

$("snap").addEventListener("click", () => $("camera").click());
$("camera").addEventListener("change", () => {
  const file = $("camera").files[0];
  $("camera").value = "";
  if (!file) return;
  const fix = here && Date.now() - here.at < STALE_MS ? { ...here } : null, close = fix ? near(fix, 2000) : [];
  const caption = el("input", { type: "text", id: "f-caption", maxlength: "500", placeholder: tx("What it shows, if you like") });
  askOpen(el("h2", {}, tx("A photo here")),
    el("p", { class: "faint" }, fix ? tx`Kept where you stand, ±${Math.round(fix.accuracy)} m.` : tx("Where you are is not known just now: it is placed where the camera says, or waits to be placed.")),
    el("img", { class: "shot", src: URL.createObjectURL(file), alt: tx("The photo") }),
    el("label", { for: "f-caption" }, tx("What it shows")), caption,
    row(button(tx("Keep and send"), async () => {
      await outbox.put({ id: newId(), what: "photo", made: Date.now(), lon: fix ? fix.lon : null, lat: fix ? fix.lat : null, accuracy: fix ? fix.accuracy : null,
                         caption: caption.value.trim() || null, area: close.length ? close[0].code.slice(0, 3).toLowerCase() : null, photo: await asStored(file) });
      askClose();
      afterKept();
    }), button(tx("Cancel"), askClose, "big second")));
});

// --- the outbox: what waits on the phone to be sent ------------------------------------------------------------------

const DB = new Promise((ok, no) => {
  const r = indexedDB.open("stiflyt2-felt", 1);
  r.onupgradeneeded = () => r.result.createObjectStore("outbox", { keyPath: "id" });
  r.onsuccess = () => ok(r.result);
  r.onerror = () => no(r.error);
});
async function store(mode, work) {
  const db = await DB;
  return new Promise((ok, no) => {
    const t = db.transaction("outbox", mode), r = work(t.objectStore("outbox"));
    t.oncomplete = () => ok(r ? r.result : undefined);
    t.onerror = () => no(t.error);
  });
}
const outbox = {
  all: async () => (await store("readonly", s => s.getAll())).sort((a, b) => a.made - b.made),
  put: item => store("readwrite", s => s.put(item)),
  drop: id => store("readwrite", s => s.delete(id)),
};

function afterKept() {
  showOutbox();
  if (navigator.onLine && !signedOut) { toast(tx("Kept on the phone. Sending…")); sendAll(); }
  else toast(signedOut ? tx("Kept on the phone: sent when you have signed in") : tx("Kept on the phone: sent when there is a connection"));
}

let sending = null;
function sendAll() { if (!sending) sending = sendEach().finally(() => { sending = null; showOutbox(); }); return sending; }
async function sendEach() {
  let sent = 0;
  for (const item of await outbox.all()) {
    if (item.failed) continue;                 // refused: it waits for the person to say what to do
    try { await sendOne(item); await outbox.drop(item.id); sent++; }
    catch (e) {
      if (e.kind === "away" || e.kind === "out") break;          // later, or after signing in
      item.failed = e.message; await outbox.put(item);
    }
  }
  if (sent) {
    toast(sent === 1 ? tx("Sent") : tx`${sent} sent`);
    for (const key of Object.keys(areaKept)) delete areaKept[key];      // what was sent is on the map from now on
    drawAreas();
  }
}
async function sendOne(item) {
  if (item.what === "issue" && !item.entry) {
    const made = await call("POST", "issues", { headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ route: item.route, kind: item.kind, text: item.text, about: "spot", spot: { point: item.point } }) });
    item.entry = made.id;
    await outbox.put(item);                    // the issue is there: only its photo is left to send
  }
  if (item.what === "report") {
    if (!item.report) {
      const made = await call("POST", "reports", { headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        kind: item.kind, done_on: item.done_on, covers: [{ route: item.route, ...(item.parts ? { parts: item.parts } : {}) }], text: item.text,
        condition: item.condition, done: item.done, persons: item.persons, hours: item.hours, closes: item.closes }) });
      item.report = made.id;
      await outbox.put(item);                  // the report is there: only its photos are left to send
    }
    while ((item.photos || []).length) {
      const shot = item.photos[0], q = new URLSearchParams({ origin: "field", report: item.report });
      if (item.lon !== null && item.lon !== undefined) { q.set("lon", item.lon); q.set("lat", item.lat); }
      if (item.area) q.set("area", item.area);
      await call("POST", `photos?${q}`, { headers: { "Content-Type": shot.type }, body: new Blob([shot.data], { type: shot.type }) });
      item.photos.shift();
      await outbox.put(item);
    }
    return;
  }
  if (item.what === "done" && !item.marked) {
    // What was done is added to what the issue says as it is then, so that nothing said meanwhile is lost.
    const now = await call("GET", `issues/${encodeURIComponent(item.entry)}`);
    const said = item.note ? { text: `${now.text}\n\n${tx`Done ${madeOn(item.made)}: ${item.note}`}` } : {};
    await call("PATCH", `issues/${encodeURIComponent(item.entry)}`, { headers: { "Content-Type": "application/json" }, body: JSON.stringify({ state: "done", ...said }) });
    item.marked = true;
    await outbox.put(item);                    // the issue is done: only its photo is left to send
  }
  if (item.photo) {
    const q = new URLSearchParams({ origin: "field" });
    if (item.lon !== null && item.lon !== undefined) { q.set("lon", item.lon); q.set("lat", item.lat); }
    for (const k of ["entry", "caption", "area"]) if (item[k]) q.set(k, item[k]);
    if (item.what === "done" && item.note) q.set("caption", item.note.slice(0, 500));
    await call("POST", `photos?${q}`, { headers: { "Content-Type": item.photo.type }, body: new Blob([item.photo.data], { type: item.photo.type }) });
  }
}

async function showOutbox() {
  const items = await outbox.all(), b = $("outbox"), stuck = items.filter(i => i.failed).length;
  b.hidden = !items.length;
  b.textContent = `↑ ${items.length}`;
  b.setAttribute("aria-label", many(items.length, "thing to send", "things to send"));
  b.title = stuck ? tx("Something was refused: look at it") : tx("What waits on the phone to be sent");
  b.classList.toggle("stuck", stuck > 0);
  if (ASK.open && ASK.dataset.outbox) openOutbox();
}
const madeAt = t => new Date(t).toLocaleString(NUMBERS, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
async function openOutbox() {
  const items = await outbox.all();
  const said = i => i.what === "issue" ? `${KIND_SAYS[i.kind] || i.kind}, ${i.code}: ${i.text}` + (i.photo ? ` (${tx("with a photo")})` : "")
    : i.what === "report" ? `${REPORT_KINDS[i.kind] || i.kind}, ${i.code}${i.parts ? ` (${tx("part of it")})` : ""}${i.text ? `: ${i.text}` : ""}` + ((i.photos || []).length ? ` (${many(i.photos.length, "photo", "photos")})` : "")
    : i.what === "done" ? `${tx("Done")}: ${ALL_KINDS[i.kind] || i.kind}${i.code ? `, ${i.code}` : ""}: ${i.text}` + (i.note ? ` – ${i.note}` : "") + (i.photo ? ` (${tx("with a photo")})` : "")
    : i.caption ? tx`Photo: ${i.caption}` : tx("A photo");
  const state = i => i.failed ? el("div", { class: "state bad" }, tx`Refused: ${i.failed}`)
    : el("div", { class: "state" }, signedOut ? tx("Waits until you have signed in") : navigator.onLine ? tx("Waits to be sent") : tx("Waits for a connection"));
  askOpen(el("h2", {}, tx("To send")),
    items.length ? el("ul", { class: "items" }, ...items.map(i => el("li", {},
      el("div", {}, said(i)), el("div", { class: "faint" }, madeAt(i.made)), state(i),
      i.failed ? el("button", { type: "button", onclick: async () => { delete i.failed; await outbox.put(i); sendAll(); } }, tx("Try again")) : null,
      el("button", { type: "button", onclick: async () => { if (confirm(tx("Throw this away? It has not been sent."))) { await outbox.drop(i.id); showOutbox(); } } }, tx("Throw away")))))
      : el("p", {}, tx("Nothing waits to be sent.")),
    row(...(items.length ? [button(tx("Send now"), () => sendAll())] : []), button(tx("Close"), askClose, "big second")));
  ASK.dataset.outbox = "1";
}
ASK.addEventListener("close", () => { delete ASK.dataset.outbox; delete ASK.dataset.route; });
$("outbox").addEventListener("click", openOutbox);

// --- signing in, the connection, a new version -----------------------------------------------------------------------

const signInHere = () => { location.href = new URL(`auth/login?next=${encodeURIComponent("/felt")}`, REAL_API).href; };
function signedOutNow() {
  if (signedOut) return;
  signedOut = true;
  notice(tx("You are signed out. What you report waits on the phone until you sign in."), el("button", { type: "button", onclick: signInHere }, tx("Sign in")));
}
function showNet() {
  $("net").hidden = navigator.onLine;
  if (navigator.onLine && !signedOut) sendAll();
}
addEventListener("online", showNet);
addEventListener("offline", showNet);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && navigator.onLine && !signedOut) sendAll(); });
setInterval(() => { if (navigator.onLine && !signedOut) sendAll(); }, 60000);

if ("serviceWorker" in navigator) {
  const had = Boolean(navigator.serviceWorker.controller);
  navigator.serviceWorker.register("/felt-sw.js", { scope: "/felt", updateViaCache: "none" }).catch(() => {});
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (had) notice(tx("A new version of the page is ready."), el("button", { type: "button", onclick: () => location.reload() }, tx("Open it")));
    else keepForLater();
  });
}
// The first time the worker is there, what the page read before it came is read again, for the worker to keep: the
// page then opens without a connection from the next time on, not the time after.
function keepForLater() {
  Promise.all([ask("auth/me"), ask("owned/areas", { season }), ...areasAround().map(a => ask("owned/routes.geojson", { season, area: a })),
               ask("places.geojson"), ask("areas")]).catch(() => {});
}
const standalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
let installing = null;
addEventListener("beforeinstallprompt", e => { e.preventDefault(); installing = e; });

// --- more: the map to take along, the phone's room, signing in, language --------------------------------------------

const MB = n => `${(n / 1e6).toLocaleString(NUMBERS, { maximumFractionDigits: n < 1e7 ? 1 : 0 })} MB`;
let taking = null;            // the area whose map is being taken along, and whether to stop

async function areaRow(area) {
  const had = JSON.parse(localStorage.getItem(AREA_KEY(area)) || "null");
  const li = el("li", {}, el("span", { class: "name" }, `${area.toUpperCase()}${AREA_NAMES[area] ? ` – ${AREA_NAMES[area]}` : ""}`));
  if (taking && taking.area === area) {
    const bar = el("progress", { max: "1", value: "0" }), says = el("span", { class: "faint" }, tx("Starting…"));
    taking.show = (done, all) => { bar.max = all; bar.value = done; says.textContent = tx`${done.toLocaleString(NUMBERS)} of ${all.toLocaleString(NUMBERS)} tiles`; };
    taking.say = text => { says.textContent = text; };
    li.append(bar, says, el("button", { type: "button", onclick: () => { taking.stop = true; } }, tx("Stop")));
    return li;
  }
  if (had) li.append(el("span", { class: "faint" }, tx`On the phone since ${madeAt(had.at)}: ${MB(had.bytes)}`),
    el("button", { type: "button", onclick: () => takeAlong(area) }, tx("Bring up to date")),
    el("button", { type: "button", onclick: async () => { await caches.delete(`felt-area-${area}`); localStorage.removeItem(AREA_KEY(area)); openMore(); } }, tx("Let go")));
  else {
    const weighs = el("span", { class: "faint" });
    ask(`basemap/areas/${area}`, { brief: true }).then(p => { weighs.textContent = tx`About ${MB(p.bytes)}`; }).catch(() => {});
    li.append(weighs, el("button", { type: "button", disabled: taking ? "disabled" : null, onclick: () => takeAlong(area) }, tx("Take along")));
  }
  return li;
}
const AREA_NAMES = {};

// An area's map, its routes and places of both seasons, onto the phone. The map comes from the server tile by tile,
// those already on the phone left as they are.
async function takeAlong(area) {
  if (taking) return;
  taking = { area, stop: false, show: () => {}, say: () => {} };
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  openMore();
  try {
    // First what is known of the area in both seasons: its routes with all that is said of each, its issues, when the
    // routes were seen to, and its photos, small. Then the map.
    taking.say(tx("Routes, issues and photos…"));
    await Promise.all([ask("places.geojson"), ask("signs", { area }).catch(() => null)]);
    for (const s of ["summer", "winter"]) {
      const quietly = p => p.catch(() => null);
      const [over, , , , pics] = await Promise.all([quietly(ask(`owned/areas/${area}`, { season: s })),
        Promise.all([ask("owned/areas", { season: s }), quietly(ask("owned/routes.geojson", { season: s, area }))]),
        has("issues") ? quietly(ask("issues", { area, season: s })) : null, has("reports") ? quietly(ask("reports/status", { area, season: s })) : null,
        has("photos") ? quietly(ask("photos", { area, season: s })) : null]);
      for (const r of (over && over.routes) || []) {
        if (taking.stop) break;
        await Promise.all([quietly(ask(`owned/routes/${r.id}`)), has("photos") ? quietly(ask("photos", { route: r.id, season: s })) : null,
                           quietly(fetch(new URL(`owned/routes/${r.id}/gpx`, API), { headers: THROUGH }))]);
      }
      const small = (pics || []).map(x => photoUrl(x, "thumb"));
      const each = async () => { while (small.length && !taking.stop) { try { await fetch(small.pop()); } catch {} } };
      await Promise.all([1, 2, 3, 4].map(each));
    }
    const pack = await ask(`basemap/areas/${area}`), cache = await caches.open(`felt-area-${area}`), all = pack.list.length;
    // The map as it was taken along before, as PNG: let go, the WebP that comes instead being a fifth of it.
    for (const old of await cache.keys()) if (old.url.endsWith(".png")) await cache.delete(old);
    let done = 0, bytes = 0, failed = 0, next = 0;
    taking.show(0, all);
    const worker = async () => {
      while (next < all && !taking.stop) {
        const [z, x, y] = pack.list[next++], url = pack.url.replace("{z}", z).replace("{x}", x).replace("{y}", y);
        try {
          let r = await cache.match(url);
          if (!r) {
            r = await fetch(`${url}?pack=1`, { headers: THROUGH });
            if (r.status === 401) { signedOutNow(); taking.stop = true; break; }
            if (r.ok) await cache.put(url, r.clone()); else failed++;
          }
          if (r.ok) bytes += Number(r.headers.get("content-length")) || (await r.clone().blob()).size;
        } catch { failed++; }
        if (++done % 25 === 0 || done === all) taking.show(done, all);
      }
    };
    await Promise.all([1, 2, 3, 4, 5, 6].map(worker));
    if (!taking.stop) {
      localStorage.setItem(AREA_KEY(area), JSON.stringify({ at: Date.now(), tiles: all, bytes }));
      toast(failed ? tx`The map is on the phone, but ${failed} tiles could not be fetched: bring it up to date later` : tx("The map is on the phone"));
    }
  } catch (e) {
    toast(e.kind === "away" ? tx("No connection: the map cannot be taken along now") : e.message);
  } finally {
    taking = null;
    if (ASK.open && ASK.dataset.more) openMore();
  }
}

async function openMore() {
  const areas = new Set([...(me && me.profile && me.profile.areas ? me.profile.areas : [])].map(a => String(a.area || a).toLowerCase()));
  if (here) for (const r of near(here, 5000)) areas.add(r.code.slice(0, 3).toLowerCase());
  for (const k of Object.keys(localStorage)) if (k.startsWith("stiflyt2.felt.area.")) areas.add(k.slice(19));
  const room = el("p", { class: "faint" });
  if (navigator.storage && navigator.storage.estimate) navigator.storage.estimate().then(async s => {
    const held = navigator.storage.persisted ? await navigator.storage.persisted() : false;
    room.textContent = tx`On the phone: ${MB(s.usage || 0)}.` + " " + (held ? tx("The phone keeps it.") : tx("The phone may clear it when it runs short of room: open the page now and then, and put it on the home screen."));
  }).catch(() => {});
  const install = standalone() ? null
    : installing ? row(button(tx("Put Stiflyt on the home screen"), async () => { installing.prompt(); installing = null; }))
    : /iPhone|iPad|iPod/.test(navigator.userAgent) ? el("p", {}, tx("To have Stiflyt as an app: tap Share, then Add to Home Screen.")) : null;
  askOpen(el("h2", {}, tx("Stiflyt in the field")),
    el("section", {}, el("h3", {}, tx("The map to take along")),
      el("p", { class: "faint" }, tx("An area's map along its routes, and its routes and places, kept on the phone for where there is no connection. Take it along on Wi-Fi: an area is a few hundred MB.")),
      areas.size ? el("ul", { class: "items areas" }, ...await Promise.all([...areas].sort().map(areaRow))) : el("p", {}, tx("Choose your areas on the full pages, or stand in one.")),
      room),
    install ? el("section", {}, install) : null,
    el("section", {}, el("h3", {}, tx("You")),
      el("p", {}, me && me.name ? tx`Signed in as ${me.name}.` : tx("Not known who you are just now.")),
      signedOut ? row(button(tx("Sign in"), signInHere)) : null,
      el("p", {}, el("a", { href: "/" }, tx("The full pages")), " "), langSwitch()),
    row(button(tx("Close"), askClose, "big second")));
  ASK.dataset.more = "1";
}
ASK.addEventListener("close", () => { delete ASK.dataset.more; });
$("more").addEventListener("click", openMore);

// --- starting ----------------------------------------------------------------------------------------------------------

async function chooseSeason(to) {
  season = to; seasonChosen(to);
  await showRoutes();
  drawAreas();
  document.querySelector("#bar .season-switch").replaceWith(seasonSwitch(season, chooseSeason));
}
$("season").replaceWith(seasonSwitch(season, chooseSeason));

(async () => {
  showNet();
  sayWhere();
  try {
    me = await ask("auth/me");
    localStorage.setItem(ME_KEY, JSON.stringify(me));
  } catch (e) {
    if (e.kind === "away" && !me) notice(tx("Open the page once with a connection, signed in: then it works without."));
  }
  if (me && !(me.features || []).includes("field")) {
    notice(tx("The field page is not switched on for you: ask to be given the feature field."));
    return;
  }
  ask("areas").then(list => { for (const a of list) if (a.name) AREA_NAMES[a.prefix] = a.name; }).catch(() => {});
  sayWhere();
  await Promise.all([showRoutes(), showPlaces()]);
  drawAreas();
  showOutbox();
  if (standalone() && navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  if (navigator.onLine && !signedOut) sendAll();
})();
