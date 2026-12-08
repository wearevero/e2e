"""Excel helpers: read scraped raw files (openpyxl) and drive Excel via COM
so the templates' own formulas do the calculation."""

from __future__ import annotations

import contextlib
import datetime as dt
import os
import threading
import time
from pathlib import Path
from typing import Iterator

import openpyxl
import pythoncom
import win32com.client as win32

from .workspace import parse_date

XL_UP = -4162
XL_CALC_MANUAL = -4135
XL_CALC_AUTO = -4105


class ProcessError(Exception):
    """A processing step cannot continue (shown to the user, no traceback)."""


# How long to wait for a file someone has open in Excel before giving up (seconds).
LOCK_WAIT = int(os.getenv("WIP_LOCK_WAIT", "300"))

# Excel answers "busy" / "call rejected" while it is still starting or recalculating.
_TRANSIENT_HRESULTS = {-2147418111, -2147417846, -2146777998}

_out = threading.local()


def log(name: str, msg: str, now: bool = False) -> None:
    """Print a processing line. Inside buffered() (background processing) lines are kept and
    printed together later; now=True always prints at once (e.g. "close this file")."""
    lines = getattr(_out, "lines", None)
    if lines is not None and not now:
        lines.append(f"[{name}] {msg}")
    else:
        print(f"[{name}] {msg}", flush=True)


@contextlib.contextmanager
def buffered() -> Iterator[list[str]]:
    """Collect this thread's log() lines instead of printing them."""
    _out.lines = []
    try:
        yield _out.lines
    finally:
        _out.lines = None


def is_transient(error: BaseException) -> bool:
    """Excel was busy for a moment: worth trying the same step again."""
    hr = getattr(error, "hresult", None)
    if hr is None and error.args and isinstance(error.args[0], int):
        hr = error.args[0]
    text = str(error).lower()
    return hr in _TRANSIENT_HRESULTS or "call was rejected" in text or "is busy" in text


def is_locked(path: Path) -> bool:
    """True when another program (usually Excel) has the file open for writing."""
    if not path.exists():
        return False
    try:
        with open(path, "r+b"):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def wait_unlocked(path: Path, name: str = "file", timeout: int | None = None) -> None:
    """If the file is open in Excel, ask to close it and wait, then carry on from here."""
    if not is_locked(path):
        return
    timeout = LOCK_WAIT if timeout is None else timeout
    log(name, f"MENUNGGU: {path.name} sedang dibuka di program lain (Excel?). "
              f"Tutup file itu, proses lanjut otomatis. ({path})", now=True)
    started = last = time.monotonic()
    while is_locked(path):
        waited = time.monotonic() - started
        if waited > timeout:
            raise ProcessError(f"file masih dibuka setelah {timeout} dtk, tutup dulu lalu ulangi: {path}")
        if time.monotonic() - last >= 15:
            log(name, f"masih menunggu {path.name} ditutup... ({int(waited)} dtk, maks {timeout})", now=True)
            last = time.monotonic()
        time.sleep(1)
    log(name, f"{path.name} sudah ditutup, lanjut", now=True)


def read_raw(path: Path, first_col: int, last_col: int, barcode_col: int,
             date_col: int | None) -> tuple[list[list], dt.date | None]:
    """Columns first_col..last_col (1-based) of every data row, plus the data date
    (None when the report has no date column)."""
    if not path.exists():
        raise ProcessError(f"file mentah tidak ditemukan: {path}")
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows, dates = [], set()
    for r in wb.worksheets[0].iter_rows(values_only=True):
        r = list(r) + [None] * (last_col - len(r))
        barcode = r[barcode_col - 1]
        if barcode in (None, "") or str(barcode).strip().upper().startswith("BARCODE"):
            continue
        rows.append(r[first_col - 1:last_col])
        if date_col and r[date_col - 1] not in (None, ""):
            dates.add(parse_date(r[date_col - 1]))
    wb.close()
    if not rows:
        raise ProcessError(f"file mentah kosong: {path}")
    if not dates:
        if date_col is None:
            return rows, None
        raise ProcessError(f"kolom tanggal kosong di file mentah: {path}")
    if len(dates) > 1:
        log(path.stem.split("-")[0], f"PERINGATAN: {len(dates)} tanggal berbeda di {path.name}: "
                                     f"{sorted(d.isoformat() for d in dates)} -> dipakai yang terakhir")
    return rows, max(dates)


