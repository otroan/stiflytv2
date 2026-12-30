// The signs a person says in a trail network (/nett; `ops/netsigns.py`): the places they stand at, what each points to, and
// what is to be made. Shown to all who see the network; changed by one with `network-signs`. The map, the lists and what is
// chosen are the page's own (networks.js), which this is a part of.
"use strict";
let signDraft = null;       // the sign being written: { own, id, lines: [{ place, text, km }], direction, two_sided, state }
let spotFor = null;         // what the next click in the map says: { what: "new" | "post" | "at", own }
const ARROW_OF = { "høyre": "→", "venstre": "←", "begge": "↔", "ingen": "" };
const STATES = { ok: tx("Hangs there, and is in order"), renew: tx("To be renewed"), remove: tx("To be taken down"), new: tx("Not up yet"), unknown: tx("Not known") };
const kmSaid = v => v === null || v === undefined ? "" : v.toLocaleString(NUMBERS);
const lineSaid = l => [l.text, kmSaid(l.km)].filter(Boolean).join(" ");
const places = () => hung.places.filter(p => !p.no_place).sort((a, b) => a.name.localeCompare(b.name, "nb"));
const netUrl = rest => `networks/${net.id}/${rest}`;

// A sign as it is to be. The board is drawn as those of the sign database are (`board`).
function ownBoard(g) {
  const bad = g.state === "renew" || g.state === "remove", left = g.direction === "venstre";
  return el("div", { class: "board" + (left ? " left" : "") + (bad ? " worn" : "") },
    el("div", { class: "face" }, el("span", { class: "arrow", title: g.direction || "" }, `${ARROW_OF[g.direction] ?? ""}${g.unsure || !g.direction ? "?" : ""}`),
      el("div", { class: "lines" }, ...g.lines.map(l => el("div", {}, el("span", {}, l.text), el("span", {}, kmSaid(l.km)))))),
    el("div", { class: "quiet" }, [STATES[g.state], g.two_sided ? tx("two-sided") : "", g.direction === "ingen" ? tx("at the top") : "", g.number ? tx`No. ${g.number}` : "",
      g.checked ? tx`checked ${day(g.checked)}` : ""].filter(Boolean).join(" · ")));
}
function signSays(g) {
  const says = [];
  if (g.to_order) says.push(tx("On the order."));
  if (g.ordered) says.push(g.ordered.up ? tx`Ordered in order ${g.ordered.order}, and up.` : tx`In order ${g.ordered.order}, not up yet.`);
  if (g.ordered && g.ordered.changed) says.push(tx("It says something else now than when it was ordered."));
  if (g.differs) says.push(tx`What hangs there says: ${g.hangs.map(lineSaid).join(" · ")}`);
  for (const l of g.lines) if (l.other_way) says.push(tx`${l.text} is another way than the first line.`);
  if (g.points && g.arrow_by_hand && ["venstre", "høyre"].includes(g.direction) && g.points !== g.direction) says.push(tx("By the map the arrow would point the other way: look where the post stands."));
  return says.length ? el("ul", { class: "odd" }, ...says.map(s => el("li", {}, s))) : "";
}
const btn = (words, onclick, cls = "") => el("button", { type: "button", class: `btn ${cls}`, onclick }, words);
const change = (method, rest, body, own) => said(() => send(method, netUrl(rest), body), own);

