// The front door: the areas, then the routes of one, then one route. Nothing here is changed; that is done in the route editor.
const GRADING = { G: tx("Green, easy"), B: tx("Blue, medium"), R: tx("Red, demanding"), S: tx("Black, expert"), I: tx("Not graded") };
// The two forms of each kind of place, as `many` counts them: the table of translations has each pair.
const PLACES = { hut: ["hut", "huts"], parking: ["parking place", "parking places"], glacier_edge: ["glacier edge", "glacier edges"], other: ["other place", "other places"] };
const enter = act => e => { if (e.key === "Enter") act(); };
// A grading is a colour: the square says which, and so do the words for whoever does not see it.
const grade = g => el("span", { class: `grade ${BY_NUMBERS[g] ? g : "none"}`, title: GRADING[g] || tx("Not graded") }, el("span", { class: "seen" }, `${GRADING[g] || tx("Not graded")}. `));
const matching = rows => { const words = seek.trim().toLowerCase().split(/\s+/).filter(Boolean);
                         return rows.filter(r => words.every(w => `${r.code} ${r.name || ""}`.toLowerCase().includes(w))); };
function routesListed() { return over ? matching(over.routes) : []; }
// The routes given up in the terrain and kept for their history: listed apart, under those in use.
function goneListed() { return over ? matching(over.discontinued || []) : []; }
// A route of the area by its code: one in use, one that is discontinued (it says so: `discontinued`), or a sketch.
function routeCalled(code) {
  return over ? over.routes.find(x => x.code === code) || (over.discontinued || []).find(x => x.code === code)
    || (over.sketches || []).find(x => x.code === code) || null : null;
}
// The sketches: laid out roughly by a script (from Til fots i Norge) and not looked at. Not in the lists or on the map
// unless asked for; then greyed, brown and dashed.
let sketchesShown = false;
function sketchFold() {
  const all = over.sketches || [], rows = matching(all);
  if (!all.length) return "";
  const box = el("input", { type: "checkbox", checked: sketchesShown ? "" : false, onchange: e => { sketchesShown = e.target.checked; render(); } });
  return el("div", { class: "how sketches", style: "margin-top:10px" },
    el("label", { style: "display:flex;gap:8px;align-items:baseline;cursor:pointer" }, box, tx`Show the sketches (${all.length})`),
    el("div", { class: "sub" }, tx("Laid out automatically from Til fots i Norge (2005), roughly, and not looked at. Not in the numbers above. Each can be changed in the route editor and made a route proper.")),
    sketchesShown ? (rows.length ? el("ul", { class: "sketched" }, ...rows.map(r => el("li", { class: "hit", tabindex: 0, title: r.sketch, onclick: () => showRoute(r.code), onkeydown: enter(() => showRoute(r.code)) },
        el("span", { class: "code" }, r.code), el("span", { class: "grow" }, r.name || el("span", { class: "sub" }, tx("no name"))),
        el("span", { class: "far" }, km(r.on_foot_m / 1000)), el("span", { class: "tag" }, tx("sketch")))))
      : el("div", { class: "sub" }, tx("None of them is called that."))) : "");
}
// The manual list: routes a person is to look at, and what (what a script or an assistant could not settle). Drawn on
// the map in a glaring magenta when asked for; the choice is remembered.
let manualShown = localStorage.getItem("stiflyt2.manual") === "on";
function manualFold() {
  const all = [...over.routes, ...(over.discontinued || [])].filter(r => r.manual), rows = matching(all);
  if (!all.length) return "";
  const box = el("input", { type: "checkbox", checked: manualShown ? "" : false,
    onchange: e => { manualShown = e.target.checked; localStorage.setItem("stiflyt2.manual", manualShown ? "on" : "off"); render(); } });
  return el("div", { class: "how manual", style: "margin-top:10px" },
    el("label", { style: "display:flex;gap:8px;align-items:baseline;cursor:pointer" }, box, el("span", { class: "swatch-manual" }), tx`Show what is for a person to look at (${all.length})`),
    el("div", { class: "sub" }, tx("Routes left for a person: what a script or an assistant could not settle. Each says what. Said to be done, a route is off the list.")),
    manualShown ? (rows.length ? el("ul", { class: "sketched" }, ...rows.map(r => el("li", { class: "hit", tabindex: 0, title: r.manual, onclick: () => showRoute(r.code), onkeydown: enter(() => showRoute(r.code)),
        onmouseenter: () => pointRoute(r.id), onmouseleave: () => pointRoute(null) },
        el("span", { class: "code" }, r.code), el("span", { class: "grow" }, r.name || el("span", { class: "sub" }, tx("no name")), el("div", { class: "sub" }, r.manual)))))
      : el("div", { class: "sub" }, tx("None of them is called that."))) : "");
}
const goneSays = r => tx`Discontinued since ${new Date(`${r.discontinued.since}T12:00:00`).toLocaleDateString(DATES, { day: "numeric", month: "short", year: "numeric" })}: ${r.discontinued.why}`;
let goneOpen = false;            // whether the list of the discontinued routes is unfolded
function goneFold() {
  const all = over.discontinued || [], rows = goneListed();
  if (!all.length) return "";
  return el("details", { id: "gone", class: "how", style: "margin-top:10px", open: goneOpen || (seek.trim() && rows.length) ? "" : false, ontoggle: e => { goneOpen = e.target.open; } },
    el("summary", {}, tx`Discontinued (${all.length})`),
    el("div", { class: "sub" }, tx("Given up in the terrain, and kept here for their history. They are counted in none of the numbers above.")),
    rows.length ? el("ul", {}, ...rows.map(r => el("li", { class: "hit", tabindex: 0, title: goneSays(r), onclick: () => showRoute(r.code), onkeydown: enter(() => showRoute(r.code)) },
        el("span", { class: "code" }, r.code), el("span", { class: "grow" }, r.name || el("span", { class: "sub" }, tx("no name"))),
        el("span", { class: "far" }, km(r.on_foot_m / 1000)), el("span", { class: "tag" }, tx`since ${r.discontinued.since.slice(0, 4)}`))))
      : el("div", { class: "sub" }, tx("None of them is called that.")));
}
function pointRoute(id) { whenLoaded(() => map.setFilter("route-hot", ["in", `|${id || "none"}|`, ["get", "ids"]])); }
// An area pointed at in the list: its routes stand out on the map, as a route's do (also those added to it).
function pointArea(area) { whenLoaded(() => map.setFilter("route-hot", area ? ["in", `|${area}|`, ["get", "areas"]] : ["in", "|none|", ["get", "ids"]])); }
function showRoute(code) {
  if (!route) routeFrom = { entry: entryOpen, report: reportOpen };
  visit({ view: ROUTE_VIEWS.includes(view) ? view : "routes", route: code, entry: null, report: null, site: null });
  document.getElementById("scroll").scrollTop = 0;
  const r = routeCalled(code);
  if (r) fitTo({ route: r.id }, 14);
}
// The areas: yours first (your profile says which, in the order you chose them), then the others. "Your areas…" says
// which are yours; the first is the one the front page opens with.
let choosingAreas = null;           // the areas being chosen as yours, in order, while the list is a form
function renderAreas() {
  if (!pointedOnMap) pointArea(null);        // a row pointed at is replaced without being left
  const all = areas.reduce((sum, a) => ({ routes: sum.routes + a.routes, m: sum.m + a.route_m }), { routes: 0, m: 0 });
  const mine = (me.profile && me.profile.areas) || [];
  const row = a => choosingAreas
    ? el("li", { class: "hit area" }, el("label", { class: "grow", style: "display:flex;gap:8px;align-items:baseline;cursor:pointer" },
        el("input", { type: "checkbox", checked: choosingAreas.includes(a.area) ? "" : false,
          onchange: e => { choosingAreas = e.target.checked ? [...choosingAreas, a.area] : choosingAreas.filter(x => x !== a.area); renderAreas(); } }),
        el("span", { class: "code" }, a.area), a.name ? el("span", {}, a.name) : "", choosingAreas.indexOf(a.area) === 0 ? el("span", { class: "sub" }, tx("opens first")) : ""),
        el("span", { class: "far" }, many(a.routes, "route", "routes")))
    : el("li", { class: "hit area", tabindex: 0, onclick: () => { pointArea(null); visit({ area: a.area }); }, onkeydown: enter(() => { pointArea(null); visit({ area: a.area }); }),
                 onmouseenter: () => pointArea(a.area), onmouseleave: () => pointArea(null), onfocus: () => pointArea(a.area), onblur: () => pointArea(null) },
        el("span", { class: "code" }, a.area), el("span", { class: "grow" }, a.name || ""), el("span", { class: "far" }, many(a.routes, "route", "routes")),
        el("span", { class: "far", style: "min-width:62px;text-align:right" }, `${whole(a.route_m / 1000)} km`));
  const yours = mine.map(m => areas.find(a => a.area === m)).filter(Boolean);
  // The areas by the associations that maintain their routes: the ten with the most kilometres of route first, each
  // with an arrow to unfold it and one's own unfolded, then the others under "Other associations", where an
  // association with one area is one line. An area several share (har) is under each.
  const groups = byAssociation(), ownKey = assocKey(me.profile && me.profile.maintainer);
  const open = new Set(ownKey ? [ownKey] : groups.filter(g => g.areas.some(a => mine.includes(a.area))).slice(0, 1).map(g => g.key));
  if (!open.size && groups.length) open.add(groups[0].key);
  const top = groups.filter((g, i) => i < LARGEST || open.has(g.key));
  const inGroup = a => {
    const li = row(a);
    if (a.theirs < a.routes) li.querySelector(".far").textContent = tx`${a.theirs} of ${a.routes} routes`;
    return li;
  };
  const group = g => el("details", { class: "association", open: open.has(g.key) ? "" : false },
    el("summary", {}, el("b", {}, g.name),
      el("span", { class: "sub" }, ` ${many(g.areas.length, "area", "areas")}, ${many(g.routes, "route", "routes")}, ${whole(g.m / 1000)} km`)),
    el("ul", {}, ...g.areas.map(inGroup)));
  const single = g => { const li = inGroup(g.areas[0]); li.prepend(el("span", { class: "who" }, g.name)); return li; };
  const others = groups.filter(g => !top.includes(g));
  const asked = el("select", { "aria-label": tx("Your association") }, el("option", { value: "" }, tx("No association chosen")),
    ...groups.map(g => el("option", { value: g.full, selected: g.key === ownKey ? "" : false }, g.name)));
  const save = async () => {
    try { me.profile = await send("PUT", "profile", { areas: choosingAreas, maintainer: asked.value || null }); choosingAreas = null; problem = null; }
    catch (err) { problem = err.message; }
    renderAreas();
  };
  panel.replaceChildren(
    el("h2", {}, season === "winter" ? tx("Areas, in the winter") : tx("Areas")),
    areas.length ? el("div", { class: "sub" }, view === "signs" ? tx("Choose an area for its signs.") : season === "winter" ? tx("Where there are winter routes of yours in use. Choose an area for its routes and what they add up to.")
        : tx("Where there are routes of yours in use. Choose an area for its routes and what they add up to."))
      : el("div", { class: "sub" }, season === "winter"
          ? tx("No winter route is yours yet. In the route editor, with the winter chosen (\u2744\uFE0E at the top), DNT's winter routes in Turrutebasen are made yours as the summer's are.")
          : tx("There are no routes of yours in use yet. They are made yours in the route editor.")),
    problem ? el("div", { class: "error" }, problem) : "",
    me.name ? el("div", { class: "actions" }, ...(choosingAreas
      ? [el("button", { class: "btn main", onclick: save }, tx("Save your areas")), el("button", { class: "btn", onclick: () => { choosingAreas = null; renderAreas(); } }, tx("Cancel")),
         el("span", { class: "sub" }, tx("Tick the areas you work with. The first you tick opens first.")),
         el("label", { class: "sub", style: "display:flex;gap:6px;align-items:baseline" }, tx("Your association:"), asked)]
      : [el("button", { class: "btn", onclick: () => { choosingAreas = [...mine]; renderAreas(); } }, mine.length ? tx("Your areas…") : tx("Choose your areas…"))])) : "",
    !choosingAreas && yours.length ? el("h2", { class: "next" }, tx("Your areas")) : "",
    !choosingAreas && yours.length ? el("ul", {}, ...yours.map(row)) : "",
    choosingAreas ? el("ul", { style: "margin-top:8px" }, ...areas.map(row)) : "",
    !choosingAreas && top.length ? el("h2", { class: "next" }, tx("By association")) : "",
    ...(choosingAreas ? [] : top.map(group)),
    !choosingAreas && others.length ? el("details", { class: "associations", style: "margin-top:10px" },
      el("summary", {}, tx`Other associations (${others.length})`),
      el("ul", {}, ...others.filter(g => g.areas.length === 1).map(single)),
      ...others.filter(g => g.areas.length > 1).map(group)) : "",
    choosingAreas ? "" : associationsBox(),
    areas.length > 1 ? el("div", { class: "sub", style: "margin-top:8px" }, tx`${many(all.routes, "route", "routes")} and ${whole(all.m / 1000)} km in all.`) : "");
}
// An association as the routes name it ("DNT | DNT Oslo og omegn"), compared without case, spacing or "DNT | " before
// it, and shown without it. "DNT" alone is no association.
const assocKey = n => (n || "").trim().replace(/\s+/g, " ").replace(/^dnt ?\| ?/i, "").toLowerCase();
const assocName = n => (n || "").trim().replace(/^DNT ?\| ?/i, "");
const LARGEST = 10;     // the associations shown first, by kilometres of route; the rest are folded under one
// The associations, the most kilometres of route first: each with its areas, how many routes and how far its
// stretches of them go there.
function byAssociation() {
  const groups = new Map();
  for (const a of areas) for (const s of a.associations || []) {
    const key = assocKey(s.name);
    if (!key || key === "dnt") continue;
    if (!groups.has(key)) groups.set(key, { key, name: assocName(s.name), full: s.name, areas: [], routes: 0, m: 0 });
    const g = groups.get(key);
    g.areas.push({ ...a, theirs: s.routes });
    g.routes += s.routes;
    g.m += s.route_m || 0;
  }
  return [...groups.values()].sort((x, y) => y.m - x.m || y.routes - x.routes || x.name.localeCompare(y.name, "nb"));
}
// The routes added to this area from another (sun27 in Breheimen), and, for the route responsible, a way to add more.
function addedRoutes() {
  const here = areas.find(a => a.area === area), added = here ? here.added || [] : [];
  const can = (me.features || []).includes("routes");
  if (!added.length && !can) return "";
  const code = el("input", { type: "text", placeholder: tx("Its code, as sun27"), maxlength: 20, style: "width:9em", "aria-label": tx("The code of a route of another area") });
  const change = async request => {
    // What the area's routes are changes its lists: its routes, and its issues, reports and photos, are asked for again.
    try { await request(); problem = null; areas = await get("owned/areas", { season }); await showLines();
          await Promise.all([loadArea(), loadEntries(), loadPhotos(), loadReports()]); }
    catch (err) { problem = err.message; render(); }
  };
  return el("details", { class: "how", style: "margin-top:10px", open: added.length ? "" : false },
    el("summary", {}, added.length ? tx`Routes from other areas here (${added.length})` : tx("Routes from other areas…")),
    added.length ? el("ul", {}, ...added.map(id => {
      const r = over && over.routes.find(x => x.id === id);
      return el("li", {}, el("button", { class: "link", onclick: () => r && showRoute(r.code) }, r ? r.code : id), r && r.name ? ` ${r.name} ` : " ",
        can ? el("button", { class: "link", title: tx("It is no longer counted to this area. Undo puts it back."), onclick: () => change(() => send("DELETE", `areas/${area}/added/${id}`)) }, tx("take out")) : "");
    })) : el("div", { class: "sub" }, tx("None. A route of another area that is looked after with these can be counted here too.")),
    can ? el("form", { class: "actions", onsubmit: e => { e.preventDefault(); if (code.value.trim()) change(() => send("POST", `areas/${area}/added`, { code: code.value.trim() })); } },
      code, el("button", { class: "btn" }, tx("Add it here"))) : "");
}
// The area's letters, and its name where it is known: har – Hardangervidda.
function areaTitle(code) { const a = areas.find(x => x.area === code); return a && a.name ? [code, el("span", { class: "named" }, ` – ${a.name}`)] : code; }
function renderArea() {
  const back = el("div", { class: "backbar" }, el("button", { class: "btn", onclick: () => visit({ area: null, route: null, site: null }) }, tx("‹ Areas")));
  if (!over) {
    panel.replaceChildren(back, el("h2", { class: "area" }, ...[areaTitle(area)].flat()), overProblem ? el("div", { class: "error" }, tx`Could not get the routes: ${overProblem}`) : el("div", { class: "sub" }, tx("Loading…")));
    return;
  }
  const S = over.statistics, far = m => `${whole(m / 1000)} km`, rows = routesListed(), T = found && found.totals;
  const fact = (name, ...said) => [el("dt", {}, name), el("dd", {}, ...said)];
  const onRoute = at => [tx`${whole(at.metres)} m, on `, el("button", { class: "link", onclick: () => showRoute(at.route) }, at.route)];
  const ungraded = (S.gradings.I || 0) + (S.gradings.none || 0), byNumbers = over.routes.filter(r => r.grading_from === "length and climb").length;
  const whose = ((areas.find(a => a.area === area) || {}).associations || []).filter(a => a.route_m >= 500);
  const passed = Object.entries(S.places).map(([kind, n]) => many(n, ...(PLACES[kind] || PLACES.other)));
  panel.replaceChildren(back,
    el("h2", { class: "area" }, ...[areaTitle(area)].flat()),
    el("div", { class: "sub" }, tx`${many(S.routes, "route", "routes")} in use.`),
    S.routes && season === "summer" ? el("div", { class: "actions" }, el("a", { class: "btn", href: new URL(`areamap/${area}?paper=A3${TEXTS ? "&lang=nb" : ""}`, API).href, target: "_blank", rel: "noopener",
      title: tx("The area's routes with their numbers and the huts on one sheet, as the area maps of the guidebook") }, tx("Area map, to print")),
      el("a", { class: "btn", href: new URL(`chapter/${area}${TEXTS ? "?lang=nb" : ""}`, API).href, target: "_blank", rel: "noopener",
        title: tx("A trial: the area as a chapter of the guidebook, with the map, the huts and every route with its text") }, tx("Book chapter, a trial"))) : "",
    S.routes ? el("dl", { class: "facts" },
      ...fact(tx("Routes"), far(S.route_m), el("span", { class: "sub" }, tx(", each walked for itself"))),
      ...fact(tx("Ground"), far(S.ground_m), el("span", { class: "sub" }, tx(", a stretch that routes share counted once"))),
      ...fact(tx("Marked"), far(S.marked_m), S.unmarked_m ? tx`, ${far(S.unmarked_m)} not marked` : "", S.unknown_m ? tx`, ${far(S.unknown_m)} not said` : ""),
      ...(S.glacier_m ? fact(tx("Over glacier"), far(S.glacier_m)) : []),
      ...(S.water_m ? fact(tx("Over water"), far(S.water_m), el("span", { class: "sub" }, tx(", not counted as walking"))) : []),
      ...(S.highest ? fact(tx("Highest"), ...onRoute(S.highest)) : []),
      ...(S.lowest ? fact(tx("Lowest"), ...onRoute(S.lowest)) : []),
      ...fact(tx("Grading"), ...["G", "B", "R", "S"].filter(g => S.gradings[g]).map(g => el("span", { class: "graded" }, grade(g), `${S.gradings[g]} ${BY_NUMBERS[g]}`)),
        ungraded ? el("span", { class: "graded" }, grade(null), tx`${ungraded} not graded`) : "",
        byNumbers ? el("div", { class: "sub" }, (byNumbers === S.routes ? tx("All by length and climb alone: nobody has set them.") : byNumbers === 1 ? tx("1 by length and climb alone: nobody has set it.") : tx`${byNumbers} by length and climb alone: nobody has set them.`)) : ""),
      ...(passed.length ? fact(tx("Places"), passed.join(", ")) : []),
      ...(whose.length ? fact(tx("Maintained by"), ...whose.map(a => el("div", {}, whoLink(a.name), el("span", { class: "sub" }, `, ${far(a.route_m)}`)))) : []),
      ...fact(tx("Signs"), T ? el("button", { class: "link", title: tx("The signs of the area"), onclick: () => visit({ view: "signs", route: null, site: null }) }, tx`${many(T.sites, "sign site", "sign sites")} with ${count(T.signs)}`)
        : el("span", { class: "sub" }, foundProblem ? tx("could not be worked out") : tx("being worked out…")))) : "",
    S.routes ? el("input", { id: "seek", type: "text", value: seek, placeholder: tx("Find a route: code or name"), "aria-label": tx("Find a route"),
      oninput: e => { seek = e.target.value; const at = e.target.selectionStart; renderArea(); const box = document.getElementById("seek"); box.focus(); box.setSelectionRange(at, at); } }) : "",
    el("ul", { style: "margin-top:6px" }, ...rows.map(r => el("li", { class: "hit", tabindex: 0, onclick: () => showRoute(r.code), onkeydown: enter(() => showRoute(r.code)),
        onmouseenter: () => pointRoute(r.id), onmouseleave: () => pointRoute(null), onfocus: () => pointRoute(r.id), onblur: () => pointRoute(null) },
      el("span", { class: "code" }, r.code), el("span", { class: "grow" }, r.name || el("span", { class: "sub" }, tx("no name")),
        r.code.slice(0, 3).toLowerCase() !== area ? el("span", { class: "tag", title: tx("A route of another area, counted here too") }, tx` from ${r.code.slice(0, 3).toLowerCase()}`) : "",
        ...inForce(r.id).slice(0, 1).flatMap(e => [" ", el("span", { class: "tag issue notice", title: e.text }, e.kind === "closed" ? tx("Closed") : tx("Warning"))]),
        ...(season === "winter" ? [" ", winterChip(r.id)] : [])),
      el("span", { class: "far" }, km(r.on_foot_m / 1000)), grade(r.grading)))),
    S.routes && !rows.length ? el("div", { class: "sub" }, tx("None.")) : "",
    problem ? el("div", { class: "error" }, problem) : "",
    contactBox(whose.map(a => a.name), area),
    winterFold(),
    manualFold(),
    goneFold(),
    sketchFold(),
    hasUnnumbered() && season === "summer" ? unnumberedBox() : "",
    hasHuts() ? hutBox() : "",
    addedRoutes());
}
// Back from a route: to the issue or the report it was opened from, else to the list of the part one is in.
function leaveRoute() { visit({ route: null, entry: routeFrom && routeFrom.entry || null, report: routeFrom && routeFrom.report || null }); }
function backFromRoute() {
  const AREA = area.toUpperCase();
  return routeFrom && routeFrom.report ? tx("‹ The report") : routeFrom && routeFrom.entry ? tx("‹ The issue")
    : view === "reports" ? tx`‹ Reports in ${AREA}` : view === "issues" ? tx`‹ Issues in ${AREA}` : view === "landowners" ? tx`‹ Landowners in ${AREA}` : view === "authorities" ? tx`‹ Who manages the land in ${AREA}` : `‹ ${AREA}`;
}
// The routes ‹ and › go through: the list of the part one is in, in its order. Issues have no list of routes.
function routeSteps() {
  if (view === "reports") { const { rows, others } = upkeepListed(); return others.some(x => x.code === route) ? others : rows; }
  if (view === "landowners" || view === "authorities") return over ? over.routes.slice().sort((a, b) => a.code.localeCompare(b.code, "en", { numeric: true })) : [];
  if (view !== "routes") return [];
  const gone = goneListed();           // a discontinued route steps through the discontinued ones, a sketch the sketches
  const sketches = over ? matching(over.sketches || []) : [];
  return gone.some(x => x.code === route) ? gone : sketches.some(x => x.code === route) ? sketches : routesListed();
}
function renderRoute() {
  const rows = routeSteps(), r = routeCalled(route), i = rows.findIndex(x => x.code === route);
  const step = (to, label, title) => el("button", { class: "btn step", title, "aria-label": title, disabled: !to, onclick: () => to && showRoute(to.code) }, label);
  const back = el("div", { class: "backbar" }, el("button", { class: "btn", onclick: leaveRoute }, backFromRoute()), el("span", { class: "grow" }),
    ...(rows.length ? [step(rows[i - 1], "‹", tx("The route before in the list")), step(i < 0 ? null : rows[i + 1], "›", tx("The next route in the list"))] : []));
  if (!over) { panel.replaceChildren(back, overProblem ? el("div", { class: "error" }, tx`Could not get the routes: ${overProblem}`) : el("div", { class: "sub" }, tx("Loading…"))); return; }
  if (!r) { panel.replaceChildren(back, el("div", { class: "sub" }, tx`No route here is called ${route}.`)); return; }
  if (!shownRoute || shownRoute.id !== r.id) {
    const mine = shownRoute = { id: r.id, detail: null, height: null, problem: null };
    const again = () => { if (shownRoute === mine && route === r.code) renderRoute(); };
    get(`owned/routes/${r.id}`).then(d => { mine.detail = d; again(); }).catch(err => { mine.problem = err.message; again(); });
    get(`owned/routes/${r.id}/height`).then(h => { mine.height = h; again(); }).catch(() => {});
  }
  const D = shownRoute.detail, H = shownRoute.height, profile = el("div", { class: "profile" });
  // What the part one is in says of the route comes first: its reports among the reports, its issues among the issues.
  const own = { issues: hasIssues() ? routeIssues(r) : [], reports: hasReports() ? routeUpkeep(r) : [],
                landowners: view === "landowners" && hasLandowners() ? routeLandowners(r) : [],
                authorities: view === "authorities" && hasAuthorities() ? routeAuthorities(r) : [] };
  leaveProfile();
  panel.replaceChildren(back,
    el("h2", {}, el("span", { class: "code" }, r.code), r.name || ""),
    // Given up in the terrain and kept for its history: said first, before anything else about it.
    r.sketch ? el("div", { class: "notice-box gone", id: "sketch-said" }, el("strong", {}, tx("Sketch, laid out automatically. ")), r.sketch,
      (me.features || []).includes("routes") && D ? el("div", { class: "actions", style: "margin-top:6px" },
        el("button", { class: "btn", title: tx("Shown as any route from then on, in use or discontinued as it says"),
          onclick: async () => { try { await send("DELETE", `owned/routes/${r.id}/sketch?version=${D.version}`); await loadArea(); render(); } catch (err) { problem = err.message; render(); } } },
          tx("Make it a route proper"))) : "") : "",
    // On the manual list: what a person is to look at in it. One who changes the routes may take it off.
    r.manual ? el("div", { class: "notice-box manual", id: "manual-said" }, el("strong", {}, tx("For a person to look at. ")), r.manual,
      (me.features || []).includes("routes") && D ? el("div", { class: "actions", style: "margin-top:6px" },
        el("button", { class: "btn", title: tx("It has been looked at, or is not to be: off the manual list"),
          onclick: async () => { try { const now = await get(`owned/routes/${r.id}`); await send("DELETE", `owned/routes/${r.id}/manual?version=${now.version}`);
            shownRoute = null; await loadArea(); render(); } catch (err) { problem = err.message; render(); } } },
          tx("Take it off the list"))) : "") : "",
    r.discontinued && !r.sketch ? el("div", { class: "notice-box gone", id: "gone-said" }, el("strong", {}, tx("Discontinued. ")), goneSays(r).replace(/^Discontinued s/, "S")) : "",
    ...inForce(r.id).map(noticeBox),
    el("dl", { class: "facts" },
      el("dt", {}, tx("Length")), el("dd", {}, tx`${km(r.on_foot_m / 1000)} on foot`,
        r.glacier_m ? el("div", { class: "sub" }, tx`${km(r.glacier_m / 1000)} of it over glacier.`) : "",
        r.water_m ? el("div", { class: "sub" }, tx`And ${km(r.water_m / 1000)} over water, not counted as walking.`) : "",
        D && D.onward ? el("div", { class: "sub" }, tx`Leads on from ${D.onward.place} to ${D.onward.to}, ${km(D.onward.metres / 1000)} more.`) : ""),
      el("dt", {}, tx("Climbs")), el("dd", {}, ...(D ? climbs(D, H || D.height) : [el("span", { class: "sub" }, "…")])),
      r.grading ? el("dt", {}, tx("Grading")) : "", r.grading ? el("dd", {}, grade(r.grading), GRADING[r.grading] || r.grading,
        r.grading_from === "set" ? "" : el("div", { class: "sub" }, tx("By its length and climb: nobody has set a grading. The ground can make it harder."))) : "",
      ...(D && (D.maintainers || []).length ? [el("dt", {}, tx("Maintained by")), el("dd", {},
        ...D.maintainers.map(m => el("div", {}, whoLink(m.name), D.maintainers.length > 1 ? el("span", { class: "sub" }, `, ${km(m.length_m / 1000)}`) : "")),
        whoToAsk(D.maintainers.map(m => m.name), r.code.slice(0, 3).toLowerCase()))] : []),
      // The route of the other season with its number: jot11v goes with jot11.
      ...(D && D.twin ? [el("dt", {}, D.twin.season === "winter" ? tx("In the winter") : tx("In the summer")),
        el("dd", {}, el("button", { class: "link", title: tx("The same number in the other season"), onclick: () => visit({ season: D.twin.season, route: D.twin.code, site: null, entry: null, report: null, track: null }) }, D.twin.code),
          D.twin.places.every(Boolean) ? el("span", { class: "sub" }, ` ${[...new Set(D.twin.places)].join(" – ")}`) : "")] : [])),
    ...(own[view] || []),
    ...routeWinter(r),
    profile,
    el("h2", {}, tx("Description")),
    D && D.described_from === "ut.no" ? el("div", { class: "sub" }, tx("Taken from "), D.utno_id ? el("a", { href: `https://ut.no/rutebeskrivelse/${D.utno_id}`, target: "_blank", rel: "noopener" }, "UT.no") : "UT.no") : "",
    D ? (D.description || D.description_back ? describedBoth(D) : el("div", { class: "sub" }, tx("None is written yet. "),
        D.utno_id ? "" : el("a", { href: utnoSearch(r.name, r.code), target: "_blank", rel: "noopener", title: tx("A web search for the route's page on UT.no, in a tab of its own") }, tx("Search for it on UT.no")),
        D.utno_id ? "" : tx(". In the route editor its page there is noted once, and its description taken.")))
      : shownRoute.problem ? el("div", { class: "error" }, tx`Could not get the route: ${shownRoute.problem}`) : el("div", { class: "sub" }, tx("Loading…")),
    ...(D ? inTheBooks(D.in_the_books || (D.in_the_book ? [D.in_the_book] : [])) : []),
    el("div", { class: "actions", style: "margin-top:12px" },
      D && D.utno_id ? el("a", { class: "btn", href: `https://ut.no/rutebeskrivelse/${D.utno_id}`, target: "_blank", rel: "noopener" }, tx("Its page on UT.no")) : "",
      el("a", { class: "btn", href: `/ruter?yours=${encodeURIComponent(r.id)}`, title: tx("Where its line, its places and what is said about it are changed") }, tx("Open in the route editor")),
      el("button", { class: "btn", "aria-expanded": String(cardAsk === r.id), title: tx("The route on one page, to print: its facts, a map, the profile and what you choose"),
        onclick: () => { cardAsk = cardAsk === r.id ? null : r.id; renderRoute(); } }, tx("Route card…")),
      // The route as a GPX file, for a navigation app or a GPS: its line as it is walked, with heights.
      el("a", { class: "btn", href: new URL(`owned/routes/${encodeURIComponent(r.id)}/gpx`, API).href, download: "",
                title: tx("The route as a GPX file, for a navigation app or a GPS: its line as it is walked, with heights and the places it passes") }, tx("GPX"))),
    cardAsk === r.id ? cardForm(r) : "",
    ...(view === "issues" ? [] : own.issues),
    ...(view === "reports" ? [] : own.reports),
    ...(hasPhotos() ? routePhotos(r) : []));
  if (D && H) drawProfile(profile, D, H);
}
// What an edition of «Til fots i Norge» said of the route, read from a scan of the book: beside its description, never
// it, for one who knows the route to take from it what is right. With the feature `books`, the page itself.
function bookSays(b) {
  const books = (me.features || []).includes("books");
  const page = b.book ? `/bok?b=${encodeURIComponent(b.book)}&s=${encodeURIComponent(b.page)}`
    : `/bok?k=til_fots_i_norge&e=${encodeURIComponent(b.edition)}&s=${encodeURIComponent(b.page)}`;
  return el("details", { class: "book" },
    el("summary", {}, tx`In ${b.series || "Til fots i Norge"} (${b.edition}), page ${b.page}`),
    el("p", {}, el("b", {}, `${b.no} ${b.title}. ${b.time || ""}`), " ", b.text),
    books && b.page ? el("p", {}, el("a", { href: page, target: "_blank", rel: "noopener" }, tx("The page in the book, as it was scanned"))) : "",
    el("div", { class: "sub" }, tx("Read from a scan of the book: a word may be misread, and the route may have changed since. A draft for one who knows the route, not its description.")));
}
// The route through the books, the earliest first: a timeline of what it was called, its number and its time.
function inTheBooks(all) {
  if (all.length < 2) return all.map(bookSays);
  return [el("h3", {}, tx("In the books, the earliest first")),
    el("ol", { class: "timeline sub" }, ...all.map(b => el("li", {}, `${b.edition}: ${b.no} ${b.title}${b.time ? `, ${b.time}` : ""}`))),
    ...all.map(bookSays)];
}
// The route card: which parts are on it, chosen here and remembered in the browser, then made in a tab of its own to
// print. A part that is a feature of its own is offered only to one who has that feature, as the card has it.
const CARD_PARTS = [["map", tx("Map"), true, null], ["profile", tx("Height profile"), true, null], ["description", tx("Description"), true, null],
  ["walk", tx("The route section by section"), true, null], ["heritage", tx("Heritage sites near it"), true, null],
  ["issues", tx("Open issues and notices"), true, "issues"], ["upkeep", tx("Inspections and work parties"), true, "reports"],
  ["photos", tx("Photos near it"), false, "photos"], ["signs", tx("Signs along it"), false, null],
  ["owners", tx("Who owns the ground (asked of the register now)"), false, "landowners"],
  ["authorities", tx("Who manages the land"), false, "authorities"]];
