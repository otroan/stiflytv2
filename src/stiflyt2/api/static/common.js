// What the pages share: making elements from data (always as text), asking the server, and moving the map.
// A page gives `map`.
// The language of the pages. English is the text in the code. Norwegian (bokmål) is looked up by it, in a table
// (`lang/nb.js`): a text in the code is marked with `tx`, and what the table does not have is said in English,
// so that a page can come into Norwegian part by part. The language is the browser's own to begin with, and the
// one chosen once a person has chosen. A page that has not loaded the table is in English whatever is chosen.
const LANGS = { en: "English", nb: "Norsk" };
const LANG = (() => {
  const kept = localStorage.getItem("stiflyt2.lang");
  return kept in LANGS ? kept : /^(nb|nn|no)\b/i.test(navigator.language || "") ? "nb" : "en";
})();
const TEXTS = LANG === "nb" && typeof NB !== "undefined" ? NB : null;
const NUMBERS = TEXTS ? "nb-NO" : "en", DATES = TEXTS ? "nb-NO" : "en-GB";      // how a number and a day are written
document.documentElement.lang = TEXTS ? "nb" : "en";
// Left with the browser too, for the pages the server makes by itself (the guide, signing an assistant in).
document.cookie = `stiflyt2_lang=${TEXTS ? "nb" : "en"}; path=/; max-age=31536000; SameSite=Lax`;
const untranslated = new Set();         // what was asked for and is not in the table: for whoever keeps the table
// A text of the page, in the language chosen: tx("Cancel"), or tx`${n} of ${m} done` with what is put in kept apart
// from the words (the table has "{0} of {1} done"). The spaces around a text are the code's, not the table's.
function tx(text, ...put) {
  const parts = typeof text === "string" ? [text] : text;
  const key = parts.reduce((said, part, i) => said + (i ? `{${i - 1}}` : "") + part, ""), core = key.trim();
  // In English, and for what has no words in it (a number, a sign), as the code has it.
  if (!TEXTS || !/\p{L}/u.test(core.replace(/\{\d+\}/g, ""))) return parts.reduce((said, part, i) => said + (i ? put[i - 1] : "") + part, "");
  let to = TEXTS[core];
  if (to === undefined) { untranslated.add(core); to = core; }
  return key.slice(0, key.length - key.trimStart().length) + to.replace(/\{(\d+)\}/g, (_, i) => put[i]) + key.slice(key.trimEnd().length);
}
// A word that came from the server (what kind of issue, which role), in the language chosen if the table has it.
// One English word that is two in Norwegian ("Done": a route gone through, an issue dealt with) says which it is: the
// table then has "Done [a route]" beside "Done".
function txAs(text, sense) {
  if (!TEXTS) return text;
  const to = TEXTS[`${text} [${sense}]`];
  if (to === undefined) untranslated.add(`${text} [${sense}]`);
  return to === undefined ? text : to;
}
const txOf = word => TEXTS && typeof word === "string" && TEXTS[word] !== undefined ? TEXTS[word] : word;
// A number of things: "1 photo", "3 photos". The table has the two forms of a noun as one entry, "photo|photos".
function many(n, one, more) {
  const forms = TEXTS && TEXTS[`${one}|${more}`];
  if (TEXTS && !forms) untranslated.add(`${one}|${more}`);
  const [single, several] = forms ? forms.split("|") : [one, more];
  return `${n.toLocaleString(NUMBERS)} ${n === 1 ? single : several}`;
}
// What stands in the page as it came (the parts, the search field): put into the language chosen, once.
function translatePage(root = document.body) {
  if (!TEXTS) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, { acceptNode: n => n.parentNode.closest("script, style") || !n.nodeValue.trim() ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
  for (let n = walker.nextNode(); n; n = walker.nextNode()) n.nodeValue = tx(n.nodeValue);
  for (const e of root.querySelectorAll("[title], [placeholder], [aria-label], [alt]"))
    for (const a of ["title", "placeholder", "aria-label", "alt"]) if (e.hasAttribute(a)) e.setAttribute(a, tx(e.getAttribute(a)));
  if (document.title) document.title = tx(document.title);
}
// The choice between the languages, for the band at the top: the one in use pressed; the other chosen, the page
// is fetched anew in it.
function langSwitch() {
  return el("span", { class: "lang-switch", role: "group", "aria-label": tx("Language") },
    ...Object.entries(LANGS).map(([k, name]) => el("button", { type: "button", "aria-pressed": String((TEXTS ? "nb" : "en") === k), title: name, lang: k,
      onclick: () => { if ((TEXTS ? "nb" : "en") !== k) { localStorage.setItem("stiflyt2.lang", k); location.reload(); } } }, k === "nb" ? "NO" : "EN")));
}
// Practice: for those who have it, a copy of everything where nothing done is real. It is chosen for the tab one is
// in: what the page asks then goes to the copy (the server sends it on), and the page says so at the top. Signing
// in and out are always the real one's.
const REAL_API = new URL("api/v1/", location.origin + "/").href;
const PRACTISING = sessionStorage.getItem("stiflyt2.practice") === "1";
const API = PRACTISING ? new URL("practice/api/v1/", location.origin + "/").href : REAL_API;
function practise(on) {
  if (on) sessionStorage.setItem("stiflyt2.practice", "1"); else sessionStorage.removeItem("stiflyt2.practice");
  location.reload();
}
// Text from the data is always inserted as text, never as HTML.
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined && v !== false) node.setAttribute(k, v);
  }
  for (const child of children) if (child !== null && child !== undefined) node.append(child);
  return node;
}
// The role switch: one who may change things can look at the pages as one who may do less. The choice is
// this tab's, and is sent with every request, so that the server answers and refuses as it would that one.
const LOOKING_AS = sessionStorage.getItem("stiflyt2.as");
const THROUGH = { "X-Stiflyt-Through": "viewer", "X-Stiflyt-Lang": TEXTS ? "nb" : "en", ...(LOOKING_AS ? { "X-Stiflyt-As": LOOKING_AS } : {}) };
const ONE_WHO = { reader: tx("a reader"), operations: tx("someone in operations"), editor: tx("an editor") };
const ROLE_SAYS = { reader: tx("reader: looks"), operations: tx("operations: changes signs, not routes"), editor: tx("editor: changes routes and signs") };
function lookAs(role) {
  if (role) sessionStorage.setItem("stiflyt2.as", role); else sessionStorage.removeItem("stiflyt2.as");
  location.reload();
}
// Practising says so on every page: the band at the top is not the real one's red, and a line under it says what
// this is, from when, and how to get back. One who may practise and is among the real routes is offered to: at the
// foot of the side, above `footer`, and, for one who only looks here, in a line under the band too (to change
// anything is then to practise). `me` is what auth/me answered: the copy's, while practising.
function practiceMark(me, footer) {
  if (document.querySelector(".practice-says, .practise")) return;
  const band = document.querySelector("header .top, header h1");
  if (!me.practice) {
    if (!me.practice_offered) return;
    const offer = words => el("button", { class: "link practise", type: "button", onclick: () => practise(true),
      title: tx("A copy of everything, where you can change what you like: nothing done there is real") }, words);
    if (!me.edits && !me.operates) band.after(el("div", { class: "practice-offer", role: "note" },
      tx("You are here to look. To try changing things, "), offer(tx("practise in a copy")), tx(": nothing done there is real.")));
    if (footer) footer.parentNode.insertBefore(el("div", { class: "practise-foot" }, offer(tx("Practise in a copy")), tx(", where nothing done is real")), footer);
    return;
  }
  document.body.classList.add("practice");
  document.title = tx`Practice: ${document.title}`;
  const made = new Date(`${me.practice}T12:00:00`), day = isNaN(made) ? me.practice : made.toLocaleDateString(DATES, { day: "numeric", month: "short", year: "numeric" });
  band.after(el("div", { class: "practice-says", role: "note" },
    el("strong", {}, tx("Practice copy. ")), tx`Made from the real routes on ${day}. Change what you like: nothing here is real, and it is gone when the copy is made anew. `,
    PRACTISING ? el("button", { type: "button", class: "link", onclick: () => practise(false) }, tx("Back to the real routes")) : ""));
}
// Practising, and the copy does not answer (it is away, or one is not in it): back to the real routes, and told why.
if (PRACTISING) fetch(new URL("auth/me", API), { headers: THROUGH })
  .then(async r => { if (r.ok || r.status === 401) return; let why = ""; try { why = (await r.json()).detail || ""; } catch {} throw new Error(why); })
  .catch(err => {
    sessionStorage.removeItem("stiflyt2.practice");
    alert(tx`You are back among the real routes: ${err.message || tx("the practice copy does not answer now")}.`);
    location.reload();
  });
