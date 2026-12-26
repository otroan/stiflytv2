// Pictures of the pages, for a person (or an assistant) to see how they look: each page at a desktop's width and at a
// phone's, in Norwegian, as the area contacts will see them. Run by tests/browser/run.sh with SHOTS=<directory>, on
// the test database after pytest; or against a viewer of one's own:
//
//   node tests/browser/shots.mjs http://localhost:8113/ /tmp/stiflyt2-shots [bre]
//
// Each picture is <directory>/<page>-<pc|mobil>.png. Nothing is changed: it only looks.
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const HOME = new URL(process.argv[2] || "http://localhost:8113/").href, OUT = process.argv[3] || "/tmp/stiflyt2-shots";
const AREA = process.argv[4] || "bre";
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PORT = 9400 + Math.floor(Math.random() * 500);
const sleep = ms => new Promise(r => setTimeout(r, ms));
mkdirSync(OUT, { recursive: true });
const profile = mkdtempSync(join(tmpdir(), "stiflyt2-shots-"));
const chrome = spawn(CHROME, ["--headless=new", "--no-first-run", "--lang=nb-NO", "--accept-lang=nb-NO", `--user-data-dir=${profile}`,
  `--remote-debugging-port=${PORT}`, "--window-size=1440,900", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
// The browser goes when the walk ends, also when it is stopped or fails half-way, and then its profile: not before,
// as a browser writes to it while it goes.
const gone = new Promise(r => chrome.once("exit", r));
const quit = async code => { chrome.kill(); await Promise.race([gone, sleep(5000)]); try { rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); } catch {} process.exit(code); };
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(signal, () => quit(1));
for (const fault of ["uncaughtException", "unhandledRejection"]) process.on(fault, e => { console.error(e); quit(1); });
process.on("exit", () => chrome.kill());
let target;
for (let i = 0; i < 40 && !target; i++) {
  await sleep(250);
  try { target = (await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()).find(t => t.type === "page"); } catch {}
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let seq = 0;
const waiting = new Map(), thrown = [];
const send = (method, params = {}) => new Promise(r => { waiting.set(++seq, r); ws.send(JSON.stringify({ id: seq, method, params })); });
ws.addEventListener("message", m => {
  const d = JSON.parse(m.data);
  if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d.result); waiting.delete(d.id); }
  if (d.method === "Runtime.exceptionThrown") thrown.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  if (d.method === "Page.javascriptDialogOpening") send("Page.handleJavaScriptDialog", { accept: false });
});
await send("Page.enable");
await send("Runtime.enable");
const js = async expr => { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); return r && !r.exceptionDetails ? r.result.value : undefined; };
const until = async (expr, seconds = 20) => { for (let i = 0; i < seconds * 4; i++) { if (await js(expr) === true) return true; await sleep(250); } return false; };
const open = async path => { await send("Page.navigate", { url: new URL(path, HOME).href }); await sleep(400); await until(`document.readyState === "complete"`); };
const quiet = async () => { await until(`typeof map === "undefined" || (map.loaded() && map.areTilesLoaded() && !map.isMoving())`, 15); await sleep(700); };

// Norwegian, as the area contacts have it: chosen once, kept by the browser.
await open("/hjelp");
await js(`(() => { localStorage.setItem("stiflyt2.lang", "nb"); document.cookie = "stiflyt2_lang=nb; path=/"; return true; })()`);

const front = (query, ready) => [query, ready || `typeof over !== "undefined" && (area === null || Boolean(over))`];
const PAGES = [
  ["forside", ...front("/?", `typeof areas !== "undefined" && areas.length > 0`)],
  ["omrade", ...front(`/?area=${AREA}`)],
  ["rute", ...front(`/?area=${AREA}&route=${AREA}18`, `Boolean(shownRoute && shownRoute.detail)`)],
  ["saker", ...front(`/?area=${AREA}&view=issues`, `Array.isArray(entries)`)],
  ["rapporter", ...front(`/?area=${AREA}&view=reports`, `Array.isArray(upkeep)`), `(() => { yearOpen = true; render(); return true; })()`],
  ["bilder", ...front(`/?area=${AREA}&view=photos`, `Array.isArray(photosAll)`)],
  ["spor", ...front(`/?area=${AREA}&view=tracks`, `Array.isArray(tracksAll)`)],
  ["skilt", ...front(`/?area=${AREA}&view=signs`, `Boolean(found)`)],
  ["grunneiere", ...front(`/?area=${AREA}&view=landowners`)],
  ["forvaltning", ...front(`/?area=${AREA}&view=authorities`)],
  ["planlegg", ...front("/?view=planner")],
  ["vinter", ...front(`/?area=${AREA}&season=winter`, `season === "winter" && Boolean(over)`), `(() => { winterOpen = true; render(); return true; })()`],
  ["personmeny", ...front(`/?area=${AREA}`), `(() => { document.querySelector("header button.person").click(); return true; })()`],
  ["meld-feil", ...front(`/?area=${AREA}`), `(() => { tellWhatIsWrong(); return true; })()`],
  ["editor", "/ruter", `typeof areaSelect !== "undefined"`],
  ["editor-omrade", "/ruter", `typeof areaSelect !== "undefined"`, `(() => { areaSelect.value = "${AREA}"; areaSelect.dispatchEvent(new Event("change")); return true; })()`, `document.querySelectorAll("#routelist li").length > 0`],
  ["admin", "/admin", `!/Henter/.test(document.getElementById("admin").textContent)`],
  ["kom-i-gang", "/kom-i-gang", "true"], ["hjelp", "/hjelp", "true"], ["om", "/om", `!/Henter/.test(document.body.textContent)`],
  ["veiledning", "/guide", "true"],
  ["bok", "/bok?b=til-fots-i-norge-2005&s=124", `!/Henter|Laster/.test(document.getElementById("book").textContent)`],
];
const only = (process.env.PAGES || "").split(",").filter(Boolean);
for (const [label, width, height, scale, mobile] of [["pc", 1440, 900, 1, false], ["mobil", 390, 844, 2, true]]) {
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: scale, mobile });
  await send("Emulation.setTouchEmulationEnabled", { enabled: mobile });
  for (const [name, path, ready, act, after] of PAGES) {
    if (only.length && !only.includes(name)) continue;
    await open(path);
    const was = await until(ready, 25);
    if (act) { await js(act); if (after) await until(after, 25); await sleep(600); }
    await quiet();
    const r = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(OUT, `${name}-${label}.png`), Buffer.from(r.data, "base64"));
    console.log(`${was ? "ok  " : "slow"} ${name}-${label}`);
  }
}
if (thrown.length) console.log(`thrown: ${[...new Set(thrown)].slice(0, 5).join(" | ")}`);
console.log(`features: ${await js(`(typeof me !== "undefined" && me && me.features || []).join(",")`)}`);
ws.close(); await quit(0);
