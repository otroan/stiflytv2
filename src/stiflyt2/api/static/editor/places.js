// Drawing a stretch by hand, and a place: adopted, made, renamed, withdrawn.
"use strict";
// Drawing a stretch by hand: each click adds a point between the stretch's two ends.
let draft = null;
function startDraw(edgeId, done) {
  const whole = ownedLines.features.find(f => f.properties.edge_id === edgeId);
  if (!whole) return;
  const c = whole.geometry.coordinates;
  draft = { edge: edgeId, ends: [c[0], c[c.length - 1]], points: [], done, follow: true, seq: 0, note: el("span", {}) };
  hintBox.replaceChildren(tx("Click a few points where the stretch should go, from either end. "), draft.note,
    el("div", { style: "margin-top:6px;display:flex;gap:6px;align-items:center" }, el("button", { class: "btn", onclick: finishDraw }, tx("Save line")),
      el("button", { class: "btn", onclick: () => { draft.points.pop(); showDraft(); } }, tx("Undo point")),
      el("button", { class: "btn", onclick: endDraw }, tx("Cancel")),
      el("label", { style: "margin-left:6px" }, el("input", { type: "checkbox", checked: true, onchange: e => { draft.follow = e.target.checked; showDraft(); } }), tx(" Follow mapped paths and roads"))));
  hintBox.hidden = false;
  map.getCanvas().style.cursor = "crosshair";
  showDraft();
}
function showDraft() {
  let [from, to] = draft.ends;
  const pts = draft.points, far = (p, q) => { const a = map.project(p), b = map.project(q); return Math.hypot(a.x - b.x, a.y - b.y); };
  // Drawn from whichever end the points start nearest, as the server will read them.
  if (pts.length && far(pts[0], from) + far(pts[pts.length - 1], to) > far(pts[0], to) + far(pts[pts.length - 1], from)) [from, to] = [to, from];
  const show = line => map.getSource("draft").setData({ type: "FeatureCollection", features: [
    { type: "Feature", properties: {}, geometry: line },
    ...pts.map(p => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: p } }))] });
  show({ type: "LineString", coordinates: [from, ...pts, to] });
  draft.note.textContent = "";
  if (!draft.follow) return;
  // The server lays the line along the mapped paths between the points; show what it would save.
  const seq = ++draft.seq;
  send("PUT", `owned/stretches/${draft.edge}/line`, { points: pts, follow: true, dry_run: true }).then(r => {
    if (!draft || draft.seq !== seq || !draft.follow) return;
    show(r.geometry);
    draft.note.textContent = tx`${r.length_m} m, from ${r.was_m} m now. ` + (r.followed === r.parts ? tx("It follows mapped paths or roads all the way.")
      : r.followed ? tx`${r.followed} of its ${r.parts} parts follow a mapped path or road; the rest is straight.` : tx("No mapped path or road joins these points, so it is straight."));
  }).catch(() => {});
}
function endDraw() {
  draft = null; hintBox.hidden = true; map.getCanvas().style.cursor = "";
  map.getSource("draft").setData({ type: "FeatureCollection", features: [] });
}
function finishDraw() { const d = draft; endDraw(); d.done(d.points, d.follow); }
document.addEventListener("keydown", e => {
  const typing = ["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName);
  if (e.key === "Escape" && drag) { endDrag(); return; }       // what is held is let go where it was: nothing is changed
  if (e.key === "Escape" && !pick && !routing && !draft && !typing && !selected.hidden) {
    if (document.querySelector(".maplibregl-popup")) closePopups(); else if (fixing) setFixing(false);      // the route itself stays open: it is closed by its buttons
    return;
  }
  if (e.key === "Escape" && pick) endPick();
  if (e.key === "Escape" && routing) endRouting();
  if (!draft || typing) return;
  if (e.key === "Escape") endDraw();
  else if (e.key === "Enter") { e.preventDefault(); finishDraw(); }
  else if (e.key === "Backspace") { draft.points.pop(); showDraft(); }
});

// A place made, renamed or withdrawn changes what routes are called: the open route and the list follow.
function afterPlaceChange() { if (openRoute) reloadOpen(); else refreshArea(); }
async function adoptAnchor(anchorId, name) {
  const place = await send("POST", "places", { anchor_id: anchorId, name: name || null });
  for (const popup of document.querySelectorAll(".maplibregl-popup")) popup.remove();
  await refreshOwned();
  renderPlace(place);
  refreshEditing();
  afterPlaceChange();
}
async function openPlace(id) {
  placeBox.hidden = false;
  placeBox.replaceChildren(el("div", { class: "empty" }, tx("Loading place…")));
  try { renderPlace(await get(`places/${id}`)); }
  catch (err) { placeBox.replaceChildren(el("div", { class: "error" }, tx`Could not load the place: ${err.message}`)); }
}
const EVENT = {
  "place.adopted": () => tx("Made a place from the proposal"),
  "place.renamed": p => tx`Renamed from “${p.from}” to “${p.to}”`,
  "place.kind_changed": p => tx`Kind changed from ${p.from} to ${p.to}`,
  "place.moved": p => tx`Building mark moved ${p.metres} m`,
  "place.primary_changed": () => tx("Another access point made primary"),
  "place.access_point_added": () => tx("Access point added"),
  "place.access_point_removed": () => tx("Access point taken out of the place"),
  "place.retired": () => tx("Place withdrawn"),
  "place.merged_into": () => tx("Taken into another place"),
  "place.merged": p => tx`${p.name} taken in: the two are one place now`,
  "place.reviewed": () => tx("Reviewed and found right"),
};
function renderPlace(place, problem) {
  placeBox.hidden = false;
  markBuilding(place);
  const main = place.access_points.find(p => p.is_primary);
  const can = Boolean(EDITOR), lines = can && LINES;
  // Every change goes to the server, then the panel and the map are redrawn from its answer.
  const change = async request => {
    try { const next = await request(); await refreshOwned(); refreshEditing(); if (next) renderPlace(next); afterPlaceChange(); return next; }
    catch (err) { renderPlace(place, err.message); }
  };
  const patch = fields => change(() => send("PATCH", `places/${place.id}`, { version: place.version, ...fields }));

  const nameInput = el("input", { type: "text", value: place.name, "aria-label": tx("Name of the place"), maxlength: 120 });
  const rename = el("form", { hidden: true, class: "actions", onsubmit: e => { e.preventDefault(); patch({ name: nameInput.value }); } },
    nameInput, el("button", { class: "btn main" }, tx("Save name")),
    el("button", { class: "btn", type: "button", onclick: () => { rename.hidden = true; } }, tx("Cancel")));
  const kind = el("select", { "aria-label": tx("Kind of place"), style: "width:auto", onchange: e => patch({ kind: e.target.value }) },
    ...["hut", "parking", "glacier_edge", "other"].map(k => el("option", { value: k, selected: k === place.kind }, { hut: tx("Hut"), parking: tx("Parking"), glacier_edge: tx("Edge of a glacier"), other: tx("Other place") }[k])));

  const points = el("ul", {}, ...place.access_points.map(p => el("li", { class: "point" },
    el("div", {}, p.is_primary ? el("span", { class: "tag yours" }, tx("Primary")) : "", p.is_primary ? " " : "",
      el("span", { class: "routes" }, p.routes.length ? p.routes.join(", ") : tx("No route comes here yet"))),
    el("span", { class: "num" }, p.is_primary ? "" : tx`${p.from_primary_m} m away`),
    el("div", { class: "actions", style: "grid-column:1/-1;margin:0" },
      el("button", { class: "btn quiet", onclick: () => go([p.lon, p.lat], 16) }, tx("Show")),
      lines && !p.is_primary ? el("button", { class: "btn quiet", onclick: () => patch({ primary_node_id: p.id }) }, tx("Make primary")) : "",
      lines && !p.is_primary ? el("button", { class: "btn quiet", onclick: () => change(() => send("DELETE", `places/${place.id}/access-points/${p.id}`)) }, tx("Take out of place")) : ""))));
  const total = place.connectors.reduce((sum, c) => sum + c.length_m, 0);

  // Round the place: route ends that are not arrival points of it, and other places that may be the same one.
  // This is where "every route to the hut ends at the same spot" and "the hut is there twice" are put right.
  const KIND = { hut: tx("hut"), parking: tx("parking"), glacier_edge: tx("edge of a glacier"), other: tx("place") };
  const round = el("div", {}, el("div", { class: "sub" }, tx("Looking round the place…")));
  const after = async request => {       // a change that does not answer with the place: all is read again
    try { await request(); await refreshOwned(); refreshEditing(); renderPlace(await get(`places/${place.id}`)); afterPlaceChange(); }
    catch (err) { renderPlace(place, err.message); }
  };
  const endHere = async (end, r) => {
    const body = { version: r.version, end: end.id, lon: main.lon, lat: main.lat, reach_m: 10 };
    let told;
    try { told = await send("POST", `owned/routes/${r.id}/end`, { ...body, dry_run: true }, { "X-Stiflyt-Preview": "1" }); }
    catch (err) { renderPlace(place, tx`${r.code} cannot be ended here: ${err.message}`); return; }
    const how = told.straight_m ? tx`straight for ${told.straight_m} m, as a new stretch, since nothing leads between the two`
      : told.mapped_m ? tx`along the mapped paths and roads for ${km(told.mapped_m / 1000)}, as ${many(told.added, "new stretch", "new stretches")}`
      : told.added ? (told.added === 1 ? tx("along 1 stretch that is there") : tx`along ${told.added} stretches that are there`) + (told.dropped ? tx`, leaving ${told.dropped}` : "")
      : told.dropped ? tx`cut back by ${many(told.dropped, "stretch", "stretches")}` : tx("as it is");
    if (!confirm(tx`End ${r.code} where the routes arrive at ${place.name}? It goes there ${how}, and is ${km(told.length_m / 1000)} then. Undo takes it back.`)) return;
    after(() => send("POST", `owned/routes/${r.id}/end`, body));
  };
  get(`places/${place.id}/around`).then(found => {
    if (!round.isConnected) return;
    const ends = found.ends.map(e => { const ending = e.routes.filter(r => r.ends_here), passing = e.routes.filter(r => !r.ends_here);
      return el("li", { class: "point" },
        el("div", {}, el("span", { class: "routes" }, ending.map(r => r.code).join(", ")), (ending.length === 1 ? tx(" ends here") : tx(" end here")),
          passing.length ? (passing.length === 1 ? tx`; ${passing[0].code} passes` : tx`; ${passing.map(r => r.code).join(", ")} pass`) : "", e.place ? tx`, at ${e.place}` : ""),
        el("span", { class: "num" }, tx`${e.metres} m away`),
        el("div", { class: "actions", style: "grid-column:1/-1;margin:0" },
          el("button", { class: "btn quiet", onclick: () => go([e.lon, e.lat], 16.5) }, tx("Show")),
          lines && !e.place_id ? el("button", { class: "btn quiet", title: tx("The junction becomes an arrival point of this place. No route is changed."), onclick: () => change(() => send("POST", `places/${place.id}/access-points/${e.id}`)) }, tx("It is an arrival point")) : "",
          ...(lines && main ? ending.map(r => el("button", { class: "btn quiet", title: tx("The route is carried on, or cut back, to where the routes arrive at this place. Shown first."), onclick: () => endHere(e, r) }, tx`End ${r.code} at the primary one`)) : []))); });
    const others = found.places.map(o => el("li", { class: "point" },
      el("div", {}, el("span", { class: "routes" }, o.name), `, ${KIND[o.kind]}` + (o.same_name ? tx(", the same name") : "")),
      el("span", { class: "num" }, tx`${o.metres} m away`),
      el("div", { class: "actions", style: "grid-column:1/-1;margin:0" },
        el("button", { class: "btn quiet", onclick: () => openPlace(o.id) }, tx("Open it")),
        lines ? el("button", { class: "btn quiet", title: tx("This place stays, with its name and kind, and takes over the other's arrival points. The other is withdrawn."), onclick: () => {
          if (!confirm(tx`Take ${o.name} (${KIND[o.kind]}) into ${place.name} (${KIND[place.kind]})? ${place.name} keeps its name, kind and building mark, and takes over the ${many(o.access_points, "arrival point", "arrival points")} of the other, which is withdrawn. No route is changed. Undo takes it back.`)) return;
          change(() => send("POST", `places/${place.id}/merge/${o.id}`, { version: place.version }));
        } }, tx("They are one place: take it in")) : "")));
    round.replaceChildren(
      ends.length || others.length ? el("h2", { class: "next" }, tx("Round this place")) : "",
      ends.length ? el("div", { class: "sub" }, tx("Routes that end near, but not at an arrival point of this place.")) : "", ends.length ? el("ul", {}, ...ends) : "",
      others.length ? el("div", { class: "sub" }, tx("Other places near, or of the same name.")) : "", others.length ? el("ul", {}, ...others) : "");
  }).catch(err => { if (round.isConnected) round.replaceChildren(el("div", { class: "sub" }, tx`Could not look round the place: ${err.message}`)); });

  placeBox.replaceChildren(
    el("div", { class: "plate" }, el("div", { class: "name" }, place.name),
      el("div", { class: "kind" }, `${{ hut: tx("Hut"), parking: tx("Parking"), glacier_edge: tx("Edge of a glacier"), other: tx("Place") }[place.kind]}, ${place.reviewed ? tx("reviewed") : tx("made automatically, not reviewed yet")}`)),
    problem ? el("div", { class: "error", role: "alert" }, tx`That change was not saved: ${problem}`) : "",
    can && !place.reviewed ? el("div", { class: "actions" },
      el("button", { class: "btn main", onclick: () => change(() => send("POST", `places/${place.id}/review`, { version: place.version })) }, tx("Mark as reviewed")),
      el("span", { class: "sub", style: "align-self:center" }, tx("if it is right as it is"))) : "",
    can ? el("div", { class: "actions" },
      el("button", { class: "btn", onclick: () => { rename.hidden = false; nameInput.focus(); nameInput.select(); } }, tx("Rename")), kind,
      lines ? el("button", { class: "btn", onclick: () => startPick(tx("Click where the building is."),
        at => patch({ lon: at.lng, lat: at.lat })) }, tx("Move the building mark")) : "") : "",
    main ? el("div", { class: "sub" }, main.from_reference_m > 2
      ? tx`The building (the diamond on the map) is ${main.from_reference_m} m from where the routes arrive.`
      : tx("The building is where the routes arrive.")) : "",
    rename,
    el("h2", { class: "next" }, tx`Access points (${place.access_points.length})`),
    el("div", { class: "sub" }, place.access_points.length > 1
      ? tx("Where routes arrive on the ground. The place is drawn at the primary one, and distances to the place are measured to it.")
      : tx("Where routes arrive on the ground. The place is drawn here.")),
    points,
    lines ? el("div", { class: "actions" }, el("button", { class: "btn", onclick: () => startPick(tx("Click where the new access point is."),
      at => change(() => send("POST", `places/${place.id}/access-points`, { lon: at.lng, lat: at.lat }))) }, tx("Add access point"))) : "",
    el("div", { class: "sub" }, place.connectors.length
      ? tx`${many(place.connectors.length, "connector", "connectors")}, ${total} m in all, join them to the primary one as straight lines.`
      : tx("One access point, so no connectors are needed.")),
    round,
    el("h2", { class: "next" }, tx("History")),
    el("ol", { class: "log" }, ...place.history.map(e => el("li", {},
      el("span", {}, new Date(e.at).toLocaleString(DATES, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })),
      el("span", {}, (EVENT[e.type] || (() => e.type))(e.payload), el("span", { class: "sub" }, `, ${e.author}`))))),
    el("div", { class: "actions", style: "margin-top:12px" },
      el("button", { class: "btn", onclick: () => go(main ? [main.lon, main.lat] : [place.lon, place.lat], 15.5) }, tx("Show on map")),
      el("button", { class: "btn", onclick: closePlace }, tx("Close")),
      lines ? el("button", { class: "btn quiet", onclick: async () => {
        if (!confirm(tx`Withdraw ${place.name}? Its access points and connectors go with it, and the proposal comes back.`)) return;
        try { await send("DELETE", `places/${place.id}`); closePlace(); await refreshOwned(); refreshEditing(); afterPlaceChange(); }
        catch (err) { renderPlace(place, err.message); }
      } }, tx("Withdraw place")) : ""));
  placeBox.scrollIntoView({ block: "nearest" });
}