// Put above a page's footer: which role the page is shown for, and the way to another. Nothing, for one who
// holds no role to step down from. `me` is what auth/me answered.
function roleSwitch(me, footer) {
  for (const old of document.querySelectorAll(".role-switch")) old.remove();
  if (!me.may_look_as || !me.may_look_as.length) return;
  const holds = me.really || me.role;
  const choose = el("select", { "aria-label": tx("Show the pages as"), style: "width:auto;padding:2px 6px;font:inherit",
      onchange: e => lookAs(e.target.value === holds ? null : e.target.value) },
    ...[holds, ...[...me.may_look_as].reverse()].map(r => el("option", { value: r, selected: r === me.role }, ROLE_SAYS[r] || r)));
  const bar = me.really
    ? el("div", { class: "role-switch", role: "status", style: "padding:8px 16px;background:#fde8d8;color:#7a2c00;font-size:13px;font-weight:500" },
        tx`Shown as ${ONE_WHO[me.role] || me.role} sees it. You are ${ONE_WHO[holds] || holds}. `, choose, " ",
        el("button", { class: "link", style: "color:inherit", onclick: () => lookAs(null) }, tx`Back to ${holds}`))
    : el("div", { class: "role-switch", style: "padding:6px 16px;border-top:1px solid var(--line);color:var(--muted);font-size:13px" },
        el("label", {}, tx("Show the pages as "), choose));
  footer.parentNode.insertBefore(bar, footer);
}
// The season the pages show: the summer's routes, or DNT's winter routes, which are routes of their own (ADR-006).
// The address says it where it says one (?season=winter); else the one last chosen, on either page.
const SEASONS = { summer: tx("Summer"), winter: tx("Winter") };
const SEASON_SIGNS = { summer: "\u2600\uFE0E", winter: "\u2744\uFE0E" };     // a sun and a snowflake, drawn as text
// A winter route on the map: a strong blue, drawn thicker than a summer route and on a white edge, so that it is not
// taken for a river or a mapped path. The same blue is --winter in common.css.
const WINTER_COLOUR = "#1739b8";
// How wide a route of ours is drawn, by the zoom, and the white edge under it: a summer route's narrow, so that on the
// map in colour it is not taken for a road or a boundary; a winter route's wider, thicker and blue as it is.
const ROUTE_WIDTH = { summer: ["interpolate", ["linear"], ["zoom"], 8, 2.5, 15, 4],
                      winter: ["interpolate", ["linear"], ["zoom"], 8, 2.6, 15, 5.5] };
