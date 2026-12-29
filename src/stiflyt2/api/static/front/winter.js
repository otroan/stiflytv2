"use strict";
// The winter (the feature `winter`, ops/winter.py): when each winter route is staked and open, winter by winter, and
// the tracks it was staked by. Among the routes of an area in the winter, on a winter route, and on a track. Looking
// is for everybody; saying is for one with the feature.
const hasWinter = () => (me.features || []).includes("winter");
const WINTER_STATES = { open: [tx("Open"), "tag yours"], staked: [tx("Staked"), "tag ok"], coming: [tx("Not open yet"), "tag"],
                        closed: [tx("Closed"), "tag none"], unknown: [tx("No days said"), "tag none"] };
let winterSaid = null, winterFor = null, winterProblem = null, winterOpen = false;   // the area's routes this winter
const winterChosen = new Set();                                                     // routes ticked, to say of at once
let winterRoute = null;          // what is said of the route shown: { id, got, problem }
let winterOn = null;             // the day the map and the list say where the routes stand: null, today
let staking = null;              // what the track shown is the staking of: { track, got, problem }

function winterOf(d = new Date()) { return d.getMonth() >= 6 ? d.getFullYear() + 1 : d.getFullYear(); }
// The day chosen, as YYYY-MM-DD: today, where none is.
function winterDay() {
  if (winterOn) return winterOn;
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function dayShort(iso) { return iso ? new Date(`${iso}T12:00:00`).toLocaleDateString(DATES, { day: "numeric", month: "short" }) : ""; }

// What is said of a route one winter, in a sentence: staked, open from and until, and the word on it.
function periodSaid(p) {
  if (!p) return "";
  const open = p.opens && p.closes ? tx`Open ${dayShort(p.opens)} – ${dayShort(p.closes)}.` : p.opens ? tx`Open from ${dayShort(p.opens)}.` : p.closes ? tx`Open until ${dayShort(p.closes)}.` : "";
  return [p.staked_on ? tx`Staked ${dayShort(p.staked_on)}.` : "", open, p.note || ""].filter(Boolean).join(" ") || tx("No days said.");
}

function loadWinter(force) {
  if (season !== "winter" || !area) return;
  const key = `${area}|${winterOf()}|${winterDay()}`;
  if (!force && winterFor === key) return;
  winterFor = key;
  get("winter/periods", { area, on: winterDay() }).then(got => { if (winterFor === key) { winterSaid = got; winterProblem = null; render(); } })
    .catch(err => { if (winterFor === key) { winterProblem = err.message; render(); } });
}
function winterHere() { return winterSaid && winterFor === `${area}|${winterOf()}|${winterDay()}` ? winterSaid : null; }
// The day to show: the list says where the routes stand that day, and the map is drawn so.
function winterDayChosen(on) {
  winterOn = on && on !== winterDay() ? on : null;
  loadWinter(true);
  showLines().catch(() => {});
}
// What the colours of the winter's lines say, and the day they are of.
function winterKey() {
  const today = !winterOn;
  return el("div", { class: "winter-key" },
    el("label", { class: "sub" }, tx("Where they stand on"), " ",
      el("input", { type: "date", value: winterDay(), "aria-label": tx("The day the map and the list are of"), onchange: e => winterDayChosen(e.target.value) }),
      today ? "" : el("button", { type: "button", class: "link", onclick: () => winterDayChosen(null) }, tx("today"))),
    el("div", { class: "swatches" }, ...WINTER_SHADES.map(([, colour, word]) => el("span", { class: "swatch" },
      el("i", { style: `background:${colour}` }), tx(word)))));
}

// Where a route stands this winter, as a tag in the list of the area's routes.
function winterChip(id) {
  const W = winterHere(), r = W && W.routes.find(x => x.id === id);
  if (!r || r.state === "unknown") return "";
  const [word, cls] = WINTER_STATES[r.state];
  return el("span", { class: cls, title: periodSaid(r) }, r.state === "coming" && r.opens ? tx`Opens ${dayShort(r.opens)}` : word);
}

// The days to say of routes: staked, open from, open until, a word. What is left empty is not changed.
function periodForm(routes, winter, prefill, done) {
  const p = prefill || {};
  const input = (name, value, label) => el("label", { class: "sub" }, label, el("input", { type: "date", name, value: value || "",
    min: `${winter - 1}-07-01`, max: `${winter}-06-30` }));
  const said = el("div", { class: "sub" });
  const form = el("form", { class: "winter-form", onsubmit: async e => {
    e.preventDefault();
    const body = { routes, winter };
    for (const k of ["staked_on", "opens", "closes"]) if (form.elements[k].value) body[k] = form.elements[k].value;
    if (form.elements.note.value.trim()) body.note = form.elements.note.value.trim();
    if (Object.keys(body).length === 2) { said.textContent = tx("Say a day, or a word."); return; }
    await winterSend(() => send("PUT", "winter/periods", body), done, said);
  } },
    input("staked_on", p.staked_on, tx("Staked")), input("opens", p.opens, tx("Open from")), input("closes", p.closes, tx("Open until")),
    el("label", { class: "sub" }, tx("A word"), el("input", { type: "text", name: "note", maxlength: 400, value: p.note || "", placeholder: tx("e.g. staked as far as the lake only") })),
    el("div", { class: "actions" },
      el("button", { class: "btn main" }, routes.length === 1 ? tx("Keep") : tx`Keep for the ${routes.length} routes`),
      el("button", { type: "button", class: "btn quiet", title: tx("Take away the days and the word said of them this winter"),
        onclick: () => { if (confirm(tx("Take away what is said of them this winter? Undo brings it back."))) winterSend(() => send("PUT", "winter/periods", { routes, winter, staked_on: null, opens: null, closes: null, note: null }), done, said); } },
        tx("Take it away"))),
    el("div", { class: "sub" }, tx("A field left empty is not changed.")), said);
  return form;
}
async function winterSend(act, done, said) {
  try { await act(); winterRoute = null; staking = null; loadWinter(true); showLines().catch(() => {}); if (done) done(); render(); }
  catch (err) { said.textContent = err.message; said.className = "error"; }
}

// Among the routes of an area in the winter: where each stands this winter, and (for one who keeps the days) the
// form to say them, for the routes ticked.
function winterFold() {
  if (season !== "winter" || !area) return "";
  loadWinter();
  const W = winterHere();
  const C = W && W.counts;
  const summary = W ? tx`The winter ${W.winter}: ${C.open} open, ${C.staked} staked, ${C.coming} not open yet, ${C.closed} closed, ${C.unknown} with no days said`
    : tx`The winter ${winterOf()}`;
  if (!W) return el("details", { class: "winter-fold" }, el("summary", {}, summary), el("div", { class: winterProblem ? "error" : "sub" }, winterProblem || tx("Loading…")));
  const keep = hasWinter(), chosen = W.routes.filter(r => winterChosen.has(r.id));
  const tick = r => el("input", { type: "checkbox", checked: winterChosen.has(r.id) ? "" : false, "aria-label": tx`Choose ${r.code}`,
    onclick: e => e.stopPropagation(), onchange: e => { if (e.target.checked) winterChosen.add(r.id); else winterChosen.delete(r.id); render(); } });
  return el("details", { class: "winter-fold", open: winterOpen ? "" : false, ontoggle: e => { winterOpen = e.target.open; } },
    el("summary", {}, summary),
    el("div", { class: "sub" }, tx("When each winter route is staked and open, as the area contact says. UT.no is to read them from here.")),
    winterKey(),
    el("div", { class: "actions" }, el("a", { class: "btn", href: new URL(`winter/map/${area}?paper=A3${TEXTS ? "&lang=nb" : ""}`, API).href, target: "_blank", rel: "noopener",
      title: tx("The area's staked routes on one sheet, with the kilometres between the huts and what kind each hut is") }, tx("Staking map, to print"))),
    keep ? el("div", { class: "actions" },
      el("button", { class: "btn quiet", onclick: () => { W.routes.forEach(r => winterChosen.add(r.id)); render(); } }, tx("Choose all")),
      chosen.length ? el("button", { class: "btn quiet", onclick: () => { winterChosen.clear(); render(); } }, tx("Choose none")) : "",
      el("button", { class: "btn quiet", title: tx("Take back your latest change in operations"), onclick: winterUndo }, tx("Undo"))) : "",
    keep && chosen.length ? periodForm(chosen.map(r => r.id), W.winter, chosen.length === 1 ? chosen[0] : null, () => winterChosen.clear()) : "",
    el("ul", { class: "winter-list" }, ...W.routes.map(r => el("li", { class: "hit", tabindex: 0, onclick: () => showRoute(r.code), onkeydown: enter(() => showRoute(r.code)),
        onmouseenter: () => pointRoute(r.id), onmouseleave: () => pointRoute(null) },
      keep ? tick(r) : "",
      el("span", { class: "code" }, r.code),
      el("span", { class: "grow" }, r.name || "", el("div", { class: "sub" }, r.state === "unknown" && !r.note ? "" : periodSaid(r),
        r.tracks.length ? ` ${tx`Staking track: ${r.tracks.map(t => t.name).join(", ")}.`}` : "")),
      el("span", { class: WINTER_STATES[r.state][1] }, WINTER_STATES[r.state][0])))));
}
async function winterUndo() {
  try {
    const would = (await get("winter/undo")).last;
    if (!would) { alert(tx("There is nothing of yours to undo.")); return; }
    if (!confirm(tx`Take back: ${would.what}?`)) return;
    await send("POST", "winter/undo", { txid: would.txid });
    winterRoute = null; staking = null; loadWinter(true); showLines().catch(() => {}); render();
  } catch (err) { alert(err.message); }
}

// On a winter route: this winter, the tracks it was staked by, the winters before; for one who keeps the days, the
// form to say this winter's.
function routeWinter(r) {
  if (season !== "winter") return [];
  if (!winterRoute || winterRoute.id !== r.id) {
    const mine = winterRoute = { id: r.id, got: null, problem: null };
    get(`winter/routes/${r.id}`).then(got => { if (winterRoute === mine) { mine.got = got; render(); } })
      .catch(err => { if (winterRoute === mine) { mine.problem = err.message; render(); } });
  }
  const W = winterRoute.got;
  if (!W) return winterRoute.problem ? [el("div", { class: "error" }, winterRoute.problem)] : [];
  const T = W.this, [word, cls] = WINTER_STATES[T.state];
  const tracks = list => list.length ? el("div", { class: "sub" }, tx("Staked by:"), " ", ...list.flatMap((t, i) => [i ? ", " : "",
    el("button", { class: "link", onclick: () => visit({ view: "tracks", track: t.track, route: null }) }, t.name)])) : "";
  return [
    el("h2", { class: "next" }, tx`The winter ${W.winter}`, " ", el("span", { class: cls }, word)),
    el("div", {}, periodSaid(T), T.updated_by ? el("span", { class: "sub" }, ` ${tx`Said by ${T.updated_by}.`}`) : ""),
    tracks(T.tracks),
    hasWinter() ? el("details", { class: "winter-say" }, el("summary", {}, tx("Say when it is staked and open")),
      periodForm([r.id], W.winter, T, null)) : "",
    W.before.length ? el("details", {}, el("summary", {}, tx("The winters before")),
      el("ul", {}, ...W.before.map(b => el("li", {}, el("strong", {}, `${b.winter}: `), periodSaid(b), tracks(b.tracks))))) : ""];
}

// On a track: the winter routes it is the staking of, and those it follows, to be tied to it.
function trackStaking(t) {
  if (!staking || staking.track !== t.id) {
    const mine = staking = { track: t.id, got: null, problem: null };
    get(`winter/tracks/${t.id}`).then(got => { if (staking === mine) { mine.got = got; render(); } })
      .catch(err => { if (staking === mine) { mine.problem = err.message; render(); } });
  }
  const S = staking.got, keep = hasWinter();
  if (!S) return [];
  const tied = new Set(S.routes.map(r => r.id)), more = S.follows.filter(r => !tied.has(r.id));
  if (!S.routes.length && !(keep && more.length)) return [];
  const said = el("div", { class: "sub" });
  const tie = ids => winterSend(() => send("POST", `winter/tracks/${t.id}`, { routes: ids, winter: S.winter }), null, said);
  return [
    el("h2", { class: "next" }, tx`Staking, the winter ${S.winter}`),
    S.routes.length ? el("div", {}, tx("Where these were staked:"), " ", ...S.routes.flatMap((r, i) => [i ? ", " : "",
      el("button", { class: "link", onclick: () => visit({ view: "routes", route: r.code, track: null }) }, r.code),
      keep ? el("button", { class: "btn quiet", title: tx`Not the staking of ${r.code} after all`,
        onclick: () => winterSend(() => send("DELETE", `winter/tracks/${t.id}/${r.id}`), null, said) }, "×") : ""])) : "",
    keep && more.length ? el("div", { class: "actions" }, el("span", { class: "sub" }, tx("It follows:"), " "),
      ...more.map(r => el("button", { class: "btn", title: tx`Say it is where ${r.code} was staked this winter`, onclick: () => tie([r.id]) }, r.code)),
      more.length > 1 ? el("button", { class: "btn main", onclick: () => tie(more.map(r => r.id)) }, tx`All ${more.length}`) : "") : "",
    keep && more.length ? el("div", { class: "sub" }, tx("A route not said to be staked this winter is said to be staked the day the track was walked.")) : "",
    said];
}
