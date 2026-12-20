// Admin (/admin): who is let in, as what, and what has been changed; and what people and assistants have said is
// missing. For one who has the feature `admin`. It only shows: people, roles and features are changed from the
// command line (`stiflyt2 access`). The page is the same in both languages; the words are picked by its own language.
const IN_NB = document.documentElement.lang === "nb";
const T = IN_NB ? {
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
  lead: "Hvem som er sluppet inn, som hva, og hva som er endret.",
  reported: "Meldt inn", reportedLead: "Det folk og assistenter har sagt mangler eller er galt i verktøyet, og som ingen har sett på ennå.",
  times: "Ganger", latest: "Sist", said: "Sagt", none: "Ingenting.",
  token: "nøkkel", since: "siden",
  nothing: "ingenting: ser bare", everywhere: "overalt",
  may: { routes: "ruter, linjer og steder", routes_said: "det som sies om ruter og steder (ikke linjene)", signs: "skilt", issues: "saker", reports: "befaringer og dugnader", photos: "bilder", tracks: "spor" },
  nightly: "Nattoppdateringen", checked: "Kildene sist sjekket", copied: "Siste kopi av rutene og stedene", copies: n => `${n} kopier`,
  warnings: "Å se på", allWell: "Ingenting å varsle om.", source: "Kilde", scopes: "Deler", lastChecked: "Sist sjekket",
  lastIn: "Sist hentet inn", lastNight: "Siste natt", newIn: n => `${n} nye`, same: n => `${n} uendret`, bad: n => `${n} feilet`,
  kartverket: "Venter hos Kartverket", kvLead: "Det Kartverket skal bes om å endre i Turrutebasen for at den skal si det samme som våre ruter. Regnet ut fra Turrutebasen slik den sist ble hentet.",
  working: "Regnes ut, det tar om lag et minutt …", workedOut: "Regnet ut", season: { summer: "Sommer (fotruter)", winter: "Vinter (skiløyper)" },
  nChanges: (n, r) => `${n} endringer, ${r} rutenumre`, kind: "Slags endring", many: "Antall", topAreas: "Områdene med flest",
  change: { geometry: "linja", attributes: "egenskaper", delete: "slett segment", "remove from route": "ta ut av rute", "add to route": "legg til rute",
            "new segment": "nytt segment", "route attribute": "ruteegenskap", "route name": "rutenavn", "route code": "rutenummer" },
  storage: "Disk og bøtte", disk: "Disken", freeOf: (f, t) => `${f} ledig av ${t}`, database: "Databasen", files: "Filer",
  onDisk: "På disken", inBucket: n => `I bøtta (${n})`, noBucket: "Ingen bøtte er satt opp", waitingUp: n => `${n} venter på å bli lagt i bøtta`,
  unreachable: "Fikk ikke kontakt med bøtta", kindOf: "Hva", sizeOf: "Størrelse", filesN: "Filer",
  type: {
    "route.reviewed": "merket ferdig", "route.reopened": "ikke ferdig likevel", "route.end_moved": "ende flyttet",
    "route.updated": "endret navn/kode", "route.manual": "satt til manuell", "route.manual_off": "tatt ut av manuell",
    "route.retired": "trukket tilbake", "route.made": "laget", "route.laid_out": "lagt ut", "undone": "angret",
    "place.adopted": "sted laget", "place.updated": "sted endret", "place.reviewed": "sted sett på",
    "route.in_the_book": "bokas tekst", "route.leg_removed": "strekning tatt ut", "route.sketched": "skisse",
    "route.discontinued": "nedlagt", "route.unpublished": "skal ikke publiseres",
    "edge.laid_beside": "lagt på kartlagt sti", "route.laid_beside": "rute lagt på kartlagt sti", "edge.split": "strekning delt",
    "edge.taken_away": "strekning tatt bort", "edge.changed": "strekning endret", "route.stretch_maintainers": "vedlikehold av strekning",
    "route.stretch_added": "strekning lagt til", "node.moved": "kryss flyttet", "route.described": "beskrevet", "edge.snapped": "strekning festet til sti",
    "route.on_utno": "UT.no-side", "route.maintainers_changed": "vedlikeholder endret", "place.access_point_removed": "ankomstpunkt tatt bort",
    "route.code_changed": "nummer endret", "node.merged": "kryss slått sammen", "route.renamed": "nytt navn", "route.laid_out_again": "lagt ut på nytt",
    "place.retired": "sted tatt bort", "route.crossing_added": "kryssing lagt til", "place.access_point_added": "ankomstpunkt lagt til",
    "edge.redrawn": "strekning tegnet på nytt", "place.kind_changed": "stedstype endret", "route.piece_added": "bit lagt til",
    "route.joined_into": "slått sammen", "route.number_overridden": "nummer overstyrt", "place.renamed": "sted fikk nytt navn",
    "route.taken_up_again": "i bruk igjen", "place.merged": "steder slått sammen", "route.made_from": "laget fra kandidat",
    "edge.bent": "strekning bøyd", "route.leads_on": "leder videre", "redone": "gjort om igjen", "route.grading_changed": "gradering endret",
    "route.end_moved": "ende flyttet", "edge.split_at": "strekning delt" },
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
  lead: "Who is let in, as what, and what has been changed.",
  reported: "Reported", reportedLead: "What people and assistants have said is missing or wrong in the tool, and nobody has looked at yet.",
  times: "Times", latest: "Latest", said: "Said", none: "Nothing.",
  token: "token", since: "since",
  nothing: "nothing: looks only", everywhere: "everywhere",
  may: { routes: "routes, lines and places", routes_said: "what is said of routes and places (not their lines)", signs: "signs", issues: "issues", reports: "inspections and work parties", photos: "photos", tracks: "tracks" },
  nightly: "The nightly refresh", checked: "The sources last checked", copied: "Latest copy of the routes and places", copies: n => `${n} copies`,
  warnings: "To look at", allWell: "Nothing to warn of.", source: "Source", scopes: "Parts", lastChecked: "Last checked",
  lastIn: "Last brought in", lastNight: "Last night", newIn: n => `${n} new`, same: n => `${n} unchanged`, bad: n => `${n} failed`,
  kartverket: "Waiting at Kartverket", kvLead: "What Kartverket is to be asked to change in Turrutebasen, for it to say what our routes say. Worked out from Turrutebasen as last fetched.",
  working: "Being worked out: it takes about a minute …", workedOut: "Worked out", season: { summer: "Summer (foot routes)", winter: "Winter (ski trails)" },
  nChanges: (n, r) => `${n} changes, ${r} route numbers`, kind: "Kind of change", many: "How many", topAreas: "The areas with most",
  change: {},
  storage: "Disk and bucket", disk: "The disk", freeOf: (f, t) => `${f} free of ${t}`, database: "The database", files: "Files",
  onDisk: "On the disk", inBucket: n => `In the bucket (${n})`, noBucket: "No bucket is set up", waitingUp: n => `${n} waiting to go to the bucket`,
  unreachable: "The bucket could not be reached", kindOf: "What", sizeOf: "Size", filesN: "Files",
  type: {},
};
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== "") e.append(k);
  return e;
};
const LOCALE = IN_NB ? "nb-NO" : "en-GB";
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
      h("td", {}, !p.changes_what.length ? h("span", { class: "quiet" }, T.nothing)
        : [p.changes_what.map(w => T.may[w] || w).join(", "), h("div", { class: "quiet" }, !p.may_areas && !p.may_maintainers ? T.everywhere
          : [p.may_areas ? `${T.inAreas} ${p.may_areas.join(", ")}` : "", p.may_areas && p.may_maintainers ? "; " : "",
             p.may_maintainers ? `${T.ofAssoc} ${p.may_maintainers.join(", ")}` : ""])]),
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
      h("td", {}, day(g.day)), h("td", {}, g.author), h("td", {}, [...new Set(g.through.map(t => T.through[t] || t))].join(", ")),
      h("td", { class: "n" }, String(g.events)),
      h("td", {}, Object.entries(g.kinds).slice(0, 5).map(([k, n]) => h("div", {}, `${T.type[k] || k}: ${n}`))),
      h("td", { class: "codes" }, g.routes.slice(0, SHOWN_ROUTES).join(", "), g.routes.length > SHOWN_ROUTES ? T.andMore(g.routes.length - SHOWN_ROUTES) : "",
        g.places ? h("div", {}, T.places(g.places)) : "")))));
}