const WINTER_EDGE = ["interpolate", ["linear"], ["zoom"], 8, 4.6, 15, 8.5];
const ROUTE_EDGE = { summer: ["interpolate", ["linear"], ["zoom"], 8, 4.3, 15, 6.5], winter: WINTER_EDGE };
// The colours of what is not a route walked on a path, and of what is for a person to look at: the same on every map.
const ROUTE_COLOURS = { water: "#0d3b8c", gone: "#7a8691", manual: "#ff1fce", sketch: "#8a6a3a" };     // ice: --ice
// How a route is drawn, on the front page and in the route editor alike (F11 of the review): a layer of a kind, on the
// map's own source, with what the map adds (its filter, whether it is shown at first). Over a glacier blue round dots:
// there is no path there, and it is crossed as the ice lies. Over water dark blue dashes: a boat, or a crossing. A
// discontinued route grey and dotted, plainly not one to walk; one on the manual list on a wide magenta band; a sketch
// thin, brown and dashed. And under a route walked, a white edge, apart from the roads and the rivers.
function routeLayer(kind, spec) {
  const w = (...stops) => ["interpolate", ["linear"], ["zoom"], ...stops];
  const round = { "line-cap": "round", "line-join": "round" };
  const look = {
    edge: [round, { "line-color": "#fff", "line-width": ROUTE_EDGE.summer, "line-opacity": 0.9 }],
    ice: [round, { "line-color": css("--ice"), "line-width": w(8, 2.5, 15, 5), "line-dasharray": [0, 2], "line-opacity": 0.75 }],
    water: [{ "line-join": "round" }, { "line-color": ROUTE_COLOURS.water, "line-width": w(8, 2, 15, 4), "line-dasharray": [2.5, 1.5], "line-opacity": 0.8 }],
    gone: [{ "line-join": "round" }, { "line-color": ROUTE_COLOURS.gone, "line-width": w(8, 1.5, 15, 3.5), "line-dasharray": [1, 1.6], "line-opacity": 0.85 }],
    manual: [round, { "line-color": ROUTE_COLOURS.manual, "line-width": w(6, 5, 10, 8, 15, 16), "line-opacity": 0.6 }],
    sketch: [{ "line-join": "round" }, { "line-color": ROUTE_COLOURS.sketch, "line-width": 2, "line-dasharray": [2, 2], "line-opacity": 0.8 }],
  }[kind];
  return { type: "line", ...spec, layout: { ...look[0], ...(spec.layout || {}) }, paint: { ...look[1], ...(spec.paint || {}) } };
}
// The summer, unless the address asks for the winter or it was chosen earlier in this tab: a new visit starts
// with the summer.
function seasonAsked() {
  const q = new URLSearchParams(location.search).get("season");
  return q in SEASONS ? q : sessionStorage.getItem("stiflyt2.season") === "winter" ? "winter" : "summer";
}
function seasonChosen(season) { sessionStorage.setItem("stiflyt2.season", season); }
// A sun and a snowflake in the band at the top, the season shown pressed; a click on the other chooses it. While the
// season chosen is coming (`choose` gives a promise), its sign turns: drawn anew meanwhile, the switch still says so.
let seasonComing = null;
function seasonSwitch(now, choose) {
  return el("span", { class: "season-switch", role: "group", "aria-label": tx("Which routes: the summer's or the winter's"),
                      "aria-busy": String(Boolean(seasonComing)) },
    ...Object.entries(SEASONS).map(([k, says]) => el("button", { type: "button", "aria-pressed": String(now === k),
      "aria-label": says, "data-season": k, class: seasonComing === k ? "coming" : "",
      title: k === "winter" ? tx("Winter: DNT's winter routes, staked each winter, routes of their own") : tx("Summer: the routes of the summer"),
      onclick: async e => {
        if (k === now || seasonComing) return;
        seasonComing = k;
        e.currentTarget.classList.add("coming"); e.currentTarget.parentNode.setAttribute("aria-busy", "true");
        try { await choose(k); } finally {
          seasonComing = null;
          for (const b of document.querySelectorAll(".season-switch button.coming")) { b.classList.remove("coming"); b.parentNode.setAttribute("aria-busy", "false"); }
        }
      } }, el("span", { class: "sign" }, SEASON_SIGNS[k]))));
}
// The lines of an area's routes of a season (the stretches its routes run over, each with all the routes on it),
// kept in the page: the first time all are read; after that the marks (each stretch has one, another when anything
// the map says of it has changed) and only the stretches whose mark is new. The route editor and the field page hold
// the lines of the areas they work in; the front page draws tiles (`routeTilesUrl`) and holds none.
const linesKept = {};
async function linesOfArea(season, area) {
  const key = `${season}/${area}`, kept = linesKept[key];
  const marks = await get("owned/routes.marks", { season, area }), changed = kept ? Object.keys(marks).filter(e => kept.marks[e] !== marks[e]) : null;
  let lines;
  if (!changed || changed.length > 150) lines = await get("owned/routes.geojson", { season, area });
  else {
    const fresh = changed.length ? (await get("owned/routes.geojson", { edges: changed.join(","), season })).features : [], again = new Set(fresh.map(f => f.properties.edge_id));
    lines = { type: "FeatureCollection", features: [...kept.lines.features.filter(f => f.properties.edge_id in marks && !again.has(f.properties.edge_id)), ...fresh] };
  }
  linesKept[key] = { marks, lines };
  return lines;
}
// The lines of some areas together, each stretch once (a stretch on the border is of both).
async function linesOfAreas(season, areas) {
  const seen = new Map();
  for (const lines of await Promise.all(areas.map(a => linesOfArea(season, a))))
    for (const f of lines.features) seen.set(f.properties.edge_id, f);
  return { type: "FeatureCollection", features: [...seen.values()] };
}
// Whether two boxes [west, south, east, north] overlap.
const overlaps = (a, b) => a[0] <= b[2] && a[2] >= b[0] && a[1] <= b[3] && a[3] >= b[1];
// The routes of ours as vector tiles of a season (layer "routes"), asked for with the mark of `owned/routes.version`:
// the browser keeps them until something changes. Put together as text: URL() would write the braces as %7B.
// In the winter the tiles say where each route stands on a day (`on`): a tile of a day is kept as that day's.
function routeTilesUrl(of, mark, on) { return `${API}tiles/owned/{z}/{x}/{y}.mvt?season=${of}${mark ? `&v=${mark}` : ""}${on ? `&on=${on}` : ""}`; }
// Where a winter route stands, by the `winter` of a line of the tiles: its colour on the map and its word.
// Each seen on the map's grey ground, on the winter's white edge: open the winter's own blue, staked a lighter blue, a
// day said and not come violet, nothing said a slate grey, closed a light grey.
const WINTER_SHADES = [[4, "#1739b8", "Open"], [3, "#3f86d6", "Staked"], [2, "#7a5cc4", "Not open yet"], [1, "#a3abb3", "Closed"],
                       [0, "#58687d", "No days said"]];
