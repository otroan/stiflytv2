// Who manages the land (the feature `authorities`, «Forvaltning»): for an area, who manages land its routes cross and
// which routes cross each; for a route, the municipalities, protected areas, reindeer herding, wild reindeer areas and
// heritage sites along it, in the order it crosses them, the whole route or a part of it; a click on the map off the
// routes says who manages the land there (a hut). All from public registers, worked out when asked for.
const hasAuthorities = () => (me.features || []).includes("authorities");
const AUTH_GREEN = "#2e7d32", AUTH_BROWN = "#8d5a2b", AUTH_BLUE = "#3f51b5", AUTH_HOT = "#e65100";
let authArea = null;         // what the area's routes cross: { key, found, problem }
let authAlong = null;        // the open route: { route, part: [from_km, to_km] | null, found, problem }
let authHot = null;          // the thing pointed at in the route's list: where the route is in it is drawn
const authPopup = new maplibregl.Popup({ closeButton: true, closeOnClick: false, maxWidth: "340px", className: "owned-box" });

whenLoaded(() => {
  map.addSource("authorities", { type: "vector", minzoom: 7, maxzoom: 14, tiles: [`${API}authorities/tiles/{z}/{x}/{y}.mvt`],
    attribution: tx("© Miljødirektoratet, Landbruksdirektoratet") });
  map.addSource("auth-hot", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  const off = { visibility: "none" };
  // Under the routes: the protected areas filled faintly, the national parks a little more; reindeer herding a brown
  // dashed edge, the wild reindeer areas a blue dotted one.
  map.addLayer({ id: "auth-protected-fill", type: "fill", source: "authorities", "source-layer": "protected", layout: off,
    paint: { "fill-color": AUTH_GREEN, "fill-opacity": ["case", ["==", ["get", "kind"], "nasjonalpark"], 0.13, 0.07] } }, "route-hot");
  map.addLayer({ id: "auth-protected-edge", type: "line", source: "authorities", "source-layer": "protected", layout: off,
    paint: { "line-color": AUTH_GREEN, "line-width": 1.4, "line-opacity": 0.8 } }, "route-hot");
  map.addLayer({ id: "auth-herding-edge", type: "line", source: "authorities", "source-layer": "herding", layout: off,
    paint: { "line-color": AUTH_BROWN, "line-width": 1.6, "line-dasharray": [4, 2], "line-opacity": 0.8 } }, "route-hot");
  map.addLayer({ id: "auth-wild-edge", type: "line", source: "authorities", "source-layer": "wild", layout: off,
    paint: { "line-color": AUTH_BLUE, "line-width": 1.6, "line-dasharray": [1, 2], "line-opacity": 0.8 } }, "route-hot");
  map.addLayer({ id: "auth-hot", type: "line", source: "auth-hot", layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": AUTH_HOT, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 4, 15, 9], "line-opacity": 0.85 } });
  drawAuthorities();
});

const spansSaid = spans => spans.map(s => `${kmOf(s.from_m)}–${kmOf(s.to_m)}`).join(", ") + " km";
const authLink = (href, text) => href && href.startsWith("http") ? el("a", { href, target: "_blank", rel: "noopener" }, text) : "";
function councilSaid(c) { return c ? c.name : ""; }

// One who manages land, as a row: what it is, who, and (along a route) where; pointing at it draws where the route is in it.
function authRow(what, sub, spans, lines, extra) {
  const hot = lines ? { onmouseenter: () => authPoint(lines), onmouseleave: () => authPoint(null), onfocus: () => authPoint(lines), onblur: () => authPoint(null), tabindex: 0 } : {};
  return el("li", { class: "hit", ...hot },
    el("div", {}, what, spans ? el("span", { class: "far" }, spansSaid(spans)) : ""),
    ...[].concat(sub).filter(Boolean).map(s => el("div", { class: "sub" }, s)), extra || "");
}
function authPoint(lines) { authHot = lines; drawAuthorities(); }

function protectedRow(p, along) {
  return authRow(el("strong", {}, p.name),
    [p.manager ? tx`Managed by ${p.manager}${p.manager_said ? ` (${p.manager_said})` : ""}` : tx("Who manages it is not said."),
     el("span", {}, authLink(p.regulation, tx("Regulation")), p.regulation && p.factsheet ? " · " : "", authLink(p.factsheet, tx("Fact sheet")))],
    along ? p.spans : null, along ? p.lines : null);
}
function herdingRow(h, along) {
  return authRow(el("strong", {}, h.name || h.code), [h.kind_said], along ? h.spans : null, along ? h.lines : null);
}
function wildRow(w, along) {
  return authRow(el("strong", {}, w.area), [w.board ? tx`Wild reindeer board: ${w.board}` : "", authLink(w.factsheet, tx("Fact sheet"))],
    along ? w.spans : null, along ? w.lines : null,
    (w.uses || []).length ? el("ul", { class: "auth-uses" }, ...w.uses.map(u => authRow(u.name, u.period_said ? [u.period_said] : [], along ? u.spans : null, along ? u.lines : null))) : "");
}
function municipalityRow(m, along) {
  return authRow(el("strong", {}, m.name), [[m.county ? m.county.name : "", m.sami ? tx("in the Sami language administrative area") : ""].filter(Boolean).join(", ")],
    along ? m.spans : null, along ? m.lines : null);
}
function authGroup(title, rows) { return rows.length ? [el("h3", {}, title), el("ul", { class: "owned-along auth" }, ...rows)] : []; }
function authSources(notLoaded) {
  return [notLoaded && notLoaded.length ? el("div", { class: "error" }, tx`Not imported here: ${notLoaded.join(", ")}.`) : "",
    el("div", { class: "sub", style: "margin-top:6px" }, tx("From public registers: Kartverket (municipalities, counties), Miljødirektoratet (protected areas, wild reindeer), Landbruksdirektoratet (reindeer herding), Riksantikvaren (heritage). They say who manages the land, not what the rules ask of the work: that is in the regulations, and with those who manage it."))];
}

// The route's part among the authorities: fetched when it is opened there, for a part of it when one is asked for.
function routeAuthorities(r) {
  if (!authAlong || authAlong.route !== r.id) { authAlong = { route: r.id, part: null, found: null, problem: null }; fetchAlong(r); }
  const A = authAlong, f = A.found;
  const from = el("input", { type: "number", min: 0, step: 0.1, value: A.part ? A.part[0] : "", placeholder: "0", "aria-label": tx("From km"), style: "width:4.5em" });
  const to = el("input", { type: "number", min: 0, step: 0.1, value: A.part ? A.part[1] : "", placeholder: f ? kmOf(f.metres) : "", "aria-label": tx("To km"), style: "width:4.5em" });
  const ask = () => {
    const a = parseFloat(from.value), b = parseFloat(to.value);
    A.part = isNaN(a) && isNaN(b) ? null : [isNaN(a) ? 0 : a, isNaN(b) ? (f ? f.metres : r.on_foot_m) / 1000 : b];
    A.found = null; A.problem = null; fetchAlong(r); renderRoute();
  };
  const h = f && f.heritage;
  return [el("h2", { class: "next" }, tx("Who manages the land")),
    el("div", { class: "part-ask" }, el("div", { class: "sub" }, tx("Only a part of it, as where a work party is to be:")), tx("from km "), from, tx(" to km "), to, " ",
      el("button", { class: "btn", onclick: ask }, tx("Show")),
      A.part ? el("button", { class: "btn", onclick: () => { from.value = to.value = ""; ask(); } }, tx("The whole route")) : ""),
    !f ? el("div", { class: A.problem ? "error" : "sub" }, A.problem || tx("Working out who manages the land along it…")) : el("div", {},
      el("div", { class: "sub" }, A.part ? tx`From km ${kmOf(f.from_m)} to ${kmOf(f.to_m)}, in the order the route crosses them.` : tx`Along its ${km(f.metres / 1000)}, in the order it crosses them.`),
      ...authGroup(tx("Protected areas"), f.protected.map(p => protectedRow(p, true))),
      ...authGroup(tx("Reindeer herding"), f.reindeer_herding.map(x => herdingRow(x, true))),
      ...authGroup(tx("Wild reindeer"), f.wild_reindeer.map(x => wildRow(x, true))),
      ...authGroup(tx("Municipalities"), f.municipalities.map(m => municipalityRow(m, true))),
      f.outside.length ? el("div", { class: "sub" }, tx`In no municipality of Norway (abroad, or at sea): ${spansSaid(f.outside)}.`) : "",
      ...(h && h.count ? [el("h3", {}, tx("Heritage")), el("details", { class: "auth-heritage" },
        el("summary", {}, tx`${many(h.count, "heritage site", "heritage sites")} within ${h.near_m} m, ${h.protected} of them automatically protected`,
          h.councils.length ? el("span", { class: "sub" }, ` · ${h.councils.map(c => c.council).join(", ")}`) : ""),
        el("ul", {}, ...h.sites.map(s => el("li", {}, el("span", { class: "far" }, `${kmOf(s.at_m)} km`), s.url ? authLink(s.url, s.name || tx("A heritage site")) : (s.name || tx("A heritage site")),
          s.protected ? el("span", { class: "sub" }, tx(", automatically protected")) : ""))))] : []),
      ...authSources(f.not_loaded))];
}
function fetchAlong(r) {
  const mine = authAlong, part = mine.part;
  authHot = null;
  get("authorities/along", { route: r.id, ...(part ? { from_m: Math.round(part[0] * 1000), to_m: Math.round(part[1] * 1000) } : {}) })
    .then(f => { mine.found = f; }).catch(err => { mine.problem = err.message; })
    .then(() => { if (authAlong === mine && route === r.code) renderRoute(); });
}

// The area among the authorities: who manages land its routes cross, and which routes cross each; then its routes.
function renderAuthorities() {
  const key = `${area}:${season}`;
  if (!authArea || authArea.key !== key) {
    const mine = authArea = { key, found: null, problem: null };
    get("authorities/area", { area, season }).then(f => { mine.found = f; }).catch(err => { mine.problem = err.message; })
      .then(() => { if (authArea === mine && view === "authorities" && !route) render(); });
  }
  const back = el("div", { class: "backbar" }, el("button", { class: "btn", onclick: () => visit({ area: null, route: null, site: null, entry: null, report: null }) }, tx("‹ Areas")));
  const f = authArea.found;
  const codes = list => el("div", { class: "auth-routes" }, ...list.map(c => el("button", { class: "link", onclick: () => showRoute(c) }, c)));
  const withRoutes = (row, h) => { row.append(codes(h.routes)); return row; };
  const of = about => f ? f.authorities.filter(h => h.about === about) : [];
  const rows = over ? over.routes.slice().sort((a, b) => a.code.localeCompare(b.code, "en", { numeric: true })) : [];
  const onRoute = f ? Object.fromEntries(f.routes.map(r => [r.id, r])) : {};
  panel.replaceChildren(back,
    el("h2", { class: "area" }, tx`Who manages the land in ${area.toUpperCase()}`),
    el("div", { class: "sub" }, tx("Who manages the land the routes cross, and which routes cross each. Open a route for where along it, or click the map off the routes for who manages the land there (a hut).")),
    !f ? el("div", { class: authArea.problem ? "error" : "sub" }, authArea.problem || tx("Working out who manages the land…")) : el("div", {},
      ...authGroup(tx("Protected areas"), of("protected").map(h => withRoutes(protectedRow(h, false), h))),
      ...authGroup(tx("Reindeer herding"), of("reindeer_herding").map(h => withRoutes(herdingRow(h, false), h))),
      ...authGroup(tx("Wild reindeer"), of("wild_reindeer").map(h => withRoutes(wildRow(h, false), h))),
      ...authGroup(tx("Municipalities"), of("municipalities").map(h => withRoutes(municipalityRow(h, false), h))),
      el("h3", {}, tx("Routes")),
      el("ul", {}, ...rows.map(r => el("li", { class: "hit", tabindex: 0, onclick: () => showRoute(r.code), onkeydown: enter(() => showRoute(r.code)),
        onmouseenter: () => pointRoute(r.id), onmouseleave: () => pointRoute(null) },
        el("span", { class: "code" }, r.code), el("span", { class: "grow" }, r.name || "",
          onRoute[r.id] && onRoute[r.id].protected.length ? el("div", { class: "sub" }, onRoute[r.id].protected.join(", ")) : ""),
        el("span", { class: "far" }, km(r.on_foot_m / 1000))))),
      ...authSources(f.not_loaded)));
}

// Who manages the land at a spot: asked for by a click on the map off the routes, among the authorities.
async function authoritiesAt(lngLat) {
  authPopup.setLngLat(lngLat).setDOMContent(el("div", { class: "sub" }, tx("Looking it up…")));
  if (!authPopup.isOpen()) authPopup.addTo(map);
  let f;
  try { f = await get("authorities/at", { lon: lngLat.lng, lat: lngLat.lat }); }
  catch (err) { authPopup.setDOMContent(el("div", { class: "error" }, err.message)); return; }
  const m = f.municipality;
  authPopup.setDOMContent(el("div", {},
    m ? el("div", {}, el("strong", {}, m.name), m.county ? `, ${m.county.name}` : "", m.sami ? el("div", { class: "sub" }, tx("in the Sami language administrative area")) : "")
      : el("div", { class: "sub" }, tx("In no municipality of Norway.")),
    ...f.protected.map(p => el("div", { class: "owned-unit" }, el("strong", {}, p.name),
      el("div", { class: "sub" }, p.manager ? tx`Managed by ${p.manager}` : ""), el("div", { class: "sub" }, authLink(p.regulation, tx("Regulation"))))),
    ...f.reindeer_herding.map(h => el("div", { class: "owned-unit" }, el("strong", {}, h.name || h.code), el("div", { class: "sub" }, h.kind_said))),
    ...f.wild_reindeer.map(w => el("div", { class: "owned-unit" }, el("strong", {}, w.area), el("div", { class: "sub" }, w.board ? tx`Wild reindeer board: ${w.board}` : ""),
      ...w.uses.map(u => el("div", { class: "sub" }, `${u.name}${u.period_said ? `, ${u.period_said}` : ""}`)))),
    f.heritage.count ? el("div", { class: "owned-unit sub" }, tx`${many(f.heritage.count, "heritage site", "heritage sites")} within ${f.heritage.near_m} m`) : ""));
}

// On the map, among the authorities: the areas, and where the open route is in the one pointed at in its list.
function drawAuthorities() {
  whenLoaded(() => {
    if (!map.getLayer("auth-protected-fill")) return;
    const on = view === "authorities" && hasAuthorities();
    if (!on) authPopup.remove();
    for (const id of ["auth-protected-fill", "auth-protected-edge", "auth-herding-edge", "auth-wild-edge"]) map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
    const features = on && route && authHot ? authHot.map(coordinates => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates } })) : [];
    map.getSource("auth-hot").setData({ type: "FeatureCollection", features });
  });
}
