"""Selenium: open Chrome, log in, and read the report table of every section.

If Chrome or chromedriver dies mid-run, the session is restarted (new Chrome + login) and
the section that failed is read again, so one crash does not lose the whole report.
"""

from __future__ import annotations

import time
from typing import Callable

from selenium import webdriver
from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By

from . import ui

TABLE_SELECTORS = ["td.judul > table > tbody", "table > tbody", ".judul table tbody", "table tbody"]
PAGE_WAIT = 3          # seconds after a page load before reading it
LOGIN_WAIT = 20        # seconds for the login form to go away after submitting it
MAX_RESTARTS = 2       # per report

# One round trip instead of one per cell: find the table, drop the header and footer rows,
# and return the visible text of every cell. Rows flash yellow for a moment so a person
# watching can follow along (without blocking the script).
READ_TABLE_JS = r"""
const selectors = arguments[0];
let body = null;
for (const s of selectors) { body = document.querySelector(s); if (body) break; }
if (!body) return null;
const rows = [...body.querySelectorAll('tr')];
if (rows.length <= 2) return [];
const data = rows.slice(1, -1);
for (const r of data) { r.style.outline = '2px solid red'; r.style.backgroundColor = 'yellow'; }
setTimeout(() => { for (const r of data) { r.style.outline = ''; r.style.backgroundColor = ''; } }, 1200);
const clean = (t) => t.replace(/ /g, ' ').replace(/[ \t]+/g, ' ').replace(/\s*\n\s*/g, '\n').trim();
return data
  .map((r) => [...r.querySelectorAll('td')].map((c) => clean(c.innerText)))
  .filter((cells) => cells.length);
"""

_DEAD_HINTS = ("session deleted", "invalid session id", "chrome not reachable", "disconnected",
               "target window already closed", "no such window", "tab crashed", "not connected to devtools",
               "max retries exceeded", "failed to establish a new connection", "connection refused",
               "connection aborted", "actively refused")


class DriverLost(Exception):
    """Chrome or chromedriver stopped responding."""


class LoginFailed(Exception):
    """The system still shows the login form after logging in."""


class LoggedOut(Exception):
    """A report page came back as the login form."""


class Incomplete(Exception):
    """Some sections of a report could not be read, so the report must not be used."""

    def __init__(self, sections: list[str], total: int):
        self.sections, self.total = sections, total
        super().__init__(f"{len(sections)} dari {total} bagian gagal: {', '.join(sections)}")


def is_dead(error: BaseException) -> bool:
    """True when the error means the browser session is gone (not just a bad page)."""
    if isinstance(error, (InvalidSessionIdException, NoSuchWindowException, ConnectionError)):
        return True
    text = f"{type(error).__name__} {error}".lower()
    return any(hint in text for hint in _DEAD_HINTS)


def create_driver(chromedriver: str) -> webdriver.Chrome:
    with ui.Activity("[cyan]membuka Chrome[/cyan] [dim]· chromedriver[/dim]", gutter=False):
        options = Options()
        options.add_argument("--start-maximized")
        options.add_experimental_option("excludeSwitches", ["enable-logging"])
        driver = webdriver.Chrome(service=Service(chromedriver), options=options)
    ui.ok("Chrome siap", f"v{driver.capabilities.get('browserVersion', '?')}")
    return driver


def login(driver, url: str, email: str, password: str) -> None:
    started = time.monotonic()
    try:
        with ui.Activity(f"[cyan]login[/cyan] [dim]· {url}[/dim]", gutter=False):
            driver.get(url)
            time.sleep(2)
            driver.find_element(By.NAME, "email").send_keys(email)
            driver.find_element(By.NAME, "password").send_keys(password)
            driver.find_element(By.TAG_NAME, "form").submit()
            time.sleep(2)
            deadline = time.monotonic() + LOGIN_WAIT
            while driver.find_elements(By.NAME, "password"):
                if time.monotonic() > deadline:
                    raise LoginFailed("form login masih tampil: cek EMAIL / PASSWORD di wip/.env, "
                                      "atau sistem sedang lambat")
                time.sleep(0.5)
        ui.ok(f"Login sebagai [bold white]{email}[/bold white]",
              ui.format_duration(time.monotonic() - started))
    except Exception as e:
        ui.fail("Login gagal", str(e))
        raise


class Session:
    """A logged-in Chrome that can be reopened when it dies."""

    def __init__(self, chromedriver: str, url: str, email: str, password: str):
        self._args = (chromedriver, url, email, password)
        self.driver = None
        self.restarts = 0

    def start(self) -> None:
        chromedriver, url, email, password = self._args
        self.driver = create_driver(chromedriver)
        login(self.driver, url, email, password)

    def restart(self) -> None:
        self.quit()
        self.restarts += 1
        self.start()

    def alive(self) -> bool:
        try:
            self.driver.current_window_handle
            return True
        except Exception:
            return False

    def quit(self) -> None:
        if self.driver is not None:
            try:
                self.driver.quit()
            except Exception:
                pass  # already gone
            self.driver = None


