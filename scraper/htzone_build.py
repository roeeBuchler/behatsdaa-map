#!/usr/bin/env python3
"""Build htzone.js from scraper/htzone_raw.tsv.

htzone.js holds the HTZone (הייטקזון) voucher places as window.HTZ and merges
them into window.PLACES when the page loads. It does not touch places.js, so
the regular build can rebuild places.js without losing HTZone.

Locations come from places.js itself: an exact street + number + city match
uses that branch's coordinates, otherwise the street or the city's centre is
used and the branch is marked approximate ("משוער").

Usage (from the repo root):
    python3 scraper/htzone_build.py            # reads scraper/htzone_raw.tsv
    python3 scraper/htzone_build.py other.tsv  # or another raw file
"""
import csv, json, re, statistics, sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
RAW = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "scraper" / "htzone_raw.tsv"
# What each voucher really costs: scraper/htzone_vouchers.json, which scraper/refresh.py updates every week.
# The discount is on buying the voucher, for PRO² status holders; the regular price has no discount.
# A voucher missing there (MultiZone, Super-MultiZone, ArmyZone, All Star, CardZone, BreakfastZone,
# FoodTruckZone, PetsZone, SpaZone) has no purchase page with a member discount, and SpaZone+ is sold
# at a fixed "special price" with no percentage. A business that takes only those stays on the map at 0%,
# with a link to the voucher's purchase page or, without one, to its list of businesses (NO_DISCOUNT).
# A voucher whose percent drops to 0 joins them, with a link to its purchase page.
ITEM = "https://www.htzone.co.il/item/{}"
_V = json.loads((ROOT / "scraper" / "htzone_vouchers.json").read_text(encoding="utf-8"))
VOUCHERS = {z: (v["percent"], v["item"]) for z, v in _V.items() if v["percent"] > 0}  # voucher: (percent off for PRO², purchase page item id)
ZONE_PAGE = "https://www.htzone.co.il/voucher-zone/{}"
NO_DISCOUNT = {  # voucher: its own page (purchase page where there is one, else the voucher's business list)
    "SpaZone+": ITEM.format(134720), "Super-MultiZone": ZONE_PAGE.format(11), "MultiZone": ZONE_PAGE.format(12),
    "ArmyZone": ZONE_PAGE.format(20), "All Star": ZONE_PAGE.format(16), "CardZone": ZONE_PAGE.format(14),
    "BreakfastZone": ZONE_PAGE.format(9), "FoodTruckZone": ZONE_PAGE.format(17), "PetsZone": ZONE_PAGE.format(26),
    "SpaZone": ZONE_PAGE.format(3), "All-InZone MSTAR": ZONE_PAGE.format(24), "FamilyZone": ZONE_PAGE.format(25),
}
NO_DISCOUNT.update({z: ITEM.format(v["item"]) for z, v in _V.items() if v["percent"] <= 0})
_GEO_F = ROOT / "scraper" / "htzone_geo.json"  # written by the parent project's geo_htzone.py (GovMap / Nominatim / Photon)
GEO_LOOKUP = json.loads(_GEO_F.read_text(encoding="utf-8")) if _GEO_F.exists() else {}
_KOS_F = ROOT / "scraper" / "htzone_kosher.json"  # {name: [k|n|p, source]} from the parent project's htz_kosher.py / hours_kosher.py
KOSHER_LOOKUP = json.loads(_KOS_F.read_text(encoding="utf-8")) if _KOS_F.exists() else {}
FOOD_ZONES = {"EatZone", "ChefZone", "FoodTruckZone"}
# a voucher that only some kinds of business take says what the business is
ZONE_CAT = {"BreakfastZone": "cafe", "SpaZone": "beauty", "SpaZone+": "beauty", "BabyZone": "kids",
            "VacationZone": "travel", "JoyZone": "leisure"}

# ---------- places.js ----------
def load_places():
    txt = (ROOT / "places.js").read_text(encoding="utf-8")
    m = re.search(r"window\.PLACES\s*=\s*(\[.*\]);?\s*$", txt, re.S)
    return json.loads(m.group(1))