function reportedTable(rows) {
  if (!rows.length) return h("p", { class: "quiet" }, T.none);
  return h("table", {}, h("thead", {}, h("tr", {}, [T.said, T.how, T.times, T.latest].map(t => h("th", {}, t)))),
    h("tbody", {}, rows.map(g => h("tr", {}, h("td", {}, g.message.length > 400 ? `${g.message.slice(0, 400)}…` : g.message),
      h("td", {}, [...new Set(g.through.map(t => T.through[t] || t))].join(", ")), h("td", { class: "n" }, String(g.times)), h("td", {}, when(g.latest))))));
}

const bytes = n => n >= 1e12 ? `${(n / 1e12).toFixed(1)} TB` : n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(0)} MB` : `${Math.round(n / 1e3)} kB`;
// A part of the page that asks for its own answer, and shows it when it comes.
function part(path, draw) {
  const box = h("div", {}, h("p", { class: "quiet" }, path === "/kartverket" ? T.working : T.loading));
  ask(path).then(a => box.replaceChildren(...[draw(a)].flat(Infinity).filter(x => x !== "" && x !== null && x !== undefined))).catch(err => box.replaceChildren(h("p", { class: "quiet" }, err.message)));
  return box;
}

function nightlyPart(n) {
  return [h("dl", {},
      h("dt", {}, T.checked), h("dd", {}, when(n.checked_at)),
      h("dt", {}, T.copied), h("dd", {}, when(n.copied_at), h("span", { class: "quiet" }, ` · ${T.copies(n.copies)}`)),
      h("dt", {}, T.warnings), h("dd", {}, n.warnings.length ? n.warnings.map(w => h("div", {}, w)) : h("span", { class: "quiet" }, T.allWell))),
    h("table", {}, h("thead", {}, h("tr", {}, [T.source, T.scopes, T.lastChecked, T.lastIn, T.lastNight].map(t => h("th", {}, t)))),
      h("tbody", {}, n.sources.map(s => h("tr", {}, h("td", {}, s.source_key), h("td", { class: "n" }, String(s.scopes)), h("td", {}, when(s.checked_at)),
        h("td", {}, when(s.imported_at)),
        h("td", {}, [s.imported ? T.newIn(s.imported) : "", s.unchanged ? T.same(s.unchanged) : "", s.failed ? T.bad(s.failed) : ""].filter(Boolean).join(", "),
          s.why ? h("div", { class: "quiet" }, s.why) : "")))))];
}

function kartverketPart(k) {
  return [h("p", { class: "quiet" }, T.kvLead, " ", `${T.workedOut} ${when(k.worked_out_at)}.`),
    ...Object.entries(k.seasons).flatMap(([season, s]) => [
      h("h3", {}, `${T.season[season] || season}: ${T.nChanges(s.changes, s.route_numbers)}`),
      h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, T.kind), h("th", {}, T.many))),
        h("tbody", {}, Object.entries(s.kinds).map(([kind, n]) => h("tr", {}, h("td", {}, T.change[kind] || kind), h("td", { class: "n" }, String(n)))))),
      Object.keys(s.areas).length ? h("p", { class: "quiet" }, `${T.topAreas}: `, Object.entries(s.areas).map(([a, n]) => `${a} ${n}`).join(" · ")) : ""])];
}

function storagePart(s) {
  const f = s.files, kinds = f.disk ? [...new Set([...Object.keys(f.disk), ...Object.keys(f.in_bucket || {})])].sort() : [];
  return [h("dl", {},
      h("dt", {}, T.disk), h("dd", {}, T.freeOf(bytes(s.disk.free), bytes(s.disk.total))),
      h("dt", {}, T.database), h("dd", {}, bytes(s.database))),
    f.unreachable ? h("p", { class: "quiet" }, `${T.unreachable}: ${f.unreachable}`) : [
      f.bucket ? "" : h("p", { class: "quiet" }, T.noBucket),
      f.waiting ? h("p", {}, T.waitingUp(f.waiting)) : "",
      h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, T.kindOf), h("th", {}, T.onDisk), f.in_bucket ? h("th", {}, T.inBucket(f.bucket)) : "")),
        h("tbody", {}, kinds.map(k => h("tr", {}, h("td", {}, k),
          h("td", {}, f.disk[k] ? `${f.disk[k].files} · ${bytes(f.disk[k].bytes)}` : "–"),
          f.in_bucket ? h("td", {}, f.in_bucket[k] ? `${f.in_bucket[k].files} · ${bytes(f.in_bucket[k].bytes)}` : "–") : ""))))]];
}

let days = 14;
const changesBox = h("div", {});
async function showChanges() {
  changesBox.replaceChildren(h("p", { class: "quiet" }, T.loading));
  try { changesBox.replaceChildren(changesTable(await ask(`/changes?days=${days}`))); }
  catch (err) { changesBox.replaceChildren(h("p", { class: "quiet" }, err.message)); }
}

document.querySelector(".lead").textContent = T.lead;
(async () => {
  get("auth/me").then(me => personMenu(me, document.getElementById("person"))).catch(() => {});
  try {
    const [a, reported] = await Promise.all([ask(""), ask("/reported")]);
    const pick = h("select", { class: "days", onchange: e => { days = Number(e.target.value); showChanges(); } },
      [7, 14, 30, 90].map(n => { const o = h("option", { value: String(n) }, T.days(n)); if (n === days) o.selected = true; return o; }));
    out.replaceChildren(
      h("p", { class: "quiet" }, T.changedHow, " ", h("code", {}, "stiflyt2 access …")),
      h("h2", {}, T.people), peopleTable(a),
      h("h2", {}, T.nightly), part("/nightly", nightlyPart),
      h("h2", {}, T.kartverket), part("/kartverket", kartverketPart),
      h("h2", {}, T.storage), part("/storage", storagePart),
      h("h2", {}, T.changed, pick), changesBox,
      h("h2", {}, T.reported), h("p", { class: "quiet" }, T.reportedLead), reportedTable(reported),
      h("h2", {}, T.roles), rolesTable(a),
      h("h2", {}, T.features), featuresTable(a));
    showChanges();
  } catch (err) { out.replaceChildren(h("p", { class: "quiet" }, err.message)); }
})();
