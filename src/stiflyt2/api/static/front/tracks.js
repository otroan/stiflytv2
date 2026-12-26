// GPX tracks walked on the routes (the feature `tracks`): a lens of their own, with the area's tracks on the map and
// a track open: what it comes to, what cleaning took out, and parts cut out by hand. Adding and changing them needs
// the editor or operations role as well; the server refuses the rest.
const TRACK_GREEN = "#1a9641";     // a track somebody walked: green, the route editor's too (its --gpx)
let tracksAll = null, tracksFor = null, trackLines = null;     // the area's tracks, and their lines to draw
let trackOpen = null;              // the id of the track open
let trackShown = null;             // the track open as fetched: its lines, its stops and its cuts
let trackBusy = null;              // files being added: { done, of }
let trackReport = null;            // what the last files added came to: { added, again, failed }
let trackUndo = null;              // your latest decision in operations, which an undo would take back
let trackRenaming = false;
let trackCompared = null;          // what the area's checked tracks come to together
let trackChecking = false;
let tracksOff = null;              // the stretches that lie away from where the tracks agree: { key, list } once asked
const hasTracks = () => (me.features || []).includes("tracks");
// The area's tracks are a layer of their own, whatever part of the page is shown: switched off and on by a button
// among the map's own, as the photos are. The choice is remembered, and is the route editor's too.
let tracksShown = localStorage.getItem("stiflyt2.tracks") !== "off";
const trackSwitch = el("button", { type: "button", class: "track-switch", onclick: () => {
  tracksShown = !tracksShown;
  localStorage.setItem("stiflyt2.tracks", tracksShown ? "on" : "off");
  drawTracks();
} }, trackMark());
const trackControl = { onAdd() { this.box = el("div", { class: "maplibregl-ctrl maplibregl-ctrl-group", hidden: "" }, trackSwitch); return this.box; }, onRemove() { this.box.remove(); } };
map.addControl(trackControl, "top-right");
const mayAddTracks = () => hasTracks() && (me.features || []).some(f => f === "routes" || f === "signs");
const lasting = s => { const m = Math.round(s / 60); return m < 60 ? `${m} min` : tx`${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`; };
const walkedOn = t => t.started_at ? new Date(t.started_at).toLocaleDateString(DATES, { day: "numeric", month: "short", year: "numeric" }) : null;
const clock = s => new Date(s).toLocaleTimeString(DATES, { hour: "2-digit", minute: "2-digit" });

whenLoaded(() => {
  for (const id of ["tracks", "track-came", "track-open", "track-stops", "track-pick"]) map.addSource(id, { type: "geojson", data: empty });
  const width = ["interpolate", ["linear"], ["zoom"], 8, 1.5, 15, 3];
  // Under the places and the sign sites, over the routes: the area's tracks thin, the one open strong, and the track
  // as it came dashed under it, so that what cleaning and cutting took out shows.
  map.addLayer({ id: "track-came", type: "line", source: "track-came", layout: { visibility: "none", "line-join": "round" },
    paint: { "line-color": "#6b7780", "line-width": 1.5, "line-dasharray": [2, 2] } }, "places");
  map.addLayer({ id: "tracks", type: "line", source: "tracks", layout: { visibility: "none", "line-cap": "round", "line-join": "round" },
    paint: { "line-color": TRACK_GREEN, "line-width": width, "line-opacity": ["case", ["get", "open"], 0, 0.75] } }, "places");
  map.addLayer({ id: "track-open", type: "line", source: "track-open", layout: { visibility: "none", "line-cap": "round", "line-join": "round" },
    paint: { "line-color": TRACK_GREEN, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 3, 15, 5] } }, "places");
  map.addLayer({ id: "track-stops", type: "circle", source: "track-stops", layout: { visibility: "none" },
    paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 3, 15, 6], "circle-color": "#fff", "circle-stroke-color": TRACK_GREEN, "circle-stroke-width": 2 } }, "places");
  map.addLayer({ id: "track-pick", type: "circle", source: "track-pick",
    paint: { "circle-radius": 7, "circle-color": "#fff", "circle-stroke-color": TRACK_GREEN, "circle-stroke-width": 3 } });
});