// What one may change, where it is limited to areas or to an association's routes (`stiflyt2.scope`): said at the
// foot of the pages. A change that reaches anything else is refused, saying so.
function mayChangeSaid(m) {
  if (!m) return "";
  const areas = m.areas ? m.areas.join(", ") : null, who = m.maintainers ? m.maintainers.join("; ") : null;
  return areas && who ? tx`You may change the routes in ${areas} that ${who} maintains. `
    : areas ? tx`You may change the routes in ${areas}. ` : tx`You may change the routes ${who} maintains. `;
}
// Not signed in any more (the session ran out, or you were taken off the list): to the sign-in, and back here.
let leaving = false;
function signIn() { if (!leaving) { leaving = true; location.href = new URL(`auth/login?next=${encodeURIComponent(location.pathname)}`, REAL_API).href; } }
async function get(path, params = {}) {
  const url = new URL(path, API);
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined) url.searchParams.set(k, v);
  const r = await fetch(url, { headers: THROUGH });
  if (r.status === 401) signIn();
  if (!r.ok) {         // what the service says, where it says something in words
    let message = `${r.status} ${r.statusText}`;
    try { const d = (await r.json()).detail; if (typeof d === "string") message = d; } catch {}
    throw new Error(message);
  }
  return r.json();
}
// A change. `more` is further request headers. A page that keeps track of what others do says so in
// `afterChange`: what it shows after a change of its own is brought up to date by whoever made it.
let afterChange = null;
async function send(method, path, body, more) {
  const r = await fetch(new URL(path, path === "auth/logout" ? REAL_API : API), { method, headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...THROUGH, ...(more || {}) }, body: body ? JSON.stringify(body) : undefined });
  if (r.status === 401) signIn();
  if (!r.ok) {
    let message = `${r.status} ${r.statusText}`;
    try { const d = (await r.json()).detail; message = typeof d === "string" ? d : JSON.stringify(d); } catch {}
    throw new Error(message);
  }
  if (afterChange) afterChange();
  return r.status === 204 ? null : r.json();
}
// A fault in a page is told to the server, where what the tool refuses is kept too: each once and at most ten, and
// not what the server answered nor a lost connection; only by one who may say what is wrong (`may`), with where they
// were (`where`). What the content security policy stopped, or would have stopped (`settings.csp`), is told so too.
function watchFaults(may, where) {
  const told = new Set();
  const tell = (message, trace) => {
    try {
      message = String(message || tx("a fault in the page")).slice(0, 2000);
      if (!may() || told.size >= 10 || told.has(message) || /^[45]\d\d |Failed to fetch|NetworkError|Load failed/.test(message)) return;
      told.add(message);
      send("POST", "feedback", { kind: "failed", what: "page", message, trace: trace ? String(trace).slice(0, 8000) : null,
                                 context: where() }).catch(() => {});
    } catch {}
  };
  window.addEventListener("error", e => tell(e.message, e.error && e.error.stack));
  window.addEventListener("unhandledrejection", e => tell(e.reason && e.reason.message || e.reason, e.reason && e.reason.stack));
  document.addEventListener("securitypolicyviolation", e => tell(`content security policy: ${e.effectiveDirective} ${e.blockedURI || "inline"}`,
                                                                  `${e.disposition} at ${e.sourceFile || location.pathname}:${e.lineNumber}`));
  return tell;
}
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
// Today where the person is, as a date field says it: not in UTC, which is yesterday until after midnight here.
const localDay = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const km = v => `${v.toLocaleString(NUMBERS, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} km`;
function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined && v !== false) node.setAttribute(k, v);
  for (const child of children) if (child !== null && child !== undefined) node.append(child);
  return node;
}
// The marks on the buttons among the map's own that switch a layer off and on, in both pages: a track somebody
// walked, and the looped square that road signs and maps mark a place worth seeing with (a heritage site).
const MARK = { width: 18, height: 18, viewBox: "0 0 18 18", "aria-hidden": "true", style: "display:block;margin:auto" };
const trackMark = () => svg("svg", MARK,
  svg("path", { d: "M3.5 14.5c1.5-5 3.5-1 5.5-5s3-1.5 5.5-6", fill: "none", stroke: "currentColor", "stroke-width": 1.6, "stroke-linecap": "round", "stroke-dasharray": "2.6 2.4" }),
  svg("circle", { cx: 3.5, cy: 14.5, r: 1.7, fill: "currentColor" }), svg("circle", { cx: 14.5, cy: 3.5, r: 1.7, fill: "currentColor" }));