# ---------------------------------------------------------------------------
# Classic mode: open the page in the tab and read the rendered table
# ---------------------------------------------------------------------------

NO_TABLE = object()    # the page loaded fine but has no table

PAGE_STATE_JS = r"""
const selectors = arguments[0];
const ready = document.readyState === 'complete';
const table = selectors.some((s) => document.querySelector(s));
const error = document.documentElement.outerHTML.toLowerCase().includes('error') || document.title.includes('404');
const login = !!document.querySelector('input[name=password]');
return [ready, table, error, login];
"""


def _read_section(driver, url: str):
    """Rows of one section; None when the page shows an error, NO_TABLE when it has no table.
    Raises LoggedOut on the login form, and the Selenium error when the driver is gone.

    Waits until the table is there (at most PAGE_WAIT seconds) instead of always sleeping.
    """
    driver.get(url)
    deadline = time.monotonic() + PAGE_WAIT
    while True:
        ready, table, error, login = driver.execute_script(PAGE_STATE_JS, TABLE_SELECTORS)
        if login:
            raise LoggedOut(url)
        if (ready and table) or time.monotonic() > deadline:
            break
        time.sleep(0.2)
    if error:
        return None
    rows = driver.execute_script(READ_TABLE_JS, TABLE_SELECTORS)
    return NO_TABLE if rows is None else rows


# ---------------------------------------------------------------------------
# Fast mode: fetch() the report pages from inside the logged-in Chrome, several at once,
# and parse them without rendering. Checked against classic mode once per report.
# ---------------------------------------------------------------------------

FAST_PARALLEL = 4
FETCH_TIMEOUT_MS = 120_000

FETCH_JS = r"""
const [urls, selectors, timeoutMs, done] = arguments;
// like the rendered innerText: source whitespace collapses to one space, <br> stays a line break
const cell = (td) => {
  td.querySelectorAll('br').forEach((br) => br.replaceWith('\u0001'));
  return td.textContent.replace(/\s+/g, ' ').replace(/ ?\u0001 ?/g, '\n').trim();
};
async function one(url) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(url, { credentials: 'include', signal: ctrl.signal });
    const html = await res.text();
    const doc = new DOMParser().parseFromString(html, 'text/html');
    if (doc.querySelector('input[name=password]')) return { login: true };
    if (!res.ok || html.toLowerCase().includes('error') || (doc.title || '').includes('404')) return { error: true };
    let body = null;
    for (const s of selectors) { body = doc.querySelector(s); if (body) break; }
    if (!body) return { rows: null };
    const trs = [...body.querySelectorAll('tr')];
    if (trs.length <= 2) return { rows: [] };
    return { rows: trs.slice(1, -1)
      .map((r) => [...r.querySelectorAll('td')].map(cell))
      .filter((cells) => cells.length) };
  } catch (e) {
    return { fail: String(e && e.message || e) };
  } finally {
    clearTimeout(timer);
  }
}
Promise.all(urls.map(one)).then(done, (e) => done([{ fail: String(e) }]));
"""


def _fetch_batch(driver, urls: list[str]) -> list[dict]:
    driver.set_script_timeout(FETCH_TIMEOUT_MS / 1000 + 30)
    return driver.execute_async_script(FETCH_JS, urls, TABLE_SELECTORS, FETCH_TIMEOUT_MS)


def _same_rows(a: list[list[str]], b: list[list[str]]) -> bool:
    """Fast vs classic: equal apart from whitespace inside a cell."""
    norm = lambda rows: [[" ".join(c.split()) for c in r] for r in rows]  # noqa: E731
    return norm(a) == norm(b)