function ownBox(s, close) {
  const may = mayChange(), open = signDraft && signDraft.own === s.own;
  return el("div", { class: "chosen own" }, close, el("h2", {}, s.name),
    el("div", { class: "quiet" }, [many(s.signs.length, "sign", "signs"), s.post.verified ? tx`the post is verified by ${s.post.verified.by}` : s.post.assumed ? tx("where the post stands is assumed") : tx("the post is placed, not verified")].join(" · ")),
    el("div", { class: "place-error error", role: "alert" }),
    spotFor && spotFor.own === s.own ? el("p", {}, el("strong", {}, tx("Now click in the map…")), " ", btn(tx("Cancel"), () => { spotFor = null; draw(); })) : "",
    ...s.signs.flatMap(g => open && signDraft.id === g.id ? [signForm(s)] : [ownBoard(g), signSays(g),
      may && !open ? el("div", { class: "buttons" },
        btn(tx("Change"), () => { signDraft = { own: s.own, id: g.id, lines: g.lines.map(l => ({ place: l.place, text: l.place ? "" : l.text, km: l.by_hand ? l.km : null })), direction: g.arrow_by_hand ? g.direction : null, two_sided: g.two_sided, state: g.state }; draw(); }),
        g.state === "remove" ? "" : btn(g.to_order ? tx("Take off the order") : tx("To be made"), () => change("PATCH", `net-signs/${g.id}`, { to_order: !g.to_order }, s.own)),
        g.ordered && !g.ordered.up ? btn(tx("It is up"), () => change("POST", "up", { signs: [g.id] }, s.own)) : "",
        btn(tx("Looked at today"), () => change("PATCH", `net-signs/${g.id}`, { checked: localDay() }, s.own))) : ""]),
    open && !signDraft.id ? signForm(s) : "",
    !s.post.verified && s.signs.some(g => g.unsure) ? el("p", { class: "quiet" }, tx("An arrow with a question mark is worked out from where the post is taken to stand, and may point the wrong way.")) : "",
    may && !open ? el("div", {},
      !s.signs.length ? "" : s.post.verified ? btn(tx("Not verified after all"), () => change("PATCH", `sites/${s.own}`, { verified: false }, s.own))
        : btn(tx("Verified: the arrows are right"), () => change("PATCH", `sites/${s.own}`, { post: { lon: s.post.lon, lat: s.post.lat }, verified: true }, s.own)),
      ...s.could.map(c => el("div", { class: "could" }, el("div", { class: "quiet" }, tx("There is a way here with no sign. It could say:")), el("div", {}, c.lines.map(lineSaid).join(" · ")),
        btn(tx("Make it so"), () => change("POST", `sites/${s.own}/signs`, { lines: c.lines.map(l => ({ place: l.place })) }, s.own)))),
      btn(tx("A new sign"), () => { signDraft = { own: s.own, id: null, lines: [{ place: null, text: "", km: null }], direction: null, two_sided: false, state: "new" }; draw(); }),
      placeDetails(s)) : "",
    s.junction ? el("ul", {}, row(tx`The junction: ${called(junction(s.junction))}`, "", () => choose("junction", s.junction, true))) : "");
}
function placeDetails(s) {
  const name = el("input", { value: s.name, maxlength: 120, "aria-label": tx("The name of the place") }), back = el("textarea", { rows: 2, maxlength: 400, placeholder: s.name, "aria-label": tx("On the back of its signs") }, s.back_text || "");
  return el("details", {}, el("summary", {}, tx("The place itself")),
    el("label", {}, tx("The name of the place"), name), el("label", {}, tx("On the back of its signs"), back),
    el("div", { class: "buttons" }, btn(tx("Save"), () => change("PATCH", `sites/${s.own}`, { name: name.value, back_text: back.value }, s.own), "main"),
      btn(tx("Say where the post stands"), () => { spotFor = { what: "post", own: s.own }; draw(); }),
      s.post.assumed ? "" : btn(tx("Forget where the post stands"), () => change("PATCH", `sites/${s.own}`, { assumed: true }, s.own)),
      btn(tx("Move the place"), () => { spotFor = { what: "at", own: s.own }; draw(); }),
      btn(tx("Take the place away"), () => { if (confirm(tx`Take ${s.name} and its signs away? Signs from the sign database are shown as they were.`)) change("DELETE", `sites/${s.own}`); })));
}
function signForm(s) {
  const d = signDraft, again = () => draw(), list = places();
  const lineRow = (l, i) => el("div", { class: "line" },
    el("select", { "aria-label": tx`Line ${i + 1}: where to`, onchange: e => { l.place = e.target.value || null; if (l.place) { l.text = ""; } again(); } },
      el("option", { value: "" }, tx("Words of its own…")), ...list.map(p => el("option", { value: p.id, selected: p.id === l.place }, `${p.main ? "★ " : ""}${p.name}`))),
    l.place ? "" : el("input", { value: l.text, maxlength: 120, placeholder: tx("What it says"), "aria-label": tx`Line ${i + 1}: what it says`, oninput: e => { l.text = e.target.value; } }),
    el("input", { class: "km", value: l.km === null ? "" : kmSaid(l.km), inputmode: "decimal", placeholder: l.place ? tx("worked out") : tx("km"), "aria-label": tx`Line ${i + 1}: kilometres said by hand`,
      oninput: e => { const v = parseFloat(e.target.value.replace(",", ".")); l.km = Number.isFinite(v) && v > 0 ? v : null; } }),
    d.lines.length > 1 ? el("button", { type: "button", class: "off", "aria-label": tx`Take line ${i + 1} away`, onclick: () => { d.lines.splice(i, 1); again(); } }, "×") : "");
  const arrow = el("select", { "aria-label": tx("The arrow"), onchange: e => { d.direction = e.target.value || null; } },
    ...[["", tx("The arrow: as the map says")], ["venstre", tx("The arrow: to the left")], ["høyre", tx("The arrow: to the right")], ["begge", tx("The arrow: both ways")], ["ingen", tx("No arrow: a sign at the top")]].map(([v, w]) => el("option", { value: v, selected: v === (d.direction || "") }, w)));
  return el("form", { class: "sign-form", onsubmit: e => { e.preventDefault(); const lines = d.lines.map(l => ({ place: l.place, text: l.place ? null : l.text, km: l.km }));
      if (d.id) change("PATCH", `net-signs/${d.id}`, { lines, direction: d.direction, two_sided: d.two_sided, state: d.state }, s.own);
      else change("POST", `sites/${s.own}/signs`, { lines, direction: d.direction, two_sided: d.two_sided }, s.own); } },
    ...d.lines.map(lineRow),
    d.lines.length < 3 ? btn(tx("Another line"), () => { d.lines.push({ place: null, text: "", km: null }); again(); }) : "",
    arrow, d.id ? el("select", { "aria-label": tx("How it is"), onchange: e => { d.state = e.target.value; } }, ...Object.entries(STATES).map(([v, w]) => el("option", { value: v, selected: v === d.state }, w))) : "",
    el("label", { class: "check" }, el("input", { type: "checkbox", checked: d.two_sided ? "" : false, onchange: e => { d.two_sided = e.target.checked; } }), tx("The same on both sides")),
    el("div", { class: "buttons" }, el("button", { type: "submit", class: "btn main" }, tx("Save")), btn(tx("Cancel"), () => { signDraft = null; draw(); }),
      d.id && d.state === "new" ? btn(tx("Take it away"), () => change("DELETE", `net-signs/${d.id}`, null, s.own)) : ""));
}