def excel_serial(day: dt.date) -> int:
    return (day - dt.date(1899, 12, 30)).days


def last_row(ws, col: int) -> int:
    return ws.Cells(ws.Rows.Count, col).End(XL_UP).Row


def values(ws, row1: int, col1: int, row2: int, col2: int) -> list[list]:
    """Range values as list of rows (also for a single cell)."""
    v = ws.Range(ws.Cells(row1, col1), ws.Cells(row2, col2)).Value
    return [list(r) for r in v] if isinstance(v, tuple) else [[v]]


def write(ws, row1: int, col1: int, data: list[list]) -> None:
    if data:
        ws.Range(ws.Cells(row1, col1),
                 ws.Cells(row1 + len(data) - 1, col1 + len(data[0]) - 1)).Value = data


def clear(ws, row1: int, col1: int, row2: int, col2: int) -> None:
    if row2 >= row1:
        ws.Range(ws.Cells(row1, col1), ws.Cells(row2, col2)).ClearContents()


def extend_formulas(ws, last_formula_row: int, col1: int, col2: int, need_last: int) -> None:
    """Copy the formula row down when the data needs more rows than the template has."""
    if need_last > last_formula_row:
        src = ws.Range(ws.Cells(last_formula_row, col1), ws.Cells(last_formula_row, col2))
        src.Copy(ws.Range(ws.Cells(last_formula_row + 1, col1), ws.Cells(need_last, col2)))


def show_all(ws) -> None:
    if ws.FilterMode:
        ws.ShowAllData()


def is_error(v) -> bool:
    """Excel error values (#N/A, #VALUE!, ...) arrive through COM as large negative ints."""
    return isinstance(v, int) and v < -2146826000


def open_workbook(xl, path: Path, name: str = "excel"):
    """Open a workbook to fill and save in place. When it is open in Excel elsewhere, wait for
    it to be closed (see wait_unlocked) instead of failing the whole run."""
    if not path.exists():
        raise ProcessError(f"template tidak ditemukan: {path}")
    for attempt in range(2):
        wait_unlocked(path, name)
        wb = xl.Workbooks.Open(str(path), UpdateLinks=0, ReadOnly=False)
        if not wb.ReadOnly:
            return wb
        wb.Close(False)          # opened in the split second between the check and Open
    raise ProcessError(f"file sedang dibuka di Excel, tutup dulu: {path}")


def write_trx_rows(ws, first_row: int, head: list[list], block_col: int, blocks: list[list]) -> None:
    """Fill a TRX sheet: A..E = head rows, block_col.. = blocks; drop old template rows below."""
    n = len(head)
    old_last = max(last_row(ws, c) for c in (1, 2, 3, 4, 5, block_col))
    if old_last >= first_row + n:
        ws.Range(f"{first_row + n}:{old_last}").Delete()
    # The template is only formatted for a fixed number of rows (1912 / 1920 / 4111). Drag its
    # first row down over every data row first, like Excel's fill handle, so rows past the
    # template keep the same colours, number formats and alignment.
    if n > 1:
        used = ws.UsedRange
        last_col = max(used.Column + used.Columns.Count - 1, block_col + len(blocks[0]) - 1)
        ws.Range(ws.Cells(first_row, 1), ws.Cells(first_row + n - 1, last_col)).FillDown()
    clear(ws, first_row, 3, first_row + n - 1, block_col + len(blocks[0]) - 1)
    write(ws, first_row, 1, head)
    write(ws, first_row, block_col, blocks)
    ws.Range(ws.Cells(first_row, 1), ws.Cells(first_row + n - 1, 1)).NumberFormat = "mm/dd/yyyy"


@contextlib.contextmanager
def excel_app() -> Iterator:
    """Hidden Excel instance; every workbook is closed unsaved and Excel quits at the end.
    Safe to use from a worker thread (each thread gets its own Excel process)."""
    pythoncom.CoInitialize()
    xl = win32.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    xl.ScreenUpdating = False
    try:
        yield xl
    finally:
        for wb in list(xl.Workbooks):
            try:
                wb.Close(False)
            except Exception:
                pass
        try:
            xl.Calculation = XL_CALC_AUTO
        except Exception:
            pass
        xl.Quit()
        del xl
        pythoncom.CoUninitialize()
