// Add window.MAXEX (chains that take the Max Executive gift card) to window.PLACES, after the HTZone merge.
// "on" names the places of the chain that are already on the map: they get one more discount line.
// A chain with no such place is added as a new one with source "m".
(function () {
  const P = window.PLACES, M = window.MAXEX;
  if (!P || !M) return;
  const byName = new Map();
  // one-off businesses from Be-Plus can share a chain's name, so they never count as the chain
  for (const p of P) if (p.src !== "b") (byName.get(p.n) || byName.set(p.n, []).get(p.n)).push(p);
  let merged = 0, added = 0;
  for (const e of M) {
    const m = (e.on || []).flatMap(n => byName.get(n) || []);
    if (!m.length) {
      P.push({ n: e.n, c: e.c, d: e.d, w: e.w, o: e.o, b: e.b, src: "m", ss: ["m"] });
      added++;
      continue;
    }
    for (const p of m) {
      p.d = p.d.concat(e.d);
      p.ss = Array.from(new Set([...(p.ss || [p.src]), "m"]));
      if (e.b.length && !p.b.some(b => b[0] != null)) p.b = e.b;
    }
    merged++;
  }
  window.MAXEX_STATS = { merged, added };
})();
