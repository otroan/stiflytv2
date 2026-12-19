// Admin (/admin): who is let in, as what, and what has been changed; and what people and assistants have said is
// missing. For one who has the feature `admin`. It only shows: people, roles and features are changed from the
// command line (`stiflyt2 access`). The page is the same in both languages; the words are picked by its own language.
const NB = document.documentElement.lang === "nb";
const T = NB ? {
  loading: "Henter…", refused: "Denne siden er for den som har funksjonen admin. Be den som driver Stiflyt om den.",
  failed: "Fikk ikke svar fra serveren", changedHow: "Folk, roller og funksjoner endres fra kommandolinja på serveren:",
  people: "Folk", name: "Navn", role: "Rolle", more: "Utover rollen", mayChange: "Kan endre", seen: "Sist her",
  changes: "Endringer", last: "Sist endret", helpers: "Assistenter og nøkler", all: "alt", never: "aldri",
  inAreas: "områdene", ofAssoc: "rutene til", n30: (n, all) => `${n} siste 30 dager, ${all} i alt`,
  roles: "Roller", features: "Funksjoner", about: "Om", count: "Personer", key: "Funksjon", what: "Gir", state: "Står",
  inRoles: "I rollene", given: "Gitt til", denied: "Tatt fra",
  states: { off: "av", given: "for dem som har den", all: "for alle" },
  changed: "Hva som er endret", day: "Dag", who: "Hvem", how: "Hvordan", kinds: "Hva", routes: "Ruter",
  through: { map: "kartet", viewer: "kartet", mcp: "assistent", api: "skript" }, places: n => `${n} steder`,
  andMore: n => ` og ${n} til`, days: n => `siste ${n} dager`,
  reported: "Meldt inn", reportedLead: "Det folk og assistenter har sagt mangler eller er galt i verktøyet, og som ingen har sett på ennå.",
  times: "Ganger", latest: "Sist", said: "Sagt", none: "Ingenting.",
  token: "nøkkel", since: "siden",
  type: {
    "route.reviewed": "merket ferdig", "route.reopened": "ikke ferdig likevel", "route.end_moved": "ende flyttet",
    "route.updated": "endret navn/kode", "route.manual": "satt til manuell", "route.manual_off": "tatt ut av manuell",
    "route.retired": "trukket tilbake", "route.made": "laget", "route.laid_out": "lagt ut", "undone": "angret",
    "place.adopted": "sted laget", "place.updated": "sted endret", "place.reviewed": "sted sett på",
    "route.in_the_book": "bokas tekst", "route.leg_removed": "strekning tatt ut", "route.sketched": "skisse",
    "route.discontinued": "nedlagt", "route.unpublished": "skal ikke publiseres" },
} : {
  loading: "Loading…", refused: "This page is for one who has the feature admin. Ask whoever runs Stiflyt for it.",
  failed: "No answer from the server", changedHow: "People, roles and features are changed from the command line on the server:",
  people: "People", name: "Name", role: "Role", more: "Beyond the role", mayChange: "May change", seen: "Last here",
  changes: "Changes", last: "Last change", helpers: "Assistants and tokens", all: "all", never: "never",
  inAreas: "the areas", ofAssoc: "the routes of", n30: (n, all) => `${n} in the last 30 days, ${all} in all`,
  roles: "Roles", features: "Features", about: "About", count: "People", key: "Feature", what: "Lets one", state: "Stands",
  inRoles: "In the roles", given: "Given to", denied: "Taken from",
  states: { off: "off", given: "for those given it", all: "for everybody" },
  changed: "What has been changed", day: "Day", who: "Who", how: "How", kinds: "What", routes: "Routes",
  through: { map: "the map", viewer: "the map", mcp: "assistant", api: "script" }, places: n => `${n} places`,
  andMore: n => ` and ${n} more`, days: n => `last ${n} days`,
  reported: "Reported", reportedLead: "What people and assistants have said is missing or wrong in the tool, and nobody has looked at yet.",
  times: "Times", latest: "Latest", said: "Said", none: "Nothing.",
  token: "token", since: "since",
  type: {},
};
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== "") e.append(k);
  return e;
};
const LOCALE = NB ? "nb-NO" : "en-GB";
const day = s => s ? new Date(s.length === 10 ? `${s}T12:00:00` : s).toLocaleDateString(LOCALE, { weekday: "short", day: "numeric", month: "short" }) : "";
const when = s => s ? new Date(s).toLocaleString(LOCALE, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : T.never;
const tags = (list, cls = "") => list.map(x => h("span", { class: `tag ${cls}`.trim() }, x));
const out = document.getElementById("admin");
const ask = path => fetch(`/api/v1/admin${path}`, { headers: { Accept: "application/json" } }).then(async r => {
  if (r.status === 401 || r.status === 403) throw Object.assign(new Error(T.refused), { refused: true });
  if (!r.ok) throw new Error(`${T.failed} (${r.status})`);
  return r.json();
});

function peopleTable(a) {
  return h("table", {}, h("thead", {}, h("tr", {}, [T.name, T.role, T.more, T.mayChange, T.seen, T.changes, T.helpers].map(t => h("th", {}, t)))),
    h("tbody", {}, a.people.map(p => h("tr", {},
      h("td", {}, h("strong", {}, p.name), h("div", { class: "quiet" }, p.email)),
      h("td", {}, p.role),
      h("td", {}, tags(p.given.map(f => `+${f}`)), tags(p.denied.map(f => `−${f}`), "off")),
      h("td", {}, !p.may_areas && !p.may_maintainers ? T.all
        : [p.may_areas ? `${T.inAreas} ${p.may_areas.join(", ")}` : "", p.may_areas && p.may_maintainers ? "; " : "",
           p.may_maintainers ? `${T.ofAssoc} ${p.may_maintainers.join(", ")}` : ""]),
      h("td", {}, when(p.last_seen_at)),
      h("td", {}, T.n30(p.changes_30_days, p.changes), p.last_change_at ? h("div", { class: "quiet" }, `${T.last}: ${when(p.last_change_at)}`) : ""),
      h("td", {}, [...p.assistants.map(c => h("div", {}, `${c.name}`, h("span", { class: "quiet" }, ` ${T.since} ${day(c.since)}`))),
                   ...p.tokens.map(t => h("div", {}, `${T.token} (${T.through[t.through] || t.through}): ${t.label}`, h("span", { class: "quiet" }, ` · ${when(t.last_used_at)}`)))])))));
}

function rolesTable(a) {
  return h("table", {}, h("thead", {}, h("tr", {}, [T.role, T.about, T.features, T.count].map(t => h("th", {}, t)))),
    h("tbody", {}, a.roles.map(r => h("tr", {}, h("td", {}, h("strong", {}, r.name)), h("td", {}, r.about || ""),
      h("td", {}, tags(r.features)), h("td", { class: "n" }, String(r.people))))));
}

function featuresTable(a) {
  return h("table", {}, h("thead", {}, h("tr", {}, [T.key, T.what, T.state, T.inRoles, T.given, T.denied].map(t => h("th", {}, t)))),
    h("tbody", {}, a.features.map(f => h("tr", {}, h("td", {}, h("strong", {}, f.key)), h("td", {}, f.title),
      h("td", {}, T.states[f.state] || f.state), h("td", {}, tags(f.roles)), h("td", {}, f.given.join(", ")), h("td", {}, f.denied.join(", "))))));
}

const SHOWN_ROUTES = 14;
function changesTable(rows) {
  if (!rows.length) return h("p", { class: "quiet" }, T.none);
  return h("table", {}, h("thead", {}, h("tr", {}, [T.day, T.who, T.how, T.changes, T.kinds, T.routes].map(t => h("th", {}, t)))),
    h("tbody", {}, rows.map(g => h("tr", {},
      h("td", {}, day(g.day)), h("td", {}, g.author), h("td", {}, g.through.map(t => T.through[t] || t).join(", ")),
      h("td", { class: "n" }, String(g.events)),
      h("td", {}, Object.entries(g.kinds).slice(0, 5).map(([k, n]) => h("div", {}, `${T.type[k] || k}: ${n}`))),
      h("td", { class: "codes" }, g.routes.slice(0, SHOWN_ROUTES).join(", "), g.routes.length > SHOWN_ROUTES ? T.andMore(g.routes.length - SHOWN_ROUTES) : "",
        g.places ? h("div", {}, T.places(g.places)) : "")))));
}

function reportedTable(rows) {
  if (!rows.length) return h("p", { class: "quiet" }, T.none);
  return h("table", {}, h("thead", {}, h("tr", {}, [T.said, T.how, T.times, T.latest].map(t => h("th", {}, t)))),
    h("tbody", {}, rows.map(g => h("tr", {}, h("td", {}, g.message.length > 400 ? `${g.message.slice(0, 400)}…` : g.message),
      h("td", {}, g.through.map(t => T.through[t] || t).join(", ")), h("td", { class: "n" }, String(g.times)), h("td", {}, when(g.latest))))));
}

let days = 14;
const changesBox = h("div", {});
async function showChanges() {
  changesBox.replaceChildren(h("p", { class: "quiet" }, T.loading));
  try { changesBox.replaceChildren(changesTable(await ask(`/changes?days=${days}`))); }
  catch (err) { changesBox.replaceChildren(h("p", { class: "quiet" }, err.message)); }
}

(async () => {
  try {
    const [a, reported] = await Promise.all([ask(""), ask("/reported")]);
    const pick = h("select", { class: "days", onchange: e => { days = Number(e.target.value); showChanges(); } },
      [7, 14, 30, 90].map(n => { const o = h("option", { value: String(n) }, T.days(n)); if (n === days) o.selected = true; return o; }));
    out.replaceChildren(
      h("p", { class: "quiet" }, T.changedHow, " ", h("code", {}, "stiflyt2 access …")),
      h("h2", {}, T.people), peopleTable(a),
      h("h2", {}, T.changed, pick), changesBox,
      h("h2", {}, T.reported), h("p", { class: "quiet" }, T.reportedLead), reportedTable(reported),
      h("h2", {}, T.roles), rolesTable(a),
      h("h2", {}, T.features), featuresTable(a));
    showChanges();
  } catch (err) { out.replaceChildren(h("p", { class: "quiet" }, err.message)); }
})();
