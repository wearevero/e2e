"""Pull raw reports from the WIP system into data/<YYYY>/<YYYY-MM>/<YYYY-MM-DD>/raw/."""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Callable

from .. import config, workspace
from . import browser, chromedriver, ui
from .reports import REPORTS
from .writer import save_rows


def scrape(day: dt.date, names: list[str], *, fast: bool = True, reuse: bool = False,
           on_saved: Callable[[str, Path], None] | None = None) -> dict[str, Path | None]:
    """Scrape the given reports in one browser session.

    fast      fetch sections in parallel (see browser.collect); False = one page at a time
    reuse     keep raw files that already exist for this day instead of pulling them again
    on_saved  called with (report name, file) as soon as a report is saved, so processing
              can start while the next report is still being scraped

    Returns report name -> saved file, or None when it failed, was incomplete or had no data.
    """
    started = time.monotonic()
    reports = [REPORTS[n] for n in names]
    result: dict[str, Path | None] = {r.name: None for r in reports}
    folder = workspace.prepare(day)

    ui.banner(" + ".join(r.label for r in reports))
    ui.section("sesi")
    ui.field("tanggal", f"[bold white]{day:%Y-%m-%d}[/bold white]  [dim]({workspace.label(day)})[/dim]")
    ui.field("laporan", ", ".join(r.label for r in reports))
    ui.field("mode", "cepat (paralel)" if fast else "klasik (satu per satu)")
    ui.field("output", f"[dim]{folder / 'raw'}[/dim]")

    todo = []
    for report in reports:
        path = workspace.raw_file(report.name, day)
        if reuse and path.exists() and path.stat().st_size > 0:
            ui.ok(f"{report.label}: pakai data mentah yang sudah ada", path.name)
            result[report.name] = path
            if on_saved:
                on_saved(report.name, path)
        else:
            todo.append(report)
    if not todo:
        ui.finish(started, True)
        return result

    if chromedriver.check() != 0:
        return result

    url, email, password = config.env("WEB_URL"), config.env("EMAIL"), config.env("PASSWORD")
    driver_path = config.chromedriver_path()
    if not driver_path or not driver_path.exists():
        ui.fail("chromedriver tidak ditemukan", "jalankan: just driver")
        return result

    ui.section("browser")
    session = browser.Session(str(driver_path), url, email, password)
    try:
        session.start()
        for report in todo:
            ui.section(report.label.lower())
            # a crash in the previous report may have left no working browser
            if not session.alive():
                ui.warn("Chrome tidak merespons · membuka ulang")
                session.restart()
            try:
                rows = browser.collect(session, report.urls(url, f"{day:%Y-%m-%d}"),
                                       report.label.upper(), report.make_row, fast=fast)
            except browser.DriverLost as e:
                # a half-read report is not saved: a partial file would be processed as complete
                ui.fail(f"{report.label} dibatalkan", str(e))
                continue
            except browser.Incomplete as e:
                ui.fail(f"{report.label} tidak lengkap, tidak disimpan · bagian gagal: {', '.join(e.sections)}")
                continue
            if not rows:
                ui.no_data()
                continue
            path = workspace.raw_file(report.name, day)
            try:
                count = save_rows(rows, path, report.numeric_from_col)   # waits if the file is open
            except Exception as e:
                ui.fail(f"{report.label} gagal disimpan", str(e))
                continue
            ui.saved(str(path), count)
            result[report.name] = path
            if on_saved:
                on_saved(report.name, path)
    except browser.LoginFailed as e:
        # nothing can be read without a login: stop instead of reporting "no data" per report
        ui.fail(f"Login ditolak, tarik data dihentikan · {e}")
    except Exception as e:
        ui.crashed(e)
    finally:
        if session.restarts:
            ui.field("restart", f"Chrome dibuka ulang {session.restarts}x")
        session.quit()
        ui.finish(started, all(result.values()))

    return result
