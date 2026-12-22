// Remote MCP server (streamable HTTP, JSON responses, no sessions) for the
// "איפה יש לי הנחה" discount map: https://roeebuchler.github.io/behatsdaa-map/
// Read-only. The data is read at run time from the published site (places.js +
// htzone.js + max_executive.js), with the same merges the page runs, and re-checked every
// 2 minutes, bypassing every cache, so the server follows the map without a redeploy.

let SITE = "https://roeebuchler.github.io/behatsdaa-map/";
const SERVER_INFO = { name: "discount-map", title: "איפה יש לי הנחה – מפת הנחות", version: "1.1.0" };
const PROTOCOL_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
const MAX_BODY_BYTES = 64 * 1024;

const SOURCES = { w: "בהצדעה", b: "הנחות פלוס", h: "הייטקזון", m: "Max Executive" };
const SOURCE_ALIASES = {
  w: "w", behatsdaa: "w", "בהצדעה": "w",
  b: "b", "be-plus": "b", beplus: "b", "hanachot plus": "b", "הנחות פלוס": "b",
  h: "h", htzone: "h", "הייטקזון": "h", "הייטק זון": "h",
  m: "m", "max-executive": "m", "max executive": "m", max: "m", "מקס": "m", "מקס אקזקיוטיב": "m",
};
const KS = { k: "כשר", p: "כשר בחלק מהסניפים", n: "לא כשר" };

// ---------------------------------------------------------------------------
// Search helpers (same folding and Hebrew→English matching as the site)
// ---------------------------------------------------------------------------

