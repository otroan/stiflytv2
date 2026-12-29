// The route selected: drawn with a halo and described in the panel; the side, between the list and one route;
// what a click on the map finds.
"use strict";
// The selected route: drawn with a halo, described in the panel.
const selected = document.getElementById("selected");
async function selectRoute(id, sure) {
  if (openRoute && unsaved.changes.length && !sure) { beforeLeaving(() => selectRoute(id, true)); return; }
  openRoute = null;
  asideList(id);          // before the panel is shown: showing it moves the list
  selected.hidden = false;
  selected.replaceChildren(el("div", { class: "empty" }, tx("Loading route…")));
  let r;
  try { r = await get(`routes/${encodeURIComponent(id)}`); }
  catch (err) { selected.replaceChildren(el("div", { class: "error" }, tx`Could not load the route: ${err.message}`)); return; }
  whenStyled(() => {
    map.getSource("selected").setData({ type: "Feature", properties: {}, geometry: r.geometry });
    map.fitBounds([[r.bbox[0], r.bbox[1]], [r.bbox[2], r.bbox[3]]], { padding: 60, maxZoom: 15, animate: !calm });
  });
  for (const li of document.querySelectorAll("li.hit")) li.classList.toggle("current", li.dataset.route === id);

  const facts = el("dl", {},
    el("dt", {}, tx("Maintained by")), el("dd", {}, ...whoMaintains(r.maintainers)),
    el("dt", {}, tx("Length")), el("dd", {}, km(r.length_m / 1000)),
    el("dt", {}, tx("Segments")), el("dd", {}, `${r.segment_count}` + (r.unmarked_segments ? tx`, ${r.unmarked_segments} not marked` : "")));
  if (r.water_m) facts.append(el("dt", {}, tx("Over water")), el("dd", {}, tx`${km(r.water_m / 1000)} of it, as Turrutebasen records it`));
  if (r.grading) facts.append(el("dt", {}, tx("Grading")), el("dd", {}, r.grading));
  if (r.names && r.names.length > 1) facts.append(el("dt", {}, tx("Also named")), el("dd", {}, r.names.filter(n => n !== r.name).join("; ")));

  let paths;
  if (r.near_path_share === null) {
    paths = el("div", { class: "sub" }, tx("No mapped paths are loaded around this route."));
  } else {
    const pct = Math.round(r.near_path_share * 100);
    paths = el("div", {}, tx`${pct} % lies within 20 m of a mapped path`,
      el("div", { class: "bar", role: "img", "aria-label": tx`${pct} percent` }, el("i", { style: `width:${pct}%` })));
  }

  const heritage = r.heritage.length
    ? el("ul", {}, ...r.heritage.slice(0, 12).map(h => el("li", { class: "sub" },
        safeLink(h.url, h.name || h.id), `, ${h.distance_m} m`)))
    : el("div", { class: "sub" }, tx("None within 50 m."));
  const parcels = r.parcels.length
    ? el("div", { class: "sub" }, tx`${r.parcels.length} parcels: ` + r.parcels.slice(0, 8).map(p => p.matrikkel).join(", ") + (r.parcels.length > 8 ? " …" : ""))
    : el("div", { class: "sub" }, tx("No parcels are loaded here."));

  const shapeLine = !r.shape ? null : el("div", {},
    { line: tx("One line with two ends."), loop: tx("A closed loop with no ends."),
      branched: tx`One piece with ${r.shape.ends} ends: it has spurs or forks.`,
      pieces: tx`In ${r.shape.pieces} separate pieces, with ${r.shape.ends} ends.` }[r.shape.shape]);
  const ends = el("ul", {}, ...r.ends.map(a => el("li", { class: "hit", tabindex: 0, onclick: () => showAnchor(a),
      onkeydown: e => { if (e.key === "Enter") showAnchor(a); } },
    el("span", { class: "grow" }, a.name || KIND[a.kind], " ", el("span", { class: "sub" }, a.named ? KIND[a.kind].toLowerCase() : tx`near, ${KIND[a.kind].toLowerCase()}`)),
    el("span", { class: "num" }, `${a.offset_m} m`))));

  const codeBox = el("input", { type: "text", value: r.label, "aria-label": tx("Code for your route"), maxlength: 40, style: "width:9em" });
  const yours = r.owned_route_id
    ? el("div", { class: "actions" }, el("button", { class: "btn main", onclick: () => openOwnedRoute(r.owned_route_id) }, tx("Open your route")))
    : LINES ? el("form", { class: "actions", onsubmit: async e => {
        e.preventDefault();
        try { await makeRouteYours(r.id, codeBox.value); }
        catch (err) { selected.append(el("div", { class: "error", role: "alert" }, tx`Not made yours: ${err.message}`)); }
      } }, codeBox, el("button", { class: "btn main" }, tx("Make this route yours")),
      r.label !== r.code ? el("div", { class: "sub" }, tx("The code is yours to choose. Left as it is, it is kept as a temporary code.")) : "") : "";

  selected.replaceChildren(
    backBar(r.label),
    el("h2", {}, tx("Route candidate")),
    el("div", {}, el("strong", {}, r.label), " ", r.name || ""),
    r.label !== r.code ? el("div", { class: "sub" }, tx`Turrutebasen calls this ${r.code}, a code it also uses for other routes.`) : "",
    facts, yours,
    el("h2", { class: "next" }, tx("Starts and ends at")), shapeLine || "", ends,
    el("h2", { class: "next" }, tx("Mapped paths")), paths,
    el("h2", { class: "next" }, tx`Heritage sites (${r.heritage.length})`), heritage,
    el("h2", { class: "next" }, tx("Property")), parcels);
  selected.scrollIntoView({ block: "nearest" });
  remember("route", id);
}
// The panel does not wait for the map: the map may still be fetching tiles.
function whenStyled(draw) {
  if (map.getSource("selected")) draw(); else map.once("styledata", () => whenStyled(draw));
}
// The selected route is part of the address, so a view can be linked to.
function remember(key, value) {
  const url = new URL(location.href);
  if (value) url.searchParams.set(key, value); else url.searchParams.delete(key);
  history.replaceState(null, "", url);
}
let would = false;     // lines a change would give are being shown

