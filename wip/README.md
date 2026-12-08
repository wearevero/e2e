# wip

Scrapes the daily WIP reports (filling, loss, komponen) from the WIP system and turns them into TRX files ready to upload. One command, end to end.

```powershell
just run kemarin
```

## Requirements

Windows, Microsoft Excel (the templates' formulas do the calculation), Google Chrome. Python and `just` are installed by setup.

## Setup

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Setup installs Python and `just` (winget) if missing, creates `.venv`, installs the `wip` command, asks once for `WEB_URL`, `EMAIL` and `PASSWORD` and stores them in `.env`, and downloads the chromedriver that matches Chrome. Safe to re-run: `just setup`.

## Usage

`date`: `2026-12-04`, `04-12-2026`, `kemarin` (yesterday), `hari-ini` (today). Empty = today.
`report`: `filling`, `loss`, `komponen`. Empty = all.

| Command | Does |
|---|---|
| `just run [date] [report…]` | scrape + process into TRX files |
| `just filling [date]` | scrape + process filling only |
| `just loss [date]` | scrape + process loss only |
| `just komponen [date]` | scrape komponen only (no processing yet) |
| `just tarik [date] [report…]` | scrape only |
| `just proses [date] [report…]` | process existing raw data again (empty date = latest) |
| `just status [date]` | list the files of a date |
| `just driver [--latest]` | check / update chromedriver |
| `just open` | open the `data` folder |
| `just setup` | install or repair |

Without `just`: `.venv\Scripts\wip.exe run kemarin` (`wip --help`).

A failed or empty report does not stop the others; failures are listed at the end and the exit code is non-zero.

## Output

```
data/2026/12-desember/2026-12-04/
├── raw/       filling-2026-12-04.xlsx, loss-…, komponen-…    scraped
├── filling/   data-in-filling-tem.xlsx, trx-in-filling-tem.xls   ← upload
├── loss/      data-out-loss.xlsx,       trx-out-loss.xls         ← upload
└── part/      template copy, not processed yet
```

Every date folder gets a copy of `templates/`; the originals are never modified. Processing can be re-run at any time — close the Excel files first.

### What processing does

- **filling** — pastes raw rows into `DATA`, lets Excel calculate `IN FILLING TEM`, takes every row with a barcode, and writes the TRX IN file: date, barcode, `WPIT-YYMMDD-SEG2`, `PFO-YYMMDD-SEG2`, QTY 2…KET 6 into *Trx IN Berat Metal*…*Ket 6*.
- **loss** — pastes raw rows into `DATA`, de-duplicates `ID 1` into `REMOVE DUPLIKAT` and `TRANSACTION`, sets the date on the four `UPLOAD` sheets, takes every row whose `TOTAL` is not 0, and writes the TRX OUT file with QTY 2…KET 6 in *Trx Out Berat Metal*…*Ket 6*.

## Project layout

```
src/wip/
├── cli.py            `wip` command
├── config.py         paths and .env
├── workspace.py      per-date folders
├── excel.py          Excel (COM) helpers
├── scraper/          login, table scraping, chromedriver updater
│   └── reports.py    reports and their sections
└── processing/       filling.py, loss.py — column positions at the top of each file
templates/            original Excel templates
scripts/setup.ps1     machine setup
```

To add a processor: create `src/wip/processing/<name>.py` with `NAME` and `run(day, raw)`, then register it in `processing/__init__.py`.

## Security

`.env` (login), `data/` (production data), `drivers/`, `.venv/` and logs are gitignored. Credentials are read only from `.env`; never put them in code.
