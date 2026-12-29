// The route editor starts: what it asks the server at once, the season once the map has loaded, and what the address
// asks for. Last of the editor's scripts, so that whatever comes back finds all of them there.
"use strict";
const asked = new URLSearchParams(location.search);
mapLoaded.then(showSeason);
Promise.all([get("areas", { season }), get("maintainers")]).then(([areas, who]) => {
  everyArea = areas;
  const km = m => tx`${Math.round(m.metres / 1000).toLocaleString(NUMBERS)} km in ${many(m.areas, "area", "areas")}`;
  whoSelect.append(...who.maintainers.map(m => el("option", { value: m.name }, tx`Only ${m.name} (${km(m)})`)));
  const remembered = localStorage.getItem(WHOSE), names = who.maintainers.map(m => m.name);
  const start = remembered !== null && (remembered === "" || names.includes(remembered)) ? remembered : names.includes(who.home) ? who.home : "";
  listAreas();
  chooseWho(start);
}).catch(() => {});
refreshEditing();
const meAsked = get("auth/me");
meAsked.then(me => { myFeatures = me.features || []; for (const g of GROUPS) if (g.feature) { g.row.hidden = !myFeatures.includes(g.feature); if (g.button) g.button.hidden = g.row.hidden; }
  personMenu(me, document.getElementById("person")); loadGpx(); loadLayers();
  if (myFeatures.includes("huts")) mapLoaded.then(loadHuts);
  huts.may = () => ({ say: Boolean(EDITOR), make: Boolean(LINES) });
  huts.after = () => { refreshOwned(); refreshEditing(); };
  // A route is made of a trail without a number by the clicks any new route is; by one who may change the lines.
  Object.defineProperty(lost, "route", { get: () => LINES ? () => startRouting() : null }); }).catch(() => {});
meAsked.then(me => {
  practiceMark(me, document.querySelector("footer"));
  roleSwitch(me, document.querySelector("footer"));
  // With nothing else asked for, the editor opens with the first of your areas, as your profile says.
  // But for a trail without a number that the front page leads to: its area, and the trail.
  if (asked.get("area")) lost.wanted = asked.get("trail");
  const first = asked.get("area") || (me.profile && me.profile.areas[0]);
  if (first && !asked.get("yours") && !asked.get("route")) {
    let tries = 40;
    const open = () => { if (areaSelect.value) return; if ([...areaSelect.options].some(o => o.value === first)) { areaSelect.value = first; areaSelect.dispatchEvent(new Event("change")); } else if (tries--) setTimeout(open, 250); };
    open();
  }
  presence(me, document.getElementById("present"), () => ({ page: "editor", area: areaSelect.value || null, route: openRoute ? openRoute.code : null }));
}).catch(() => {});
refreshOwned().catch(() => {});
if (asked.get("route")) selectRoute(asked.get("route"));
// One of your routes, as the front page links to it. Who is editing is asked first, so that it opens to be changed.
if (asked.get("yours")) refreshEditing().then(() => openOwnedRoute(asked.get("yours"), true));
if (asked.get("q")) { document.getElementById("q").value = asked.get("q"); search(asked.get("q")); }

get("status").then(rows => {
  const newest = rows.map(r => r.built_at).sort().pop();
  document.getElementById("status").textContent = rows.length
    ? tx`Index built ${newest.slice(0, 16).replace("T", " ")} UTC.`
    : tx("The index has not been built.");
}).catch(err => { document.getElementById("status").textContent = tx`No contact with the API: ${err.message}`; });