const heritageMark = () => svg("svg", MARK,
  svg("path", { d: "M7 7V5.2A1.8 1.8 0 1 0 5.2 7H11V5.2A1.8 1.8 0 1 1 12.8 7H11V11H12.8A1.8 1.8 0 1 1 11 12.8V11H7V12.8A1.8 1.8 0 1 1 5.2 11H7V7",
    fill: "none", stroke: "currentColor", "stroke-width": 1.4, "stroke-linejoin": "round" }));
function go(center, zoom) {
  const to = { center, zoom: Math.max(map.getZoom(), zoom) };
  if (calm) map.jumpTo(to); else map.flyTo(to);
}
// Who else is at work in the pages now (the feature `presence`): this page says where it is every 20 seconds,
// and is told who else has a page open, which is shown in `box`. Only for one who has the feature: the others
// who have it see this one the same way.
function presence(me, box, where) {
  if (!box || !me || !me.name || !(me.features || []).includes("presence")) return;
  const PAGE = { editor: tx("route editor"), routes: "routes", signs: "signs", trips: "trips", issues: "issues", photos: "photos", reports: "reports" };
  let every = null;
  const tell = async () => {
    if (document.hidden) return;
    let others;
    try {
      const r = await fetch(new URL("here", API), { method: "POST", headers: { "Content-Type": "application/json", ...THROUGH }, body: JSON.stringify(where()) });
      if (r.status === 403) clearInterval(every);         // not for this one after all: asked from a script, say
      if (!r.ok) return;
      others = await r.json();
    } catch { return; }
    box.replaceChildren(...(others.length ? [tx("Also here now: "), ...others.flatMap((o, i) => [i ? "; " : "", el("strong", {}, o.name),
      ` (${[PAGE[o.page] || tx("a page"), o.area, o.route || o.site].filter(Boolean).join(", ")}${o.unsaved ? tx`, ${o.unsaved} not saved` : ""})`])] : []));
    box.hidden = !others.length;
  };
  every = setInterval(tell, 20000);
  tell();
  document.addEventListener("visibilitychange", () => { if (!document.hidden) tell(); });
}
// A web search for a route's page on UT.no, by the names of its ends, opened in the person's own browser: there is no
// search for it on the server (UT.no's own runs through its API, which wants a client we do not have).
function utnoSearch(name, code) {
  const words = (name || "").split(/\s+[–-]\s+/).map(w => w.trim()).filter(Boolean).map(w => `"${w}"`).join(" ") || code;
  return `https://www.google.com/search?q=${encodeURIComponent(`site:ut.no rutebeskrivelse ${words}`)}`;
}
// A route is described both ways: as it is walked (from its first end to its last) and back. Their headings, by
// the places at its ends, and the two texts under them, the way it is walked first.
function waysOf(walked) {
  const a = walked && walked.from, b = walked && walked.to;
  if (a && b && a !== b) return [`${a} → ${b}`, `${b} → ${a}`];
  return a ? [tx`From ${a}, as the route runs`, tx`From ${a}, the other way round`] : [tx("As the route is walked"), tx("The other way")];
}
function describedBoth(route, none) {
  const [there, back] = waysOf(route.walked), said = [[there, route.description], [back, route.description_back]].filter(([, t]) => t);
  if (!said.length) return none || "";
  return el("div", { class: "described" }, ...said.map(([way, text]) => el("div", { class: "way" },
    said.length > 1 || route.description_back ? el("div", { class: "way-name" }, way) : "", el("div", { class: "said", style: "white-space:pre-wrap" }, text))));
}
// The person's menu, at the right end of the red band on every page: one's initials in a ring, which open who one is
// and as what, the pages that are one's own (Admin, Assistants, On the phone), Help and About, and Sign out.
// `me` is what auth/me answered; `box` is where in the band it goes.
// The morning e-mail (the feature `digest`): switched on and off by each for themselves. It tells what others say
// on the routes of one's areas, and the notices there that end within a week.
function morningMail(me) {
  if (!(me.features || []).includes("digest") || !me.email || !me.profile) return "";
  const areas = me.profile.areas || [];
  const box = el("input", { type: "checkbox", checked: me.profile.digest ? "" : false });
  const said = el("div", { class: "person-mail-sub" });
  const tell = () => said.textContent = !me.profile.digest ? tx("What is new on the routes of your areas, each morning there is something")
    : areas.length ? tx`Of ${areas.join(", ")}, to ${me.email}` : tx("Choose your areas on the front page: until then nothing comes");
  tell();
  box.addEventListener("change", async () => {
    box.disabled = true;
    try { me.profile = await send("PUT", "profile/digest", { on: box.checked }); }
    catch (err) { box.checked = !box.checked; said.textContent = err.message; box.disabled = false; return; }
    box.disabled = false; tell();
  });
  return el("label", { class: "person-mail", title: tx("One e-mail in the morning, when there is something: the issues and notices others have said on the routes of your areas, and notices there that end within a week") },
    box, el("span", {}, tx("Morning e-mail"), said));
}

