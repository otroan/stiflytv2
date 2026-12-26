// A walk through the field page (/felt) as on a phone: in a narrow screen, standing on a route of the area. It says
// where one is, keeps the page and the routes with its service worker, keeps an issue and a photo in the outbox while
// there is no connection and sends them when there is, and opens again with the network off. It sends an issue and a
// photo: for a viewer on the test database only (run.sh), never the real one.
//
//   node tests/browser/field.mjs http://localhost:8113/ bre
//
// Needs Node 22 or newer and Chrome (CHROME names another binary). Exits 1 when a check fails or the page throws.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const HOME = new URL(process.argv[2] || "http://localhost:8113/").href, AREA = (process.argv[3] || "bre").toLowerCase();
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PORT = 9400 + Math.floor(Math.random() * 500);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const profile = mkdtempSync(join(tmpdir(), "stiflyt2-field-"));
const chrome = spawn(CHROME, ["--headless=new", "--no-first-run", "--lang=en-US", "--accept-lang=en-US", `--user-data-dir=${profile}`,
  `--remote-debugging-port=${PORT}`, "about:blank"], { stdio: "ignore" });
// The browser goes when the walk ends, also when it is stopped or fails half-way, and then its profile: not before,
// as a browser writes to it while it goes.
const gone = new Promise(r => chrome.once("exit", r));
const quit = async code => { chrome.kill(); await Promise.race([gone, sleep(5000)]); try { rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); } catch {} process.exit(code); };
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(signal, () => quit(1));
for (const fault of ["uncaughtException", "unhandledRejection"]) process.on(fault, e => { console.error(e); quit(1); });
process.on("exit", () => chrome.kill());
let version;
for (let i = 0; i < 60 && !version; i++) { await sleep(500); try { version = await (await fetch(`http://127.0.0.1:${PORT}/json/version`)).json(); } catch {} }
if (!version) { console.error("Chrome did not start"); await quit(2); }

// One connection to the browser, with a session for each target: the page, and its service worker.
const ws = new WebSocket(version.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r));
let seq = 0;
const waiting = new Map(), sessions = new Map(), thrown = [], failed = [], policed = [];
const send = (method, params = {}, sessionId) => new Promise(r => { waiting.set(++seq, r); ws.send(JSON.stringify({ id: seq, method, params, ...(sessionId ? { sessionId } : {}) })); });
let offline = false;
const network = sid => send("Network.emulateNetworkConditions", { offline, latency: 0, downloadThroughput: -1, uploadThroughput: -1 }, sid);
ws.addEventListener("message", m => {
  const d = JSON.parse(m.data);
  if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d.result || { error: d.error }); waiting.delete(d.id); }
  if (d.method === "Target.attachedToTarget") {
    const { sessionId, targetInfo } = d.params;
    sessions.set(sessionId, targetInfo.type);
    (async () => { await send("Network.enable", {}, sessionId); await send("Log.enable", {}, sessionId); await network(sessionId); await send("Runtime.runIfWaitingForDebugger", {}, sessionId); })();
  }
  if (d.method === "Runtime.exceptionThrown") thrown.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  // What the content security policy stopped, or would have stopped where it only reports: the browser logs it.
  if (d.method === "Log.entryAdded" && /Content Security Policy/.test(d.params.entry.text)) policed.push(d.params.entry.text.slice(0, 300));
  if (d.method === "Page.javascriptDialogOpening") send("Page.handleJavaScriptDialog", { accept: true }, d.sessionId);
});
await send("Target.setAutoAttach", { autoAttach: true, waitForDebuggerOnStart: false, flatten: true });
const { targetId } = await send("Target.createTarget", { url: "about:blank" });
const { sessionId: PAGE } = await send("Target.attachToTarget", { targetId, flatten: true });
const page = (method, params) => send(method, params, PAGE);
await page("Runtime.enable"); await page("Page.enable"); await page("Network.enable"); await page("Log.enable");
await page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await page("Emulation.setTouchEmulationEnabled", { enabled: true });
await send("Browser.grantPermissions", { origin: new URL(HOME).origin, permissions: ["geolocation"] });

