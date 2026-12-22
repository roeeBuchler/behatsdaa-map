# MCP server for the discount map

A remote MCP server (streamable HTTP) that lets Claude, or any MCP client, search the
places on https://roeebuchler.github.io/behatsdaa-map/ . Read-only, no sign-in.
It runs on Cloudflare Workers (free plan).

Live connector URL: https://discount-map-mcp.roee-agents.workers.dev/mcp

The server reads `places.js`, `htzone.js` and `max_executive.js` from the live site and runs the same
merges the page runs, so it shows exactly what the map shows. It checks the site for changes
every 2 minutes, skipping GitHub Pages' and Cloudflare's caches, so updating the site's data needs
no redeploy. Each discount comes with `link`: where it is taken (the HTZone voucher's page, the
Be-Plus page, the Behatsdaa site or max's benefit page), the same link the map shows.

## Tools

| Tool | What it does |
|---|---|
| `search_deals` | Search by name (Hebrew or English), category, program (behatsdaa / be-plus / htzone / max-executive), city, minimum %, kashrut, online. |
| `find_nearby` | Places near a latitude/longitude or an address (OpenStreetMap lookup), nearest first, same filters. |
| `get_place` | Every discount, branch, phone, map link and website of one place. |
| `list_categories` | Categories and programs with counts, and when the data was last loaded. |

## Redeploying after a code change

Only needed when `mcp/src/index.js` changes.

- From a computer: `cd mcp && npm install && npx wrangler login && npm run deploy`.
- Automatic from GitHub: add repository secrets `CLOUDFLARE_API_TOKEN` (template
  "Edit Cloudflare Workers") and `CLOUDFLARE_ACCOUNT_ID`. Then every push to main that
  changes `mcp/` redeploys. Without the secrets the workflow skips instead of failing.
- Or ask Claude with the Cloudflare connector to redeploy it.

## Local test

```
cd mcp
npm install
npm run dev          # serves http://127.0.0.1:8787/mcp, reading the live site
npm test             # in a second terminal: official MCP SDK client, 17 checks
```

To test against a local copy of the site, set `SITE_URL` (e.g. in `.dev.vars`) to its address.