def norm(s):
    s = re.sub(r"[‎‏⁦⁩​]", "", s or "")
    s = s.replace("״", '"').replace("׳", "'")
    s = re.sub(r"[\"'`.,;:()\[\]|/\\\-–]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()

CITY_FIX = {"תל אביב יפו": "תל אביב", "ת א": "תל אביב", "תא": "תל אביב", "יפו": "תל אביב",
            "תל אביב  יפו": "תל אביב", "קרית": "קריית"}
def ncity(c):
    c = norm(c)
    c = re.sub(r"^(קיבוץ|מושב|מושבה|כפר הנופש|ישוב|יישוב)\s+", "", c)
    c = c.replace("קרית ", "קריית ")
    return CITY_FIX.get(c, c)

def build_geo(places):
    exact, street, city = {}, defaultdict(list), defaultdict(list)
    for p in places:
        for b in p.get("b") or []:
            if b[0] is None or len(b) < 3: continue
            approx = len(b) > 4 and bool(b[4])
            a = b[2] or ""
            if "," not in a: continue
            st, c = a.rsplit(",", 1)
            c = ncity(c)
            if not c: continue
            city[c].append((b[0], b[1]))
            if approx: continue
            m = re.match(r"^(.*?)\s*(\d+)\s*$", norm(st))
            if m:
                exact[(norm(m.group(1)), m.group(2), c)] = (b[0], b[1])
                street[(norm(m.group(1)), c)].append((b[0], b[1]))
    med = lambda pts: (round(statistics.median(x for x, _ in pts), 6), round(statistics.median(y for _, y in pts), 6))
    return exact, {k: med(v) for k, v in street.items()}, {k: med(v) for k, v in city.items() if len(v) >= 2}

def geocode(addr, geo):
    exact, street, city = geo
    a = norm(re.sub(r"\(.*?\)", " ", addr))
    if not a or "פריסה ארצית" in a: return None
    a = ncity(a) if a.split(" ")[0] in ("קיבוץ", "מושב", "מושבה") else a
    words = a.split(" ")
    # find the city: the longest run of words at the end (or anywhere) that is a known city
    best = None
    for i in range(len(words)):
        for j in range(len(words), i, -1):
            c = ncity(" ".join(words[i:j]))
            if c in city and (best is None or j - i > best[1] - best[0] or (j - i == best[1] - best[0] and j > best[1])):
                best = (i, j, c)
    if not best: return None
    i, j, c = best
    st = " ".join(words[:i]).strip()
    m = re.match(r"^(?:רחוב |רח |שד |שדרות )?(.*?)\s*(\d+)\s*$", st)
    if m:
        s, n = norm(m.group(1)), m.group(2)
        if (s, n, c) in exact: return exact[(s, n, c)] + (False,)
        if (s, c) in street: return street[(s, c)] + (True,)
    return city[c] + (True,)

# ---------- categories ----------
RULES = [
    ("cafe", r"קפה|cafe|coffee|קונדיטור|גלידה|ice ?cream|מאפי|בייקרי|bakery|פטיסרי|עוגיות|cookies|pretzel|מלבייה|שוקולד"),
    ("travel", r"מלון|hotel|צימר|סוויט|וילה|villa|כפר הנופש|בקתות|נופש|ריטריט|אכסני|דירות|camp|קמפינג|חופשה|guest ?house|inn\b"),
    ("beauty", r"ספא|spa|קוסמטי|cosmetic|טיפוח|איפור|שיער|hair|ציפורנ|עיסוי|סבון|savon|soap|בושם|ריח"),
    ("kids", r"תינוק|baby|ילדים|kids|משחקי|צעצוע|הנקה|moms|לידה|הורים טריים"),
    ("leisure", r"פארק|park|מוזיאון|museum|באולינג|bowling|אסקייפ|escape|סדנ|workshop|קיר טיפוס|טיפוס|אקסטרים|extreme|טיול|tours?\b|סיור|חוות|farm|ג'אמפ|jump|לייזר|נינג'ה|ninja|קרח|גלריה|gallery|יאכטה|sail|שייט|סוסים|תיירות|אטרקצי|מדיטק|יוגה|מקעקע|קורס|school|בית ספר|צילום|אתגר|מתגלגלים|pub crawl"),
    ("grocery", r"יקב|winery|(?<![א-ת])יין|יינות|wine|בירה|beer|גבינ|מעדני|deli|(?<![א-ת])משק(?![א-ת])|תבלינ|דבש|distillery|מזקק|cold pressed|jusa|מיץ|קוקטייל"),
    ("fashion", r"תכשיט|jewel|אופנ|fashion|בגד|ביגוד|שמל|תיק|bags?\b|נעל|shoe|הלבשה|הלבשה תחתונה|גרביים|כובע|משקפי שמש|שעונ|watch|bracelet|צמיד|superdry|bimba|adidas|אדידס|לבוש|leather|עור"),
    ("home", r"ריהוט|רהיט|furniture|מגבות|towel|מצעים|bedding|linen|בית|home|עיצוב|design|קרמיק|ceram|כלי|נדנד|swing|ערסל|שטיח|תאורה|מנורה|בטון|עץ|wood|ארונות|משתלה|משתלת|גן|garden|טקסטיל|textile|פופים|מטבח"),
    ("health", r"ספורט|sport|כושר|fitness|פילאטיס|משקפ|אופטיק|לייזר רפואי|b-cure|רפוא|מרפא|צמחי מרפא|active|motion"),
    ("tech", r"אלקטרוני|מחשב|סלולר|גאדג|smart|חכמים|tech"),
]
FOOD_TERMS = r"במסעדה|מסעד|ביסטרו|bistro|בורגר|burger|המבורגר|פיצה|pizza|סושי|sushi|בר\b|bar\b|grill|גריל|שווארמה|פלאפל|מטבח|kitchen|טאקו|מקסיקנ|איטלקי|ראמן|נודלס|שף|chef|דגים|בשרים|סטייקיה|steak|לאונג'|lounge|פאב|pub"

# filed under food by the source but plainly not a restaurant or cafe (same list in the parent project's build.py)
NOT_FOOD = [("home", r"^משתל"), ("health", r"הולמס פלייס|holmes place"), ("grocery", r"מלכת הבירה"),
            ("leisure", r"באולינג|bowling|חוויה במשק|המצפה התת ימי|פארק רוי בוי|דני בוי")]
def not_food(name):
    return next((c for c, rx in NOT_FOOD if re.search(rx, name or "", re.I)), None)

def category(r, known):
    name, terms, zones = r["name"].lower(), r["terms"].lower(), r["zones"].split("|")
    if not_food(r["name"]): return not_food(r["name"])
    text = name + " " + terms
    for k in (nk(r["name"]), alias(r["name"])):
        if k in known: return known[k]
    if re.search(r"קפה|cafe|coffee|קונדיטור|גלידה|מאפי|bakery|cookies|pretzel|מלבייה", name): return "cafe"
    if FOOD_ZONES & set(zones) or re.search(FOOD_TERMS, text): return "food"
    for cat, rx in RULES:
        if re.search(rx, name): return cat
    for z in zones:
        if z in ZONE_CAT: return ZONE_CAT[z]
    if r["online"] and not r["location"]: return "online"
    return "other"

def kosher(r):
    t = r["name"] + " " + r["terms"]
    if re.search(r"לא כשר", t): return "n"
    if "KosherZone" in r["zones"].split("|") or re.search(r"כשר", t): return "k"
    return None

def nk(s):
    s = re.sub(r"\(.*?\)", " ", re.sub(r"[\u200e\u200f\u2066\u2069\u200b]", "", s or "").lower())
    return re.sub(r"[\s\-–'\"״׳.,&!]+", "", s)

def alias(s):
    s = re.sub(r"\(.*?\)", " ", re.sub(r"[\u200e\u200f\u2066\u2069\u200b]", "", s or "").lower())
    return nk(re.sub(r"^(רשת|מסעדת|מסעדות)\s+", "", s.split(" - ")[0].strip()))

def known_categories(places):
    """Category of a business that places.js already has, by name (same matching as htzone_merge.js)."""
    known = {}
    for p in places:
        for k in (nk(p["n"]), alias(p["n"])):
            if len(k) >= 3: known.setdefault(k, p["c"])
    return known

def host(u):
    try: h = urlsplit(u).netloc.lower()
    except ValueError: return ""
    return h[4:] if h.startswith("www.") else h

def deals(r, rank):
    """One discount line per voucher that is sold with a member discount, best first; each links to its purchase page."""
    zs = [z for z in r["zones"].split("|") if z in VOUCHERS]
    zs.sort(key=lambda z: (-VOUCHERS[z][0], rank[z]))  # highest discount, then the rarer voucher (it says more about the place)
    terms = (" · " + r["terms"][:120]) if r["terms"] else ""
    if zs:
        return [[VOUCHERS[z][0], f"הייטקזון – שובר {z}: {VOUCHERS[z][0]}% הנחה בקניית השובר לבעלי סטטוס PRO²{terms if i == 0 else ''}",
                 ITEM.format(VOUCHERS[z][1])] for i, z in enumerate(zs)]  # the business's terms once, on the first line
    # only vouchers that are not sold with a discount: say so, at 0%
    zs = sorted((z for z in r["zones"].split("|") if z in NO_DISCOUNT), key=lambda z: rank[z])
    return [[0, f"הייטקזון – שובר {z}: מתקבל כאן, אבל אין הנחה בקניית השובר (0%){terms if i == 0 else ''}",
             NO_DISCOUNT[z]] for i, z in enumerate(zs)]

def main():
    places = load_places()
    geo = build_geo(places)
    known = known_categories(places)
    rows = list(csv.DictReader(RAW.open(encoding="utf-8"), delimiter="\t"))
    out, stats = [], defaultdict(int)
    freq = defaultdict(int)
    for r in rows:
        for z in (r["zones"] or "").split("|"): freq[z] += 1
    rank = {z: (n, z) for z, n in freq.items()}
    for r in rows:
        r = {k: (v or "").strip() for k, v in r.items()}
        b = []
        if r["location"]:
            g = geocode(r["location"], geo)
            pre = GEO_LOOKUP.get(r["location"])  # street-level hit from geo_htzone.py beats a street median / city centre
            if pre and (not g or g[2]):
                g = (pre[0], pre[1], False)
            stats["geo_" + ("none" if not g else "approx" if g[2] else "exact")] += 1
            if g: b.append([g[0], g[1], r["location"], r["phone"], g[2]])
        else:
            stats["no_location"] += 1
        d = deals(r, rank)
        if d[0][0] == 0: stats["no_discount"] += 1
        e = {"n": r["name"], "c": category(r, known), "d": d, "w": r["website"],
             "o": bool(r["online"]), "b": b, "z": r["zones"]}
        if not b and (r["location"] or r["phone"]):
            b.append([None, None, r["location"], r["phone"], False])  # shown in the list, not on the map
        k = kosher(r)
        if not k and r["name"] in KOSHER_LOOKUP:
            k, e["kc"] = KOSHER_LOOKUP[r["name"]]
        if k and e["c"] in ("food", "cafe", "grocery"): e["k"] = k
        out.append(e)
        stats["cat_" + e["c"]] += 1
    js = ("// Generated by scraper/htzone_build.py from scraper/htzone_raw.tsv. Do not edit by hand.\n"
          "window.HTZ=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n"
          + (ROOT / "scraper" / "htzone_merge.js").read_text(encoding="utf-8"))
    (ROOT / "htzone.js").write_text(js, encoding="utf-8")
    print(f"htzone.js: {len(out)} places")
    for k in sorted(stats): print(f"  {k}: {stats[k]}")

if __name__ == "__main__":
    main()