async function loadTracks() {
  if (!hasTracks() || !area) { tracksAll = trackLines = tracksFor = null; return; }
  const asked = area;
  try {
    const [list, drawn, together] = await Promise.all([get("tracks", { area: asked, season }), get("tracks.geojson", { area: asked, season }), get("tracks/compared", { area: asked, season })]);
    if (asked !== area) return;
    tracksAll = list; trackLines = drawn; tracksFor = asked; trackCompared = together;
  } catch { /* the map is drawn without them */ }
  if (mayAddTracks()) { try { trackUndo = (await get("tracks/undo")).last; } catch { trackUndo = null; } }
  render();
}
async function fetchTrack(id) {
  try { const got = await get(`tracks/${id}`); if (trackOpen !== id) return; trackShown = got; problem = null; fitTrack(got); }
  catch (err) { if (trackOpen === id) trackShown = { id, problem: err.message }; }
  if (view === "tracks") render();
}
function fitTrack(t) {
  const all = t.line ? t.line.coordinates.flat() : [];
  if (!all.length) return;
  const lon = all.map(c => c[0]), lat = all.map(c => c[1]);
  map.fitBounds([[Math.min(...lon), Math.min(...lat)], [Math.max(...lon), Math.max(...lat)]], { padding: 60, maxZoom: 15, animate: !calm });
}
function openTrack(id) { visit({ view: "tracks", track: id, route: null, site: null, entry: null, report: null }); }
// A change of yours to a track: made, then the area's tracks and the track open fetched anew.
async function trackChange(request) {
  problem = null;
  try { const got = await request(); if (got && got.id === trackOpen) trackShown = got; } catch (err) { problem = err.message; }
  if (trackOpen && (!trackShown || trackShown.id !== trackOpen || !trackShown.line)) trackShown = null;
  await loadTracks();
  if (trackOpen && !trackShown) fetchTrack(trackOpen);
}
function undoTrack() {
  if (!trackUndo) return;
  const txid = trackUndo.txid;
  trackUndo = null;
  trackChange(async () => { await send("POST", "tracks/undo", { txid }); trackShown = null; });
}

// GPX files sent from the page as they are: each its own request, so that one that fails does not stop the rest.
const trackFiles = list => [...list].filter(f => /\.gpx$/i.test(f.name) || /gpx/.test(f.type));
async function addTracks(files) {
  const told = { added: 0, again: 0, failed: [] };
  trackBusy = { done: 0, of: files.length };
  render();
  for (const f of files) {
    const url = new URL("tracks", API);
    url.searchParams.set("area", area);
    url.searchParams.set("filename", f.name);
    try {
      const r = await fetch(url, { method: "POST", headers: { ...THROUGH, "Content-Type": "application/gpx+xml" }, body: f });
      if (!r.ok) { let said = `${r.status}`; try { said = (await r.json()).detail; } catch {} told.failed.push(`${f.name}: ${said}`); }
      else { const t = await r.json(); if (t.again) told.again++; else told.added++; }
    } catch (err) { told.failed.push(`${f.name}: ${err.message}`); }
    trackBusy.done++;
    if (view === "tracks") render();
  }
  trackBusy = null; trackReport = told;
  await loadTracks();
}

