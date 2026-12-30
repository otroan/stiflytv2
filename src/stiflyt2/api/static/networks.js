// The trail networks near the towns (/nett, the feature `networks`): the marked trails of a wood, put together from
// junction to junction. To look at: /nett?n=Lillomarka. What a stretch or a junction is called here holds for what the
// server answered now, so nothing is linked to by it.
"use strict";
translatePage();
const side = document.getElementById("net"), nothing = { type: "FeatureCollection", features: [] };
const BLUE = "#1565c0", NUMBERED = "#7a1e2c", SIGN = "#f2a900", ODD = "#d3161b", PLACE = "#0b5d2a", OWN = "#00838f", MOST_LISTED = 60;
let me = {}, nets = [], net = null, hung = null, chosen = null, draft = null, placing = false, words = "", signsShown = localStorage.getItem("stiflyt2.hung") !== "off";
const map = new maplibregl.Map({
  container: "map", hash: true, center: [10.85, 60], zoom: 10, maxZoom: 18,
  style: { version: 8, glyphs: `${location.origin}/static/vendor/glyphs-1/{fontstack}/{range}.pbf`,
    sources: { ...baseSources(), boundary: { type: "geojson", data: nothing }, stretches: { type: "geojson", data: nothing }, junctions: { type: "geojson", data: nothing }, places: { type: "geojson", data: nothing }, hung: { type: "geojson", data: nothing }, post: { type: "geojson", data: nothing } },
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
        paint: { "circle-color": ["case", ["get", "own"], OWN, SIGN], "circle-stroke-color": ["case", [">", ["get", "odd"], 0], ODD, "#fff"], "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 11, 1.2, 15, 2.6],
                 "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 3, 15, 6] } },
      { id: "post", type: "circle", source: "post", minzoom: 14, paint: { "circle-color": "#16242e", "circle-radius": 4, "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } },
      // The places signs point to: those on the list, and the one being placed.
      { id: "place-spots", type: "circle", source: "places", paint: { "circle-color": ["case", ["get", "draft"], ODD, PLACE], "circle-radius": ["case", ["get", "main"], 5, 3.5], "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } },
      { id: "places", type: "symbol", source: "places", layout: { "text-field": ["get", "name"], "text-font": ["Open Sans Semibold"], "text-size": ["case", ["get", "main"], 15, 12], "text-anchor": "left", "text-offset": [0.6, 0],
          "symbol-sort-key": ["case", ["get", "main"], 0, 1] },
        paint: { "text-color": ["case", ["get", "draft"], ODD, PLACE], "text-halo-color": "#fff", "text-halo-width": 2 } },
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
  chosen = what ? { what, id } : null; draft = null; signDraft = null; placing = false; spotFor = null; drawPlaces(); drawPost();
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
        l.measured && l.measured !== l.km ? el("small", { title: tx("Measured") }, ` (${l.measured.toLocaleString(NUMBERS)})`) : ""))) : [el("div", {}, tx("no text in the export"))]))),
    el("div", { class: "quiet" }, [tx`No. ${s.number}`, s.status && s.status !== "Ok" ? s.status : "", /^Dobbel/.test(s.arrow || "") ? tx("two-sided") : s.arrow === "Toppskilt" ? tx("at the top") : "",
      s.checked ? tx`checked ${day(s.checked)}` : s.put_up ? tx`put up ${day(s.put_up)}` : tx("never checked")].filter(Boolean).join(" · ")));
}
const checksOf = id => hung.checks.filter(c => c.kind !== "status" && (c.kind === "spelt" ? c.sites.includes(id) : c.sites[0] === id));     // its state is on the board
function siteBox(s, close) {
  if (s.own) return ownBox(s, close);
  const odd = checksOf(s.id);
  return el("div", { class: "chosen" }, close, el("h2", {}, s.name || tx("A place with no name")),
    el("div", { class: "quiet" }, [many(s.signs.length, "sign", "signs"), s.area].filter(Boolean).join(" · ")),
    ...s.signs.map(board),
    mayChange() ? el("div", {}, el("div", { class: "place-error error", role: "alert" }), btn(tx("Take them over, to change them here"), () => { let made = null; said(async () => { made = await send("POST", netUrl("sites/take-over"), { numbers: s.signs.map(g => g.number) }); }, () => made.id); })) : "",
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
// ---- The places signs point to: what a person has said, and what the signs suggest. ----
const mayChange = () => (me.features || []).includes("network-signs");
function drawPlaces() {
  if (!hung || !map.getSource("places")) return;
  const shown = (hung.places || []).filter(p => p.lon !== null && !p.no_place && !(draft && draft.id === p.id)).map(p => ({ ...p, draft: false }));
  if (draft && draft.lon !== null && !draft.no_place) shown.push({ ...draft, draft: true });
  map.getSource("places").setData({ type: "FeatureCollection", features: shown.map(p => ({ type: "Feature", geometry: { type: "Point", coordinates: [p.lon, p.lat] }, properties: { name: p.name, main: p.main, draft: p.draft } })) });
}
// Where the post of the open place stands: a square beside the spot on the trail.
function drawPost() {
  if (!map.getSource("post")) return;
  const s = chosen && chosen.what === "site" && hung ? site(chosen.id) : null;
  map.getSource("post").setData(s && s.own ? { type: "Feature", geometry: { type: "Point", coordinates: [s.post.lon, s.post.lat] }, properties: {} } : nothing);
}
function edit(p) {
  chosen = null; signDraft = null; placing = false; spotFor = null; drawPost();
  map.setFilter("chosen", ["==", ["get", "id"], 0]); map.setFilter("hung-chosen", ["==", ["get", "id"], 0]);
  draft = { id: p.id || null, name: p.name, main: Boolean(p.main), no_place: false, lon: p.lon, lat: p.lat, words: p.words.map(w => w.text), of: p.of, agree: p.agree, by: p.by };
  if (p.lon !== null) map.easeTo({ center: [p.lon, p.lat], zoom: Math.max(map.getZoom(), 13), animate: !calm });
  drawPlaces(); draw(); side.scrollTop = 0;
}
async function said(doing, own) {       // `own`: the place for signs that is to be open after
  const at = side.scrollTop;
  try { await doing(); } catch (err) { const e = side.querySelector(".place-error"); if (e) e.textContent = err.message; else alert(err.message); return; }
  draft = null; signDraft = null; placing = false; spotFor = null;
  const open = typeof own === "function" ? own() : own;
  await loadHung(net, true, open);
  side.scrollTop = at;
}
const keepDraft = more => said(() => send("PUT", `networks/${net.id}/sign-places`, { id: draft.id, name: draft.name, words: draft.words, main: draft.main, no_place: false, lon: draft.lon, lat: draft.lat, ...more }));
function placeBox() {
  const counts = new Map([...hung.places, ...hung.suggested].flatMap(p => p.words.map(w => [w.text, w.places])));
  const others = [...counts.keys()].filter(w => !draft.words.includes(w)).sort((a, b) => a.localeCompare(b, "nb"));
  return el("form", { class: "chosen place", onsubmit: e => { e.preventDefault(); keepDraft(); } },
    el("button", { class: "close", type: "button", onclick: () => { draft = null; placing = false; drawPlaces(); draw(); } }, tx("Cancel")),
    el("label", {}, tx("The name, as it is to stand on the signs"), el("input", { value: draft.name, maxlength: 80, required: "", oninput: e => { draft.name = e.target.value; drawPlaces(); } })),
    el("div", {}, el("strong", {}, tx("Signs have it as")), el("ul", { class: "words" }, ...draft.words.map(w => el("li", {}, `${w} (${counts.get(w) ?? 0})`,
      el("button", { type: "button", class: "off", title: tx("Not this place"), "aria-label": tx`Not this place: ${w}`, onclick: () => { draft.words = draft.words.filter(x => x !== w); draw(); } }, "×"))))),
    el("select", { "aria-label": tx("Add a word that is the same place"), onchange: e => { if (e.target.value) { draft.words.push(e.target.value); draw(); } } },
      el("option", { value: "" }, tx("Add a word that is the same place…")), ...others.map(w => el("option", { value: w }, `${w} (${counts.get(w)})`))),
    el("div", { class: "quiet" }, draft.lon === null ? tx("Not placed on the map yet.") : draft.by === "map" ? tx("Placed where the map has the name.") : draft.by === "signs" ? tx("Placed where the distances on the signs agree.") : tx("Placed on the map."),
      draft.of ? ` ${tx`${draft.agree} of ${draft.of} distances on the signs agree with that.`}` : ""),
    el("button", { type: "button", class: "btn" + (placing ? " on" : ""), onclick: () => { placing = !placing; draw(); } }, placing ? tx("Now click in the map…") : draft.lon === null ? tx("Place it on the map") : tx("Place it elsewhere")),
    el("label", { class: "check" }, el("input", { type: "checkbox", checked: draft.main ? "" : false, onchange: e => { draft.main = e.target.checked; drawPlaces(); } }), tx("A main place: signed from further off")),
    el("div", { class: "place-error error", role: "alert" }),
    el("div", { class: "buttons" }, el("button", { type: "submit", class: "btn main" }, tx("Save")),
      draft.id ? el("button", { type: "button", class: "btn", onclick: () => said(() => send("DELETE", `networks/${net.id}/sign-places/${draft.id}`)) }, tx("Take it off the list"))
        : el("button", { type: "button", class: "btn", title: tx("Words like Rundtur: they are left out of the checks"), onclick: () => keepDraft({ no_place: true, main: false, lon: null, lat: null }) }, tx("Not a place"))));
}
const placeRow = p => row(el("span", {}, p.main ? "★ " : "", p.name, p.words.length > 1 ? el("span", { class: "quiet" }, ` ${tx`written in ${p.words.length} ways`}`) : "", p.lon === null && !p.no_place ? el("span", { class: "quiet" }, ` · ${tx("not placed")}`) : "",
    p.of && p.lon !== null ? el("span", { class: "quiet" }, ` · ${tx`${p.agree} of ${p.of} distances agree`}`) : ""),
  many(p.signs, "place", "places"), () => { if (mayChange()) edit(p); else if (p.lon !== null) map.easeTo({ center: [p.lon, p.lat], zoom: 14, animate: !calm }); });
let suggestedOpen = true;
function placesBox() {
  if (!hung || hung.problem || !(hung.places.length + hung.suggested.length)) return "";
  const on = hung.places.filter(p => !p.no_place).sort((a, b) => b.main - a.main || b.signs - a.signs || a.name.localeCompare(b.name, "nb")), none = hung.places.filter(p => p.no_place), sure = hung.suggested.filter(s => s.sure);
  return el("div", {}, el("h2", {}, tx("The places signs point to")),
    el("p", { class: "quiet" }, tx("One name and one position for each. The signs are held against them, and new signs are to be made from them.")),
    on.length ? el("ul", { id: "places-kept" }, ...on.map(placeRow)) : el("p", {}, tx("None is on the list yet.")),
    hung.suggested.length ? el("details", { id: "places-suggested", open: suggestedOpen ? "" : false, ontoggle: e => { suggestedOpen = e.target.open; } }, el("summary", {}, tx`Suggested from the signs (${hung.suggested.length})`),
      mayChange() && sure.length ? el("div", {}, el("button", { type: "button", class: "btn", onclick: e => { e.target.disabled = true; said(() => send("POST", `networks/${net.id}/sign-places/suggested`)); } }, tx`Keep the ${sure.length} where the map and the signs agree`)) : "",
      el("ul", {}, ...hung.suggested.map(placeRow))) : "",
    none.length ? el("details", {}, el("summary", {}, tx`Not places (${none.length})`), el("ul", {}, ...none.map(p => row(p.words.map(w => w.text).join(", ") || p.name, mayChange() ? tx("Put back") : "", () => { if (mayChange()) said(() => send("DELETE", `networks/${net.id}/sign-places/${p.id}`)); })))) : "");
}
async function loadHung(of, again = false, own = null) {
  if (!again) hung = null;
  let got;
  try { got = await get(`networks/${of.id}/signs`); } catch (err) { got = { problem: err.message, sites: [], checks: [], places: [], suggested: [] }; }
  if (net !== of) return;
  hung = got;
  await drawn;
  map.getSource("hung").setData({ type: "FeatureCollection", features: hung.sites.map(s => ({ type: "Feature", geometry: { type: "Point", coordinates: [s.lon, s.lat] }, properties: { id: s.id, odd: s.odd, own: Boolean(s.own) } })) });
  const open = own && hung.sites.find(s => s.own === own);       // the numbers on the map are of one answer only
  if (open) chosen = { what: "site", id: open.id }; else if (chosen && chosen.what === "site" && again) chosen = null;
  map.setFilter("hung-chosen", ["==", ["get", "id"], open ? open.id : 0]);
  drawPlaces(); drawPost(); askUndo();
  draw();
}

function chosenBox() {
  if (draft) return placeBox();
  if (!chosen) return "";
  const close = el("button", { class: "close", type: "button", onclick: () => choose(null) }, tx("Close"));
  if (chosen.what === "site") return siteBox(site(chosen.id), close);
  if (chosen.what === "junction") {
    const j = junction(chosen.id), others = j.stretches.map(stretch), here = hung ? hung.sites.filter(s => s.junction === j.id) : [];
    return el("div", { class: "chosen" }, close, el("h2", {}, called(j)),
      el("div", { class: "quiet" }, others.length === 1 ? tx("A trail starts or ends here.") : tx`${many(others.length, "stretch", "stretches")} from here:`),
      el("ul", {}, ...others.map(s => { const there = s.ends[0] === j.id ? s.ends[1] : s.ends[0];
        return row(there === j.id ? tx("round and back here") : called(junction(there)), far(s.length_m), () => choose("junction", there, true)); })),
      ...here.flatMap(s => [row(tx`Signs: ${s.name || ""}`, many(s.signs.length, "sign", "signs"), () => choose("site", s.id, true)), ...s.signs.map(s.own ? ownBoard : board)]));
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
      hung && hung.sites.length ? el("span", {}, el("i", { class: "dot", style: `background:${SIGN};border-color:${ODD}` }), tx("sign, something odd")) : "",
      hung && hung.facts && hung.facts.own ? el("span", {}, el("i", { class: "dot", style: `background:${OWN};border-color:#fff;box-shadow:0 0 0 1px #0004` }), tx("sign of our own")) : ""),
    loose.length ? el("details", {}, el("summary", {}, tx`Not joined to the rest (${loose.length})`),
      el("div", { class: "quiet" }, tx("Trails that hang together with nothing else in the network: a gap in Turrutebasen, or a trail by itself.")),
      el("ul", {}, ...loose.map(s => row(whole(s), far(s.length_m), () => choose("stretch", s.id, true))))) : "",
    orderBox(), placesBox(), hungBox(),
    el("h2", {}, tx("Stretches, from junction to junction")), search, listBox,
    el("p", { class: "quiet" }, tx("Every trail DNT looks after inside the dashed line, as Turrutebasen has it. The names are those nearest on the map: they are not checked.")));
  drawList();
}
async function open(name) {
  const which = nets.find(n => n.name === name) || nets[0];
  side.replaceChildren(el("p", { class: "quiet" }, tx("Loading…")));
  try { net = await get(`networks/${which.id}`); } catch (err) { side.replaceChildren(el("p", { class: "error" }, err.message)); return; }
  chosen = null; draft = null; signDraft = null; placing = false; spotFor = null; words = search.value = "";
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
  if (spotFor) { spotClicked(e.lngLat); return; }
  if (signDraft) return;
  if (placing) { draft.lon = Math.round(e.lngLat.lng * 1e6) / 1e6; draft.lat = Math.round(e.lngLat.lat * 1e6) / 1e6; draft.by = draft.of = null; placing = false; drawPlaces(); draw(); return; }
  if (draft) return;      // what is being written is not lost by a click beside it
  const near = r => [[e.point.x - r, e.point.y - r], [e.point.x + r, e.point.y + r]];
  const post = map.queryRenderedFeatures(near(4), { layers: ["hung"] })[0];
  if (post) { choose("site", post.properties.id); return; }
  const hit = map.queryRenderedFeatures(near(6), { layers: ["junctions"] })[0], line = hit || map.queryRenderedFeatures(near(5), { layers: ["stretches"] })[0];
  if (line) choose(hit ? "junction" : "stretch", line.properties.id); else if (chosen) choose(null);
});
map.on("mousemove", e => { map.getCanvas().style.cursor = placing || spotFor ? "crosshair" : map.queryRenderedFeatures([[e.point.x - 4, e.point.y - 4], [e.point.x + 4, e.point.y + 4]], { layers: ["hung", "junctions", "stretches"] }).length ? "pointer" : ""; });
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
