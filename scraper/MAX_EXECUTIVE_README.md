# Max Executive gift card on the map

The chains that take the Max Executive gift card live in `max_executive.js`,
separate from `places.js` and `htzone.js`. At page load, after `htzone.js`, it
adds a Max Executive line to chains that are already on the map and adds the
rest as new places (source `m`, filter chip "Max Executive").

To change a chain, its terms or its branches, edit
`scraper/max_executive.json` and run:

    python3 scraper/max_executive_build.py       # writes max_executive.js
    python3 scraper/max_executive_build.py -v    # also prints every branch it located

Run it again after `places.js` or `htzone.js` changes. It stops if a chain
named in `"on"` is no longer on the map under that name.

## The discount (checked 22 Dec 2026)

16.5% off the amount loaded on the card, for Max Executive cardholders, from
https://www.max.co.il/benefits/clubbenefits/gfexecutive: up to 1,000 NIS per
load and 2,500 NIS a month. It is not a price cut at the till. max can change
the rate and the chains without notice.

The chains and the terms of each one come from max's two lists, for the
physical and the digital card, linked on that page. They are the same except
"מרכז הלבשה", which is only on the digital list. Mango is named on the page
but is on neither list, so it is left out.

Two names that are easy to get wrong:

- "עמנואל" is the fashion chain emanuel.co.il, not "ארנקי עמנואל"
  (emanuel-online.com), which HTZone has. A published copy of max's gift card
  list shows the fashion chain's logo, and its terms fit it too.
- "BOSS" is the place "בוס" that Behatsdaa already has: Factory 54 runs the
  shops and lists them at the same addresses.

## Fields in max_executive.json

- `on`: exact names of the chain's places on the map. Never matched by
  similarity, and Be-Plus places are skipped, because unrelated businesses
  share these names.
- `terms`: the chain's own terms. `general: false` leaves out the general
  "not on the chains' sites or in outlets" line, where max says otherwise.
- `b`: branches as `[address, phone, words]`. Used only when the map has no
  located branch for the chain. The location is taken from places already on the
  map at that address, or from those holding all of `words`. Without one it is
  the street or city centre and marked approximate. `null` for `words` keeps
  the branch off the map.

Branches come from the chains' own sites: Home Center, Etzmaleh, Lady Comfort,
Havaianas, הבורסה לתכשיטים, מרכז הלבשה, Astral, עמנואל, Longchamp, Tous,
Desigual, and A.L.M (its accessibility PDF, which has no date). Sunglass Hut is
from sherutplus.com, which copies Fox Group's list of November 2025.
Birkenstock is from the malls and press, and has more shops than the two here.