const js = async expr => { const r = await page("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); return !r ? undefined : r.exceptionDetails ? `EXCEPTION ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}` : r.result ? r.result.value : `ERROR ${JSON.stringify(r.error)}`; };
const until = async (expr, seconds = 30) => { for (let i = 0; i < seconds * 4; i++) { if (await js(expr) === true) return true; await sleep(250); } return false; };
const check = (what, ok, said = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${what}${said ? `: ${String(said).replace(/\s+/g, " ").slice(0, ok ? 110 : 500)}` : ""}`); if (!ok) failed.push(what); };
const open = async () => { await page("Page.navigate", { url: new URL("felt", HOME).href }); await sleep(500); };
const setOffline = async on => { offline = on; for (const sid of sessions.keys()) await network(sid); };
// Every sheet the page opens is looked at for "null" or "undefined" written as text.
const nulls = [];
setInterval(async () => { const t = await js(`(document.getElementById("ask") || {}).open ? document.getElementById("ask").innerText : ""`).catch(() => "");
  if (typeof t === "string" && /\b(null|undefined)\b/.test(t)) nulls.push(t.replace(/\s+/g, " ").slice(0, 120)); }, 400);
const pressIn = (where, says) => js(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(where)} + " button")].find(b => b.textContent.trim() === ${JSON.stringify(says)}); if (!b) return false; b.click(); return true; })()`);

// The page, the routes, and a spot in the middle of one of the area's routes to stand on. The page holds the lines of
// the areas around where one is: first one stands in the middle of the area.
const box = (await (await fetch(new URL(`api/v1/owned/areas?season=summer`, HOME))).json()).find(a => a.area === AREA).bbox;
await page("Emulation.setGeolocationOverride", { latitude: (box[1] + box[3]) / 2, longitude: (box[0] + box[2]) / 2, accuracy: 8 });
await open();
check("the field page opens with the routes", await until(`typeof shown !== "undefined" && shown.length > 0`, 60), await js("document.getElementById('notice').textContent"));
const spot = JSON.parse(await js(`(() => { const s = shown.find(s => s.routes.some(r => r.code.toLowerCase().startsWith(${JSON.stringify(AREA)})) && s.parts[0].length > 2);
  if (!s) return "null"; const p = s.parts[0], c = p[Math.floor(p.length / 2)], r = s.routes.find(r => r.code.toLowerCase().startsWith(${JSON.stringify(AREA)}));
  return JSON.stringify({ lon: c[0], lat: c[1], code: r.code, id: r.id }); })()`));
check(`a route of ${AREA} is on the map`, Boolean(spot), JSON.stringify(spot));
check("the service worker takes the page the first time", await until(`navigator.serviceWorker.controller !== null`, 60));
check("and keeps the routes read before it came", await until(`(async () => Boolean(await caches.match(new URL("owned/routes.geojson?season=summer&area=${AREA}", API).href)))()`, 60));
if (!spot) await quit(1);
await page("Emulation.setGeolocationOverride", { latitude: spot.lat, longitude: spot.lon, accuracy: 8 });

// Opened again: the service worker has the page now, and the position is on the route.
await open();
check("the service worker keeps the page", await until(`navigator.serviceWorker.controller !== null`, 30));
check(`it says one is on ${spot.code}`, await until(`document.getElementById("where").textContent.includes(${JSON.stringify(spot.code)})`, 40),
  await js(`document.getElementById("where").textContent`));
// FIELD_SHOT names a file for a picture of the page as it stands now, to look at.
const shoot = async name => { if (process.env.FIELD_SHOT) writeFileSync(`${process.env.FIELD_SHOT}-${name}.png`, Buffer.from((await page("Page.captureScreenshot", { format: "png" })).data, "base64")); };
await sleep(3000);
await shoot("here");
check("and the buttons may be pressed", await js(`!document.getElementById("report").disabled && !document.getElementById("snap").disabled`));
check("the routes are kept on the phone", await until(`(async () => Boolean(await caches.match(new URL("owned/routes.geojson?season=summer&area=${AREA}", API).href)))()`, 30));
check("and the map that was seen", await until(`(async () => (await (await caches.open("felt-map")).keys()).length > 0)()`, 40));
check("the map comes from the service", await js(`map.getStyle().sources.base.tiles[0].includes("/api/v1/basemap/topo/")`));

// No connection: an issue with a photo, and a photo alone, wait in the outbox.
await js(`window.realFetch = window.fetch; window.fetch = () => Promise.reject(new TypeError("offline"))`);
await js(`document.getElementById("report").click()`);
check("the issue's sheet opens with the route", await until(`document.getElementById("ask").open && document.getElementById("f-route").options[0].textContent.startsWith(${JSON.stringify(spot.code)})`, 10));
const said = `The field walk ${Date.now()}: a tree across the path`;
await js(`(() => { document.getElementById("f-kind").value = "clearing"; document.getElementById("f-text").value = ${JSON.stringify(said)}; })()`);
const putPhoto = id => js(`(async () => { const c = document.createElement("canvas"); c.width = 64; c.height = 48; const g = c.getContext("2d"); g.fillStyle = "#3a7"; g.fillRect(0, 0, 64, 48);
  g.fillStyle = "#" + Math.floor(Math.random() * 0xffffff).toString(16).padStart(6, "0"); g.fillRect(8, 8, 30, 20);
  const blob = await new Promise(r => c.toBlob(r, "image/jpeg", 0.9)), t = new DataTransfer(); t.items.add(new File([blob], "walk.jpg", { type: "image/jpeg" }));
  const input = document.getElementById(${JSON.stringify(id)}); input.files = t.files; input.dispatchEvent(new Event("change")); return true; })()`);
await putPhoto("addphoto");
check("a photo is added to it", await until(`Boolean(document.querySelector("#ask img.shot"))`, 10));
await shoot("issue");
await pressIn("#ask", "Keep and send");
check("it waits in the outbox", await until(`(async () => { const a = await outbox.all(); return a.length === 1 && !a[0].failed && Boolean(a[0].photo); })()`, 10));
await putPhoto("camera");
check("a photo alone has its sheet", await until(`document.getElementById("ask").open && Boolean(document.getElementById("f-caption"))`, 10));
await js(`document.getElementById("f-caption").value = "The field walk's photo"`);
await pressIn("#ask", "Keep and send");
await sleep(300);
await js(`openOutbox()`); await sleep(500); await shoot("outbox"); await js(`askClose()`);
check("and the outbox says two wait", await until(`!document.getElementById("outbox").hidden && document.getElementById("outbox").textContent.includes("2")`, 10),
  await js(`document.getElementById("outbox").textContent`));

// The connection back: both are sent, the issue with its photo.
await js(`window.fetch = window.realFetch`);
await js(`sendAll()`);
check("both are sent", await until(`(async () => (await outbox.all()).length === 0)()`, 30), await js(`(async () => JSON.stringify((await outbox.all()).map(i => i.failed || "waits")))()`));
const issue = JSON.parse(await js(`(async () => JSON.stringify((await ask("issues", { route: ${JSON.stringify(spot.id)} })).find(e => e.text === ${JSON.stringify(said)}) || null))()`));
check("the issue is on the route where one stood", Boolean(issue) && issue.kind === "clearing", JSON.stringify(issue));
if (issue) {
  const photos = JSON.parse(await js(`(async () => JSON.stringify(await ask("photos", { entry: ${JSON.stringify(issue.id)} })))()`));
  check("with its photo", photos.length === 1, JSON.stringify(photos.map(p => p.id)));
}

// The route one stands on, opened: its length, and the issue just sent among what is open on it. The issue is on the
// map, and its photo opens.
await js(`routeSheet(${JSON.stringify({ id: spot.id, code: spot.code })})`);
check("the route's GPX is read for a navigation app", await until(`[...document.querySelectorAll("#ask button")].some(b => /GPX/.test(b.textContent) && !b.disabled)`, 20)
  && /^<\?xml/.test(await js(`fetch(new URL("owned/routes/${spot.id}/gpx", API)).then(r => r.text())`)));
check("the route's sheet opens with what it is", await until(`Boolean(document.querySelector("#ask .facts .sizes")) || Boolean(document.querySelector("#ask .facts h3"))`, 20),
  await js(`document.getElementById("ask").innerText.slice(0, 200)`));
if (issue) {
  check("with the issue just sent among what is open on it", await until(`document.getElementById("ask").innerText.includes(${JSON.stringify(said.slice(0, 40))})`, 20));
  await shoot("route");
  check("the issue is on the map", await until(`map.getSource("issues").serialize().data.features.some(f => f.properties.id === ${JSON.stringify(issue.id)})`, 20));
  await js(`(async () => issueSheet(await findIn("issues", ${JSON.stringify(issue.id)})))()`);
  check("the issue's sheet shows its photo", await until(`Boolean(document.querySelector("#ask .thumbs img"))`, 20));
  await js(`document.querySelector("#ask .thumbs button").click()`);
  check("and the photo opens", await until(`(() => { const i = document.querySelector("#ask img.whole"); return Boolean(i && i.complete && i.naturalWidth > 0); })()`, 20));
  await shoot("photo");
  await js(`askClose()`);
}
// The issue just sent is near: the foot says so, and it can be marked done from here, with what was done and a photo.
if (issue) {
  check("the foot says an open issue is near", await until(`Boolean(document.querySelector("#where button.nearby"))`, 30), await js(`document.getElementById("where").innerText`));
  await js(`document.querySelector("#where button.nearby").click()`);
  check("and lists it", await until(`document.getElementById("ask").innerText.includes(${JSON.stringify(said.slice(0, 30))})`, 10));
  await js(`(async () => issueSheet(await findIn("issues", ${JSON.stringify(issue.id)})))()`);
  check("the issue can be marked done", await pressIn("#ask", "Done: it is put right"));
  await until(`Boolean(document.getElementById("f-done"))`, 10);
  await js(`document.getElementById("f-done").value = "Sawed and moved off the path"`);
  await putPhoto("addphoto");
  await until(`Boolean(document.querySelector("#ask img.shot"))`, 10);
  await pressIn("#ask", "Keep and send");
  await js(`sendAll()`);
  check("done, it is sent", await until(`(async () => (await outbox.all()).length === 0)()`, 30));
  const now = JSON.parse(await js(`(async () => JSON.stringify(await ask("issues/${issue.id}")))()`));
  check("the issue is done, and says what was done", now.state === "done" && now.text.includes("Sawed and moved off the path"), `${now.state}: ${now.text}`);
  const shots = JSON.parse(await js(`(async () => JSON.stringify(await ask("photos", { entry: ${JSON.stringify(issue.id)} })))()`));
  check("with the photo of it", shots.length === 2, shots.length);
}
// Signs on the spot: the area's sign posts on the map, a site's signs as they should say, and one reported wrong.
await js(`map.jumpTo({ center: [${spot.lon}, ${spot.lat}], zoom: 13 })`);
check("the sign posts are on the map", await until(`map.getSource("signs").serialize().data.features.length > 0`, 30));
const site = JSON.parse(await js(`(async () => { const d = await areaData(${JSON.stringify(AREA)}); const s = (d.sites || []).find(s => !s.no_signs && (s.posts || []).some(p => !p.taken_out && (p.signs || []).some(g => !g.taken_out)));
  return JSON.stringify(s ? { key: s.key, name: s.name } : null); })()`));
check("an area has a sign site with signs", Boolean(site), JSON.stringify(site));
if (site) {
  await js(`(async () => siteSheet(await findSite(${JSON.stringify(site.key)})))()`);
  check("its sheet says what the signs say", await until(`document.querySelectorAll("#ask .plate").length > 0`, 10), await js(`document.getElementById("ask").innerText.slice(0, 160)`));
  await shoot("signs");
  const plate = await js(`document.querySelector("#ask .plate").textContent`);
  await pressIn("#ask", "Report it wrong");
  check("a sign can be reported wrong", await until(`Boolean(document.getElementById("f-wrong"))`, 10));
  await js(`document.getElementById("f-wrong").value = "damaged"`);
  await pressIn("#ask", "Keep and send");
  await js(`sendAll()`);
  check("the sign's issue is sent", await until(`(async () => (await outbox.all()).length === 0)()`, 30), await js(`(async () => JSON.stringify((await outbox.all()).map(i => i.failed || "waits")))()`));
  const signIssues = JSON.parse(await js(`(async () => JSON.stringify((await ask("issues", { area: ${JSON.stringify(AREA)} })).filter(e => e.kind === "sign").map(e => e.text)))()`));
  check("as an issue about the sign, saying which", signIssues.some(t => t.includes(plate.slice(2, 12)) && /damaged/.test(t)), JSON.stringify(signIssues).slice(0, 300));
}

// An inspection: begun on the route, ended further along it, with the state found and a photo; sent as a report of
// the part between.
await js(`askClose()`);
await js(`routeSheet(${JSON.stringify({ id: spot.id, code: spot.code })})`);
check("the route offers an inspection", await until(`[...document.querySelectorAll("#ask button")].some(b => b.textContent === "Start an inspection here")`, 20));
await pressIn("#ask", "Start an inspection here");
check("begun where one stands", await until(`Boolean(walking() && walking().from)`, 10) && await until(`Boolean(document.querySelector("#where .walking"))`, 10));
const further = JSON.parse(await js(`(() => { const s = shown.find(s => s.routes.some(r => r.id === ${JSON.stringify(spot.id)}) && s.parts[0].length > 2); const p = s.parts[0]; return JSON.stringify(p[p.length - 1]); })()`));
await page("Emulation.setGeolocationOverride", { latitude: further[1], longitude: further[0], accuracy: 8 });
await until(`Math.abs(here.lon - ${further[0]}) < 1e-6`, 20);
await js(`document.querySelector("#where .walking button").click()`);
check("ended, it asks what was found", await until(`Boolean(document.getElementById("f-part")) && Boolean(document.getElementById("f-state"))`, 10));
await js(`(() => { document.getElementById("f-state").value = "fair"; document.getElementById("f-rtext").value = "The field walk's inspection"; })()`);
await putPhoto("addphoto");
await until(`document.querySelectorAll("#ask .thumbs img").length === 1`, 10);
await shoot("report");
await pressIn("#ask", "Keep and send");
await js(`sendAll()`);
check("the report is sent", await until(`(async () => (await outbox.all()).length === 0)()`, 30), await js(`(async () => JSON.stringify((await outbox.all()).map(i => i.failed || "waits")))()`));
const reported = JSON.parse(await js(`(async () => JSON.stringify((await ask("reports", { route: ${JSON.stringify(spot.id)} })).find(r => r.text === "The field walk's inspection") || null))()`));
check("as an inspection of part of the route, the state found", Boolean(reported) && reported.kind === "inspection" && reported.condition === "fair", JSON.stringify(reported).slice(0, 300));
if (reported) {
  const pics = JSON.parse(await js(`(async () => JSON.stringify(await ask("photos", { report: ${JSON.stringify(reported.id)} })))()`));
  check("with its photo", pics.length === 1, pics.length);
}
check("and the inspection is over", await js(`walking() === null && !document.querySelector("#where .walking")`));

const weighs = JSON.parse(await js(`(async () => JSON.stringify(await ask("basemap/areas/${AREA}", { brief: true })))()`));
check("the area's map says how much it is", weighs.tiles > 0 && weighs.bytes > 0 && !("list" in weighs), JSON.stringify(weighs));

// Without the network: the page opens all the same, with the routes, and says it is offline.
await setOffline(true);
await open();
check("with the network off, the page opens from the phone", await until(`typeof shown !== "undefined" && shown.length > 0`, 40), await js("document.body.innerText.slice(0, 200)"));
check("it says there is no connection", await until(`!document.getElementById("net").hidden`, 10));
check(`and where one is`, await until(`document.getElementById("where").textContent.includes(${JSON.stringify(spot.code)})`, 30));
await setOffline(false);

check("no sheet said null or undefined", !nulls.length, nulls.join(" | "));
check("the page threw nothing", thrown.length === 0, thrown.join(" | "));
check("and the content security policy stopped nothing", policed.length === 0, [...new Set(policed)].join(" | "));
console.log(failed.length ? `\n${failed.length} failed` : "\nall passed");
ws.close(); await quit(failed.length ? 1 : 0);
