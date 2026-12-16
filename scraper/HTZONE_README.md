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
December 2026 and has not been run against the live site yet.
