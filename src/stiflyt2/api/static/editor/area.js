// The area chosen: on the map, its routes and to-do list, the folds that take long to work out, its GPX tracks.
"use strict";
// The area that was chosen, on the map: around its routes of yours and the spots its routes end at.
let areaSpots = null;
function showArea() {
  const area = (areaSelect.value || "").toLowerCase(), spots = [];
  if (!area) return;
  const known = ownedAreas.find(a => a.area === area);
  if (known && known.bbox) spots.push([known.bbox[0], known.bbox[1]], [known.bbox[2], known.bbox[3]]);
  for (const a of (areaSpots && areaSpots.area === area && areaSpots.found) || []) if (Number.isFinite(a.lon) && Number.isFinite(a.lat)) spots.push([a.lon, a.lat]);      // where its routes end, yours or not
  if (!spots.length) return;
  const lon = spots.map(p => p[0]), lat = spots.map(p => p[1]);
  map.fitBounds([[Math.min(...lon), Math.min(...lat)], [Math.max(...lon), Math.max(...lat)]], { padding: 50, maxZoom: 13, animate: !calm });
}
// After a change to a route or place the area's numbers and to-do list are stale: work them out again, a moment later.
let areaTimer = null, areaSeq = 0, areaFilter = "all";
let areaGot = null;         // the area as it was last fetched: { area, got: [anchors, report] }
// The area's folds that take long to work out (proposals, odd things, corrections, numbers), as last fetched:
// { key: "area|season", proposals: { found, stale }, ... }. After a change only the folds that are open are asked
// for anew; one that is shut is shown as it was, and asked for when it is opened.
let areaParts = null;
let othersToo = false;      // list the routes of an area that the chosen maintainer does not look after, too
let mappedSeen = null;    // the area's routes compared with the mapped paths: { area, found }. Kept, since it takes a while.
function refreshArea() {
  if (!areaSelect.value) return;
  clearTimeout(areaTimer);
  areaTimer = setTimeout(() => loadArea(true), 1200);
}
// The area's GPX tracks (the feature `tracks`), under your routes: asked for when the area is chosen, apart from the
// rest of what is worked out about it, which takes longer and is often asked for anew before it has come. With no
// area chosen (a route opened straight from the front page), the tracks of the area the open route is of.
let gpxFor = null, gpxOf = "";
function loadGpx(anew) {
  const area = (areaSelect.value || gpxOf).toLowerCase(), wanted = `${area}|${season}`;
  if (!/^[a-z]{3}$/.test(area) || !myFeatures.includes("tracks") || (!anew && gpxFor === wanted)) return;
  gpxFor = wanted;
  get("tracks.geojson", { area, season })
    .then(drawn => { if (gpxFor === wanted) whenStyled(() => map.getSource("gpx").setData(drawn)); }).catch(() => { if (gpxFor === wanted) gpxFor = null; });
}
async function loadArea(quiet, again) {      // again: what was fetched last is shown anew, as when only what is listed of it changes
  const seq = ++areaSeq;
  const folded = s => s.textContent.replace(/\(\d+\).*/, "").trim();
  const wasOpen = quiet ? new Set([...areaRoutes.querySelectorAll("details[open] > summary")].map(folded)) : null;
  if (!quiet) {
    areaRoutes.replaceChildren();
    whenStyled(() => map.getSource("findings").setData({ type: "FeatureCollection", features: [] }));
  }
  if (!areaSelect.value) return;
  if (!quiet) areaRoutes.append(el("li", { class: "empty" }, tx("Working out where the area stands…")));
  try {
    const area = areaSelect.value;
    loadGpx(!quiet);
    loadLayers(!quiet, quiet && !again);
    loadHutList(EDITOR && myFeatures.includes("huts") ? area.toLowerCase() : null);
    loadUnnumbered(myFeatures.includes("unnumbered") && season === "summer" ? { area: area.toLowerCase() } : null);
    const [anchors, report] = again && areaGot && areaGot.area === area ? areaGot.got : await Promise.all([get("anchors", { area }), get(`areas/${area}/report`, { season })]);
    areaGot = { area, got: [anchors, report] };
    areaSpots = { area: area.toLowerCase(), found: anchors };
    if (areaSelect.value !== area || seq !== areaSeq) return;
    const reload = () => loadArea(false);
    // The folds open now: those open before, and one opened since whose stale content is being asked for anew.
    const opened = new Set(wasOpen || []);
    if (!areaParts || areaParts.key !== `${area}|${season}`) areaParts = { key: `${area}|${season}` };
    // A fold's content. What was fetched last is shown at once, till the new comes. It is asked for anew when the
    // area is loaded, and after a change if the fold is open; if it is shut, when it is opened. When only the list
    // changed (again), not at all. A fold left empty (no proposals) stays so till the area is loaded anew.
    const part = (name, title, box, ask, show, failed) => {
      const fetch = () => ask().then(found => {
        if (seq !== areaSeq) return;
        areaParts[name] = { found, stale: false };
        show(found);
      }).catch(err => { if (seq === areaSeq) failed(err); });
      const had = areaParts[name];
      if (had) show(had.found);
      if (!had || !quiet || (!again && opened.has(title))) return fetch();
      if (!again) had.stale = true;
      if (!had.stale) return;
      const anew = e => {
        if (!e.target.open || e.target.parentElement !== box) return;
        box.removeEventListener("toggle", anew, true);
        if (areaParts[name] !== had || seq !== areaSeq) return;
        opened.add(title);
        fetch();
      };
      box.addEventListener("toggle", anew, true);
    };
    const open = i => i.about === "network" ? showFinding(i) : i.about === "route" ? openOwnedRoute(i.id) : i.about === "place" ? openPlace(i.id) : selectRoute(i.id);
    const R = report.routes, L = report.length, N = report.network, items = report.items;
    whenStyled(() => map.getSource("findings").setData({ type: "FeatureCollection", features: items.filter(i => i.about === "network" && !i.whole).map(i => (
      { type: "Feature", geometry: { type: "Point", coordinates: [i.lon, i.lat] }, properties: { label: i.label, text: i.text, problem: i.problem, key: i.key, kind: i.kind } })) }));
    const facts = R.yours ? el("dl", {},
      el("dt", {}, tx("Yours")), el("dd", {}, tx`${R.yours} of ${R.candidates} routes, ${R.reviewed} done`),
      el("dt", {}, tx("On foot")), el("dd", {}, tx`${km(L.routes_on_foot_m / 1000)} of route over ${km(L.on_foot_m / 1000)} of ground`),
      L.water_m ? el("dt", {}, tx("Over water")) : "", L.water_m ? el("dd", {}, km(L.water_m / 1000)) : "",
      L.glacier_m ? el("dt", {}, tx("Over glacier")) : "", L.glacier_m ? el("dd", {}, km(L.glacier_m / 1000)) : "",
      el("dt", {}, tx("Not marked")), el("dd", {}, (L.unmarked_m ? km(L.unmarked_m / 1000) : tx("none")) + (L.marking_unknown_m ? tx`, ${km(L.marking_unknown_m / 1000)} not known` : "")),
      el("dt", {}, tx("Maintained by")), el("dd", {}, ...report.maintainers.filter(m => m.metres >= 50).flatMap((m, i) => [i ? el("br") : "", whoLink(m.name), `, ${km(m.metres / 1000).replace(" ", "\u00a0")}`])),
      el("dt", {}, tx("Places")), el("dd", {}, tx`${report.places.places}, ${report.places.reviewed} reviewed`),
      el("dt", {}, tx("Network")), el("dd", {}, N.parts === 1 ? tx("Hangs together as one") : tx`In ${N.parts} parts that are not joined; the largest holds ${Math.round(N.largest_share * 100)} % of the length`))
      : el("div", { class: "sub" }, tx("None of this area's routes are yours yet."));

    // Every route of the area in one list, with where it stands. This is what a person works from.
    const statusOf = r => r.discontinued ? "disc" : r.withdrawn ? "gone" : r.kind === "candidate" ? "new" : r.done ? "done" : r.problems.length ? "work" : "check";
    const STATUS = { work: [tx("Needs work"), "tag"], check: [tx("To check"), "tag ok"], done: [txAs("Done", "a route"), "tag yours"], "new": [tx("Not yours yet"), "tag none"], gone: [tx("Withdrawn"), "tag none"], disc: [tx("Discontinued"), "tag none"] };
    // Whose routes: with a maintainer chosen at the top, only the routes that maintainer is said to look after
    // (on the route, or on a stretch of it). The others are a click away.
    const whose = whoSelect.value, theirs = r => !whose || othersToo || looksAfter(r, whose);
    const hidden = whose ? report.all.filter(r => !looksAfter(r, whose)).length : 0;
    // Clean lines not made yours yet, of the maintainer chosen: what the button makes yours.
    const clean = report.all.filter(r => r.kind === "candidate" && !r.withdrawn && /^One clean line/.test(r.problems[0] || "") && (!whose || looksAfter(r, whose))).length;
    const all = report.all.filter(theirs), counts = { all: all.length, work: 0, check: 0, done: 0, "new": 0, gone: 0, disc: 0 };
    for (const r of all) counts[statusOf(r)] += 1;
    if (areaFilter !== "all" && !counts[areaFilter]) areaFilter = "all";
    const openRow = r => r.kind === "yours" ? openOwnedRoute(r.id, true) : selectRoute(r.id);
    const list = el("ul", { id: "routelist" });
    const showRows = () => list.replaceChildren(...all.filter(r => areaFilter === "all" || statusOf(r) === areaFilter).map(r => {
      const [word, cls] = STATUS[statusOf(r)], more = r.problems.length > 1 ? tx`, and ${r.problems.length - 1} more` : "";
      return el("li", { class: "hit" + (String(r.id) === String(lastOpen) && document.getElementById("bylist").hidden === false ? " last" : ""), "data-route": r.id, tabindex: 0,
          title: [r.name, r.manual && tx`Put on the manual list: ${r.manual}`, r.unpublished && tx`Not published: ${r.unpublished}`, ...r.problems].filter(Boolean).join("\n"), onclick: () => openRow(r), onkeydown: k => { if (k.key === "Enter") openRow(r); } },
        el("span", { class: "code" }, r.code),
        el("span", { class: "grow" }, r.name || "", r.problems.length && (!r.done || r.discontinued) ? el("span", { class: "sub" }, `${r.name ? " " : ""}${r.problems[0]}${more}`) : ""),
        r.manual ? el("span", { class: "tag manual", title: r.manual }, tx("manual")) : "",
        r.unpublished ? el("span", { class: "tag none", title: tx`Not published: ${r.unpublished}` }, tx("Not published")) : "",
        r.kind === "yours" && r.dnt === "bare" ? el("span", { class: "tag", title: tx("Turrutebasen said only “DNT” as its maintainer, and it meets other associations’ routes, or its own stretches name another association: is it DNT Oslo og omegn’s? If not, withdraw it.") }, tx("Whose?")) : "",
        el("span", { class: cls }, word));
    }));
    const filter = el("div", { class: "filter", role: "group", "aria-label": tx("Which routes to list") },
      ...[["all", tx("All")], ["work", tx("Need work")], ["check", tx("To check")], ["done", txAs("Done", "a route")], ["new", tx("Not yours yet")], ["disc", tx("Discontinued")], ["gone", tx("Withdrawn")]].filter(([k]) => k === "all" || counts[k]).map(([k, word]) =>
        el("button", { "aria-pressed": String(areaFilter === k), onclick: e => { areaFilter = k; for (const b of filter.children) b.setAttribute("aria-pressed", String(b === e.currentTarget)); showRows(); } }, `${word} ${counts[k]}`)));
    showRows();
    // What map data is loaded for the area, source by source: paths and roads to lay routes on, OpenStreetMap to compare with.
    const M = report.map_data, towns = M.roads.municipalities, lacking = towns.filter(m => !m.loaded);
    const day = t => t ? new Date(t).toLocaleDateString(DATES, { day: "numeric", month: "short" }) : null;
    const cover = v => v.share >= 0.999 ? tx("the whole area") : v.share <= 0.001 ? tx("nothing yet") : tx`${Math.round(v.share * 100)} % of the area`;
    const state = (complete, none) => el("span", { class: complete ? "tag ok" : none ? "tag none" : "tag" }, complete ? tx("loaded") : none ? tx("not loaded") : tx("in part"));
    const whole = M.paths.share >= 0.999 && M.osm.share >= 0.999 && towns.length && !lacking.length;
    const mapData = el("details", { class: "how", style: "padding-top:8px", open: whole ? false : "" },
      el("summary", {}, whole ? tx("Map data: paths, roads and OpenStreetMap are loaded for the whole area") : tx("Map data: not everything is loaded for this area")),
      el("dl", { style: "grid-template-columns:auto auto 1fr;align-items:baseline;margin:0" },
        el("dt", {}, tx("Paths")), state(M.paths.share >= 0.999, M.paths.share <= 0.001),
        el("dd", { class: "sub" }, tx`FKB, Kartverket: ${cover(M.paths)}` + (M.paths.checked ? tx`, checked ${day(M.paths.checked)}` : "")),
        el("dt", {}, tx("Roads")), state(towns.length && !lacking.length, lacking.length === towns.length),
        el("dd", { class: "sub", title: towns.map(m => `${m.name}: ${m.loaded ? tx("loaded") : tx("not loaded")}`).join("\n") },
          tx`NVDB, Kartverket: ${towns.length - lacking.length} of ${towns.length} municipalities` + (lacking.length && lacking.length < towns.length ? tx`, not ${lacking.map(m => m.name).join(", ")}` : "")
          + (M.roads.checked ? tx`, checked ${day(M.roads.checked)}` : "")),
        ...(M.properties ? (P => [el("dt", {}, tx("Properties")), state(P.length && P.every(m => m.loaded), !P.some(m => m.loaded)),
          el("dd", { class: "sub", title: P.map(m => `${m.name}: ${m.loaded ? tx("loaded") : tx("not loaded")}`).join("\n") },
            tx`Property map, Kartverket: ${P.filter(m => m.loaded).length} of ${P.length} municipalities` + (M.properties.checked ? tx`, checked ${day(M.properties.checked)}` : "") + tx(". For who owns the ground"))])(M.properties.municipalities) : []),
        el("dt", {}, "OpenStreetMap"), state(M.osm.share >= 0.999, M.osm.share <= 0.001),
        el("dd", { class: "sub" }, `${cover(M.osm)}` + (M.osm.checked ? tx`, checked ${day(M.osm.checked)}` : "") + tx(". To compare with only"))),
      whole ? "" : el("div", { class: "sub", style: "margin-top:4px" }, tx("Routes can only be laid on paths and roads that are loaded. On the server, "),
        el("code", {}, `stiflyt2 import area ${area}`), tx(" fetches what is lacking.")));
    const routesBox = el("li", {}, mapData,
      el("div", { class: "sub", style: "padding-top:8px" }, counts.done === all.length ? tx("Every route here is done.") : tx`${counts.done} of ${all.length} routes are done. Open one to change it on the map; say “Done” when it is right.`),
      hidden ? el("div", { class: "sub", style: "padding-top:4px" }, othersToo ? (hidden === 1 ? tx`1 of them is not maintained by ${whose.replace(/^.*\| /, "")}. ` : tx`${hidden} of them are not maintained by ${whose.replace(/^.*\| /, "")}. `)
          : hidden === 1 ? tx`1 more route here is not maintained by ${whose.replace(/^.*\| /, "")}, and is not listed. ` : tx`${hidden} more routes here are not maintained by ${whose.replace(/^.*\| /, "")}, and are not listed. `,
        el("button", { class: "link", onclick: () => { othersToo = !othersToo; loadArea(true, true); } }, othersToo ? tx("Leave them out") : tx("List them too"))) : "",
      filter, list,
      LINES ? el("div", { class: "actions" },
        el("button", { class: "btn", title: tx("Click where it starts and where it goes: it is laid along the shortest way over your stretches and Turrutebasen's"), onclick: () => startRouting() }, tx("New route between points")),
        clean ? el("button", { class: "btn main", title: whose ? tx`Only the routes ${whose.replace(/^.*\| /, "")} looks after, and the huts and parking places where they end` : tx("Every association's, and the huts and parking places where they end"), onclick: async e => {
          e.target.disabled = true; e.target.textContent = tx("Making them yours…");
          const of = whose ? `?maintainer=${encodeURIComponent(whose)}` : "";
          try { await send("POST", `areas/${area}/places${of}`); await send("POST", `areas/${area}/routes${of}`); await refreshOwned(); refreshEditing(); reload(); }
          catch (err) { e.target.replaceWith(el("div", { class: "error" }, tx`Not made: ${err.message}`)); }
        } }, clean === 1 ? tx("Make the clean line yours") : tx`Make the ${clean} clean lines yours`) : "") : "");
    // What is not about one route: where the network is not joined, and ends at no place.
    const row = i => el("li", { class: "hit", tabindex: 0, onclick: () => open(i), onkeydown: k => { if (k.key === "Enter") open(i); } },
      el("span", { class: "code" }, i.label), el("span", { class: "grow", title: i.text }, i.text));
    const loose = items.filter(i => i.about === "network"), spots = items.filter(i => i.about === "place");
    const findings = loose.length || report.accepted.length ? el("li", {}, el("details", {},
      el("summary", {}, tx`Findings in the network (${loose.length})`),
      el("div", { class: "sub" }, tx("Spots where the network is not joined, and ends at no place: each is an orange ring on the map. A route that stands apart from the rest as a whole has no ring. Click one to see it, or to say that it is right as it is.")),
      el("ul", {}, ...loose.map(row)),
      report.accepted.length ? el("details", {}, el("summary", { style: "font-weight:500" }, tx`Looked at and right as they are (${report.accepted.length})`),
        el("ul", {}, ...report.accepted.map(i => el("li", { class: "hit", tabindex: 0, onclick: () => showFinding({ ...i, accepted: true }), onkeydown: k => { if (k.key === "Enter") showFinding({ ...i, accepted: true }); } },
          el("span", { class: "code" }, i.label), el("span", { class: "grow", title: i.text }, i.text))))) : "")) : "";
    // Repairs simple enough to approve at a glance, each tried out by the server before it is offered.
    const KINDS = { loop: tx("A few metres that go nowhere"), double: tx("Two stretches between the same two junctions"), twig: tx("Short extra ends"), gap: tx("Pieces lying close"),
                    reach: tx("One stretch short of where the routes meet"), arrival: tx("Ends beside a place, not yet one of its arrival points"),
                    passed: tx("Arrival points of a place that routes only pass"),
                    place: tx("Ends and glacier edges where something has a name, and no place yet"), snap: tx("Stretches along a road or track") };
    // Every route against the mapped paths and roads. Worked out when the fold is opened: it takes a while.
    const beside = el("div", {});
    const afterLaying = async note => {
      await refreshOwned(); refreshEditing();
      if (openRoute) await reloadOpen(note); else loadArea(true);
    };
    const showMapped = found => {
      const share = found.was_m ? Math.round(100 * found.beside_m / found.was_m) : 0;
      const open = found.routes.filter(r => !r.done);
      const row = r => el("li", { class: "hit", tabindex: 0, title: tx("Open the route: its panel shows the line it would be"), onclick: () => openOwnedRoute(r.id),
          onkeydown: k => { if (k.key === "Enter") openOwnedRoute(r.id); } },
        el("span", { class: "code" }, r.code),
        el("span", { class: "grow", style: "white-space:normal" },
          tx`${Math.round(100 * r.beside_m / r.was_m)} % beside a mapped line. ${km(r.was_m / 1000)} becomes ${km(r.length_m / 1000)}; ${r.stretches === 1 ? tx("one stretch") : tx`${r.stretches} stretches`}, ${Math.round(r.moves_m)} m at most`
            + (r.between_m ? tx`. ${km(r.between_m / 1000)} of it lies further off, between parts beside a path, and takes the path there` : ""),
          r.done ? el("span", { class: "tag yours", style: "margin-left:6px" }, tx("done")) : ""),
        LINES ? el("button", { class: "btn quiet", onclick: async e => {
          e.stopPropagation(); e.target.disabled = true; e.target.textContent = tx("Doing it…");
          try {
            const now = await get(`owned/routes/${r.id}`);
            const did = await send("POST", `owned/routes/${r.id}/mapped`, { version: now.version });
            mappedSeen.found.routes = mappedSeen.found.routes.filter(x => x.id !== r.id);
            await afterLaying(tx`${r.code} laid on the mapped paths and roads beside it: ${km(did.length_m / 1000)}, from ${km(did.was_m / 1000)}.`);
          } catch (err) { e.target.replaceWith(el("span", { class: "error" }, tx`Not done: ${err.message}`)); }
        } }, tx("Lay it on them")) : "");
      beside.replaceChildren(
        el("div", { class: "sub" }, tx`${share} % of the ${km(found.was_m / 1000)} of route here has a mapped path or road beside it. `,
          found.routes.length ? tx`${found.routes.length} of ${found.compared} routes would change if laid on them. Where nothing is mapped beside a route, its line stays.`
                              : tx("Every route lies on them wherever they run beside it.")),
        el("div", { class: "actions" },
          LINES && open.length > 1 ? el("button", { class: "btn main", title: tx("One action, which Undo takes back. Stretches of routes you have said are done are left as they are. Only where a path or road runs beside a route: what lies further off, between such parts, is laid route by route, where the line is shown first."), onclick: async e => {
            e.target.disabled = true; e.target.textContent = tx("Laying them… this takes a while");
            try {
              const did = await send("POST", `areas/${area}/mapped?season=${season}`);
              mappedSeen = null;
              await afterLaying(tx`${did.routes} routes laid on the mapped paths and roads beside them: ${km(did.length_m / 1000)}, from ${km(did.was_m / 1000)}.`);
              if (!openRoute) alert(tx`${did.routes} routes laid on the mapped paths and roads beside them: ${km(did.length_m / 1000)}, from ${km(did.was_m / 1000)}.` + (did.left_done ? tx` ${did.left_done} routes that are done were left as they are.` : ""));
            } catch (err) { e.target.replaceWith(el("span", { class: "error" }, tx`Not done: ${err.message}`)); }
          } }, tx`Lay all ${open.length} that are not done on them`) : "",
          el("button", { class: "btn", onclick: () => compareMapped() }, tx("Compare again"))),
        el("ul", {}, ...found.routes.map(row)));
    };
    const compareMapped = async () => {
      beside.replaceChildren(el("div", { class: "sub" }, tx("Comparing every route here with the mapped paths and roads. This takes up to half a minute…")));
      try { const found = await get(`areas/${area}/mapped`, { season }); mappedSeen = { area, found }; if (seq === areaSeq) showMapped(found); }
      catch (err) { beside.replaceChildren(el("div", { class: "error" }, tx`Could not compare: ${err.message}`)); }
    };
    const againstMapped = el("li", {}, el("details", { ontoggle: e => {
        if (!e.target.open || beside.hasChildNodes()) return;
        if (mappedSeen && mappedSeen.area === area) showMapped(mappedSeen.found); else compareMapped();
      } }, el("summary", {}, tx("Against the mapped paths")), beside));
    const proposed = el("li", {});
    const approve = async (list, button) => {
      button.disabled = true; button.textContent = tx("Doing it…");
      try {
        const r = await send("POST", "proposals/approve", { actions: list.map(p => p.action) });
        whenStyled(() => map.getSource("draft").setData({ type: "FeatureCollection", features: [] }));
        closePopups();
        await refreshOwned(); refreshEditing();
        if (openRoute) await reloadOpen(tx`${many(r.done, "proposed repair", "proposed repairs")} carried out.`); else loadArea(true);
        if (r.failed.length) sayTop(tx`${r.failed.length} could not be carried out: ${r.failed[0].why}`);
      } catch (err) { button.replaceWith(el("span", { class: "error" }, tx`Not done: ${err.message}`)); }
    };
    const look = p => {
      whenStyled(() => map.getSource("draft").setData({ type: "FeatureCollection", features: p.geometry ? [{ type: "Feature", properties: {}, geometry: p.geometry }] : [] }));
      showFinding({ lon: p.lon, lat: p.lat, label: p.label, text: p.text });
    };
    part("proposals", tx("Proposed repairs"), proposed, () => get(`areas/${area}/proposals`, { season }), found => {
      const was = opened;
      if (!found.length) { proposed.replaceChildren(); return; }
      proposed.replaceChildren(el("details", { open: was.has(tx("Proposed repairs")) },
        el("summary", {}, tx`Proposed repairs (${found.length})`),
        el("div", { class: "sub" }, found.length ? tx("Each has been tried and leaves the route as one line, or the stretch on the mapped road. Look at one by clicking it; approve it, or open the route and do it your way.")
          : tx("Nothing simple enough to propose. What is left is in the to-do list.")),
        ...Object.keys(KINDS).map(kind => {
          const of = found.filter(p => p.kind === kind);
          return of.length ? el("details", { open: was.has(KINDS[kind]) },
            el("summary", { style: "font-weight:500" }, `${KINDS[kind]} (${of.length})`),
            LINES && of.length > 1 ? el("div", { class: "actions" }, el("button", { class: "btn main", onclick: e => approve(of, e.target) }, tx`Approve all ${of.length}`)) : "",
            el("ul", {}, ...of.map(p => el("li", { class: "hit", tabindex: 0, title: p.text, onclick: () => look(p), onkeydown: k => { if (k.key === "Enter") look(p); } },
              el("span", { class: "grow", style: "white-space:normal" }, p.text),
              LINES ? el("button", { class: "btn quiet", onclick: e => { e.stopPropagation(); approve([p], e.target); } }, tx("Approve")) : "")))) : "";
        })));
    }, err => { proposed.replaceChildren(el("div", { class: "error" }, tx`Could not work out proposals: ${err.message}`)); });
    // The odd things: where to look, not what is wrong. A click shows the spot; the code opens the route.
    const odd = el("li", {});
    part("checks", tx("Odd things to look at"), odd, () => get(`areas/${area}/checks`, { season }), found => {
      if (!found.checks.length) { odd.replaceChildren(); return; }
      const spot = c => { if (c.lon !== null) showFinding({ lon: c.lon, lat: c.lat, label: c.routes.map(r => r.code).join(tx(" and ")), text: c.text }); };
      odd.replaceChildren(el("details", { open: opened.has(tx("Odd things to look at")) },
        el("summary", {}, tx`Odd things to look at (${found.checks.length})`),
        el("div", { class: "sub" }, tx("Found by counting what is otherwise only seen on the map: one line under two numbers, a route of a few metres, a number that looks misspelt, a maintainer that is none, a line that goes out and back, ice that is not said to be ice. None is certainly wrong.")),
        el("ul", {}, ...found.checks.map(c => el("li", { class: "hit", tabindex: 0, title: c.text, onclick: () => spot(c), onkeydown: k => { if (k.key === "Enter") spot(c); } },
          el("span", { class: "grow", style: "white-space:normal" }, c.text),
          ...c.routes.map(r => el("button", { class: "btn quiet", title: r.yours ? tx("Open the route") : tx("Open it as Turrutebasen has it"),
            onclick: e => { e.stopPropagation(); if (r.yours) openOwnedRoute(r.id); else selectRoute(r.id); } }, r.code)))))));
    }, err => { odd.replaceChildren(el("div", { class: "error" }, tx`Could not look for odd things: ${err.message}`)); });
    // What differs from Turrutebasen, to hand to Kartverket. Worked out after the rest is shown.
    const kartverket = el("li", {});
    // The winter's routes are told against Turrutebasen's ski trails, the summer's against its foot routes.
    part("corrections", tx("For Kartverket"), kartverket, () => get("corrections", { area, season }), found => {
      const file = srid => new URL(`corrections.geojson?area=${area}&srid=${srid}&season=${season}${TEXTS ? "&lang=nb" : ""}`, API).href;
      const layer = season === "winter" ? tx("ski trails (skiloype)") : tx("foot routes (fotrute)");
      kartverket.replaceChildren(el("details", { open: opened.has(tx("For Kartverket")) },
        el("summary", {}, tx`For Kartverket (${found.length})`),
        el("div", { class: "sub" }, found.length ? tx`What your changes mean for Turrutebasen's ${layer}, by its own segment ids. As a file: ` : tx`Nothing of yours differs from Turrutebasen's ${layer} yet.`,
          found.length ? el("a", { href: file(4326), download: "" }, "GeoJSON") : "", found.length ? tx(" or ") : "",
          found.length ? el("a", { href: file(25833), download: "" }, tx("GeoJSON in UTM 33")) : "", found.length ? "." : ""),
        el("ul", {}, ...found.map(c => el("li", { class: "hit", tabindex: 0, title: `${c.lokalid || ""} ${c.text}`,
            onclick: () => { if (c.lon) showFinding({ lon: c.lon, lat: c.lat, label: c.lokalid ? tx`Segment ${c.lokalid}` : c.rutenummer.join(", "), text: c.text }); },
            onkeydown: k => { if (k.key === "Enter" && c.lon) showFinding({ lon: c.lon, lat: c.lat, label: c.lokalid ? tx`Segment ${c.lokalid}` : c.rutenummer.join(", "), text: c.text }); } },
          el("span", { class: "code" }, c.rutenummer[0] || ""), el("span", { class: "grow" }, c.text))))));
    }, err => { kartverket.replaceChildren(el("div", { class: "error" }, tx`Could not work out the corrections: ${err.message}`)); });
    // The register of route numbers: what has each number, what is kept back for routes to come, the next free one.
    const register = el("li", {});
    part("numbers", tx("Route numbers"), register, () => get(`numbers/${area}`), reg => {
      const told = n => n.kept_back ? tx`kept back: ${n.kept_back.why}`
        : n.routes.some(r => r.status === "active") ? n.routes.filter(r => r.status === "active").map(r => r.name || r.code).join(tx(" and "))
        : n.state === "withdrawn" ? tx("a route that is withdrawn")
        : n.state === "before" ? tx`earlier number of ${n.before.map(b => b.code).join(", ")}`
        : tx`in Turrutebasen: ${n.turrutebasen.map(t => `${t.label} (${(t.maintainers || []).join(", ")})`).join("; ")}`;
      const why = el("input", { type: "text", maxlength: 400, placeholder: tx("What it is kept back for"), "aria-label": tx("What the number is kept back for"), style: "flex:1" });
      const keep = myFeatures.includes("numbers") ? el("form", { class: "actions", onsubmit: e => { e.preventDefault();
          send("POST", `numbers/${area}/kept`, { why: why.value }).then(() => loadArea(true)).catch(err => alert(err.message)); } },
        why, el("button", { class: "btn" }, tx`Keep ${reg.next} back`)) : "";
      const letGo = n => myFeatures.includes("numbers") && n.kept_back ? el("button", { class: "btn quiet",
        onclick: () => send("DELETE", `numbers/kept/${n.code}`).then(() => loadArea(true)).catch(err => alert(err.message)) }, tx("Let go")) : "";
      const strays = [...new Set(reg.not_numbers.map(n => n.code))];
      register.replaceChildren(el("details", { open: opened.has(tx("Route numbers")) },
        el("summary", {}, tx`Route numbers (${reg.numbers.length})`),
        el("div", { class: "sub" }, tx`The next free number is ${reg.next}. A number is given once: not one a route of ours has or had, nor one Turrutebasen has for another line.`,
          strays.length ? " " + tx`Turrutebasen has ${reg.not_numbers.length} routes here under a code that is no number: ${strays.join(", ")}.` : "", " ", el("a", { href: `/rutenumre?area=${area.toLowerCase()}`, target: "_blank", rel: "noopener" }, tx("As a list, and as Excel"))),
        keep,
        el("ul", {}, ...reg.numbers.map(n => el("li", { title: told(n) },
          el("span", { class: "code" }, n.code), el("span", { class: "grow", style: "white-space:normal" }, n.twice ? tx`${told(n)}: two routes of ours have it` : told(n)), letGo(n))))));
    }, err => { register.replaceChildren(el("div", { class: "error" }, tx`Could not read the route numbers: ${err.message}`)); });
    const apart = anchors.filter(a => a.spots > 1).length;
    areaRoutes.replaceChildren(routesBox, season === "summer" && myFeatures.includes("unnumbered") ? el("li", {}, unnumberedBox()) : "", el("li", {}, hutBox()), proposed, odd, againstMapped, findings,
      el("li", {}, el("details", {}, el("summary", {}, tx`Places (${report.places.places})`),
        el("div", { class: "sub" }, tx`${report.places.reviewed} reviewed.` + (spots.length ? tx` At ${spots.length} of them routes arrive at several spots: check which belong.` : "")),
        el("ul", {}, ...spots.map(row)),
        anchors.length ? el("details", {}, el("summary", { style: "font-weight:500" }, tx`Huts and parking in Turrutebasen (${anchors.length})`, apart ? el("span", { class: "sub" }, tx`  ${apart} with routes ending apart`) : ""),
          el("ul", {}, ...anchors.map(anchorRow))) : "")),
      register, kartverket,
      // What UT.no is given is the summer's routes (ADR-006): among the winter's it is not offered.
      season !== "summer" ? "" : el("li", {}, el("details", {}, el("summary", {}, tx("For UT.no")),
        el("div", { class: "sub" }, tx("Your routes of the area as they are now: one line per route with its name, who maintains it and what has changed from Turrutebasen. As a file: "),
          el("a", { href: new URL(`routes.geojson?area=${area}`, API).href, download: "" }, tx("all routes")), tx(" or "),
          el("a", { href: new URL(`routes.geojson?area=${area}&changed=true`, API).href, download: "" }, tx("only what there is to act on")), ".",
          counts.disc === 1 ? tx(" The route that is discontinued is in both, marked as discontinued with since when and why, for whoever still shows it to take it out. ")
            : counts.disc ? tx` The ${counts.disc} routes that are discontinued are in both, marked as discontinued with since when and why, for whoever still shows them to take them out. ` : "",
          counts.disc ? el("a", { href: new URL(`routes.geojson?area=${area}&discontinued=false`, API).href, download: "" }, tx("Only the routes in use")) : "", counts.disc ? "." : ""))),
      el("li", {}, el("details", {}, el("summary", {}, tx("Numbers for the area")), facts)));
    if (wasOpen) for (const d of areaRoutes.querySelectorAll("details")) d.open = wasOpen.has(folded(d.querySelector("summary")));
  } catch (err) {
    if (!quiet) areaRoutes.replaceChildren(el("li", { class: "error" }, tx`Could not load the area: ${err.message}`));
  }
}
