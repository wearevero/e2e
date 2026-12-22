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
| `just komponen [date]` | scrape + process komponen only (asks for the SEG2 and PNR invoices) |
| `just tarik [date] [report…]` | scrape only |
| `just proses [date] [report…]` | process existing raw data again (empty date = latest) |
| `just status [date]` | list the files of a date |
| `just driver [--latest]` | check / update chromedriver |
| `just open` | open the `data` folder |
| `just setup` | install or repair |

Without `just`: `.venv\Scripts\wip.exe run kemarin` (`wip --help`).

Komponen asks for two invoice numbers in the terminal. Pass them to skip the prompt: `wip run kemarin komponen --inv-seg2 BK00151-3210 --inv-pnr BK00314-305`. Enter on an empty prompt leaves the invoice blank.

A failed or empty report does not stop the others; failures are listed at the end and the exit code is non-zero.

### Speed and recovery

- **Fast scraping** (default): pages are fetched 4 at a time inside the logged-in Chrome instead of being opened one by one. The first page with data is checked against the classic reader; on any mismatch it falls back to classic by itself. `--klasik` forces the old one-page-at-a-time mode.
- **Pipelined processing** (`run`): each report is processed in its own Excel as soon as its raw file is saved, while the next report is still being scraped. Komponen waits until scraping is done when it has to ask for invoices in the terminal.
- **Open files do not fail the run.** Before starting, `run`/`tarik`/`proses` check every file they will write; if one is open in Excel it says which and waits until you close it (max `WIP_LOCK_WAIT` seconds, default 300), then continues from that step. A busy Excel (COM "call rejected") is retried twice.
- **Redo only what failed.** At the end a failed run prints the exact command, e.g. `wip proses 2026-12-07 komponen` or `wip run 2026-12-07 loss --lanjut`. `--lanjut` keeps raw files that already exist and only scrapes the missing ones (web: tick *Lanjutkan*).
- Chrome crashes are recovered by reopening the browser (max 2× per report).
- **All or nothing:** sections that fail are read once more; if any still fails, the report is not saved or processed and the run ends as failed, naming the sections. A refused login stops the run right away.

## Output

```
data/2026/2026-12/2026-12-04/
├── raw/       filling-2026-12-04.xlsx, loss-…, komponen-…    scraped
├── filling/   1. DATA IN FILLING TEM IN NEW.xlsx, 2. TRX IN FILLING TEM IN NEW.xls     ← upload
├── loss/      3. DATA OUT LOSS ALL SECTION.xlsx,  4. TRX OUT (Template).xls           ← upload
└── part/      1. DATA IN PART ALL SECTION.xlsx,   2. TRX IN PART All SECTION FIX2.xls ← upload
```

Every date folder gets a copy of `templates/`; the originals are never modified. Date folders made before the rename (`data-in-filling-tem.xlsx`, `trx-in-part.xls`, …) are renamed to these names the next time they are processed. Processing can be re-run at any time — close the Excel files first.

### What processing does

- **filling** — pastes raw rows into `DATA`, lets Excel calculate `IN FILLING TEM`, takes every row with a barcode, and writes the TRX IN file: date, barcode, `WPIT-YYMMDD-SEG2`, `PFO-YYMMDD-SEG2`, QTY 2…KET 6 into *Trx IN Berat Metal*…*Ket 6*.
- **loss** — pastes raw rows into `DATA`, de-duplicates `ID 1` into `REMOVE DUPLIKAT` and `TRANSACTION`, sets the date on the four `UPLOAD` sheets, takes every row whose `TOTAL` is not 0, and writes the TRX OUT file with QTY 2…KET 6 in *Trx Out Berat Metal*…*Ket 6*.
- **komponen** — pastes raw rows into `DATA`, de-duplicates `ID 1` into `REMOVE DUPLIKAT` and `UPLOAD PART IN` (empty rows below removed), sets the date in `C1`, writes the SEG2 invoice into *INV 3* (PART IN > 0) and the PNR invoice into *INV 6* (PURE METAL > 0), then writes the TRX IN PART file: barcode, No Dokumen, ExDokBC, METAL IN…KET 6 into *Trx IN Berat Metal*…*Ket 6*, *Diamond*…*Ket 4* emptied. A negative *Trx IN Berat Part* / *Stone* moves to *Trx Out Berat Part* / *Stone* as a positive value with its invoice and ket; the other rows of those Trx Out columns are 0 (`0.0000`). The raw file has no date column — the date comes from the file name.

## Project layout

```
service/
├── cli.py            `wip` command
├── config.py         paths and .env
├── workspace.py      per-date folders
├── excel.py          Excel (COM) helpers
├── scraper/          login, table scraping, chromedriver updater
│   └── reports.py    reports and their sections
└── processing/       filling.py, loss.py, komponen.py — column positions at the top of each file
templates/            original Excel templates
scripts/setup.ps1     machine setup
```

To add a processor: create `service/processing/<name>.py` with `NAME` and `run(day, raw, **options)`, then register it in `processing/__init__.py`.

## Security

`.env` (login), `data/` (production data), `drivers/`, `.venv/` and logs are gitignored. Credentials are read only from `.env`; never put them in code.