def collect(session: Session, urls: dict[str, str], label: str,
            make_row: Callable[[str, list[str]], list[str]], fast: bool = True) -> list[list[str]]:
    """Read every section of a report and collect its rows, in section order.

    fast=True fetches FAST_PARALLEL sections at once. The first section with data is also read
    the classic way; if the two differ, the rest of the report uses classic mode. Sections the
    fast path cannot read (no table, network error) fall back to classic too.

    All or nothing: sections that fail are read once more at the end, and if any still fails
    Incomplete is raised, so a report with missing sections is never saved as if it were whole.
    Raises DriverLost when Chrome keeps dying, LoginFailed when the system refuses the login.
    """
    items = list(urls.items())
    total = len(items)
    started = time.monotonic()
    outcome: dict[int, list | None] = {}    # position -> rows ([] = really empty, None = failed)
    no_table: list[str] = []
    restarts_left = [MAX_RESTARTS]
    verified = relogged = False

    def guarded(what: str, fn):
        """Run fn(); when Chrome died, reopen it (budget per report) and run fn() again."""
        while True:
            try:
                return fn()
            except Exception as e:
                if not is_dead(e):
                    raise
                if restarts_left[0] == 0:
                    raise DriverLost(f"Chrome terputus di {label} {what}: {ui.first_line(e, 80)}") from e
                restarts_left[0] -= 1
                ui.block_note(f"Chrome terputus di {what} · buka ulang + login, lalu ulangi",
                              icon="↻", color="yellow")
                try:
                    session.restart()
                except LoginFailed:
                    raise
                except Exception as e2:
                    raise DriverLost(f"gagal membuka ulang Chrome: {ui.first_line(e2, 80)}") from e2

    def login_again() -> None:
        ui.block_note("sesi login habis · login ulang", icon="↻", color="yellow")
        guarded("login", session.restart)

    def classic(i: int, section: str, url: str):
        """Rows, None (error page), or the exception that stopped this section."""
        def read():
            with ui.Activity(f"[cyan]memuat[/cyan] {section} [dim]· {i}/{total}[/dim]"):
                return guarded(section, lambda: _read_section(session.driver, url))
        try:
            try:
                rows = read()
            except LoggedOut:
                login_again()
                try:
                    rows = read()
                except LoggedOut:
                    raise LoginFailed("halaman login muncul lagi setelah login ulang") from None
        except DriverLost:
            ui.item_fail(i, total, section, "Chrome terputus")
            raise
        except LoginFailed:
            raise
        except Exception as e:
            return e
        if rows is NO_TABLE:
            no_table.append(section)
            return []
        return rows

    def report(i: int, section: str, rows) -> None:
        if isinstance(rows, Exception):
            ui.item_fail(i, total, section, f"gagal dimuat · {rows}")
            outcome[i] = None
        elif rows is None:
            ui.item_warn(i, total, section, "halaman error")
            outcome[i] = None
        elif rows:
            ui.item_ok(i, total, section, len(rows))
            outcome[i] = rows
        else:
            ui.item_empty(i, total, section)
            outcome[i] = []

    ui.block_header(label, f"{total} bagian" + (" · cepat" if fast else ""))
    pos = 0
    while pos < total:
        if not fast:
            i, (section, url) = pos + 1, items[pos]
            report(i, section, classic(i, section, url))
            pos += 1
            continue

        batch = items[pos:pos + FAST_PARALLEL]
        names = ", ".join(s for s, _ in batch)
        try:
            with ui.Activity(f"[cyan]menarik paralel[/cyan] {names} [dim]· {pos + 1}-{pos + len(batch)}/{total}[/dim]"):
                results = guarded(names, lambda: _fetch_batch(session.driver, [u for _, u in batch]))
            if len(results) != len(batch):
                raise RuntimeError(f"{len(results)} hasil untuk {len(batch)} bagian")
        except (DriverLost, LoginFailed):
            raise
        except Exception as e:                       # the browser refused the script: go classic
            ui.block_note(f"mode cepat tidak jalan ({ui.first_line(e, 50)}) · pakai mode klasik",
                          icon="!", color="yellow")
            fast = False
            continue

        if any(res.get("login") for res in results):  # logged out: log in once, fetch this batch again
            if relogged:
                raise LoginFailed("halaman login muncul lagi setelah login ulang")
            relogged = True
            login_again()
            continue
        relogged = False

        for k, ((section, url), res) in enumerate(zip(batch, results)):
            i = pos + k + 1
            if res.get("error"):
                report(i, section, None)
                continue
            rows = res.get("rows")
            if rows is None:                          # no table / network error
                report(i, section, classic(i, section, url))
                continue
            if rows and not verified:
                check = classic(i, section, url)
                if isinstance(check, list) and _same_rows(rows, check):
                    verified = True
                    ui.block_note("mode cepat cocok dengan halaman · lanjut paralel", icon="✓", color="green")
                else:
                    ui.block_note("hasil mode cepat beda dengan halaman · pakai mode klasik", icon="!", color="yellow")
                    fast = False
                    report(i, section, check)
                    # the rest of this batch is read again the classic way
                    for k2, (s2, u2) in enumerate(batch[k + 1:], start=i + 1):
                        report(k2, s2, classic(k2, s2, u2))
                    break
            report(i, section, rows)
        pos += len(batch)

    again = [i for i in sorted(outcome) if outcome[i] is None]
    if again:
        ui.block_note(f"{len(again)} bagian gagal · dicoba sekali lagi", icon="↻", color="yellow")
        for i in again:
            section, url = items[i - 1]
            report(i, section, classic(i, section, url))

    failed = [items[i - 1][0] for i in sorted(outcome) if outcome[i] is None]
    empty = sum(1 for rows in outcome.values() if rows == [])
    all_rows = [make_row(items[i - 1][0], row) for i in sorted(outcome) for row in outcome[i] or []]
    if no_table:
        ui.block_note(f"tanpa tabel, dianggap kosong: {', '.join(no_table)}", icon="!", color="yellow")
    ui.block_footer(done=total - len(failed), total=total, rows=len(all_rows),
                    empty=empty, failed=len(failed), duration=time.monotonic() - started)
    if failed:
        raise Incomplete(failed, total)
    return all_rows
