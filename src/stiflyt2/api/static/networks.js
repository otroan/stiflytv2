// The trail networks near the towns (/nett, the feature `networks`): the marked trails of a wood, put together from
// junction to junction. To look at: /nett?n=Lillomarka. What a stretch or a junction is called here holds for what the
// server answered now, so nothing is linked to by it.
"use strict";
translatePage();
const side = document.getElementById("net"), nothing = { type: "FeatureCollection", features: [] };
const BLUE = "#1565c0", NUMBERED = "#7a1e2c", MOST_LISTED = 60;
let me = {}, nets = [], net = null, chosen = null, words = "";
const map = new maplibregl.Map({
  container: "map", hash: true, center: [10.85, 60], zoom: 10, maxZoom: 18,
  style: { version: 8, glyphs: `${location.origin}/static/vendor/glyphs-1/{fontstack}/{range}.pbf`,
    sources: { ...baseSources(), boundary: { type: "geojson", data: nothing }, stretches: { type: "geojson", data: nothing }, junctions: { type: "geojson", data: nothing } },
    layers: [...baseLayers(),
      { id: "boundary", type: "line", source: "boundary", paint: { "line-color": "#16242e", "line-width": 1.6, "line-dasharray": [4, 3], "line-opacity": 0.6 } },
      { id: "chosen", type: "line", source: "stretches", filter: ["==", ["get", "id"], 0], layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#f5c400", "line-width": 11 } },
      { id: "stretches", type: "line", source: "stretches", layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["case", ["get", "numbered"], NUMBERED, BLUE], "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1.6, 15, 4] } },
      { id: "junctions", type: "circle", source: "junctions", minzoom: 11,
        paint: { "circle-color": "#fff", "circle-stroke-color": ["case", ["get", "end"], "#7a8691", "#16242e"], "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 11, 1, 15, 2],
                 "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, ["case", ["get", "end"], 1.5, 2.2], 15, ["case", ["get", "end"], 4, 6]] } },
      { id: "junction-names", type: "symbol", source: "junctions", minzoom: 12.5, filter: ["==", ["get", "at"], true],
        layout: { "text-field": ["get", "name"], "text-font": ["Open Sans Semibold"], "text-size": 12, "text-anchor": "top", "text-offset": [0, 0.6], "text-optional": true },
        paint: { "text-color": "#16242e", "text-halo-color": "#fff", "text-halo-width": 1.6 } }] } });
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new BaseControl(), "top-right");
map.addControl(new maplibregl.ScaleControl(), "bottom-right");
const drawn = new Promise(ready => map.on("load", ready));

const junction = id => net.junctions.find(j => j.id === id), stretch = id => net.stretches.find(s => s.id === id);
const called = j => !j.name ? tx("a junction with no name") : j.at ? j.name : tx`near ${j.name}`;
const whole = s => s.ends.map(e => called(junction(e))).join(" – ");
const far = m => m >= 1000 ? km(m / 1000) : `${m} m`;
const row = (words_, far_, onclick) => el("li", {}, el("button", { type: "button", onclick }, el("span", { class: "grow" }, words_), el("span", { class: "far" }, far_)));

function choose(what, id, move) {
  chosen = what ? { what, id } : null;
  const ids = !chosen ? [] : what === "stretch" ? [id] : junction(id).stretches;
  map.setFilter("chosen", ["in", ["get", "id"], ["literal", ids]]);
  if (chosen && move) {
    if (what === "junction") map.easeTo({ center: [junction(id).lon, junction(id).lat], zoom: Math.max(map.getZoom(), 14), animate: !calm });
    else map.fitBounds(boundsOf(stretch(id).geometry.coordinates), { padding: 90, maxZoom: 15.5, animate: !calm });
  }
  draw();
  side.querySelector(".chosen")?.scrollIntoView({ block: "nearest" });
}
const boundsOf = line => line.reduce((b, c) => b.extend(c), new maplibregl.LngLatBounds(line[0], line[0]));

function chosenBox() {
  if (!chosen) return "";
  const close = el("button", { class: "close", type: "button", onclick: () => choose(null) }, tx("Close"));
  if (chosen.what === "junction") {
    const j = junction(chosen.id), others = j.stretches.map(stretch);
    return el("div", { class: "chosen" }, close, el("h2", {}, called(j)),
      el("div", { class: "quiet" }, others.length === 1 ? tx("A trail starts or ends here.") : tx`${many(others.length, "stretch", "stretches")} from here:`),
      el("ul", {}, ...others.map(s => { const there = s.ends[0] === j.id ? s.ends[1] : s.ends[0];
        return row(there === j.id ? tx("round and back here") : called(junction(there)), far(s.length_m), () => choose("junction", there, true)); })));
  }
  const s = stretch(chosen.id);
  return el("div", { class: "chosen" }, close, el("h2", {}, whole(s)),
    el("dl", {}, el("dt", {}, tx("Length")), el("dd", {}, far(s.length_m)),
      el("dt", {}, tx("Looked after by")), el("dd", {}, s.maintainers.join(", ")),
      el("dt", {}, tx("Route numbers")), el("dd", {}, s.routes.join(", ") || tx("none")),
      el("dt", {}, tx("In Turrutebasen")), el("dd", {}, many(s.segments.length, "segment", "segments"))),
    el("ul", {}, ...[...new Set(s.ends)].map(e => row(called(junction(e)), many(junction(e).stretches.length, "stretch", "stretches"), () => choose("junction", e, true)))));
}
const listBox = el("div", {});
function drawList() {
  const w = words.trim().toLowerCase(), found = net.stretches.filter(s => !w || `${whole(s)} ${s.routes.join(" ")} ${s.maintainers.join(" ")}`.toLowerCase().includes(w));
  listBox.replaceChildren(el("ul", {}, ...found.slice(0, MOST_LISTED).map(s => row(whole(s), far(s.length_m), () => choose("stretch", s.id, true)))),
    found.length > MOST_LISTED ? el("p", { class: "quiet" }, tx`The ${MOST_LISTED} longest of ${found.length}. Search, or click in the map, for the others.`)
      : found.length ? "" : el("p", { class: "quiet" }, tx("No stretch has those words.")));
}
const search = el("input", { type: "search", placeholder: tx("Search the stretches (e.g. Lilloseter, osl12)"), "aria-label": tx("Search the stretches"), oninput: e => { words = e.target.value; drawList(); } });
function draw() {
  const f = net.facts, loose = net.stretches.filter(s => s.part > 1);
  const pick = nets.length > 1 ? el("select", { "aria-label": tx("Trail network"), onchange: e => open(e.target.value) },
    ...nets.map(n => el("option", { value: n.name, selected: n.name === net.name }, n.name))) : "";
  side.replaceChildren(pick, el("h1", {}, net.name), el("div", { class: "quiet" }, tx`Looked after by ${net.association}`),
    chosenBox(),
    el("dl", {}, el("dt", {}, tx("Marked trail")), el("dd", {}, km(f.length_m / 1000)),
      el("dt", {}, tx("With a route number")), el("dd", {}, km(f.numbered_m / 1000)),
      el("dt", {}, tx("Stretches")), el("dd", {}, String(f.stretches)),
      el("dt", {}, tx("Junctions")), el("dd", {}, String(f.junctions)),
      el("dt", {}, tx("Ends")), el("dd", {}, String(f.ends))),
    el("div", { class: "key" }, el("span", {}, el("i", { style: `background:${BLUE}` }), tx("no route number")), el("span", {}, el("i", { style: `background:${NUMBERED}` }), tx("with a route number")),
      el("span", {}, el("i", { class: "dot" }), tx("junction")), el("span", {}, el("i", { class: "dot end" }), tx("end"))),
    loose.length ? el("details", {}, el("summary", {}, tx`Not joined to the rest (${loose.length})`),
      el("div", { class: "quiet" }, tx("Trails that hang together with nothing else in the network: a gap in Turrutebasen, or a trail by itself.")),
      el("ul", {}, ...loose.map(s => row(whole(s), far(s.length_m), () => choose("stretch", s.id, true))))) : "",
    el("h2", {}, tx("Stretches, from junction to junction")), search, listBox,
    el("p", { class: "quiet" }, tx("Every trail DNT looks after inside the dashed line, as Turrutebasen has it. The names are those nearest on the map: they are not checked.")));
  drawList();
}
async function open(name) {
  const which = nets.find(n => n.name === name) || nets[0];
  side.replaceChildren(el("p", { class: "quiet" }, tx("Loading…")));
  try { net = await get(`networks/${which.id}`); } catch (err) { side.replaceChildren(el("p", { class: "error" }, err.message)); return; }
  chosen = null; words = search.value = "";
  history.replaceState(null, "", `/nett?n=${encodeURIComponent(net.name)}${location.hash}`);
  document.title = `Stiflyt v2: ${net.name}`;
  draw();
  await drawn;
  const line = (geometry, properties) => ({ type: "Feature", geometry, properties }), all = features => ({ type: "FeatureCollection", features });
  map.setFilter("chosen", ["==", ["get", "id"], 0]);
  map.getSource("boundary").setData(line(net.boundary, {}));
  map.getSource("stretches").setData(all(net.stretches.map(s => line(s.geometry, { id: s.id, numbered: s.routes.length > 0 }))));
  map.getSource("junctions").setData(all(net.junctions.map(j => line({ type: "Point", coordinates: [j.lon, j.lat] }, { id: j.id, name: j.name || "", at: j.at, end: j.stretches.length === 1 }))));
  map.fitBounds(boundsOf(net.boundary.coordinates[0]), { padding: 30, animate: false });
}
map.on("click", e => {
  if (!net) return;
  const near = r => [[e.point.x - r, e.point.y - r], [e.point.x + r, e.point.y + r]];
  const hit = map.queryRenderedFeatures(near(6), { layers: ["junctions"] })[0], line = hit || map.queryRenderedFeatures(near(5), { layers: ["stretches"] })[0];
  if (line) choose(hit ? "junction" : "stretch", line.properties.id); else if (chosen) choose(null);
});
map.on("mousemove", e => { map.getCanvas().style.cursor = map.queryRenderedFeatures([[e.point.x - 4, e.point.y - 4], [e.point.x + 4, e.point.y + 4]], { layers: ["junctions", "stretches"] }).length ? "pointer" : ""; });
(async () => {
  try {
    me = await get("auth/me");
    personMenu(me, document.getElementById("person"));
    if (!(me.features || []).includes("networks")) { side.replaceChildren(el("p", { class: "quiet" }, tx("You may not see the trail networks. Ask to be given the feature “networks”."))); return; }
    nets = await get("networks");
    if (!nets.length) { side.replaceChildren(el("p", { class: "quiet" }, tx("There is no trail network yet."))); return; }
    open(new URLSearchParams(location.search).get("n"));
  } catch (err) { side.replaceChildren(el("p", { class: "error" }, err.message)); }
})();
