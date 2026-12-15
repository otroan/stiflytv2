// A page of a book as it was scanned (/bok): ?b=til-fots-i-norge-2005&s=124 (the number printed on the page), or
// ?b=…&n=12 (where it is in the scan), or ?k=til_fots_i_norge&e=2005&s=124 (the book a route's text was read from).
// The pages before and after it, the text read from it, and a search of the books. The feature `books`.
const NB = document.documentElement.lang === "nb";
const T = NB ? {
  page: p => `side ${p}`, before: "← Forrige side", after: "Neste side →", search: "Søk i bøkene", find: "Søk",
  read: "Teksten lest fra skannet (et ord kan være feillest)", nothing: "Ingen sider har de ordene.", noText: "Ingen tekst er lest fra denne siden.",
  signin: "Logg inn for å se bøkene.", may: "Du har ikke tilgang til bøkene. Be om å få funksjonen «bøker».",
  which: "Velg en bok:", pages: n => `${n} sider`, found: n => `${n} sider funnet`,
  scanOf: (s, e, p) => `${s} (${e}), ${p}`, alt: "Siden slik den ble skannet",
} : {
  page: p => `page ${p}`, before: "← Page before", after: "Next page →", search: "Search the books", find: "Search",
  read: "The text read from the scan (a word may be misread)", nothing: "No page has those words.", noText: "No text has been read from this page.",
  signin: "Sign in to see the books.", may: "You may not see the books. Ask to be given the feature “books”.",
  which: "Choose a book:", pages: n => `${n} pages`, found: n => `${n} pages found`,
  scanOf: (s, e, p) => `${s} (${e}), ${p}`, alt: "The page as it was scanned",
};
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (v !== false && v !== null) e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== "") e.append(k);
  return e;
};
const out = document.getElementById("book");
const ask = async url => {
  const r = await fetch(url, { headers: { Accept: "application/json" } });
  if (r.status === 401) throw new Error(T.signin);
  if (r.status === 403) throw new Error(T.may);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
};
const fail = e => out.replaceChildren(h("p", { class: "quiet" }, String(e.message || e)));
// "«hytta»" from a search: the words between « and » made bold, nothing else taken as markup.
const said = text => text.split(/(«[^»]*»)/).map(p => p.startsWith("«") ? h("b", {}, p.slice(1, -1)) : p);

let current = null;
function searchForm(book) {
  const box = h("input", { type: "search", name: "q", placeholder: T.search, "aria-label": T.search });
  return h("form", { onsubmit: e => { e.preventDefault(); if (box.value.trim()) search(box.value.trim(), book); } },
    box, h("button", { type: "submit" }, T.find));
}
async function search(words, book) {
  try {
    const hits = await ask(`/api/v1/books/search?q=${encodeURIComponent(words)}${book ? `&book=${encodeURIComponent(book)}` : ""}`);
    const list = h("ul", { class: "hits" }, hits.map(x => h("li", {},
      h("a", { href: `/bok?b=${x.book}&n=${x.seq}`, onclick: e => { e.preventDefault(); show(x.book, { n: x.seq }); } },
        T.scanOf(x.series, x.edition, T.page(x.label))), h("div", { class: "quiet" }, said(x.said || "")))));
    out.replaceChildren(h("div", { class: "turn" }, searchForm(book)), h("p", {}, hits.length ? T.found(hits.length) : T.nothing), list);
  } catch (e) { fail(e); }
}
async function show(key, at, push = true) {
  try {
    const p = await ask(`/api/v1/books/${encodeURIComponent(key)}/pages/${encodeURIComponent(at.s || "-")}${at.n ? `?seq=${at.n}` : ""}`);
    current = p;
    const go = seq => seq && show(key, { n: seq });
    const where = `/bok?b=${p.key}&s=${encodeURIComponent(p.label)}`;
    if (push) history.replaceState(null, "", where);
    document.title = `Stiflyt v2: ${T.scanOf(p.series, p.edition, T.page(p.label))}`;
    out.replaceChildren(
      h("h2", {}, T.scanOf(p.series, p.edition, T.page(p.label))),
      h("div", { class: "turn" },
        h("button", { type: "button", disabled: !p.before_seq, onclick: () => go(p.before_seq) }, T.before),
        h("button", { type: "button", disabled: !p.after_seq, onclick: () => go(p.after_seq) }, T.after),
        searchForm(p.key)),
      h("img", { class: "scan", src: `/api/v1/books/${p.key}/scans/${p.seq}.jpg`, alt: T.alt }),
      h("details", {}, h("summary", {}, T.read), h("p", { class: "read" }, p.text || T.noText)));
  } catch (e) { fail(e); }
}
addEventListener("keydown", e => {
  if (!current || e.target.closest("input")) return;
  if (e.key === "ArrowLeft" && current.before_seq) show(current.key, { n: current.before_seq });
  if (e.key === "ArrowRight" && current.after_seq) show(current.key, { n: current.after_seq });
});
(async () => {
  const q = new URLSearchParams(location.search);
  try {
    let key = q.get("b");
    if (!key && q.get("k")) key = (await ask(`/api/v1/books/find?claims=${encodeURIComponent(q.get("k"))}${q.get("e") ? `&edition=${encodeURIComponent(q.get("e"))}` : ""}`)).key;
    if (key) return show(key, { s: q.get("s"), n: q.get("n") || (q.get("s") ? null : 1) });
    const all = await ask("/api/v1/books");
    out.replaceChildren(h("div", { class: "turn" }, searchForm(null)), h("p", {}, T.which),
      h("ul", {}, all.map(b => h("li", {}, h("a", { href: `/bok?b=${b.key}&n=1` }, `${b.series} (${b.edition})`), " ",
        h("span", { class: "quiet" }, T.pages(b.pages))))));
  } catch (e) { fail(e); }
})();
