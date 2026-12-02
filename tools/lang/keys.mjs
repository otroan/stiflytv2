// Lists the texts marked in scripts (tx, many), each once, in the order they come and numbered: what the
// table of translations (static/lang/nb.js) is to have. Run from the checkout, with acorn as for mark.mjs:
//
//   NODE_PATH=/tmp/lang/node_modules node tools/lang/keys.mjs common.js front/routes.js
//
// A text listed for an earlier file is not listed again (seen.json in the folder it is run from; `[]` to begin).
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
// Found where NODE_PATH says, as these are no part of the checkout.
const require = createRequire(import.meta.url), acorn = require("acorn"), walk = require("acorn-walk");
const S = new URL("../../src/stiflyt2/api/static/", import.meta.url).pathname;
const files = process.argv.slice(2);
const seen = new Set(existsSync("seen.json") ? JSON.parse(readFileSync("seen.json", "utf8")) : []);
for (const f of files) {
  const source = readFileSync(S + f, "utf8"), tree = acorn.parse(source, { ecmaVersion: "latest", sourceType: "script", locations: true });
  const keys = [];
  const add = k => { k = k.trim(); if (k && !seen.has(k)) { seen.add(k); keys.push(k); } };
  walk.simple(tree, {
    CallExpression(n) {
      const name = n.callee.type === "Identifier" ? n.callee.name : null;
      if (name === "tx" && n.arguments[0] && n.arguments[0].type === "Literal") add(String(n.arguments[0].value));
      if (name === "txAs" && n.arguments.length === 2 && n.arguments.every(a => a.type === "Literal")) add(`${n.arguments[0].value} [${n.arguments[1].value}]`);
      if (name === "many" && n.arguments.length === 3 && n.arguments[1].type === "Literal") add(`${n.arguments[1].value}|${n.arguments[2].value}`);
    },
    TaggedTemplateExpression(n) { if (n.tag.type === "Identifier" && n.tag.name === "tx") add(n.quasi.quasis.map((q, i) => (i ? `{${i - 1}}` : "") + q.value.cooked).join("")); },
  });
  writeFileSync(`keys-${f.replace(/\//g, "_")}.json`, JSON.stringify(keys, null, 0));
  console.log(`\n### ${f}: ${keys.length} new`);
  keys.forEach((k, i) => console.log(`${i + 1}\t${k.replace(/\n/g, "\\n")}`));
}
writeFileSync("seen.json", JSON.stringify([...seen]));