// What is to be made, and the orders that have gone out.
function orderBox() {
  if (!hung || hung.problem || !mayChange()) return "";
  const marked = hung.sites.filter(s => s.own).flatMap(s => s.signs.filter(g => g.to_order).map(g => [s, g]));
  const waiting = hung.sites.filter(s => s.own).flatMap(s => s.signs.filter(g => g.ordered && !g.ordered.up));
  const note = el("input", { maxlength: 400, placeholder: tx("A note with the order"), "aria-label": tx("A note with the order") });
  return el("div", { id: "net-orders" }, el("h2", {}, tx("Signs of our own")),
    el("p", { class: "quiet" }, tx("Signs are changed here once their place is taken over from the sign database, or made anew. The others are as the sign database has them.")),
    spotFor && spotFor.what === "new" ? el("p", {}, el("strong", {}, tx("Now click in the map, at a junction or on a trail…")), " ", btn(tx("Cancel"), () => { spotFor = null; draw(); })) : btn(tx("A new place for signs"), () => { spotFor = { what: "new" }; draw(); }),
    undoButton,
    marked.length ? el("div", {}, el("h3", {}, tx`To be made (${marked.length})`), el("ul", {}, ...marked.map(([s, g]) => row(`${s.name}: ${g.lines.map(lineSaid).join(" · ")}`, ARROW_OF[g.direction] || "", () => choose("site", s.id, true)))),
      note, btn(tx("Take out the order"), () => { if (confirm(tx`Take out an order for ${many(marked.length, "sign", "signs")}? What they say is kept with it, and it is not taken back.`)) said(() => send("POST", netUrl("orders"), { note: note.value || null })); }, "main")) : "",
    hung.orders.length ? el("details", {}, el("summary", {}, tx`Orders (${hung.orders.length})`), el("ul", {}, ...hung.orders.map(o => el("li", { class: "order" }, tx`Order ${o.id}, ${new Date(o.at).toLocaleDateString(DATES)}: ${many(o.signs, "sign", "signs")}`, o.note ? ` · ${o.note}` : "", " ",
      el("a", { href: `${API}signs/orders/${o.id}.xlsx` }, tx("The list for the maker")),
      waiting.some(g => g.ordered.order === o.id) ? btn(tx("All of it is up"), () => change("POST", "up", { signs: waiting.filter(g => g.ordered.order === o.id).map(g => g.id) })) : "")))) : "",
    el("details", {}, el("summary", {}, tx("How far it says it is")),
      el("label", { class: "check" }, el("input", { type: "checkbox", checked: hung.settings.tenths ? "" : false, onchange: e => said(() => send("PATCH", `networks/${net.id}`, { tenths: e.target.checked })) }), tx("To the tenth of a kilometre (2.4); else to the half, as in the mountains")),
      el("label", { class: "check" }, el("input", { type: "checkbox", checked: hung.settings.factor > 1 ? "" : false, onchange: e => said(() => send("PATCH", `networks/${net.id}`, { factor: e.target.checked ? 1.05 : 1 })) }), tx("5 % more than the line measures, as one walks more than it"))));
}
const undoButton = el("button", { type: "button", class: "btn", hidden: "", onclick: () => said(() => send("POST", "networks/undo", { txid: undoButton.txid })) });
async function askUndo() {
  if (!mayChange()) return;
  let last = null;
  try { last = (await get("networks/undo")).last; } catch { /* nothing to take back is said */ }
  undoButton.hidden = !last;
  if (last) { undoButton.txid = last.txid; undoButton.textContent = tx`Undo: ${last.what}`; }
}
// A click in the map while it says where something is.
function spotClicked(at) {
  const { what, own } = spotFor, spot = { lon: Math.round(at.lng * 1e6) / 1e6, lat: Math.round(at.lat * 1e6) / 1e6 };
  spotFor = null;
  if (what !== "new") return change("PATCH", `sites/${own}`, { [what]: spot }, own);
  const near = net.junctions.map(j => [Math.hypot((j.lon - spot.lon) * Math.cos(spot.lat * Math.PI / 180), j.lat - spot.lat) * 111400, j]).sort((a, b) => a[0] - b[0])[0];
  const name = prompt(tx("What is the place called?"), near && near[0] < 60 && near[1].at ? near[1].name : "");
  if (!name || !name.trim()) { draw(); return null; }
  let made = null;
  return said(async () => { made = await send("POST", netUrl("sites"), { ...spot, name }); }, () => made.id);
}