// The side shows the list or one route. Opening a route puts the list aside and remembers where it stood;
// leaving the route brings it back there, with the row that was open marked.
let listAt = null, lastOpen = null;
function asideList(id) {
  const list = document.getElementById("bylist"), scroll = document.getElementById("scroll");
  if (!list.hidden) { listAt = scroll.scrollTop; list.hidden = true; }
  lastOpen = id;
  scroll.scrollTop = 0;
}
function backBar(label) {
  const rows = [...document.querySelectorAll("#routelist li.hit")], at = rows.findIndex(li => li.dataset.route === String(lastOpen));
  const step = by => el("button", { class: "btn", disabled: at < 0 || !rows[at + by], title: by < 0 ? tx("The route before this one in the list") : tx("The next route in the list"),
    "aria-label": by < 0 ? tx("Previous route in the list") : tx("Next route in the list"), onclick: () => rows[at + by].click() }, by < 0 ? "‹" : "›");
  return el("div", { class: "backbar" },
    el("button", { class: "btn", title: tx("Back to the list of routes"), onclick: () => beforeLeaving(clearRoute) }, tx("‹ All routes")),
    el("span", { class: "grow sub" }, label || ""), step(-1), step(1));
}
function clearRoute() {
  const list = document.getElementById("bylist");
  if (list.hidden) {
    list.hidden = false;
    for (const li of document.querySelectorAll("#routelist li.hit")) li.classList.toggle("last", li.dataset.route === String(lastOpen));
    requestAnimationFrame(() => { if (listAt !== null) document.getElementById("scroll").scrollTop = listAt; });
  }
  openRoute = null;
  leaveProfile();
  if (would) showWould(null);
  if (fixing) setFixing(false);
  map.getCanvas().style.cursor = "";
  map.getSource("held").setData({ type: "FeatureCollection", features: [] });
  map.getSource("selected").setData({ type: "FeatureCollection", features: [] });
  selected.hidden = true;
  remember("route", null);
  showCorners();
  for (const li of document.querySelectorAll("li.hit.current")) li.classList.remove("current");
}
function safeLink(url, text) {
  return typeof url === "string" && url.startsWith("https://")
    ? el("a", { href: url, target: "_blank", rel: "noopener" }, text) : document.createTextNode(text);
}

