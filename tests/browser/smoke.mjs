// A walk through both pages in a real browser, with real clicks: the front page (areas, an area, a route,
// the signs) and the route editor. It changes nothing: every request but GET is stopped before it leaves.
// With STIFLYT2_EDIT=1, and only then, it goes on to change a route's name and take that back and bring it
// back, to try undo and redo: for a viewer on the test database (run.sh asks for it), never the real one.
//
//   node tests/browser/smoke.mjs http://localhost:8113/
//
// Needs Node 22 or newer and Chrome (CHROME names another binary). Against a service with sign-in,
// STIFLYT2_TOKEN is sent as a bearer token to that address only. Exits 1 when a check fails, when the
// page throws, or when one of the service's own addresses answers with an error.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const HOME = new URL(process.argv[2] || "http://localhost:8100/").href, TOKEN = process.env.STIFLYT2_TOKEN || "";
const EDIT = process.env.STIFLYT2_EDIT === "1" && !TOKEN;
let editing = false;
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PORT = 9400 + Math.floor(Math.random() * 500);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const profile = mkdtempSync(join(tmpdir(), "stiflyt2-smoke-"));
// The walk reads the pages in English: the browser is one set to English, whatever the machine it runs on is set to.
const chrome = spawn(CHROME, ["--headless=new", "--no-first-run", "--lang=en-US", "--accept-lang=en-US", `--user-data-dir=${profile}`, `--remote-debugging-port=${PORT}`, "--window-size=1500,1050", "about:blank"], { stdio: "ignore" });
// The browser goes when the walk ends, also when it is stopped or fails half-way, and then its profile: not before,
// as a browser writes to it while it goes.
const gone = new Promise(r => chrome.once("exit", r));
const quit = async code => { chrome.kill(); await Promise.race([gone, sleep(5000)]); try { rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); } catch {} process.exit(code); };
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(signal, () => quit(1));
for (const fault of ["uncaughtException", "unhandledRejection"]) process.on(fault, e => { console.error(e); quit(1); });
process.on("exit", () => chrome.kill());
let target;
for (let i = 0; i < 60 && !target; i++) { await sleep(500); try { target = (await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()).find(t => t.type === "page"); } catch {} }
if (!target) { console.error("Chrome did not start"); await quit(2); }
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r));
let seq = 0;
const waiting = new Map(), thrown = [], refused = [], stopped = [], failed = [], asked = [], said = [], policed = [];
let pretend = null;         // what the service is made to say about who else is here
let hutRefused = false;     // a second place beside a hut was tried, and refused as it should be
let holdBack = null;        // requests to the service that are let through only after a moment
const send = (method, params = {}) => new Promise(r => { waiting.set(++seq, r); ws.send(JSON.stringify({ id: seq, method, params })); });
ws.addEventListener("message", m => {
  const d = JSON.parse(m.data);
  if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d.result); waiting.delete(d.id); }
  // A box the page puts up (alert, confirm) would stop everything here: it is answered yes, and told of below.
  if (d.method === "Page.javascriptDialogOpening") { said.push(d.params.message); send("Page.handleJavaScriptDialog", { accept: true }); }
  if (d.method === "Runtime.exceptionThrown") thrown.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  // What the content security policy stopped, or would have stopped where it only reports: the browser logs it.
  if (d.method === "Log.entryAdded" && /Content Security Policy/.test(d.params.entry.text)) policed.push(d.params.entry.text.slice(0, 300));
  if (d.method === "Network.responseReceived" && d.params.response.url.startsWith(HOME) && d.params.response.status >= 400 && !d.params.response.url.endsWith("/favicon.ico"))
    refused.push(`${d.params.response.status} ${d.params.response.url.slice(HOME.length - 1)}`);
  if (d.method === "Fetch.requestPaused") {
    const q = d.params.request;
    asked.push(q.url.slice(HOME.length - 1));
    // Somebody else at work, for the page to show: the answer is made up here. With a token it is always made up
    // here, nobody else: the service takes where a page is only from a page a person has open, and keeps the refusal.
    if ((pretend || TOKEN) && /\/api\/v1\/here$/.test(q.url)) { send("Fetch.fulfillRequest", { requestId: d.params.requestId, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "application/json" }], body: Buffer.from(JSON.stringify(pretend || [])).toString("base64") }); return; }
    // (Planning a trip, saying where the page is, and asking which way a post's signs would point from a spot are
    // asked with POST and keep nothing: they are let through, as a look is.)
    if (q.method !== "GET" && !editing && !/\/api\/v1\/(trips\/plan|planner\/plan|planner\/estimate|planner\/heights|here|signs\/posts\/[^/]+\/arrows)$/.test(q.url)) { stopped.push(`${q.method} ${q.url.slice(HOME.length - 1)}`); send("Fetch.failRequest", { requestId: d.params.requestId, errorReason: "BlockedByClient" }); return; }
    const go = () => send("Fetch.continueRequest", { requestId: d.params.requestId, headers: [...Object.entries(q.headers).map(([name, value]) => ({ name, value })), ...(TOKEN ? [{ name: "Authorization", value: `Bearer ${TOKEN}` }] : [])] });
    // What is held back (holdBack) comes a moment later: to see what a page shows while it waits.
    if (holdBack && holdBack.test(q.url)) setTimeout(go, 1500); else go();
  }
});
const js = async expr => { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); return !r ? undefined : r.exceptionDetails ? `EXCEPTION ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}` : r.result.value; };
const until = async (expr, seconds = 30) => { for (let i = 0; i < seconds * 4; i++) { if (await js(expr) === true) return true; await sleep(250); } return false; };
const mouse = (type, x, y, buttons = 0) => send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons, clickCount: 1 });
const click = async at => { await mouse("mouseMoved", at.x, at.y); await mouse("mousePressed", at.x, at.y, 1); await mouse("mouseReleased", at.x, at.y); };
const centre = async sel => JSON.parse(await js(`(() => { const e = ${sel}; if (!e) return "null"; e.scrollIntoView({ block: "center" }); const r = e.getBoundingClientRect(); return JSON.stringify({ x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) }); })()`));
// A lens under Routes, or a kind of plan under Plan: its row is there once its part is open.
const LENSES = { "lens-routes": "routes", "tab-issues": "issues", "tab-reports": "reports", "tab-photos": "photos", "tab-tracks": "tracks", "tab-landowners": "landowners",
                 "tab-authorities": "authorities", "tab-planner": "planner", "tab-trips": "trips" };
const toPart = async id => {
  const v = LENSES[id], plan = v === "planner" || v === "trips", top = plan ? "tab-plan" : "tab-routes", row = plan ? "plans" : "lenses";
  if (await js(`view === ${JSON.stringify(v)}`)) return true;
  if (await js(`document.getElementById("${row}").hidden`)) {
    await clickOn(`document.getElementById("${top}")`);
    await until(`partOf(view) === ${JSON.stringify(plan ? "plan" : "routes")}`, 15);
    if (await js(`view === ${JSON.stringify(v)}`)) return true;
  }
  return clickOn(`document.getElementById("${id}")`);
};
const clickOn = async sel => { const at = await centre(sel); if (!at) return false; await click(at); return true; };
const text = sel => js(`(document.querySelector(${JSON.stringify(sel)}) || {}).innerText || ""`);
const onMap = expr => js(`(() => { const c = ${expr}; if (!c) return "null"; const p = map.project(c), r = document.getElementById("map").getBoundingClientRect(); return JSON.stringify({ x: Math.round(r.left + p.x), y: Math.round(r.top + p.y) }); })()`).then(JSON.parse);
const check = (what, ok, said = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${what}${said ? `: ${String(said).replace(/\s+/g, " ").slice(0, ok ? 110 : 500)}` : ""}`); if (!ok) failed.push(what); };
const open = async address => { await send("Page.navigate", { url: new URL(address, HOME).href }); };

await send("Runtime.enable"); await send("Page.enable"); await send("Network.enable"); await send("Log.enable");
await send("Fetch.enable", { patterns: [{ urlPattern: `${HOME}*` }] });

// The front page: the areas come first; for one whose profile names areas, the first of them, and the areas a step back.
await open("");
await until(`typeof me !== "undefined" && me.name !== undefined && (document.querySelectorAll("#panel li.hit.area").length > 0 || Boolean(area))`, 30);
const profiled = await js(`Boolean(me.profile && me.profile.areas.length)`);
if (profiled) {
  check("the front page opens with the first of one's areas", await until(`area === me.profile.areas[0]`, 20), await js("location.search"));
  await js(`visit({ area: null, route: null, site: null })`);
}
check("the front page lists the areas", await until(`document.querySelectorAll("#panel li.hit.area").length > 0`), await text("#panel"));
// The person's menu at the right end of the band: who one is, and one's own pages, Help, About and Sign out.
await until(`Boolean(document.querySelector("header button.person"))`, 10);
await js(`document.querySelector("header button.person").click()`);
check("the person menu opens from the band, with who one is, Help and About", await until(`!document.querySelector(".person-menu").hidden
  && /Help/.test(document.querySelector(".person-menu").textContent) && /About Stiflyt/.test(document.querySelector(".person-menu").textContent)`, 5), await text(".person-menu"));
await js(`document.body.click()`);
check("and a click elsewhere closes it", await until(`document.querySelector(".person-menu").hidden`, 5));
// What is wrong or missing, from the menu: a form of its own over the page, closed again unsent.
if (await js(`(me.features || []).includes("routes")`)) {
  await js(`document.querySelector("header button.person").click()`);
  await clickOn(`[...document.querySelectorAll(".person-menu [role=menuitem]")].find(b => /Something wrong or missing/.test(b.textContent))`);
  check("the menu offers to say what is wrong or missing, with where one is", await until(`Boolean(document.querySelector("dialog.tell-dialog[open] textarea"))
    && /Getting started/.test(document.querySelector(".person-menu").textContent)`, 5), await text("dialog.tell-dialog"));
  await clickOn(`[...document.querySelectorAll("dialog.tell-dialog button")].find(b => b.textContent === "Cancel")`);
  check("and Cancel closes it, sending nothing", await until(`!document.querySelector("dialog.tell-dialog")`, 5));
}
check("the areas are listed by the associations that maintain them, the ten with most kilometres first, one open, the rest folded under one",
  await until(`areas.every(a => !(a.associations || []).length) || (() => {
    const g = byAssociation(), shown = [...document.querySelectorAll("#panel > details.association")];
    return g.length > 0 && shown.length >= Math.min(LARGEST, g.length) && shown.length <= LARGEST + 1
      && shown.some(d => d.open) && g.every((x, i) => i === 0 || g[i - 1].m >= x.m)
      && (g.length <= shown.length || Boolean(document.querySelector("#panel > details.associations")));
  })()`, 10),
  await js(`JSON.stringify(byAssociation().map(g => [g.name, g.areas.length, Math.round(g.m / 1000)]))`));
// The photos on the map are out of the way of the clicks on routes and sign sites, until the photos are tried.
await js(`(() => { if (typeof photosShown !== "undefined") { photosShown = false; drawPhotos(); } })()`);
check("routes is the part that is open, and the basket is out of the way", await js(`document.getElementById("tab-routes").getAttribute("aria-current") === "page" && getComputedStyle(document.getElementById("basket")).display === "none"`));
check("the routes are on the map", await until(`shownLines().features.length > 0 && styled`));
// The search: a route by its code, opened where it is; and a place, the map gone there.
{
  const type = q => js(`(() => { const s = document.getElementById("search"); s.focus(); s.value = ${JSON.stringify(q)}; s.dispatchEvent(new Event("input", { bubbles: true })); })()`);
  const first = await js(`get("search/routes", { q: "bre" }).then(r => r.length ? r[0].code : null)`);
  check("there are routes of ours to search for", Boolean(first));
  if (first) {
    await type(first);
    check("the search finds a route by its code", await until(`!document.getElementById("search-found").hidden && [...document.querySelectorAll("#search-found li.hit .code")].some(e => e.textContent === ${JSON.stringify(first)})`, 15),
      await text("#search-found"));
    await js(`document.getElementById("search").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }))`);
    check("and Enter opens it, in its area, from wherever one is", await until(`route === ${JSON.stringify(first)} && area === "bre" && Boolean(shownRoute && shownRoute.detail) && document.getElementById("search-found").hidden`, 20), await js("location.search"));
    await js("history.back()");
    check("and the browser's back goes back to where one was", await until(`route === null && area === null`, 15), await js("location.search"));
  }
  await type("Sprongdalshytta");
  check("the search finds a place by its name", await until(`[...document.querySelectorAll("#search-found li.hit")].some(e => /^Sprongdalshytta/.test(e.textContent))`, 15), await text("#search-found"));
  await js(`[...document.querySelectorAll("#search-found li.hit")].find(e => /^Sprongdalshytta/.test(e.textContent)).dispatchEvent(new MouseEvent("mousedown", { bubbles: true }))`);
  check("and the map goes there, saying what it is", await until(`Boolean(searchPin) && searchPin.isOpen() && /Sprongdalshytta/.test(searchPin.getElement().textContent)`, 15));
  await js("searchPin.remove()");
}
check("at the top three parts, and under the routes the lenses one has", await js(`[...document.querySelectorAll("nav[aria-label='Parts of Stiflyt'] a")].filter(a => !a.hidden).map(a => a.textContent).join(",") === "Routes,Signs,Plan"
  && !document.getElementById("lenses").hidden && document.getElementById("lens-routes").getAttribute("aria-current") === "page" && document.getElementById("plans").hidden`),
  await js(`[...document.querySelectorAll("header nav a")].filter(a => !a.hidden).map(a => a.textContent).join(",")`));

// Your areas (the profile): chosen and saved, listed first, and the front page opens with the first of them. And a route
// added to an area from another counts there, also on the map.
if (EDIT) {
  editing = true;
  await clickOn(`[...document.querySelectorAll("#panel button")].find(b => /areas…$/.test(b.textContent))`);
  await until(`Boolean(choosingAreas)`, 5);
  const mine = await js(`areas[areas.length - 1].area`);
  await js(`[...document.querySelectorAll("#panel li.area")].find(li => li.querySelector(".code").textContent === ${JSON.stringify(mine)}).querySelector("input").click()`);
  await js(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Save your areas").click()`);
  check("your areas are saved, and listed first", await until(`!choosingAreas && me.profile.areas[0] === ${JSON.stringify(mine)} && /Your areas/.test(document.getElementById("panel").textContent)`, 10), await text("#panel"));
  await open("");
  check("the front page opens with the first of your areas", await until(`typeof area !== "undefined" && area === ${JSON.stringify(mine)} && Boolean(over)`, 20), await js("location.search"));
  const lent = await js(`over.routes[0].code`);
  await js(`(async () => { await send("POST", "areas/xyz/added", { code: ${JSON.stringify(lent)} }); areas = await get("owned/areas"); await showLines(); })()`);
  check("a route added to another area counts there, in the areas and on the map", await until(`areas.some(a => a.area === "xyz" && a.routes === 1)
    && shownLines().features.some(f => f.properties.codes_in_use.includes("|" + ${JSON.stringify(lent)} + "|") && f.properties.areas.includes("|xyz|"))`, 10));
  // In that area its reports list has it; taken out in the page, every list of the area follows at once.
  await js(`visit({ area: "xyz", view: "reports", route: null, site: null })`);
  check("the area it was added to lists it among its routes to report on", await until(`reportsFor === "xyz" && upkeep.some(r => r.code === ${JSON.stringify(lent)})`, 15));
  await js(`visit({ view: "routes" })`);
  await until(`view === "routes" && Boolean(over) && Boolean([...document.querySelectorAll("#panel details button.link")].find(b => b.textContent === "take out"))`, 15);
  await js(`[...document.querySelectorAll("#panel details button.link")].find(b => b.textContent === "take out").click()`);
  check("taken out in the page, the area's reports list follows at once", await until(`Array.isArray(upkeep) && !upkeep.some(r => r.code === ${JSON.stringify(lent)})
    && !areas.some(a => a.area === "xyz")`, 15));
  await js(`(async () => { await send("PUT", "profile", { areas: [] }); me.profile = { areas: [], maintainer: null }; visit({ area: null, route: null, site: null }); })()`);
  await until(`area === null && document.querySelectorAll("#panel li.hit.area").length > 0`, 10);
  editing = false;
}

// An area pointed at in the list: its routes stand out on the map, and stop when it is left.
{
  const at = await centre(`document.querySelector("#panel li.hit.area")`), which = await js(`document.querySelector("#panel li.hit.area .code").textContent`);
  await mouse("mouseMoved", at.x, at.y);
  check("an area pointed at has its routes stand out on the map", await until(`JSON.stringify(map.getFilter("route-hot")).includes("|${which}|")
    && map.querySourceFeatures("routes", { sourceLayer: "routes" }).some(f => f.properties.areas.includes("|${which}|"))`, 10), await js(`JSON.stringify(map.getFilter("route-hot"))`));
  await mouse("mouseMoved", 150, 12);            // up on the band: over the map an area by the pointer stands out
  check("and no longer when it is left", await until(`JSON.stringify(map.getFilter("route-hot")).includes("|none|")`, 10));
}
// An area: what its routes add up to, and the routes.
// The area by the pointer on the map: it stands out with its name, a click beside its routes opens it, and back.
{
  await until(`map.loaded() && !map.isMoving()`, 15); await sleep(800);       // where a spot is on the screen holds while the map stands still
  const spot = await js(`(() => { const r = document.getElementById("map").getBoundingClientRect(); for (const f of map.queryRenderedFeatures({ layers: AREA_LINES })) for (const c of f.geometry.coordinates.flat(f.geometry.type === "LineString" ? 0 : 1)) {
    const p = map.project(c); if (p.x > 80 && p.y > 120 && p.x < r.width - 120 && p.y < r.height - 80) return JSON.stringify(c); } return null; })()`);
  if (spot) {
    const at = await onMap(spot), beside = { x: at.x + 9, y: at.y + 9 };
    await mouse("mouseMoved", beside.x + 3, beside.y + 3); await sleep(200);
    await mouse("mouseMoved", beside.x, beside.y);
    check("pointing beside an area's routes on the map, the area stands out and is named", await until(`Boolean(pointedOnMap) && JSON.stringify(map.getFilter("route-hot")).includes("|" + pointedOnMap + "|") && /Click to open the area/.test((document.querySelector(".map-tip") || {}).textContent || "")`, 5), await js(`JSON.stringify([pointedOnMap, area, view, placing, map.isMoving(), tipSays, (document.querySelector(".map-tip") || {}).textContent])`));
    check("the areas' names are on the map", await js(`map.getSource("area-names")._data.features.length === areas.filter(a => a.middle).length && areas.length > 0`));
    await click(beside);
    check("a click there opens the area", await until(`Boolean(area) && Boolean(over)`, 15), await js(`String(area)`));
    await js(`visit({ area: null, route: null })`);
    await until(`area === null && Boolean(document.querySelector("#panel li.hit.area"))`, 10);
  }
}
check("an area can be clicked", await clickOn(`document.querySelector("#panel li.hit.area")`));
check("the area shows its numbers and its routes", await until(`document.querySelectorAll("#panel dl.facts dt").length >= 4 && document.querySelectorAll("#panel li.hit").length > 0 && Boolean(found)`), await text("#panel dl.facts"));
check("the address says which area", (await js("location.search")).includes("area="), await js("location.search"));
const row = await centre(`document.querySelector("#panel li.hit")`);
await mouse("mouseMoved", row.x, row.y); await sleep(300);
check("pointing at a route in the list shows it on the map", await js(`JSON.stringify(map.getFilter("route-hot")).includes(over.routes[0].id)`));

