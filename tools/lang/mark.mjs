// Marks the texts a person reads in a page's script for translation: "text" becomes tx("text"), and
// `text ${x}` becomes tx`text ${x}` (see docs/reference/development.md, "The language of the pages").
// It reads the script by its syntax tree, and what a string is for decides: a comparison, a key, a class,
// an address, a layer of the map are left alone.
//
//   mkdir /tmp/lang && cd /tmp/lang && npm init -y && npm install acorn acorn-walk
//   NODE_PATH=/tmp/lang/node_modules node tools/lang/mark.mjs report src/stiflyt2/api/static/front/*.js
//   NODE_PATH=/tmp/lang/node_modules node tools/lang/mark.mjs apply  src/stiflyt2/api/static/front/x.js
//
// A word that is two in Norwegian is marked by hand, with which it is: txAs("Done", "a route").
// `report` lists what would be marked (W), what reads like text and is left alone (-, with why), the counted
// nouns (N) and small lowercase words that may be read by a person (?): look through the last two lists by hand.
// A small word that is to be marked is named in WORDS, as file:line:text with | between them. What is marked
// wrongly (markup, a style, a file written out) is unmarked by hand. Used for the front page 2026-12-02; the
// route editor (index.html, one inline script) is to be cut out of its page and put back for it.
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
// Found where NODE_PATH says, as these are no part of the checkout.
const require = createRequire(import.meta.url), acorn = require("acorn"), walk = require("acorn-walk");

const [mode, ...files] = process.argv.slice(2);
const TEXT_ATTRS = new Set(["title", "placeholder", "aria-label", "alt", "label"]);
const EL = new Set(["el", "svg"]);
const SAYS = new Set(["confirm", "alert", "prompt", "Error"]);
const LEAVE = new Set(["getElementById", "querySelector", "querySelectorAll", "closest", "matches", "addEventListener", "removeEventListener",
  "getItem", "setItem", "removeItem", "getAttribute", "removeAttribute", "hasAttribute", "add", "remove", "toggle", "contains", "get", "send", "fetch", "URL",
  "createElement", "createElementNS", "getLayer", "getSource", "addLayer", "addSource", "addImage", "addControl", "setLayoutProperty", "setPaintProperty",
  "getLayoutProperty", "setFilter", "queryRenderedFeatures", "querySourceFeatures", "includes", "startsWith", "endsWith", "indexOf", "split", "replace",
  "replaceAll", "test", "match", "RegExp", "toLocaleString", "toLocaleDateString", "toLocaleTimeString", "Event", "CustomEvent", "dispatchEvent", "setProperty",
  "getPropertyValue", "css", "log", "warn", "error", "partShown", "toPart", "padStart", "padEnd", "localeCompare", "set", "has", "delete", "on", "once", "off",
  "getContext", "matchMedia", "tx", "txOf", "txAs", "many", "File", "Blob", "open", "append", "setRequestHeader", "pushState", "replaceState", "postMessage", "insertAdjacentHTML",
  "setData", "project", "easeTo", "jumpTo", "fitBounds", "Popup", "Marker", "ScaleControl", "NavigationControl", "hasIssues", "visit"]);
const LEAVE_KEYS = new Set(["class", "id", "type", "href", "src", "style", "role", "name", "value", "method", "source", "source-layer", "for", "rel", "target",
  "accept", "viewBox", "d", "fill", "stroke", "layout", "paint", "filter", "kind", "view", "mode", "state", "season", "format", "month", "day", "year", "hour",
  "minute", "behavior", "block", "cursor", "position", "className", "lang", "autocomplete", "inputmode", "pattern", "step", "min", "max", "list", "loading"]);
// Small words that are never for a person: what the code names things by.
const SMALL_OK = new Set(("div span button input select option label ul li ol dl dt dd h1 h2 h3 h4 a p strong em img table thead tbody tr th td details summary form textarea " +
  "svg path circle line rect g text polyline polygon title hidden true false none all open shut click change input keydown keyup submit load error message " +
  "pointer crosshair grab grabbing visible routes signs issues photos reports tracks landowners planner trips summer winter spot part route sign bridge wet other " +
  "closed warning clearing marking reported planned done dismissed inspection work note good fair poor order waiting on off en nb top bottom left right center " +
  "numeric short long narrow digit name code area kind state view id key value type source layer point line fill symbol get in case match step concat interpolate linear zoom " +
  "post place node edge site entry report track photo trip day hut parking glacier water trail road straight paths text json blob get post put patch delete " +
  "number string object function undefined boolean auto smooth nearest start end both dialog note group status listbox list region search checkbox radio file date " +
  "page viewer mcp api reader operations editor observer practice routes-edge high low medium yes no ok thumb original").split(" "));
