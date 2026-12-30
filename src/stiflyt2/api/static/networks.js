// The trail networks near the towns (/nett, the feature `networks`): the marked trails of a wood, put together from
// junction to junction. To look at: /nett?n=Lillomarka. What a stretch or a junction is called here holds for what the
// server answered now, so nothing is linked to by it.
"use strict";
translatePage();
const side = document.getElementById("net"), nothing = { type: "FeatureCollection", features: [] };
const BLUE = "#1565c0", NUMBERED = "#7a1e2c", SIGN = "#f2a900", ODD = "#d3161b", MOST_LISTED = 60;
let me = {}, nets = [], net = null, hung = null, chosen = null, words = "", signsShown = localStorage.getItem("stiflyt2.hung") !== "off";
const map = new maplibregl.Map({
  container: "map", hash: true, center: [10.85, 60], zoom: 10, maxZoom: 18,
  style: { version: 8, glyphs: `${location.origin}/static/vendor/glyphs-1/{fontstack}/{range}.pbf`,
    sources: { ...baseSources(), boundary: { type: "geojson", data: nothing }, stretches: { type: "geojson", data: nothing }, junctions: { type: "geojson", data: nothing }, hung: { type: "geojson", data: nothing } },
    layers: [...baseLayers(),
      { id: "boundary", type: "line", source: "boundary", paint: { "line-color": "#16242e", "line-width": 1.6, "line-dasharray": [4, 3], "line-opacity": 0.6 } },
      { id: "chosen", type: "line", source: "stretches", filter: ["==", ["get", "id"], 0], layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#f5c400", "line-width": 11 } },
      { id: "stretches", type: "line", source: "stretches", layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["case", ["get", "numbered"], NUMBERED, BLUE], "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1.6, 15, 4] } },
      { id: "junctions", type: "circle", source: "junctions", minzoom: 11,
        paint: { "circle-color": "#fff", "circle-stroke-color": ["case", ["get", "end"], "#7a8691", "#16242e"], "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 11, 1, 15, 2],
                 "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, ["case", ["get", "end"], 1.5, 2.2], 15, ["case", ["get", "end"], 4, 6]] } },
      // The places signs hang at, over the junctions: with a red edge where something about them is odd.
      { id: "hung-chosen", type: "circle", source: "hung", filter: ["==", ["get", "id"], 0], paint: { "circle-color": "#f5c400", "circle-radius": 13 } },
      { id: "hung", type: "circle", source: "hung", layout: { visibility: signsShown ? "visible" : "none" },
        paint: { "circle-color": SIGN, "circle-stroke-color": ["case", [">", ["get", "odd"], 0], ODD, "#fff"], "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 11, 1.2, 15, 2.6],
                 "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 3, 15, 6] } },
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
  const ids = !chosen || what === "site" ? [] : what === "stretch" ? [id] : junction(id).stretches;
  map.setFilter("hung-chosen", ["==", ["get", "id"], what === "site" ? id : 0]);
  map.setFilter("chosen", ["in", ["get", "id"], ["literal", ids]]);
  if (chosen && move) {
    if (what === "site") map.easeTo({ center: [site(id).lon, site(id).lat], zoom: Math.max(map.getZoom(), 14), animate: !calm });
    else if (what === "junction") map.easeTo({ center: [junction(id).lon, junction(id).lat], zoom: Math.max(map.getZoom(), 14), animate: !calm });
    else map.fitBounds(boundsOf(stretch(id).geometry.coordinates), { padding: 90, maxZoom: 15.5, animate: !calm });
  }
  draw();
  side.querySelector(".chosen")?.scrollIntoView({ block: "nearest" });
}
const boundsOf = line => line.reduce((b, c) => b.extend(c), new maplibregl.LngLatBounds(line[0], line[0]));

// ---- The signs that hang there, as DNT Oslo's sign database has them. ----
const site = id => hung.sites.find(s => s.id === id);
const ARROWS = { "Høyre": "→", "Venstre": "←", "Dobbel høyre": "→", "Dobbel venstre": "←", "Høyre og venstre": "↔" };
const day = d => new Date(`${d}T12:00:00`).toLocaleDateString(DATES, { day: "numeric", month: "short", year: "numeric" });
function board(s) {
  const arrow = ARROWS[s.arrow] || "", left = arrow === "←";
  return el("div", { class: "board" + (left ? " left" : "") + (s.status && s.status !== "Ok" ? " worn" : "") },
    el("div", { class: "face" }, el("span", { class: "arrow", title: s.arrow || "" }, arrow),
      el("div", { class: "lines" }, ...(s.lines.length ? s.lines.map(l => el("div", {}, el("span", {}, l.text), el("span", {}, l.km ? l.km.toLocaleString(NUMBERS) : "",
        l.measured && l.measured !== l.km ? el("small", { title: tx("Measured") }, ` (${l.measured.toLocaleString(NUMBERS)})`) : ""))) : [el("div", {}, tx("no text"))]))),
    el("div", { class: "quiet" }, [tx`No. ${s.number}`, s.status && s.status !== "Ok" ? s.status : "", /^Dobbel/.test(s.arrow || "") ? tx("two-sided") : s.arrow === "Toppskilt" ? tx("at the top") : "",
      s.checked ? tx`checked ${day(s.checked)}` : s.put_up ? tx`put up ${day(s.put_up)}` : tx("never checked")].filter(Boolean).join(" · ")));
}
const checksOf = id => hung.checks.filter(c => c.kind !== "status" && (c.kind === "spelt" ? c.sites.includes(id) : c.sites[0] === id));     // its state is on the board
function siteBox(s, close) {
  const odd = checksOf(s.id);
  return el("div", { class: "chosen" }, close, el("h2", {}, s.name || tx("A place with no name")),
    el("div", { class: "quiet" }, [many(s.signs.length, "sign", "signs"), s.area].filter(Boolean).join(" · ")),
    ...s.signs.map(board),
    odd.length ? el("ul", { class: "odd" }, ...odd.map(c => el("li", {}, c.kind === "spelt" ? tx`Written in more than one way: ${c.text}` : c.text))) : "",
    s.junction ? el("ul", {}, row(tx`The junction: ${called(junction(s.junction))}`, "", () => choose("junction", s.junction, true))) : "");
}
const CHECKS = [["distance", tx("Distances that do not agree with the trails"), tx("Held against the other signs with the same place, and the shortest way by the trails. A sign may mean a longer way, or be put wrong on the map.")],
  ["lost", tx("Places the next sign does not have"), tx("One sign sends you there, and the next on the way does not say it.")],
  ["off", tx("Signs far from every trail"), tx("Inside the boundary, and more than 50 m from any trail of the network: put wrong on the map, or a trail Turrutebasen has not.")],
  ["status", tx("To be renewed, ordered or taken down"), tx("As the sign database says.")],
  ["spelt", tx("Written in more than one way"), tx("Words so alike that they may be one place, with how many places have each.")]];
function hungBox() {
  if (!hung) return el("p", { class: "quiet" }, tx("The signs are being fetched…"));
  if (hung.problem) return el("p", { class: "error" }, hung.problem);
  if (!hung.sites.length) return "";
  const f = hung.facts;
  return el("div", {}, el("h2", {}, tx("The signs that hang there")),
    el("label", { class: "check" }, el("input", { type: "checkbox", checked: signsShown ? "" : false, onchange: e => { signsShown = e.target.checked; localStorage.setItem("stiflyt2.hung", signsShown ? "on" : "off"); map.setLayoutProperty("hung", "visibility", signsShown ? "visible" : "none"); } }), tx("Show them on the map")),
    el("p", { class: "quiet" }, tx`${many(f.signs, "sign", "signs")} at ${many(f.sites, "place", "places")}, from DNT Oslo's sign database as it was read on ${day(hung.read)}. ${f.junctions_signed} of the ${net.facts.junctions} junctions have one.`),
    ...CHECKS.map(([kind, title, says]) => { const found = hung.checks.filter(c => c.kind === kind);
      return !found.length ? "" : el("details", {}, el("summary", {}, `${title} (${found.length})`), el("div", { class: "quiet" }, says),
        el("ul", {}, ...found.map(c => row(c.text, "", () => choose("site", c.sites[0], true))))); }));
}
async function loadHung(of) {
  hung = null;
  let got;
  try { got = await get(`networks/${of.id}/signs`); } catch (err) { got = { problem: err.message, sites: [], checks: [] }; }
  if (net !== of) return;
  hung = got;
  await drawn;
  map.getSource("hung").setData({ type: "FeatureCollection", features: hung.sites.map(s => ({ type: "Feature", geometry: { type: "Point", coordinates: [s.lon, s.lat] }, properties: { id: s.id, odd: s.odd } })) });
  draw();
}

function chosenBox() {
  if (!chosen) return "";
  const close = el("button", { class: "close", type: "button", onclick: () => choose(null) }, tx("Close"));
  if (chosen.what === "site") return siteBox(site(chosen.id), close);
  if (chosen.what === "junction") {
    const j = junction(chosen.id), others = j.stretches.map(stretch), here = hung ? hung.sites.filter(s => s.junction === j.id) : [];
    return el("div", { class: "chosen" }, close, el("h2", {}, called(j)),
      el("div", { class: "quiet" }, others.length === 1 ? tx("A trail starts or ends here.") : tx`${many(others.length, "stretch", "stretches")} from here:`),
      el("ul", {}, ...others.map(s => { const there = s.ends[0] === j.id ? s.ends[1] : s.ends[0];
        return row(there === j.id ? tx("round and back here") : called(junction(there)), far(s.length_m), () => choose("junction", there, true)); })),
      ...here.flatMap(s => [el("h3", {}, tx`Signs: ${s.name || ""}`), ...s.signs.map(board)]));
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
      el("span", {}, el("i", { class: "dot" }), tx("junction")), el("span", {}, el("i", { class: "dot end" }), tx("end")),
      hung && hung.sites.length ? el("span", {}, el("i", { class: "dot", style: `background:${SIGN};border-color:#fff;box-shadow:0 0 0 1px #0004` }), tx("sign")) : "",
      hung && hung.sites.length ? el("span", {}, el("i", { class: "dot", style: `background:${SIGN};border-color:${ODD}` }), tx("sign, something odd")) : ""),
    loose.length ? el("details", {}, el("summary", {}, tx`Not joined to the rest (${loose.length})`),
      el("div", { class: "quiet" }, tx("Trails that hang together with nothing else in the network: a gap in Turrutebasen, or a trail by itself.")),
      el("ul", {}, ...loose.map(s => row(whole(s), far(s.length_m), () => choose("stretch", s.id, true))))) : "",
    hungBox(),
    el("h2", {}, tx("Stretches, from junction to junction")), search, listBox,
    el("p", { class: "quiet" }, tx("Every trail DNT looks after inside the dashed line, as Turrutebasen has it. The names are those nearest on the map: they are not checked.")));
  drawList();
}
async function open(name) {
  const which = nets.find(n => n.name === name) || nets[0];
  side.replaceChildren(el("p", { class: "quiet" }, tx("Loading…")));
  try { net = await get(`networks/${which.id}`); } catch (err) { side.replaceChildren(el("p", { class: "error" }, err.message)); return; }
  chosen = null; words = search.value = "";
  loadHung(net);
  history.replaceState(null, "", `/nett?n=${encodeURIComponent(net.name)}${location.hash}`);
  document.title = `Stiflyt v2: ${net.name}`;
  draw();
  await drawn;
  const line = (geometry, properties) => ({ type: "Feature", geometry, properties }), all = features => ({ type: "FeatureCollection", features });
  map.setFilter("chosen", ["==", ["get", "id"], 0]);
  map.setFilter("hung-chosen", ["==", ["get", "id"], 0]);
  map.getSource("boundary").setData(line(net.boundary, {}));
  map.getSource("stretches").setData(all(net.stretches.map(s => line(s.geometry, { id: s.id, numbered: s.routes.length > 0 }))));
  map.getSource("junctions").setData(all(net.junctions.map(j => line({ type: "Point", coordinates: [j.lon, j.lat] }, { id: j.id, name: j.name || "", at: j.at, end: j.stretches.length === 1 }))));
  map.fitBounds(boundsOf(net.boundary.coordinates[0]), { padding: 30, animate: false });
}
map.on("click", e => {
  if (!net) return;
  const near = r => [[e.point.x - r, e.point.y - r], [e.point.x + r, e.point.y + r]];
  const post = map.queryRenderedFeatures(near(4), { layers: ["hung"] })[0];
  if (post) { choose("site", post.properties.id); return; }
  const hit = map.queryRenderedFeatures(near(6), { layers: ["junctions"] })[0], line = hit || map.queryRenderedFeatures(near(5), { layers: ["stretches"] })[0];
  if (line) choose(hit ? "junction" : "stretch", line.properties.id); else if (chosen) choose(null);
});
map.on("mousemove", e => { map.getCanvas().style.cursor = map.queryRenderedFeatures([[e.point.x - 4, e.point.y - 4], [e.point.x + 4, e.point.y + 4]], { layers: ["hung", "junctions", "stretches"] }).length ? "pointer" : ""; });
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
