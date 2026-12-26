// Admin (/admin): who is let in, as what, and what has been changed; and what people and assistants have said is
// missing. For one who has the feature `admin`, who may also add people, change their role and features and limits,
// and take them off the list (M8; each change through a function of the database's owner that checks the one asking).
// What the roles are a bundle of, and how a feature stands as a whole, are changed from the command line.
// One page for both languages: its words are English, put into the language chosen (lang/nb.js), as the other pages'.
const T = {
  loading: tx("Loading…"),
  refused: tx("This page is for one who has the feature admin. Ask whoever runs Stiflyt for it."),
  failed: tx("No answer from the server"),
  changedHow: tx("What the roles are a bundle of, and how a feature stands as a whole, are changed from the command line on the server:"),
  edit: tx("Change"),
  close: tx("Close"),
  save: tx("Save"),
  add: tx("Add a person"),
  email: tx("E-mail (the one they sign in with)"),
  addIt: tx("Add"),
  asRole: tx("as the role says"),
  isGiven: tx("given"),
  isDenied: tx("taken from them"),
  featuresOf: tx("Features beyond the role"),
  limitAreas: tx("May change only in the areas (e.g. bre, jot)"),
  limitAssoc: tx("and only the routes of the associations (one a line)"),
  limitSave: tx("Save the limit"),
  noLimit: tx("Empty: no limit."),
  takeOff: tx("Take off the list"),
  own: tx("Your own access is changed by another with admin."),
  done: tx("Saved."),
  accessChanges: tx("Changes to who is let in"),
  by: tx("By"),
  whom: tx("Whom"),
  whatChanged: tx("What"),
  people: tx("People let in"),
  name: tx("Name"),
  role: tx("Role"),
  more: tx("Beyond the role"),
  mayChange: tx("May change"),
  seen: tx("Last here"),
  changes: tx("Changes"),
  last: tx("Last change"),
  helpers: tx("Assistants and tokens"),
  all: tx("all"),
  never: tx("never"),
  inAreas: tx("the areas"),
  ofAssoc: tx("the routes of"),
  roles: tx("Roles"),
  features: tx("Features"),
  about: tx("About"),
  count: tx("Number of people"),
  key: tx("Feature"),
  what: tx("Lets one"),
  state: tx("Stands"),
  inRoles: tx("In the roles"),
  given: tx("Given to"),
  denied: tx("Taken from"),
  changed: tx("What has been changed"),
  day: tx("Day"),
  who: tx("Who"),
  how: tx("How"),
  kinds: tx("What"),
  routes: tx("Routes"),
  lead: tx("Who is let in, as what, and what has been changed."),
  reported: tx("Reported by people and assistants"),
  reportedLead: tx("What people and assistants have said is missing or wrong in the tool, and nobody has looked at yet."),
  times: tx("Times"),
  latest: tx("Latest"),
  said: tx("What was said"),
  none: tx("Nothing."),
  token: tx("token"),
  since: tx("since"),
  nothing: tx("nothing: looks only"),
  everywhere: tx("everywhere"),
  nightly: tx("The nightly refresh"),
  checked: tx("The sources last checked"),
  copied: tx("Latest copy of the routes and places"),
  warnings: tx("To look at"),
  allWell: tx("Nothing to warn of."),
  source: tx("Source"),
  scopes: tx("Parts"),
  lastChecked: tx("Last checked"),
  lastIn: tx("Last brought in"),
  lastNight: tx("Last night"),
  kartverket: tx("Waiting at Kartverket"),
  kvLead: tx("What Kartverket is to be asked to change in Turrutebasen, for it to say what our routes say. Worked out from Turrutebasen as last fetched."),
  working: tx("Being worked out: it takes about a minute …"),
  workedOut: tx("Worked out"),
  kind: tx("Kind of change"),
  many: tx("How many"),
  topAreas: tx("The areas with most"),
  storage: tx("Disk and bucket"),
  disk: tx("The disk"),
  database: tx("The database"),
  files: tx("Files"),
  onDisk: tx("On the disk"),
  noBucket: tx("No bucket is set up"),
  unreachable: tx("The bucket could not be reached"),
  kindOf: tx("What"),
  sizeOf: tx("Size"),
  filesN: tx("Files"),
  takeOffAsk: n => tx`Take ${n} off the list? Their tokens stop working. What they changed stays under their name.`,
  n30: (n, all) => tx`${n} in the last 30 days, ${all} in all`,
  places: n => many(n, "place", "places"),
  andMore: n => tx` and ${n} more`,
  days: n => tx`last ${n} days`,
  copies: n => many(n, "copy", "copies"),
  newIn: n => tx`${n} new`,
  same: n => tx`${n} unchanged`,
  bad: n => tx`${n} failed`,
  nChanges: (n, r) => tx`${n} changes, ${r} route numbers`,
  freeOf: (f, t) => tx`${f} free of ${t}`,
  inBucket: n => tx`In the bucket (${n})`,
  waitingUp: n => tx`${n} waiting to go to the bucket`,
  changeWhat: { "person": tx("listed or changed"), "removed": tx("taken off the list"), "feature": tx("feature"), "limit": tx("limit") },
  states: { "off": tx("off"), "given": tx("for those given it"), "all": tx("for everybody") },
  through: { "map": tx("the map"), "viewer": tx("the map"), "mcp": tx("assistant"), "api": tx("script") },
  may: { "routes": tx("routes, lines and places"), "routes_said": tx("what is said of routes and places (not their lines)"), "signs": tx("signs"), "issues": tx("issues"), "reports": tx("inspections and work parties"), "photos": tx("photos"), "tracks": tx("tracks") },
  season: { "summer": tx("Summer (foot routes)"), "winter": tx("Winter (ski trails)") },
  change: { "geometry": tx("geometry"), "attributes": tx("attributes"), "delete": tx("delete"), "remove from route": tx("remove from route"), "add to route": tx("add to route"), "new segment": tx("new segment"), "route attribute": tx("route attribute"), "route name": tx("route name"), "route code": tx("route code") },
  type: { "route.reviewed": tx("marked done"), "route.reopened": tx("not done after all"), "route.end_moved": tx("end moved"), "route.updated": tx("name or code changed"), "route.manual": tx("put on the manual list"), "route.manual_off": tx("taken off the manual list"), "route.retired": tx("withdrawn"), "route.made": tx("made"), "route.laid_out": tx("laid out"), "undone": tx("undone"), "place.adopted": tx("place made"), "place.updated": tx("place changed"), "place.reviewed": tx("place looked at"), "route.in_the_book": tx("the book's text"), "route.leg_removed": tx("stretch taken out"), "route.sketched": tx("sketch"), "route.discontinued": tx("discontinued"), "route.unpublished": tx("not to be published"), "edge.laid_beside": tx("laid on a mapped path"), "route.laid_beside": tx("route laid on mapped paths"), "edge.split": tx("stretch divided"), "edge.taken_away": tx("stretch taken away"), "edge.changed": tx("stretch changed"), "route.stretch_maintainers": tx("who maintains a stretch"), "route.stretch_added": tx("stretch added"), "node.moved": tx("junction moved"), "route.described": tx("described"), "edge.snapped": tx("stretch put on a path"), "route.on_utno": tx("its page on UT.no"), "route.maintainers_changed": tx("maintainer changed"), "place.access_point_removed": tx("arrival point taken away"), "route.code_changed": tx("number changed"), "node.merged": tx("junctions made one"), "route.renamed": tx("renamed"), "route.laid_out_again": tx("laid out again"), "place.retired": tx("place taken away"), "route.crossing_added": tx("crossing added"), "place.access_point_added": tx("arrival point added"), "edge.redrawn": tx("stretch drawn anew"), "place.kind_changed": tx("kind of place changed"), "route.piece_added": tx("piece added"), "route.joined_into": tx("joined into another"), "route.number_overridden": tx("number overridden"), "place.renamed": tx("place renamed"), "route.taken_up_again": tx("in use again"), "place.merged": tx("places made one"), "route.made_from": tx("made from a candidate"), "edge.bent": tx("stretch bent"), "route.leads_on": tx("leads on"), "redone": tx("redone"), "route.grading_changed": tx("grading changed"), "edge.split_at": tx("stretch divided") },
};
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== "") e.append(k);
  return e;
};
const LOCALE = DATES;
const day = s => s ? new Date(s.length === 10 ? `${s}T12:00:00` : s).toLocaleDateString(LOCALE, { weekday: "short", day: "numeric", month: "short" }) : "";
const when = s => s ? new Date(s).toLocaleString(LOCALE, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : T.never;
const tags = (list, cls = "") => list.map(x => h("span", { class: `tag ${cls}`.trim() }, x));
const out = document.getElementById("admin");
const ask = path => fetch(`/api/v1/admin${path}`, { headers: { Accept: "application/json" } }).then(async r => {
  if (r.status === 401 || r.status === 403) throw Object.assign(new Error(T.refused), { refused: true });
  if (!r.ok) throw new Error(`${T.failed} (${r.status})`);
  return r.json();
});

let me = null, editing = null, lastSaid = null;      // who one is; the person being changed; what the last change said
function peopleTable(a) {
  return h("table", {}, h("thead", {}, h("tr", {}, [T.name, T.role, T.more, T.mayChange, T.seen, T.changes, T.helpers, ""].map(t => h("th", {}, t)))),
    h("tbody", {}, !a.people.length ? h("tr", {}, h("td", { colspan: "8", class: "quiet" }, T.none)) : a.people.flatMap(p => [h("tr", {},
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
                   ...p.tokens.map(t => h("div", {}, `${T.token} (${T.through[t.through] || t.through}): ${t.label}`, h("span", { class: "quiet" }, ` · ${when(t.last_used_at)}`)))]),
      h("td", {}, h("button", { class: "btn quiet", type: "button", onclick: () => { editing = editing === p.email ? null : p.email; lastSaid = null; draw(a); } },
        editing === p.email ? T.close : T.edit))),
      editing === p.email ? h("tr", { class: "editing" }, h("td", { colspan: "8" }, personForm(a, p))) : null].filter(Boolean))));
}
// Changing one person: name and role, the features beyond the role, the limit, off the list. One's own is for another.
function personForm(a, p) {
  if (me && me.email === p.email) return h("p", { class: "quiet" }, T.own);
  const said = h("div", { class: "said", role: "status" }, lastSaid || "");
  const name = h("input", { type: "text", value: p.name, maxlength: "120" });
  const role = h("select", {}, a.roles.map(r => { const o = h("option", { value: r.name }, r.name); if (r.name === p.role) o.selected = true; return o; }));
  const own = Object.fromEntries([...p.given.map(f => [f, true]), ...p.denied.map(f => [f, false])]);
  const feature = f => {
    const pick = h("select", { onchange: e => change(`/people/${encodeURIComponent(p.email)}/features/${encodeURIComponent(f.key)}`, "PUT",
        { given: e.target.value === "" ? null : e.target.value === "yes" }) },
      [["", T.asRole], ["yes", T.isGiven], ["no", T.isDenied]].map(([v, w]) => { const o = h("option", { value: v }, w);
        if ((own[f.key] === undefined && v === "") || (own[f.key] === true && v === "yes") || (own[f.key] === false && v === "no")) o.selected = true; return o; }));
    return h("label", { class: "feature-pick" }, h("span", {}, f.key), pick);
  };
  const areas = h("input", { type: "text", value: (p.may_areas || []).join(", "), placeholder: "bre, jot" });
  const assoc = h("textarea", { rows: "2" }, (p.may_maintainers || []).join("\n"));
  return h("div", { class: "person-form" },
    h("div", { class: "row" }, h("label", {}, T.name, name), h("label", {}, T.role, role),
      h("button", { class: "btn main", type: "button", onclick: () => change(`/people/${encodeURIComponent(p.email)}`, "PATCH", { name: name.value.trim(), role: role.value }) }, T.save)),
    h("h3", {}, T.featuresOf), h("div", { class: "features" }, a.features.map(feature)),
    h("div", { class: "row" }, h("label", {}, T.limitAreas, areas), h("label", {}, T.limitAssoc, assoc),
      h("button", { class: "btn", type: "button", onclick: () => change(`/people/${encodeURIComponent(p.email)}/limit`, "PUT",
        { areas: areas.value.split(/[,\s]+/).filter(Boolean), maintainers: assoc.value.split("\n").map(x => x.trim()).filter(Boolean) }) }, T.limitSave)),
    h("div", { class: "quiet" }, T.noLimit),
    h("div", { class: "row" }, h("button", { class: "btn quiet", type: "button", onclick: () => { if (confirm(T.takeOffAsk(p.name))) change(`/people/${encodeURIComponent(p.email)}`, "DELETE"); } }, T.takeOff)),
    said);
}
async function change(path, method, body) {
  try { await send(method, `admin${path}`, body); lastSaid = T.done; }
  catch (err) { lastSaid = err.message; }
  try { const a = await ask(""); if (!a.people.some(x => x.email === editing)) editing = null; draw(a); showAccessChanges(); } catch (err) { lastSaid = err.message; }
}
function addForm(a) {
  const email = h("input", { type: "email", placeholder: "navn@example.org", size: "28" }), name = h("input", { type: "text", maxlength: "120" });
  const role = h("select", {}, a.roles.map(r => h("option", { value: r.name }, r.name)));
  const said = h("span", { class: "said", role: "status" });
  return h("details", { class: "add-person" }, h("summary", {}, T.add),
    h("div", { class: "row" }, h("label", {}, T.email, email), h("label", {}, T.name, name), h("label", {}, T.role, role),
      h("button", { class: "btn main", type: "button", onclick: async () => {
        try { await send("POST", "admin/people", { email: email.value.trim(), name: name.value.trim(), role: role.value }); draw(await ask("")); showAccessChanges(); }
        catch (err) { said.textContent = err.message; } } }, T.addIt), said));
}
const accessBox = h("div", {});
async function showAccessChanges() {
  try {
    const rows = await ask("/access-changes");
    accessBox.replaceChildren(!rows.length ? h("p", { class: "quiet" }, T.none) : h("table", {},
      h("thead", {}, h("tr", {}, [T.day, T.by, T.whom, T.whatChanged].map(t => h("th", {}, t)))),
      h("tbody", {}, rows.map(r => h("tr", {}, h("td", {}, when(r.at)), h("td", {}, r.by_name), h("td", {}, r.name),
        h("td", {}, `${T.changeWhat[r.what] || r.what}${r.what === "feature" ? `: ${r.said.feature} ${r.said.given === null ? T.asRole : r.said.given ? T.isGiven : T.isDenied}`
          : r.what === "person" ? `: ${r.said.role}` : r.what === "limit" ? `: ${[...(r.said.areas || []), ...(r.said.maintainers || [])].join(", ") || "–"}` : ""}`))))));
  } catch (err) { accessBox.replaceChildren(h("p", { class: "quiet" }, err.message)); }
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
// The people: who is let in, with a way to add one and to change each.
const peopleBox = h("div", {});
function draw(a) { peopleBox.replaceChildren(addForm(a), peopleTable(a)); }
async function showChanges() {
  changesBox.replaceChildren(h("p", { class: "quiet" }, T.loading));
  try { changesBox.replaceChildren(changesTable(await ask(`/changes?days=${days}`))); }
  catch (err) { changesBox.replaceChildren(h("p", { class: "quiet" }, err.message)); }
}

translatePage();
document.querySelector(".lead").textContent = T.lead;
(async () => {
  get("auth/me").then(who => { me = who; personMenu(who, document.getElementById("person")); }).catch(() => {});
  try {
    const [a, reported] = await Promise.all([ask(""), ask("/reported")]);
    draw(a);
    const pick = h("select", { class: "days", onchange: e => { days = Number(e.target.value); showChanges(); } },
      [7, 14, 30, 90].map(n => { const o = h("option", { value: String(n) }, T.days(n)); if (n === days) o.selected = true; return o; }));
    out.replaceChildren(
      h("p", { class: "quiet" }, T.changedHow, " ", h("code", {}, "stiflyt2 access …")),
      h("h2", {}, T.people), peopleBox,
      h("h2", {}, T.nightly), part("/nightly", nightlyPart),
      h("h2", {}, T.kartverket), part("/kartverket", kartverketPart),
      h("h2", {}, T.storage), part("/storage", storagePart),
      h("h2", {}, T.changed, pick), changesBox,
      h("h2", {}, T.reported), h("p", { class: "quiet" }, T.reportedLead), reportedTable(reported),
      h("h2", {}, T.accessChanges), accessBox,
      h("h2", {}, T.roles), rolesTable(a),
      h("h2", {}, T.features), featuresTable(a));
    showChanges();
    showAccessChanges();
  } catch (err) { out.replaceChildren(h("p", { class: "quiet" }, err.message)); }
})();
