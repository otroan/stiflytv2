// Your routes, and the open route changed by hand: what a stretch is, the two ways a drag works, a click on a
// stretch, a stretch laid on a GPX track, a route carried on or laid out between points, who maintains a stretch.
"use strict";
// ---- Your routes (ADR-003): make a candidate yours, add parts, join them with crossings. ----
const ROUTE_EVENT = {
  "route.made": p => p.candidate ? tx`Made yours from ${p.candidate}, ${p.legs} legs`
    : tx`Laid out between ${(p.laid_out_between || []).map(s => typeof s === "string" ? s : tx("a junction")).join(tx(" and "))}, ${p.legs} stretches`,
  "route.laid_out_again": p => tx`Laid out again: ${p.to_legs} stretches, ${p.kept} of them as before`,
  "route.end_moved": p => (p.round_trip ? tx("Closed as a round trip") : p.joined ? tx("Its pieces joined by moving an end") : (typeof p.to === "string" ? tx`An end moved to ${p.to}` : tx("An end moved"))) + tx`: ${p.added} stretches added, ${p.dropped} left out` + (p.along_mapped_m ? tx`, ${p.along_mapped_m} m of it new along mapped paths and roads` : "") + (p.straight_m ? tx`, ${p.straight_m} m of it straight where nothing led` : ""),
  "route.sent_via": p => tx`Sent by way of ${typeof p.via === "string" ? p.via : tx("another spot")}: ${p.added} stretches in place of ${p.dropped}` + (p.along_mapped_m ? tx`, ${p.along_mapped_m} m of it new along mapped paths and roads` : ""),
  "route.joined_into": p => tx`Taken into ${p.into}`,
  "undone": p => tx`Taken back: ${p.what}`,
  "redone": p => tx`Brought back: ${p.what}`,
  "route.piece_added": p => tx`Part ${p.candidate} added`,
  "route.crossing_added": p => tx`Joined ${{ water: tx("over water"), glacier: tx("over a glacier"), connector: tx("on foot"), other: tx("by a crossing") }[p.kind]}, ${p.metres} m`,
  "route.leg_removed": () => tx("A stretch taken out"),
  "route.stretch_added": p => tx`Carried on along a stretch of ${p.metres} m`,
  "route.code_changed": p => tx`Code changed from ${p.from} to ${p.to}`,
  "route.renamed": p => p.to ? tx`Named “${p.to}”` : tx("Named after its end places again"),
  "route.retired": () => tx("Route withdrawn"),
  "route.described": p => p.taken_from === "ut.no" ? tx("Description taken from UT.no") : p.to ? (p.from ? tx("Description changed") : tx("Description written")) : tx("Description taken away"),
  "route.on_utno": p => p.to ? tx("Its page on UT.no noted") : tx("Its page on UT.no forgotten"),
  "route.in_the_book": p => tx`What Til fots i Norge (${p.edition}) says of it kept`,
  "route.leads_on": p => p.to ? tx`Leads on to ${p.to.to}, ${p.to.metres} m on` : tx("Leads nowhere on past its ends"),
  "route.discontinued": p => tx`Said to be discontinued since ${p.since}: ${p.why}`,
  "route.unpublished": p => tx`Said not to be published: ${p.why}`,
  "route.published": () => tx("Published after all"),
  "route.taken_up_again": () => tx("Said to be in use again"),
  "route.sketched": p => tx`Said to be a sketch: ${p.why}`,
  "route.promoted": () => tx("Made a route proper"),
  "route.manual": p => tx`Put on the manual list: ${p.why}`,
  "route.manual_off": () => tx("Taken off the manual list"),
  "route.reviewed": () => tx("Said to be done"),
  "route.reopened": () => tx("Not done after all"),
  "route.laid_beside": p => tx`Laid on the mapped paths and roads beside it: ${many(p.stretches, "stretch", "stretches")}, ${p.to_m} m from ${p.from_m} m`,
  "edge.laid_on_track": p => tx`A stretch laid on the GPX track “${p.name}”: ${p.to_m} m from ${p.from_m} m`,
  "route.maintainers_changed": p => tx`Maintained by ${(p.to || []).join("; ") || tx("nobody stated")}` + (p.as ? tx`, as ${p.as}` : ""),
  "route.grading_changed": p => tx`Grading ${p.to || tx("taken away")}`,
  "route.stretch_maintainers": p => p.to ? tx`One stretch maintained by ${p.to.join("; ")}` : tx("One stretch back to what the route says"),
};
// What a stretch is, and whether it is marked and signed. The stretch is shared between routes.
function stretchForm(st, at, done) {
  const pickOf = (options, value) => el("select", {}, ...options.map(([v, text]) => el("option", { value: v, selected: String(value) === v }, text)));
  const yesNo = [["true", tx("Yes")], ["false", tx("No")], ["null", tx("Not known")]];
  const kind = pickOf([["trail", tx("Path")], ["tractor_road", tx("Tractor road")], ["road", tx("Road")], ["off_trail", tx("No path, in terrain")],
                       ["glacier", tx("Glacier")], ["water", tx("Water")], ["connector", tx("Short link")], ["other", tx("Other")]], st.kind);
  const marked = pickOf(yesNo, st.marked === undefined ? null : st.marked), signed = pickOf(yesNo, st.signed === undefined ? null : st.signed);
  kind.addEventListener("change", () => {  // what follows from the kind alone
    if (kind.value === "glacier") { marked.value = "false"; signed.value = "true"; }
    if (kind.value === "water") marked.value = "false";
  });
  const popup = new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(at);
  const problem = el("div", { class: "error" });
  const row = (label, control) => el("label", { style: "display:grid;grid-template-columns:5.5em 1fr;gap:8px;align-items:center;margin:4px 0" }, label, control);
  popup.setDOMContent(el("form", { class: "pop", onsubmit: async e => {
      e.preventDefault();
      try {
        await send("PATCH", `owned/stretches/${st.edge_id}`, { kind: kind.value, marked: JSON.parse(marked.value), signed: JSON.parse(signed.value) }, asSeen(st.edge_id));
        popup.remove(); done();
      } catch (err) { problem.textContent = tx`Not saved: ${err.message}`; }
    } },
    el("h3", {}, st.codes ? tx`Stretch of ${st.codes}` : tx("Stretch")),
    row(tx("It is"), kind), row(tx("Marked"), marked), row(tx("Signed"), signed), problem,
    el("div", { class: "actions" }, el("button", { class: "btn main" }, tx("Save stretch"))))).addTo(map);
}
// ---- Changing the open route by hand: drag a white dot, drag the line, or click a stretch. ----
const YOURS = ["yours-marked", "yours-unmarked", "yours-water", "yours-glacier", "yours-discontinued"];
let openRoute = null;     // the route in the panel, while it can be changed
let fixing = false;       // false: a drag changes which stretches the route uses. true: it changes the line itself
const modeBox = document.getElementById("mode");
function setFixing(on) {
  fixing = Boolean(on) && Boolean(openRoute);
  modeBox.hidden = !fixing;
  if (fixing) modeBox.replaceChildren(tx("You are fixing the line itself. It is shared: a change shows on every route that uses it."),
    el("button", { class: "btn", onclick: () => setFixing(false) }, tx("Back to the route")));
  // In route mode the two ends are the handles; fixing the line, every junction is.
  whenStyled(() => {
    map.setPaintProperty("selected-nodes", "circle-radius", fixing ? 4.5 : ["case", ["get", "end"], 6.5, 2.5]);
    map.setPaintProperty("selected-nodes", "circle-stroke-width", fixing ? 2 : ["case", ["get", "end"], 2.5, 1.2]);
  });
  showCorners();
  if (openRoute) renderOwnedRoute(openRoute);
}
let drag = null;
const inOpenRoute = f => openRoute && f.properties.codes.split(", ").includes(openRoute.code);
const reachMetres = (lat, pixels = 12) => Math.min(50, pixels * 78271.517 * Math.cos(lat * Math.PI / 180) / 2 ** map.getZoom());
const around = (point, r = 6) => [[point.x - r, point.y - r], [point.x + r, point.y + r]];
const closePopups = () => {
  for (const popup of document.querySelectorAll(".maplibregl-popup")) popup.remove();
  if (map.getSource("gpxpreview")) map.getSource("gpxpreview").setData({ type: "FeatureCollection", features: [] });
};
// After a change: fetch what is yours again and show the route as it now is, with a line saying what happened.
// A change to a line can turn an arrow on a sign post that a person has placed (for one who has the signs). The
// signs of the area are asked after each change, and what has turned since the last look is said with the route.
let turnedSeen = null, turnedIn = null;
async function turnedSince() {
  const area = (areaSelect.value || gpxOf).toLowerCase();
  if (!/^[a-z]{3}$/.test(area) || !myFeatures.includes("signs")) return [];
  let now;
  try { now = await get("signs/turned", { area, season: seasonAsked() }); } catch { return []; }
  const key = t => `${t.post}|${t.sign}|${t.now}`;
  const fresh = turnedIn === area && turnedSeen ? now.filter(t => !turnedSeen.has(key(t))) : [];
  turnedSeen = new Set(now.map(key)); turnedIn = area;
  return fresh.map(t => ({ ...t, area }));
}
function sayTurned(fresh) {
  if (!fresh.length || selected.hidden) return;
  const box = el("div", { class: "said", role: "status", "data-turned": String(fresh.length) },
    el("strong", {}, fresh.length === 1 ? tx("An arrow has turned on a sign post that is placed: ") : tx`${fresh.length} arrows have turned on sign posts that are placed: `),
    fresh.map(t => tx`${t.text || tx("a sign")} at ${t.name || tx("a sign site")} (was ${t.was}, is ${t.now})`).join("; "), ". ",
    el("a", { href: `/?area=${fresh[0].area}&view=signs${seasonAsked() === "winter" ? "&season=winter" : ""}&site=${encodeURIComponent(fresh[0].site)}` }, tx("Look at it among the signs")));
  const after = selected.querySelector(".said, .error");
  if (after) after.after(box); else selected.prepend(box);
}
async function reloadOpen(note, problem) {
  const id = openRoute && openRoute.id;
  if (!id) return;
  try { await refreshOwned(); refreshEditing(); renderOwnedRoute(await get(`owned/routes/${id}`), problem, note); showCorners(); }
  catch (err) { renderOwnedRoute(openRoute, err.message); }
  refreshArea();
  turnedSince().then(sayTurned);
}
async function attempt(action) {
  try { await reloadOpen(await action()); }
  catch (err) { await reloadOpen(null, err.message); }
}
function carryOn(along) {
  closePopups();
  attempt(async () => { await send("POST", `owned/routes/${openRoute.id}/stretches`, { version: openRoute.version, ...along }); return tx`${openRoute.code} now carries on along that stretch.`; });
}
// Withdrawing a route: it is no route of yours any more. Its stretches stay for the routes that share them.
async function withdrawRoute(route) {
  if (!confirm(tx`Withdraw ${route.code}? It is then no route of yours. Its stretches stay for other routes. Where other routes of yours run over all of it, Kartverket is asked to take the number ${route.code} off; otherwise it is left as a candidate.`)) return;
  try { await send("DELETE", `owned/routes/${route.id}`); clearRoute(); await refreshOwned(); refreshEditing(); refreshArea(); }
  catch (err) { renderOwnedRoute(route, err.message); }
}
// A click on a stretch: what it is, and what can be done with it.
// How long a line is on the ground, in metres, from its corners (lon, lat).
const metresOf = coords => coords.slice(1).reduce((sum, b, i) => { const a = coords[i], r = Math.PI / 180;
  return sum + 6371008.8 * Math.hypot((b[0] - a[0]) * r * Math.cos((a[1] + b[1]) * r / 2), (b[1] - a[1]) * r); }, 0);
