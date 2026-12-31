// Leaving the open route, and the open route in the panel: what it is, and what can be changed in it.
"use strict";
// Leaving the route that is open, whichever way: with changes not saved, it is asked first what is to become of them.
const leaveBox = document.getElementById("leave");
for (const home of document.querySelectorAll('header a[href="/"]'))
  home.addEventListener("click", e => { if (openRoute && unsaved.changes.length) { e.preventDefault(); beforeLeaving(() => { location.href = "/"; }); } });
function beforeLeaving(go) {
  const n = unsaved.changes.length;
  if (!openRoute || !n) { go(); return; }
  const left = openRoute.code, close = () => leaveBox.close();
  leaveBox.replaceChildren(
    el("h2", { style: "margin:0 0 4px;font-size:17px" }, tx`${countOf(n)} not saved${toRoutes(unsaved.routes)}`),
    el("div", { class: "sub" }, tx`You are leaving ${left}. The latest: ${unsaved.changes[0].what}.`),
    el("div", { class: "actions", style: "flex-direction:column;align-items:stretch;margin-top:12px" },
      el("button", { class: "btn main", title: tx("The changes stay, and this item of work is done"), onclick: async () => { close(); if (await saveAll()) go(); } }, tx("Save, and go on")),
      unsaved.in_the_way ? "" : el("button", { class: "btn", title: tx("All of them are taken back, in one go"), onclick: async () => { close(); if (await discardAll()) go(); } }, tx("Discard, and go on")),
      el("button", { class: "btn", title: tx("What you do next belongs to the same piece of work: two routes that are joined, a junction they share. It is saved or discarded as one."), onclick: () => { close(); go(); } }, tx("Same job: keep going")),
      el("button", { class: "btn quiet", onclick: close }, tx`Stay on ${left}`)));
  leaveBox.showModal();
}
function openOwnedRoute(id, show) {
  if (openRoute && openRoute.id !== id && unsaved.changes.length) { beforeLeaving(() => showOwnedRoute(id, show)); return Promise.resolve(); }
  return showOwnedRoute(id, show);
}
async function showOwnedRoute(id, show) {
  turnedSince();          // what has turned already, before anything is changed here
  asideList(id);          // before the panel is shown: showing it moves the list
  selected.hidden = false;
  if (show) get(`owned/routes/${id}`).then(r => { if (r.bbox) map.fitBounds([[r.bbox[0], r.bbox[1]], [r.bbox[2], r.bbox[3]]], { padding: 60, maxZoom: 15, animate: !calm }); }).catch(() => {});
  selected.replaceChildren(el("div", { class: "empty" }, tx("Loading your route…")));
  try { renderOwnedRoute(await get(`owned/routes/${id}`)); }
  catch (err) { selected.replaceChildren(el("div", { class: "error" }, tx`Could not load the route: ${err.message}`)); }
}
function renderOwnedRoute(route, problem, note) {
  selected.hidden = false;
  openRoute = EDITOR ? route : null;
  if (openRoute) ensureLines();      // its stretches, for changing it
  gpxOf = (route.code || "").slice(0, 3);
  loadGpx();
  loadLayers();
  const can = Boolean(EDITOR), L = route.length;
  const change = async request => {
    try { const next = await request(); await refreshOwned(); refreshEditing(); if (next) renderOwnedRoute(next); refreshArea(); }
    catch (err) { renderOwnedRoute(route, err.message); }
  };
  const patch = fields => change(() => send("PATCH", `owned/routes/${route.id}`, { version: route.version, ...fields }));
  whenStyled(() => {
    map.getSource("selected").setData({ type: "FeatureCollection", features: route.geometry ? [
      { type: "Feature", properties: {}, geometry: route.geometry },
      ...route.nodes.map(n => ({ type: "Feature", properties: { id: n.id, end: route.ends.some(e => e.id === n.id) }, geometry: { type: "Point", coordinates: [n.lon, n.lat] } }))] : [] });
  });
  remember("route", null);
  showCorners();

  const name = route.name || route.generated_name || (route.sources[0] && route.sources[0].name) || "";
  // The grading a person has set; where nobody has, the one its length and climb give.
  const GRADING = { G: tx("Green, easy"), B: tx("Blue, medium"), R: tx("Red, demanding"), S: tx("Black, expert"), I: tx("Not graded") };
  const set = route.grading && route.grading !== "I", grade = set ? route.grading : route.grading_by_numbers || route.grading;
  // How high it goes. The route says what is known; the profile comes after, and with it what was missing.
  leaveProfile();
  const climbing = el("dd", {}, ...climbs(route, route.height)), profile = el("div", { class: "profile" });
  if (L.legs) get(`owned/routes/${route.id}/height`).then(h => {
    if (!profile.isConnected) return;
    climbing.replaceChildren(...climbs(route, h)); drawProfile(profile, route, h);
  }).catch(err => { if (profile.isConnected && !route.height.known_m) climbing.replaceChildren(el("span", { class: "sub" }, tx`Could not get the heights: ${err.message}`)); });
  const facts = el("dl", {},
    el("dt", {}, tx("On foot")), el("dd", {}, km(L.on_foot_m / 1000)),
    L.water_m ? el("dt", {}, tx("Over water")) : "", L.water_m ? el("dd", {}, tx`${km(L.water_m / 1000)}, not counted as walking`) : "",
    L.glacier_m ? el("dt", {}, tx("Over glacier")) : "", L.glacier_m ? el("dd", {}, tx`${km(L.glacier_m / 1000)}, included in the walking distance`) : "",
    // Where it leads on to past an end, over the border: what its signs say, and how much further.
    route.onward ? el("dt", {}, tx("Leads on")) : "",
    route.onward ? el("dd", {}, tx`From ${route.onward.place} to ${route.onward.to}, ${km(route.onward.metres / 1000)} more`) : "",
    el("dt", {}, tx("Not marked")), el("dd", {}, L.unmarked_m ? km(L.unmarked_m / 1000) : tx("none")),
    L.legs ? el("dt", {}, tx("Climbs")) : "", L.legs ? climbing : "",
    el("dt", {}, tx("Maintained by")), el("dd", {}, ...whoMaintains(route.maintainers), whoToAsk((route.maintainers || []).map(m => m.name), (route.code || "").slice(0, 3).toLowerCase()),
      (route.exceptions || []).length ? el("div", { class: "sub" }, tx`The route says ${(route.maintained_by || []).join("; ") || tx("nothing")}; ${route.exceptions.length === 1 ? tx("one stretch says") : tx`${route.exceptions.length} stretches say`} otherwise.`) : ""),
    grade ? el("dt", {}, tx("Grading")) : "", grade ? el("dd", {}, GRADING[grade] || grade,
      set ? "" : el("div", { class: "sub" }, tx("By its length and climb: nobody has set a grading. The ground can make it harder."))) : "",
    route.utno_id ? el("dt", {}, tx("On UT.no")) : "", route.utno_id ? el("dd", {}, el("a", { href: `https://ut.no/rutebeskrivelse/${route.utno_id}`, target: "_blank", rel: "noopener" }, tx("Its page there"))) : "",
    el("dt", {}, tx("Made from")), el("dd", {}, route.sources.map(s => s.label === s.code ? s.code : tx`${s.label} (Turrutebasen ${s.code})`).join(", ") || tx("laid out between points, from no Turrutebasen route")),
    // The route of the other season with its number (jot11v goes with jot11): opened in its season.
    route.twin ? el("dt", {}, route.twin.season === "winter" ? tx("In the winter") : tx("In the summer")) : "",
    route.twin ? el("dd", {}, el("button", { class: "link", onclick: async () => { const id = route.twin.id; await chooseSeason(route.twin.season); openOwnedRoute(id); } }, route.twin.code),
      route.twin.places.every(Boolean) ? el("span", { class: "sub" }, ` ${[...new Set(route.twin.places)].join(" – ")}`) : "") : "");

  // Against the mapped paths and roads: worked out after the panel is shown.
  const mapped = el("div", { class: "sub", style: "margin-top:8px" }, tx("Comparing with the mapped paths and roads…"));
  showWould(null);
  get(`owned/routes/${route.id}/mapped`).then(m => {
    if (!openRoute || openRoute.id !== route.id) return;
    if (!m.was_m) { mapped.replaceChildren(tx("Nothing of it is walked on a path.")); return; }
    const pct = Math.round(100 * m.beside_m / m.was_m), follows = Math.round(100 * m.followed_m / m.was_m);
    const show = el("button", { class: "btn", "aria-pressed": "false", onclick: () => {
      const on = show.getAttribute("aria-pressed") !== "true";
      show.setAttribute("aria-pressed", String(on)); show.textContent = on ? tx("Hide it") : tx("Show it on the map");
      showWould(on ? m.geometry : null);
    } }, tx("Show it on the map"));
    mapped.className = ""; mapped.style.marginTop = "8px";
    mapped.replaceChildren(
      el("div", {}, tx`${pct} % has a mapped path or road beside it`,
        el("div", { class: "bar", role: "img", "aria-label": tx`${pct} percent` }, el("i", { style: `width:${pct}%` }))),
      m.stretches ? el("div", { class: "sub", style: "margin-top:4px" },
          tx`Laid on them where they run beside it, it is ${km(m.length_m / 1000)}, against ${km(m.was_m / 1000)} now` +
          (m.turrutebasen_m && m.turrutebasen_m !== m.was_m ? tx` and ${km(m.turrutebasen_m / 1000)} in Turrutebasen` : m.turrutebasen_m ? tx(", which is what Turrutebasen has") : "") +
          tx`. ${m.stretches === 1 ? tx("One stretch changes") : tx`${m.stretches} stretches change`}, by ${Math.round(m.moves_m)} m at most; where nothing is mapped beside it the line stays.` +
          (m.between_m ? tx` ${km(m.between_m / 1000)} of it lies further off than 25 m, between parts that run beside a path: there it takes the path between them.` : ""))
        : el("div", { class: "sub", style: "margin-top:4px" }, pct ? tx("It lies on them wherever they run beside it.") : tx("Nothing is mapped beside it.")),
      m.stretches ? el("div", { class: "actions" }, show,
        can && LINES ? el("button", { class: "btn", title: tx("Changes the line itself, which every route on it shares. Undo takes it back."), onclick: () => attempt(async () => {
          const done = await send("POST", `owned/routes/${route.id}/mapped`, { version: route.version });
          return tx`Laid on the mapped paths and roads beside it: ${km(done.length_m / 1000)}, from ${km(done.was_m / 1000)}.`;
        }) }, tx("Lay it on them")) : "") : "");
  }).catch(() => { mapped.replaceChildren(""); });

  const twice = (route.doubles || []).flatMap(d => d.stretches.slice(1)).map(g => g.metres);
  const shape = { line: tx("One connected line."), empty: tx("No legs."),
                  doubled: twice.length ? tx`It runs along two stretches between the same two junctions (${Math.max(...twice)} m): one of them is one too many. Click one of the two on the map and take it out, or approve the proposed repair.`
                                        : tx("It goes round a loop on its way: it has more stretches than one line has. Click a stretch of the loop and take it out."),
                  loop: tx`A round trip: it starts and ends at ${route.round_trip && route.round_trip.place || tx("one junction, which is not a place yet")}.`,
                  branched: tx`One piece with ${route.ends.length} ends: it has spurs or forks.`,
                  pieces: tx`In ${route.pieces} pieces that are not joined.` }[route.shape];
  const join = (gap, kind, label) => el("button", { class: "btn", onclick: () => change(() =>
    send("POST", `owned/routes/${route.id}/crossings`, { version: route.version, from_node: gap.from_node, to_node: gap.to_node, kind })) }, label);
  const gaps = route.gaps.map(gap => {
    const a = route.ends.find(e => e.id === gap.from_node), b = route.ends.find(e => e.id === gap.to_node);
    return el("li", { class: "point" },
      el("div", {}, tx`A gap of ${gap.metres >= 1000 ? km(gap.metres / 1000) : `${gap.metres} m`} between two loose ends`),
      el("button", { class: "btn quiet", onclick: () => { if (a && b) map.fitBounds([[Math.min(a.lon, b.lon), Math.min(a.lat, b.lat)], [Math.max(a.lon, b.lon), Math.max(a.lat, b.lat)]], { padding: 120, maxZoom: 15, animate: !calm }); } }, tx("Show")),
      can && LINES ? el("div", { class: "actions", style: "grid-column:1/-1;margin:0" },
        join(gap, "water", tx("Join over water")), join(gap, "glacier", tx("Join over glacier")), join(gap, "connector", tx("Join on foot"))) : "");
  });
  // With more than two ends, each end hangs on a twig from the fork: taking a twig out removes that end.
  const longest = Math.max(0, ...route.twigs.map(t => t.metres));
  const twigOf = e => route.twigs.find(t => t.end === e.id && t.metres < longest);
  const takeOut = t => change(async () => {
    let now = route;
    for (const edge of t.edges) now = await send("DELETE", `owned/routes/${route.id}/legs/${edge}?version=${now.version}`);
    return now;
  });
  const metres = m => m >= 1000 ? km(m / 1000) : `${m} m`;
  const ends = el("ul", {}, ...route.ends.map(e => el("li", { class: "hit", tabindex: 0, onclick: () => go([e.lon, e.lat], 16),
      onkeydown: k => { if (k.key === "Enter") go([e.lon, e.lat], 16); } },
    el("span", { class: "grow" }, e.place || el("span", { class: "sub" }, e.near ? tx`an end at no place yet. ${e.near} is what lies there` : tx("an end that is not at a place")),
      twigOf(e) ? el("span", { class: "sub" }, tx`, ${metres(twigOf(e).metres)} from the fork`) : ""),
    route.pieces > 1 ? el("span", { class: "num" }, tx`piece ${e.piece + 1}`) : "",
    can && !e.place ? el("button", { class: e.near ? "btn" : "btn quiet", onclick: k => { k.stopPropagation();
      const name = prompt(tx("What is the place at this end called?"), e.near || "");
      if (name === null) return;
      change(async () => { await send("POST", "places/at-junction", { node_id: e.id, name }); return get(`owned/routes/${route.id}`); });
    } }, e.near ? tx`Make ${e.near} a place` : tx("Make a place here")) : "",
    can && LINES && twigOf(e) ? el("button", { class: "btn quiet", onclick: k => { k.stopPropagation(); takeOut(twigOf(e)); } }, tx("Take this end out")) : "")));
  const unnamed = route.name || route.generated_name ? "" : el("div", { class: "sub", style: "margin-top:4px" },
    route.shape === "branched" ? tx`It gets its name from the places at its two ends, and it has ${route.ends.length} ends. Take the ends that do not belong out.`
    : route.shape === "pieces" ? tx("It gets its name from the places at its two ends, once its pieces are joined.")
    : route.shape === "line" && route.ends.some(e => !e.place) ? (route.ends.some(e => !e.place && e.near)
        ? tx`It gets its name from the places at its two ends, and an end is not at a place yet. “Make ${route.ends.find(e => !e.place && e.near).near} a place” above makes the place and names the route; or drag that end onto a place, or type a name.`
        : tx("It gets its name from the places at its two ends, and an end is not at a place. Drag that end onto the place, make a place there (click the marker), or type a name."))
    : route.shape === "line" ? tx("Both ends are at the same place, so it is not named after them. Type a name if it should have one.")
    : route.shape === "loop" ? tx("A round trip is not named after its ends. Type a name for it.") : "");

  // Other parts Turrutebasen files under the same code, which may belong to this route.
  const more = el("div", {});
  if (can && LINES && route.sources.length) {
    get("routes", { q: route.sources[0].code, limit: 30 }).then(list => {
      const mine = new Set(route.sources.map(s => s.candidate_id));
      const others = list.filter(c => c.code === route.sources[0].code && !mine.has(c.id));
      if (others.length) more.append(el("div", { class: "sub" }, tx("Other parts under the same Turrutebasen code. Add one if it belongs to this route.")),
        el("div", { class: "actions" }, ...others.slice(0, 8).map(c => el("button", { class: "btn", title: c.name || "", onclick: () => change(() =>
          send("POST", `owned/routes/${route.id}/pieces`, { version: route.version, candidate_id: c.id })) }, tx`Add ${c.label}, ${km(c.length_km)}`))));
    }).catch(() => {});
  }

  const hands = can && LINES ? el("details", { class: "how", style: "margin:6px 0" }, el("summary", {}, fixing ? tx("How the line itself is fixed") : tx("How to change it on the map")),
    fixing ? el("div", { class: "sub" }, tx("You are fixing the line itself, which every route on it shares. Drag a white dot to move a junction: it lands on a path or road, "),
        tx("and joins another junction it is dropped on. Drag the line to pull it onto a path or road. Click a stretch to lay it on the path, divide it or say what it is. "),
        tx("A stretch drawn by hand, over a glacier or through the terrain, goes straight from corner to corner and is pulled like a rubber band: drag a corner, the small dots, to move it, or the line between two corners to make a new one."))
      : route.shape === "loop" ? el("div", { class: "sub" }, tx("A round trip has no ends to drag, and is not sent another way as it is. Click a stretch and take it out: that opens the route, with an end at each side of where the stretch was. Change it then, and drag one end onto the other to close it again. "),
        tx("None of this moves a line or changes another route. Undo, at the top of the map, takes the latest change back."))
      : el("div", { class: "sub" }, tx("Drag an end, the large dots, to where the route should end: it follows the stretches that lead there, and is cut back if you let go on the route itself. Let go on its own other end and it becomes a round trip, coming back another way than it went. "),
        tx("Drag the line to send the route another way. Click a stretch to take it out. A click on the line of another route opens that route. "),
        tx("None of this moves a line or changes another route. Undo, at the top of the map, takes the latest change back."),
        route.length.glacier_m || ownedLines.features.some(f => FREE.includes(f.properties.kind) && f.properties.codes.split(", ").includes(route.code))
          ? tx(" A stretch drawn by hand, over a glacier or through the terrain, is the exception: it is pulled like a rubber band. Drag a corner, the small dots, to move it, or the line between two corners to make a new one.") : ""),
  ) : "";
  const tools = can && LINES ? el("div", { class: "actions", style: "margin-top:8px" },
      fixing ? el("button", { class: "btn main", onclick: () => setFixing(false) }, tx("Back to the route"))
        : el("button", { class: "btn", title: tx("For when the line lies wrong on the map: move junctions, pull the line onto a path, divide a stretch"), onclick: () => setFixing(true) }, tx("Fix the line itself")),
      fixing ? "" : el("button", { class: "btn", title: tx("Click where it starts and where it goes, and it is laid along the shortest way over what exists"), onclick: () => startRouting(route) }, tx("Lay out again")),
      fixing || route.shape === "loop" ? "" : el("button", { class: "btn", title: tx("Then click a line the route does not use: a stretch of another route, or a line of Turrutebasen. The route is carried on along it from the end it meets."), onclick: startCarryingOn }, tx("Carry it on along another line…"))) : "";

  const codeInput = el("input", { type: "text", value: route.code, "aria-label": tx("Code of the route"), maxlength: 40, style: "width:9em" });
  // The register of route numbers: the next number nobody has used in the area, to take with a click.
  const nextNumber = el("button", { class: "btn quiet", type: "button", hidden: true, title: tx("The next number nobody has used in the area"),
    onclick: () => { codeInput.value = nextNumber.dataset.code; codeInput.focus(); } });
  const numberArea = (route.code.match(/^[a-z]{3}/i) || [""])[0].toLowerCase();
  if (can && numberArea) get(`numbers/${numberArea}/next`).then(n => { nextNumber.dataset.code = n.next; nextNumber.textContent = tx`Next free: ${n.next}`; nextNumber.hidden = false; }).catch(() => {});
  const nameInput = el("input", { type: "text", value: route.name || "", placeholder: route.generated_name || tx("Named after its end places"), "aria-label": tx("Name of the route"), maxlength: 160 });
  const [wayThere, wayBack] = waysOf(route.walked);
  const box = (text, label) => el("textarea", { rows: 6, maxlength: 12000, "aria-label": tx`Description, ${label}`, placeholder: tx("What the route is like this way: where it goes, what it asks of the one who walks it"),
    style: "width:100%;font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px;resize:vertical" }, text || "");
  const aboutInput = box(route.description, wayThere), aboutBack = box(route.description_back, wayBack);
  const said = route.maintained_by || [], apart = route.exceptions || [];
  const whoInput = el("input", { type: "text", value: said.join("; "), placeholder: tx("Who maintains it"), "aria-label": tx("Who maintains the route"), maxlength: 400 });
  const everywhere = el("input", { type: "checkbox" });
  const GRADES = [["", route.grading_by_numbers ? tx`None set: ${BY_NUMBERS[route.grading_by_numbers]} by its length and climb` : tx("No grading")], ["G", tx("G, green: easy")], ["B", tx("B, blue: medium")], ["R", tx("R, red: demanding")], ["S", tx("S, black: expert")], ["I", tx("I, not graded")]];
  const gradeInput = el("select", { "aria-label": tx("Grading"), style: "width:auto" }, ...GRADES.map(([v, t]) => el("option", { value: v, selected: (route.grading || "") === v }, t)));
  const edit = el("form", { hidden: true, onsubmit: e => { e.preventDefault(); patch({ code: codeInput.value, name: nameInput.value,
      maintainers: whoInput.value.split(";").map(m => m.trim()).filter(Boolean), everywhere: everywhere.checked, grading: gradeInput.value,
      description: aboutInput.value, description_back: aboutBack.value }); } },
    el("div", { class: "actions" }, codeInput, nextNumber, nameInput),
    el("div", { class: "sub" }, tx("A route number is given once: not one another route of ours has or had, nor one Turrutebasen has for another line. Leave the name empty to name the route after the places at its ends.")),
    el("label", { class: "sub", style: "display:block;margin-top:8px" }, tx("Maintained by, for the whole route. Several are separated by a semicolon."), whoInput),
    apart.length ? el("label", { class: "sub", style: "display:block;margin:4px 0" }, everywhere, (apart.length === 1 ? tx(" Also on the stretch that says otherwise now") : tx` Also on the ${apart.length} stretches that say otherwise now`)) : "",
    el("div", { class: "actions" }, gradeInput),
    el("label", { class: "sub", style: "display:block;margin-top:8px" }, tx`Description, ${wayThere}`, aboutInput),
    el("label", { class: "sub", style: "display:block;margin-top:8px" }, tx`Description, ${wayBack}`, aboutBack),
    el("div", { class: "actions" }, el("button", { class: "btn main" }, tx("Save")),
      el("button", { class: "btn", type: "button", onclick: () => { edit.hidden = true; } }, tx("Cancel"))));

  // What UT.no says about the route, read from its page there. Which page that is, a person says once.
  const utnoBox = el("div", {});
  const askUtno = problem => {
    const where = el("input", { type: "text", placeholder: "https://ut.no/rutebeskrivelse/…", "aria-label": tx("Address of the route's page on UT.no"), maxlength: 300, required: true, style: "flex:1;min-width:12em" });
    utnoBox.replaceChildren(el("form", { onsubmit: e => { e.preventDefault(); fromUtno(where.value); } },
      el("div", { class: "sub" }, tx`Which page on UT.no is ${route.code}? Find the route there and paste the address of its page here. It is asked for once, and kept with the route. `,
        el("a", { href: utnoSearch(route.name, route.code), target: "_blank", rel: "noopener" }, tx("Search for it")), tx(": UT.no's page says which route it is, and that is checked.")),
      problem ? el("div", { class: "error", role: "alert" }, problem) : "",
      el("div", { class: "actions" }, where, el("button", { class: "btn main" }, tx("Fetch")),
        el("button", { class: "btn", type: "button", onclick: () => utnoBox.replaceChildren() }, tx("Cancel")))));
    where.focus();
  };
  async function fromUtno(address) {
    utnoBox.replaceChildren(el("div", { class: "sub" }, tx("Reading the route's page on UT.no…")));
    let u;
    try { u = await get(`owned/routes/${route.id}/utno`, { address }); }
    catch (err) { if (utnoBox.isConnected) askUtno(err.message); return; }
    if (!utnoBox.isConnected) return;
    const [thereWay, backWay] = waysOf(route.walked);
    const takeBox = (text, way) => el("textarea", { rows: 8, maxlength: 12000, "aria-label": tx`The description to take, ${way}`,
      style: "width:100%;font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px;resize:vertical" }, text || "");
    const take = takeBox(u.this_way, thereWay), takeBack = takeBox(u.other_way, backWay), any = Boolean(u.this_way || u.other_way);
    const grading = [u.grading_there, u.grading_back].filter((g, i, all) => g && all.indexOf(g) === i).map(g => g.toLowerCase().replace(/_/g, " ")).join(tx(" one way, "));
    utnoBox.replaceChildren(
      el("h2", { class: "next" }, tx("On UT.no")),
      el("div", {}, u.code ? el("span", { class: "code" }, u.code) : "", u.code ? " " : "", u.name || tx("A route with no name"), " ",
        el("a", { href: u.address, target: "_blank", rel: "noopener" }, tx("Open the page"))),
      u.same_code ? "" : el("div", { class: "error", role: "alert" }, tx`UT.no has this as ${u.code || tx("a route with no code")}, and yours is ${route.code}. Make sure it is the same route before you take anything from it.`),
      el("dl", {},
        u.from || u.to ? el("dt", {}, tx("Between")) : "", u.from || u.to ? el("dd", {}, [u.from, u.via, u.to].filter(Boolean).join(" – ")) : "",
        u.length_m ? el("dt", {}, tx("Length")) : "", u.length_m ? el("dd", {}, tx`${km(u.length_m / 1000)} there, ${km(L.on_foot_m / 1000)} on foot here`) : "",
        grading ? el("dt", {}, tx("Grading")) : "", grading ? el("dd", {}, tx`${grading}, in UT.no's words`) : "",
        u.changed ? el("dt", {}, tx("Changed")) : "", u.changed ? el("dd", {}, new Date(u.changed).toLocaleDateString(DATES, { day: "numeric", month: "long", year: "numeric" }) + (u.public ? "" : tx(". Not shown to the public there."))) : ""),
      u.notes ? el("p", { class: "sub", style: "white-space:pre-wrap" }, u.notes) : "",
      any ? el("div", { class: "sub", style: "margin-top:6px" }, tx("UT.no describes it each way. As they would be taken; change them here first if you like.")) : el("div", { class: "sub" }, tx("UT.no has no description for it.")),
      any && !u.ways_sure ? el("div", { class: "error", role: "alert" }, tx`UT.no's ends (${[u.from, u.to].filter(Boolean).join(", ") || tx("none named")}) do not say which of its two descriptions goes which way here: check before you take them.`) : "",
      any ? el("label", { class: "sub", style: "display:block;margin-top:6px" }, thereWay, take) : "",
      any ? el("label", { class: "sub", style: "display:block;margin-top:6px" }, backWay, takeBack) : "",
      any && (route.description || route.description_back) ? el("div", { class: "sub" }, tx("They take the place of the descriptions the route has now. Undo brings those back.")) : "",
      el("div", { class: "actions" },
        any ? el("button", { class: "btn main", onclick: () => patch({ description: take.value, description_back: takeBack.value, utno_id: u.number }) }, tx("Take them as the descriptions")) : "",
        route.utno_id !== u.number ? el("button", { class: "btn", title: tx("Keeps which page on UT.no is this route's, and takes nothing from it"), onclick: () => patch({ utno_id: u.number }) }, tx("Only remember the page")) : "",
        el("button", { class: "btn", onclick: () => askUtno() }, tx("Another page")),
        el("button", { class: "btn", onclick: () => utnoBox.replaceChildren() }, tx("Close"))));
    utnoBox.scrollIntoView({ block: "nearest" });
  }

  // Discontinued: given up in the terrain and kept here. Said with why and since when.
  const D = route.discontinued, today = localDay();
  const whyInput = el("input", { type: "text", value: D ? D.why : "", placeholder: tx("Why, e.g. danger of rockfall"), "aria-label": tx("Why the route is discontinued"), maxlength: 400, required: true });
  const sinceInput = el("input", { type: "date", value: D ? D.since : today, max: today, "aria-label": tx("Discontinued since"), required: true });
  const discForm = el("form", { hidden: true, class: "actions", style: "flex-direction:column;align-items:stretch", onsubmit: e => { e.preventDefault();
      change(() => send("POST", `owned/routes/${route.id}/discontinued`, { version: route.version, why: whyInput.value, since: sinceInput.value })); } },
    el("div", { class: "sub" }, tx`${route.code} stays a route of yours, with its line and its history. It is left out of the network checks, of new routes laid out, and of what is handed to UT.no`
      + (route.sources.length ? tx("; Kartverket is asked to take its number off.") : ".")),
    whyInput, el("label", { class: "sub" }, tx("Since "), sinceInput),
    el("div", { class: "actions" }, el("button", { class: "btn main" }, D ? tx("Save") : tx("It is discontinued")),
      el("button", { class: "btn", type: "button", onclick: () => { discForm.hidden = true; } }, tx("Cancel"))));

  // Putting the route back: its own changes are taken back, however much has been done elsewhere since.
  const backBox = el("div", {});
  const goBack = (found, c) => {
    const going = found.slice(0, c.with);
    if (!confirm(tx`Take back ${going.length === 1 ? tx("this change") : tx`these ${going.length} changes`} to ${route.code}?\n\n${going.map(g => `• ${g.what}`).join("\n")}`)) return;
    change(async () => { await send("POST", `owned/routes/${route.id}/back`, { txid: c.txid });
      try { return await get(`owned/routes/${route.id}`); } catch { clearRoute(); return null; } });   // gone, if making it was taken back
  };
  async function showBack() {
    backBox.replaceChildren(el("div", { class: "sub" }, tx("Looking at what has been changed…")));
    try {
      const found = await get(`owned/routes/${route.id}/changes`);
      if (!found.length) { backBox.replaceChildren(el("div", { class: "sub" }, tx`Nothing that has been done to ${route.code} or its line can be taken back.`)); return; }
      backBox.replaceChildren(
        el("div", { class: "sub" }, tx`How far back? The change you choose and every later change to ${route.code} and its line are taken back. What was done to other routes in between stays.`),
        el("ol", { class: "log" }, ...found.map(c => el("li", {},
          el("span", {}, new Date(c.at).toLocaleString(DATES, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })),
          el("span", {}, c.what, el("span", { class: "sub" }, c.author ? `, ${c.author}. ` : ". "),
            c.in_the_way ? el("span", { class: "sub" }, tx`Not from here: ${c.in_the_way} came after and touches the same stretches. That has to be taken back first, by whoever made it or from that route's own history.`)
              : el("button", { class: "link", onclick: () => goBack(found, c) }, c.with === 1 ? tx("Take this back") : tx`Back to before this, ${c.with} changes`))))));
    } catch (err) { backBox.replaceChildren(el("div", { class: "error" }, tx`Could not look: ${err.message}`)); }
  }

  // Not published: kept here and not handed on. Said with why.
  const U = route.unpublished;
  // The manual list: what a person is to look at in the route. Said with what.
  const toManual = was => { const why = prompt(tx`What is a person to look at in ${route.code}? The maps draw it apart until it is said to be done.`, was || "");
    if (why && why.trim() && why.trim() !== was) change(() => send("PUT", `owned/routes/${route.id}/manual`, { version: route.version, why: why.trim() })); };
  const unpublish = was => { const why = prompt(tx`Why is ${route.code} not to be published? It stays a route of yours, and is left out of what is handed to UT.no${route.sources.length ? tx("; Kartverket is asked to take its number off what Turrutebasen has of it") : ""}.`, was || tx("Kept for its history"));
    if (why && why.trim() && why.trim() !== was) change(() => send("POST", `owned/routes/${route.id}/unpublished`, { version: route.version, why: why.trim() })); };

  // Who else has changed this route and not saved yet: said, so that two do not work on it without knowing.
  const othersAt = el("div", {});
  get("work/others").then(items => {
    const at = items.filter(i => i.routes.some(r => r.id === route.id));
    if (at.length && othersAt.isConnected) othersAt.replaceChildren(...at.map(i => el("div", { class: "said", style: "border-left-color:#b07d00;background:#fff7dc" },
      tx`${i.author}${i.through === "mcp" ? tx(" (through an assistant)") : i.through === "api" ? tx(" (through a script)") : ""} has ${i.changes === 1 ? tx("1 change to this route that is not saved yet.") : tx`${i.changes} changes to this route that are not saved yet.`}`)));
  }).catch(() => {});
  // Issues and notices on the route (the feature `issues`): kept and changed on the front page, told here.
  const issuesAt = el("div", {});
  meAsked.then(me => (me.features || []).includes("issues") ? get("issues", { route: route.id }) : []).then(found => {
    const open = found.filter(e => e.open), area = route.code.slice(0, 3).toLowerCase();
    if (!open.length || !issuesAt.isConnected) return;
    const link = e => el("a", { href: `/?area=${area}&view=issues&issue=${e.id}` }, e.text.length > 90 ? `${e.text.slice(0, 90)}…` : e.text);
    issuesAt.replaceChildren(...open.filter(e => e.active).map(e => el("div", { class: "said", style: "border-left-color:#c62828;background:#fdf0f0" },
        el("strong", {}, e.kind === "closed" ? tx("Closed: ") : tx("Warning: ")), link(e))),
      ...(open.some(e => !e.active) ? [el("div", { class: "sub", style: "margin:4px 0" }, tx`${many(open.filter(e => !e.active).length, "open issue", "open issues")} on this route: `,
        ...open.filter(e => !e.active).flatMap((e, i) => [i ? "; " : "", link(e)]))] : []));
  }).catch(() => {});
  const done = async () => {
    try { await send("POST", `owned/routes/${route.id}/review`, { version: route.version }); await send("POST", "work/save"); clearRoute(); await refreshOwned(); refreshEditing(); refreshArea(); }
    catch (err) { renderOwnedRoute(route, err.message); }
  };
  selected.replaceChildren(
    backBar(route.code),
    el("h2", {}, tx("Your route")),
    // A sketch: laid out roughly by a script, and not looked at. Made a route proper, the mark goes.
    route.sketch ? el("div", { style: "margin-bottom:6px" }, el("span", { class: "tag none" }, tx("sketch")),
      el("span", { class: "sub" }, tx` ${route.sketch.replace(/[.\s]+$/, "")}. Not shown unless asked for. `),
      can ? el("button", { class: "link", title: tx("Shown as any route from then on, in use or discontinued as it says"),
                           onclick: () => change(() => send("DELETE", `owned/routes/${route.id}/sketch?version=${route.version}`)) }, tx("Make it a route proper")) : "") : "",
    D ? el("div", { style: "margin-bottom:6px" }, el("span", { class: "tag none" }, tx("discontinued")),
      el("span", { class: "sub" }, tx` since ${new Date(D.since).toLocaleDateString(DATES, { day: "numeric", month: "long", year: "numeric" })}: ${D.why.replace(/[.\s]+$/, "")}. Kept here, with its history. `),
      can ? el("button", { class: "link", onclick: () => { discForm.hidden = false; whyInput.focus(); } }, tx("Change")) : "", can ? " " : "",
      can ? el("button", { class: "link", onclick: () => change(() => send("DELETE", `owned/routes/${route.id}/discontinued?version=${route.version}`)) }, tx("In use after all")) : "") : "",
    U ? el("div", { style: "margin-bottom:6px" }, el("span", { class: "tag none" }, tx("not published")),
      el("span", { class: "sub" }, tx`: ${U.why.replace(/[.\s]+$/, "")}. Kept here, and left out of what is handed to UT.no${route.sources.length ? tx("; Kartverket is asked to take its number off") : ""}. `),
      can ? el("button", { class: "link", onclick: () => unpublish(U.why) }, tx("Change")) : "", can ? " " : "",
      can ? el("button", { class: "link", onclick: () => change(() => send("DELETE", `owned/routes/${route.id}/unpublished?version=${route.version}`)) }, tx("Publish it after all")) : "") : "",
    route.manual ? el("div", { class: "manual-said" }, el("span", { class: "tag manual" }, tx("manual")),
      el("span", { class: "sub" }, ` ${route.manual} `),
      can ? el("button", { class: "link", onclick: () => toManual(route.manual) }, tx("Change")) : "", can ? " " : "",
      can ? el("button", { class: "link", title: tx("It has been looked at, or is not to be: off the manual list"),
                           onclick: () => change(() => send("DELETE", `owned/routes/${route.id}/manual?version=${route.version}`)) }, tx("Take it off the list")) : "") : "",
    el("div", {}, el("span", { class: "code", style: "font-size:19px" }, route.code), " ", name,
      route.code_provisional ? el("div", {}, el("span", { class: "tag" }, tx("temporary code")), el("span", { class: "sub" }, tx(" until a real one is assigned"))) : "",
      route.reviewed ? "" : el("div", { class: "sub" }, tx("Not done yet: nobody has said it is right."))),
    route.reviewed ? el("div", {}, el("span", { class: "tag yours" }, tx("done")), el("span", { class: "sub" }, tx(" You have said this route is right. ")),
      can ? el("button", { class: "link", onclick: () => change(() => send("POST", `owned/routes/${route.id}/review`, { version: route.version, done: false })) }, tx("Not done after all")) : "") : "",
    problem ? el("div", { class: "error", role: "alert" }, tx`That change was not saved: ${problem}`) : "",
    note ? el("div", { class: "said", role: "status" }, note) : "",
    othersAt,
    issuesAt,
    tools,
    can ? el("div", { class: "actions" },
      !route.reviewed ? el("button", { class: "btn main", title: tx("Says the route is right as it is now, saves what you have changed, and closes it"), onclick: done }, tx("Done with this route")) : "",
      el("button", { class: "btn", title: tx("Its name, code, who maintains it, its grading and its description"), onclick: () => { edit.hidden = false; codeInput.focus(); codeInput.select(); } }, tx("Change name, code, grading…"))) : "",
    edit, hands,
    describedBoth(route),
    facts, profile, mapped,
    el("h2", { class: "next" }, tx("Shape")), el("div", {}, shape),
    gaps.length ? el("ul", {}, ...gaps) : "", ends, unnamed, more,
    can ? el("div", { class: "actions" },
      el("button", { class: "btn", title: tx("Reads what UT.no says about the route from its page there. Nothing is changed until you take it."), onclick: () => (route.utno_id ? fromUtno() : askUtno()) }, tx("Fetch the description from UT.no"))) : "",
    utnoBox,
    el("h2", { class: "next" }, tx("History")),
    el("ol", { class: "log" }, ...route.history.map(e => el("li", {},
      el("span", {}, new Date(e.at).toLocaleString(DATES, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })),
      el("span", {}, (ROUTE_EVENT[e.type] || (() => e.type))(e.payload), el("span", { class: "sub" }, `, ${e.author}`))))),
    can && LINES ? el("div", { class: "actions" }, el("button", { class: "btn", title: tx("Take back the changes to this route and its line, as far back as you choose. What was done to other routes in between stays."), onclick: showBack }, tx("Put it back as it was…"))) : "",
    backBox,
    el("div", { class: "actions", style: "margin-top:12px" },
      el("button", { class: "btn", onclick: () => { if (route.bbox) map.fitBounds([[route.bbox[0], route.bbox[1]], [route.bbox[2], route.bbox[3]]], { padding: 60, maxZoom: 15, animate: !calm }); } }, tx("Show on map")),
      el("button", { class: "btn", onclick: () => beforeLeaving(clearRoute) }, can && !route.reviewed ? tx("Close, not done") : tx("Close"))),
    // What ends a route, or takes it out of sight: kept apart from closing its panel.
    can ? el("details", { class: "how", style: "margin-top:10px", open: route.length.legs ? false : "" }, el("summary", {}, tx("Discontinued, not to be published, manual, or withdrawn…")),
      el("div", { class: "actions" },
        !D && route.length.legs ? el("button", { class: "btn", title: tx("Given up in the terrain, and kept here with its history"), onclick: () => { discForm.hidden = false; whyInput.focus(); } }, tx("It is discontinued")) : "",
        !U && route.length.legs ? el("button", { class: "btn", title: tx("Kept here, and not shown to the public"), onclick: () => unpublish(null) }, tx("It is not to be published")) : "",
        !route.manual ? el("button", { class: "btn", title: tx("For a person to look at: drawn apart on the maps until it is said to be done"), onclick: () => toManual(null) }, tx("Put it on the manual list")) : "",
        LINES ? el("button", { class: route.length.legs ? "btn" : "btn main", title: tx("Takes the route out of what is yours. Undo brings it back."), onclick: () => withdrawRoute(route) }, tx("Withdraw route")) : "")) : "",
    discForm);
  selected.scrollIntoView({ block: "nearest" });
}
