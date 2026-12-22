// Connects with the official MCP SDK client and checks every tool.
//   npm run dev   (in another terminal)   then   npm test [url]
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";

const url = new URL(process.argv[2] || "http://127.0.0.1:8787/mcp");
let pass = 0, fail = 0;
const ok = (cond, name, extra = "") => { if (cond) pass++; else fail++; console.log(`${cond ? "PASS" : "FAIL"} ${name} ${extra}`); };
const client = new Client({ name: "smoke-test", version: "1.0.0" });
await client.connect(new StreamableHTTPClientTransport(url));
const call = async (name, args) => {
  const r = await client.callTool({ name, arguments: args });
  return r.isError ? { error: r.content[0].text } : JSON.parse(r.content[0].text);
};

ok(client.getServerVersion()?.name === "discount-map", "initialize");
const { tools } = await client.listTools();
ok(["search_deals", "find_nearby", "get_place", "list_categories"].every(n => tools.some(t => t.name === n)), "tools/list", tools.map(t => t.name).join(","));

const cats = await call("list_categories", {});
ok(cats.total_places > 10000 && cats.categories.length > 5, "list_categories", `${cats.total_places} places, ${cats.categories.length} cats`);
ok(cats.sources.every(s => s.places > 0), "every source has places", JSON.stringify(cats.sources));

const aroma = await call("search_deals", { query: "קפה קפה", limit: 5 });
ok(aroma.total > 0 && aroma.results[0].name.includes("קפה קפה"), "search by Hebrew name", `${aroma.total} hits, first: ${aroma.results[0]?.name}`);

const moshik = await call("search_deals", { query: "מושיק" });
ok(moshik.results.some(r => /moshik/i.test(r.name)), "Hebrew word finds English name", moshik.results.map(r => r.name).join(" | "));

const htz = await call("search_deals", { source: "htzone", category: "מסעדות", city: "תל אביב", limit: 3 });
ok(htz.total > 0 && htz.results.every(r => r.sources.includes("הייטקזון") && r.category === "מסעדות"), "source + category + city", `${htz.total}`);

const max = await call("search_deals", { source: "max-executive", limit: 50 });
ok(max.total > 0 && max.results.every(r => r.discounts.some(d => d.percent === 16.5 && /^Max Executive/.test(d.terms) && d.link)), "Max Executive filter, terms and link", `${max.total}`);

const kos = await call("search_deals", { category: "food", kosher: "kosher", limit: 50 });
ok(kos.total > 0 && kos.results.every(r => r.kashrut && r.kashrut.startsWith("כשר")), "kosher filter", `${kos.total}`);

const hi = await call("search_deals", { min_discount: 20, limit: 50 });
ok(hi.results.every(r => r.best_discount_percent >= 20) && hi.total > 0, "min_discount", `${hi.total}`);

const page2 = await call("search_deals", { category: "food", limit: 5, offset: 5 });
ok(page2.offset === 5 && page2.results.length === 5, "paging");

const near = await call("find_nearby", { latitude: 32.0853, longitude: 34.7818, radius_km: 1, category: "cafe" });
const d = near.results.map(r => r.branches[0].distance_km);
ok(near.total > 0 && d.every((x, i) => x <= 1 && (i === 0 || x >= d[i - 1])), "find_nearby sorted within radius", `${near.total} cafes, nearest ${d[0]} km`);

const one = await call("get_place", { id: near.results[0].id });
ok(one.id === near.results[0].id && one.discounts.length > 0 && one.branches.length === one.branch_count, "get_place", one.name);
ok(one.branches.some(b => b.google_maps), "get_place map links");

const bad = await call("get_place", { id: "nope" });
ok(!!bad.error, "unknown id gives a tool error", bad.error);
const badCat = await call("search_deals", { category: "xyz" });
ok(!!badCat.error, "unknown category gives a tool error");
const noLoc = await call("find_nearby", {});
ok(!!noLoc.error, "find_nearby without location gives a tool error");

console.log(`\n${pass} passed, ${fail} failed`);
await client.close();
process.exit(fail ? 1 : 0);
