// Who maintains, as a link: which of DNT's associations a maintainer's name is, however it is spelt, with its page on
// dnt.no and the address it has for everybody. And, for one with the feature `contacts`, who to ask there: a person for
// all of the association or for one area, written down and changed in the area's overview. On the front page and in the
// route editor. What is shown fills itself in when it has been fetched, so that nothing waits for it.
const mayContacts = () => (typeof myFeatures !== "undefined" ? myFeatures : (typeof me !== "undefined" && me.features) || []).includes("contacts");
let assocAsked = null, contactsAsked = null;
let contactsOpen = false, contactForm = null;       // the box unfolded; and what is being written: { id, association, … }
let contactsAgain = () => {};      // fills the box in anew: the one on the page now, which may have been drawn since a request began
const assocKnown = () => assocAsked || (assocAsked = get("associations").then(d => ({ names: d.names, by: new Map(d.associations.map(a => [a.name, a])) }))
  .catch(() => { assocAsked = null; return { names: {}, by: new Map() }; }));
const contactsKnown = () => !mayContacts() ? Promise.resolve([]) : contactsAsked || (contactsAsked = get("contacts").then(d => d.contacts).catch(() => { contactsAsked = null; return []; }));
const assocOf = (known, name) => known.by.get(known.names[name] || String(name || "").replace(/^DNT ?\| ?/i, ""));
const mailLink = (address, title) => el("a", { href: `mailto:${address}`, title }, address);

// A maintainer's name, with its association's page and address beside it; a name that is none of them, as it is.
function whoLink(name) {
  const box = el("span", { class: "who-link" }, name);
  assocKnown().then(known => {
    const a = assocOf(known, name);
    if (!a) return;
    const over = !a.email && a.parent ? known.by.get(a.parent) : null;
    box.replaceChildren(el("a", { href: a.page, target: "_blank", rel: "noopener", title: tx`${a.name}: its page on dnt.no` }, name),
      ...(a.email ? [" · ", mailLink(a.email, tx("The association's own address"))]
        : over && over.email ? [" · ", mailLink(over.email, tx`By way of ${over.name}, which it belongs to`)] : []));
  });
  return box;
}

const contactLine = c => [el("b", {}, c.name), ...(c.phone ? [" · ", el("a", { href: `tel:${c.phone.replace(/ /g, "")}` }, c.phone)] : []), ...(c.email ? [" · ", mailLink(c.email)] : []),
  ...(c.note ? [el("span", { class: "sub" }, ` · ${c.note}`)] : [])];
// Those to ask about a route of an area: in the associations that maintain it, and those these belong to.
function whoToAsk(names, area) {
  const box = el("div", { class: "who-ask" });
  if (mayContacts()) Promise.all([assocKnown(), contactsKnown()]).then(([known, all]) => {
    const mine = new Set(names.map(n => assocOf(known, n)).filter(Boolean).flatMap(a => [a.name, a.parent]));
    const found = all.filter(c => mine.has(c.association) && (!c.area || c.area === area));
    // Whoever is for the area itself is nearer than whoever is for all of the association.
    found.sort((a, b) => !a.area - !b.area);
    if (found.length) box.append(el("div", { class: "sub" }, tx("Who to ask:")), ...found.map(c => el("div", {}, ...contactLine(c))));
  });
  return box;
}

// The area's associations and the people in them, to look up and to write down.
function contactBox(names, area) {
  if (!mayContacts() || !names.length) return "";
  const body = el("div", {});
  const fill = () => Promise.all([assocKnown(), contactsKnown()]).then(([known, all]) => {
    const here = [...new Set(names.map(n => assocOf(known, n)).filter(Boolean).flatMap(a => a.parent ? [a.name, a.parent] : [a.name]))];
    const change = async request => {
      try { await request(); contactForm = null; contactsAsked = null; }
      catch (err) { if (!contactForm) { body.append(el("div", { class: "error" }, err.message)); return; } contactForm.problem = err.message; }
      contactsAgain();
    };
    body.replaceChildren(
      el("div", { class: "sub" }, tx("Seen only by those who may use this, and in no list others get. Tell whoever you write down that they are.")),
      ...here.map(name => {
        const a = known.by.get(name), mine = all.filter(c => c.association === name && (!c.area || c.area === area));
        return el("div", { class: "contact-of" }, el("div", {}, whoLink(name)),
          ...mine.map(c => contactForm && contactForm.id === c.id ? formOf(contactForm, area, change, fill) : el("div", { class: "contact" }, ...contactLine(c),
            el("span", { class: "sub" }, " ", c.area ? tx`· for ${c.area}` : tx("· for all of it")), " ",
            el("button", { class: "link", onclick: () => { contactForm = { ...c }; fill(); } }, tx("change")), " ",
            el("button", { class: "link", title: tx("Nothing of what was written down is kept"),
              onclick: () => { if (confirm(tx`Take ${c.name} out? Nothing of it is kept.`)) change(() => send("DELETE", `contacts/${c.id}`)); } }, tx("take out")))),
          contactForm && !contactForm.id && contactForm.association === name ? formOf(contactForm, area, change, fill)
            : el("button", { class: "link add", onclick: () => { contactForm = { id: null, association: name, area }; fill(); } }, a && mine.length ? tx("Write down another") : tx("Write down who to ask")));
      }));
  });
  const box = el("details", { class: "how", id: "contacts", style: "margin-top:10px", open: contactsOpen ? "" : false,
    ontoggle: e => { contactsOpen = e.target.open; } }, el("summary", {}, tx("Who to ask in the associations")), body);
  contactsAgain = fill;
  fill();
  return box;
}
function formOf(f, area, change, again) {
  const field = (key, label, type, most) => el("label", {}, label, el("input", { type, name: key, value: f[key] || "", maxlength: most, oninput: e => { f[key] = e.target.value; } }));
  return el("form", { class: "contact-form", onsubmit: e => {
      e.preventDefault();
      const said = { association: f.association, area: f.area || null, name: f.name || "", email: f.email || null, phone: f.phone || null, note: f.note || null };
      change(() => f.id ? send("PUT", `contacts/${f.id}`, said) : send("POST", "contacts", said));
    } },
    field("name", tx("Name"), "text", 120), field("phone", tx("Telephone"), "tel", 30), field("email", tx("E-mail"), "email", 200), field("note", tx("Sees to, as: marking"), "text", 300),
    el("label", {}, tx("For"), el("select", { name: "area", onchange: e => { f.area = e.target.value || null; } },
      el("option", { value: area, selected: f.area ? "" : false }, tx`only ${area}`), el("option", { value: "", selected: f.area ? false : "" }, tx("all of the association")))),
    f.problem ? el("div", { class: "error" }, f.problem) : "",
    el("div", { class: "actions" }, el("button", { class: "btn main", type: "submit" }, tx("Save")), el("button", { class: "btn", type: "button", onclick: () => { contactForm = null; again(); } }, tx("Cancel"))));
}
