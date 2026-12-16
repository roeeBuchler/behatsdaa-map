#!/usr/bin/env python3
"""Scrape the HTZone (הייטקזון) voucher-zone lists into scraper/htzone_raw.tsv.

Each zone page lists the businesses where its voucher can be used. A business
can be in several zones; the "zones" column keeps a letter for each one.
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
# zone letter -> page id. All-InZone lists every business; the others mark which zone a business is in.
ZONES = {"A": 10, "E": 5, "K": 18, "G": 4}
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
    return re.sub(r"[\s\-–'\"״׳.,()&]+", "", name.lower())

def main():
    rows, order = {}, []
    with requests.Session() as s:
        s.headers.update(HEADERS)
        for z, zid in ZONES.items():
            r = s.get(BASE.format(zid), timeout=60)
            r.raise_for_status()
            cards = parse_cards(r.text)
            print(f"zone {z} (/{zid}): {len(cards)} businesses")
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
            time.sleep(3)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["name", "location", "phone", "website", "online", "terms", "zones"])
        for k in order:
            r = rows[k]
            w.writerow([r["name"], r["location"], r["phone"], r["website"], r["online"], r["terms"],
                        "".join(sorted(r["zones"]))])
    print(f"wrote {len(order)} businesses to {OUT}")

if __name__ == "__main__":
    main()