// The stretches of the area's routes that lie away from where two tracks or more agree that the way goes: asked for
// when the tracks are looked at (it takes the service some seconds for an area with many tracks), and anew when the
// tracks or the season are others.
function tracksAway() {
  const key = `${area}|${season}|${(tracksAll || []).length}`;
  if (!tracksOff || tracksOff.key !== key) {
    tracksOff = { key, list: null };
    get("tracks/off", { area, season }).then(list => { if (tracksOff.key === key) { tracksOff.list = list; if (view === "tracks" && !trackOpen) render(); } })
      .catch(() => { if (tracksOff.key === key) { tracksOff.list = []; } });
  }
  const list = tracksOff.list;
  if (!list) return [el("h2", { class: "next" }, tx("The routes against the tracks")), el("div", { class: "sub" }, tx("Looking for stretches that lie away from the tracks…"))];
  if (!list.length) return (tracksAll || []).length > 1 ? [el("h2", { class: "next" }, tx("The routes against the tracks")),
    el("div", { class: "sub" }, tx("No stretch lies more than 15 m from where two tracks agree that the way goes, for 100 m or more."))] : [];
  return [el("h2", { class: "next" }, tx("The routes against the tracks")),
    el("div", { class: "sub", style: "margin-bottom:6px" }, tx("Stretches that lie more than 15 m from where two tracks or more agree that the way goes, for 100 m or more. A track is where somebody walked that day: it shows where to look, not where the path is.")),
    el("ul", { class: "away" }, ...list.map(x => el("li", { class: "hit", tabindex: 0, title: tx("Show it on the map"), onclick: () => go([x.lon, x.lat], 15), onkeydown: enter(() => go([x.lon, x.lat], 15)) },
      el("span", { class: "grow" }, el("span", { class: "said" }, x.routes.map(r => r.code).join(", ")),
        el("span", { class: "sub" }, tx` ${x.off_m} m of its ${x.length_m < 1000 ? `${x.length_m} m` : km(x.length_m / 1000)} lie ${x.away_m} m from ${x.tracks} tracks`)),
      x.routes.length ? el("a", { class: "far", href: `/ruter?yours=${x.routes[0].id}`, title: tx("Open the route in the route editor"), onclick: e => e.stopPropagation() }, tx("Fix it")) : "")))];
}
function renderTracks() {
  if (trackOpen) { renderTrack(); return; }
  const back = el("div", { class: "backbar" }, el("button", { class: "btn", onclick: () => visit({ area: null, route: null, site: null, entry: null }) }, tx("‹ Areas")));
  const every = tracksAll || [], all = every.filter(freshTrack), R = trackReport;
  let drop = "";
  if (mayAddTracks()) {
    const pick = el("input", { type: "file", accept: ".gpx,application/gpx+xml", multiple: "", hidden: "", onchange: e => { const f = trackFiles(e.target.files); if (f.length) addTracks(f); } });
    drop = el("div", { class: "photo-drop", ondragover: e => { e.preventDefault(); e.currentTarget.classList.add("over"); }, ondragleave: e => e.currentTarget.classList.remove("over"),
        ondrop: e => { e.preventDefault(); e.currentTarget.classList.remove("over"); const f = trackFiles(e.dataTransfer.files); if (f.length) addTracks(f); } },
      pick,
      el("div", {}, trackBusy ? tx`Adding tracks: ${trackBusy.done} of ${trackBusy.of} done…` : tx("Drop GPX files here, or")),
      trackBusy ? el("progress", { max: trackBusy.of, value: trackBusy.done, style: "width:100%" }) : el("div", { class: "actions", style: "justify-content:center" },
        el("button", { class: "btn main", type: "button", onclick: () => pick.click() }, tx("Choose GPX files"))),
      el("div", { class: "sub" }, tx("Each is kept as it came, and cleaned: jumps and stops taken out. The same file is never kept twice. Up to 30 MB each.")));
  }
  const T = trackCompared, pct = r => `${Math.abs(Math.round((r - 1) * 100))} % ${r >= 1 ? tx("longer") : tx("shorter")}`;
  panel.replaceChildren(back,
    el("h2", { class: "area" }, tx`Tracks in ${area}`),
    el("div", { class: "sub", style: "margin-bottom:8px" }, tx("GPX tracks walked on the routes here, to compare a route with. Only those who are signed in see them.")),
    T && T.tracks ? el("div", { class: "said compared", style: "margin:6px 0 10px" },
      tx`Over ${T.tracks === 1 ? tx("the one track") : tx`${T.tracks} tracks`} checked (${km(T.metres / 1000)}), walking took ${lasting(T.walking_min * 60)}: ${pct(T.against_rule)} than Naismith's rule says (${lasting(T.naismith_min * 60)})`
        + (T.tracks > 1 ? tx`, from ${pct(T.against_rule_least)} to ${pct(T.against_rule_most)} track by track` : "") + ". "
        + (T.device_against_model ? tx`The devices climbed ${Math.round(T.device_up_m).toLocaleString(NUMBERS)} m where the height model says ${Math.round(T.model_up_m).toLocaleString(NUMBERS)} m along the same ways.` : "")) : "",
    drop,
    every.length ? ageChoice() : "",
    all.length < every.length ? el("div", { class: "sub" }, tx`${every.length - all.length} older are not shown, here or on the map.`) : "",
    R ? el("div", { class: R.failed.length ? "error" : "said", role: "status", style: "margin:8px 0" },
      [R.added && tx`${many(R.added, "track", "tracks")} added`, R.again && tx`${many(R.again, "was", "were")} here already`, R.failed.length && tx`${R.failed.length} not added`].filter(Boolean).join("; ") + ".",
      ...R.failed.map(f => el("div", { class: "sub" }, f))) : "",
    all.length ? el("ul", { style: "margin-top:8px" }, ...all.map(t => el("li", { class: "hit track", tabindex: 0, onclick: () => openTrack(t.id), onkeydown: enter(() => openTrack(t.id)) },
      el("span", { class: "grow" }, el("span", { class: "said clip" }, t.name),
        el("span", { class: "sub" }, ` ${[walkedOn(t) || (t.origin.startsWith("v1:") ? tx("from v1, a line alone") : tx("no times")), t.moving_s ? tx`${lasting(t.moving_s)} walking` : null, tx`added by ${t.made_by}`].filter(Boolean).join(", ")}`)),
      el("span", { class: "far" }, t.length_m === null ? "" : km(t.length_m / 1000)))))
      : el("div", { class: "sub" }, tracksAll ? tx("None yet.") : tx("Loading…")),
    ...(tracksAll && tracksFor === area ? tracksAway() : []));
}
function renderTrack() {
  const listed = (tracksAll || []).find(x => x.id === trackOpen);
  if (!trackShown || trackShown.id !== trackOpen) { trackShown = { id: trackOpen }; fetchTrack(trackOpen); }
  const t = trackShown.name ? trackShown : listed;
  const back = el("div", { class: "backbar" }, el("button", { class: "btn", onclick: () => visit({ track: null }) }, tx`‹ Tracks in ${area.toUpperCase()}`));
  const told = problem ? el("div", { class: "error", role: "alert" }, problem) : "";
  if (!t) { panel.replaceChildren(back, trackShown.problem ? el("div", { class: "error" }, tx`Could not get the track: ${trackShown.problem}`) : el("div", { class: "sub" }, tx("Loading…"))); return; }
  const can = mayAddTracks(), c = t.cleaned || {}, fact = (name, ...said) => [el("dt", {}, name), el("dd", {}, ...said)];
  const name = trackRenaming && can ? el("form", { class: "rename", onsubmit: e => { e.preventDefault(); const v = e.target.querySelector("input").value.trim(); trackRenaming = false;
      if (v && v !== t.name) trackChange(() => send("PATCH", `tracks/${t.id}`, { name: v }).then(got => { trackShown = { ...trackShown, name: got.name }; return null; })); else render(); } },
    el("input", { type: "text", value: t.name, maxlength: 200, "aria-label": tx("What the track is called") }), el("button", { class: "btn main" }, tx("Keep")))
    : el("h2", {}, t.name);
  const cleaned = [c.jumps && (c.jumps === 1 ? tx("1 point that jumped away was taken out") : tx`${c.jumps} points that jumped away were taken out`),
    c.stops && tx`${many(c.stops, "stop", "stops")} of two minutes or more (${lasting(c.stopped_s)} in all) made one point each`,
    c.rides && tx`${c.rides === 1 ? tx("a ride") : tx`${c.rides} rides`} faster than one walks (${km(c.ride_m / 1000)}: a car, a boat, a lift) left out`,
    c.gaps && tx`cut in two where the device was off (${c.gaps})`, c.short && tx("a bit too short to be a part left out")].filter(Boolean);
  const cuts = trackShown.cuts || [];
  panel.replaceChildren(back, told, name,
    el("dl", { class: "facts" },
      ...fact(tx("Walked"), t.started_at ? `${walkedOn(t)}, ${clock(t.started_at)}–${clock(t.ended_at)}` : t.origin.startsWith("v1:") ? tx("From v1: a line alone, with no times or heights") : tx("The file has no times")),
      ...fact(tx("Length"), t.length_m === null ? tx("not worked out yet") : `${km(t.length_m / 1000)}${t.parts > 1 ? tx`, in ${t.parts} parts` : ""}`),
      ...(t.has_time && t.total_s !== null ? fact(tx("Time"), tx`${lasting(t.total_s)} in all, ${lasting(t.moving_s)} walking`) : []),
      ...(t.has_height && t.up_m !== null ? fact(tx("Climb"), tx`${Math.round(t.up_m).toLocaleString(NUMBERS)} m up, ${Math.round(t.down_m).toLocaleString(NUMBERS)} m down, from ${Math.round(t.low_m).toLocaleString(NUMBERS)} to ${Math.round(t.high_m).toLocaleString(NUMBERS)} m`,
        el("div", { class: "sub" }, tx("By the device's own heights"))) : []),
      ...fact(tx("Added"), tx`${whenSaid(t.made_at)} by ${t.made_by}`)),
    el("div", { class: "sub" }, cleaned.length ? tx`Cleaned: ${cleaned.join("; ")}. The track as it came is the dashed line.` : tx("Nothing was taken out in cleaning.")),
    ...checkedSaid(t, can),
    ...(season === "winter" ? trackStaking(t) : []),
    cuts.length ? el("h2", { class: "next" }, tx("Cut out by hand")) : "",
    cuts.length ? el("ul", {}, ...cuts.map(x => el("li", { class: "cut" },
      el("span", { class: "grow" }, tx`From ${kmOf(x.from_m)} to ${kmOf(x.to_m)} km of the track as it came (${km((x.to_m - x.from_m) / 1000)})`),
      can ? el("button", { class: "btn quiet", onclick: () => trackChange(() => send("DELETE", `tracks/${t.id}/cuts/${x.n}`)) }, tx("Put it back")) : ""))) : "",
    el("div", { class: "actions" },
      can ? el("button", { class: "btn", title: tx("A detour, or the drive home: click where it begins and where it ends"), onclick: cutTrack }, tx("Cut out a part")) : "",
      can ? el("button", { class: "btn", onclick: () => { trackRenaming = true; render(); } }, tx("Rename")) : "",
      t.has_file ? el("a", { class: "btn", href: new URL(`tracks/${t.id}/gpx`, API).href }, tx("The file as it came")) : "",
      el("a", { class: "btn", href: new URL(`tracks/${t.id}/gpx?cleaned=true`, API).href }, tx("Cleaned, as GPX")),
      can ? el("button", { class: "btn quiet", title: tx("Undo brings it back"), onclick: () => { if (confirm(tx("Take this track away? Undo brings it back."))) trackChange(async () => { await send("DELETE", `tracks/${t.id}`); visit({ track: null }); }); } }, tx("Take it away")) : ""));
  if (trackRenaming) panel.querySelector("form.rename input").focus();
}
// The track against Kartverket's height model along the same way, and the time Naismith's rule gives against the
// time walking: checked at night, or at once by a button.
function checkedSaid(t, can) {
  if (!t.has_time || !t.has_height) return [];
  const c = t.checked, head = el("h2", { class: "next" }, tx("Against Naismith's rule and the height model"));
  if (!c) return [head, el("div", { class: "sub" }, trackChecking ? tx("Asking Kartverket's height service along the track…") : tx("Not checked yet: tracks are checked at night.")),
    can && !trackChecking ? el("div", { class: "actions" }, el("button", { class: "btn", onclick: async () => {
      trackChecking = true; render();
      await trackChange(() => send("POST", `tracks/${t.id}/check`));
      trackChecking = false; render();
    } }, tx("Check it now"))) : ""];
  const r = c.against_rule, fact = (name, ...said) => [el("dt", {}, name), el("dd", {}, ...said)];
  return [head, el("dl", { class: "facts" },
    ...fact("Naismith", tx`${lasting(c.naismith_min * 60)} for this way; walking took ${lasting(c.walking_min * 60)}`,
      r ? el("div", { class: "sub" }, tx`${Math.abs(Math.round((r - 1) * 100))} % ${r >= 1 ? tx("longer") : tx("shorter")} than the rule, which counts ${km(c.metres / 1000)}, ${c.model_up_m.toLocaleString(NUMBERS)} m up by the height model${c.steep_down_m ? tx` and ${c.steep_down_m} m down steeply` : ""}`) : ""),
    ...fact(tx("Climb"), tx`${c.device_up_m.toLocaleString(NUMBERS)} m by the device, ${c.model_up_m.toLocaleString(NUMBERS)} m by the height model`,
      el("div", { class: "sub" }, tx`The device's heights lie ${Math.abs(c.device_above_m)} m ${c.device_above_m >= 0 ? tx("above") : tx("below")} the model's on the whole, give or take ${c.device_spread_m} m`)),
    ...(c.ice_points ? fact(tx("Ice"), tx`${c.ice_points * 10} m or so over snow and ice that lies all year`) : []))];
}
// A part to cut out: where it begins, then where it ends, clicked on the track.
function cutTrack() {
  placing = { trackCut: true, from: null };
  map.getCanvas().style.cursor = "crosshair";
  hint.hidden = false;
  hint.replaceChildren(tx("Click on the track where the part to cut out begins."), el("button", { class: "btn", onclick: () => { stopPlacing(); drawTracks(); } }, tx("Cancel")));
}
function placedTrackCut(e) {
  const at = [e.lngLat.lng, e.lngLat.lat];
  if (!placing.from) {
    placing.from = at;
    hint.replaceChildren(tx("And where it ends."), el("button", { class: "btn", onclick: () => { stopPlacing(); drawTracks(); } }, tx("Cancel")));
    drawTracks();
    return;
  }
  const from = placing.from, id = trackOpen;
  stopPlacing();
  trackChange(() => send("POST", `tracks/${id}/cuts`, { from_point: from, to_point: at }));
}

