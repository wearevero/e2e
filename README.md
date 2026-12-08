# e2e

Automation tools for repetitive daily work. Each tool lives in its own directory, runs on its own, and has its own README.

| Directory | What it does | Stack |
|---|---|---|
| [`wip/`](wip/) | Scrapes WIP reports and turns them into upload-ready TRX files | Python, Selenium, Excel |
| [`wip-ts/`](wip-ts/) | Scrapes the same WIP reports to Excel (TypeScript port) | Node, Puppeteer |
| [`invoice/int/`](invoice/int/) | Converts proforma invoices into customs invoices (web UI) | Python, Streamlit |
| [`backup/`](backup/) | Scheduled folder and MySQL backups with retention | PowerShell, Bash |
| [`image/`](image/) | Batch compress, resize and rename images | Python, Pillow |
| [`pull-file/`](pull-file/) | Copy a list of files, or files by date, to another folder | Bash, PowerShell |

## Rules

- One tool per directory. Setup and usage go in that directory's README.
- Secrets go in `.env` (gitignored). Commit only `.env.example`.
- Do not commit generated output, logs, or downloaded binaries.
