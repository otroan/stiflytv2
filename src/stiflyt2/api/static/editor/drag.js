// Dragging a junction, an end or a line of the open route: what it would give while held, and letting go.
"use strict";
// Dragging. A white dot is a junction or an end; the line is a stretch. What is dragged is
// shown moving: the stretches themselves follow the pointer, and the rest of the route fades.
const hold = features => map.getSource("held").setData({ type: "FeatureCollection", features });
const point = (c, state) => ({ type: "Feature", properties: { state }, geometry: { type: "Point", coordinates: c } });
function showWould(geometry) {      // the lines a change would give, or null to take them away again
  if (!geometry && !would) return;
  would = Boolean(geometry);
  whenStyled(() => { hold(geometry ? geometry.geometries.map(g => ({ type: "Feature", properties: {}, geometry: g })) : []); fade(would); });
}
// What each line's opacity was before it faded (each has its own: `routeLayer`), to go back to.
const unfaded = {};
const fade = on => { for (const id of [...YOURS, "selected-halo", "yours-edge"]) {
  if (!(id in unfaded)) unfaded[id] = map.getPaintProperty(id, "line-opacity") ?? 1;
  map.setPaintProperty(id, "line-opacity", on ? 0.3 : unfaded[id]); } };
map.on("mousedown", e => {
  if (!openRoute || !LINES || pick || draft || routing || settling || e.originalEvent.button !== 0) return;
  // Of the dots under the pointer: in route mode an end, which is the only handle there; else the nearest.
  const dots = map.queryRenderedFeatures(around(e.point, 9), { layers: ["selected-nodes"] });
  const off = f => { const p = map.project(f.geometry.coordinates); return Math.hypot(p.x - e.point.x, p.y - e.point.y); };
  const node = (!fixing && dots.find(f => f.properties.end)) || dots.sort((a, b) => off(a) - off(b))[0];
  const line = !node && map.queryRenderedFeatures(around(e.point, fixing ? 9 : 6), { layers: YOURS }).find(inOpenRoute);
  if (!node && !line) return;
  if (!fixing && node && !node.properties.end) return;    // in route mode only the two ends are handles
  e.preventDefault();   // the map stays put while something of the route is dragged
  drag = { from: e.point, grab: e.lngLat, moved: false };
  hintBox.style.pointerEvents = "none";     // what is dragged can be let go under the hint, too
  if (!fixing) {
    // Route mode: an end is moved, or the route is sent another way. No line is changed.
    if (node) { drag.end = node.properties.id; drag.at = node.geometry.coordinates; map.setLayoutProperty("glue", "visibility", "visible"); }
    else if (FREE.includes(line.properties.kind)) {
      // Drawn by hand where there is no path: there is no other way to send it, so its own line is pulled.
      drag.edge = line.properties.edge_id; drag.free = true;
      drag.coords = ownedLines.features.find(f => f.properties.edge_id === drag.edge).geometry.coordinates;
    }
    else { drag.via = line.properties.edge_id; drag.coords = ownedLines.features.find(f => f.properties.edge_id === drag.via).geometry.coordinates; }
  } else if (node) {
    drag.node = node.properties.id;
    // The stretches that meet at the dot, each with the end that moves.
    const at = node.geometry.coordinates, same = (p, q) => Math.abs(p[0] - q[0]) < 2e-6 && Math.abs(p[1] - q[1]) < 1e-6;
    drag.lines = ownedLines.features.flatMap(f => { const c = f.geometry.coordinates;
      return same(c[0], at) || same(c[c.length - 1], at) ? [{ coords: c, first: same(c[0], at), last: same(c[c.length - 1], at) }] : []; });
  } else {
    drag.edge = line.properties.edge_id;
    drag.free = FREE.includes(line.properties.kind);
    drag.coords = ownedLines.features.find(f => f.properties.edge_id === drag.edge).geometry.coordinates;
  }
});
// The stretch as it would lie with the grabbed spot pulled to the pointer: only the line near the grab bends.
const FREE = ["glacier", "water", "off_trail"];     // drawn by hand where there is no path: a line of straights
const CORNER_PX = 12;
function stretched(coords, grab, to) {
  // Like a rubber band: grabbed at a corner, the corner moves (and goes away when let go on its neighbour);
  // grabbed between two corners, a new one is made there.
  const px = coords.map(c => map.project(c)), g = map.project(grab), t = map.project(to), d = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  let corner = 0;
  for (let i = 1; i < px.length; i++) if (d(px[i], g) < d(px[corner], g)) corner = i;
  if (corner > 0 && corner < px.length - 1 && d(px[corner], g) <= CORNER_PX) {
    if (Math.min(d(t, px[corner - 1]), d(t, px[corner + 1])) <= CORNER_PX) return [...coords.slice(0, corner), ...coords.slice(corner + 1)];
    return [...coords.slice(0, corner), to, ...coords.slice(corner + 1)];
  }
  let part = 0, best = Infinity;
  for (let i = 0; i < px.length - 1; i++) {
    const a = px[i], b = px[i + 1], long = (b.x - a.x) ** 2 + (b.y - a.y) ** 2;
    const u = long ? Math.max(0, Math.min(1, ((g.x - a.x) * (b.x - a.x) + (g.y - a.y) * (b.y - a.y)) / long)) : 0;
    const off = Math.hypot(g.x - (a.x + u * (b.x - a.x)), g.y - (a.y + u * (b.y - a.y)));
    if (off < best) { best = off; part = i; }
  }
  return [...coords.slice(0, part + 1), to, ...coords.slice(part + 1)];
}
const metresFor = (lat, pixels) => pixels * 78271.517 * Math.cos(lat * Math.PI / 180) / 2 ** map.getZoom();
function showCorners() {
  const lines = openRoute ? ownedLines.features.filter(f => FREE.includes(f.properties.kind) && inOpenRoute(f)) : [];
  whenStyled(() => map.getSource("corners").setData({ type: "FeatureCollection",
    features: lines.flatMap(f => f.geometry.coordinates.slice(1, -1).map(c => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: c } }))) }));
}
function pulled(coords, grab, to) {
  const px = coords.map(c => map.project(c)), g = map.project(grab), t = map.project(to);
  let nearest = 0, along = [0];
  for (let i = 1; i < px.length; i++) along.push(along[i - 1] + Math.hypot(px[i].x - px[i - 1].x, px[i].y - px[i - 1].y));
  for (let i = 1; i < px.length; i++) if (Math.hypot(px[i].x - g.x, px[i].y - g.y) < Math.hypot(px[nearest].x - g.x, px[nearest].y - g.y)) nearest = i;
  const reach = Math.max(3 * Math.hypot(t.x - g.x, t.y - g.y), 40);
  const before = coords.filter((c, i) => along[i] < along[nearest] - reach), after = coords.filter((c, i) => along[i] > along[nearest] + reach);
  return [before.length ? null : coords[0], ...before, to, ...after, after.length ? null : coords[coords.length - 1]].filter(Boolean);
}
map.on("mousemove", e => {
  if (!drag) {
    if (settling) return;       // what was let go is still on its way
    if (openRoute && !pick && !draft && !routing) {
      // Show what the pointer would take hold of: a handle on the dot or on the line under it.
      const found = map.queryRenderedFeatures(around(e.point, 9), { layers: ["selected-nodes"] })[0];
      const node = found && (fixing || found.properties.end) ? found : null;
      const line = !found && map.queryRenderedFeatures(around(e.point, fixing ? 9 : 6), { layers: YOURS }).find(inOpenRoute);
      map.getCanvas().style.cursor = node ? "move" : line ? "grab" : "";
      let at = [e.lngLat.lng, e.lngLat.lat];
      if (line && FREE.includes(line.properties.kind)) {      // a corner under the pointer is what is taken hold of
        const all = ownedLines.features.find(f => f.properties.edge_id === line.properties.edge_id).geometry.coordinates;
        const near = all.slice(1, -1).find(c => { const q = map.project(c); return Math.hypot(q.x - e.point.x, q.y - e.point.y) <= CORNER_PX; });
        if (near) at = near;
      }
      hold(node ? [point(node.geometry.coordinates, "over")] : line ? [point(at, "over")] : []);
    }
    return;
  }
  if (!drag.moved && Math.hypot(e.point.x - drag.from.x, e.point.y - drag.from.y) < 4) return;
  if (!drag.moved) fade(true);
  drag.moved = true;
  map.getCanvas().style.cursor = "grabbing";
  const to = [e.lngLat.lng, e.lngLat.lat];
  // What letting go here would do: join another junction, land on a path or road, or just move.
  if (drag.end || drag.via) {
    // Route mode. What is shown is where the route is asked to go; the way there is found when you let go.
    const place = map.queryRenderedFeatures(around(e.point, 12), { layers: ["owned-places", "owned-access"] })[0];
    const lines = drag.end ? [[drag.at, to]] : [pulled(drag.coords, [drag.grab.lng, drag.grab.lat], to)];
    hold([...lines.map(c => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: c } })), point(to, place ? "join" : "held")]);
    // Over the route's own other end: let go there, and it comes back to its start as a round trip.
    const other = drag.end && openRoute.pieces === 1 && openRoute.ends.find(n => n.id !== drag.end);
    const home = other && (p => Math.hypot(p.x - e.point.x, p.y - e.point.y) <= 14)(map.project([other.lon, other.lat]));
    lookAhead(e.point, to, place);
    hintBox.textContent = home ? tx`Let go to make ${openRoute.code} a round trip: it comes back here, where it starts, another way than it went. Nothing of it is cut.`
      : drag.end ? (place ? tx`Let go to end ${openRoute.code} at this arrival point.` : tx`Let go to end ${openRoute.code} here. It follows the stretches that lead here, or the mapped paths and roads where none does; dropped on itself it is cut back.`)
      : tx`Let go to send ${openRoute.code} by way of this spot. No line is moved.`;
    hintBox.hidden = false;
    return;
  }
  const onto = drag.node && map.queryRenderedFeatures(around(e.point, 10), { layers: ["selected-nodes", "owned-access", "owned-places"] }).some(f => f.properties.id !== drag.node);
  const state = onto ? "join" : map.queryRenderedFeatures(around(e.point, 10), { layers: ["paths", "roads"] }).length ? "snap" : "held";
  const lines = drag.node ? drag.lines.map(l => l.coords.map((c, i) => (i === 0 && l.first) || (i === l.coords.length - 1 && l.last) ? to : c))
    : [(drag.free ? stretched : pulled)(drag.coords, [drag.grab.lng, drag.grab.lat], to)];
  hold([...lines.map(c => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: c } })), point(to, drag.free ? "held" : state)]);
  hintBox.textContent = drag.free ? tx("Let go to put this point of the line here. It is drawn straight from corner to corner; let a corner go on the one next to it to take it away.")
    : state === "join" ? tx("Let go to join it to the junction here.")
    : state === "snap" ? (drag.node ? tx("Let go to put it on the mapped path or road here.") : tx("Let go to put the line on the mapped path or road here."))
    : drag.node ? tx("Let go to move the junction here.") : tx("Let go to pull the line here.");
  hintBox.hidden = false;
  lookAheadFix(to);
});
// Looking ahead: while an end or the line is held still for a moment, the server is asked what letting go
// there would give, and that is drawn and said before anything is changed. Nothing is kept of the asking.
const plural = n => many(n, "stretch", "stretches");
function wouldBe(route, told, end) {
  const longer = told.length_m - Math.round(route.length.on_foot_m + route.length.water_m);
  const change = Math.abs(longer) < 1 ? tx("as long as now") : longer > 0 ? tx`${km(Math.abs(longer) / 1000)} longer` : tx`${km(Math.abs(longer) / 1000)} shorter`;
  const where = told.stops[end ? told.stops.length - 1 : 1].place;
  const how = told.straight_m ? tx`straight for ${told.straight_m} m, since nothing leads here: a new stretch to say more about`
    : told.mapped_m ? tx`along the mapped paths and roads for ${km(told.mapped_m / 1000)}, as ${many(told.added, "new stretch", "new stretches")}`
    : told.added ? (told.added === 1 ? tx("along 1 stretch that is there") : tx`along ${told.added} stretches that are there`) + (told.dropped ? tx`, leaving ${plural(told.dropped)}` : "")
    : told.dropped ? tx`cut back by ${plural(told.dropped)}` : "";
  if (told.round_trip) return tx`Let go: ${route.code} becomes a round trip, ${change}.`;
  const said = end ? (where ? tx`Let go: ${route.code} ends at ${where}` : tx`Let go: ${route.code} ends here`)
    : where ? tx`Let go: ${route.code} goes by ${where}` : tx`Let go: ${route.code} goes by this spot`;
  return `${said}${how ? `, ${how}` : ""}. ${change[0].toUpperCase()}${change.slice(1)}.`;
}
// Ask what a change would give, changing nothing: the answer, or why not. Null when the asking itself failed.
async function askAhead(path, body) {
  try {
    const r = await fetch(new URL(path, API), { method: "POST", headers: { "Content-Type": "application/json", "X-Stiflyt-Preview": "1", ...THROUGH }, body: JSON.stringify({ ...body, dry_run: true }) });
    if (r.ok) return { told: await r.json() };
    const why = (await r.json().catch(() => ({}))).detail;
    return { problem: typeof why === "string" ? why : tx("that cannot be done") };
  } catch { return null; }
}
// The same while the line itself is fixed: a junction that is moved, or a line that is pulled.
function lookAheadFix(to) {
  const d = drag;
  clearTimeout(d.timer);
  d.asked = (d.asked || 0) + 1;
  const asked = d.asked;
  if (d.free) return;       // a line drawn by hand goes exactly where it is put: what is drawn is what it becomes
  d.timer = setTimeout(async () => {
    if (drag !== d || d.asked !== asked) return;
    const got = d.node ? await askAhead(`owned/nodes/${d.node}/move`, { lon: to[0], lat: to[1], snap_m: reachMetres(to[1]) })
      : await askAhead(`owned/stretches/${d.edge}/bend`, { grab: [d.grab.lng, d.grab.lat], drop: to, corner_m: Math.max(1, Math.min(1000, metresFor(to[1], CORNER_PX))) });
    if (!got || drag !== d || d.asked !== asked) return;
    const t = got.told;
    if (!t) { hold([point(to, "no")]); hintBox.textContent = tx`Not here: ${got.problem}.`; return; }
    if (d.node) {
      const lost = (t.drops || []).map(x => tx` The ${x.metres} m stretch between them goes away` + (x.routes ? tx`, also from ${x.routes}` : "") + ".").join("");
      hintBox.textContent = t.outcome === "join" ? tx`Let go: it is joined to ${t.place ? tx`the arrival point of ${t.place}` : tx("the junction here")}, and the two become one.${lost}`
        : t.outcome === "along" ? tx`Let go: the junction moves ${t.metres} m along this stretch, which is cut back to here.` + (t.cut_back ? tx(" What else leaves the junction by the same line is cut back with it.") : "") + (t.carried ? tx(" The routes that run on over it go as they did.") : "")
        : t.outcome === "snap" ? tx("Let go: the junction lands on the mapped path or road here.") : tx("Let go: the junction moves here. No mapped path or road lies under it.");
    } else {
      hold([{ type: "Feature", properties: {}, geometry: t.geometry }, point(to, t.followed ? "snap" : "held")]);
      hintBox.textContent = (t.followed ? tx("Let go: the line follows the mapped path or road here") : tx("Let go: the line runs straight to this point, as no mapped path or road joins it up here"))
        + tx`: ${km(t.length_m / 1000)}, from ${km(t.was_m / 1000)}.`;
    }
  }, 220);
}
function lookAhead(at, to, place) {
  const d = drag;
  clearTimeout(d.timer);
  d.asked = (d.asked || 0) + 1;
  const asked = d.asked, route = openRoute;
  d.timer = setTimeout(async () => {
    if (drag !== d || d.asked !== asked) return;
    const spot = place ? place.geometry.coordinates : to;
    const body = { version: route.version, lon: spot[0], lat: spot[1], reach_m: Math.min(500, Math.max(10, reachMetres(spot[1], 14))), ...(d.end ? { end: d.end } : { edge_id: d.via }) };
    const got = await askAhead(`owned/routes/${route.id}/${d.end ? "end" : "via"}`, body);
    if (!got) return;
    const told = got.told || null, problem = got.problem || null;
    if (drag !== d || d.asked !== asked) return;     // let go, or moved on, in the meantime
    d.ahead = told ? "yes" : "no";
    if (told) {
      const g = told.geometry || {}, lines = g.type === "LineString" ? [g.coordinates] : g.type === "MultiLineString" ? g.coordinates : (g.geometries || []).map(x => x.coordinates);
      hold([...lines.map(c => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: c } })), point(to, place ? "join" : "snap")]);
      hintBox.textContent = wouldBe(route, told, Boolean(d.end));
    } else {
      hold([point(to, "no")]);
      hintBox.textContent = tx`Not here: ${typeof problem === "string" ? problem : tx("that cannot be done")}.`;
    }
  }, 220);
}
// Letting go. What was dragged stays drawn where it was let go until the change has come back from the
// server and is drawn: otherwise the line jumps back to where it was, and then on to where it is.
let settling = false;
function endDrag(keep) {
  const d = drag;
  if (d) clearTimeout(d.timer);
  drag = null;
  hintBox.style.pointerEvents = "";
  map.setLayoutProperty("glue", "visibility", "none");
  if (keep && d && d.moved) {
    settling = true;
    map.getCanvas().style.cursor = "progress";
    hintBox.hidden = true;
    return d;
  }
  map.getCanvas().style.cursor = "";
  hold([]);
  if (d && d.moved) { fade(false); hintBox.hidden = true; }
  return d;
}
function settled() {
  // The answer is in and has been given to the map. Once the map has drawn it, what was held is let go.
  let done = false;
  const letGo = () => { if (done) return; done = true; settling = false; if (!drag) { hold([]); fade(false); map.getCanvas().style.cursor = ""; } };
  map.once("idle", letGo);
  map.triggerRepaint();
  setTimeout(letGo, 2500);
}
map.on("mouseup", e => {
  const d = endDrag(true);
  if (!d || !d.moved) return;   // not moved: it was a click
  const to = e.lngLat;
  if (d.end || d.via) {
    const route = openRoute;
    attempt(async () => {
      // A drop on a marker means that spot exactly; near a junction means the junction, as wide as 14 pixels are now.
      const spot = map.queryRenderedFeatures(around(e.point, 12), { layers: ["owned-places", "owned-access"] })[0];
      const at = spot ? { lng: spot.geometry.coordinates[0], lat: spot.geometry.coordinates[1] } : to;
      const body = { version: route.version, lon: at.lng, lat: at.lat, reach_m: Math.min(500, Math.max(10, reachMetres(at.lat, 14))) };
      if (d.end) {
        const t = (await send("POST", `owned/routes/${route.id}/end`, { ...body, end: d.end })).told, where = t.stops[t.stops.length - 1].place;
        if (t.round_trip) return tx`${route.code} is a round trip now: it comes back to ${where || tx("where it starts")}`
          + (t.mapped_m ? tx`, the last ${km(t.mapped_m / 1000)} along the mapped paths and roads, as ${plural(t.added)} of yours that are new. Say what they are (marked, signed) by clicking them.` : t.added ? tx`, carried on along ${plural(t.added)}.` : ".")
          + tx(" Nothing of it was cut. To change it, take a stretch out of it: that opens it again.");
        if (t.joined) return tx`The pieces of ${route.code} are joined: it is one line now` + (t.added ? tx`, carried on along ${plural(t.added)}` : "") + (t.mapped_m ? tx`, ${km(t.mapped_m / 1000)} of it new along mapped paths and roads` : "") + ".";
        if (t.straight_m) return tx`${route.code} now ends ${where ? tx`at ${where}` : tx("where you let go")}. Nothing led there, so it goes straight for ${t.straight_m} m, as one new stretch of yours. Say what it is (a path, marked, signed) by clicking it.`;
        if (t.mapped_m) return tx`${route.code} now ends ${where ? tx`at ${where}` : tx("where you let go")}. No stretch led there, so it was carried on ${km(t.mapped_m / 1000)} along the mapped paths and roads, as ${plural(t.added)} of yours that are new. Say what they are (marked, signed) by clicking them.`;
        return tx`${route.code} now ends ${where ? tx`at ${where}` : tx("where you let go")}` + (t.added ? tx`, carried on along ${plural(t.added)}` : "")
          + (t.dropped ? (t.added ? tx`; ${plural(t.dropped)} left out` : tx`, cut back by ${plural(t.dropped)}`) : "") + (t.new ? tx`. ${plural(t.new)} came new from Turrutebasen` : "")
          + (t.divided ? tx(". A stretch was divided where it now ends") : "") + tx(". No line was moved.");
      }
      const t = (await send("POST", `owned/routes/${route.id}/via`, { ...body, edge_id: d.via })).told;
      if (t.mapped_m) return tx`${route.code} now goes by way of ${t.stops[1].place || tx("the spot you chose")}. No stretch led there, so it follows the mapped paths and roads for ${km(t.mapped_m / 1000)}, as ${plural(t.added)} of yours that are new, in place of ${plural(t.dropped)}. It leaves and rejoins its old line where that way does. Say what the new stretches are (marked, signed) by clicking them.`;
      return tx`${route.code} now goes by way of ${t.stops[1].place || tx("the spot you chose")}: ${plural(t.added)} in place of ${plural(t.dropped)}. No line was moved.`;
    }).finally(settled);
    return;
  }
  if (d.edge) {
    attempt(async () => {
      const r = await send("POST", `owned/stretches/${d.edge}/bend`, { grab: [d.grab.lng, d.grab.lat], drop: [to.lng, to.lat],
        corner_m: Math.max(1, Math.min(1000, metresFor(to.lat, CORNER_PX))) }, asSeen(d.edge));
      if (d.free) return tx`The line now goes by the point you let go at: ${km(r.length_m / 1000)}, from ${km(r.was_m / 1000)}.`;
      return r.followed ? tx`Pulled ${Math.round(r.pulled_m)} m: it follows the mapped path or road there.` : tx`Pulled ${Math.round(r.pulled_m)} m. No mapped path or road at that spot, so it runs straight to it.`;
    }).finally(settled);
    return;
  }
  attempt(async () => {
    const where = { lon: to.lng, lat: to.lat, snap_m: reachMetres(to.lat) };
    const would = await send("POST", `owned/nodes/${d.node}/move`, { ...where, dry_run: true });
    const lost = (would.drops || []).map(d => tx`The ${d.metres} m stretch between them goes away` + (d.routes ? tx`, also from ${d.routes}` : "") + ".").join(" ");
    if (would.outcome === "join" && !confirm(tx`Join this junction to ${would.place ? tx`the arrival point of ${would.place}` : tx("the junction it was dropped on")}? The two become one. ${lost}`)) return tx("Left where it was.");
    const r = await send("POST", `owned/nodes/${d.node}/move`, where);
    if (r.outcome === "join") return would.place ? tx`Joined to the arrival point of ${would.place}.` : tx("The two junctions are now one.");
    const said = r.outcome === "along"
      ? tx`Moved ${Math.round(r.moved_m)} m along its own stretch, which is cut back to there` + (r.cut_back ? tx(", as is what else left the junction by the same line") : "") + (r.carried ? tx(". The routes that ran on over it go as they did.") : ".")
      : tx`Moved ${Math.round(r.moved_m)} m` + (r.outcome === "snap" ? tx(", onto the mapped path or road.") : ".");
    return meetingOffer(d.node, said);
  }).finally(settled);
});
// After a junction is moved: where stretches that meet there have a mapped path or road between their ends and do
// not lie on it, the offer to lay them all on it in one go. Else only what was said.
async function meetingOffer(node, said) {
  const got = await askAhead(`owned/nodes/${node}/snap`, {});
  const would = got && got.told ? got.told.stretches : [];
  if (!would.length) return said;
  const lengths = list => list.map(x => tx`${x.length_m} m (from ${x.was_m} m)`).join(", ");
  const routes = [...new Set(would.flatMap(x => (x.routes || "").split(", ")).filter(Boolean))].join(", ");
  const lay = () => attempt(async () => {
    const r = await send("POST", `owned/nodes/${node}/snap`, {});
    return r.stretches.length ? tx`Laid on the mapped path or road: ${lengths(r.stretches)}.` : tx("Nothing was laid: none of them has a mapped path or road between its ends.");
  });
  return el("span", {}, said, " ",
    el("button", { class: "btn", type: "button", "data-meeting": node, onclick: lay },
      would.length === 1 ? tx("Lay the stretch that ends here on the mapped path too") : tx`Lay the ${would.length} stretches that meet here on the mapped path too`),
    el("span", { class: "sub" }, " ", tx`They would be ${lengths(would)}. It moves the line of every route on them: ${routes}.`));
}
window.addEventListener("mouseup", () => { if (drag) endDrag(); });   // released outside the map: nothing happens

async function makeRouteYours(candidateId, code) {
  const route = await send("POST", "owned/routes", { candidate_id: candidateId, code: code || null });
  await refreshOwned();
  refreshEditing();
  renderOwnedRoute(route);
}
