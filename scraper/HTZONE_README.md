# HTZone (הייטקזון) on the map

HTZone businesses live in `htzone.js`, separate from `places.js`, so `build.py`
can rebuild `places.js` without touching them. At page load `htzone.js` adds an
HTZone line to businesses that are already on the map and adds the rest as new
places (source filter "הייטקזון").

Refresh the list:

    pip install requests beautifulsoup4
    python3 scraper/htzone_scrape.py   # writes scraper/htzone_raw.tsv
    python3 scraper/htzone_build.py    # writes htzone.js

Run `htzone_build.py` again after `places.js` changes, so new locations and
categories are picked up. The scraper was written from the page layout seen in
December 2026. It is not part of the weekly refresh: HTZone's terms of use (14.4,
November 2026) ask for written permission before automated queries to the site.

## Discounts and links (checked 19 Dec 2026)

HTZone gives no discount at the business itself. The discount is on buying a
voucher (Zone voucher), for PRO² status holders, and each voucher has its own
rate. `htzone_vouchers.json` holds each voucher's rate and purchase page, and the
weekly refresh updates the rates (REFRESH_README.md). On 19 Dec 2026 they were:

| Voucher | PRO² discount | Purchase page |
|---|---|---|
| All-InZone, ChefZone, EatZone, KosherZone, GiftZone, CheersZone, BabyZone, JoyZone | 20% | see `htzone_vouchers.json` |
| VacationZone | 15% | https://www.htzone.co.il/item/113976 |
| SuperZone | 11% | https://www.htzone.co.il/item/105913 |

MultiZone, Super-MultiZone, ArmyZone, All Star, CardZone, BreakfastZone,
FoodTruckZone, PetsZone and SpaZone have no purchase page with a member
discount, and SpaZone+ is sold at a fixed price with no percentage. A business
that takes only those vouchers stays on the map at 0%, saying there is no
discount, and links to the voucher's purchase page or its list of businesses
(`NO_DISCOUNT`). Each discount line in `htzone.js` is `[percent, text, link]`,
one per voucher, and the page links every line to where you get it.
