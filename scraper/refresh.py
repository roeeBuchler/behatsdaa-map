#!/usr/bin/env python3
"""Weekly refresh of the discount map from the original sites.

What it updates by itself:

- HTZone: the discount of every Zone voucher, from HTZone's own public interface for
  programs (https://www.htzone.co.il/mcp, listed in its robots.txt, read as a guest).
- Be-Plus: businesses that are no longer in the arrangement come off the map, from the club's
  public list of businesses that left and from its business sitemap (listed in its robots.txt).
  A business that is back returns with everything that was checked about it by hand.

What it does not update is in MANUAL below and in REFRESH_README.md; the report names it every week.

Each source stands alone: if one does not answer, or answers with something that does not look right,
the map keeps that source's previous data, the other sources still update, and the run ends with an error
so that somebody looks. Hand-checked data (categories, kashrut, exact locations) is never rewritten.

    python3 scraper/refresh.py            # update the files and scraper/refresh_report.md
    python3 scraper/refresh.py --dry-run  # only print what would change
"""
import datetime, html, json, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "scraper"
VOUCHERS_F, LEFT_F, STATE_F, REPORT_F = S / "htzone_vouchers.json", S / "be_plus_left.json", S / "refresh_state.json", S / "refresh_report.md"
UA = "discount-map-refresh/1.0 (weekly check)"
PAUSE = 2  # seconds between requests to the same site

HTZ_MCP = "https://www.htzone.co.il/mcp"
HTZ_CATEGORY = 155  # "שוברי ZONE": every voucher that is sold with a member discount
BP_SITEMAP = "https://be-plus.co.il/sitemap-businesses.php"
BP_LEFT = "https://be-plus.co.il/" + urllib.parse.quote("בתי-עסק-שיצאו-מהמועדון")
BP_PRODUCT = "https://be-plus.co.il/product/{}"

MAX_REMOVE = 60      # more than this many Be-Plus businesses gone in one week is a broken page, not news
MIN_COVERAGE = 0.95  # the sitemap has to hold at least this share of the Be-Plus businesses on the map

MANUAL = {  # source: (last checked, why it is not refreshed here)
    "בהצדעה": ("2026-12-16", "האתר פתוח רק לחברים מחוברים"),
    "הנחות פלוס – אחוזי הנחה ועסקים חדשים": ("2026-12-16", "תנאי האתר דורשים אישור בכתב להעתקת התוכן"),
    "הייטקזון – אילו עסקים מכבדים כל שובר": ("2026-12-16", "תנאי האתר דורשים אישור בכתב לשאילתות אוטומטיות"),
    "Max Executive": ("2026-12-26", "האתר של max עוצר תוכנות אוטומטיות"),
}


class Hold(Exception):
    """The source did not answer properly: keep its previous data."""