// What is wrong or missing, in the person's own words, from any page: kept on the server for whoever looks after the
// tool (the admin page), with where they were in the pages. A page may say more of where (`whereNow`).
function tellWhatIsWrong() {
  const box = el("dialog", { class: "tell-dialog" });
  const text = el("textarea", { rows: 5, maxlength: 2000, required: true, "aria-label": tx("What is wrong or missing"),
    placeholder: tx("What did you want to do, and what happened instead?") });
  const said = el("div", { role: "alert" });
  const where = () => { let more = {}; try { if (typeof whereNow === "function") more = whereNow(); } catch {} return { page: location.pathname, at: location.search, ...more }; };
  box.append(el("form", { onsubmit: async e => {
      e.preventDefault();
      const message = text.value.trim();
      if (!message) return;
      try { await send("POST", "feedback", { message, context: where() }); box.replaceChildren(el("p", {}, tx("Kept for whoever looks after the tool.")),
        el("div", { class: "actions" }, el("button", { class: "btn main", onclick: () => box.close() }, tx("Close")))); }
      catch (err) { said.className = "error"; said.textContent = tx`That was not kept: ${err.message}`; }
    } },
    el("h2", {}, tx("Something wrong or missing here?")), text,
    el("div", { class: "sub" }, tx("Where you are in the pages is noted with it.")), said,
    el("div", { class: "actions" }, el("button", { class: "btn main", type: "submit" }, tx("Send")),
      el("button", { class: "btn quiet", type: "button", onclick: () => box.close() }, tx("Cancel")))));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
  text.focus();
}