// Click the map: what is here?
const CLICKABLE = ["anchors", "meetings", "trails-marked", "trails-unmarked", "trails-water", "paths", "roads", "osm-paths", "osm-roads", "info_points", "heritage-fill", "parcels"];
map.on("click", e => {
  if (routing) {
    // A click on a marker means that spot exactly; near a junction means the junction, as wide as 14 pixels are now.
    const spot = map.queryRenderedFeatures(around(e.point, 8), { layers: ["owned-places", "owned-access", "selected-nodes"] })[0];
    routing.points.push(spot ? spot.geometry.coordinates.slice(0, 2) : [e.lngLat.lng, e.lngLat.lat]);
    routing.reach = Math.max(routing.reach || 0, Math.min(500, Math.max(15, 14 * 78271.517 * Math.cos(e.lngLat.lat * Math.PI / 180) / 2 ** map.getZoom())));
    routing.way = null; showRouting(); planRouting(); return;
  }
  if (draft) { draft.points.push([e.lngLat.lng, e.lngLat.lat]); showDraft(); return; }
  if (pick) { const done = pick; endPick(); done(e.lngLat, e.point); return; }
  const box = [[e.point.x - 5, e.point.y - 5], [e.point.x + 5, e.point.y + 5]];
  if (postClicked(e) || photoClicked(box) || issueClicked(box, e.lngLat)) return;
  // A marker wins over the ring around it and the line through it: the line can be clicked anywhere else.
  const finding = map.queryRenderedFeatures(box, { layers: ["findings"] })[0];
  const mine = map.queryRenderedFeatures(box, { layers: ["owned-places", "owned-access"] })[0];
  const hut = !mine && hutAt(e.point);
  if (hut) { showHut(hut.properties, hut.geometry.coordinates); return; }
  if (mine) { openPlace(mine.properties.type === "place" ? mine.properties.id : mine.properties.place_id); return; }
  const anchor = map.queryRenderedFeatures(box, { layers: ["anchors", "meetings"] })[0];
  if (anchor) { openAnchor(anchor.properties.id, anchor.geometry.coordinates, finding && finding.properties); return; }
  if (finding) { showFinding({ ...finding.properties, lon: finding.geometry.coordinates[0], lat: finding.geometry.coordinates[1] }, false); return; }
  const legs = map.queryRenderedFeatures(box, { layers: YOURS });
  // A stretch of the route that is open is what is worked on: its popup. A line of another route means that
  // route: it is opened instead (carrying the open one on along another line is a tool in its panel).
  const own = openRoute && legs.find(f => inOpenRoute(f));
  if (own) { stretchPopup(own, e.lngLat); return; }
  if (legs.length) {
    const sharing = JSON.parse(legs[0].properties.routes || "[]");
    if (sharing.length < 2) { switchTo(sharing[0] || { id: legs[0].properties.route_id, code: legs[0].properties.codes }, e.lngLat); return; }
    chooseRoute(sharing, e.lngLat);
    return;
  }
  // From far off, with no route open: the way to the area whose routes are nearest, where it is not the one chosen.
  const chosen = (areaSelect.value || "").toLowerCase(), near = !openRoute && map.getZoom() < LINES_FROM ? areaAt(e.point, ["yours-overview"], { not: chosen || null }) : null;
  const there = near && ownedAreas.find(a => a.area === near), option = there && [...areaSelect.options].find(o => o.value.toLowerCase() === near);
  if (option) { offerArea(there, e.lngLat, () => { areaSelect.value = option.value; areaSelect.dispatchEvent(new Event("change")); }); return; }
  const seen = new Set(), body = el("div", { class: "pop" }), lone = trailAt(box);
  if (lone) body.append(trailSaid(lone, closePopups));
  for (const f of map.queryRenderedFeatures(box, { layers: CLICKABLE })) {
    const key = `${f.layer.source}/${f.properties.kind || ""}/${f.properties.id}`;
    if (seen.has(key) || seen.size >= 8) continue;
    seen.add(key);
    const p = f.properties;
    if (f.layer.source === "trails" && !p.id) {
      body.append(el("h3", {}, "Turrutebasen"), el("div", {}, tx("Zoom in to see which routes use this trail.")));
    } else if (f.layer.source === "trails") {
      const routes = el("div", { class: "sub" }, tx("Loading routes…"));
      body.append(el("h3", {}, p.water ? tx("Turrutebasen segment, over water") : p.marked ? tx("Turrutebasen segment") : tx("Turrutebasen segment, not marked")),
        el("div", {}, `${p.length_m} m`), routes,
        el("div", { class: "sub" }, tx`Source: Turrutebasen, Kartverket, segment ${p.id}.`));
      get("routes", { segment: p.id }).then(list => {
        routes.replaceChildren(...list.flatMap((r, i) => [i ? ", " : "",
          el("button", { class: "link", onclick: () => selectRoute(r.id) }, r.label)]));
        if (!list.length) routes.textContent = tx("No route uses this segment.");
      }).catch(() => { routes.textContent = p.codes || ""; });
      if (openRoute) body.append(el("div", { class: "actions" }, el("button", { class: "btn main", onclick: () => carryOn({ segment_id: p.id }) }, tx`Carry ${openRoute.code} on along this`)));
    } else if (f.layer.source === "paths") {
      body.append(el("h3", {}, p.kind === "traktorveg" ? tx("Mapped tractor road") : tx("Mapped path")), el("div", {}, `${p.length_m} m (${p.kind})`),
        el("div", { class: "sub" }, tx("Source: FKB Traktorveg og sti, from Kartverket's open WFS. CC BY 4.0. Routes can be laid on it.")));
    } else if (f.layer.source === "roads") {
      const owner = { E: tx("European road"), R: tx("national road"), F: tx("county road"), K: tx("municipal road"), P: tx("private road"), S: tx("forest road") }[p.category];
      body.append(el("h3", {}, p.name || tx("Road")), el("div", {}, [p.kind, owner, `${p.length_m} m`].filter(Boolean).join(", ")),
        el("div", { class: "sub" }, tx`Source: NVDB Vegnett Pluss, Kartverket, link ${p.id}. CC BY 4.0. Routes can be laid on it.`));
    } else if (f.layer.source === "osm") {
      body.append(el("h3", {}, "OpenStreetMap"), el("div", {}, [p.name, p.kind, p.sac_scale && tx`difficulty ${p.sac_scale}`, p.visibility && tx`visibility ${p.visibility}`, p.surface].filter(Boolean).join(", ")),
        el("div", { class: "sub" }, `${p.length_m} m. `, el("a", { href: `https://www.openstreetmap.org/way/${encodeURIComponent(p.id)}`, target: "_blank", rel: "noopener" }, `way ${p.id}`),
          "."), el("div", { class: "sub" }, tx("Source: OpenStreetMap contributors. ODbL: to compare with, its line cannot be taken over.")));
    } else if (f.layer.source === "info_points") {
      body.append(el("h3", {}, tx("Route info point")), el("div", {}, p.info || tx("No description")), el("div", { class: "sub" }, p.maintainer || ""));
    } else if (f.layer.source === "heritage") {
      body.append(el("h3", {}, tx("Heritage site")), el("div", {}, safeLink(p.url, p.name || p.id)),
        el("div", { class: "sub" }, [p.category, p.protection].filter(Boolean).join(", ")));
    } else if (f.layer.source === "parcels") {
      body.append(el("h3", {}, tx("Property parcel")), el("div", {}, p.matrikkel || p.id), el("div", { class: "sub" }, tx`Municipality ${p.municipality_no}`));
    }
  }
  if (seen.size || lone) new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(e.lngLat).setDOMContent(body).addTo(map);
});
for (const id of [...CLICKABLE, "photos", "photo-groups", "entries", "unnumbered", "unnumbered-near", "huts", "owned-places", "owned-access", "yours-marked", "yours-unmarked", "yours-water", "yours-glacier", "yours-discontinued"]) {
  map.on("mouseenter", id, () => { if (!pick) map.getCanvas().style.cursor = "pointer"; });
  map.on("mouseleave", id, () => { if (!pick) map.getCanvas().style.cursor = ""; });
}
