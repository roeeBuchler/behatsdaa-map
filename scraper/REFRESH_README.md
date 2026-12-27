# The weekly refresh

`.github/workflows/refresh.yml` runs `scraper/refresh.py` every Sunday morning, commits what changed to
`main` and publishes the site. `refresh_report.md` is the report of the last run: what changed, what was
held back, what to look at, and when each part of the data was last checked.

| Source | Refreshed every week | Not refreshed, and why |
|---|---|---|
| HTZone | The discount of every Zone voucher, from HTZone's public interface for programs (`/mcp`, listed in its robots.txt) | Which businesses take each voucher. The site's terms (14.4) ask for written permission before automated queries, and the public interface does not have the lists |
| Be-Plus | Businesses that left come off the map: the club's public list of businesses that left, and its business sitemap | Percentages and new businesses. The site's terms (12.2) ask for written permission before copying content. New businesses are not reported either |
| Max Executive | Nothing | max's site stops automated visitors. See MAX_EXECUTIVE_README.md for a check by hand |
| Behatsdaa wallets | Nothing | Open only to signed-in members. No sign-in is kept in this repo or in the job |

## When something looks wrong

Each source stands alone. If one does not answer, or its answer does not look right (more than half of the
vouchers changed at once, more than 60 Be-Plus businesses gone in a week, less than 95% of the map's Be-Plus
businesses in the sitemap), the map keeps that source's previous data, the others still update, and the run
ends in red. It also ends in red the first time something new needs a look, such as a new HTZone voucher.

## Hand-checked data

Categories, kashrut and locations are never rewritten. A Be-Plus business that comes off the map is kept
whole in `be_plus_left.json`, and returns as it was if its page returns. To bring one back by hand, move its
`place` back into `places.js`.

## Changing things

- After a check by hand of a source in `MANUAL` (in `refresh.py`), update its date there.
- `htzone_vouchers.json` holds each voucher's percent and purchase page. For a new voucher, add it there and
  add its name to the `zones` of the businesses that take it in `htzone_raw.tsv`.

Run it by hand: `python3 scraper/refresh.py --dry-run`. Tests: `python3 -m unittest discover -s scraper`.
