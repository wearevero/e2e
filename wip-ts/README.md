# wip-ts

TypeScript port of the WIP scraper: logs in to the WIP system, scrapes the filling, komponen and loss reports, and saves each to `<report>-YYYY-MM-DD.xlsx`. Scraping only — for the full pipeline to TRX files use [`../wip`](../wip/).

Uses `puppeteer-core` with the installed Chrome (no chromedriver).

## Setup

```bash
npm install            # or: bun install / pnpm install
cp env.example .env    # set WEB_URL, EMAIL, PASSWORD, CHROME_PATH, OUTPUT_DIR
```

| Variable | Meaning |
|---|---|
| `WEB_URL`, `EMAIL`, `PASSWORD` | WIP system login |
| `CHROME_PATH` | Path to `chrome.exe` |
| `OUTPUT_DIR` | Where the `.xlsx` files are written |
| `HEADLESS` | `true` = no browser window (default) |
| `CONCURRENCY` | Pages scraped in parallel (default 3) |

## Usage

```bash
just run 2026-12-04       # all reports
just loss 2026-12-04      # one report: filling | komponen | loss
```

Without a date you are prompted for one. Without `just`: `npx tsx src/index.ts loss 2026-12-04`.
