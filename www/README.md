# www

A small web UI to run the automation tools from the browser instead of typing commands. Built with [11ty](https://www.11ty.dev/) and Liquid templates, plus a dependency-free Node server that runs the scripts and streams their output live.

The CLIs are unchanged: every tool still runs from its own folder with `just` or `python`. Each tool page shows the exact command it runs, so you can copy it to a terminal.

## Run

Requires Node 18+ and [`just`](https://github.com/casey/just) (optional).

```bash
cd www
just setup        # once: pnpm install
just              # node server.js  ->  http://localhost:4321
```

`just dev` rebuilds the pages whenever a template or `tools.json` changes. Set `PORT` to use another port.

Each tool still needs its own setup (e.g. `just setup` in `image/` and `wip/`). The server uses a tool's `.venv` when it exists and falls back to the system Python.

## What it does

- One page per tool, generated from `src/_data/tools.json`, with a form for its options.
- **Jalankan** starts the script; output streams into the page. **Hentikan** stops it (including child processes).
- Fields remember their last values in the browser, and **Pilih…** browses folders on this machine.
- Recent runs are listed on the home page and per tool; a tool cannot be started twice at once.
- Look: dark/light theme (toggle in the rail), Ctrl+K searches the tools, styled after the JoyCo Hub components with `#1337FF` as primary (set in `site.json`).

## Adding or changing a tool

Edit `src/_data/tools.json` only; pages and the server both read it.

```jsonc
{
  "id": "image-compress", // URL: /t/image-compress/
  "group": "image", // one of "groups"
  "title": "Kompres ke WebP",
  "summary": "One line shown on the card and page.",
  "cwd": "image", // working folder, relative to the repo root
  "platform": "win32", // optional: only runnable on this OS
  "longRunning": true, // optional: a server/app that runs until stopped
  "link": "http://localhost:8501", // optional: "open app" button while running
  "run": [
    "{py:image}",
    "img.py",
    "compress",
    "{sumber}",
    "{tujuan}",
    { "args": ["--kualitas", "{kualitas}"] }, // dropped when kualitas is empty
    { "when": "timpa", "args": ["--timpa"] }, // only when the checkbox is on
    {
      "when": "jenis~komponen",
      "keepEmpty": true,
      "args": ["--inv-pnr", "{inv_pnr}"],
    },
  ],
  "fields": [
    {
      "name": "sumber",
      "label": "Folder gambar",
      "type": "path",
      "required": true,
    },
    {
      "name": "kualitas",
      "label": "Kualitas",
      "type": "number",
      "default": 80,
      "min": 1,
      "max": 100,
    },
  ],
}
```

`run` tokens:

| Token                             | Becomes                                                                                                      |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `{name}`                          | the field value; a multi-select spreads into several arguments; dropped if empty                             |
| `{py:dir}`                        | `dir/.venv` Python if present, else the system Python                                                        |
| `{bash}`                          | Git Bash on Windows, `bash` elsewhere                                                                        |
| `{ "when": cond, "args": [...] }` | a group added only when `cond` holds and all its fields are filled (`keepEmpty` passes empty values as `""`) |

Field types: `text`, `path`, `date`, `datetime`, `number`, `select`, `multi`, `checkbox`. Options: `label`, `required`, `default`, `placeholder`, `help`, `options` (select/multi), `min`/`max`/`step` (number), `showIf`.

Conditions (`when`, `showIf`): `name` (filled/checked), `!name`, `name=a|b`, `name!=a|b`, `name~value` (multi contains value).

## Security

The server listens on `127.0.0.1` only and runs nothing but the commands in `tools.json`. Arguments are passed as a list, never through a shell, select values must match their options, and values starting with `-` are rejected. Requests from other hosts or other web pages are refused.

To open it to the local network, set `HOST=0.0.0.0` and `ALLOW_HOSTS=<ip>:<port>`. Anyone who can reach it can then run these tools on this machine, so do that only on a trusted network, and turn on the login below.

### Login

The server reads `www/.env` at start (gitignored). Copy `.env.example` and set a password:

```
E2E_USER=admin
E2E_PASSWORD=<your password>
# E2E_SESSION_HOURS=12
```

With `E2E_PASSWORD` set, every page and API call needs a sign-in at `/login/`. The session is an HttpOnly, SameSite=Strict cookie kept in memory, so restarting the server signs everyone out. After 5 wrong passwords from one address, sign-in is locked for 5 minutes. The log-out button sits at the bottom of the left rail. Without `E2E_PASSWORD` the UI stays open and the server says so at start. Environment variables set in the shell work too and take precedence over `.env`.

`.env` and `server.js` are read only when the server starts. `just dev` (`--dev`) restarts the server automatically when either file changes, and that also stops any running jobs. With `just` / `pnpm start`, restart the server yourself after changing them.

## Layout

```
www/
├── server.js              HTTP server: static files, /api/run, live log (SSE), folder browser
├── eleventy.config.js
├── Justfile
└── src/
    ├── _data/tools.json   the tool definitions (groups carry code, icon, summary)
    ├── _data/site.json    brand, primary colour (#1337FF), UI copy
    ├── _data/env.js       build-time platform info
    ├── _includes/         layout, rail, nav, page-head, tile, field, runs, badge, icon, command
    ├── index.liquid       home: all tools + recent runs
    ├── login.liquid       sign-in page (standalone, no rail)
    ├── tool.liquid        one page per tool (pagination over tools.json)
    └── assets/            app.css, app.js
```
