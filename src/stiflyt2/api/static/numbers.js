// Every route number of the country (/rutenumre): what has each, chosen among by words, area, association and state, and
// taken out as an Excel list. What is asked for is in the address, so that it can be sent to somebody. For everybody let in.
"use strict";
translatePage();
const out = document.getElementById("numbers"), FIRST = 300;
const STATES = { "in use": tx("In use"), discontinued: tx("Discontinued"), unpublished: tx("Not published"), sketch: tx("A sketch"), withdrawn: tx("Withdrawn"),
  before: tx("An earlier number"), "kept back": tx("Kept back"), turrutebasen: tx("Only in Turrutebasen") };
const LOOKS = { broken: tx("The line hangs together wrongly"), noted: tx("Something in it is noted as in doubt"), new: tx("Nobody has gone through it") };
const SEASON_WORD = { summer: tx("Summer"), winter: tx("Winter") };
const asked = Object.fromEntries(["q", "area", "who", "state", "season", "done", "unnamed", "look", "order"].map(k => [k, new URLSearchParams(location.search).get(k) || ""]));
if (!location.search) asked.state = "in use";
const params = more => new URLSearchParams([...Object.entries(asked).filter(([, v]) => v), ...Object.entries(more || {})]);
let seq = 0, limit = FIRST;
const table = el("div", {}), said = el("p", { id: "said", role: "status" }), xlsx = el("a", { class: "btn main", id: "xlsx" }, tx("Download as Excel"));
const choice = (key, label, options) => el("label", {}, label, el("select", { onchange: e => { asked[key] = e.target.value; limit = FIRST; ask(); } },
  el("option", { value: "" }, tx("All")), ...options.map(([v, w]) => el("option", { value: v, selected: v === asked[key] }, w))));

function form(C) {
  let waiting = null;
  const words = el("input", { type: "search", value: asked.q, placeholder: tx("Number, name, place or association"), "aria-label": tx("Search the route numbers"),
    oninput: e => { asked.q = e.target.value; limit = FIRST; clearTimeout(waiting); waiting = setTimeout(ask, 250); } });
  return el("form", { class: "ask", onsubmit: e => { e.preventDefault(); ask(); } }, el("label", { class: "wide" }, tx("Search"), words),
    choice("area", tx("Area"), C.areas.map(a => [a.area, a.name ? `${a.area} – ${a.name}` : a.area])),
    choice("who", tx("Looked after by"), C.who.map(w => [w, w])),
    choice("state", tx("State"), Object.entries(C.states).map(([s, n]) => [s, `${STATES[s]} (${n})`])),
    choice("season", tx("Season"), Object.entries(SEASON_WORD)),
    choice("done", tx("Gone through"), [["true", tx("Yes")], ["false", tx("No")]]),
    choice("unnamed", tx("From and to"), [["true", tx("One is missing")], ["false", tx("Both are there")]]),
    choice("look", tx("The line"), [["any", tx("Has to be confirmed")], ...Object.entries(LOOKS)]),
    el("label", {}, tx("Order"), el("select", { id: "order", onchange: e => { asked.order = e.target.value; limit = FIRST; ask(); } },
      el("option", { value: "" }, tx("By number")), el("option", { value: "look", selected: asked.order === "look" }, tx("What has to be confirmed first")))));
}
function row(r) {
  const code = r.open ? el("a", { href: `/?${new URLSearchParams({ area: r.open.slice(0, 3).toLowerCase(), route: r.open, season: r.season })}`, title: tx("Open it on the front page") }, r.code) : r.code;
  const between = r.unnamed && (r.from || r.to) ? `${r.from || "?"} – ${r.to || "?"}` : [r.from, r.to].filter(Boolean).join(" – ");
  return el("tr", { class: r.state === "in use" ? "" : "aside" }, el("td", { class: "code" }, code),
    el("td", {}, r.name || between || el("span", { class: "quiet" }, tx("no name")), r.name && between && r.name.replace(/[^\p{L}]/gu, "") !== between.replace(/[^\p{L}]/gu, "") ? el("div", { class: "quiet" }, between) : ""),
    el("td", { class: "n" }, r.metres ? km(r.metres / 1000) : ""), el("td", {}, r.who.join(", ")),
    el("td", {}, STATES[r.state], r.done ? ` · ${tx("gone through")}` : "", r.season === "winter" ? ` · ${SEASON_WORD.winter}` : "", r.look ? el("div", { class: `look ${r.look}` }, r.doubt || LOOKS[r.look]) : "", r.note ? el("div", { class: "quiet" }, r.note) : ""),
    el("td", {}, r.utno ? el("a", { href: `https://ut.no/rutebeskrivelse/${r.utno}`, target: "_blank", rel: "noopener" }, "UT.no") : ""));
}
async function ask() {
  const mine = ++seq;
  history.replaceState(null, "", `/rutenumre?${params()}`);
  xlsx.href = new URL(`numbers.xlsx?${params({ lang: TEXTS ? "nb" : "en" })}`, API).href;
  let got;
  try { got = await get("numbers", { ...Object.fromEntries(params()), limit }); }
  catch (err) { if (mine === seq) table.replaceChildren(el("p", { class: "error" }, err.message)); return null; }
  if (mine !== seq) return null;
  said.replaceChildren(el("strong", {}, many(got.count, "number", "numbers")), got.metres ? `, ${km(got.metres / 1000)} ${tx("in use")}` : "",
    got.next ? el("span", {}, ". ", tx`The next free number is ${got.next}.`) : ".");
  table.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, ...[tx("Number"), tx("Name, and from where to where"), tx("Km"), tx("Looked after by"), tx("State"), ""].map(h => el("th", {}, h)))),
      el("tbody", {}, ...got.rows.map(row))),
    got.count > got.rows.length ? el("p", {}, tx`The first ${got.rows.length} are shown. `, el("button", { class: "btn", type: "button", onclick: () => { limit = 5000; ask(); } }, tx("Show them all"))) : "");
  return got;
}
(async () => {
  get("auth/me").then(who => personMenu(who, document.getElementById("person"))).catch(() => {});
  const got = await ask();
  if (!got) { out.replaceChildren(table); return; }
  out.replaceChildren(form(got.choices), el("div", { class: "result" }, said, xlsx), table,
    el("p", { class: "quiet" }, tx("A number is given once: not one a route of ours has or had, nor one Turrutebasen has for another line. A new number, or one to be kept back, is for the route responsible.")));
})();