function stretchPopup(f, at) {
  const st = f.properties, mine = inOpenRoute(f), route = openRoute;
  const what = { trail: tx("Path"), tractor_road: tx("Tractor road"), road: tx("Road"), off_trail: tx("No path, in terrain"), glacier: tx("Glacier"), water: tx("Water"), connector: tx("Short link"), other: tx("Other") }[st.kind] || st.kind;
  const whole = ownedLines.features.find(g => g.properties.edge_id === st.edge_id), long = whole ? metresOf(whole.geometry.coordinates) : 0;
  const facts = [what, long ? (long < 1000 ? `${Math.round(long)} m` : km(long / 1000)) : "", st.marked === true ? tx("marked") : st.marked === false ? tx("not marked") : tx("marking not known"), st.signed === true ? tx("signed") : st.signed === false ? tx("not signed") : ""].filter(Boolean).join(", ");
  const divide = () => attempt(async () => {
    await send("POST", `owned/stretches/${st.edge_id}/split`, { lon: at.lng, lat: at.lat }, asSeen(st.edge_id));
    return tx("Divided: there is a junction where you clicked, and each part can now be changed on its own.");
  });
  const act = (label, run, main) => el("button", { class: main ? "btn main" : "btn", onclick: () => { popup.remove(); run(); } }, label);
  const popup = new maplibregl.Popup({ maxWidth: "300px" }).setLngLat(at).setDOMContent(el("div", { class: "pop" },
    el("h3", {}, tx`Stretch of ${st.codes}`), el("div", {}, facts),
    mine && LINES ? el("div", { class: "sub", style: "margin:4px 0" }, fixing ? tx("Drag the line to pull it onto a path or road nearby.") : tx`Drag the line to send ${route.code} another way.`) : "",
    mine && JSON.parse(st.routes || "[]").length > 1 ? el("div", { class: "sub", style: "margin:4px 0" }, tx("Shared with "),
      ...JSON.parse(st.routes).filter(r => r.id !== route.id).flatMap((r, i) => [i ? ", " : "", el("button", { class: "link", onclick: () => { popup.remove(); openOwnedRoute(r.id); } }, r.code)]),
      tx(": a change to the line shows on them too.")) : "",
    el("div", { class: "actions", style: "flex-direction:column;align-items:stretch" }, ...(mine && fixing ? [
      act(tx("Lay all of it on the path between its ends"), () => attempt(async () => {
        const r = await send("POST", `owned/stretches/${st.edge_id}/snap`, { dry_run: false }, asSeen(st.edge_id));
        return tx`Laid on the mapped path or road: ${r.length_m} m, from ${r.was_m} m.`;
      })),
      act(tx("Lay it on the path where one runs beside it"), () => attempt(async () => {
        const r = await send("POST", `owned/stretches/${st.edge_id}/beside`, { dry_run: false }, asSeen(st.edge_id));
        return r.changes ? tx`Laid on the mapped path or road for ${km(r.followed_m / 1000)} of it: ${r.length_m} m, from ${r.was_m} m. The rest lies as it did.`
                           + (r.between_m ? tx` ${km(r.between_m / 1000)} of that lay further off, between parts that ran beside the path, and took the path between them: the line moved ${Math.round(r.moves_m)} m at most.` : "")
                         : tx("No mapped path or road runs beside it for long enough to follow, where it does not lie on one already.");
      })),
      ...(myFeatures.includes("tracks") ? [act(tx("Lay it on a GPX track…"), () => trackChoice(st, at))] : []),
      act(tx("Divide it here"), divide),
      act(tx("Change what it is"), () => stretchForm(st, at, () => reloadOpen(tx("Stretch changed.")))),
      act(tx("Draw it by hand"), () => startDraw(st.edge_id, (points, follow) => attempt(async () => {
        const r = await send("PUT", `owned/stretches/${st.edge_id}/line`, { points, follow }, asSeen(st.edge_id));
        return tx`Drawn: ${r.length_m} m, from ${r.was_m} m.`;
      }))),
    ] : mine ? [
      ...(LINES ? [route.length.legs === 1
        ? act(tx`Withdraw ${route.code}: this is its only stretch`, () => withdrawRoute(route))
        : act(tx`Take it out of ${route.code}`, () => attempt(async () => {
            await send("DELETE", `owned/routes/${route.id}/legs/${st.edge_id}?version=${route.version}`);
            return tx`Taken out of ${route.code}. The stretch stays for other routes.`;
          }))] : []),
      act(tx("Change what it is"), () => stretchForm(st, at, () => reloadOpen(tx("Stretch changed.")))),
      ...(LINES ? [act(tx("Divide it here"), divide)] : []),
      act(tx("Someone else maintains it here"), () => maintainerForm(st, at)),
      ...(LINES ? [act(tx("Fix the line itself"), () => setFixing(true))] : []),
    ] : [])))).addTo(map);
}
// Laying a stretch on a GPX track (the feature `tracks`): the tracks that pass both its ends, each with the line the
// stretch would have; pointing at one draws that line, a click lays the stretch on it.
async function trackChoice(st, at) {
  const box = el("div", { class: "pop" }, el("h3", {}, tx("Lay it on a GPX track")), el("div", { class: "sub" }, tx("Looking for tracks that pass both its ends…")));
  const draft = line => map.getSource("gpxpreview").setData({ type: "FeatureCollection", features: line ? [{ type: "Feature", properties: {}, geometry: line }] : [] });
  const popup = new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(at).setDOMContent(box).addTo(map);
  popup.on("close", () => draft(null));
  let found;
  try { found = await get(`owned/stretches/${st.edge_id}/tracks`); }
  catch (err) { box.replaceChildren(el("h3", {}, tx("Lay it on a GPX track")), el("div", { class: "error" }, err.message)); return; }
  const when = t => t.walked ? new Date(`${t.walked}T12:00:00`).toLocaleDateString(DATES, { day: "numeric", month: "short", year: "numeric" }) : tx("no date");
  box.replaceChildren(el("h3", {}, tx("Lay it on a GPX track")),
    found.length ? el("div", { class: "sub", style: "margin-bottom:6px" }, tx("Point at one to see the line it gives. The ends stay where they are; every route on the stretch follows."))
                 : el("div", { class: "sub" }, tx("No track passes both its ends (within 60 m) without a break. Add tracks among the Tracks on the front page.")),
    el("div", { class: "actions", style: "flex-direction:column;align-items:stretch" }, ...found.map(t => el("button", { class: "btn", style: "text-align:left",
      onmouseenter: () => draft(t.geometry), onfocus: () => draft(t.geometry),
      onclick: () => { popup.remove(); attempt(async () => {
        const r = await send("POST", `owned/stretches/${st.edge_id}/track`, { track: t.track.id }, asSeen(st.edge_id));
        return tx`Laid on the track “${r.track.name}”: ${r.length_m} m, from ${r.was_m} m.`;
      }); } },
      el("strong", {}, t.track.name), el("span", { class: "sub" }, tx` ${when(t.track)}: ${t.length_m} m, from ${t.was_m} m; the ends ${t.ends_m[0]} and ${t.ends_m[1]} m off it`)))));
  if (found.length) draft(found[0].geometry);
}
// ---- From one route to another on the map. ----
// What routes are called, asked for when they are to be chosen between: a code alone is hard to remember.
async function namesOf(ids) {
  const lacking = ids.filter(id => !(id in routeNames));
  if (lacking.length) Object.assign(routeNames, await get("owned/route-names", { ids: lacking.join(",") }));
  return ids.map(id => routeNames[id] || "");
}
// A button for a route, with its code at once and its name when that has come.
function routeButton(r, onclick, lead = "") {
  const name = el("span", { class: "sub" }, routeNames[r.id] ? ` ${routeNames[r.id]}` : "");
  const b = el("button", { class: "btn", style: "text-align:left", "data-route": r.id, onclick }, lead, el("strong", {}, r.code), name);
  namesOf([r.id]).then(([n]) => { if (n) name.textContent = ` ${n}`; }).catch(() => {});
  return b;
}
function chooseRoute(sharing, at) {
  const popup = new maplibregl.Popup({ maxWidth: "340px" }).setLngLat(at).setDOMContent(el("div", { class: "pop" },
    el("h3", {}, tx`${sharing.length} of your routes run here`), el("div", { class: "sub" }, tx("Which one do you want to open?")),
    el("div", { class: "actions", style: "flex-direction:column;align-items:stretch" },
      ...sharing.map(r => routeButton(r, () => { popup.remove(); switchTo(r, at); }))))).addTo(map);
}
// Open another route. With changes that are not saved, it is asked first what is to become of them (`beforeLeaving`).
function switchTo(r) { openOwnedRoute(r.id); }
// Carry the open route on along a line that is not part of it: asked for, then the line is clicked.
function startCarryingOn() {
  const route = openRoute;
  startPick(tx`Click the line ${route.code} is to be carried on along: a stretch of another route, or a line of Turrutebasen.`, (at, point) => {
    const box = around(point, 6);
    const stretch = map.queryRenderedFeatures(box, { layers: YOURS }).find(f => !inOpenRoute(f));
    // Turrutebasen's lines of the route's own season: its foot routes, or its winter routes among the ski trails.
    const theirs = route.season === "winter" ? ["winter-trails"] : ["trails-marked", "trails-unmarked", "trails-water"];
    const segment = !stretch && map.queryRenderedFeatures(box, { layers: theirs.filter(id => map.getLayoutProperty(id, "visibility") !== "none") }).find(f => f.properties.id);
    if (stretch) carryOn({ edge_id: stretch.properties.edge_id });
    else if (segment) carryOn({ segment_id: segment.properties.id });
    else reloadOpen(null, tx`there is no line where you clicked that ${route.code} does not use already: nothing was changed`);
  });
}
// ---- A route laid out between points: click where it starts, then where it goes. ----
// The server finds the shortest way over your stretches and Turrutebasen's; more points steer it.
let routing = null;   // { points, again: the route being laid out again or null, way, code, seq }
function startRouting(again) {
  if (pick) endPick();
  closePopups();
  routing = { points: [], again: again || null, way: null, code: "", seq: 0 };
  map.getCanvas().style.cursor = "crosshair";
  showRouting();
}
function endRouting() {
  routing = null;
  hintBox.hidden = true;
  map.getCanvas().style.cursor = "";
  map.getSource("draft").setData({ type: "FeatureCollection", features: [] });
}
function showRouting(problem) {
  const r = routing, n = r.points.length, way = r.way;
  const code = el("input", { type: "text", placeholder: tx("Code, e.g. jot48b"), "aria-label": tx("Code of the new route"), maxlength: 40, value: r.code,
    style: "width:10.5em;color:#12222c", oninput: e => { r.code = e.target.value; } });
  hintBox.replaceChildren(
    n === 0 ? (r.again ? tx`Click where ${r.again.code} starts.` : tx("Click where the route starts: a hut, a junction or an end."))
      : n === 1 ? tx("Now click where it goes. More clicks steer it: a click on a mapped path or road where no stretch runs takes it along there, and a click where nothing is mapped (a glacier, open ground) takes it straight there.")
      : way ? tx`${km(way.length_m / 1000)} over ${many(way.stretches, "stretch", "stretches")}` + (way.new ? tx`, ${way.new} of them new from Turrutebasen` : "")
          + (way.mapped_m ? tx`, ${km(way.mapped_m / 1000)} of it new along mapped paths and roads where no stretch runs` : "")
          + (way.straight_m ? tx`, ${km(way.straight_m / 1000)} of it straight from point to point where nothing is mapped` : "")
          + (way.divided === 1 ? tx(". A stretch is divided where you clicked beside it") : way.divided ? tx`. ${way.divided} stretches are divided where you clicked beside them` : "") + tx(". Click on to carry it further.")
      : problem ? "" : tx("Finding the way…"),
    problem ? el("div", {}, tx`No way yet: ${problem}`) : "",
    el("div", { style: "margin-top:6px;display:flex;gap:6px;align-items:center;flex-wrap:wrap" },
      way && !r.again ? code : "",
      way ? el("button", { class: "btn", onclick: saveRouting }, r.again ? tx`Lay ${r.again.code} out like this` : tx("Make this route")) : "",
      n ? el("button", { class: "btn", onclick: () => { r.points.pop(); r.way = null; showRouting(); planRouting(); } }, tx("Undo point")) : "",
      el("button", { class: "btn", onclick: endRouting }, tx("Cancel"))));
  hintBox.hidden = false;
  const stops = way ? way.stops.map(s => [s.lon, s.lat]) : r.points;
  map.getSource("draft").setData({ type: "FeatureCollection", features: [
    ...(way ? [{ type: "Feature", properties: {}, geometry: way.geometry }] : []),
    ...stops.map(c => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: c } }))] });
}
async function planRouting() {
  const r = routing, seq = ++r.seq;
  if (r.points.length < 2) return;
  try {
    const way = await send("POST", "owned/routes/plan", { points: r.points, reach_m: r.reach, season });
    if (routing === r && r.seq === seq) { r.way = way; showRouting(); }
  } catch (err) { if (routing === r && r.seq === seq) showRouting(err.message); }
}
async function saveRouting() {
  const r = routing;
  try {
    const route = r.again ? await send("POST", `owned/routes/${r.again.id}/between`, { points: r.points, version: r.again.version, reach_m: r.reach })
      : await send("POST", "owned/routes/between", { points: r.points, code: r.code, reach_m: r.reach, season });
    endRouting();
    await refreshOwned(); refreshEditing();
    renderOwnedRoute(route, null, (r.again ? tx("Laid out again between the points you clicked.") : tx("Made. Below you can name it and say who maintains it."))
      + (r.way && r.way.straight_m ? tx(" Where it goes straight through the terrain it is a stretch with no path: click it to say what it is (a glacier, not marked).") : ""));
    refreshArea();
  } catch (err) { showRouting(err.message); }
}
// Who maintains one stretch of the open route, where that is not who maintains the route.
function maintainerForm(st, at) {
  const route = openRoute, own = (route.exceptions || []).find(x => x.edge_id === st.edge_id);
  const input = el("input", { type: "text", value: (own ? own.maintainers : route.maintained_by || []).join("; "), maxlength: 400, "aria-label": tx("Who maintains this stretch") });
  const popup = new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(at);
  const save = maintainers => { popup.remove(); attempt(async () => {
    await send("PATCH", `owned/routes/${route.id}/legs/${st.edge_id}`, { version: route.version, maintainers });
    return maintainers ? tx`This stretch of ${route.code} is maintained by ${maintainers.join("; ")}.` : tx`This stretch follows what ${route.code} says again.`; }); };
  popup.setDOMContent(el("form", { class: "pop", onsubmit: e => { e.preventDefault(); save(input.value.split(";").map(m => m.trim()).filter(Boolean)); } },
    el("h3", {}, tx`Who maintains this stretch of ${route.code}`),
    el("div", { class: "sub" }, tx`The route as a whole says ${(route.maintained_by || []).join("; ") || tx("nothing")}. Several are separated by a semicolon.`), input,
    el("div", { class: "actions" }, el("button", { class: "btn main" }, tx("Save for this stretch")),
      own ? el("button", { class: "btn", type: "button", onclick: () => save(null) }, tx("As the rest of the route")) : ""))).addTo(map);
}