const fold = s => String(s || "").toLowerCase().replace(/[\u0591-\u05C7"'`׳״\-–.,()]/g, "")
  .replace(/יי/g, "י").replace(/וו/g, "ו").replace(/\s+/g, " ");
const HE2LAT = { א: "[aeio]?", ב: "(b|v)", ג: "(g|j)", ד: "d", ה: "[hae]?", ו: "[ouvw]?", ז: "z", ח: "(ch|kh|h)", ט: "t", י: "[iyej]?",
  כ: "(k|c|ch|kh)", ך: "(k|c|ch|kh)", ל: "l", מ: "m", ם: "m", נ: "n", ן: "n", ס: "(s|c)", ע: "[aeio]?", פ: "(p|f|ph)", ף: "(p|f|ph)",
  צ: "(tz|ts|z|c)", ץ: "(tz|ts|z|c)", ק: "(k|c|q|ck)", ר: "r", ש: "(sh|s)", ת: "(t|th)" };
// A test gets the folded text and its Latin-letter words only (the English-spelling regex can only match those,
// and most places have none, which keeps a search cheap).
const latin = k => (k.match(/[a-z]+/g) || []).join(" ");
const wordTest = w => {
  if (!/^[א-ת]{3,}$/.test(w)) return (k) => k.includes(w);
  const rx = new RegExp("(?<![a-z])" + [...w].map(c => HE2LAT[c]).join("[aeiouy]?") + "(?![a-z])", "g");
  return (k, l) => k.includes(w) || (l !== "" && [...(l ?? k).matchAll(rx)].some(m => m[0].length >= w.length));
};
const queryTests = q => fold(q).trim().split(" ").filter(Boolean).map(wordTest);

const km = (a, b) => {
  const r = Math.PI / 180, dLa = (b[0] - a[0]) * r, dLo = (b[1] - a[1]) * r;
  return 12742 * Math.asin(Math.sqrt(Math.sin(dLa / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLo / 2) ** 2));
};
const round = (v, n = 1) => Math.round(v * 10 ** n) / 10 ** n;

// ---------------------------------------------------------------------------
// Data: fetched from the published site and kept in memory per isolate
// ---------------------------------------------------------------------------

let CATS = {}, P = [], BY_ID = new Map(), BY_DISCOUNT = [], BY_NAME = [], BUILT = null, ETAGS = "", CHECKED = 0, LOADING = null;
const RECHECK_MS = 2 * 60 * 1000;
// Always the site's current files: a fresh query string skips GitHub Pages' CDN copy (up to 10 minutes old),
// and cacheTtl 0 keeps Cloudflare from serving its own cached copy.
const fresh = f => SITE + f + "?t=" + Date.now();
const NO_CACHE = { cf: { cacheTtl: 0 } };
const byName = (x, y) => (!x.n.trim() - !y.n.trim()) || (x.n < y.n ? -1 : x.n > y.n ? 1 : 0);

// the site's own HTZone merge (htzone.js), so the server shows the same places as the map
function mergeHtz(P, H) {
  const clean = s => String(s || "").replace(/[\u200e\u200f\u2066\u2069\u200b]/g, "").toLowerCase();
  const nk = s => clean(s).replace(/\(.*?\)/g, " ").replace(/[\s\-–'"״׳.,&!]+/g, "");
  const alias = s => nk(clean(s).replace(/\(.*?\)/g, " ").split(" - ")[0].trim().replace(/^(רשת|מסעדת|מסעדות)\s+/, ""));
  const host = u => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
  const SHARED = /(^|\.)(be-plus\.co\.il|instagram\.com|facebook\.com|bit\.ly|linktr\.ee|ontopo\.com|tabitisrael\.co\.il|canva\.site|wixsite\.com|lee\.co\.il|chozen\.co\.il|google\.com)$/;
  const add = (m, k, p) => { if (k && k.length >= 3) (m.get(k) || m.set(k, []).get(k)).push(p); };
  const byN = new Map(), byA = new Map(), byH = new Map();
  for (const p of P) {
    add(byN, nk(p.n), p);
    if (!/ - |\(/.test(p.n)) add(byA, alias(p.n), p);
    const h = host(p.w); if (h && !SHARED.test(h)) add(byH, h, p);
  }
  const hostCount = new Map();
  for (const e of H) { const h = host(e.w); if (h) hostCount.set(h, (hostCount.get(h) || 0) + 1); }
  for (const e of H) {
    const h = host(e.w);
    let m = byN.get(nk(e.n)) || byA.get(alias(e.n));
    if (!m && h && !SHARED.test(h) && hostCount.get(h) === 1) m = byH.get(h);
    if (m && m.length <= 6) {
      for (const p of m) {
        if (p.ss && p.ss.includes("h")) continue;
        p.d = p.d.concat(e.d);
        p.ss = Array.from(new Set([...(p.ss || [p.src]), "h"]));
        if (!p.k && e.k) { p.k = e.k; if (e.kc) p.kc = e.kc; }
        if (!p.b.length && e.b.length) p.b = e.b;
      }
    } else {
      P.push({ n: e.n, c: e.c, d: e.d, w: e.w, o: e.o, b: e.b, k: e.k, kc: e.kc, src: "h", ss: ["h"] });
    }
  }
}

// the site's own Max Executive merge (max_executive.js): a chain already on the map gets one more
// discount line, any other chain is added as a new place with source "m"
function mergeMaxExec(P, M) {
  const byName = new Map();
  for (const p of P) if (p.src !== "b") (byName.get(p.n) || byName.set(p.n, []).get(p.n)).push(p);
  for (const e of M) {
    const m = (e.on || []).flatMap(n => byName.get(n) || []);
    if (!m.length) { P.push({ n: e.n, c: e.c, d: e.d, w: e.w, o: e.o, b: e.b, src: "m", ss: ["m"] }); continue; }
    for (const p of m) {
      p.d = p.d.concat(e.d);
      p.ss = Array.from(new Set([...(p.ss || [p.src]), "m"]));
      if (e.b.length && !p.b.some(b => b[0] != null)) p.b = e.b;
    }
  }
}

// stable ids: a short hash of source + name + website, so an id keeps working after a data update
const fnv = s => { let h = 0x811c9dc5; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(36); };

function index(cats, places, htz, maxExec) {
  mergeHtz(places, htz);
  mergeMaxExec(places, maxExec);
  const seen = new Map(), byId = new Map();
  for (const p of places) {
    let id = fnv(`${p.src}|${p.n}|${p.w || ""}`);
    const k = (seen.get(id) || 0) + 1; seen.set(id, k); if (k > 1) id += "-" + k;
    p.id = id; p.ss = p.ss || [p.src]; p.b = p.b || []; p.o = !!p.o;
    p.best = Math.max(...p.d.map(d => d[0]));
    p.key = fold(p.n + " " + p.b.map(b => b[2]).join(" "));
    p.keyL = latin(p.key);
    p.addrKey = fold(p.b.map(b => b[2]).join(" | "));
    p.addrL = latin(p.addrKey);
    byId.set(id, p);
  }
  CATS = cats; P = places; BY_ID = byId;
  BY_DISCOUNT = places.slice().sort((x, y) => y.best - x.best || byName(x, y));
  BY_NAME = places.slice().sort(byName);
}

const between = (text, start, end) => {
  const i = text.indexOf(start); if (i < 0) throw new Error("data format changed: " + start);
  const j = end === null ? text.length : text.indexOf(end, i + start.length);
  return text.slice(i + start.length, j < 0 ? text.length : j);
};

const FILES = ["places.js", "htzone.js", "max_executive.js"];

async function load() {
  const [a, h, m] = await Promise.all(FILES.map(f => fetch(fresh(f), NO_CACHE)));
  if (!a.ok || !h.ok) throw new Error(`site data unavailable (${a.status}, ${h.status})`);
  // Without the Max Executive file the other programs still work; its ETag is left out, so the next check loads it.
  const etags = [a, h, m].map(r => r.ok ? r.headers.get("etag") || "" : "").join("");
  const [ta, th, tm] = await Promise.all([a, h, m].map(r => r.text()));
  const cats = JSON.parse(between(ta, "window.CATS=", ";\n"));
  const placesText = between(ta, "window.PLACES=", null).trim().replace(/;$/, "");
  const htzText = between(th, "window.HTZ=", ";\n");
  const maxText = m.ok ? between(tm, "window.MAXEX=", ";\n") : "[]";
  index(cats, JSON.parse(placesText), JSON.parse(htzText), JSON.parse(maxText));
  BUILT = new Date().toISOString(); ETAGS = etags; CHECKED = Date.now();
}

// Load once per isolate; afterwards re-check the files' ETags in the background every 2 minutes.
async function ensureData(ctx) {
  if (!P.length) { LOADING = LOADING || load().finally(() => { LOADING = null; }); await LOADING; return; }
  if (Date.now() - CHECKED > RECHECK_MS && !LOADING) {
    CHECKED = Date.now();
    LOADING = (async () => {
      const heads = await Promise.all(FILES.map(f => fetch(fresh(f), { method: "HEAD", ...NO_CACHE })));
      const etags = heads.map(r => r.ok ? r.headers.get("etag") || "" : "").join("");
      if (etags && etags !== ETAGS) await load();
    })().catch(() => {}).finally(() => { LOADING = null; });
    ctx?.waitUntil?.(LOADING);
  }
}

class UserError extends Error {}

function catKey(v) {
  if (v == null || v === "") return "";
  const s = String(v).trim();
  if (CATS[s]) return s;
  const hit = Object.entries(CATS).find(([, he]) => he === s || fold(he).includes(fold(s)));
  if (hit) return hit[0];
  throw new UserError(`Unknown category "${s}". Use list_categories to see them.`);
}
function srcKey(v) {
  if (v == null || v === "") return "";
  const s = SOURCE_ALIASES[String(v).trim().toLowerCase()];
  if (!s) throw new UserError(`Unknown source "${v}". Use behatsdaa, be-plus, htzone or max-executive.`);
  return s;
}
const num = (v, def, min, max) => {
  if (v == null || v === "") return def;
  const n = Number(v);
  if (!Number.isFinite(n)) throw new UserError(`Expected a number, got "${v}"`);
  return Math.min(max, Math.max(min, n));
};

// filters shared by search_deals and find_nearby
function filterFn(a) {
  const q = queryTests(a.query || "");
  const cat = catKey(a.category);
  const src = srcKey(a.source);
  const min = num(a.min_discount, 0, 0, 100);
  const kosher = a.kosher || "";
  if (kosher && !["kosher", "not_kosher"].includes(kosher)) throw new UserError('kosher must be "kosher" or "not_kosher"');
  const withUnknown = !!a.include_unknown_kashrut;
  const city = a.city ? queryTests(a.city) : null;
  const online = a.online;
  return p => (!cat || p.c === cat)
    && (!src || p.ss.includes(src))
    && p.best >= min
    && (online == null || !!p.o === !!online)
    && q.every(t => t(p.key, p.keyL))
    && (!city || city.every(t => t(p.addrKey, p.addrL)))
    && (!kosher || (!p.k ? withUnknown : kosher === "kosher" ? p.k === "k" || p.k === "p" : p.k === "n"));
}

const branchOut = (b, me) => {
  const o = { address: b[2] || null };
  if (b[3]) o.phone = b[3];
  if (b[0] != null) { o.lat = b[0]; o.lng = b[1]; }
  if (b[4]) o.approximate_location = true;
  if (me && b[0] != null) o.distance_km = round(km(me, b), 2);
  return o;
};
// Where each discount is taken, as on the map: the HTZone voucher's page or max's benefit page (stored with the line),
// the business's own Be-Plus page, or the Behatsdaa site (members only, no page per business).
const BEHATSDAA = "https://www.behatsdaa.org.il/";
const dealLink = (p, d) => d[2] || (/^הנחות פלוס/.test(d[1]) ? (/^https:\/\/be-plus\.co\.il\/product\//.test(p.w || "") ? p.w : "")
  : p.src === "w" || /בהצדעה/.test(d[1]) ? BEHATSDAA : "");

function placeOut(p, { me, maxBranches = 3, full = false } = {}) {
  let br = p.b;
  if (me) br = br.filter(b => b[0] != null).sort((x, y) => km(me, x) - km(me, y)).concat(br.filter(b => b[0] == null));
  const o = {
    id: p.id,
    name: p.n,
    category: CATS[p.c] || p.c,
    best_discount_percent: p.best,
    discounts: p.d.map(d => { const o = { percent: d[0], terms: d[1] }, u = dealLink(p, d); if (u) o.link = u; return o; }),
    sources: p.ss.map(s => SOURCES[s] || s),
    online: p.o,
  };
  if (p.k) o.kashrut = KS[p.k] + (p.kc ? ` (${p.kc})` : "");
  if (p.w) o.website = /^https?:\/\//i.test(p.w) ? p.w : "https://" + p.w;
  o.branch_count = p.b.length;
  o.branches = br.slice(0, maxBranches).map(b => branchOut(b, me));
  if (full) {
    o.branches.forEach((b, i) => { if (b.lat != null) b.google_maps = `https://www.google.com/maps/search/?api=1&query=${b.lat},${b.lng}`; });
    if (p.l) o.logo = p.l;
  }
  return o;
}

// "street, city" is looked up as a structured query first, because a free-text "הרצל 10, רחובות"
// can land in another town of the Rehovot sub-district; free text is the fallback.
async function geocode(address) {
  // Nominatim ranks an exact house number above the right city, so "הרצל 10, רחובות"
  // comes back as Herzl 10 in Rishon LeZion (which is in the Rehovot sub-district).
  // Ask for several results and prefer one whose own city is named in the address.
  const parts = address.split(",").map(x => x.trim()).filter(Boolean);
  const tries = [];
  if (parts.length >= 2) tries.push({ street: parts.slice(0, -1).join(" "), city: parts[parts.length - 1] });
  tries.push({ q: address });
  const wanted = fold(address);
  let first = null;
  for (const t of tries) {
    const u = new URL("https://nominatim.openstreetmap.org/search");
    u.search = new URLSearchParams({ ...t, format: "jsonv2", limit: "10", addressdetails: "1", countrycodes: "il", "accept-language": "he" });
    let r;
    try {
      r = await fetch(u, { headers: { "user-agent": "discount-map-mcp/1.0 (" + SITE + ")" } });
    } catch { throw new UserError("Address lookup failed. Pass latitude and longitude instead."); }
    if (!r.ok) throw new UserError(`Address lookup failed (${r.status}). Pass latitude and longitude instead.`);
    const j = await r.json();
    if (!j.length) continue;
    first = first || j[0];
    const hit = j.find(x => {
      const a = x.address || {};
      const city = a.city || a.town || a.village || a.municipality || "";
      return city && wanted.includes(fold(city));
    });
    if (hit) return { ll: [Number(hit.lat), Number(hit.lon)], label: hit.display_name };
  }
  if (first) return { ll: [Number(first.lat), Number(first.lon)], label: first.display_name };
  throw new UserError(`Address not found: "${address}". Try a simpler address or pass latitude and longitude.`);
}

// ---------------------------------------------------------------------------
// Tools
// ---------------------------------------------------------------------------

const FILTER_PROPS = {
  query: { type: "string", description: "Words to find in the business name or branch address, Hebrew or English, e.g. \"ארומה\" or \"מושיק תל אביב\". Every word must match. A Hebrew word also matches its English spelling." },
  category: { type: "string", description: "Category key or Hebrew name from list_categories, e.g. \"food\" or \"מסעדות\"." },
  source: { type: "string", enum: ["behatsdaa", "be-plus", "htzone", "max-executive"], description: "Only places with a discount from this program: behatsdaa (בהצדעה), be-plus (הנחות פלוס), htzone (הייטקזון), max-executive (the Max Executive gift card)." },
  min_discount: { type: "number", minimum: 0, maximum: 100, description: "Only places whose best discount is at least this percent." },
  kosher: { type: "string", enum: ["kosher", "not_kosher"], description: "Kashrut filter (known mostly for restaurants and cafes). Places with unknown kashrut are left out unless include_unknown_kashrut is true." },
  include_unknown_kashrut: { type: "boolean", description: "With kosher set, also return places whose kashrut is unknown." },
  online: { type: "boolean", description: "true: only places that sell online. false: only places without online sales." },
  city: { type: "string", description: "Only places with a branch address in this city or street, e.g. \"רחובות\" or \"דיזנגוף\"." },
};

const TOOLS = [
  {
    name: "search_deals",
    title: "Search discounts",
    description: "Search the discount map (Behatsdaa, Be-Plus, HTZone and Max Executive gift card benefits in Israel) by business name, category, program, city, minimum discount, kashrut or online sales. Returns places with their discounts and up to 3 branches. With a query, name matches come first.",
    inputSchema: {
      type: "object",
      properties: {
        ...FILTER_PROPS,
        sort: { type: "string", enum: ["relevance", "discount", "name"], description: "Default: relevance when query is given (name matches first, then highest discount), otherwise discount (highest first)." },
        limit: { type: "integer", minimum: 1, maximum: 50, description: "Default 20." },
        offset: { type: "integer", minimum: 0, description: "Skip this many results, for paging." },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, openWorldHint: false },
  },
  {
    name: "find_nearby",
    title: "Find discounts nearby",
    description: "Find places with a discount near a location, nearest first. Give latitude and longitude, or an address in Israel (looked up on OpenStreetMap). Accepts the same filters as search_deals. Places sold only online have no location and are not returned.",
    inputSchema: {
      type: "object",
      properties: {
        latitude: { type: "number" },
        longitude: { type: "number" },
        address: { type: "string", description: "Used when latitude/longitude are not given, e.g. \"הרצל 10, רחובות\"." },
        radius_km: { type: "number", minimum: 0.1, maximum: 50, description: "Default 3." },
        ...FILTER_PROPS,
        limit: { type: "integer", minimum: 1, maximum: 50, description: "Default 20." },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, openWorldHint: true },
  },
  {
    name: "get_place",
    title: "Get one place",
    description: "Full details of one place by its id (from search_deals or find_nearby): every discount with its terms and link, every branch with phone and map link, website and kashrut.",
    inputSchema: {
      type: "object",
      properties: {
        id: { type: "string" },
        latitude: { type: "number", description: "Optional: sort branches by distance from here." },
        longitude: { type: "number" },
      },
      required: ["id"],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, openWorldHint: false },
  },
  {
    name: "list_categories",
    title: "List categories and programs",
    description: "Categories and discount programs on the map, with how many places each has, and when the server last loaded the data from the site.",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    annotations: { readOnlyHint: true, openWorldHint: false },
  },
];

async function callTool(name, a) {
  a = a && typeof a === "object" ? a : {};
  switch (name) {
    case "search_deals": {
      const sort = a.sort || (a.query ? "relevance" : "discount");
      if (!["relevance", "discount", "name"].includes(sort)) throw new UserError('sort must be "relevance", "discount" or "name"');
      const list = (sort === "name" ? BY_NAME : BY_DISCOUNT).filter(filterFn(a));
      if (sort === "relevance") {
        // whole phrase in the name first, then every word in the name, then address-only matches
        const phrase = fold(a.query || "").trim(), nameTests = queryTests(a.query || "");
        const rank = p => { const n = fold(p.n), l = latin(n); return phrase && n.includes(phrase) ? 0 : nameTests.every(t => t(n, l)) ? 1 : 2; };
        const r = new Map(list.map(p => [p, rank(p)]));
        list.sort((x, y) => r.get(x) - r.get(y)); // stable: keeps discount order inside each rank
      }
      const limit = num(a.limit, 20, 1, 50), offset = num(a.offset, 0, 0, 1e6);
      return { total: list.length, offset, results: list.slice(offset, offset + limit).map(p => placeOut(p)) };
    }
    case "find_nearby": {
      let me, where;
      if (a.latitude != null && a.longitude != null) {
        me = [num(a.latitude, 0, -90, 90), num(a.longitude, 0, -180, 180)];
      } else if (a.address) {
        const g = await geocode(String(a.address).slice(0, 200));
        me = g.ll; where = g.label;
      } else throw new UserError("Give latitude and longitude, or an address.");
      const radius = num(a.radius_km, 3, 0.1, 50);
      const ok = filterFn(a);
      const hits = [];
      for (const p of P) {
        if (!ok(p)) continue;
        let d = Infinity;
        for (const b of p.b) if (b[0] != null) d = Math.min(d, km(me, b));
        if (d <= radius) hits.push([d, p]);
      }
      hits.sort((x, y) => x[0] - y[0] || y[1].best - x[1].best);
      const limit = num(a.limit, 20, 1, 50);
      const out = { center: { lat: me[0], lng: me[1] }, radius_km: radius, total: hits.length,
        results: hits.slice(0, limit).map(([, p]) => placeOut(p, { me, maxBranches: 1 })) };
      if (where) out.center.found_address = where;
      return out;
    }
    case "get_place": {
      const p = BY_ID.get(String(a.id || ""));
      if (!p) throw new UserError(`No place with id "${a.id}". Ids come from search_deals or find_nearby.`);
      const me = a.latitude != null && a.longitude != null ? [num(a.latitude, 0, -90, 90), num(a.longitude, 0, -180, 180)] : null;
      return placeOut(p, { me, maxBranches: 300, full: true });
    }
    case "list_categories": {
      const cats = {}, srcs = {};
      for (const p of P) { cats[p.c] = (cats[p.c] || 0) + 1; for (const s of p.ss) srcs[s] = (srcs[s] || 0) + 1; }
      return {
        site: SITE,
        data_loaded: BUILT,
        total_places: P.length,
        categories: Object.entries(CATS).filter(([k]) => cats[k]).map(([key, name]) => ({ key, name, places: cats[key] })),
        sources: [["behatsdaa", "w"], ["be-plus", "b"], ["htzone", "h"], ["max-executive", "m"]].map(([key, s]) => ({ key, name: SOURCES[s], places: srcs[s] || 0 })),
      };
    }
    default:
      throw new RpcError(-32602, `Unknown tool: ${name}`);
  }
}

// ---------------------------------------------------------------------------
// MCP JSON-RPC over streamable HTTP
// ---------------------------------------------------------------------------

class RpcError extends Error { constructor(code, message) { super(message); this.code = code; } }

const INSTRUCTIONS =
  "Discounts at Israeli businesses from four benefit programs: בהצדעה (Behatsdaa), הנחות פלוס (Be-Plus), הייטקזון (HTZone) and the Max Executive gift card. " +
  "Data comes from the map at " + SITE + ". Names, addresses and terms are mostly in Hebrew. " +
  "Each discount has its own terms (which card, voucher or price it applies to), so quote the terms with the percent. " +
  "A discount's link is where it is taken (the HTZone voucher's purchase page, the Be-Plus page, the Behatsdaa site or max's benefit page): give it with the discount. " +
  "HTZone discounts are on buying the voucher, for PRO² status holders; 0% means the voucher is accepted there but sold without a discount. " +
  "The Max Executive discount is on loading the gift card, which is then used at the chain; it is not a discount at the till. " +
  "Branch locations marked approximate_location are estimates.";

async function handleRpc(msg) {
  if (!msg || msg.jsonrpc !== "2.0" || typeof msg.method !== "string") throw new RpcError(-32600, "Invalid request");
  const p = msg.params ?? {};
  switch (msg.method) {
    case "initialize": {
      const asked = p.protocolVersion;
      return {
        protocolVersion: PROTOCOL_VERSIONS.includes(asked) ? asked : PROTOCOL_VERSIONS[1],
        capabilities: { tools: { listChanged: false } },
        serverInfo: SERVER_INFO,
        instructions: INSTRUCTIONS,
      };
    }
    case "ping": return {};
    case "tools/list": return { tools: TOOLS };
    case "tools/call": {
      try {
        const result = await callTool(p.name, p.arguments);
        return { content: [{ type: "text", text: JSON.stringify(result) }], structuredContent: result };
      } catch (e) {
        if (e instanceof UserError) return { content: [{ type: "text", text: `Error: ${e.message}` }], isError: true };
        throw e;
      }
    }
    default:
      if (msg.method.startsWith("notifications/")) return {};
      throw new RpcError(-32601, `Method not found: ${msg.method}`);
  }
}

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "POST, GET, OPTIONS",
  "access-control-allow-headers": "content-type, accept, mcp-protocol-version, mcp-session-id, authorization",
};
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json; charset=utf-8", ...CORS } });
const rpcErr = (id, code, message) => ({ jsonrpc: "2.0", id, error: { code, message } });

async function handleMcp(request) {
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  if (request.method !== "POST") return new Response("Method Not Allowed", { status: 405, headers: { allow: "POST", ...CORS } });
  const raw = await request.text();
  if (raw.length > MAX_BODY_BYTES) return json(rpcErr(null, -32600, "Request too large"), 413);
  let body;
  try { body = JSON.parse(raw); } catch { return json(rpcErr(null, -32700, "Parse error"), 400); }
  const batch = Array.isArray(body);
  const out = [];
  for (const m of batch ? body : [body]) {
    const isNotification = !m || m.id === undefined;
    try {
      const result = await handleRpc(m);
      if (!isNotification) out.push({ jsonrpc: "2.0", id: m.id, result });
    } catch (e) {
      if (isNotification) continue;
      out.push(rpcErr(m?.id ?? null, e instanceof RpcError ? e.code : -32603, e instanceof RpcError ? e.message : "Internal error"));
    }
  }
  if (!out.length) return new Response(null, { status: 202, headers: CORS });
  return json(batch ? out : out[0]);
}

export default {
  async fetch(request, env, ctx) {
    if (env?.SITE_URL) SITE = env.SITE_URL; // local tests only
    const url = new URL(request.url);
    if (url.pathname === "/mcp" || url.pathname === "/mcp/") {
      if (request.method === "POST") {
        try { await ensureData(ctx); }
        catch (e) { return json(rpcErr(null, -32603, "The discount data could not be loaded from the site. Try again in a minute."), 503); }
      }
      return handleMcp(request);
    }
    if (url.pathname === "/" && request.method === "GET") {
      return json({ name: SERVER_INFO.title, mcp_endpoint: url.origin + "/mcp", site: SITE });
    }
    return json({ error: "not found" }, 404);
  },
};