// Small words that are said to a person, by the file they are in: marked though they do not read like text by themselves.
const WORDS = new Set((process.env.WORDS || "").split("|").filter(Boolean));
// What reads like text and is not for translating: a search made of words, the names of the languages themselves.
const NEVER = new Set(["site:ut.no rutebeskrivelse {0}", "English", "Norsk", "Stiflyt", "OpenStreetMap", "Naismith", "Turrutebasen", "Kartverket"]);
const UNIT = /^(km|m|h|min|s|kg|px|gpx|geojson|utm|mb|kb|gb|id|ok|x|ut\.no)$/i;

function looksLikeText(s) {
  const plain = s.replace(/\{\d+\}/g, " ").trim();
  if (!/[A-Za-zÆØÅæøå]{2}/.test(plain)) return false;
  if (/^(https?:|\/|\.\/|#|@)/.test(plain) || /^[a-z-]+:[^ ]/.test(plain) && !/\s/.test(plain)) return false;
  const words = plain.split(/[\s·,.:;()\[\]…“”‘’!?=+*\/|-]+/).filter(w => /[A-Za-zÆØÅæøå]/.test(w));
  if (!words.length || words.every(w => UNIT.test(w) || w.length < 2)) return false;
  if (/\s/.test(plain)) return true;
  return /^[A-ZÆØÅ][A-Za-zæøå-]+[.…:?!]*$/.test(plain) && !/^[A-Z]+$/.test(plain);       // one capitalised word: a button, a heading
}
const nameOf = callee => callee.type === "Identifier" ? callee.name : callee.type === "MemberExpression" && !callee.computed ? callee.property.name : callee.type === "MemberExpression" && callee.property.type === "Literal" ? String(callee.property.value) : null;
const keyOf = prop => prop.key.type === "Identifier" && !prop.computed ? prop.key.name : prop.key.type === "Literal" ? String(prop.key.value) : null;

function decide(node, ancestors, key) {
  // climb through what only passes a value on: a choice between two, an "or", a sum of strings, brackets
  let i = ancestors.length - 2, child = node;
  const through = p => p.type === "ConditionalExpression" && p.test !== child || p.type === "LogicalExpression" || p.type === "ParenthesizedExpression"
    || p.type === "BinaryExpression" && p.operator === "+" || p.type === "ArrayExpression" || p.type === "SpreadElement" || p.type === "TemplateLiteral"
    || p.type === "ArrowFunctionExpression" && p.body === child || p.type === "ReturnStatement" || p.type === "SequenceExpression";
  const direct = ancestors[i];
  if (direct.type === "TaggedTemplateExpression") return ["skip", "tagged already"];
  if (direct.type === "BinaryExpression" && ["===", "!==", "==", "!=", "in", "<", ">", "<=", ">="].includes(direct.operator)) return ["skip", "compared"];
  if (direct.type === "SwitchCase") return ["skip", "a case"];
  if (direct.type === "MemberExpression") return ["skip", "a key looked up"];
  if (direct.type === "Property" && direct.key === node) return ["skip", "a key"];
  if (direct.type === "ImportDeclaration" || direct.type === "ExpressionStatement") return ["skip", "not shown"];
  // inside the map's style (layout, paint) nothing is for a person to read as text of the page
  for (let j = ancestors.length - 2; j >= 0; j--) {
    const a = ancestors[j];
    if (a.type === "Property" && ["layout", "paint", "filter", "style"].includes(keyOf(a))) return ["skip", `within ${keyOf(a)}`];
    if (a.type === "CallExpression" && LEAVE.has(nameOf(a.callee)) && ["tx", "txOf", "txAs", "many"].includes(nameOf(a.callee))) return ["skip", "translated already"];
  }
  while (i >= 0 && through(ancestors[i])) { child = ancestors[i]; i--; }
  const owner = ancestors[i];
  if (!owner) return looksLikeText(key) ? ["wrap", "said"] : ["skip", "not text"];
  if (owner.type === "Property" && owner.value === child) {
    const k = keyOf(owner), object = ancestors[i - 1], call = ancestors[i - 2];
    const attrs = call && call.type === "CallExpression" && EL.has(nameOf(call.callee)) && call.arguments[1] === object;
    if (attrs) return TEXT_ATTRS.has(k) && looksLikeText(key) ? ["wrap", `the attribute ${k}`] : ["skip", `the attribute ${k}`];
    if (TEXT_ATTRS.has(k) && looksLikeText(key)) return ["wrap", `the attribute ${k}`];
    if (LEAVE_KEYS.has(k)) return ["skip", `the value of ${k}`];
    return looksLikeText(key) ? ["wrap", `the value of ${k}`] : ["skip", "not text"];
  }
  if (owner.type === "CallExpression" || owner.type === "NewExpression") {
    const name = nameOf(owner.callee), at = owner.arguments.indexOf(child);
    if (EL.has(name)) return at === 0 ? ["skip", "a tag"] : at === 1 ? ["skip", "attributes"] : looksLikeText(key) ? ["wrap", `in ${name}()`] : ["skip", "not text"];
    if (name === "setAttribute") { const first = owner.arguments[0]; return at === 1 && first.type === "Literal" && TEXT_ATTRS.has(first.value) && looksLikeText(key) ? ["wrap", "an attribute set"] : ["skip", "an attribute set"]; }
    if (SAYS.has(name)) return looksLikeText(key) ? ["wrap", `${name}()`] : ["skip", "not text"];
    if (LEAVE.has(name)) return ["skip", `given to ${name}()`];
    return looksLikeText(key) ? ["wrap", `given to ${name || "a function"}()`] : ["skip", "not text"];
  }
  return looksLikeText(key) ? ["wrap", "said"] : ["skip", "not text"];
}

let total = 0;
for (const file of files) {
  const source = readFileSync(file, "utf8");
  const tree = acorn.parse(source, { ecmaVersion: "latest", sourceType: "script", locations: true });
  const found = [], nouns = [];
  walk.fullAncestor(tree, (node, _state, ancestors) => {
    let key = null;
    if (node.type === "Literal" && typeof node.value === "string") key = node.value;
    else if (node.type === "TemplateLiteral") key = node.quasis.map((q, n) => (n ? `{${n - 1}}` : "") + q.value.cooked).join("");
    else if (node.type === "CallExpression" && nameOf(node.callee) === "many" && node.arguments.length === 3 && node.arguments[1].type === "Literal") {
      nouns.push(`${node.arguments[1].value}|${node.arguments[2].value}`); return; }
    if (key === null) return;
    const [what, why] = decide(node, ancestors, key);
    found.push({ node, key, what, why, line: node.loc.start.line, nested: node.type === "TemplateLiteral" && /`/.test(source.slice(node.start + 1, node.end - 1)) });
  });
  const small = found.filter(f => f.what === "skip" && f.why === "not text" && /^[a-zæøå][a-zæøå' -]{1,24}$/.test(f.key.trim()) && !SMALL_OK.has(f.key.trim()));
  const wrap = found.filter(f => f.what === "wrap" || WORDS.has(`${file.split("/").pop()}:${f.line}:${f.key}`) && f.why === "not text").filter(f => !NEVER.has(f.key.trim())), odd = found.filter(f => f.what === "skip" && looksLikeText(f.key) && !["tagged already", "translated already"].includes(f.why));
  total += wrap.length;
  if (mode === "report") {
    console.log(`\n##### ${file}: ${wrap.length} to translate, ${odd.length} left alone though they read like text, ${nouns.length} counted nouns`);
    for (const f of wrap) console.log(`W ${f.line}${f.nested ? " NESTED" : ""}\t${JSON.stringify(f.key)}`);
    for (const f of odd) console.log(`- ${f.line}\t${f.why}\t${JSON.stringify(f.key)}`);
    for (const n of [...new Set(nouns)]) console.log(`N\t${JSON.stringify(n)}`);
    for (const f of small) if (!WORDS.has(`${file.split("/").pop()}:${f.line}:${f.key}`)) console.log(`? ${f.line}\t${JSON.stringify(f.key)}`);
  } else if (mode === "keys") {
    for (const f of wrap) console.log(JSON.stringify(f.key.trim()));
    for (const n of [...new Set(nouns)]) console.log(JSON.stringify(n));
  } else if (mode === "apply") {
    let out = source;
    for (const f of wrap.sort((a, b) => b.node.start - a.node.start)) {
      const raw = out.slice(f.node.start, f.node.end);
      out = out.slice(0, f.node.start) + (f.node.type === "Literal" ? `tx(${raw})` : `tx${raw}`) + out.slice(f.node.end);
    }
    acorn.parse(out, { ecmaVersion: "latest", sourceType: "script" });       // it still reads as a script
    writeFileSync(file, out);
    console.log(`${file}: ${wrap.length} texts marked`);
  }
}
if (mode === "report") console.log(`\nIN ALL: ${total} to translate`);
