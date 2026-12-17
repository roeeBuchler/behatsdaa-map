// Builds src/data.json from the site's own data files (places.js + htzone.js).
// It runs the same merge the site runs in the browser, so the MCP server shows
// exactly the places the map shows.
//   node scripts/build-data.mjs [path to the site folder, default ..]
import { readFileSync, writeFileSync } from "node:fs";
import { createContext, runInContext } from "node:vm";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const site = resolve(process.argv[2] || resolve(here, "../.."));
const window = {};
const ctx = createContext({ window, URL });
for (const f of ["places.js", "htzone.js"]) runInContext(readFileSync(resolve(site, f), "utf8"), ctx, { filename: f });
const P = window.PLACES, CATS = window.CATS;
if (!Array.isArray(P) || !P.length || !CATS) throw new Error("places.js did not define window.PLACES / window.CATS");

// stable ids: a short hash of source + name + website, so an id keeps working after a data update
const fnv = s => { let h = 0x811c9dc5; for (const c of s) { h ^= c.codePointAt(0); h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(36); };
const seen = new Map();
const places = P.map(p => {
  let id = fnv(`${p.src}|${p.n}|${p.w || ""}`);
  const k = (seen.get(id) || 0) + 1; seen.set(id, k); if (k > 1) id += "-" + k;
  const out = { id, n: p.n, c: p.c, d: p.d, o: !!p.o, ss: p.ss || [p.src], b: p.b || [] };
  if (p.w) out.w = p.w;
  if (p.l) out.l = p.l;
  if (p.k) out.k = p.k;
  if (p.kc) out.kc = p.kc;
  return out;
});
const built = new Date().toISOString();
writeFileSync(resolve(here, "../src/data.json"), JSON.stringify({ built, cats: CATS, places }));
console.log(`src/data.json: ${places.length} places (HTZone merge: ${JSON.stringify(window.HTZ_STATS || null)}), built ${built}`);