function personMenu(me, box) {
  if (!box) return;
  const has = f => (me.features || []).includes(f);
  const initials = (me.name || "").split(/\s+/).filter(Boolean).map(w => w[0]).slice(0, 2).join("").toUpperCase();
  const item = (href, words, title) => el("a", { href, role: "menuitem", title: title || "" }, words);
  // The choice of language is one's own too: in the menu, where the band has no room for it.
  const lang = document.getElementById("lang") || el("span", { id: "lang" }, langSwitch());
  const list = el("div", { class: "person-menu", role: "menu", hidden: "" },
    el("div", { class: "person-who" }, el("strong", {}, me.name || tx("Not signed in")),
      me.name ? el("div", {}, ROLE_SAYS[me.really || me.role] || me.really || me.role) : el("div", {}, tx("Read-only")),
      me.may_change ? el("div", {}, mayChangeSaid(me.may_change)) : ""),
    item("/rutenumre", tx("Route numbers"), tx("Every route number in the country, and what has it: to look among, and as an Excel list")),
    has("networks") ? item("/nett", tx("Trail networks"), tx("The marked trails near the towns, from junction to junction")) : "",
    has("admin") ? item("/admin", tx("Admin"), tx("Who is let in, as what, and what has been changed")) : "",
    me.sign_in && has("assistant") ? item("/oauth/connections", tx("Assistants"), tx("The assistants that work as you, and how one is connected")) : "",
    has("field") ? item("/felt", tx("On the phone"), tx("Stiflyt on a phone in the field: open this on the phone and put it on the home screen")) : "",
    has("routes") ? el("button", { type: "button", role: "menuitem", onclick: () => { show(false); tellWhatIsWrong(); } },
      tx("Something wrong or missing here?")) : "",
    item("/kom-i-gang", tx("Getting started"), tx("What you do on the front page: issues, reports, photos, tracks, signs and the winter")),
    item("/hjelp", tx("Help"), tx("What the pages are for, and answers to what people ask")),
    item("/om", tx("About Stiflyt"), tx("The version that is running, who made it, and the sources the map is made from")),
    el("div", { class: "person-lang" }, el("span", {}, tx("Language")), lang),
    morningMail(me),
    me.sign_in ? el("button", { type: "button", role: "menuitem", class: "person-out",
      onclick: async () => { try { await fetch(new URL("auth/logout", REAL_API), { method: "POST", headers: THROUGH }); } finally { location.href = "/"; } } },
      tx("Sign out")) : "");
  const button = el("button", { type: "button", class: "person", "aria-haspopup": "menu", "aria-expanded": "false",
    title: me.name ? tx`Signed in as ${me.name}` : tx("Read-only") }, initials || "…");
  const show = open => { list.hidden = !open; button.setAttribute("aria-expanded", String(open)); if (open) (list.querySelector("[role=menuitem]") || list).focus(); };
  button.addEventListener("click", e => { e.stopPropagation(); show(list.hidden); });
  document.addEventListener("click", e => { if (!list.hidden && !list.contains(e.target)) show(false); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !list.hidden) { show(false); button.focus(); } });
  box.replaceChildren(button, list);
}