# ---------- fetching ----------
def http(url, body=None, headers=None):
    req = urllib.request.Request(url, body, {"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")

def status(url):
    """HTTP status of a page."""
    try:
        http(url)
        return 200
    except urllib.error.HTTPError as e:
        return e.code

def mcp(tool, args):
    t = http(HTZ_MCP, json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}}).encode(),
             {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    if t.lstrip().startswith(("event:", "data:")):
        t = "".join(l[5:].strip() for l in t.splitlines() if l.startswith("data:"))
    return json.loads(t)["result"]


# ---------- HTZone voucher rates ----------
def percent(p):
    """'כולל כפל מבצעים | 20% הנחה לבעלי סטטוס PRO²' -> 20"""
    m = re.search(r"(\d+(?:\.\d+)?)\s*%\s*הנחה\s+ל(?:בעלי\s+)?סטטוס\s+PRO", p.get("subtitle") or "")
    if not m: return None
    v = float(m.group(1))
    return int(v) if v == int(v) else v

def check_vouchers(known, call=mcp, pause=PAUSE):
    """known: {voucher: {percent, item}}. Returns (updated copy, changes, flags); raises Hold."""
    items, page = [], 1
    while True:
        s = call("list_category_products", {"category_id": HTZ_CATEGORY, "page": page})["structuredContent"]
        lists = [v for v in s.values() if isinstance(v, list)]
        items += lists[0] if lists else []
        if page >= (s.get("total_pages") or 1): break
        page += 1; time.sleep(pause)
    if len(items) != s.get("total"): raise Hold(f"רשימת השוברים חלקית: {len(items)} מתוך {s.get('total')}")
    listed = {p["id"]: p for p in items}
    out, changes, flags = {z: dict(v) for z, v in known.items()}, [], []
    read = 0
    for z, v in known.items():
        p, sold = listed.get(v["item"]), True
        if p is None or percent(p) is None:  # not in the list of discounted vouchers: ask for the voucher itself
            time.sleep(pause)
            r = call("get_product", {"id": v["item"]})
            if r.get("isError") and "No product with id" not in json.dumps(r): raise Hold(f"שובר {z} לא נקרא: {json.dumps(r, ensure_ascii=False)[:200]}")
            p, sold = r.get("structuredContent") or {}, not r.get("isError")
        pct = percent(p) if sold else 0
        if pct is None or not (pct == 0 or 1 <= pct <= 50):
            flags.append(f"שובר {z}: לא מצאתי בו אחוז הנחה ברור, אז נשאר {v['percent']}%"); continue
        read += 1
        if pct != v["percent"]:
            out[z]["percent"] = pct
            changes.append((z, v["percent"], pct))
    for i, p in listed.items():
        if i not in {v["item"] for v in known.values()}:
            flags.append(f"שובר חדש בהייטקזון שעוד לא במפה: {p.get('title')} ({p.get('subtitle')})")
    if read < len(known) / 2: raise Hold(f"רק {read} מתוך {len(known)} שוברים נקראו")
    if len(changes) > len(known) / 2: raise Hold("יותר מחצי מהשוברים השתנו בבת אחת: " + ", ".join(f"{z} {a}%→{b}%" for z, a, b in changes))
    return out, changes, flags


# ---------- Be-Plus businesses that left ----------
def norm(s):
    s = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", s or "").replace("״", '"').replace("׳", "'")
    return re.sub(r"\s+", " ", s).strip().lower()

def pid(p):
    m = re.search(r"be-plus\.co\.il/product/(\d+)$", p.get("w") or "")
    return m.group(1) if p.get("src") == "b" and m else None

def row_key(name, until):
    return f"{norm(name)} | {until.isoformat()}"

def parse_left(page):
    """[(name, description, last day of the discount)] from the club's table of businesses that left."""
    rows = []
    for tr in re.findall(r"<tr\b.*?</tr>", page, re.S):
        td = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td\b.*?</td>", tr, re.S)]
        m = re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})", td[-1]) if len(td) >= 3 else None
        if m and td[0]: rows.append((td[0], td[1], datetime.date(int(m[3]), int(m[2]), int(m[1]))))
    return rows

