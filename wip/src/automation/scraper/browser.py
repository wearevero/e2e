"""Selenium: open Chrome, log in, and read the report table of every section."""

from __future__ import annotations

import time
from typing import Callable

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By

from . import ui

TABLE_SELECTORS = ["td.judul > table > tbody", "table > tbody", ".judul table tbody", "table tbody"]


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
        ui.ok(f"Login sebagai [bold white]{email}[/bold white]",
              ui.format_duration(time.monotonic() - started))
    except Exception as e:
        ui.fail("Login gagal", str(e))
        raise


def _highlight(driver, rows, duration: float = 1.5) -> None:
    """Briefly mark the rows being copied, so a person watching can follow along."""
    try:
        driver.execute_script(
            "for (const r of arguments[0]) { r.style.border='2px solid red'; r.style.backgroundColor='yellow'; }",
            rows)
        time.sleep(duration)
        driver.execute_script(
            "for (const r of arguments[0]) { r.style.border=''; r.style.backgroundColor=''; }", rows)
    except Exception as e:
        ui.block_note(f"highlight dilewati · {ui.first_line(e, 50)}", icon="·", color="dim")


def _read_table(driver) -> list[list[str]]:
    table = None
    for selector in TABLE_SELECTORS:
        try:
            table = driver.find_element(By.CSS_SELECTOR, selector)
            break
        except Exception:
            continue
    if table is None:
        return []
    try:
        rows = table.find_elements(By.TAG_NAME, "tr")
        if len(rows) <= 2:
            return []
        data_rows = rows[1:-1]          # without header and footer rows
        _highlight(driver, data_rows)
        return [[c.text.strip() for c in cols]
                for cols in (r.find_elements(By.TAG_NAME, "td") for r in data_rows) if cols]
    except Exception as e:
        ui.block_note(f"gagal ambil tabel · {ui.first_line(e, 50)}", icon="✗", color="red")
        return []


def collect(driver, urls: dict[str, str], label: str,
            make_row: Callable[[str, list[str]], list[str]]) -> list[list[str]]:
    """Open every section in its own tab and collect its rows."""
    all_rows: list[list[str]] = []
    first_tab = driver.current_window_handle
    total = len(urls)
    started = time.monotonic()
    done = empty = failed = 0

    ui.block_header(label, f"{total} bagian")
    with ui.Activity() as activity:
        for i, (section, url) in enumerate(urls.items(), start=1):
            activity.update(f"[cyan]memuat[/cyan] {section} [dim]· {i}/{total}[/dim]")
            if i > 1:
                driver.execute_script("window.open('');")
                driver.switch_to.window(driver.window_handles[-1])
            driver.get(url)
            time.sleep(3)

            try:
                if "error" in driver.page_source.lower() or "404" in driver.title:
                    ui.item_warn(i, total, section, "halaman error")
                    failed += 1
                    continue
            except Exception as e:
                ui.item_fail(i, total, section, f"gagal dimuat · {e}")
                failed += 1
                continue

            activity.update(f"[cyan]mengambil tabel[/cyan] {section} [dim]· {i}/{total}[/dim]")
            rows = _read_table(driver)
            if rows:
                all_rows.extend(make_row(section, row) for row in rows)
                ui.item_ok(i, total, section, len(rows))
                done += 1
            else:
                ui.item_empty(i, total, section)
                empty += 1

    # close the extra tabs, keep the first one for the next report
    for handle in driver.window_handles:
        if handle != first_tab:
            driver.switch_to.window(handle)
            driver.close()
    driver.switch_to.window(first_tab)

    ui.block_footer(done=done + empty, total=total, rows=len(all_rows), empty=empty,
                    failed=failed, duration=time.monotonic() - started)
    return all_rows
