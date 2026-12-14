// About Stiflyt (/om): what is running, who made it, the sources and their licences, and what it runs on.
// The page is the same in both languages; the words are picked by the page's own language.
const NB = document.documentElement.lang === "nb";
const T = NB ? {
  loading: "Henter…", signin: "Logg inn for å se hva som kjører.", version: "Versjon", build: "Bygget fra", running: "Kjører siden",
  unknown: "ukjent", made: "Laget av", madeWith: "Programmert med", code: "Kildekoden", licence: "lisens",
  sources: "Kilder og lisenser", sourcesLead: "Kartet er laget av disse. Rutene er DNTs, rettet og satt sammen her; kildene er de som har laget dem.",
  name: "Kilde", by: "Fra", what: "Brukes til", lic: "Lisens", built: "Hentet",
  runsOn: "Hva det kjører på", database: "Database", browser: "I nettleseren", python: "Python",
  direct: "Pakker Stiflyt bruker selv", all: n => `Alle installerte pakker (${n})`, uncommitted: n => ` (med ${n} endrede filer som ikke var lagret i git)`,
  what: {
    "the hiking routes as Kartverket has them": "turrutene slik Kartverket har dem",
    "the mapped paths": "de kartlagte stiene", "the roads": "veiene", "the place names": "stedsnavnene",
    "the properties": "eiendommene", "the heritage sites": "kulturminnene",
    "paths between routes, for planning a walk; never traced": "stier mellom rutene når en tur planlegges; tegnes aldri av",
    "the map underneath": "kartet under", "heights along the routes": "høyder langs rutene" },
} : {
  loading: "Loading…", signin: "Sign in to see what is running.", version: "Version", build: "Built from", running: "Running since",
  unknown: "unknown", made: "Made by", madeWith: "Programmed with", code: "The source code", licence: "licence",
  sources: "Sources and licences", sourcesLead: "The map is made from these. The routes are DNT's, corrected and joined up here; the sources are theirs who made them.",
  name: "Source", by: "From", what: "Used for", lic: "Licence", built: "Fetched",
  runsOn: "What it runs on", database: "Database", browser: "In the browser", python: "Python",
  direct: "Packages Stiflyt uses itself", all: n => `All installed packages (${n})`, uncommitted: n => ` (with ${n} changed files not yet in git)`,
  what: {},
};
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== "") e.append(k);
  return e;
};
const day = s => s ? new Date(s).toLocaleDateString(NB ? "nb-NO" : "en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
const when = s => s ? new Date(s).toLocaleString(NB ? "nb-NO" : "en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "";
const out = document.getElementById("about");

fetch("/api/v1/about", { headers: { Accept: "application/json" } }).then(async r => {
  if (!r.ok) { out.replaceChildren(h("p", { class: "quiet" }, T.signin)); return; }
  const a = await r.json();
  const b = a.build;
  const pkgs = a.packages || [];
  out.replaceChildren(
    h("dl", {},
      h("dt", {}, T.version), h("dd", {}, a.version || T.unknown),
      h("dt", {}, T.build), h("dd", {}, b ? [h("a", { href: `${a.source}/commit/${b.commit}` }, b.commit), ` · ${when(b.date)} · `, h("span", { class: "quiet" }, b.subject),
                                              b.uncommitted_files ? h("span", { class: "quiet" }, T.uncommitted(b.uncommitted_files)) : ""] : T.unknown),
      h("dt", {}, T.running), h("dd", {}, when(a.running_since)),
      h("dt", {}, T.made), h("dd", {}, a.made_by || "DNT"),
      h("dt", {}, T.madeWith), h("dd", {}, a.made_with),
      h("dt", {}, T.code), h("dd", {}, h("a", { href: a.source }, a.source.replace("https://", "")), ` · ${a.licence} ${T.licence}`)),
    h("h2", {}, T.sources),
    h("p", {}, T.sourcesLead),
    h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, T.name), h("th", {}, T.by), h("th", {}, T.what), h("th", {}, T.lic), h("th", {}, T.built))),
      h("tbody", {}, a.sources.map(s => h("tr", {}, h("td", {}, s.name), h("td", {}, s.by), h("td", {}, T.what[s.what] || s.what), h("td", {}, s.licence), h("td", {}, day(s.built_at)))))),
    h("h2", {}, T.runsOn),
    h("dl", {},
      h("dt", {}, T.database), h("dd", {}, `PostgreSQL ${a.database.postgresql} · PostGIS ${a.database.postgis} · GEOS ${a.database.geos} · PROJ ${a.database.proj}`),
      h("dt", {}, T.python), h("dd", {}, a.python),
      h("dt", {}, T.browser), h("dd", {}, (a.in_the_browser || []).map(p => `${p.name} ${p.version}`).join(" · ") || "–")),
    h("h3", {}, T.direct),
    h("p", { class: "pkgs" }, pkgs.filter(p => p.direct).map(p => h("span", {}, `${p.name} ${p.version}`))),
    h("details", {}, h("summary", {}, T.all(pkgs.length)), h("p", { class: "pkgs" }, pkgs.map(p => h("span", {}, `${p.name} ${p.version}`)))));
}).catch(() => out.replaceChildren(h("p", { class: "quiet" }, T.signin)));
