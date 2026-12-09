"""Loss (all sections): raw loss report -> TRX OUT (ready to upload).

1. raw columns B..S          -> "3. DATA OUT LOSS ALL SECTION.xlsx", sheet DATA from B3 (column A = ID 1 formula)
2. unique ID 1 values        -> sheet REMOVE DUPLIKAT and TRANSACTION!A3
3. date cell B1 of the 4 UPLOAD sheets = YYMMDD
4. rows with TOTAL != 0 from UPLOAD POWDER / NANCIP / POTONGAN / LOSS -> "4. TRX OUT (Template).xls":
     Tanggal, Kode Barang, No Dokumen, ExDokBC, QTY 2..KET 6 -> Trx Out Berat Metal..Ket 6
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from .. import workspace
from ..excel import (
    XL_CALC_AUTO, XL_CALC_MANUAL, ProcessError, clear, excel_app, excel_serial, is_error,
    last_row, log, open_workbook, read_raw, show_all, values, write, write_trx_rows,
)

NAME = "loss"
FOLDER = "loss"
PROCESS_FILE = "3. DATA OUT LOSS ALL SECTION.xlsx"
TRX_FILE = "4. TRX OUT (Template).xls"

# raw file (1-based columns)
RAW_FIRST_COL, RAW_LAST_COL = 2, 19      # B (NO) .. S (Kirim Ke)
RAW_BARCODE_COL, RAW_DATE_COL = 4, 16    # D, P

# process workbook
DATA_SHEET, DATA_FIRST_ROW = "DATA", 3
DATA_ID_COL, DATA_FIRST_COL, DATA_LAST_COL = 1, 2, 19        # A = ID 1, values B..S
DEDUP_SHEET, DEDUP_FIRST_ROW = "REMOVE DUPLIKAT", 2
TRANS_SHEET, TRANS_FIRST_ROW = "TRANSACTION", 3
UPLOAD_SHEETS = ["UPLOAD POWDER", "UPLOAD NANCIP", "UPLOAD POTONGAN", "UPLOAD LOSS"]
UP_DATE_CELL, UP_FIRST_ROW = "B1", 3
UP_BARCODE_COL, UP_NODOK_COL, UP_EXDOK_COL = 1, 2, 3         # A, B, C
UP_QTY2_COL, UP_KET6_COL, UP_TOTAL_COL = 7, 21, 22           # G, U, V

# trx workbook
TRX_SHEET, TRX_FIRST_ROW = "Sheet1", 2
TRX_BLOCK_COL = 27                                           # AA = Trx Out Berat Metal


def _has_total(v) -> bool:
    return isinstance(v, (int, float)) and not is_error(v) and round(v, 6) != 0


def run(day: dt.date | None = None, raw: Path | None = None) -> Path:
    raw = raw or workspace.raw_file(NAME, day)
    rows, data_day = read_raw(raw, RAW_FIRST_COL, RAW_LAST_COL, RAW_BARCODE_COL, RAW_DATE_COL)
    folder = workspace.prepare(data_day) / FOLDER
    n = len(rows)
    log(NAME, f"{raw.name}: {n} baris, tanggal {data_day:%d-%m-%Y}")

    with excel_app() as xl:
        wb = open_workbook(xl, folder / PROCESS_FILE, NAME)
        xl.Calculation = XL_CALC_MANUAL          # fast while pasting
        for ws in wb.Worksheets:
            show_all(ws)

        # 1. raw -> DATA!B3
        ws = wb.Worksheets(DATA_SHEET)
        cap = last_row(ws, DATA_ID_COL) - DATA_FIRST_ROW + 1
        if n > cap:
            raise ProcessError(f"{n} baris melebihi kapasitas rumus ID 1 di {DATA_SHEET} ({cap})")
        old = max(last_row(ws, c) for c in (DATA_FIRST_COL, 4, DATA_LAST_COL))
        clear(ws, DATA_FIRST_ROW, DATA_FIRST_COL, old, DATA_LAST_COL)
        write(ws, DATA_FIRST_ROW, DATA_FIRST_COL, rows)
        ws.Calculate()

        # 2. remove duplicate ID 1 -> REMOVE DUPLIKAT + TRANSACTION
        ids = [r[0] for r in values(ws, DATA_FIRST_ROW, DATA_ID_COL, DATA_FIRST_ROW + n - 1, DATA_ID_COL)]
        unique = [[i] for i in dict.fromkeys(str(i) for i in ids if i not in (None, ""))]
        u = len(unique)
        log(NAME, f"ID 1: {n} -> {u} unik")

        ws = wb.Worksheets(DEDUP_SHEET)
        clear(ws, DEDUP_FIRST_ROW, 1, last_row(ws, 1), 1)
        write(ws, DEDUP_FIRST_ROW, 1, unique)

        ws = wb.Worksheets(TRANS_SHEET)
        cap = last_row(ws, 2) - TRANS_FIRST_ROW + 1
        if u > cap:
            raise ProcessError(f"{u} ID unik melebihi kapasitas rumus {TRANS_SHEET} ({cap})")
        clear(ws, TRANS_FIRST_ROW, 1, TRANS_FIRST_ROW + cap - 1, 1)
        write(ws, TRANS_FIRST_ROW, 1, unique)

        # 3. date on the upload sheets
        for name in UPLOAD_SHEETS:
            wb.Worksheets(name).Range(UP_DATE_CELL).Value = int(f"{data_day:%y%m%d}")

        xl.Calculation = XL_CALC_AUTO
        xl.CalculateFull()

        # 4. rows with a total
        picked = []   # (barcode, nodok, exdok, qty2..ket6)
        for name in UPLOAD_SHEETS:
            taken, total = 0, 0.0
            sheet = wb.Worksheets(name)
            for i, r in enumerate(values(sheet, UP_FIRST_ROW, 1, UP_FIRST_ROW + u - 1, UP_TOTAL_COL)):
                if not _has_total(r[UP_TOTAL_COL - 1]):
                    continue
                bc, nd, ed = r[UP_BARCODE_COL - 1], r[UP_NODOK_COL - 1], r[UP_EXDOK_COL - 1]
                if any(is_error(v) or v in (None, "") for v in (bc, nd, ed)) or "FALSE" in str(nd).upper():
                    log(NAME, f"PERINGATAN: {name} baris {UP_FIRST_ROW + i} bertotal tapi "
                              f"barcode/dokumen tidak valid ({bc}, {nd}) -> dilewati, cek manual")
                    continue
                block = [None if is_error(v) else v for v in r[UP_QTY2_COL - 1:UP_KET6_COL]]
                picked.append((str(bc), str(nd), str(ed), block))
                taken += 1
                total += r[UP_TOTAL_COL - 1]
            log(NAME, f"{name:16s} {taken:5d} baris | total {total:,.2f}")
        if not picked:
            raise ProcessError("tidak ada baris bertotal di tab UPLOAD")
        wb.Save()
        wb.Close(False)

        # 5. TRX OUT
        wb = open_workbook(xl, folder / TRX_FILE, NAME)
        ws = wb.Worksheets(TRX_SHEET)
        show_all(ws)
        kode_jenis = ws.Cells(TRX_FIRST_ROW, 2).Value or 2
        serial = excel_serial(data_day)
        write_trx_rows(ws, TRX_FIRST_ROW,
                       [[serial, kode_jenis, bc, nd, ed] for bc, nd, ed, _ in picked],
                       TRX_BLOCK_COL, [p[3] for p in picked])
        wb.Save()
        wb.Close(False)

    trx = folder / TRX_FILE
    log(NAME, f"{len(picked)} baris -> {trx}")
    return trx
