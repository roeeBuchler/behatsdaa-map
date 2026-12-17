# MCP server for the discount map

A remote MCP server (streamable HTTP) that lets Claude, or any MCP client, search the
places on https://roeebuchler.github.io/behatsdaa-map/ . Read-only, no sign-in.
It runs on Cloudflare Workers (free plan is enough).

The data is built from the site's own `places.js` and `htzone.js` with the same HTZone
merge the page runs, so the server shows exactly what the map shows.

## Tools

| Tool | What it does |
|---|---|
| `search_deals` | Search by name (Hebrew or English), category, program (behatsdaa / be-plus / htzone), city, minimum %, kashrut, online. |
| `find_nearby` | Places near a latitude/longitude or an address (OpenStreetMap lookup), nearest first, same filters. |
| `get_place` | Every discount, branch, phone, map link and website of one place. |
| `list_categories` | Categories and programs with counts, and when the data was built. |

## Deploy (once)

Option A, from your computer:

```
cd mcp
npm install
npx wrangler login
npm run deploy
```

Wrangler prints the address, `https://discount-map-mcp.<your-subdomain>.workers.dev`.
The connector URL is that address plus `/mcp`.

Option B, automatic from GitHub: add two repository secrets (Settings > Secrets and
variables > Actions): `CLOUDFLARE_API_TOKEN` (Cloudflare dashboard > My Profile > API Tokens >
template "Edit Cloudflare Workers") and `CLOUDFLARE_ACCOUNT_ID`. Then run
"Deploy MCP server" in the Actions tab. After that, every push to main that changes
`places.js`, `htzone.js` or `mcp/` redeploys by itself, so the connector stays current.
Until both secrets exist, the workflow skips the deploy instead of failing.

## Local test

```
cd mcp
npm install
npm run dev          # builds src/data.json and serves http://127.0.0.1:8787/mcp
npm test             # in a second terminal: official MCP SDK client, 16 checks
```

`src/data.json` is generated, not committed.