// A route: length, climb, grading, description.
await click(row);
check("a click on a route opens it", await until(`Boolean(route) && Boolean(shownRoute && shownRoute.detail) && document.querySelector("#panel h2 .code") !== null`), await text("#panel h2"));
if (await js(`hasReports()`)) {
  // Another lens with the route open: the route stays open, seen through it; and back.
  const opened = await js("route");
  await clickOn(`document.getElementById("tab-reports")`);
  check("a lens chosen with a route open keeps the route open, seen through it", await until(`view === "reports" && route === ${JSON.stringify(opened)} && Boolean(shownRoute)`, 15), await js("location.search"));
  await js("history.back()");
  check("and the browser's back goes back to the overview, the route still open", await until(`view === "routes" && route === ${JSON.stringify(opened)} && Boolean(shownRoute && shownRoute.detail)`, 15), await js("location.search"));
}
check("the route says what it climbs, or that it is not known yet", await until(`(() => { const dt = [...document.querySelectorAll("#panel dl.facts dt")].find(d => d.textContent === "Climbs"); return Boolean(dt) && dt.nextElementSibling.innerText.trim().length > 3; })()`), await text("#panel dl.facts"));
await until(`Boolean(shownRoute && shownRoute.height)`, 25);        // heights not kept yet are asked for while one waits
if (await js(`Boolean(shownRoute && shownRoute.height && shownRoute.height.known_m > 0)`)) {
  check("the height profile is drawn", await until(`Boolean(document.querySelector("#panel .profile svg"))`, 5));
  // The route's photos and reports come after it, and draw the side anew: the spot is pointed at again until it holds.
  let spotted = false;
  for (let i = 0; i < 10 && !spotted; i++) {
    const at = await centre(`document.querySelector("#panel .profile svg")`);
    await mouse("mouseMoved", at.x + i % 2, at.y); await sleep(300);
    spotted = await js(`Boolean(document.querySelector(".spot")) && document.querySelector("#panel .profile text.said").textContent.includes("km")`);
  }
  check("pointing at the height profile shows the spot on the map", spotted);
  await mouse("mouseMoved", 900, 900);
} else console.log("    (no heights for this route here: the profile is not checked)");
check("the route links to the editor", (await js(`[...document.querySelectorAll("#panel a.btn")].map(a => a.getAttribute("href")).join(" ")`)).includes("/ruter?yours="));
// The route card: the parts to choose, and the card itself, a page of its own.
{
  // The route as GPX, beside the card: a file to download, the line as it is walked.
  const link = await js(`(document.querySelector('#panel a[download][href*="/gpx"]') || {}).href || ""`);
  const got = link ? await js(`fetch(${JSON.stringify(link)}).then(async r => r.status + " " + r.headers.get("content-type") + " " + (await r.text()).slice(0, 60))`) : "";
  check("the route can be downloaded as GPX", /^200 application\/gpx\+xml <\?xml/.test(got), got || "no link");
}
await clickOn(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Route card…")`);
check("Route card… asks which parts go on the card", await until(`Boolean(document.querySelector("#panel .card-ask")) && document.querySelectorAll("#panel .card-ask input[type=checkbox]").length >= 6`, 5),
  await text("#panel .card-ask"));
check("the card is a page of the route, with its facts, map and profile", await js(`(async () => { const r = over.routes.find(x => x.code === route);
  const got = await fetch(new URL("routecard/" + r.id + "?with=map,profile,walk", API), { headers: THROUGH }); const page = await got.text();
  return got.ok && page.includes("<h1>") && page.includes(r.code) && page.includes("cache.kartverket.no") && page.includes("Section by section"); })()`));
await clickOn(`[...document.querySelectorAll("#panel .card-ask button")].find(b => b.textContent === "Cancel")`);
await js("history.back()");
check("the browser's back goes back to the area", await until(`route === null && document.querySelectorAll("#panel dl.facts dt").length >= 4`), await js("location.search"));

// A click on a route on the map.
const alone = await onMap(`(() => { const f = shownLines().features.filter(f => f.properties.areas.includes("|" + area + "|") && f.properties.ids.split("|").filter(Boolean).length === 1)
  .sort((a, b) => b.geometry.coordinates.length - a.geometry.coordinates.length)[0]; if (!f) return null; map.jumpTo({ center: f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)], zoom: 13 }); return f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)]; })()`);
if (alone) {
  await sleep(1500);
  const again = await onMap(`map.getCenter().toArray()`);
  await sleep(300);
  await mouse("mouseMoved", again.x + 2, again.y); await mouse("mouseMoved", again.x, again.y);
  check("pointing at a route on the map says which, how long it is, and what the stretch is", await until(`Boolean(document.querySelector(".map-tip"))
    && /\\d km/.test(document.querySelector(".map-tip").textContent) && /This stretch: /.test(document.querySelector(".map-tip").textContent)`, 5), await text(".map-tip"));
  await click(again);
  check("a click on a route on the map opens it", await until(`Boolean(route)`, 10), await text("#panel h2"));
  await js(`visit({ route: null })`);
} else console.log("    (no stretch here is walked by one route only: the click on the map is not checked)");

// The signs: a part one chooses.
check("the signs tab can be clicked", await clickOn(`document.getElementById("tab-signs")`));
check("the signs of the area are listed, and the basket is there", await until(`view === "signs" && document.querySelectorAll("#panel li.hit").length > 0 && getComputedStyle(document.getElementById("basket")).display !== "none"`), (await text("#panel")).slice(0, 80));
await sleep(800);
const forSigns = () => asked.filter(a => a.startsWith("/api/v1/signs?area=")).length, before = forSigns();
await clickOn(`document.querySelector("#panel li.hit")`);
check("opening a sign site asks for the signs as they are now", await (async () => { for (let i = 0; i < 20; i++) { if (forSigns() > before) return true; await sleep(250); } return false; })());
check("a sign site opens with its posts", await until(`Boolean(open) && document.querySelectorAll("#panel .post").length > 0`), await text("#panel h2"));
check("the address says which site", (await js("location.search")).includes("site="));
if (await js(`me.operates && document.querySelectorAll("#panel .plate:not([disabled])").length > 0`)) {
  await clickOn(`document.querySelector("#panel .plate:not([disabled])")`); await sleep(400);
  check("a click on a sign chooses it", (await text("#chosen")).includes("1 sign chosen"), await text("#chosen"));
  await clickOn(`[...document.querySelectorAll("#chosen button")].find(b => b.textContent === "Clear")`); await sleep(300);
  check("and it is let go of again", await js(`chosen.size === 0 && document.getElementById("chosen").hidden`));
} else console.log("    (signed in to look: choosing a sign is not checked)");
await toPart("lens-routes");
check("the routes tab goes back to the routes", await until(`view === "routes" && document.querySelectorAll("#panel dl.facts dt").length >= 4`));
const dot = await js(`(() => { const s = found.sites[0]; map.jumpTo({ center: [s.lon, s.lat], zoom: 13 }); return s.key; })()`);
await sleep(1500);
await click(await onMap(`map.getCenter().toArray()`));
check("a sign site's point among the routes opens the site among the signs", await until(`view === "signs" && open === ${JSON.stringify(dot)}`, 10), await text("#panel h2"));
// While a post is dragged the arrows follow: asked of the service for the spot it is held at, and shown on the signs
// and in a line over the map. Held on the other side of its junction, every arrow that is worked out has turned.
const held = await js(`(async () => { const site = found.sites.find(s => s.key === open), post = site && site.posts.find(p => !p.taken_out && p.signs.some(g => g.way && !g.by_hand.includes("direction")));
  if (!post) return null;
  const was = Object.fromEntries(post.signs.map(g => [g.key, g.direction])), node = post.signs.find(g => g.way).way.split("|")[0];
  const junction = site.key === "node:" + node ? [site.lon, site.lat] : null;
  const at = junction ? { lng: 2 * junction[0] - post.lon, lat: 2 * junction[1] - post.lat } : { lng: post.lon + 0.0002, lat: post.lat };
  arrowsAhead(site, post, at);
  for (let i = 0; i < 40 && hint.hidden; i++) await new Promise(r => setTimeout(r, 100));
  const said = hint.textContent, now = post.signs.filter(g => g.way && !g.by_hand.includes("direction")), turned = now.filter(g => g.direction !== was[g.key]).length;
  aheadDone();
  for (const g of post.signs) g.direction = was[g.key];
  render();
  return JSON.stringify({ said, signs: now.length, turned, mirrored: Boolean(junction), hidden: hint.hidden }); })()`);
if (held && !held.startsWith("EXCEPTION")) {
  const h = JSON.parse(held);
  check("while a post is held somewhere else, the page says which way its signs would point from there",
    /^Let go here, and the signs point: [←→] /.test(h.said) && h.hidden && (!h.mirrored || h.turned === h.signs), held);
} else console.log(`    (no post with a sign whose arrow is worked out at the open site: the arrows are not asked ahead) ${held || ""}`);

// Trips: a feature of its own. Without it the tab is not there. With it, a trip is planned, listed and drawn.
if (await js(`(me.features || []).includes("trips")`)) {
  await toPart("tab-trips");
  check("the trips tab asks which routes, where from and how long a day is", await until(`view === "trips" && Boolean(document.querySelector("form.trip-ask button.main")) && /Every route in use here/.test(document.querySelector("form.trip-ask").textContent)`, 20), await text("#panel h2"));
  await clickOn(`document.querySelector("form.trip-ask button.main")`);
  check("a trip is planned: every day is in the list, and a line on the map", await until(`Boolean(trip) && trip.days.length > 0 && document.querySelectorAll(".trip-days > li").length === trip.days.length && Boolean(map.getLayer("trip")) && trip.covered.length > 0`, 60), `${await text("#panel h2.next")} ${await text("#panel .error")}`);
  check("each day has walking instructions, in order", await js(`trip.days.every(d => d.steps.length > 0) && document.querySelectorAll(".trip-days li .trip-steps li").length === trip.days.reduce((n, d) => n + d.steps.length, 0) && /^(Along|Back the same way) .* to /.test(document.querySelector(".trip-steps li").textContent)`), await text(".trip-steps"));
  check("each day says from where to where, how far, the climb and the time", await js(`/ – .*\\d km, .* m up, \\d+ h \\d\\d/.test(document.querySelector(".trip-days li").textContent.replace(/\\s+/g, " "))`), await text(".trip-days li"));
  await clickOn(`document.querySelector(".trip-days li .grow")`);
  check("a click on a day shows that day alone", await until(`tripDay === 1 && document.querySelector(".trip-days li").classList.contains("current")`, 10));
  check("the address says the trips are open, so that it can be linked to", (await js("location.search")).includes("view=trips"));
  await toPart("lens-routes");
  await until(`view === "routes"`, 10);
} else check("the trips tab is not there for one who does not have the feature", await js(`document.getElementById("tab-trips").hidden`));

// The route planner (the feature `planner`): a click where a walk begins and one where it ends, anywhere, and the way
// between them is found, drawn in the colours of what it goes along, and timed with the heights.
if (await js(`(me.features || []).includes("planner")`)) {
  await toPart("tab-planner");
  const areaBefore = await js("localStorage.getItem('stiflyt2.area')");
  check("the planner is of no area: none is chosen, and the address names none", await until(`view === "planner" && area === null && !/[?&]area=/.test(location.search)`, 20), await js("location.search"));
  check("the planner asks where the walk begins", await until(`view === "planner" && /Plan a walk/.test(document.querySelector("#panel h2").textContent) && /Search for where the walk begins .* or click the map/.test(document.getElementById("panel").textContent)`, 20), await text("#panel h2"));
  await js(`planAsk.points.length = 0; replan(); map.jumpTo({ center: [7.402, 61.6687], zoom: 13 })`);
  await until(`!map.isMoving() && map.loaded()`, 10);
  const spot = async (lon, lat) => JSON.parse(await js(`(() => { const p = map.project([${lon}, ${lat}]); const r = document.getElementById("map").getBoundingClientRect(); return JSON.stringify({ x: Math.round(r.left + p.x), y: Math.round(r.top + p.y) }); })()`));
  await click(await spot(7.38495, 61.67050));
  check("a click on the map is where it begins, a letter on the map and in the From field", await until(`planAsk.points.length === 1 && planMarkers.length === 1 && document.querySelector('[data-plan-field="from"]').placeholder.startsWith("Clicked at")`, 10));
  await click(await spot(7.41907, 61.66686));
  check("a second click is where it ends, and the way between is found and drawn", await until(`Boolean(plan) && plan.steps.length > 0 && map.getSource("plan").serialize().data.features.length === plan.steps.length`, 60), await text("#panel .error"));
  check("bridges and fords have marks of their own on the map", await js(`map.hasImage("plan-bridge") && map.hasImage("plan-ford") && map.getLayer("plan-crossings").type === "symbol"`));
  check("what the way goes along is said by kind, in the colours of the map", await js(`document.querySelectorAll(".plan-by li").length > 0 && plan.total.metres > 1000`), await text(".plan-by"));
  // Where it ends, found by its name instead: typed in the To field, and chosen among what is found.
  await js(`(() => { const f = document.querySelector('[data-plan-field="to"]'); f.focus(); f.value = "Sprongdals"; f.dispatchEvent(new Event("input", { bubbles: true })); })()`);
  check("a place is searched for by its name as it is typed", await until(`[...document.querySelectorAll(".plan-found button")].some(b => b.textContent.startsWith("Sprongdalshytta"))`, 15), await text(".plan-found"));
  await clickOn(`[...document.querySelectorAll(".plan-found button")].find(b => b.textContent.startsWith("Sprongdalshytta"))`);
  check("chosen, it is where the walk ends, by its name, and the way is found anew", await until(`planAsk.names[planAsk.names.length - 1] === "Sprongdalshytta" && planAsk.points.length === 2
    && document.querySelector('[data-plan-field="to"]').value === "Sprongdalshytta" && !planBusy && !planStale && (Boolean(plan) || Boolean(planProblem))`, 60), `${await text("#panel h2.next")} ${await text("#panel .error")}`);
  check("the heights are asked for: the climb and the time, or why not", await until(`!heightsBusy && (Boolean(planHeights) && /of walking by Naismith/.test(document.getElementById("panel").textContent) || Boolean(heightsProblem))`, 60), await text("#panel .sub"));
  // A leg straight over the ground, where nothing is mapped: a sketch, dashed, and timed as such; and back again.
  await until(`!planBusy && !heightsBusy && !planStale`, 60);
  await clickOn(`[...document.querySelectorAll(".plan-modes button")].find(b => b.textContent === "Straight")`);
  check("a leg can be drawn straight, with no path: dashed, and said so", await until(`planAsk.modes[0] === "straight" && Boolean(plan) && !planStale && plan.legs[0].straight
    && plan.steps.every(s => s.class === "off") && map.getSource("plan").serialize().data.features.every(f => f.properties.dashed)
    && /straight, with no path/.test(document.querySelector(".plan-legs").textContent)`, 30), await text(".plan-legs"));
  check("and timed as ground with no path", await until(`!heightsBusy && (Boolean(planHeights) && planHeights.rough_m > 0 && /with no path, timed half as slow again/.test(document.getElementById("panel").textContent) || Boolean(heightsProblem))`, 60), await text("#panel .sub"));
  // Across country alone, even where there are paths: over the lattice where it is built, else drawn straight and said why.
  await until(`!planBusy && !heightsBusy && !planStale`, 60);
  await clickOn(`[...document.querySelectorAll(".plan-modes button")].find(b => b.textContent === "Across country")`);
  check("a leg can go across country even where there are paths", await until(`planAsk.modes[0] === "across" && Boolean(plan) && !planBusy && !planStale && plan.legs[0].mode === "across"
    && (plan.steps.some(s => s.class === "field") || Boolean(plan.legs[0].unfound))
    && document.querySelector(".plan-modes button[aria-pressed=true]").textContent === "Across country"`, 30), await text(".plan-legs"));
  await until(`!planBusy && !heightsBusy && !planStale`, 60);
  await clickOn(`[...document.querySelectorAll(".plan-modes button")].find(b => b.textContent === "Along paths")`);
  check("and back along paths", await until(`planAsk.modes[0] === "paths" && Boolean(plan) && !planStale && !plan.legs[0].straight && plan.steps.some(s => s.class !== "off")`, 30), await text(".plan-legs"));
  // The line taken hold of and dragged aside: a point it passes, put on the nearest path, and the way found anew.
  await until(`!planBusy && !heightsBusy`, 60);
  await js(`showPlan()`);
  await sleep(600); await until(`!map.isMoving()`, 10);
  const grip = await onMap(`(() => { const l = plan.legs[0]; return plan.coords[Math.floor((l.at[0] + l.at[1]) / 2)]; })()`);
  await mouse("mouseMoved", grip.x, grip.y); await mouse("mousePressed", grip.x, grip.y, 1);
  for (let k = 1; k <= 6; k++) { await mouse("mouseMoved", grip.x + 8 * k, grip.y + 5 * k, 1); await sleep(30); }
  await mouse("mouseReleased", grip.x + 48, grip.y + 30);
  // Let go of near a path, the point goes onto it; further off, it stays exactly where it was let go of, the way
  // straight to it: either way only the part between the junctions on either side is found anew.
  check("the line dragged aside makes a point of yours it passes, and only the part about it is found anew",
    await until(`planVisible().length === 3 && Boolean(plan) && !planBusy && !planStale && plan.legs.length === planAsk.points.length - 1
      && (() => { const v = planVisible()[1]; return planAsk.snap[v] ? !plan.off.some(o => o.point === v) : planAsk.modes[v - 1] !== "paths" && planAsk.modes[v] !== "paths"
                                                                          && plan.coords.some(c => c[0] === planAsk.points[v][0] && c[1] === planAsk.points[v][1]); })()
      && (planAsk.points.length === 3 || plan.legs.some(l => l.kept))`, 30),
    `${await js("JSON.stringify({ n: planAsk.points.length, h: planAsk.hidden, snap: planAsk.snap, modes: planAsk.modes, stale: planStale, busy: planBusy, prob: planProblem, legs: plan && plan.legs.map(l => [l.kept, l.straight]), off: plan && plan.off })")} ${await text("#panel .error")}`);
  await clickOn(`[...document.querySelectorAll(".plan-field button")].find(b => /Take point B away/.test(b.getAttribute("aria-label") || ""))`);
  check("taken away, it goes with the hidden points that held the way about it", await until(`planAsk.points.length === 2 && !planAsk.hidden.some(Boolean) && Boolean(plan) && !planBusy && plan.legs.length === 1`, 30),
    await js("JSON.stringify(planAsk.hidden)"));
  // A small drag, near the line: only the part about it is found anew, held on either side by hidden points.
  await until(`!planBusy && !heightsBusy && !planStale`, 60);
  const nudge = await onMap(`(() => { const l = plan.legs[0]; return plan.coords[Math.floor((l.at[0] + l.at[1]) / 2)]; })()`);
  const metresPerPixel = await js(`(() => { const c = map.getCenter(), p = map.project(c), q = map.unproject([p.x + 100, p.y]); return metresOf([[c.lng, c.lat], [q.lng, q.lat]]) / 100; })()`);
  const px = Math.max(3, Math.min(12, Math.floor(150 / metresPerPixel)));
  await mouse("mouseMoved", nudge.x, nudge.y); await mouse("mousePressed", nudge.x, nudge.y, 1);
  for (let k = 1; k <= 4; k++) { await mouse("mouseMoved", nudge.x + px * k / 4, nudge.y + px * k / 4, 1); await sleep(30); }
  await mouse("mouseReleased", nudge.x + px, nudge.y + px);
  check("a small drag finds only the part about it anew", await until(`planVisible().length === 3 && Boolean(plan) && !planBusy && !planStale
    && (planAsk.points.length === 3 || plan.legs.some(l => l.kept))`, 30), `${px} px of ${Math.round(metresPerPixel)} m ${await js("JSON.stringify(planAsk.hidden)")}`);
  await clickOn(`[...document.querySelectorAll(".plan-field button")].find(b => /Take point B away/.test(b.getAttribute("aria-label") || ""))`);
  await until(`planAsk.points.length === 2 && Boolean(plan) && !planBusy`, 30);
  // Across country, and up in the mountains: asked for in the form, and the way found anew with them.
  await clickOn(`[...document.querySelectorAll(".trip-ask label")].find(l => /Across country/.test(l.textContent)).querySelector("input")`);
  check("across country can be asked for", await until(`planAsk.across === true && Boolean(plan) && !planBusy && plan.options.across === true`, 60), await text("#panel .error"));
  await clickOn(`[...document.querySelectorAll(".trip-ask label")].find(l => /Across country/.test(l.textContent)).querySelector("input")`);
  await until(`planAsk.across === false && Boolean(plan) && !planBusy`, 60);
  await js(`(() => { const r = [...document.querySelectorAll(".plan-prefer input")].find(i => /valleys/.test(i.getAttribute("aria-label"))); r.value = 60; r.dispatchEvent(new Event("input", { bubbles: true })); })()`);
  check("and the mountains preferred to the valleys", await until(`planAsk.mountains === 0.6 && Boolean(plan) && !planBusy && plan.options.mountains === 0.6`, 60), await text("#panel .error"));
  await js(`(() => { const r = [...document.querySelectorAll(".plan-prefer input")].find(i => /valleys/.test(i.getAttribute("aria-label"))); r.value = 0; r.dispatchEvent(new Event("input", { bubbles: true })); })()`);
  await until(`planAsk.mountains === 0 && Boolean(plan) && !planBusy`, 60);
  // Not by itself: a change leaves the way as it was, faded and said to be from before, until "Find the way" is pressed,
  // which says how long it is thought to take; while it is found, a bar fills.
  await clickOn(`document.querySelector(".plan-auto input")`);
  await until(`planAsk.auto === false`, 5);
  await clickOn(`[...document.querySelectorAll(".trip-ask label")].find(l => /Ferries may be taken/.test(l.textContent)).querySelector("input")`);
  check("not by itself, a change waits for the button, which says about how long it takes", await until(`planStale && !planBusy && Boolean(planEstimate)
    && /^Find the way [(]about [0-9.]+ s[)]$/.test(document.querySelector(".plan-find button").textContent) && /as it was before/.test(document.getElementById("panel").textContent)`, 20),
    await text(".plan-find"));
  await clickOn(`document.querySelector(".plan-find button")`);
  check("and pressed, the way is found anew", await until(`!planStale && Boolean(plan) && !planBusy && plan.options.ferries === false`, 60),
    await text("#panel .error"));
  await clickOn(`[...document.querySelectorAll(".trip-ask label")].find(l => /Ferries may be taken/.test(l.textContent)).querySelector("input")`);
  await clickOn(`document.querySelector(".plan-auto input")`);
  await until(`planAsk.auto === true && !planBusy && !planStale`, 60);
  // Fords gone round by a bridge: asked for in the form.
  await until(`!planBusy && !heightsBusy && !planStale`, 60);
  await clickOn(`[...document.querySelectorAll(".trip-ask label")].find(l => /Go round fords/.test(l.textContent)).querySelector("input")`);
  check("fords on paths can be gone round by a bridge", await until(`planAsk.fords === false && Boolean(plan) && !planBusy && !planStale && plan.options.fords === false && Array.isArray(plan.crossings)`, 60), await text("#panel .error"));
  await clickOn(`[...document.querySelectorAll(".trip-ask label")].find(l => /Go round fords/.test(l.textContent)).querySelector("input")`);
  await until(`planAsk.fords === true && !planBusy && !planStale`, 60);
  check("the address says the planner is open, so that it can be linked to", (await js("location.search")).includes("view=planner"));
  await clickOn(`[...document.querySelectorAll("#panel .actions .btn")].find(b => b.textContent === "Start again")`);
  check("it can be started again", await until(`planAsk.points.length === 0 && !plan && planMarkers.length === 0`, 10));
  await toPart("lens-routes");
  check("out of the planner, back in the area one was in", await until(`view === "routes" && area === ${JSON.stringify(areaBefore)}`, 15), await js("location.search"));
} else check("the planner is not there for one who does not have the feature", await js(`document.getElementById("tab-planner").hidden`));

// Who else is at work now (the feature `presence`): the page says where it is, and shows the others at the foot.
const others = async (who, shown) => {
  pretend = [who];
  let ok = false;
  // (An answer asked for before this and coming after it puts the page back to nobody: asked again then.)
  for (let i = 0; i < 4 && !ok; i++) {
    await js(`document.dispatchEvent(new Event("visibilitychange"))`);
    ok = await until(`!document.getElementById("present").hidden && document.getElementById("present").textContent === ${JSON.stringify(shown)}`, 4);
  }
  pretend = null;
  return ok;
};
if (await js(`(me.features || []).includes("presence")`)) {
  check("the page says where it is, and shows nobody while nobody else is here", asked.includes("/api/v1/here") && await js(`document.getElementById("present").hidden`));
  check("somebody else at work is shown at the foot: where, and how much is not saved",
    await others({ name: "Another Editor", page: "signs", area: "jot", site: "Gjendesheim", route: null, unsaved: 2 }, "Also here now: Another Editor (signs, jot, Gjendesheim, 2 not saved)"), await text("#present"));
} else check("nobody else is shown to one who does not have the feature", !asked.includes("/api/v1/here") && await js(`document.getElementById("present").hidden`));

// Issues and notices (the feature `issues`): reported by a click on a route, changed, taken back, and told in the route.
if (await js(`hasIssues()`)) {
  await toPart("tab-issues");
  check("the issues tab lists what is open in the area", await until(`view === "issues" && Array.isArray(entries) && /Issues in/.test(document.querySelector("#panel h2").textContent)`, 20), await text("#panel h2"));
  check("the address says the issues are open", (await js("location.search")).includes("view=issues"));
  await js("arriving.then(() => true)");                // the area fitted to when it came, not over the spot below
  const spot = EDIT && await onMap(`(() => { const f = shownLines().features.find(f => f.properties.areas.includes("|" + area + "|") && f.properties.ids.split("|").filter(Boolean).length === 1); if (!f) return null;
    window.trialLine = f.geometry.coordinates; const c = f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)]; map.jumpTo({ center: c, zoom: 14 }); return c; })()`);
  if (spot) {
    editing = true;
    const trial = `Trial birch ${Date.now() % 100000}`;
    await clickOn(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Report an issue")`);
    await sleep(1500);
    await click(await onMap(`map.getCenter().toArray()`));
    check("Report, then a click on a route, asks what it is", await until(`Boolean(entryAsk) && Boolean(document.querySelector("form.entry-form"))`, 10), await text("#panel"));
    await js(`(() => { const f = document.querySelector("form.entry-form"), t = f.querySelector("textarea"); t.value = ${JSON.stringify(trial)}; t.dispatchEvent(new Event("input")); f.requestSubmit(); })()`);
    check("reported, it is open in the side and a point on the map", await until(`Boolean(entryOpen) && document.getElementById("panel").textContent.includes(${JSON.stringify(trial)})
      && map.queryRenderedFeatures({ layers: ["entries"] }).some(f => f.properties.chosen)`, 15), await text("#panel"));
    check("its history says who reported it", await until(`/Test Editor: reported it on/.test(document.querySelector("#panel ol.history") ? document.querySelector("#panel ol.history").textContent : "")`, 10), await text("#panel ol.history"));
    check("its state is one row, with Reported pressed", (await js(`[...document.querySelectorAll("#panel .states button")].map(b => b.textContent + (b.getAttribute("aria-pressed") === "true" ? "*" : "")).join(" ")`)) === "Reported* Planned Done Dismissed",
      await text("#panel .states"));
    await clickOn(`[...document.querySelectorAll("#panel .states button")].find(b => b.textContent === "Done")`);
    check("a click on Done: it is done, and no longer open", await until(`entries.some(e => e.id === entryOpen && e.state === "done") && document.querySelector("#panel .states button[aria-pressed=true]").textContent === "Done"`, 10), await text("#panel .states"));
    check("and Undo offers to take that back", await until(`!document.getElementById("undo").hidden && /Undo: what was said of an issue/.test(document.getElementById("undo").textContent)`, 10), await text("#undo"));
    await clickOn(`document.querySelector("#undo button.link")`);
    check("Undo takes it back: it is open again", await until(`entries.some(e => e.id === entryOpen && e.state === "reported")`, 10));
    // Along part of the route instead, from one bend to another: two clicks on the route's line.
    await until(`Boolean(entryShown && entryShown.told && entryShown.told.history.length >= 3)`, 10);       // the side drawn for the last time
    await js(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Change it…").click()`);
    await until(`Boolean(document.querySelector("form.entry-form input[value=part]"))`, 10);
    await js(`document.querySelector("form.entry-form input[value=part]").click()`);
    check("choosing part of the route asks where it begins", await until(`Boolean(entryAsk && entryAsk.picking) && !document.getElementById("hint").hidden`, 10), await text("#hint"));
    const ends = await js(`(() => { const c = window.trialLine, m = Math.floor(c.length / 2), a = c[Math.max(0, m - 4)], b = c[Math.min(c.length - 1, m + 4)]; return JSON.stringify([a, b]); })()`);
    for (const [i, end] of JSON.parse(ends).entries()) {
      await click(await onMap(JSON.stringify(end)));
      if (!i) await until(`Boolean(entryAsk && entryAsk.picking && entryAsk.picking.from)`, 10);
    }
    check("two clicks make a part, measured from the route's start and drawn", await until(`entryAsk && entryAsk.draft.parts.length === 1 && /km, \\d+ m/.test(document.querySelector("form.entry-form .parts").textContent)
      && map.queryRenderedFeatures({ layers: ["entry-pick"] }).length > 0`, 10), await text("form.entry-form .parts"));
    await js(`document.querySelector("form.entry-form").requestSubmit()`);
    check("saved, the issue is along that part", await until(`!entryAsk && entries.some(e => e.id === entryOpen && e.about === "part" && e.parts.length === 1)
      && /Along.* km \\(/.test(document.querySelector("#panel dl.facts").textContent) && map.queryRenderedFeatures({ layers: ["entry-lines"] }).some(f => f.properties.chosen)`, 10), await text("#panel dl.facts"));
    // Changed into a notice for the whole route: the route says it is closed, and so does the area's list.
    await clickOn(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Change it…")`);
    await js(`(() => { const f = document.querySelector("form.entry-form"); f.querySelector("select").value = "closed"; f.querySelector("select").dispatchEvent(new Event("change"));
      f.querySelector("input[value=route]").click(); })()`);
    await until(`Boolean(entryAsk && entryAsk.draft.about === "route" && document.querySelector("form.entry-form"))`, 10);
    await js(`document.querySelector("form.entry-form").requestSubmit()`);
    check("changed into a notice for the whole route, it is in force", await until(`!entryAsk && Boolean(document.querySelector("#panel dl.facts")) && entries.some(e => e.id === entryOpen && e.kind === "closed" && e.about === "route" && e.active)`, 10), await text("#panel"));
    const closed = await js(`entries.find(e => e.id === entryOpen).routes[0].code`);
    await clickOn(`[...document.querySelectorAll("#panel dl.facts button.link")].find(b => b.textContent === ${JSON.stringify(closed)})`);
    check("the route it closes says so at the top", await until(`route === ${JSON.stringify(closed)} && /Closed until further notice/.test(document.querySelector("#panel .notice-box") ? document.querySelector("#panel .notice-box").textContent : "")`, 10), await text("#panel .notice-box"));
    check("the route opens among the issues, its issues first, and its back button goes back to the issue", await js(`view === "issues" && document.querySelector("#panel h2.next").textContent === "Issues"
      && document.querySelector("#panel .backbar .btn").textContent === "‹ The issue"`), await text("#panel .backbar"));
    const theIssue = await js(`routeFrom.entry`);
    await clickOn(`document.querySelector("#panel .backbar .btn")`);
    check("and back, it is the issue again", await until(`view === "issues" && route === null && entryOpen === ${JSON.stringify(theIssue)}`, 10));
    await js(`visit({ view: "routes", route: null, entry: null })`);
    check("and the area's list of routes marks it closed", await until(`[...document.querySelectorAll("#panel li.hit")].some(li => li.querySelector(".code").textContent === ${JSON.stringify(closed)} && /Closed/.test(li.textContent))`, 10));
    await js(`(() => { const e = entries.find(x => x.text === ${JSON.stringify(trial)}); openEntry(e.id); })()`);
    await until(`view === "issues" && Boolean(entryOpen)`, 10);
    await clickOn(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Take it away")`);
    check("taken away, the trial is gone", await until(`entryOpen === null && !entries.some(e => e.text === ${JSON.stringify(trial)})`, 10), await text("#panel"));
    editing = false;
  } else if (EDIT) console.log("    (no stretch here is walked by one route only: reporting an issue is not tried)");
  else console.log("    (not asked to change anything: reporting an issue is not tried)");
  await toPart("lens-routes");
  await until(`view === "routes"`, 10);
} else check("the issues tab is not there for one who does not have the feature", await js(`document.getElementById("tab-issues").hidden`));

// Photos (the feature `photos`): one made in the page, with nothing from a camera, waits to be placed; a click places it.
await js(`(() => { if (typeof photosShown !== "undefined") { photosShown = true; drawPhotos(); } })()`);
if (await js(`hasPhotos()`)) {
  if (EDIT) {
    editing = true;
    await toPart("tab-photos");
    check("the photos part offers to add photos, by dropping them, choosing them or a folder", await until(`view === "photos" && /Photos in/.test(document.querySelector("#panel h2").textContent)
      && Boolean(document.querySelector("#panel .photo-drop")) && /Choose a folder/.test(document.querySelector("#panel .photo-drop").textContent)`, 10), await text("#panel"));
    await js(`(async () => { const c = document.createElement("canvas"); c.width = 640; c.height = 480; const g = c.getContext("2d"); g.fillStyle = "#4a7"; g.fillRect(0, 0, 640, 480);
      g.fillStyle = "#fff"; g.fillText(String(Date.now()), 20, 40);
      const blob = await new Promise(r => c.toBlob(r, "image/jpeg", 0.9)); await addPhotos([new File([blob], "trial.jpg", { type: "image/jpeg" })], { area }); })()`);
    check("a photo with no position is added, it says so, and the photo waits to be placed", await until(`(photosAll || []).some(p => p.lon === null)
      && /1 photo added; 1 with no position from the camera/.test(document.getElementById("panel").textContent) && /1 photo waits to be placed/.test(document.getElementById("panel").textContent)`, 15), await text("#panel"));
    await js(`document.querySelector("#panel .photo-row .photo-thumb").click()`);
    check("it is shown large, with a way to place it", await until(`document.getElementById("photo").open && document.querySelector("#photo img.photo-large").complete && document.querySelector("#photo img.photo-large").naturalWidth === 640`, 10), await text("#photo"));
    await js(`[...document.querySelectorAll("#photo button")].find(b => b.textContent === "Place it on the map").click()`);
    await js(`map.jumpTo({ center: map.getCenter().toArray(), zoom: 14 })`);
    await sleep(800);
    await click(await onMap(`map.getCenter().toArray()`));
    check("placed by a click, it is a point on the map", await until(`(photosAll || []).some(p => p.placed === "hand") && map.queryRenderedFeatures({ layers: ["photos"] }).length > 0`, 15));
    const shot = await js(`photosAll.find(p => p.placed === "hand").id`);
    await js(`openPhoto(${JSON.stringify(shot)})`);
    await until(`document.getElementById("photo").open`, 5);
    check("a photo that is a point of its own on the map is shown by itself, with nothing to step to",
      await js(`photoList.length === 1 && ![...document.querySelectorAll("#photo button")].some(b => /The next photo|The photo before/.test(b.getAttribute("aria-label") || ""))`), await js(`String(photoList.length)`));
    await js(`[...document.querySelectorAll("#photo button")].find(b => b.textContent === "Take it away").click()`);
    check("taken away, the trial photo is gone", await until(`!(photosAll || []).some(p => p.id === ${JSON.stringify(shot)})`, 10));
    await js(`document.getElementById("photo").open && document.getElementById("photo").close()`);
    // Three taken at one spot are one circle with their number; clicked, it comes nearer, and then shows the three together.
    const trio = await js(`(async () => { const c = map.getCenter().toArray(), files = [];
      for (const i of [1, 2, 3]) { const k = document.createElement("canvas"); k.width = 320; k.height = 240; const g = k.getContext("2d"); g.fillStyle = "#" + (i * 3) + "a7"; g.fillRect(0, 0, 320, 240);
        g.fillStyle = "#fff"; g.fillText(i + " " + Date.now(), 20, 40); files.push(new File([await new Promise(r => k.toBlob(r, "image/jpeg", 0.9))], "t" + i + ".jpg", { type: "image/jpeg" })); }
      await addPhotos(files, { area, lon: c[0], lat: c[1] }); map.jumpTo({ center: c, zoom: 12 }); return JSON.stringify(c); })()`);
    check("photos at one spot are one circle with their number", await until(`map.queryRenderedFeatures({ layers: ["photo-groups"] }).some(f => f.properties.point_count === 3)`, 15));
    for (let i = 0; i < 8 && !(await js(`document.getElementById("photo").open`)); i++) { await click(await onMap(trio)); await sleep(1200); }
    check("clicked, the circle comes nearer and then shows the three in the box", await js(`document.getElementById("photo").open && photoList.length === 3`), await text("#photo .photo-about"));
    // The arrow keys step through them, again and again (they once worked only the first time: the box is drawn anew at
    // each step, and the keys went with what had had them), and after a click on ‹ or › too; in the caption they move the caret.
    const arrow = async (key, code, vk) => { await send("Input.dispatchKeyEvent", { type: "keyDown", key, code, windowsVirtualKeyCode: vk }); await send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: vk }); };
    const at0 = await js(`photoAt`);
    for (let i = 0; i < 4; i++) await arrow("ArrowRight", "ArrowRight", 39);
    check("the right arrow steps through the photos, again and again", await until(`photoAt === ${(at0 + 4) % 3}`, 5), await js(`String(photoAt)`));
    await js(`[...document.querySelectorAll("#photo button")].find(b => b.getAttribute("aria-label") === "The next photo").click()`);
    for (let i = 0; i < 2; i++) await arrow("ArrowLeft", "ArrowLeft", 37);
    check("after a click on the next photo, the left arrow steps back", await until(`photoAt === ${(at0 + 4 + 1 - 2 + 3) % 3}`, 5), await js(`String(photoAt)`));
    if (await js(`Boolean(document.querySelector("#photo .photo-about input"))`)) {
      const before = await js(`photoAt`);
      await js(`document.querySelector("#photo .photo-about input").focus()`);
      await arrow("ArrowRight", "ArrowRight", 39);
      check("in the caption the arrow keys move the caret, not the photo", await js(`photoAt === ${before}`), await js(`String(photoAt)`));
    }
    await js(`(async () => { document.getElementById("photo").close(); for (const p of photoList) await send("DELETE", "photos/" + p.id); await loadPhotos(); })()`);
    editing = false;
  } else {
    check("the photos of the area are on the map", await until(`photosFor === area`, 15));
    await toPart("tab-photos");
    check("the photos part shows the area's photos, the newest first", await until(`view === "photos" && document.querySelectorAll("#panel .photo-thumb").length === Math.min(photosAll.length, photoMore)`, 15), await text("#panel h2"));
  }
  // A button among the map's own hides them, and shows them again; the choice is remembered.
  const pressed = await js(`photoSwitch.getAttribute("aria-pressed")`);
  await clickOn(`document.querySelector("button.photo-switch")`);
  check("the photo button hides the photos on the map, and says so", await until(`map.getLayoutProperty("photos", "visibility") === "none" && photoSwitch.getAttribute("aria-pressed") === "false" && localStorage.getItem("stiflyt2.photos") === "off"`, 5));
  await clickOn(`document.querySelector("button.photo-switch")`);
  check("and shows them again", await until(`map.getLayoutProperty("photos", "visibility") === "visible" && photoSwitch.getAttribute("aria-pressed") === "true"`, 5), pressed);
  // Heritage sites are a layer of their own too, whatever part is shown: under everything of ours, with a button
  // among the map's own that hides them and shows them again. The choice is remembered.
  check("the heritage sites are a layer on the map here too, under the routes, with a button of their own",
    await until(`!heritageControl.box.hidden && Boolean(map.getLayer("heritage-fill")) && map.getLayoutProperty("heritage-fill", "visibility") === "visible" && heritageSwitch.getAttribute("aria-pressed") === "true"
      && map.getStyle().layers.findIndex(l => l.id === "heritage-zone") < map.getStyle().layers.findIndex(l => l.id === "routes")`, 10), await js(`view`));
  await clickOn(`document.querySelector("button.heritage-switch")`);
  check("the heritage button hides them, and says so", await until(`["heritage-fill", "heritage-line", "heritage-zone"].every(id => map.getLayoutProperty(id, "visibility") === "none")
    && heritageSwitch.getAttribute("aria-pressed") === "false" && localStorage.getItem("stiflyt2.heritage") === "off"`, 5));
  await clickOn(`document.querySelector("button.heritage-switch")`);
  check("and shows them again", await until(`map.getLayoutProperty("heritage-fill", "visibility") === "visible" && heritageSwitch.getAttribute("aria-pressed") === "true" && localStorage.getItem("stiflyt2.heritage") === "on"`, 5));
  await toPart("lens-routes");
  await until(`view === "routes"`, 10);
  // Among the signs too, to see which side of the path a post stands on; a click on a site still opens the site.
  await clickOn(`document.getElementById("tab-signs")`);
  check("the photos are on the map among the signs too, with the button that hides them", await until(`view === "signs" && photosFor === area && !photoControl.box.hidden
    && map.getLayoutProperty("photos", "visibility") === (photosShown ? "visible" : "none")`, 15));
  const siteAt = await onMap(`(() => { const s = found && found.sites.find(s => s.lon !== null && s.lon !== undefined); return s ? [s.lon, s.lat] : null; })()`);
  if (siteAt) {
    await js(`(() => { const s = found.sites.find(s => s.lon !== null && s.lon !== undefined); map.jumpTo({ center: [s.lon, s.lat], zoom: 16 }); })()`);
    await until(`!map.isMoving() && map.loaded()`, 10);
    const at = await onMap(`(() => { const s = found.sites.find(s => s.lon !== null && s.lon !== undefined); return [s.lon, s.lat]; })()`);
    await click(at);
    check("a click on a sign site among the photos opens the site", await until(`view === "signs" && Boolean(open) && !photoBox.open`, 10), await text("#panel h2"));
    await js(`visit({ site: null })`);
  }
  await toPart("lens-routes");
  await until(`view === "routes"`, 10);
} else check("no photos are shown to one who does not have the feature", await js(`photosAll === null && map.getLayoutProperty("photos", "visibility") === "none"`));
// The sign posts: on the map among the routes and the issues, with a button that hides them; a board opens its site.
if (await js(`Boolean(found && found.sites.some(s => s.lon !== null && s.lon !== undefined))`)) {
  check("the sign posts are on the map among the routes, with the button that hides them", await until(`view === "routes" && !postControl.box.hidden
    && map.getLayoutProperty("site-posts", "visibility") === (postsShown ? "visible" : "none")`, 15));
  const shown = await js(`postSwitch.getAttribute("aria-pressed")`);
  await clickOn(`document.querySelector("button.post-switch")`);
  check("the sign post button hides the sign posts, and says so", await until(`map.getLayoutProperty("site-posts", "visibility") === "none" && postSwitch.getAttribute("aria-pressed") === "false" && localStorage.getItem("stiflyt2.posts") === "off"`, 5));
  await clickOn(`document.querySelector("button.post-switch")`);
  check("and shows them again", await until(`map.getLayoutProperty("site-posts", "visibility") === "visible" && postSwitch.getAttribute("aria-pressed") === "true"`, 5), shown);
  if (await js(`hasIssues()`)) {
    await toPart("tab-issues");
    check("the sign posts are on the map among the issues too, and not the circles of the signs", await until(`view === "issues"
      && map.getLayoutProperty("site-posts", "visibility") === "visible" && map.getLayoutProperty("sites", "visibility") === "none"`, 15));
    await js(`(() => { const s = found.sites.find(s => s.lon !== null && s.lon !== undefined); map.jumpTo({ center: [s.lon, s.lat], zoom: 15 }); })()`);
    await until(`!map.isMoving() && map.loaded() && map.queryRenderedFeatures({ layers: ["site-posts"] }).length > 0`, 15);
    const board = JSON.parse(await js(`(() => { const s = found.sites.find(s => s.lon !== null && s.lon !== undefined), p = map.project([s.lon, s.lat]), r = document.getElementById("map").getBoundingClientRect();
      return JSON.stringify({ x: Math.round(r.left + p.x + 3), y: Math.round(r.top + p.y - 30) }); })()`));
    await mouse("mouseMoved", board.x - 2, board.y); await mouse("mouseMoved", board.x, board.y);
    check("pointing at the board of a sign post says what hangs there", await until(`/sign/i.test((document.querySelector(".map-tip") || {}).innerText || "")`, 5), await text(".map-tip"));
    await click(board);
    check("a click on the board opens the sign site", await until(`view === "signs" && open === found.sites.find(s => s.lon !== null && s.lon !== undefined).key`, 10), await text("#panel h2"));
    await js(`visit({ site: null })`);
    await toPart("lens-routes");
    await until(`view === "routes"`, 10);
  }
}

// DNT's trails without a route number (the feature `unnumbered`): on the map and in a list at the foot of the area.
if (EDIT && await js(`hasUnnumbered()`)) {
  await js(`visit({ view: "routes", route: null, site: null, entry: null, report: null })`);
  check("the area lists DNT's trails without a route number, and draws them", await until(`Boolean(lost.found) && lost.found.trails.length > 0
    && /DNT trails without a route number \\(\\d+\\)/.test((document.querySelector("#unnumbered-list summary") || {}).textContent || "") && map.getLayoutProperty("unnumbered", "visibility") === "visible"`, 20),
    await js(`JSON.stringify([lost.area, lost.problem, lost.found && lost.found.trails.length])`));
  await js(`document.querySelector("#unnumbered-list details").open = true`);
  await js(`document.querySelector("#unnumbered-list li.hit").click()`);
  check("a click on one marks it on the map and offers the three things it can be; a route is made in the editor", await until(`lost.chosen === lost.found.trails[0].id && /Near route.*Not ours/.test(document.querySelector("#unnumbered-list li.current").textContent)
    && /ruter\\?area=\\w+&trail=/.test(document.querySelector("#unnumbered-list li.current a").href) && document.querySelector("#unnumbered-list details").open`, 5), await text("#unnumbered-list"));
  editing = true;
  await js(`[...document.querySelectorAll("#unnumbered-list li.current button")].find(b => b.textContent === "Near route").click()`);
  check("said to be a near route, it is apart from those to look at, and drawn solid", await until(`lost.found.trails.length === 0 && lost.found.near.length === 1 && /Near routes \\(1\\)/.test(document.getElementById("unnumbered-list").textContent)`, 15), await text("#unnumbered-list"));
  await js(`sayTrail(lost.found.near[0].segments.map(s => s.id), null)`);
  check("and put back on the list", await until(`lost.found.trails.length === 1 && lost.found.near.length === 0`, 15));
  editing = false;
  await clickOn(`document.querySelector("button.unnumbered-switch")`);
  check("their button hides them", await until(`map.getLayoutProperty("unnumbered", "visibility") === "none" && localStorage.getItem("stiflyt2.unnumbered") === "off"`, 5));
  await clickOn(`document.querySelector("button.unnumbered-switch")`);
  await until(`map.getLayoutProperty("unnumbered", "visibility") === "visible"`, 5);
}
// The huts (the feature `huts`): on the map by the symbols of what kind they are, and what there is to settle of them.
if (EDIT && await js(`hasHuts()`)) {
  check("the huts are on the map by what kind they are, DNT's red and the others blue", await until(`Boolean(huts.all) && map.getSource("huts")._data.features.some(f => f.properties.number === 900001 && f.properties.kind === "unstaffed" && f.properties.colour === "dnt")
    && map.getSource("huts")._data.features.some(f => f.properties.number === 900002 && f.properties.colour === "other") && map.hasImage("hut-unstaffed-dnt") && map.getLayoutProperty("huts", "visibility") === "visible"`, 20));
  check("DNT's hut that is no place of ours is among the area's to look at", await until(`huts.found && huts.found.new.some(h => h.number === 900001) && /Huts to look at/.test(document.getElementById("hut-list").textContent)`, 20), await text("#hut-list"));
  await js(`[...document.querySelectorAll("#hut-list li.hit")].find(li => /The walk hut/.test(li.textContent)).click()`);
  check("a click on it says what it is, with its symbol, and offers to make it a place", await until(`/The walk hut.*Unstaffed, DNT/.test((document.querySelector(".hut-said") || {}).textContent || "") && Boolean(document.querySelector(".hut-said svg.hut-symbol")) && /Make it a place of ours/.test(document.querySelector(".hut-said").textContent)`, 10), await text(".hut-said"));
  await js(`huts.popup.remove()`);
  await clickOn(`document.querySelector("button.hut-switch")`);
  check("the huts' button hides them", await until(`map.getLayoutProperty("huts", "visibility") === "none" && localStorage.getItem("stiflyt2.huts") === "off"`, 5));
  await clickOn(`document.querySelector("button.hut-switch")`);
}
// Tracks (the feature `tracks`): a GPX file added in the page along a route, cleaned of a jump, opened, a part of it cut out
// on the map and put back, and taken away.
if (await js(`hasTracks()`)) {
  await toPart("tab-tracks");
  check("the tracks part lists the area's tracks", await until(`view === "tracks" && Array.isArray(tracksAll) && /Tracks in/.test(document.querySelector("#panel h2").textContent)`, 15), await text("#panel h2"));
  check("the routes are held against the tracks there: asked for, and answered", await until(`Boolean(tracksOff) && Array.isArray(tracksOff.list)`, 30), await js(`tracksOff && JSON.stringify(tracksOff).slice(0, 120)`));
  check("the photos and the heritage sites are layers there too, each with its button", await until(`(!hasPhotos() || !photoControl.box.hidden) && !heritageControl.box.hidden && map.getLayoutProperty("heritage-fill", "visibility") === "visible"`, 10));
  if (EDIT) {
    editing = true;
    check("and offers to add GPX files", await js(`/Choose GPX files/.test(document.querySelector("#panel .photo-drop").textContent)`));
    // Along the middle of a line of the area: a point every 3 seconds, 4 metres apart, and one that jumps 300 m away.
    // (A whole line, not one cut to a tile: the route lines as the route editor reads them.)
    await js(`(async () => { const f = (await get("owned/routes.geojson", { season })).features.find(f => f.properties.codes.split(", ").some(c => c.startsWith(area)) && f.geometry.type === "LineString" && f.geometry.coordinates.length > 20), c = f.geometry.coordinates;
      const at = c.slice(Math.floor(c.length / 4), Math.floor(c.length * 3 / 4)), pts = [];
      // A point every 4 m along the line, as one walks it.
      const m = (a, b) => Math.hypot((b[0] - a[0]) * 111320 * Math.cos(a[1] * Math.PI / 180), (b[1] - a[1]) * 110540);
      for (let i = 0, carry = 0; i < at.length - 1 && pts.length < 800; i++) {
        const d = m(at[i], at[i + 1]);
        for (let s = carry; s < d; s += 4) pts.push([at[i][0] + (at[i + 1][0] - at[i][0]) * s / d, at[i][1] + (at[i + 1][1] - at[i][1]) * s / d]);
        carry = (4 - ((d - carry) % 4)) % 4;
      }
      if (pts.length > 10) pts[Math.floor(pts.length / 2)][1] += 0.003;
      const t0 = Date.UTC(2025, 7, 14, 7), gpx = '<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Trial walk</name><trkseg>'
        + pts.map((p, i) => '<trkpt lat="' + p[1].toFixed(7) + '" lon="' + p[0].toFixed(7) + '"><ele>' + (900 + i * 0.2).toFixed(1) + '</ele><time>' + new Date(t0 + i * 3000).toISOString() + '</time></trkpt>').join("") + '</trkseg></trk></gpx>';
      await addTracks([new File([gpx + "<!-- " + Date.now() + " -->"], "trial.gpx", { type: "application/gpx+xml" })]); })()`);
    check("a GPX file is added, and it says so", await until(`(tracksAll || []).some(t => t.name === "Trial walk") && /1 track added/.test(document.getElementById("panel").textContent)`, 20), await text("#panel"));
    await js(`openTrack(tracksAll.find(t => t.name === "Trial walk").id)`);
    check("opened, it says what it comes to and what cleaning took out, and is drawn on the map with the track as it came",
      await until(`Boolean(trackShown && trackShown.line) && /Length/.test(document.querySelector("#panel dl.facts").textContent) && /1 point that jumped away was taken out/.test(document.getElementById("panel").textContent)
        && map.querySourceFeatures("track-open").length > 0 && map.querySourceFeatures("track-came").length > 0 && location.search.includes("track=")`, 20), await text("#panel"));
    check("with its times and heights, it offers to be checked against Naismith's rule and the height model",
      /Against Naismith's rule and the height model/.test(await text("#panel")) && await js(`[...document.querySelectorAll("#panel button")].some(b => b.textContent === "Check it now")`));
    await until(`!map.isMoving()`, 10);
    await clickOn(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Cut out a part")`);
    const ends = await js(`JSON.stringify((() => { const c = trackShown.line.coordinates[0]; return [c[Math.floor(c.length / 5)], c[Math.floor(c.length * 2 / 5)]]; })())`);
    await click(await onMap(JSON.stringify(JSON.parse(ends)[0])));
    check("a part to cut out begins where the track is clicked", await until(`placing && placing.trackCut && Boolean(placing.from) && /where it ends/.test(document.getElementById("hint").textContent)`, 5));
    await click(await onMap(JSON.stringify(JSON.parse(ends)[1])));
    check("and ends at the next click: the track is in two parts, and the cut is listed", await until(`trackShown && trackShown.parts === 2 && /Cut out by hand/.test(document.getElementById("panel").textContent)`, 15), await text("#panel"));
    check("and Undo offers to take that back", await until(`!document.getElementById("undo").hidden && /Undo: a part cut out of a track/.test(document.getElementById("undo").textContent)`, 10), await text("#undo"));
    await clickOn(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Put it back")`);
    check("put back, it is one part again", await until(`trackShown && trackShown.parts === 1 && trackShown.cuts && trackShown.cuts.length === 0`, 15), await text("#panel"));
    const trial = await js("trackOpen");
    // The area's tracks are a layer of their own, whatever part is shown: among the routes they are on the map too,
    // and a button among the map's own hides them and shows them again. The choice is remembered.
    await js(`visit({ track: null })`);
    await toPart("lens-routes");
    check("among the routes the area's tracks are on the map too, green, with a button of their own among the map's",
      await until(`view === "routes" && !trackControl.box.hidden && map.getLayoutProperty("tracks", "visibility") === "visible" && map.getSource("tracks")._data.features.length > 0
        && map.getLayoutProperty("track-open", "visibility") === "none" && map.getPaintProperty("tracks", "line-color") === "#1a9641"`, 10),
      await js(`[view, trackControl.box.hidden, map.getLayoutProperty("tracks", "visibility"), map.getPaintProperty("tracks", "line-color")].join(" ")`));
    await clickOn(`document.querySelector("button.track-switch")`);
    check("the track button hides them, and says so", await until(`map.getLayoutProperty("tracks", "visibility") === "none" && trackSwitch.getAttribute("aria-pressed") === "false" && localStorage.getItem("stiflyt2.tracks") === "off"`, 5));
    await clickOn(`document.querySelector("button.track-switch")`);
    check("and shows them again", await until(`map.getLayoutProperty("tracks", "visibility") === "visible" && trackSwitch.getAttribute("aria-pressed") === "true" && localStorage.getItem("stiflyt2.tracks") === "on"`, 5));
    await toPart("tab-tracks");
    await until(`view === "tracks"`, 10);
    await js(`fetch("/api/v1/tracks/" + ${JSON.stringify(trial)}, { method: "DELETE", headers: THROUGH }).then(() => visit({ track: null })).then(loadTracks)`);
    check("taken away, the trial track is gone", await until(`!(tracksAll || []).some(t => t.id === ${JSON.stringify(trial)}) && !trackOpen`, 10));
    editing = false;
  }
  await toPart("lens-routes");
  await until(`view === "routes"`, 10);
} else check("the tracks part is not there for one who does not have the feature", await js(`document.getElementById("tab-tracks").hidden`));

// Reports (the feature `reports`): how long since each route was inspected, as a list and on the map; a report made in the form.
if (await js(`hasReports()`)) {
  await toPart("tab-reports");
  check("the reports part lists the routes, those longest since first, with what the colours mean, and others' routes apart", await until(`view === "reports" && Array.isArray(upkeep)
    && document.querySelectorAll("#panel li.hit .age-dot").length === upkeep.filter(r => r.ours !== false).length && /due/.test(document.querySelector("#panel .since-legend").textContent)`, 20), await text("#panel h2"));
  // What the year came to (M6): the fold opens to a table of the year, the area's and all of them, and a spreadsheet.
  await js(`(() => { yearOpen = true; render(); return true; })()`);
  check("among the reports, what the year came to, in words, and the year as a spreadsheet", await until(`Boolean(document.querySelector(".year-fold[open]"))
    && Boolean(yearSaid) && (Boolean(document.querySelector(".year-fold dl.facts")) || /Nothing reported that year/.test(document.querySelector(".year-fold").textContent))
    && document.querySelector(".year-fold a[download]").href.includes("reports/year.csv?year=")`, 20), await text(".year-fold"));
  await js(`(() => { yearOpen = false; render(); return true; })()`);
  if (await js(`hasPhotos()`)) check("the photos are on the map among the reports too, with the button that hides them", await until(`photosFor === area && !photoControl.box.hidden
    && map.getLayoutProperty("photos", "visibility") === (photosShown ? "visible" : "none")`, 10));
  // A route opens among the reports: the map keeps their colours, what they say of it comes first, and back is back to the list.
  const listed = JSON.parse(await js(`JSON.stringify(upkeepListed().rows.map(r => r.code))`));
  if (listed.length) {
    await clickOn(`document.querySelector("#panel li.hit")`);
    check("a route clicked in the reports list opens among the reports, its upkeep before its description", await until(`view === "reports" && route === ${JSON.stringify(listed[0])}
      && document.getElementById("tab-reports").getAttribute("aria-current") === "page" && /view=reports/.test(location.search) && /route=/.test(location.search)
      && (() => { const h = [...document.querySelectorAll("#panel h2")].map(x => x.textContent); return h.includes("Upkeep") && h.indexOf("Upkeep") < h.indexOf("Description"); })()`, 15), await text("#panel"));
    check("the map keeps the colours of the reports, and the open route is an outline round them", await js(`map.getPaintProperty("routes", "line-color") === AGE_COLOURS.never
      && JSON.stringify(map.getPaintProperty("route-open", "line-gap-width")) === JSON.stringify(SINCE_WIDTH)`));
    check("its back button says it goes back to the reports", /^‹ Reports in /i.test(await text("#panel .backbar .btn")), await text("#panel .backbar .btn"));
    if (listed.length > 1) {
      await clickOn(`document.querySelector("#panel .backbar .step[aria-label='The next route in the list']")`);
      check("› is the next route in the reports list", await until(`view === "reports" && route === ${JSON.stringify(listed[1])}`, 10), await js("route"));
    }
    await clickOn(`document.querySelector("#panel .backbar .btn")`);
    check("back, the reports list is there again", await until(`view === "reports" && route === null && Boolean(document.querySelector("#panel .since-legend"))`, 10), await text("#panel h2"));
    // The map moved to the area when it came (asking the server where it is): that first, then here.
    await js("arriving.then(() => true)");
    await until(`!map.isMoving()`, 10);
    const ours = await js(`(() => { const mine = new Set(upkeepListed().rows.map(r => r.id)); const f = shownLines().features.filter(f => { const ids = f.properties.ids.split("|").filter(Boolean); return ids.length === 1 && mine.has(ids[0]); })
      .sort((a, b) => b.geometry.coordinates.length - a.geometry.coordinates.length)[0]; if (!f) return null; const c = f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)]; map.jumpTo({ center: c, zoom: 13 }); return JSON.stringify(c); })()`);
    if (ours) {
      const shown = await js(`typeof photosShown !== "undefined" && photosShown`);
      await js(`(() => { if (typeof photosShown !== "undefined") { photosShown = false; drawPhotos(); } })()`);       // a photo there would take the click
      // The route's tiles at this zoom are fetched first, and the spot is taken anew from them (the overview's lines
      // are simplified, and may lie a little beside the line drawn here).
      await until(`map.areTilesLoaded() && !map.isMoving()`, 15);
      // Between two corners of a stretch, near the middle of the map, where nothing else lies (a sign post at a
      // junction would take the click).
      const here = await js(`(() => { const mine = new Set(upkeepListed().rows.map(r => r.id)), c = map.getCenter(), spots = [];
        for (const f of shownLines().features) { const ids = f.properties.ids.split("|").filter(Boolean), q = f.geometry.coordinates; if (ids.length !== 1 || !mine.has(ids[0])) continue;
          for (let i = 1; i < q.length; i++) { const m = [(q[i - 1][0] + q[i][0]) / 2, (q[i - 1][1] + q[i][1]) / 2]; spots.push({ d: Math.hypot(m[0] - c.lng, m[1] - c.lat), m }); } }
        spots.sort((a, b) => a.d - b.d);
        for (const { m } of spots.slice(0, 80)) { const p = map.project(m), under = map.queryRenderedFeatures([[p.x - 9, p.y - 9], [p.x + 9, p.y + 9]]).map(f => f.layer.id);
          if (under.includes("routes") && !under.some(l => /site|post|entr|photo|ray|heritage|track/.test(l))) return JSON.stringify(m); }
        return JSON.stringify(${ours}); })()`);
      await until(`routesAt(map.project(${here})).length > 0`, 10);
      await click(await onMap(here));
      check("a click on a route on the map opens it among the reports", await until(`view === "reports" && Boolean(route)`, 10), `${await js("view")} ${await js("route")}; `
        + `at the spot: ${await js(`JSON.stringify({ routes: routesAt(map.project(${here})), zoom: map.getZoom(), under: map.queryRenderedFeatures(map.project(${here})).map(f => f.layer.id).slice(0, 8) })`)}`);
      await js(`visit({ route: null }); if (typeof photosShown !== "undefined") { photosShown = ${shown}; drawPhotos(); }`);
    } else console.log("    (no stretch here is walked by one of our routes only: the click on the map among the reports is not checked)");
  }
  if (EDIT) {
    editing = true;
    const target = await js(`upkeep[0].code`);
    await js(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Report").click()`);
    await until(`Boolean(reportAsk) && Boolean(document.querySelector("form.entry-form select"))`, 10);
    await js(`(() => { const s = [...document.querySelectorAll("form.entry-form select")].find(x => x.getAttribute("aria-label") === "Add a route"); s.value = upkeep[0].id; s.dispatchEvent(new Event("change")); })()`);
    await until(`reportAsk.covers.length === 1`, 5);
    check("the form shows the days photos were taken near the route, or says there are none", await until(`Boolean(photoDays) && /photos/i.test(document.querySelector("form.entry-form").textContent)`, 10), await text("form.entry-form .photo-days"));
    await js(`document.querySelector("form.entry-form input[name=condition]").click()`);
    await js(`(() => { const t = document.querySelector("form.entry-form textarea"); t.value = "Trial inspection"; t.dispatchEvent(new Event("input")); document.querySelector("form.entry-form").requestSubmit(); })()`);
    check("a report is made in the form, and opens", await until(`Boolean(reportOpen) && /Inspection/.test(document.querySelector("#panel h2").textContent) && /Trial inspection/.test(document.getElementById("panel").textContent)`, 15), await text("#panel"));
    check("the route it covered is no longer never inspected, and is green on the map", await until(`upkeep.find(r => r.code === ${JSON.stringify(target)}).inspection !== null
      && map.getSource("since") && sinceLines.length > 0`, 10));
    await js(`showRoute(${JSON.stringify(target)})`);
    check("the route says when it was last inspected", await until(`/Last inspected: \\d/.test(document.getElementById("panel").textContent)`, 15), await text("#panel"));
    await js(`openReport(reportsAll.find(r => r.text === "Trial inspection").id)`);
    await until(`Boolean(reportOpen) && Boolean([...document.querySelectorAll("#panel button")].find(b => b.textContent === "Take it away"))`, 10);
    await js(`[...document.querySelectorAll("#panel button")].find(b => b.textContent === "Take it away").click()`);
    check("taken away, the trial report is gone", await until(`!reportOpen && !(reportsAll || []).some(r => r.text === "Trial inspection")`, 10));
    editing = false;
  }
  await toPart("lens-routes");
  await until(`view === "routes"`, 10);
} else check("the reports part is not there for one who does not have the feature", await js(`document.getElementById("tab-reports").hidden`));

// Who owns the ground (the feature `landowners`): a route's properties in order, and the property at a click on the map.
// Who owns them is asked of the register only on the test viewer, which has no account for it: never of the real one.
if (await js(`hasLandowners()`)) {
  await toPart("tab-landowners");
  check("the owners tab lists the area's routes to open", await until(`view === "landowners" && document.querySelectorAll("#panel li.hit").length === over.routes.length
    && /Landowners in/.test(document.querySelector("#panel h2").textContent)`, 15), await text("#panel h2"));
  await clickOn(`document.querySelector("#panel li.hit")`);
  check("a route opens among the owners, with the properties it crosses first", await until(`view === "landowners" && Boolean(route)
    && document.querySelector("#panel h2.next").textContent === "Landowners" && ownedAlong && Boolean(ownedAlong.found)
    && /along its .* km, in the order it crosses them/.test(document.getElementById("panel").textContent)`, 20), await text("#panel"));
  if (await js(`ownedAlong.found.properties.length > 0`)) {
    await mouse("mouseMoved", ...Object.values(await centre(`document.querySelector("#panel .owned-along li.hit")`)));
    check("pointing at a property lights up where the route crosses it", await until(`map.getSource("owned").serialize().data.features.some(f => f.geometry.type === "LineString")`, 5));
  } else console.log("    (the route crosses no parcel here: pointing at one is not tried)");
  await clickOn(`document.querySelector("#panel .backbar .btn")`);
  await until(`view === "landowners" && route === null`, 10);
  // A click off the routes: the property there, or that none is known there.
  await until(`map.areTilesLoaded() && !map.isMoving()`, 15);      // a spot off the routes is found among the lines drawn
  const off = await js(`(() => { const c = map.getCenter(); for (let dx = 0; dx < 400; dx += 40) for (const sx of [1, -1]) {
      const p = map.project(c); p.x += sx * dx; p.y += 60; if (!routesAt(p).length) { const r = document.getElementById("map").getBoundingClientRect(); return JSON.stringify({ x: Math.round(r.left + p.x), y: Math.round(r.top + p.y) }); } } return "null"; })()`);
  await click(JSON.parse(off));
  check("a click off the routes asks what property lies there, and says it in a box on the map", await until(`Boolean(ownedAt) && (Boolean(ownedAt.found) || Boolean(ownedAt.problem))
    && Boolean(document.querySelector(".owned-box")) && !/Looking it up/.test(document.querySelector(".owned-box").textContent)`, 15), await text(".owned-box"));
  // A second click while the box is open: the box moves there and says what is there, not "Looking it up…" for ever.
  const first = await js(`ownedAt.lon`), again = JSON.parse(off);
  await click({ x: again.x + 25, y: again.y + 25 });
  check("a second click moves the box and says what lies there", await until(`Boolean(ownedAt) && ownedAt.lon !== ${first} && (Boolean(ownedAt.found) || Boolean(ownedAt.problem))
    && Boolean(document.querySelector(".owned-box")) && !/Looking it up/.test(document.querySelector(".owned-box").textContent)`, 15), await text(".owned-box"));
  if (!TOKEN && await js(`Boolean(ownedAt.found && ownedAt.found.units.some(u => u.id))`)) {
    await clickOn(`[...document.querySelectorAll(".owned-box button")].find(b => b.textContent === "Who owns it")`);
    check("with no account for the register, asking who owns it says so", await until(`/no account for Kartverket's property register/.test(document.querySelector(".owned-box").textContent)`, 15), await text(".owned-box"));
  }
  await js(`ownedPopup.remove()`);
  await toPart("lens-routes");
  await until(`view === "routes"`, 10);
} else check("the owners tab is not there for one who does not have the feature", await js(`document.getElementById("tab-landowners").hidden`));

// Who manages the land (the feature `authorities`): an area's protected areas and municipalities with the routes that
// cross them, a route's in the order it crosses them, a part of it, and who manages the land at a click on the map.
if (await js(`hasAuthorities()`)) {
  await toPart("tab-authorities");
  check("the authorities tab lists who manages the land the area's routes cross, then the routes", await until(`view === "authorities" && Boolean(authArea && authArea.found)
    && /Who manages the land in/.test(document.querySelector("#panel h2").textContent) && document.querySelectorAll("#panel li.hit").length >= over.routes.length`, 20), await text("#panel"));
  check("the map draws the protected areas, reindeer herding and wild reindeer among them", await js(`map.getLayoutProperty("auth-protected-fill", "visibility") === "visible" && map.getLayoutProperty("auth-wild-edge", "visibility") === "visible"`));
  await clickOn(`[...document.querySelectorAll("#panel li.hit")].find(li => li.querySelector(".code"))`);
  check("a route opens among the authorities, with who manages the land it crosses in order", await until(`view === "authorities" && Boolean(route)
    && document.querySelector("#panel h2.next").textContent === "Who manages the land" && authAlong && Boolean(authAlong.found)
    && /in the order it crosses them/.test(document.getElementById("panel").textContent)`, 20), await text("#panel"));
  if (await js(`authAlong.found.municipalities.length > 0`)) {
    await mouse("mouseMoved", ...Object.values(await centre(`document.querySelector("#panel ul.auth li.hit")`)));
    check("pointing at one lights up where the route is in it", await until(`map.getSource("auth-hot").serialize().data.features.length > 0`, 5));
  }
  // The first half of it: from km 0 to halfway, whatever its length.
  const half = await js(`Math.round(authAlong.found.metres / 200) / 10`);
  await js(`(() => { const [a, b] = document.querySelectorAll(".part-ask input"); a.value = "0"; b.value = "${half}"; })()`);
  await clickOn(`[...document.querySelectorAll(".part-ask button")].find(b => b.textContent === "Show")`);
  check("a part of the route is asked for, and said", await until(`authAlong && authAlong.found && authAlong.found.from_m === 0 && authAlong.found.to_m === ${Math.round(half * 1000)}
    && /From km 0.0 to/.test(document.getElementById("panel").textContent)`, 20), await text("#panel"));
  await clickOn(`document.querySelector("#panel .backbar .btn")`);
  await until(`view === "authorities" && route === null`, 10);
  await until(`map.areTilesLoaded() && !map.isMoving()`, 15);      // a spot off the routes is found among the lines drawn
  const off = await js(`(() => { const c = map.getCenter(); for (let dx = 0; dx < 400; dx += 40) for (const sx of [1, -1]) {
      const p = map.project(c); p.x += sx * dx; p.y += 60; if (!routesAt(p).length) { const r = document.getElementById("map").getBoundingClientRect(); return JSON.stringify({ x: Math.round(r.left + p.x), y: Math.round(r.top + p.y) }); } } return "null"; })()`);
  await click(JSON.parse(off));
  check("a click off the routes says who manages the land there", await until(`Boolean(document.querySelector(".owned-box")) && !/Looking it up/.test(document.querySelector(".owned-box").textContent)
    && document.querySelector(".owned-box").textContent.length > 3`, 15), await text(".owned-box"));
  await js(`authPopup.remove()`);
  await toPart("lens-routes");
  await until(`view === "routes"`, 10);
} else check("the authorities tab is not there for one who does not have the feature", await js(`document.getElementById("tab-authorities").hidden`));

// The manual list: a route put on it says what a person is to look at; the area lists it, the map draws it in
// magenta when asked, and the route says it. Taken off again at the end.
if (EDIT && await js(`(me.features || []).includes("routes")`)) {
  editing = true;
  await toPart("lens-routes");
  await until(`view === "routes" && Boolean(over)`, 10);
  const first = await js(`over.routes[0].id`);
  const put = await js(`fetch("/api/v1/owned/routes/${first}", { headers: THROUGH }).then(r => r.json())
    .then(d => fetch("/api/v1/owned/routes/${first}/manual", { method: "PUT", headers: { ...THROUGH, "Content-Type": "application/json" }, body: JSON.stringify({ version: d.version, why: "Stops short of the hut" }) }))
    .then(r => r.status)`);
  check("a route is put on the manual list", put === 200, put);
  await js(`loadArea().then(render)`);
  check("the area offers to show what is for a person to look at", await until(`Boolean(document.querySelector("#panel .how.manual")) && /for a person to look at \\(1\\)/.test(document.querySelector("#panel .how.manual").textContent)`, 15), await text("#panel .how.manual"));
  await clickOn(`document.querySelector("#panel .how.manual input")`);
  check("shown, it lists the route with what, and the map draws the band", await until(`/Stops short of the hut/.test(document.querySelector("#panel .how.manual").textContent)
    && map.getLayoutProperty("routes-manual", "visibility") === "visible"`, 10), await text("#panel .how.manual"));
  await clickOn(`document.querySelector("#panel .how.manual li.hit")`);
  check("the route opened says what a person is to look at", await until(`Boolean(document.getElementById("manual-said")) && /Stops short of the hut/.test(document.getElementById("manual-said").textContent)`, 15), await text("#panel"));
  await until(`[...document.querySelectorAll("#manual-said button")].some(b => /Take it off the list/.test(b.textContent))`, 15);
  await js(`[...document.querySelectorAll("#manual-said button")].find(b => /Take it off the list/.test(b.textContent)).click()`);
  check("taken off the list, it says so no more", await until(`route && !document.getElementById("manual-said") && !(over.routes.find(r => r.id === "${first}") || {}).manual`, 15), await text("#panel"));
  // Kept as made, so that the route editor's walk below starts with nothing of this unsaved.
  await js(`fetch("/api/v1/work/save", { method: "POST", headers: THROUGH })`);
  await js(`localStorage.removeItem("stiflyt2.manual"); manualShown = false`);
  await clickOn(`document.querySelector("#panel .backbar .btn")`);
  await until(`view === "routes" && route === null`, 10);
  editing = false;
}

// The role switch: one who may change things looks at the pages as a reader, and is one to the server too.
if (await js(`Boolean(me.may_look_as && me.may_look_as.length)`)) {
  const holds = await js("me.role"), where = await js("area");
  check("the foot of the side offers to show the pages as a lesser role", (await text(".role-switch")).includes("Show the pages as"), await text(".role-switch"));
  await js(`(() => { const s = document.querySelector(".role-switch select"); s.value = "reader"; s.dispatchEvent(new Event("change")); })()`);
  check("as a reader, the page says so and the server answers as to a reader", await until(`typeof me !== "undefined" && me.role === "reader" && me.really === ${JSON.stringify(holds)} && !me.operates && /Shown as a reader sees it/.test((document.querySelector(".role-switch") || {}).innerText || "")`, 20), await text(".role-switch"));
  await open(`?area=${where}&view=signs`);
  await until(`view === "signs" && Boolean(found) && document.querySelectorAll("#panel li.hit").length > 0`);
  await clickOn(`document.querySelector("#panel li.hit")`);
  check("a reader can choose no sign and is offered nothing to change", await until(`Boolean(open) && document.querySelectorAll("#panel .plate").length > 0 && document.querySelectorAll("#panel .plate:not([disabled])").length === 0 && ![...document.querySelectorAll("#panel button")].some(b => /No signs here|Another post|Change/.test(b.textContent))`, 10));
  check("and is refused by the server, not only by the page", await js(`fetch("/api/v1/signs/undo", { headers: THROUGH }).then(r => r.status === 403)`));
  if (await js("hasIssues()")) {
    await open(`?area=${where}&view=issues`);
    check("a reader looks at the issues and is offered none to report", await until(`view === "issues" && Array.isArray(entries) && /Issues in/.test(document.querySelector("#panel h2.area")?.textContent || "") && ![...document.querySelectorAll("#panel button")].some(b => /Report an issue/.test(b.textContent))`, 15));
  }
  await clickOn(`[...document.querySelectorAll(".role-switch button")].find(b => b.textContent.startsWith("Back to"))`);
  check("back as oneself", await until(`typeof me !== "undefined" && me.role === ${JSON.stringify(holds)} && me.really === null`, 20), await text(".role-switch"));
  await until(`Boolean(over)`);
} else console.log("    (asked with a token, or by one with no lesser role to look as: the role switch is not checked)");

// The seasons: the winter's routes are routes of their own, chosen at the top; the address says which is shown.
{
  check("a sun and a snowflake in the band at the top: the summer's routes are shown",
    await js(`[...document.querySelectorAll("header .top #season button")].map(b => b.getAttribute("aria-label") + (b.getAttribute("aria-pressed") === "true" ? "*" : "")).join(" ") === "Summer* Winter"
      && [...document.querySelectorAll("#season button")].map(b => b.textContent).join("") === "\u2600\uFE0E\u2744\uFE0E"`), await js(`document.getElementById("season").outerHTML`));
  // Seven lenses (all the features, as here) do not go on one line beside the map: they take two.
  check("the parts and the search each on one line, the lenses on one or two",
    await js(`(() => { const lines = sel => new Set([...document.querySelectorAll(sel)].filter(e => e.offsetParent).map(e => Math.round(e.getBoundingClientRect().top))).size;
      return lines(".partsrow nav a") === 1 && lines("#lenses a") <= 2; })()`), await js(`[...document.querySelectorAll("#lenses a, .partsrow nav a")].filter(e => e.offsetParent).map(e => e.textContent + "@" + Math.round(e.getBoundingClientRect().top)).join(" ")`));
  holdBack = /routes\.marks\?season=winter/;
  await clickOn(`[...document.querySelectorAll("#season button")].find(b => b.dataset.season === "winter")`);
  check("while the winter is coming, its snowflake turns", await until(`Boolean(document.querySelector(".season-switch button.coming[data-season=winter]"))
    && document.querySelector(".season-switch").getAttribute("aria-busy") === "true" && season === "summer"`, 3), await js(`document.getElementById("season").outerHTML`));
  holdBack = null;
  check("chosen, the winter: the address says so, and the areas and the lines are the winter's",
    await until(`season === "winter" && location.search.includes("season=winter") && document.body.classList.contains("winter") && Array.isArray(areas) && !document.querySelector(".season-switch button.coming")
      && areas.every(a => a.routes >= 0) && /Areas, in the winter/.test(document.querySelector("#panel h2").textContent)`, 20), await text("#panel"));
  check("and the winter's lines on the map are none of the summer's", await js(`shownLines().features.every(f => !/\\|bre1[89]\\|/.test(f.properties.codes_in_use || ""))`));
  check("and they are blue, thicker, on a wider white edge", await until(`JSON.stringify(map.getPaintProperty("routes", "line-color")) === JSON.stringify(routeLineColour()) && routeLineColour()[0] === "match"
    && JSON.stringify(routeLineColour()).includes(WINTER_COLOUR)
    && JSON.stringify(map.getPaintProperty("routes", "line-width")) === JSON.stringify(ROUTE_WIDTH.winter) && map.getLayoutProperty("routes-edge", "visibility") !== "none"
    && JSON.stringify(map.getPaintProperty("routes-edge", "line-width")) === JSON.stringify(ROUTE_EDGE.winter)`, 10),
    await js(`JSON.stringify([map.getPaintProperty("routes", "line-color"), map.getLayoutProperty("routes-edge", "visibility"), map.getPaintProperty("routes-edge", "line-width")])`));
  // The winter's days (the feature `winter`): a winter route of the area made ours (Turrutebasen's bre8v), its days said
  // in the fold below the routes, for all ticked at once; where it stands is said in the list. Taken away at the end.
  if (EDIT && await js(`["winter", "lines"].every(f => (me.features || []).includes(f))`)) {
    editing = true;
    const made = await js(`get("areas/bre/report", { season: "winter" }).then(r => { const c = r.all.find(x => x.code === "bre8v");
      return c && c.kind === "candidate" ? send("POST", "owned/routes", { candidate_id: c.id }).then(d => d.id) : c && c.id; })
      .then(id => send("POST", "work/save").then(() => id))`);       // made and saved: no change waits for the editor's steps
    await js(`arriving.then(() => get("owned/areas", { season })).then(l => { areas = areasKept[season] = l; return true; })`);
    await js(`visit({ view: "routes", area: "bre", route: null, site: null })`);
    check("in the winter, an area's routes have the winter's fold below them", await until(`area === "bre" && Boolean(over)
      && over.routes.some(r => r.id === ${JSON.stringify(made)}) && Boolean(document.querySelector("#panel .winter-fold")) && Boolean(winterHere())`, 30), await text("#panel"));
    await js(`(() => { winterOpen = true; render(); return true; })()`);
    await clickOn(`[...document.querySelectorAll("#panel .winter-fold button")].find(b => b.textContent === "Choose all")`);
    check("ticked, the routes are offered the days", await until(`Boolean(document.querySelector("#panel .winter-form input[name=opens]"))`, 10), await text("#panel .winter-fold"));
    await js(`(() => { const f = document.querySelector("#panel .winter-form"), d = n => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
      f.elements.opens.value = d(-7); f.elements.closes.value = d(3); f.requestSubmit(); return true; })()`);
    check("kept, the route is open, in the fold and in the list", await until(`Boolean(winterHere()) && winterHere().counts.open > 0
      && [...document.querySelectorAll("#panel ul:not(.winter-list) li.hit .tag")].some(t => t.textContent === "Open")`, 20), await text("#panel"));
    check("and the map draws its line as open: the tiles are asked for with the day", await until(`map.getSource("routes").tiles[0].includes("&on=")
      && map.querySourceFeatures("routes", { sourceLayer: "routes" }).some(f => f.properties.winter === 4)`, 20),
      await js(`map.getSource("routes").tiles[0] + " " + JSON.stringify([...new Set(map.querySourceFeatures("routes", { sourceLayer: "routes" }).map(f => f.properties.winter))])`));
    await js(`(() => { winterDayChosen("${new Date(Date.now() + 40 * 864e5).toISOString().slice(0, 10)}"); return true; })()`);
    check("on a day after it closes, the list and the map say closed", await until(`Boolean(winterHere()) && winterHere().counts.closed > 0
      && map.querySourceFeatures("routes", { sourceLayer: "routes" }).some(f => f.properties.winter === 1)`, 20), await text("#panel .winter-fold"));
    await js(`(() => { winterDayChosen(null); return true; })()`);
    await until(`Boolean(winterHere())`, 15);
    const gone = await js(`send("PUT", "winter/periods", { routes: [${JSON.stringify(made)}], winter: winterHere().winter, opens: null, closes: null }).then(() => "ok", e => e.message)`);
    check("and taken away again", gone === "ok", gone);
    await js(`(() => { winterChosen.clear(); loadWinter(true); return true; })()`);
    editing = false;
  }
  await clickOn(`document.getElementById("tab-signs")`);
  check("the winter has signs of its own, on posts of their own", await until(`view === "signs" && (!area || (Boolean(found) && found.season === "winter"
    && found.sites.every(s => s.key.startsWith("v-")) && /hang on posts of their own/.test(document.getElementById("panel").textContent)))`, 20), await text("#panel"));
  await clickOn(`[...document.querySelectorAll("#season button")].find(b => b.dataset.season === "summer")`);
  check("and back to the summer, the summer's signs", await until(`season === "summer" && !location.search.includes("season=") && view === "signs" && (!area || (Boolean(found) && found.season === "summer"))`, 20), await js("location.search"));
  await js("arriving.then(() => true)");
  await js(`visit({ view: "routes", area: "bre", route: null, site: null })`);
  check("and the summer's routes again", await until(`view === "routes" && area === "bre" && Boolean(over) && over.routes.length > 0`, 20), await js("location.search"));
}
// A route that is discontinued and kept for its history: listed apart under the area's routes, opened with what it
// is, drawn grey and dotted, and found by the search.
if (await js(`Boolean(over && over.discontinued && over.discontinued.length)`)) {
  const gone = await js(`over.discontinued[0].code`);
  check("the discontinued routes are listed apart, under those in use", await js(`/^Discontinued \\(\\d+\\)$/.test(document.querySelector("#gone summary").textContent)
    && !over.routes.some(r => r.code === ${JSON.stringify(gone)}) && !document.querySelector("#gone").open`), await text("#gone"));
  await js(`(() => { const s = document.getElementById("seek"); s.value = ${JSON.stringify(gone)}; s.dispatchEvent(new Event("input")); })()`);
  check("looked for by its code in the area, it is shown among them", await until(`document.querySelector("#gone").open && [...document.querySelectorAll("#gone li.hit .code")].some(c => c.textContent === ${JSON.stringify(gone)})`, 10), await text("#panel"));
  await clickOn(`[...document.querySelectorAll("#gone li.hit")].find(l => l.querySelector(".code").textContent === ${JSON.stringify(gone)})`);
  check("it opens, and says first that it is discontinued, since when and why", await until(`route === ${JSON.stringify(gone)} && /^Discontinued\\. Since \\d+ \\w+ \\d{4}: \\S/.test((document.getElementById("gone-said") || {}).textContent || "")
    && Boolean(shownRoute && shownRoute.detail)`, 20), await text("#panel"));
  check("and is drawn grey and dotted, over the lines it ran", await until(`map.getPaintProperty("route-open", "line-color") === GONE_GREY && Array.isArray(map.getPaintProperty("route-open", "line-dasharray"))
    && JSON.stringify(map.getFilter("route-open")).includes("gone_ids") && shownLines().features.some(f => f.properties.gone_ids.includes("|" + over.discontinued[0].id + "|"))`, 10),
    await js(`JSON.stringify([map.getPaintProperty("route-open", "line-color"), map.getFilter("route-open")])`));
  await js(`seek = ""; visit({ route: null })`);
  check("back in the area, a route in use is drawn whole again", await until(`route === null && !map.getPaintProperty("route-open", "line-dasharray") && Boolean(document.getElementById("gone"))`, 10));
  await js(`(() => { const s = document.getElementById("search"); s.focus(); s.value = ${JSON.stringify(gone)}; s.dispatchEvent(new Event("input", { bubbles: true })); })()`);
  check("the search at the top finds it, and says that it is discontinued", await until(`!document.getElementById("search-found").hidden
    && [...document.querySelectorAll("#search-found li.hit")].some(e => e.querySelector(".code") && e.querySelector(".code").textContent === ${JSON.stringify(gone)} && /discontinued/.test(e.textContent))`, 15), await text("#search-found"));
  await js(`document.getElementById("search").dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
} else console.log("    (no route here is discontinued: how one is shown is not tried)");

// The route editor.
const yours = await js(`over.routes[0].id`);
await open("ruter");
check("the editor opens with its map", await until(`typeof map !== "undefined" && map.loaded() && document.getElementById("editing").textContent.length > 0`), await text("#editing"));
// Its search finds your own routes, whatever Turrutebasen has: typed at the top, and opened from what is found.
{
  const code = await js(`get("owned/routes/${yours}").then(r => r.code)`);
  await js(`(() => { const q = document.getElementById("q"); q.value = ${JSON.stringify(code)}; q.dispatchEvent(new Event("input")); })()`);
  check("the editor's search finds a route of yours by its code, first", await until(`!results.hidden && document.querySelector("#results h2").textContent === "Your routes"
    && document.querySelector("#found-ours li.hit .code").textContent === ${JSON.stringify(code)}`, 15), await text("#results"));
  await clickOn(`document.querySelector("#found-ours li.hit")`);
  check("and opens it", await until(`[...document.querySelectorAll("#selected dt")].some(d => d.textContent === "On foot")`, 20), (await text("#selected")).slice(0, 80));
}
await open(`ruter?yours=${yours}`);
check("the editor opens one of your routes from its address", await until(`[...document.querySelectorAll("#selected dt")].some(d => d.textContent === "On foot")`), (await text("#selected")).slice(0, 80));
check("the route editor has the person menu in its band too", await until(`Boolean(document.querySelector("h1 button.person")) && /About Stiflyt/.test(document.querySelector("h1 .person-menu").textContent)`, 10));
if (await js(`get("auth/me").then(m => (m.features || []).includes("presence"))`))
  check("the editor too shows who else is at work, at its foot",
    await others({ name: "Another Editor", page: "editor", area: "bre", route: "bre18", site: null, unsaved: 0 }, "Also here now: Another Editor (route editor, bre, bre18)"), await text("#present"));
if (await js(`Boolean(openRoute ? openRoute.height.known_m : document.querySelector("#selected .profile"))`))
  check("and draws its height profile with the same code", await until(`Boolean(document.querySelector("#selected .profile svg"))`, 25));

check("with no practice copy to go to, none is offered and nothing says practice",
  await js(`!document.querySelector("button.practise, .practice-says") && !PRACTISING && API === REAL_API && !document.body.classList.contains("practice")`));
check("the way back to the front page is at the top of the side", await js(`(() => { const a = document.querySelector("header a.home"); return Boolean(a) && new URL(a.href).pathname === "/" && a.checkVisibility() && a.getBoundingClientRect().top < 60; })()`), await text("header h1"));
check("the foot of the side is one line until it is asked for", await js(`!document.getElementById("foot").open && /Signed in as|Changes are recorded as|Read-only/.test(document.getElementById("footwho").textContent) && !document.getElementById("editing").checkVisibility()`), await text("#foot summary"));
if (await js("Boolean(EDITOR)")) check("the tools of a route are at the top of its panel", await js(`(() => { const b = [...document.querySelectorAll("#selected button")].find(x => x.textContent === "Fix the line itself"); return Boolean(b) && b.getBoundingClientRect().top < 430; })()`), await js(`String(([...document.querySelectorAll("#selected button")].find(x => x.textContent === "Fix the line itself") || { getBoundingClientRect: () => ({ top: "not there" }) }).getBoundingClientRect().top)`));
check("the editor has read the lines of your routes by itself, when the page opened", await until(`ownedLines.features.length > 0`, 30));

// A stretch of the open route: its popup says how long it is, and offers to divide it without fixing the line.
const own = await js(`(() => { const f = ownedLines.features.filter(f => f.properties.routes.some(r => r.id === openRoute.id)).sort((a, b) => b.geometry.coordinates.length - a.geometry.coordinates.length)[0];
  if (!f) return null; const at = f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)]; map.jumpTo({ center: at, zoom: 14 }); return JSON.stringify(at); })()`);
if (own) {
  await until(`map.loaded() && !map.isMoving()`, 15); await sleep(900);
  await click(await onMap(own));
  check("a stretch's popup says how long it is" + (await js("Boolean(EDITOR)") ? ", and offers to divide it there" : ""), await until(`/Stretch of .*\\d (m|km)/.test((document.querySelector(".maplibregl-popup") || {}).textContent || "") && (!EDITOR || [...document.querySelectorAll(".maplibregl-popup button")].some(b => b.textContent === "Divide it here"))`, 10), await text(".maplibregl-popup"));
  await js("closePopups()");
}
// The photos are a layer here as on the front page, with the same button; and the trails without a route number.
if (await js(`myFeatures.includes("photos")`)) {
  check("the photos are on the editor's map, with a button of their own", await until(`Array.isArray(photosAll) && !document.querySelector("button.photo-switch").closest(".maplibregl-ctrl").hidden && map.getLayoutProperty("photos", "visibility") === "visible"`, 15),
    await js(`JSON.stringify([photosFor, photosAll && photosAll.length])`));
  await clickOn(`document.querySelector("button.photo-switch")`);
  check("which hides them, and the choice is the front page's", await until(`PHOTO_LAYERS.every(id => map.getLayoutProperty(id, "visibility") === "none") && localStorage.getItem("stiflyt2.photos") === "off"`, 5));
  await clickOn(`document.querySelector("button.photo-switch")`);
  check("and shows them again", await until(`map.getLayoutProperty("photos", "visibility") === "visible" && localStorage.getItem("stiflyt2.photos") === "on"`, 5));
}
check("the huts are on the editor's map too, by the same symbols", await until(`Boolean(huts.all) && map.getLayoutProperty("huts", "visibility") === "visible" && map.getSource("huts")._data.features.some(f => f.properties.number === 900001) && !document.querySelector("button.hut-switch").closest(".maplibregl-ctrl").hidden`, 20) || !EDIT);
// So are the sign posts and the open issues; the board of a post says what hangs there.
check("the sign posts are on the editor's map", await until(`sitesAll.length > 0 && map.getSource("sites")._data.features.length === sitesAll.length && map.getLayoutProperty("site-posts", "visibility") === "visible"`, 30), await js(`JSON.stringify([layersFor, sitesAll.length])`));
{
  const at = await js(`(() => { const s = sitesAll[0]; map.jumpTo({ center: [s.lon, s.lat], zoom: 15 }); return JSON.stringify([s.lon, s.lat]); })()`);
  await until(`map.loaded() && !map.isMoving()`, 15); await sleep(900);
  const foot = await onMap(at), board = { x: foot.x + 5, y: foot.y - 31 };
  await click(board);
  check("a click on a board says what hangs there, with the way to the front page", await until(`Boolean(document.querySelector('.maplibregl-popup a[href*="view=signs"][href*="site="]'))`, 5), await text(".maplibregl-popup"));
  await js("closePopups()");
  await clickOn(`document.querySelector("button.post-switch")`);
  check("and their button hides them", await until(`map.getLayoutProperty("site-posts", "visibility") === "none" && localStorage.getItem("stiflyt2.posts") === "off"`, 5));
  await clickOn(`document.querySelector("button.post-switch")`);
}
if (await js(`myFeatures.includes("issues")`)) check("the open issues are a layer there", await js(`map.getLayoutProperty("entries", "visibility") === "visible" && layersFor.issues !== null && map.getSource("entries")._data.features.length === entriesAll.filter(e => e.lon !== null && e.about !== "part").length`));
// A GPX track along a stretch of the open route (the feature `tracks`), added for the trial: in fixing, the stretch
// offers to be laid on it, lists it, and pointing at it draws the line it would give. Nothing is laid.
if (EDIT && await js(`myFeatures.includes("tracks") && Boolean(EDITOR) && Boolean(openRoute)`)) {
  const along = await js(`(() => { const f = ownedLines.features.filter(f => f.properties.kind === "trail" && f.properties.routes.some(r => r.id === openRoute.id)).sort((a, b) => b.geometry.coordinates.length - a.geometry.coordinates.length)[0];
    if (!f) return null; window.trialStretch = f.geometry.coordinates; const at = f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)]; map.jumpTo({ center: at, zoom: 14 }); return JSON.stringify(at); })()`);
  if (along) {
    editing = true;
    const tid = await js(`(async () => { const c = trialStretch, t0 = Date.UTC(2025, 6, 1, 8); let t = t0, pts = [];
      for (let i = 0; i < c.length; i++) { if (i) t += 1000 * metresOf([c[i - 1], c[i]]) / 1.3; pts.push('<trkpt lat="' + (c[i][1] + 0.000045).toFixed(7) + '" lon="' + c[i][0].toFixed(7) + '"><time>' + new Date(t).toISOString() + '</time></trkpt>'); }
      const body = '<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Trial along</name><trkseg>' + pts.join("") + '</trkseg></trk></gpx><!-- ' + Date.now() + ' -->';
      const r = await fetch(new URL("tracks", API), { method: "POST", headers: { ...THROUGH, "Content-Type": "application/gpx+xml" }, body }); return r.ok ? (await r.json()).id : "refused " + r.status; })()`);
    check("a trial track along a stretch is added", /^[0-9a-f-]{36}$/.test(tid), tid);
    // The tracks are a layer among the editor's own, green, to switch off and on; the choice is the front page's too.
    const gpx = `GROUPS.find(g => g.remember === "stiflyt2.tracks")`;
    // Drawn for the area chosen, or with none chosen (a route opened from the front page) for the open route's area.
    await js(`loadGpx(true)`);
    check("the tracks of the open route's area are drawn in the route editor, the trial one among them",
      await until(`(map.getSource("gpx")._data.features || []).some(f => f.properties.id === ${JSON.stringify(tid)})`, 15), await js(`[areaSelect.value, gpxOf, gpxFor].join(" | ")`));
    check("the route editor has the GPX tracks among its layers, green and switched on",
      await js(`!${gpx}.row.hidden && ${gpx}.box.checked && map.getPaintProperty("gpx-tracks", "line-color") === C.gpx && C.gpx === "#1a9641" && map.getLayoutProperty("gpx-tracks", "visibility") !== "none"`),
      await js(`[${gpx}.row.hidden, ${gpx}.box.checked, C.gpx, map.getLayoutProperty("gpx-tracks", "visibility")].join(" ")`));
    // By a button among the map's own, as on the front page, or by their row among the layers: one choice.
    await clickOn(`document.querySelector("button.track-switch")`);
    check("their button among the map's own switches them off, the row among the layers follows, and the choice is remembered",
      await until(`map.getLayoutProperty("gpx-tracks", "visibility") === "none" && !${gpx}.box.checked && document.querySelector("button.track-switch").getAttribute("aria-pressed") === "false"
        && localStorage.getItem("stiflyt2.tracks") === "off"`, 5));
    await js(`${gpx}.box.click()`);
    check("and their row switches them on again, and the button follows", await until(`map.getLayoutProperty("gpx-tracks", "visibility") === "visible" && localStorage.getItem("stiflyt2.tracks") === "on"
      && document.querySelector("button.track-switch").getAttribute("aria-pressed") === "true"`, 5));
    await clickOn(`document.querySelector("button.heritage-switch")`);
    check("the heritage sites have a button there too, which switches them off", await until(`["heritage-fill", "heritage-line", "heritage-zone"].every(id => map.getLayoutProperty(id, "visibility") === "none")
      && document.querySelector("button.heritage-switch").getAttribute("aria-pressed") === "false" && localStorage.getItem("stiflyt2.heritage") === "off"`, 5));
    await clickOn(`document.querySelector("button.heritage-switch")`);
    check("and on again", await until(`map.getLayoutProperty("heritage-fill", "visibility") === "visible" && document.querySelector("button.heritage-switch").getAttribute("aria-pressed") === "true"
      && localStorage.getItem("stiflyt2.heritage") === "on"`, 5));
    await js(`(() => { setFixing(true); const a = trialStretch[Math.floor(trialStretch.length / 2)]; map.jumpTo({ center: a, zoom: 15 }); })()`);
    await until(`map.loaded() && !map.isMoving()`, 15); await sleep(900);
    await click(await onMap(along));
    check("in fixing, a stretch offers to lay it on a GPX track", await until(`[...document.querySelectorAll(".maplibregl-popup button")].some(b => b.textContent === "Lay it on a GPX track…")`, 10), await text(".maplibregl-popup"));
    await js(`[...document.querySelectorAll(".maplibregl-popup button")].find(b => b.textContent === "Lay it on a GPX track…").click()`);
    check("which lists the track that passes both its ends, and draws the line it would give", await until(`/Trial along/.test((document.querySelector(".maplibregl-popup") || {}).textContent || "")
      && map.querySourceFeatures("gpxpreview").length > 0`, 20), await text(".maplibregl-popup"));
    await js(`(async () => { closePopups(); setFixing(false); await fetch(new URL("tracks/" + ${JSON.stringify(tid)}, API), { method: "DELETE", headers: THROUGH }); })()`);
    editing = false;
  }
}
// The winter in the route editor: Turrutebasen's winter routes are the candidates, and its winter line is shown.
{
  const wasOpen = await js("openRoute ? openRoute.id : null");     // the route open before, opened again after
  await js(`(async () => { closePopups(); await chooseSeason("winter"); })()`);
  check("in the route editor, the winter: its switch says so, and Turrutebasen's winter routes are shown",
    await until(`season === "winter" && document.querySelector("h1 #season button[aria-pressed=true]").dataset.season === "winter"
      && map.getLayoutProperty("winter-trails", "visibility") === "visible" && map.getLayoutProperty("trails-marked", "visibility") === "none"`, 20), await text("#season"));
  check("and your winter routes are blue on a white edge, as the legend says", await until(`map.getPaintProperty("yours-marked", "line-color") === WINTER_COLOUR
    && JSON.stringify(map.getPaintProperty("yours-edge", "line-width")) === JSON.stringify(WINTER_EDGE)
    && GROUPS.find(g => g.name === "Your route, marked").swatch_el.style.borderColor !== ""`, 10), await js(`String(map.getPaintProperty("yours-marked", "line-color"))`));
  check("and the areas are those with winter routes in Turrutebasen", await until(`[...areaSelect.options].some(o => o.value === "bre")`, 15));
  await js(`(() => { areaSelect.value = "bre"; areaSelect.dispatchEvent(new Event("change")); })()`);
  check("an area's winter routes are listed, to be made yours", await until(`[...document.querySelectorAll("#routelist li.hit .code")].some(c => c.textContent === "bre8v")`, 30), await text("#routelist"));
  check("what Kartverket is to be told is the winter's, against the ski trails, and UT.no is not offered the summer's",
    await until(`[...document.querySelectorAll("#arearoutes summary")].some(s => /^For Kartverket/.test(s.textContent))
      && /ski trails \\(skiloype\\)/.test(document.getElementById("arearoutes").textContent)
      && [...document.querySelectorAll("#arearoutes a[download][href*=corrections]")].every(a => a.href.includes("season=winter"))
      && ![...document.querySelectorAll("#arearoutes summary")].some(s => s.textContent === "For UT.no")`, 60), await text("#arearoutes"));
  await js(`(async () => { await chooseSeason("summer"); })()`);
  check("and back to the summer", await until(`season === "summer" && map.getLayoutProperty("trails-marked", "visibility") === "visible"`, 20));
  if (wasOpen) { await js(`openOwnedRoute(${JSON.stringify(wasOpen)})`); await until(`Boolean(openRoute) && openRoute.id === ${JSON.stringify(wasOpen)}`, 20); }
}
// Choosing an area shows it on the map.
// Both an area with routes of yours and one with none yet, where only the spots its routes end at say where it is.
const yoursIn = a => `ownedLines.features.some(f => f.properties.codes.split(", ").some(c => c.toLowerCase().startsWith(${JSON.stringify(a)})))`;
const areas = JSON.parse(await js(`JSON.stringify([...areaSelect.options].map(x => x.value).filter(Boolean))`)), kinds = [];
for (const a of areas) kinds.push([a, await js(yoursIn(a.toLowerCase()))]);
for (const [what, pick] of [["with routes of yours", kinds.find(k => k[1])], ["with none of yours yet", kinds.find(k => !k[1])]]) {
  if (!pick) { console.log(`    (no area ${what}: choosing one is not tried)`); continue; }
  await js(`(() => { map.jumpTo({ center: [18.9, 69.6], zoom: 9 }); areaSelect.value = ${JSON.stringify(pick[0])}; areaSelect.dispatchEvent(new Event("change")); })()`);
  check(`choosing an area ${what} moves the map to it (${pick[0]})`, await until(`map.getCenter().lat < 66 && !map.isMoving()`, 40), await js("JSON.stringify(map.getCenter().toArray().map(v => Number(v.toFixed(2))))"));
}

// The list of an area follows the choice of whose routes: with a maintainer chosen, only theirs, the rest a click away.
// An area the one chosen looks after nothing in is let go of, and is not among the areas to choose then.
const whoIs = await js(`(async () => { const all = [...whoSelect.options].map(o => o.value).filter(Boolean), area = areaSelect.value; if (!all.length || !area) return null;
  await chooseWho(""); await loadArea(true); const every = document.querySelectorAll("#routelist li.hit").length;
  let gone = null, found = null;
  for (const w of all) {
    await chooseWho(w);
    if (!areaSelect.value) {        // nothing of theirs here
      gone = gone || { w, listed: [...areaSelect.options].some(o => o.value === area), rows: document.querySelectorAll("#routelist li.hit").length };
      await chooseWho(""); areaSelect.value = area; await loadArea(false); continue; }
    await loadArea(true); const n = document.querySelectorAll("#routelist li.hit").length;
    if (n && n < every) { found = { w, n }; break; } }
  if (!found) { await chooseWho(""); areaSelect.value = area; await loadArea(false); await chooseWho(all.find(w => !gone || w !== gone.w) || all[0]); if (areaSelect.value) await loadArea(true); }
  return JSON.stringify({ w: found ? found.w : all[0], n: found ? found.n : document.querySelectorAll("#routelist li.hit").length, every, gone, area }); })()`);
if (whoIs) {
  const { gone, area: wasArea } = JSON.parse(whoIs);
  if (gone) check("an area the chosen maintainer looks after nothing in is let go of, and is not offered", !gone.listed && gone.rows === 0, JSON.stringify(gone));
  else console.log("    (every maintainer that can be chosen has routes in the open area: letting go of an area is not tried)");
  if (await js("!areaSelect.value")) { await js(`(async () => { await chooseWho(""); areaSelect.value = ${JSON.stringify(wasArea)}; await loadArea(false); })()`); }
  const { w, n, every } = JSON.parse(whoIs), more = `[...document.querySelectorAll("#arearoutes button.link")].find(b => /List them too|Leave them out/.test(b.textContent))`;
  if (n < every) {
    check(`with a maintainer chosen, the list of the area has only their routes (${n} of ${every})`, await js(`/not maintained by .*not listed/.test(document.getElementById("arearoutes").textContent) && Boolean(${more})`), w);
    const held = await js("openRoute && openRoute.id");        // the list is put aside while a route is open: it is closed for the click
    await js("clearRoute()"); await sleep(300);
    await clickOn(more);
    check("and the others are listed too when asked for", await until(`document.querySelectorAll("#routelist li.hit").length === ${every} && (${more} || {}).textContent === "Leave them out"`, 30), await js(`document.querySelectorAll("#routelist li.hit").length + " listed, of " + ${every} + "; the button says: " + ((${more} || {}).textContent || "nothing") + "; others too: " + othersToo`));
    if (held) { await js(`openOwnedRoute(${JSON.stringify(held)})`); await until(`Boolean(openRoute) && openRoute.id === ${JSON.stringify(held)}`, 20); }
  } else console.log(`    (every route of the area is maintained by each who can be chosen: the narrowing of the list is not tried)`);
  // On with the area open, whoever is chosen: with everybody's routes where the one chosen has none here.
  await js(`(async () => { if (!areaSelect.value) { await chooseWho(""); areaSelect.value = ${JSON.stringify(wasArea)}; await loadArea(false); } })()`);
}

// Where several routes run on one line, a click asks which, by code and name.
const shared = await js(`(() => { const f = ownedLines.features.find(f => f.properties.routes.length >= 2 && f.geometry.coordinates.length > 3);
  return f ? JSON.stringify({ at: f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)], routes: f.properties.routes.map(r => ({ id: r.id, code: r.code })) }) : null; })()`);
if (shared) {
  const { at, routes: sharing } = JSON.parse(shared), wasOpen = await js("openRoute.id");
  await js(`(() => { clearRoute(); map.jumpTo({ center: ${JSON.stringify(at)}, zoom: 14 }); })()`); await until(`map.loaded() && !map.isMoving()`, 15); await sleep(900);
  await click(await onMap(JSON.stringify(at)));
  const names = JSON.parse(await js(`namesOf(${JSON.stringify(sharing.map(r => r.id))}).then(JSON.stringify)`));
  const wanted = sharing.map((r, i) => r.code + (names[i] ? " " + names[i] : "")).sort();
  check("several routes on one line: the chooser gives each by code and name", await until(`JSON.stringify([...document.querySelectorAll(".maplibregl-popup button[data-route]")].map(b => b.textContent).sort()) === ${JSON.stringify(JSON.stringify(wanted))}`, 15), `${await text(".maplibregl-popup")} (wanted ${wanted.join(" | ")})`);
  await js(`(() => { closePopups(); return openOwnedRoute(${JSON.stringify(wasOpen)}); })()`); await until(`Boolean(openRoute) && openRoute.id === ${JSON.stringify(wasOpen)}`, 20);
} else console.log("    (no line that two routes share: the chooser is not tried)");

check("a place says what lies round it", await js(`(async () => { const all = await get("places.geojson"), one = all.features.find(f => f.properties.type === "place"); if (!one) return true;
  const found = await get("places/" + one.properties.id + "/around"); return Array.isArray(found.ends) && Array.isArray(found.places); })()`));

// Changing things, where that was asked for: a name changed three times, taken back and brought back.
if (EDIT) {
  editing = true;
  const id = await js("openRoute.id"), was = await js("openRoute.name"), named = n => `Boolean(openRoute) && openRoute.name === ${JSON.stringify(n)}`;
  const trial = ["one", "two", "three"].map(n => `Trial ${n} ${Date.now() % 100000}`);     // never a name it has already
  for (const name of trial)
    await js(`(async () => { await send("PATCH", "owned/routes/${id}", { version: openRoute.version, name: ${JSON.stringify(name)} }); renderOwnedRoute(await get("owned/routes/${id}")); await refreshUndo(); return true; })()`);
  check("Undo offers the latest change, and there is nothing to bring back yet", await until(`/renamed/.test(document.getElementById("undo").textContent) && document.getElementById("redo").hidden && !document.getElementById("morelatest").hidden`), await text("#undobar"));
  await clickOn(`document.getElementById("undo")`);
  check("Undo takes it back, and Redo offers to bring it back", await until(`${named(trial[1])} && /Redo.*renamed/.test(document.getElementById("redo").textContent)`), await text("#undobar"));
  await clickOn(`document.getElementById("redo")`);
  check("Redo brings it back, and has nothing more", await until(`${named(trial[2])} && document.getElementById("redo").hidden`), await text("#undobar"));
  await clickOn(`document.getElementById("morelatest")`);
  check("the latest changes are listed, newest first", await until(`document.querySelectorAll("#latest li").length >= 3 && /Back to before this \\(3\\)/.test(document.querySelectorAll("#latest li")[2].textContent)`), (await text("#latest ol")).slice(0, 400));
  await clickOn(`document.querySelectorAll("#latest li button")[2]`);
  check("going back to before the first of them takes all three back in one go", await until(`Boolean(openRoute) && openRoute.name === ${JSON.stringify(was)} && document.getElementById("latest").hidden && !document.getElementById("redo").hidden`), await js("openRoute && openRoute.name"));
  const key = type => send("Input.dispatchKeyEvent", { type, modifiers: 10, key: "Z", code: "KeyZ", windowsVirtualKeyCode: 90 });
  await js(`document.activeElement && document.activeElement.blur()`);
  for (const name of trial) { await key("keyDown"); await key("keyUp"); await until(`${named(name)} && !document.getElementById("redo").disabled`, 10); }
  check("Ctrl, Shift and Z bring them back one at a time, in the order they were made", await js(named(trial[2])), await js("openRoute && openRoute.name"));
  await clickOn(`document.getElementById("morelatest")`);
  await until(`document.querySelectorAll("#latest li button").length >= 3`);
  await clickOn(`document.querySelectorAll("#latest li button")[2]`);
  check("and the route is left as it was found", await until(`Boolean(openRoute) && openRoute.name === ${JSON.stringify(was)}`), await js("openRoute && openRoute.name"));
  // Every line of the season (no edges asked for), and the marks: whatever season the address names.
  // (The editor reads an area's lines at a time: the lines of an area in full, or its marks.)
  const allLines = u => /\/owned\/routes\.geojson(\?season=\w+)?(&area=\w+)?$/.test(u), theMarks = u => /\/owned\/routes\.marks(\?season=\w+)?(&area=\w+)?$/.test(u);
  const fullReads = asked.filter(allLines).length, markReads = asked.filter(theMarks).length;
  // An end dragged with the mouse to the junction before it: what that would give is shown while it is held,
  // it is done when let go, and Undo takes it back.
  const several = await js(`(() => { const n = {}; for (const f of ownedLines.features) for (const r of f.properties.routes) n[r.id] = (n[r.id] || 0) + 1;
    return Object.keys(n).filter(id => n[id] >= 3 && n[id] <= 12).sort()[0] || null; })()`);       // a route of a few stretches, one line
  if (several) { await js(`openOwnedRoute(${JSON.stringify(several)})`); await until(`Boolean(openRoute) && openRoute.id === ${JSON.stringify(several)}`, 20); }
  const far = await js(`(() => { if (openRoute.shape !== "line") return null; const ends = new Set(openRoute.ends.map(e => e.id)), end = openRoute.ends[0];
    const inner = openRoute.nodes.filter(n => !ends.has(n.id)).sort((a, b) => Math.hypot(a.lon - end.lon, a.lat - end.lat) - Math.hypot(b.lon - end.lon, b.lat - end.lat))[0];
    if (!inner) return null;
    map.fitBounds([[Math.min(end.lon, inner.lon), Math.min(end.lat, inner.lat)], [Math.max(end.lon, inner.lon), Math.max(end.lat, inner.lat)]], { padding: 260, animate: false, maxZoom: 16 });
    return JSON.stringify({ end: [end.lon, end.lat], inner: [inner.lon, inner.lat], legs: openRoute.length.legs }); })()`);
  if (far) {
    const { end, inner, legs } = JSON.parse(far);
    await until(`map.loaded() && map.queryRenderedFeatures({ layers: ["selected-nodes"] }).some(f => f.properties.end)`, 20); await sleep(600);
    const from = await onMap(JSON.stringify(end)), to = await onMap(JSON.stringify(inner));
    await mouse("mouseMoved", from.x, from.y); await sleep(150);
    await mouse("mousePressed", from.x, from.y, 1);
    for (let i = 1; i <= 12; i++) { await mouse("mouseMoved", from.x + (to.x - from.x) * i / 12, from.y + (to.y - from.y) * i / 12, 1); await sleep(30); }
    check("held still, an end says what letting go there would give, before anything is changed", await until(`/^Let go: .* ends .*cut back by \\d+ stretch/.test(document.getElementById("hint").textContent) && openRoute.length.legs === ${legs}`, 15), await text("#hint"));
    check("and what it says is not hidden behind Undo", await js(`document.getElementById("hint").getBoundingClientRect().top >= document.getElementById("undobar").getBoundingClientRect().bottom && !document.getElementById("hint").hidden`));
    await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }); await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
    check("Escape lets go of what is held: nothing is changed, and the route stays open", await until(`drag === null && document.getElementById("hint").hidden && Boolean(openRoute) && openRoute.length.legs === ${legs}`, 5));
    await mouse("mouseReleased", to.x, to.y); await sleep(300);
    await mouse("mouseMoved", from.x, from.y); await sleep(150);
    await mouse("mousePressed", from.x, from.y, 1);
    for (let i = 1; i <= 12; i++) { await mouse("mouseMoved", from.x + (to.x - from.x) * i / 12, from.y + (to.y - from.y) * i / 12, 1); await sleep(30); }
    await sleep(700);
    await mouse("mouseReleased", to.x, to.y);
    check("let go, the route is cut back to there", await until(`Boolean(openRoute) && openRoute.length.legs < ${legs}`, 20), await js("openRoute && openRoute.length.legs"));
    // (Stretches that only went out of use are dropped by their marks alone: then nothing more is read.)
    check("after the change the marks were read, and not every line anew", asked.filter(theMarks).length > markReads && asked.filter(allLines).length === fullReads, `${asked.filter(allLines).length} readings of all lines, ${fullReads} before`);
    await until(`/end of .* moved/.test(document.getElementById("undo").textContent)`, 10);
    await clickOn(`document.getElementById("undo")`);
    check("and Undo puts the end back", await until(`Boolean(openRoute) && openRoute.length.legs === ${legs}`, 20), await text("#undobar"));
    // The line itself: held still, a pulled line says what it would become. Escape lets go.
    await js("setFixing(true)"); await sleep(500);
    const pull = await js(`(() => { const f = ownedLines.features.filter(f => f.properties.routes.some(r => r.id === openRoute.id) && !FREE.includes(f.properties.kind)).sort((a, b) => b.geometry.coordinates.length - a.geometry.coordinates.length)[0];
      if (!f) return null; const at = f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)]; map.jumpTo({ center: at, zoom: 15 }); return JSON.stringify(at); })()`);
    if (pull) {
      await until(`map.loaded() && !map.isMoving()`, 15); await sleep(900);
      const g = await onMap(pull);
      await mouse("mouseMoved", g.x, g.y); await sleep(150); await mouse("mousePressed", g.x, g.y, 1);
      for (let i = 1; i <= 8; i++) { await mouse("mouseMoved", g.x + 5 * i, g.y - 4 * i, 1); await sleep(30); }
      check("while the line itself is fixed, a pulled line says what it would become", await until(`/^(Let go: the line (follows|runs straight)|Not here: )/.test(document.getElementById("hint").textContent)`, 15), await text("#hint"));
      await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }); await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
      await mouse("mouseReleased", g.x + 40, g.y - 32); await sleep(300);
    }
    // A junction dragged along one of its own stretches: it says that the stretch would be cut back to there, and
    // not that the junction is left with a loop. Escape lets go, and nothing is changed.
    const slide = await js(`(() => { for (const n of openRoute.nodes) for (const f of ownedLines.features) {
        if (!f.properties.routes.some(r => r.id === openRoute.id) || FREE.includes(f.properties.kind)) continue;
        let c = f.geometry.coordinates; const here = p => metresOf([p, [n.lon, n.lat]]) < 1;
        if (here(c[c.length - 1])) c = [...c].reverse(); else if (!here(c[0])) continue;
        if (metresOf(c) < 200) continue;
        let i = 1; while (i < c.length - 1 && metresOf(c.slice(0, i + 1)) < 60) i++;
        map.jumpTo({ center: [n.lon, n.lat], zoom: 15 }); return JSON.stringify({ from: [n.lon, n.lat], to: c[i] }); }
      return null; })()`);
    if (slide && !slide.startsWith("EXCEPTION")) {
      await until(`map.loaded() && !map.isMoving()`, 15); await sleep(900);
      const ends = JSON.parse(slide), a = await onMap(JSON.stringify(ends.from)), b = await onMap(JSON.stringify(ends.to));
      await mouse("mouseMoved", a.x, a.y); await sleep(150); await mouse("mousePressed", a.x, a.y, 1);
      for (let i = 1; i <= 8; i++) { await mouse("mouseMoved", a.x + (b.x - a.x) * i / 8, a.y + (b.y - a.y) * i / 8, 1); await sleep(30); }
      check("a junction dragged along one of its own stretches says that the stretch is cut back to there",
        await until(`/^Let go: the junction moves \\d+ m along this stretch, which is cut back to here\\./.test(document.getElementById("hint").textContent)`, 15), await text("#hint"));
      await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }); await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
      await mouse("mouseReleased", b.x, b.y); await sleep(300);
    } else console.log(`    (no junction with a stretch of 200 m on the open route: dragging one along its stretch is not tried) ${slide || ""}`);
    await js("setFixing(false)");
  } else console.log("    (no route of a few stretches in one line was found: dragging an end is not tried)");
  // Two places that are one: a place made where the route ends and one at the junction before it, by the
  // same name. From the panel of the first, the other is taken in; Undo takes that back, and then the two.
  // Two junctions beside a hut that is a place already are that hut: the second is refused, saying so, and the
  // first taken away again, and the next two nearest each other are tried.
  const twice = await js(`(async () => { const taken = new Set(openRoute.ends.filter(e => e.place).map(e => e.id)), free = openRoute.nodes.filter(n => !taken.has(n.id));
    const apart = (p, q) => metresOf([[p.lon, p.lat], [q.lon, q.lat]]);       // the two junctions of the route that lie nearest each other first
    const pairs = free.flatMap((p, i) => free.slice(i + 1).map(q => [p, q])).filter(x => apart(...x) <= 2800).sort((x, y) => apart(...x) - apart(...y));
    let refused = null;
    for (const [end, inner] of pairs.slice(0, 8)) {
      const name = "Trial hut " + Date.now() % 100000, a = await send("POST", "places/at-junction", { node_id: end.id, name });
      try {
        const b = await send("POST", "places/at-junction", { node_id: inner.id, name });
        await refreshOwned(); await refreshUndo(); await openPlace(a.id); return JSON.stringify({ a: a.id, b: b.id, refused });
      } catch (err) { refused = err.message; await send("DELETE", "places/" + a.id); }
    }
    return refused && "REFUSED " + refused; })()`);
  hutRefused = /is a place already: make this junction one of its arrival points|er allerede et sted: gjør heller dette krysset/.test(twice || "");
  if (twice && /^REFUSED|"refused":"/.test(twice)) check("a junction beside a hut that is a place already is not made a second place, and the refusal says what to do instead", hutRefused, twice);
  if (twice && !twice.startsWith("EXCEPTION") && !twice.startsWith("REFUSED")) {
    const { a, b } = JSON.parse(twice), take = `[...document.querySelectorAll("#place button")].find(x => x.textContent === "They are one place: take it in")`;
    check("the panel of a place lists another of the same name near it", await until(`/Round this place/.test(document.getElementById("place").textContent) && Boolean(${take})`, 20), (await text("#place")).slice(250, 700));
    await clickOn(take);
    check("taken in, the two are one place with both arrival points", await until(`/Access points \\(2\\)/.test(document.getElementById("place").textContent) && !${take}`, 20), (await text("#place")).slice(0, 160));
    check("and the other is no longer a place", await js(`get("places/${b}").then(() => false, () => true)`));
    check("Undo offers to take that back", await until(`/Undo\\s*two places made one$/.test(document.getElementById("undo").textContent)`, 10), await text("#undo"));
    for (let i = 0; i < 3 && await js(`/made a place|two places made one/.test(document.getElementById("undo").textContent)`); i++) { await clickOn(`document.getElementById("undo")`); await until(`!document.getElementById("undo").disabled`, 10); await sleep(500); }
    check("and with the two places taken back as well, nothing of the trial is left", await js(`Promise.all([get("places/${a}").then(() => false, () => true), get("places/${b}").then(() => false, () => true)]).then(gone => gone.every(Boolean))`));
  } else console.log(`    (no two junctions without a place within 3 km of each other on the open route: making two places one is not tried) ${twice || ""}`);
  // Save or discard: what has been changed since the last save is counted, kept or taken back as a whole.
  const stays = `Stays ${Date.now() % 100000}`, goes = `Goes ${Date.now() % 100000}`, here = await js("openRoute.id"), found = await js("openRoute.name");
  const rename = name => js(`(async () => { await send("PATCH", "owned/routes/${here}", { version: openRoute.version, name: ${JSON.stringify(name)} }); await reloadOpen(); return true; })()`);
  const press = label => clickOn(`[...document.querySelectorAll("#unsaved button")].find(b => b.textContent === ${JSON.stringify(label)})`);
  await js(`saveAll()`); await until(`document.getElementById("unsaved").hidden`, 10);
  const code = await js("openRoute.code");
  await rename(stays);
  check("a change is seen to take: it is counted as not saved, and to which route", await until(`document.getElementById("unsaved").textContent.startsWith("1 change not saved, to " + ${JSON.stringify(code)}) && !document.getElementById("unsaved").hidden`, 15), await text("#unsaved"));
  await press("Save");
  check("Save says it stays, and the count starts again", await until(`/^Saved: 1 change/.test(document.getElementById("unsaved").textContent)`, 10) && await until(`document.getElementById("unsaved").hidden`, 10), await text("#unsaved"));
  await rename(goes); await rename(`${goes} again`);
  check("two more changes are counted", await until(`/^2 changes not saved/.test(document.getElementById("unsaved").textContent)`, 15), await text("#unsaved"));
  await press("Discard");
  check("Discard takes both back in one go, and what was saved stays", await until(`Boolean(openRoute) && openRoute.name === ${JSON.stringify(stays)} && document.getElementById("unsaved").hidden`, 20), await js("openRoute && openRoute.name"));
  await clickOn(`document.getElementById("undo")`);
  check("and the trial is taken back", await until(`Boolean(openRoute) && openRoute.name === ${JSON.stringify(found)}`, 15), await js("openRoute && openRoute.name"));
  // From one route to another on the map: a click on the line of another route opens it, and asks first what
  // is to become of changes that are not saved. Two routes that share no stretch are found, and one opened.
  const pair = await js(`(() => { const lone = ownedLines.features.filter(f => JSON.parse(JSON.stringify(f.properties.routes)).length === 1 && f.geometry.coordinates.length > 3);
    const a = lone.find(f => f.properties.routes[0].id === openRoute.id) || lone[0], b = a && lone.find(f => f.properties.routes[0].id !== a.properties.routes[0].id);
    const mid = f => f.geometry.coordinates[Math.floor(f.geometry.coordinates.length / 2)];
    return a && b ? JSON.stringify({ a: a.properties.routes[0], b: b.properties.routes[0], at: mid(b), back: mid(a) }) : null; })()`);
  if (pair) {
    const { a, b, at, back } = JSON.parse(pair), isOpen = r => `Boolean(openRoute) && openRoute.id === ${JSON.stringify(r.id)}`;
    const show = async where => { await js(`map.jumpTo({ center: ${JSON.stringify(where)}, zoom: 14 })`); await until(`map.loaded() && !map.isMoving()`, 15); await sleep(900); return onMap(JSON.stringify(where)); };
    await js(`openOwnedRoute(${JSON.stringify(a.id)})`); await until(isOpen(a), 20);
    await js(`saveAll()`); await until(`unsaved.changes.length === 0`, 10);
    await click(await show(at));
    check("a click on the line of another route opens that route", await until(isOpen(b), 20), await js("openRoute && openRoute.code"));
    const was = await js("openRoute.name"), trial = `Leaving ${Date.now() % 100000}`;
    await js(`(async () => { await send("PATCH", "owned/routes/${b.id}", { version: openRoute.version, name: ${JSON.stringify(trial)} }); await reloadOpen(); return true; })()`);
    await until(`unsaved.changes.length === 1`, 15);
    await click(await show(back));
    const asks = `[...document.querySelectorAll("#leave button")]`;
    check("with a change not saved, it asks first what is to become of it", await until(`document.getElementById("leave").open && /1 change not saved, to /.test(document.getElementById("leave").textContent) && ${asks}.length === 4`, 15), await text("#leave"));
    check("and the route is still the one that was open", await js(isOpen(b)));
    await clickOn(`${asks}.find(x => x.textContent === "Same job: keep going")`);
    check("Same job, keep going: the other route is open, and the change is still not saved", await until(`${isOpen(a)} && unsaved.changes.length === 1 && !document.getElementById("leave").open`, 20), await text("#unsaved"));
    // A change to the second route is part of the same item of work: one count, both routes named.
    const wasA = await js("openRoute.name");
    await js(`(async () => { await send("PATCH", "owned/routes/${a.id}", { version: openRoute.version, name: ${JSON.stringify(trial)} }); await reloadOpen(); return true; })()`);
    check("what is changed on the next route belongs to the same item of work", await until(`unsaved.changes.length === 2 && unsaved.routes.length === 2 && /^2 changes not saved, to .+ and .+/.test(document.getElementById("unsaved").textContent)`, 15), await text("#unsaved"));
    check("and it is kept on the server, not in the browser", await js(`get("work").then(w => w.changes.length === 2 && w.routes.length === 2)`),
      await js(`get("work").then(w => JSON.stringify({ changes: w.changes.map(c => c.what), routes: w.routes.map(r => r.code), in_the_way: w.in_the_way }))`));
    await clickOn(`[...document.querySelectorAll("#selected .backbar button")].find(x => x.textContent.includes("All routes"))`);
    check("back to the list asks the same", await until(`document.getElementById("leave").open`, 10), await text("#leave"));
    await clickOn(`${asks}.find(x => x.textContent.startsWith("Stay on "))`);
    check("Stay: the route is open as it was, with the changes", await until(`!document.getElementById("leave").open`, 5) && await js(`${isOpen(a)} && unsaved.changes.length === 2`));
    await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }); await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }); await sleep(300);
    check("Escape does not close the route", await js(isOpen(a)));
    await clickOn(`[...document.querySelectorAll("#unsaved button")].find(x => x.textContent === "Discard")`);
    check("Discard takes back the whole item: both routes are as they were", await until(`unsaved.changes.length === 0`, 20) && await js(`Promise.all([get("owned/routes/${a.id}"), get("owned/routes/${b.id}")]).then(([x, y]) => x.name === ${JSON.stringify(wasA)} && y.name === ${JSON.stringify(was)})`));
    check("the panel has carrying on along another line as a tool of its own", await js(`[...document.querySelectorAll("#selected button")].some(x => x.textContent === "Carry it on along another line…")`));
  } else console.log("    (no two routes with a stretch of their own each: going from one to the other is not tried)");
  // The signs: what is decided at a sign site is an item of work too. A sign is put on the order with real
  // clicks; leaving the site asks; Discard takes it back; and saved, leaving asks nothing.
  const among = await js(`localStorage.getItem("stiflyt2.area")`);
  await open(`?area=${among}&view=signs`);
  await until(`typeof view !== "undefined" && view === "signs" && Boolean(found) && me.operates && document.querySelectorAll("#panel li.hit").length > 0`, 40);
  await clickOn(`document.querySelector("#panel li.hit")`);
  const plate = `document.querySelector("#panel .plate:not([disabled])")`, onOrder = () => js(`found.sites.flatMap(s => s.posts.flatMap(q => q.signs)).filter(g => g.to_order).length`);
  if (await until(`Boolean(open) && Boolean(${plate}) && pendingRead`, 20)) {
    const before = await onOrder(), add = async () => { await clickOn(plate); await until(`chosen.size === 1`, 5); await clickOn(`[...document.querySelectorAll("#chosen button")].find(x => x.textContent.startsWith("Add to the order"))`); };
    await add();
    check("a decision about a sign is counted as not saved", await until(`/^1 change not saved/.test((document.querySelector("#undo .unsaved") || {}).textContent || "")`, 20) && await onOrder() === before + 1, await text("#undo"));
    await clickOn(`document.querySelector("#panel .backbar button")`);
    check("leaving the sign site asks first what is to become of it", await until(`document.getElementById("leave").open && document.querySelectorAll("#leave button").length === 4`, 10), await text("#leave"));
    await clickOn(`[...document.querySelectorAll("#leave button")].find(x => x.textContent.startsWith("Stay at "))`);
    check("Stay: the site is open as it was", await js(`Boolean(open) && !document.getElementById("leave").open && pending.changes.length === 1`));
    await clickOn(`[...document.querySelectorAll("#undo .unsaved button")].find(x => x.textContent === "Discard")`);
    check("Discard takes it back: the sign is off the order, and nothing waits", await until(`pending.changes.length === 0 && !document.querySelector("#undo .unsaved")`, 20) && await onOrder() === before && await js(`get("signs/work").then(w => w.changes.length === 0)`), await text("#undo"));
    await add();
    await until(`pending.changes.length === 1`, 20);
    await clickOn(`[...document.querySelectorAll("#undo .unsaved button")].find(x => x.textContent === "Save")`);
    check("Save says it stays", await until(`pending.changes.length === 0 && !document.querySelector("#undo .unsaved")`, 20) && await onOrder() === before + 1 && await js(`get("signs/work").then(w => w.changes.length === 0)`));
    await clickOn(`document.querySelector("#panel .backbar button")`);
    check("and saved, the site is left without a question", await until(`!open && !document.getElementById("leave").open`, 10));
    await clickOn(`document.querySelector("#undo button.link")`);
    check("Undo still takes a saved decision back: the trial leaves the order as it was", await until(`Boolean(found)`, 5) && await (async () => { for (let i = 0; i < 40; i++) { if (await onOrder() === before) return true; await sleep(250); } return false; })());
    // A post nobody has verified: its arrows have a question mark, till a person says that they are right.
    const doubtful = await js(`(found.sites.find(s => s.posts.some(q => !q.taken_out && !q.verified && q.signs.some(g => g.unsure))) || {}).key || null`);
    if (doubtful) {
      await js(`openSite(${JSON.stringify(doubtful)})`);
      check("an arrow from a post nobody has verified is in doubt, in the panel and on the map", await until(`document.querySelectorAll("#panel .plate .doubt").length > 0 && Boolean(document.querySelector(".stake.unverified"))`, 20), await text("#panel .post"));
      await clickOn(`[...document.querySelectorAll("#panel .post button")].find(x => x.textContent === "Verified: the arrows are right")`);
      check("said to be verified, it no longer is, and the site says by whom", await until(`Boolean(document.querySelector(".stake.verified")) && /verified by/.test(document.querySelector("#panel .post h3").textContent)`, 20), await text("#panel .post"));
      await until(`pending.changes.length === 1 && [...document.querySelectorAll("#undo .unsaved button")].some(x => x.textContent === "Discard" && !x.disabled)`, 10);
      await clickOn(`[...document.querySelectorAll("#undo .unsaved button")].find(x => x.textContent === "Discard")`);
      check("and taken back, it is in doubt again", await until(`pending.changes.length === 0 && Boolean(document.querySelector(".stake.unverified"))`, 20), await text("#undo"));
    }
  } else console.log("    (no sign that can be chosen at the first sign site: the item of work among the signs is not tried)");
  editing = false;
} else console.log("    (not asked to change anything: undo, redo, dragging, places, saving, changing route and signs are not tried)");

// The pages in Norwegian: chosen in the band, the front page comes anew in it, and nothing it says there is missing
// from the table of translations; the route editor follows. Then English again, as the browser's own language has it.
await open("?area=" + (await js(`typeof area !== "undefined" && area ? area : ""`) || "bre"));
if (await until(`typeof over !== "undefined" && Boolean(over) && Boolean(document.querySelector(".lang-switch"))`, 30)) {
  check("a browser set to English gets the pages in English", await js(`document.documentElement.lang === "en" && TEXTS === null && document.getElementById("tab-routes").textContent === "Routes"`));
  await js(`document.querySelector("header button.person").click()`);
  await clickOn(`document.querySelector('.lang-switch button[lang="nb"]')`);
  check("Norwegian is chosen in the person menu, and the page comes anew in it", await until(`typeof TEXTS !== "undefined" && Boolean(TEXTS) && typeof over !== "undefined" && Boolean(over)
    && document.documentElement.lang === "nb" && document.getElementById("tab-routes").textContent === "Ruter"`, 30),
    await js(`[...document.querySelectorAll("header nav a:not([hidden])")].map(a => a.textContent).join(" ")`));
  for (const id of ["tab-issues", "tab-reports", "tab-photos", "tab-tracks", "lens-routes"]) {
    if (await js(`!document.getElementById("${id}").hidden`)) { await toPart(id); await until(`view === ${JSON.stringify(LENSES[id])}`, 15); await sleep(700); }
  }
  await clickOn(`document.getElementById("tab-signs")`);
  await until(`view === "signs" && Boolean(found)`, 20);
  await sleep(700);
  check("nothing the pages say in Norwegian is missing from the table", await js(`untranslated.size === 0`), await js(`[...untranslated].slice(0, 6).join(" | ")`));
  check("a number and a day are written the Norwegian way", await js(`(1234.5).toLocaleString(NUMBERS).replace(/\\s/g, " ") === "1 234,5" && DATES === "nb-NO"`));
  // The route editor follows the same choice: its own texts, those of an area's list and of the route it opens.
  const back = await js("location.search");
  await open(`ruter?yours=${yours}`);
  check("the route editor comes in Norwegian too, with one of your routes open", await until(`typeof TEXTS !== "undefined" && Boolean(TEXTS) && document.documentElement.lang === "nb"
    && document.querySelector("header .where").textContent === "Ruteeditor" && [...document.querySelectorAll("#selected dt")].some(d => d.textContent === "Til fots")`, 30), (await text("#selected")).slice(0, 80));
  check("the choice of language is in the editor's person menu too", await js(`(() => { const s = document.querySelector("header .person-menu .lang-switch");
    return Boolean(s) && s.querySelector('button[lang="nb"]').getAttribute("aria-pressed") === "true"; })()`));
  await js(`(() => { const a = [...areaSelect.options].map(o => o.value).find(Boolean); if (a) { areaSelect.value = a; areaSelect.dispatchEvent(new Event("change")); } })()`);
  await until(`document.querySelectorAll("#routelist li.hit").length > 0`, 40);
  await js(`for (const d of document.querySelectorAll("#legend, #foot, #selected details, #arearoutes details")) d.open = true`);
  await sleep(2500);
  check("and nothing the editor says in Norwegian is missing from the table", await js(`untranslated.size === 0`), await js(`[...untranslated].slice(0, 6).join(" | ")`));
  await open(back || "?");
  await until(`typeof over !== "undefined" && Boolean(over) && Boolean(document.querySelector(".lang-switch"))`, 30);
  await js(`document.querySelector("header button.person").click()`);
  await clickOn(`document.querySelector('.lang-switch button[lang="en"]')`);
  check("and English is chosen again", await until(`typeof TEXTS !== "undefined" && TEXTS === null && document.documentElement.lang === "en" && document.getElementById("tab-routes").textContent === "Routes"`, 30));
}

// Every route number of the country: chosen among, and the same as an Excel list.
if (!TOKEN) {
  await open("rutenumre");
  check("the route numbers are listed, those in use first asked for", await until(`document.querySelectorAll("#numbers tbody tr").length > 0 && /numbers?/.test(document.getElementById("said").textContent) && location.search === "?state=in+use"`, 30), (await text("#numbers")).slice(0, 200));
  const every = await js(`document.querySelectorAll("#numbers tbody tr").length`);
  await js(`(() => { const o = document.getElementById("order"); o.value = "look"; o.dispatchEvent(new Event("change")); })()`);
  check("those whose line has yet to be confirmed come first, and say why", await until(`Boolean(document.querySelector("#numbers tbody tr:first-child .look"))`, 15), await text("#numbers tbody tr"));
  // A number clicked opens the route on the front page, and the map goes to it (not to where it stands of itself).
  await js(`document.querySelector("#numbers tbody a").click()`);
  check("a number leads to its route, and the map to where it is", await until(`typeof route !== "undefined" && Boolean(route) && Boolean(over) && Boolean(routeCalled(route)) && !map.isMoving() && map.getZoom() > 9.5`, 30)
    && await js(`get("owned/bounds", { season, route: routeCalled(route).id }).then(({ bbox }) => { const c = map.getCenter(); return Math.abs(c.lng - (bbox[0] + bbox[2]) / 2) < 0.02 && Math.abs(c.lat - (bbox[1] + bbox[3]) / 2) < 0.02; })`), await js("location.href"));
  // Who maintains it is a link to the association's page; and in the area's overview one writes down who to ask there.
  check("who maintains a route is said, and leads to the association's page", await until(`[...document.querySelectorAll(".who-link a")].some(a => a.href.startsWith("https://www.dnt.no/dnt-der-du-er/"))`, 20), await text("#panel"));
  await js(`visit({ route: null })`);
  if (await until(`Boolean(document.getElementById("contacts"))`, 20)) {
    editing = true;
    await js(`document.querySelector("#contacts summary").click()`);
    await until(`Boolean(document.querySelector("#contacts button.add"))`, 10);
    await js(`document.querySelector("#contacts button.add").click()`);
    await until(`Boolean(document.querySelector("#contacts form"))`, 10);
    await js(`(() => { const f = document.querySelector("#contacts form"); for (const [k, v] of [["name", "Kari Prøve"], ["phone", "900 00 000"]]) { f.elements[k].value = v; f.elements[k].dispatchEvent(new Event("input")); } f.requestSubmit(); })()`);
    // The panel drawn anew while it is being saved: the one on the page is what says so.
    await js(`renderArea()`);
    check("who to ask in an association is written down", await until(`/Kari Prøve/.test((document.querySelector("#contacts .contact") || {}).textContent || "")`, 15), await text("#contacts"));
    await js(`window.confirm = () => true; [...document.querySelectorAll("#contacts .contact button")].pop().click()`);
    check("and the one written down is taken out again", await until(`!document.querySelector("#contacts .contact")`, 15), await text("#contacts"));
    editing = false;
  } else check("the area's overview says who to ask", false, await text("#panel"));
  await open("rutenumre");
  await until(`document.querySelectorAll("#numbers tbody tr").length > 0`, 20);
  await js(`(() => { const s = [...document.querySelectorAll("#numbers .ask select")][2]; s.value = ""; s.dispatchEvent(new Event("change")); })()`);
  check("and all of them, with those only Turrutebasen has", await until(`document.querySelectorAll("#numbers tbody tr").length > ${every} && /Only in Turrutebasen/.test(document.querySelector("#numbers table").textContent)`, 20), (await text("#said")));
  await js(`(() => { const b = document.querySelector("#numbers input[type=search]"); b.value = "no such number"; b.dispatchEvent(new Event("input")); })()`);
  check("words choose among them, in the address too", await until(`document.querySelectorAll("#numbers tbody tr").length === 0 && /q=no\\+such/.test(location.search)`, 15), await js("location.search"));
  check("the Excel list is of the same", await js(`/numbers\\.xlsx\\?q=no/.test(document.getElementById("xlsx").href)`) && await js(`fetch(document.getElementById("xlsx").href).then(r => r.ok && /spreadsheetml/.test(r.headers.get("content-type")))`));
  await open("");
}

// The trail networks (the feature `networks`): a wood's trails from junction to junction, in a list and on the map.
await until(`typeof me !== "undefined" && Array.isArray(me.features)`, 20);
if (await js(`(me.features || []).includes("networks")`) && !TOKEN) {
  check("the person menu leads to the trail networks", await js(`Boolean(document.querySelector('.person-menu a[href="/nett"]'))`));
  await open("nett");
  if (await until(`Boolean(net) || /There is no trail network/.test(document.getElementById("net").textContent)`, 40) && await js("Boolean(net)")) {
    check("a trail network is told: how far, its stretches and its junctions", await until(`/Marked trail/.test(side.textContent) && side.querySelectorAll("ul li button").length > 0`, 20), (await text("#net")).slice(0, 200));
    check("and drawn, with its boundary", await until(`map.isStyleLoaded() && map.queryRenderedFeatures({ layers: ["stretches"] }).length > 0`, 30));
    await js(`[...side.querySelectorAll("ul li button")].at(-1).click()`);
    check("a stretch chosen says how long it is, who looks after it, and where it leads", await until(`/Looked after by/.test(side.querySelector(".chosen dl")?.textContent || "") && side.querySelectorAll(".chosen li").length > 0`, 10), await text("#net .chosen"));
    await js(`side.querySelector(".chosen li button").click()`);
    check("and a junction, where one can go from it", await until(`side.querySelectorAll(".chosen li").length > 0 && !side.querySelector(".chosen dl")`, 10), await text("#net .chosen"));
    await js(`search.value = "no such words"; search.dispatchEvent(new Event("input"))`);
    if (await until(`hung && hung.sites.length > 0`, 20)) {
      check("the signs that hang there are told, with what is to be looked at", await until(`/The signs that hang there/.test(side.textContent) && /To be renewed/.test(side.textContent)`, 10), await text("#net"));
      await js(`choose("site", hung.sites[0].id, true)`);
      check("and a sign is shown as it hangs: its words, how far, and the way it points", await until(`/The walk hut/.test(side.querySelector(".chosen .board.left .lines")?.textContent || "") && /1.5/.test(side.querySelector(".chosen .board .lines").textContent)`, 10), await text("#net .chosen"));
    }
    if (EDIT && await until(`hung && hung.suggested.length > 0`, 20)) {
      await js(`side.querySelector("#places-suggested li button").click()`);
      check("a place the signs suggest can be named, placed and kept", await until(`Boolean(side.querySelector("form.place input")) && /Signs have it as/.test(side.textContent)`, 10), await text("#net form.place"));
      editing = true;
      await js(`draft.lon = hung.sites[0].lon; draft.lat = hung.sites[0].lat; draft.main = true; side.querySelector("form.place").requestSubmit()`);
      check("and is then on the list", await until(`side.querySelectorAll("#places-kept li").length === 1 && /The walk hut/.test(side.querySelector("#places-kept").textContent)`, 20), (await text("#net")).slice(0, 600));
      await js(`side.querySelector("#places-kept li button").click()`);
      await until(`Boolean(side.querySelector("form.place"))`, 10);
      await js(`[...side.querySelectorAll("form.place button")].find(b => b.textContent === "Take it off the list").click()`);
      check("and taken off it again", await until(`!side.querySelector("form.place") && !side.querySelector("#places-kept") && hung.suggested.length > 0`, 20), (await text("#net")).slice(0, 600));
      editing = false;
    }
    if (EDIT && await until(`hung && hung.sites.length > 0`, 20)) {
      editing = true;
      // The signs a person says: what hangs at a place is taken over, a sign made and put on the order, and it is given back.
      await js(`choose("site", hung.sites.find(s => !s.own).id, true)`);
      await js(`[...side.querySelectorAll(".chosen button")].find(b => /Take them over/.test(b.textContent)).click()`);
      check("the signs of a place can be taken over, to change them here", await until(`Boolean(side.querySelector(".chosen.own")) && /The walk hut/.test(side.querySelector(".chosen.own").textContent)`, 20), (await text("#net .chosen")).slice(0, 400));
      await js(`[...side.querySelectorAll(".chosen.own button")].find(b => b.textContent === "A new sign").click()`);
      await js(`signDraft.lines[0].text = "The walk view"; side.querySelector("form.sign-form").requestSubmit()`);
      check("a new sign is said, with words of its own", await until(`!side.querySelector("form.sign-form") && /The walk view/.test(side.querySelector(".chosen.own")?.textContent || "")`, 20), (await text("#net .chosen")).slice(0, 400));
      await js(`[...side.querySelectorAll(".chosen.own button")].filter(b => b.textContent === "To be made").at(-1).click()`);
      check("and put on the order", await until(`/To be made \\(1\\)/.test(side.querySelector("#net-orders").textContent) && /The walk view/.test(side.querySelector("#net-orders").textContent)`, 20), (await text("#net-orders")).slice(0, 400));
      for (let i = 0; i < 3; i++) {
        const before = await js(`undoButton.txid`);
        await js(`undoButton.click()`);
        await until(`undoButton.txid !== ${before} || undoButton.hidden`, 20);
      }
      check("and each step is taken back with undo", await until(`hung.sites.every(s => !s.own) && hung.sites.length > 0`, 20), await js(`JSON.stringify(hung.facts)`));
      editing = false;
    }
    check("a search that finds nothing says so", await js(`/No stretch has those words/.test(listBox.textContent)`));
  }
  await open("");
}

// The admin page (the feature `admin`): the band of the other pages, its parts each asked for by itself, and the
// stone back to the front page.
await until(`typeof me !== "undefined" && Array.isArray(me.features)`, 20);     // the page was just loaded anew in English
if (await js(`(me.features || []).includes("admin")`) && !TOKEN) {
  await open("admin");
  check("the admin page has the band, with the person menu", await until(`Boolean(document.querySelector("header.band a.home")) && Boolean(document.querySelector("header.band button.person"))`, 20));
  check("it lists who is let in, and what each may change", await until(`document.querySelectorAll("#admin table tbody tr").length > 0 && /May change/.test(document.getElementById("admin").textContent)`, 20), await text("#admin"));
  check("the nightly refresh, Kartverket and the disk are asked for and said", await until(`/The nightly refresh/.test(document.getElementById("admin").textContent)
    && /Waiting at Kartverket/.test(document.getElementById("admin").textContent) && /free of/.test(document.getElementById("admin").textContent)
    && !/Loading…|Being worked out/.test(document.getElementById("admin").textContent)`, 120), (await text("#admin")).slice(0, 300));
  // Who is let in is changed here too (M8): a person is added from a form, and each listed has a way to be changed.
  check("a person can be added from the page", await until(`Boolean(document.querySelector("#admin .add-person summary"))`, 10), await text("#admin"));
  if (await js(`[...document.querySelectorAll("#admin tbody button")].some(b => b.textContent === "Change")`)) {
    await clickOn(`[...document.querySelectorAll("#admin tbody button")].find(b => b.textContent === "Change")`);
    check("each person listed can be changed: role, features, limit, off the list", await until(`Boolean(document.querySelector("#admin tr.editing .person-form select"))
      && document.querySelectorAll("#admin tr.editing .feature-pick select").length > 3 && /Take off the list/.test(document.querySelector("#admin tr.editing").textContent)`, 10),
      await text("#admin tr.editing"));
  } else console.log("    (nobody is listed on this server: changing a person is not tried)");
  await js(`document.querySelector("header.band a.home").click()`);
  check("and the stone leads back to the front page", await until(`location.pathname === "/" && typeof over !== "undefined"`, 20), await js("location.href"));
}

check("the pages threw nothing", thrown.length === 0, thrown.join(" | "));
check("and the content security policy stopped nothing", policed.length === 0, [...new Set(policed)].join(" | "));
const boxes = said.filter(s => !/^Take .* into |^Take this (issue|photo|report) away/.test(s));       // those ask before two places are made one, or an issue is taken away, and are answered yes
check("and put up no box to say that something went wrong", boxes.length === 0, boxes.join(" | "));
const unasked = refused.filter(r => !r.startsWith("403 /api/v1/signs/undo") && !(EDIT && /^404 \/api\/v1\/places\/[0-9a-f-]{36}$/.test(r))      // that one was asked for as a reader, to be refused
  && !(hutRefused && r === "409 /api/v1/places/at-junction")      // a second place beside a hut, tried and refused
  && !(TOKEN && r === "403 /api/v1/here"));            // and a script is not somebody at work in the pages
check("the service answered every request of its own", unasked.length === 0, unasked.join(" | "));
check("nothing was changed", stopped.length === 0, stopped.join(" | "));
console.log(failed.length ? `\n${failed.length} failed` : "\nall passed");
ws.close(); await quit(failed.length ? 1 : 0);
