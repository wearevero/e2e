"""Filling TEM: raw filling report -> TRX IN (ready to upload).

1. raw columns B..S          -> "1. DATA IN FILLING TEM IN NEW.xlsx", sheet DATA from A3
2. Excel recalculates sheet "IN FILLING TEM"
3. rows whose BARCODE is not 0 -> "2. TRX IN FILLING TEM IN NEW.xls":
     Tanggal, Kode Barang, No Dokumen WPIT-YYMMDD-SEG2, ExDokBC PFO-YYMMDD-SEG2,
     QTY 2..KET 6 -> Trx IN Berat Metal..Ket 6
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .. import workspace
from ..excel import (
    ProcessError, clear, excel_app, excel_serial, last_row, log, open_workbook,
    read_raw, show_all, values, write, write_trx_rows,
)

NAME = "filling"
FOLDER = "filling"
PROCESS_FILE = "1. DATA IN FILLING TEM IN NEW.xlsx"
TRX_FILE = "2. TRX IN FILLING TEM IN NEW.xls"

# raw file (1-based columns)
RAW_FIRST_COL, RAW_LAST_COL = 2, 19      # B (NO) .. S (Kirim Ke)
RAW_BARCODE_COL, RAW_DATE_COL = 4, 16    # D, P

# process workbook
DATA_SHEET, DATA_FIRST_ROW, DATA_LAST_COL = "DATA", 3, 18   # values A..R, S/T are formulas
IN_SHEET, IN_FIRST_ROW = "IN FILLING TEM", 3
IN_BARCODE_COL, IN_QTY2_COL, IN_KET6_COL = 1, 5, 19          # A, E, S

# trx workbook
TRX_SHEET, TRX_FIRST_ROW = "Sheet1", 2
TRX_NODOK_COL, TRX_EXDOK_COL = 4, 5
TRX_BLOCK_COL = 9                                            # I = Trx IN Berat Metal


def _nonzero(v) -> bool:
    if v in (None, ""):
        return False
    if isinstance(v, (int, float)):
        return v != 0
    return str(v).strip() not in ("0", "0.0")


def _doc_number(template_value, yymmdd: str, prefix: str) -> str:
    """WPIT-221007-SEG2 -> WPIT-261204-SEG2 (prefix/suffix follow the template)."""
    text = str(template_value or "")
    if re.search(r"\d{6}", text):
        return re.sub(r"\d{6}", yymmdd, text, count=1)
    return f"{prefix}-{yymmdd}-SEG2"


def run(day: dt.date | None = None, raw: Path | None = None) -> Path:
    raw = raw or workspace.raw_file(NAME, day)
    rows, data_day = read_raw(raw, RAW_FIRST_COL, RAW_LAST_COL, RAW_BARCODE_COL, RAW_DATE_COL)
    folder = workspace.prepare(data_day) / FOLDER
    yymmdd = f"{data_day:%y%m%d}"
    n = len(rows)
    log(NAME, f"{raw.name}: {n} baris, tanggal {data_day:%d-%m-%Y}")

    with excel_app() as xl:
        wb = open_workbook(xl, folder / PROCESS_FILE, NAME)
        ws_data, ws_in = wb.Worksheets(DATA_SHEET), wb.Worksheets(IN_SHEET)
        show_all(ws_data)
        show_all(ws_in)

        data_cap = last_row(ws_data, DATA_LAST_COL + 1) - DATA_FIRST_ROW + 1
        in_cap = last_row(ws_in, IN_BARCODE_COL) - IN_FIRST_ROW + 1
        if n > min(data_cap, in_cap):
            raise ProcessError(f"{n} baris melebihi kapasitas rumus template "
                               f"(DATA {data_cap}, {IN_SHEET} {in_cap})")

        clear(ws_data, DATA_FIRST_ROW, 1, DATA_FIRST_ROW + data_cap - 1, DATA_LAST_COL)
        write(ws_data, DATA_FIRST_ROW, 1, rows)
        xl.CalculateFull()

        picked = [(str(r[IN_BARCODE_COL - 1]).strip(), r[IN_QTY2_COL - 1:IN_KET6_COL])
                  for r in values(ws_in, IN_FIRST_ROW, 1, IN_FIRST_ROW + in_cap - 1, IN_KET6_COL)
                  if _nonzero(r[IN_BARCODE_COL - 1])]
        if len(picked) != n:
            log(NAME, f"PERINGATAN: {len(picked)} barcode di {IN_SHEET}, {n} baris mentah")
        wb.Save()
        wb.Close(False)

        wb = open_workbook(xl, folder / TRX_FILE, NAME)
        ws = wb.Worksheets(TRX_SHEET)
        show_all(ws)
        nodok = _doc_number(ws.Cells(TRX_FIRST_ROW, TRX_NODOK_COL).Value, yymmdd, "WPIT")
        exdok = _doc_number(ws.Cells(TRX_FIRST_ROW, TRX_EXDOK_COL).Value, yymmdd, "PFO")
        kode_jenis = ws.Cells(TRX_FIRST_ROW, 2).Value or 2
        serial = excel_serial(data_day)
        write_trx_rows(ws, TRX_FIRST_ROW,
                       [[serial, kode_jenis, bc, nodok, exdok] for bc, _ in picked],
                       TRX_BLOCK_COL, [blk for _, blk in picked])
        wb.Save()
        wb.Close(False)

    trx = folder / TRX_FILE
    log(NAME, f"{len(picked)} baris -> {trx}  ({nodok} / {exdok})")
    return trx