function drawTracks() {
  whenLoaded(() => {
    if (!map.getLayer("tracks")) return;
    // The area's tracks in whatever part of the page, where the switch says so; the one open, with what cleaning
    // took out and its stops, among the tracks only, whatever the switch says.
    const here = hasTracks() && Boolean(area), on = here && tracksShown && tracksFor === area, lens = here && view === "tracks" && tracksFor === area;
    const shown = lens && trackOpen && trackShown && trackShown.id === trackOpen && trackShown.line;
    trackControl.box.hidden = !here;
    trackSwitch.setAttribute("aria-pressed", String(tracksShown));
    trackSwitch.title = tracksShown ? tx("Hide the GPX tracks on the map") : tx("Show the GPX tracks on the map");
    trackSwitch.setAttribute("aria-label", trackSwitch.title);
    map.setLayoutProperty("tracks", "visibility", on ? "visible" : "none");
    for (const id of ["track-came", "track-open", "track-stops"]) map.setLayoutProperty(id, "visibility", lens ? "visible" : "none");
    const kept = new Set((tracksAll || []).filter(freshTrack).map(t => t.id));
    map.getSource("tracks").setData(on && trackLines ? { type: "FeatureCollection", features: trackLines.features.filter(f => kept.has(f.properties.id)).map(f => ({ ...f, properties: { ...f.properties, open: Boolean(shown) && f.properties.id === trackOpen } })) } : empty);
    map.getSource("track-open").setData(shown ? { type: "Feature", properties: {}, geometry: trackShown.line } : empty);
    map.getSource("track-came").setData(shown && trackShown.came ? { type: "Feature", properties: {}, geometry: trackShown.came } : empty);
    map.getSource("track-stops").setData(shown ? { type: "FeatureCollection", features: trackShown.stops.map(s => ({ type: "Feature", properties: { s: s.s, at: s.at }, geometry: { type: "Point", coordinates: [s.lon, s.lat] } })) } : empty);
    map.getSource("track-pick").setData(placing && placing.trackCut && placing.from ? { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: placing.from } } : empty);
  });
}