def words(s):
    return re.sub(r"[^\w]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip().lower()

def check_beplus(places, archive, today, handled=(), fetch=http, probe=status, pause=PAUSE):
    """Returns (places, archive, removed, returned, flags, handled); raises Hold.

    archive: {id: {reason, date, page_gone, place}}. handled: rows of the list of businesses that left which
    are already off the map. The list has no ids and many businesses share a name, so a row takes a business
    off only when the name is the only one on the map and the business's page has the row's description."""
    ids = {pid(p): p for p in places if pid(p)}
    site = set(re.findall(r"/product/(\d+)", fetch(BP_SITEMAP)))
    if not ids or len(site & set(ids)) < MIN_COVERAGE * len(ids):
        raise Hold(f"ברשימת העסקים של הנחות פלוס יש רק {len(site & set(ids))} מתוך {len(ids)} העסקים שבמפה")
    time.sleep(pause)
    left = parse_left(fetch(BP_LEFT))
    if not left: raise Hold("רשימת העסקים שיצאו מהנחות פלוס ריקה או במבנה אחר")

    gone, flags = {}, []
    missing = sorted(set(ids) - site, key=int)
    if len(missing) > MAX_REMOVE: raise Hold(f"{len(missing)} עסקים נעלמו מהנחות פלוס בבת אחת")
    for i in missing:  # not in the sitemap is not enough: the business's own page has to be gone too
        time.sleep(pause)
        if probe(BP_PRODUCT.format(i)) in (404, 410): gone[i] = "העמוד שלו נמחק"
    by_name = {}
    for i, p in ids.items(): by_name.setdefault(norm(p["n"]), []).append(i)
    handled = [r for r in handled if r in {row_key(n, u) for n, _, u in left}]
    for name, about, until in left:
        m, k = by_name.get(norm(name), []), row_key(name, until)
        if until >= today or k in handled or not m: continue  # still valid until that day, or nothing to do
        if len(m) == 1 and m[0] in gone: handled.append(k); continue
        if len(m) == 1 and words(about):
            time.sleep(pause)
            if words(about)[:40] in words(fetch(BP_PRODUCT.format(m[0]))):
                gone[m[0]] = f"יצא מההסדר, ההנחה הייתה בתוקף עד {until:%d.%m.%Y}"; handled.append(k); continue
        flags.append(f"{name} יצא מהנחות פלוס, אבל לא ברור איזה עסק במפה זה (מספר {', '.join(m)}), אז לא הסרתי")
    if len(gone) > MAX_REMOVE: raise Hold(f"{len(gone)} עסקים יצאו מהנחות פלוס בבת אחת")

    archive = dict(archive)
    removed = [(ids[i]["n"], i, why) for i, why in gone.items()]
    for i, why in gone.items(): archive[i] = {"reason": why, "date": today.isoformat(), "page_gone": why == "העמוד שלו נמחק", "place": ids[i]}
    kept = [p for p in places if pid(p) not in gone]
    returned = []
    for i, a in list(archive.items()):  # its page is back and it is listed again
        if a["page_gone"] and i not in ids and i in site:
            time.sleep(pause)
            if probe(BP_PRODUCT.format(i)) == 200:
                kept.append(a["place"]); returned.append((a["place"]["n"], i)); del archive[i]
    return kept, archive, removed, returned, flags, handled


# ---------- files ----------
def load(f, default):
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default

def dump(f, o):
    f.write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

PLACES_RE = re.compile(r"(window\.PLACES\s*=\s*)(\[.*\])(;?\s*)$", re.S)

def report(today, done, held, flags, state):
    d = lambda s: datetime.date.fromisoformat(s).strftime("%d.%m.%Y")
    out = [f"# רענון אתר ההנחות, {today:%d.%m.%Y}", "", "## מה השתנה", ""]
    out += [f"- {x}" for x in done] or ["- שום דבר."]
    if held: out += ["", "## מקורות שלא התעדכנו השבוע", ""] + [f"- {n}: {why}. באתר נשארו הנתונים הקודמים." for n, why in held.items()]
    if flags: out += ["", "## כדאי לבדוק", ""] + [f"- {x}" for x in flags]
    out += ["", "## מתי כל חלק נבדק לאחרונה", ""]
    out += [f"- {n}: {d(x)}" for n, x in state["checked"].items()]
    out += [f"- {n}: {d(x)}, לא אוטומטי ({why})" for n, (x, why) in MANUAL.items()]
    return "\n".join(out) + "\n"

def main():
    dry, today = "--dry-run" in sys.argv, datetime.date.today()
    text = (ROOT / "places.js").read_text(encoding="utf-8")
    m = PLACES_RE.search(text)
    places, vouchers, archive = json.loads(m.group(2)), load(VOUCHERS_F, {}), load(LEFT_F, {})
    state = load(STATE_F, {"checked": {}, "flags": []})
    done, held, flags = [], {}, []

    def source(name, run):
        try:
            r = run()
        except Hold as e: held[name] = str(e)
        except Exception as e: held[name] = f"האתר לא ענה כמו שצריך ({type(e).__name__}: {e})"
        else:
            state["checked"][name] = today.isoformat()
            return r

    r = source("הייטקזון – אחוז ההנחה של כל שובר", lambda: check_vouchers(vouchers))
    if r:
        vouchers, changes, f = r; flags += f
        done += [f"הייטקזון, שובר {z}: {a}% → {b}%" for z, a, b in changes]
    r = source("הנחות פלוס – עסקים שיצאו", lambda: check_beplus(places, archive, today, state.get("left_handled", [])))
    if r:
        places, archive, removed, returned, f, state["left_handled"] = r; flags += f
        done += [f"הנחות פלוס, הוסר: {n} ({why}, מספר {i})" for n, i, why in removed]
        done += [f"הנחות פלוס, חזר: {n} (מספר {i})" for n, i in returned]

    new_flags = [x for x in flags if x not in state["flags"]]
    state["flags"] = flags
    rep = report(today, done, held, flags, state)
    print(rep)
    if not dry:
        if done:
            dump(VOUCHERS_F, vouchers); dump(LEFT_F, archive)
            (ROOT / "places.js").write_text(text[:m.start(2)] + json.dumps(places, ensure_ascii=False, separators=(",", ":")) + m.group(3), encoding="utf-8")
            for b in ("htzone_build.py", "max_executive_build.py"): subprocess.run([sys.executable, str(S / b)], check=True)
            idx = ROOT / "index.html"  # new ?v= so that phones do not keep the old data
            idx.write_text(re.sub(r"((?:places|htzone|max_executive)\.js\?v=)\d+", rf"\g<1>{int(time.time())}", idx.read_text(encoding="utf-8")), encoding="utf-8")
        dump(STATE_F, state); REPORT_F.write_text(rep, encoding="utf-8")
    return 1 if held or new_flags else 0


if __name__ == "__main__":
    sys.exit(main())
