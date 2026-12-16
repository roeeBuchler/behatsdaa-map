#!/usr/bin/env python3
"""Scrape the HTZone (הייטקזון) voucher-zone lists into scraper/htzone_raw.tsv.

Each zone page lists the businesses where its voucher can be used. A business
can be in several zones; the "zones" column lists their voucher names, joined by "|".
Run it from your own computer, then rebuild htzone.js:

    pip install requests beautifulsoup4
    python3 scraper/htzone_scrape.py
    python3 scraper/htzone_build.py

It reads only the public /voucher-zone/<id> pages, which robots.txt allows
(robots.txt disallows /api/, the account pages and checkout, so it never
touches those). It waits between pages.

The card layout below was read from the live page in December 2026. If the
site changes its layout, the script stops with an error instead of writing a
half-empty file.
"""
import csv, re, sys, time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parent / "htzone_raw.tsv"
BASE = "https://www.htzone.co.il/voucher-zone/{}"
# page id -> voucher name. Every /voucher-zone/<id> that lists businesses (13 is a test page, 2 and 27+ are empty).
# 7 and 8 are ChefZone sold through partner stores, so they share its name.
ZONES = {10: "All-InZone", 1: "ChefZone", 7: "ChefZone", 8: "ChefZone", 5: "EatZone", 18: "KosherZone",
         3: "SpaZone", 19: "SpaZone+", 4: "GiftZone", 6: "SuperZone", 9: "BreakfastZone", 11: "Super-MultiZone",
         12: "MultiZone", 14: "CardZone", 15: "VacationZone", 16: "All Star", 17: "FoodTruckZone", 20: "ArmyZone",
         21: "CheersZone", 22: "BabyZone", 23: "JoyZone", 24: "All-InZone MSTAR", 25: "FamilyZone", 26: "PetsZone"}
HEADERS = {"User-Agent": "Mozilla/5.0 (discount map builder)", "Accept-Language": "he-IL,he;q=0.9"}
MORE = "לפרטים נוספים"        # text of the "more details" toggle inside every card
ONLINE = "מכובד באונליין"     # badge on cards that are also valid online

def text(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""

def parse_cards(html):
    """Return one dict per business card on a voucher-zone page."""
    soup = BeautifulSoup(html, "html.parser")
    cards = []
    for more in soup.find_all(string=lambda s: s and s.strip() == MORE):
        details = more.parent.parent          # <div>name</div><div><div>לפרטים נוספים</div><div>…info…</div></div>
        card = details.parent
        if card is None: continue
        name_el = details.find_previous_sibling()
        name = text(name_el)
        if not name or name == ONLINE: continue
        loc_img = details.find("img", alt="location")
        site_img = details.find("img", alt="website")
        tel = details.find("a", href=re.compile(r"^tel:"))
        location = text(loc_img.parent) if loc_img else ""
        site = site_img.find_parent("a").get("href", "").strip() if site_img and site_img.find_parent("a") else ""
        phone = text(tel)
        # the terms are the last text-only block of the info area
        terms = ""
        for el in reversed(details.find_all(["div", "span", "p"])):
            if el.find(["img", "a"]) or el.find(["div", "span", "p"]): continue
            t = text(el)
            if t and t != MORE and t != location: terms = t.lstrip("*").strip(); break
        cards.append({"name": name, "location": location, "phone": phone, "website": site,
                      "online": "1" if ONLINE in text(card) else "", "terms": terms})
    return cards

def key(name):
    return re.sub(r"[\s\-–'\"״׳.,()&\u200e\u200f\u2066\u2069\u200b]+", "", name.lower())

def main():
    rows, order = {}, []
    with requests.Session() as s:
        s.headers.update(HEADERS)
        for zid, z in ZONES.items():
            r = s.get(BASE.format(zid), timeout=60)
            r.raise_for_status()
            cards = parse_cards(r.text)
            print(f"{z} (/{zid}): {len(cards)} businesses", flush=True)
            if not cards and zid != 10:
                continue  # a voucher with no businesses listed right now
            if not cards:
                sys.exit(f"No business cards found on /voucher-zone/{zid}. The page layout may have changed; "
                         "nothing was written.")
            for c in cards:
                k = key(c["name"])
                if k not in rows:
                    rows[k] = dict(c, zones=set()); order.append(k)
                else:
                    for f in ("location", "phone", "website", "online", "terms"):
                        rows[k][f] = rows[k][f] or c[f]
                rows[k]["zones"].add(z)
            time.sleep(2)
    # keep the details of businesses already in the file (checked and geocoded before); take only their vouchers from this run
    # ponytail: an address HTZone later changes stays stale; delete the file for a clean scrape
    prev = {}
    if OUT.exists():
        for p in csv.DictReader(OUT.open(encoding="utf-8"), delimiter="\t"):
            for k in (key(p["name"]), key(p["name"].split(" - ")[0])): prev.setdefault(k, p)
    for k in order:
        r = rows[k]
        if r["location"].startswith("http"): r["location"] = ""   # the website link, not an address
        r["location"] = r["location"].replace("’", "'")
        p = prev.get(k) or prev.get(key(r["name"].split(" - ")[0]))
        if p:
            for f in ("name", "location", "phone", "website", "terms"): r[f] = p[f] or r[f]
    # one row per business: "משייה" (ChefZone page) and "משייה - Mashya" (All-InZone page) are the same place
    merged = {}
    for k in order:
        r = rows[k]; m = merged.setdefault(key(r["name"]), r)
        if m is not r:
            m["zones"] |= r["zones"]
            for f in ("location", "phone", "website", "online", "terms"): m[f] = m[f] or r[f]
    rows, order = merged, list(merged)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["name", "location", "phone", "website", "online", "terms", "zones"])
        for k in order:
            r = rows[k]
            w.writerow([r["name"], r["location"], r["phone"], r["website"], r["online"], r["terms"],
                        "|".join(z for z in dict.fromkeys(ZONES.values()) if z in r["zones"])])
    print(f"wrote {len(order)} businesses to {OUT}")

if __name__ == "__main__":
    main()
