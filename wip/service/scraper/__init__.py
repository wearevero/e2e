"""Pull raw reports from the WIP system into data/<YYYY>/<YYYY-MM>/<YYYY-MM-DD>/raw/."""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

from .. import config, workspace
from . import browser, chromedriver, ui
from .reports import REPORTS
from .writer import save_rows


def scrape(day: dt.date, names: list[str]) -> dict[str, Path | None]:
    """Scrape the given reports in one browser session.

    Returns report name -> saved file, or None when it failed / had no data.
    """
    started = time.monotonic()
    reports = [REPORTS[n] for n in names]
    result: dict[str, Path | None] = {r.name: None for r in reports}
    folder = workspace.prepare(day)

    ui.banner(" + ".join(r.label for r in reports))
    ui.section("sesi")
    ui.field("tanggal", f"[bold white]{day:%Y-%m-%d}[/bold white]")
    ui.field("laporan", ", ".join(r.label for r in reports))
    ui.field("output", f"[dim]{folder / 'raw'}[/dim]")

    if chromedriver.check() != 0:
        return result

    url, email, password = config.env("WEB_URL"), config.env("EMAIL"), config.env("PASSWORD")
    driver_path = config.chromedriver_path()
    if not driver_path or not driver_path.exists():
        ui.fail("chromedriver tidak ditemukan", "jalankan: just driver")
        return result

    ui.section("browser")
    driver = None
    try:
        driver = browser.create_driver(str(driver_path))
        browser.login(driver, url, email, password)

        for report in reports:
            ui.section(report.label.lower())
            rows = browser.collect(driver, report.urls(url, f"{day:%Y-%m-%d}"),
                                   report.label.upper(), report.make_row)
            if not rows:
                ui.no_data()
                continue
            path = workspace.raw_file(report.name, day)
            count = save_rows(rows, path, report.numeric_from_col)
            ui.saved(str(path), count)
            result[report.name] = path
    except Exception as e:
        ui.crashed(e)
    finally:
        if driver is not None:
            driver.quit()
        ui.finish(started, all(result.values()))

    return result
