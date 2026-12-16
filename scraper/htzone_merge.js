// Merge window.HTZ (HTZone voucher places) into window.PLACES.
// A business that is already on the map gets the HTZone discount added to its card;
// any other business is added as a new place with source "h".
(function () {
  const P = window.PLACES, H = window.HTZ;
  if (!P || !H) return;
  const clean = s => String(s || "").replace(/[‎‏⁦⁩​]/g, "").toLowerCase();
  const nk = s => clean(s).replace(/\(.*?\)/g, " ").replace(/[\s\-–'"״׳.,&!]+/g, "");
  const alias = s => nk(clean(s).replace(/\(.*?\)/g, " ").split(" - ")[0].trim().replace(/^(רשת|מסעדת|מסעדות)\s+/, ""));
  const host = u => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
  // hosts that many different businesses share, or that are not the business's own site
  const SHARED = /(^|\.)(be-plus\.co\.il|instagram\.com|facebook\.com|bit\.ly|linktr\.ee|ontopo\.com|tabitisrael\.co\.il|canva\.site|wixsite\.com|lee\.co\.il|chozen\.co\.il|google\.com)$/;
  const add = (m, k, p) => { if (k && k.length >= 3) (m.get(k) || m.set(k, []).get(k)).push(p); };
  const byName = new Map(), byAlias = new Map(), byHost = new Map();
  for (const p of P) {
    add(byName, nk(p.n), p);
    // only chain-level names ("רשת גרקו"), not one branch ("Share Spa - מלון X"), answer to a short name
    if (!/ - |\(/.test(p.n)) add(byAlias, alias(p.n), p);
    const h = host(p.w); if (h && !SHARED.test(h)) add(byHost, h, p);
  }
  const hostCount = new Map();
  for (const e of H) { const h = host(e.w); if (h) hostCount.set(h, (hostCount.get(h) || 0) + 1); }
  let merged = 0, added = 0;
  for (const e of H) {
    const h = host(e.w);
    let m = byName.get(nk(e.n)) || byAlias.get(alias(e.n));
    if (!m && h && !SHARED.test(h) && hostCount.get(h) === 1) m = byHost.get(h);
    if (m && m.length <= 6) {
      for (const p of m) {
        if (p.ss && p.ss.includes("h")) continue; // one HTZone line per place, even for a chain with many vouchers
        p.d = p.d.concat(e.d);
        p.ss = Array.from(new Set([...(p.ss || [p.src]), "h"]));
        if (!p.k && e.k) { p.k = e.k; if (e.kc) p.kc = e.kc; }
        if (!p.b.length && e.b.length) p.b = e.b;
      }
      merged++;
    } else {
      P.push({ n: e.n, c: e.c, d: e.d, w: e.w, o: e.o, b: e.b, k: e.k, kc: e.kc, src: "h", ss: ["h"] });
      added++;
    }
  }
  window.HTZ_STATS = { merged, added };
})();