let cardAsk = null;              // the route whose card is being chosen
function cardChosen() {
  try { const kept = JSON.parse(localStorage.getItem("stiflyt2.card")); if (Array.isArray(kept)) return new Set(kept); } catch { /* not kept */ }
  return new Set(CARD_PARTS.filter(p => p[2]).map(p => p[0]));
}
function cardForm(r) {
  const chosen = cardChosen(), parts = CARD_PARTS.filter(p => !p[3] || (me.features || []).includes(p[3]));
  const make = () => {
    const want = parts.map(p => p[0]).filter(k => chosen.has(k));
    localStorage.setItem("stiflyt2.card", JSON.stringify(want));
    window.open(new URL(`routecard/${encodeURIComponent(r.id)}?with=${want.join(",")}${TEXTS ? "&lang=nb" : ""}`, API).href, "_blank", "noopener");
    cardAsk = null; renderRoute();
  };
  return el("div", { class: "card-ask" },
    el("div", { class: "sub" }, tx("On the card besides its facts, in a tab of its own to print or save as PDF:")),
    ...parts.map(([k, label]) => el("label", {}, el("input", { type: "checkbox", checked: chosen.has(k) ? "" : false,
      onchange: e => { if (e.target.checked) chosen.add(k); else chosen.delete(k); } }), ` ${label}`)),
    el("div", { class: "actions" }, el("button", { class: "btn main", onclick: make }, tx("Make the card")),
      el("button", { class: "btn", onclick: () => { cardAsk = null; renderRoute(); } }, tx("Cancel"))));
}
// The photos taken near a route (the feature `photos`), fetched when the route is opened, and a way to add more.
function routePhotos(r) {
  const mine = shownRoute;
  if (mine && (mine.photos === undefined || mine.photos === null)) {
    mine.photos = false;
    get("photos", { route: r.id }).then(list => { mine.photos = list; if (shownRoute === mine && route) renderRoute(); }).catch(() => {});
  }
  const list = mine && mine.photos && mine.photos.filter(freshPhoto);
  return [el("h2", { class: "next" }, tx("Photos")),
    list && list.length ? photoRow(list) : el("div", { class: "sub" }, list ? tx("None taken within 75 m of it yet.") : tx("Loading…")),
    el("div", { class: "actions" }, addPhotosButton({ area }))];
}
// What is open on a route, and a way to report more (the feature `issues`).
function routeIssues(r) {
  const open = entriesOn(r.id).filter(e => e.open && !e.active);
  return [el("h2", { class: "next" }, tx("Issues")),
    open.length ? el("ul", {}, ...open.map(e => el("li", { class: "hit entry", tabindex: 0, onclick: () => openEntry(e.id), onkeydown: enter(() => openEntry(e.id)) },
      kindTag(e), el("span", { class: "grow" }, el("span", { class: "said clip" }, e.text)), el("span", { class: "far" }, e.state === "planned" ? "planned" : whenSaid(e.made_at)))))
      : el("div", { class: "sub" }, entries ? tx("Nothing open on this route.") : tx("Loading…")),
    mayChangeIssues() ? el("div", { class: "actions" }, el("button", { class: "btn", onclick: () => placeEntry(r) }, tx("Report an issue on this route"))) : ""];
}
