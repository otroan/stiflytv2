// About Stiflyt (/om): what is running, who made it, the sources and their licences, and what it runs on.
// One page for both languages: its words are English, put into the language chosen (lang/nb.js), as the other pages'.
// What a source is used for, as the server says it: in the language chosen (each listed so that the table has it).
const usedFor = w => ({
  "the hiking routes as Kartverket has them": tx("the hiking routes as Kartverket has them"), "the mapped paths": tx("the mapped paths"),
  "the roads": tx("the roads"), "the place names": tx("the place names"), "the properties": tx("the properties"),
  "the heritage sites": tx("the heritage sites"), "paths between routes, for planning a walk; never traced": tx("paths between routes, for planning a walk; never traced"),
  "the map underneath": tx("the map underneath"), "heights along the routes": tx("heights along the routes") })[w] || w;
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== "") e.append(k);
  return e;
};
const day = s => s ? new Date(s).toLocaleDateString(DATES, { day: "numeric", month: "short", year: "numeric" }) : "";
const when = s => s ? new Date(s).toLocaleString(DATES, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "";
const out = document.getElementById("about");

translatePage();
fetch("/api/v1/about", { headers: { Accept: "application/json" } }).then(async r => {
  if (!r.ok) { out.replaceChildren(h("p", { class: "quiet" }, tx("Sign in to see what is running."))); return; }
  const a = await r.json();
  const b = a.build;
  const pkgs = a.packages || [];
  out.replaceChildren(
    h("dl", {},
      h("dt", {}, tx("Version")), h("dd", {}, a.version || tx("unknown")),
      h("dt", {}, tx("Built from")), h("dd", {}, b ? [h("a", { href: `${a.source}/commit/${b.commit}` }, b.commit), ` · ${when(b.date)} · `, h("span", { class: "quiet" }, b.subject),
                                              b.uncommitted_files ? h("span", { class: "quiet" }, tx` (with ${b.uncommitted_files} changed files not yet in git)`) : ""] : tx("unknown")),
      h("dt", {}, tx("Running since")), h("dd", {}, when(a.running_since)),
      h("dt", {}, tx("Made by")), h("dd", {}, a.made_by || "DNT"),
      h("dt", {}, tx("Programmed with")), h("dd", {}, a.made_with),
      h("dt", {}, tx("The source code")), h("dd", {}, h("a", { href: a.source }, a.source.replace("https://", "")), ` · ${a.licence} ${tx("licence")}`)),
    h("h2", {}, tx("Sources and licences")),
    h("p", {}, tx("The map is made from these. The routes are DNT's, corrected and joined up here; the sources are theirs who made them.")),
    h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, tx("Source")), h("th", {}, tx("From")), h("th", {}, tx("Used for")), h("th", {}, tx("Licence")), h("th", {}, tx("Fetched")))),
      h("tbody", {}, a.sources.map(s => h("tr", {}, h("td", {}, s.name), h("td", {}, s.by), h("td", {}, usedFor(s.what)), h("td", {}, s.licence), h("td", {}, day(s.built_at)))))),
    h("h2", {}, tx("What it runs on")),
    h("dl", {},
      h("dt", {}, tx("Database")), h("dd", {}, `PostgreSQL ${a.database.postgresql} · PostGIS ${a.database.postgis} · GEOS ${a.database.geos} · PROJ ${a.database.proj}`),
      h("dt", {}, "Python"), h("dd", {}, a.python),
      h("dt", {}, tx("In the browser")), h("dd", {}, (a.in_the_browser || []).map(p => `${p.name} ${p.version}`).join(" · ") || "–")),
    h("h3", {}, tx("Packages Stiflyt uses itself")),
    h("p", { class: "pkgs" }, pkgs.filter(p => p.direct).map(p => h("span", {}, `${p.name} ${p.version}`))),
    h("details", {}, h("summary", {}, tx`All installed packages (${pkgs.length})`), h("p", { class: "pkgs" }, pkgs.map(p => h("span", {}, `${p.name} ${p.version}`)))));
}).catch(() => out.replaceChildren(h("p", { class: "quiet" }, tx("Sign in to see what is running."))));
