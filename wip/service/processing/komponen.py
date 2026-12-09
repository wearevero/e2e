"""Komponen (part, all sections): raw komponen report -> TRX IN PART (ready to upload).

1. raw columns A..O (NO..SECTION)  -> "1. DATA IN PART ALL SECTION.xlsx", sheet DATA from B3 (A = ID 1 formula)
2. unique ID 1 values               -> REMOVE DUPLIKAT and UPLOAD PART IN!A3; empty rows below removed
3. UPLOAD PART IN!C1 = YYMMDD (raw data date; the raw file has no date column -> folder/file date)
4. invoices typed by the user:
     SEC SEG2 and PART IN > 0    -> INV 3
     SEC PNR  and PURE METAL > 0 -> INV 6
5. "2. TRX IN PART All SECTION FIX2.xls", one row per UPLOAD row:
     Tanggal, Kode Barang, No Dokumen, ExDokBC, METAL IN..KET 6 -> Trx IN Berat Metal..Ket 6
     Trx IN Diamond..Ket 4 emptied
     negative Trx IN Berat Part / Stone move to Trx Out Berat Part / Stone as a positive value
     (with invoice + ket); the rest of those Trx Out columns are 0; the negative IN cells are emptied
"""

from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

from .. import workspace
from ..excel import (
    XL_CALC_AUTO, XL_CALC_MANUAL, ProcessError, clear, excel_app, excel_serial, extend_formulas,
    is_error, last_row, log, open_workbook, read_raw, show_all, values, write, write_trx_rows,
)

NAME = "komponen"
FOLDER = "part"
PROCESS_FILE = "1. DATA IN PART ALL SECTION.xlsx"
TRX_FILE = "2. TRX IN PART All SECTION FIX2.xls"

# raw file: no header, no date column
RAW_FIRST_COL, RAW_LAST_COL, RAW_BARCODE_COL = 1, 15, 3     # A (NO) .. O (SECTION), C

# process workbook
DATA_SHEET, DATA_FIRST_ROW = "DATA", 3
DATA_ID_COL, DATA_FIRST_COL, DATA_LAST_COL = 1, 2, 16        # A = ID 1, values B..P
DEDUP_SHEET, DEDUP_FIRST_ROW = "REMOVE DUPLIKAT", 2
UP_SHEET, UP_FIRST_ROW, UP_DATE_CELL = "UPLOAD PART IN", 3, "C1"
UP_LAST_COL = 27                                             # AA
UP_BARCODE, UP_NODOK, UP_EXDOK = 2, 3, 4                     # B, C, D
UP_METAL_IN, UP_KET6 = 8, 22                                 # H .. V
UP_PART_IN, UP_INV3 = 11, 12                                 # K, L
UP_PURE_METAL, UP_INV6 = 20, 21                              # T, U
UP_SEC = 26                                                  # Z (CT2 / PNR / SEG2 / ...)
UP_DOCDATE = 27                                              # AA = date for No Dokumen / ExDokBC

# trx workbook; block = I..W (15 columns), offsets inside the block
TRX_SHEET, TRX_FIRST_ROW = "Sheet1", 2
TRX_BLOCK_COL = 9                                            # I = Trx IN Berat Metal
B_PART, B_DIAMOND, B_KET4, B_STONE = 3, 6, 8, 9              # L, O, Q, R
TRX_OUT_PART_COL, TRX_OUT_STONE_COL = 30, 36                 # AD, AJ (+ invoice, ket)
TRX_GREEN = "X:AO"                                           # Trx Out columns

INVOICES = {  # key -> (SEC, value column, invoice column, label)
    "seg2": ("SEG2", UP_PART_IN, UP_INV3, "SEG2 (PART IN > 0) -> INV 3"),
    "pnr": ("PNR", UP_PURE_METAL, UP_INV6, "PNR (PURE METAL > 0) -> INV 6"),
}


def _num(v) -> float:
    return v if isinstance(v, (int, float)) and not is_error(v) else 0.0


def _clean(v):
    return None if v == "" or is_error(v) else v


def _file_date(raw: Path) -> dt.date:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", raw.name)
    if not m:
        raise ProcessError(f"tanggal tidak ada di nama file mentah: {raw.name} "
                           f"(format: komponen-YYYY-MM-DD.xlsx)")
    return workspace.parse_date(m.group(1))


def _ask_invoice(label: str, count: int) -> str:
    if not sys.stdin or not sys.stdin.isatty():
        raise ProcessError(f"invoice {label} belum diisi; pakai --inv-seg2 / --inv-pnr")
    try:
        value = input(f"[{NAME}] Nomor invoice {label} ({count} baris), Enter = kosong: ").strip()
    except EOFError:
        raise ProcessError(f"invoice {label} belum diisi; pakai --inv-seg2 / --inv-pnr") from None
    if not value:
        log(NAME, f"PERINGATAN: invoice {label} dibiarkan kosong")
    return value


def run(day: dt.date | None = None, raw: Path | None = None,
        invoices: dict[str, str] | None = None) -> Path:
    raw = raw or workspace.raw_file(NAME, day)
    rows, _ = read_raw(raw, RAW_FIRST_COL, RAW_LAST_COL, RAW_BARCODE_COL, None)
    data_day = _file_date(raw)
    folder = workspace.prepare(data_day) / FOLDER
    n = len(rows)
    log(NAME, f"{raw.name}: {n} baris, tanggal {data_day:%d-%m-%Y}")
    invoices = dict(invoices or {})

    with excel_app() as xl:
        wb = open_workbook(xl, folder / PROCESS_FILE, NAME)
        xl.Calculation = XL_CALC_MANUAL
        for ws in wb.Worksheets:
            show_all(ws)

        # 1. raw -> DATA!B3
        ws = wb.Worksheets(DATA_SHEET)
        extend_formulas(ws, last_row(ws, DATA_ID_COL), DATA_ID_COL, DATA_ID_COL, DATA_FIRST_ROW + n - 1)
        old = max(last_row(ws, c) for c in (DATA_FIRST_COL, 4, DATA_LAST_COL))
        clear(ws, DATA_FIRST_ROW, DATA_FIRST_COL, old, DATA_LAST_COL)
        write(ws, DATA_FIRST_ROW, DATA_FIRST_COL, rows)
        ws.Calculate()

        # 2. remove duplicate ID 1 -> REMOVE DUPLIKAT + UPLOAD PART IN
        ids = [r[0] for r in values(ws, DATA_FIRST_ROW, DATA_ID_COL, DATA_FIRST_ROW + n - 1, DATA_ID_COL)]
        unique = [[i] for i in dict.fromkeys(str(i) for i in ids if i not in (None, ""))]
        u = len(unique)
        log(NAME, f"ID 1: {n} -> {u} unik")

        ws = wb.Worksheets(DEDUP_SHEET)
        clear(ws, DEDUP_FIRST_ROW, 1, last_row(ws, 1), 1)
        write(ws, DEDUP_FIRST_ROW, 1, unique)

        ws = wb.Worksheets(UP_SHEET)
        last = UP_FIRST_ROW + u - 1
        extend_formulas(ws, last_row(ws, UP_BARCODE), UP_BARCODE, UP_LAST_COL, last)
        # the template has "=C1" (not "=$C$1") in AA: copied down it drifts to C2 ("No Dokumen"),
        # C3, ... and No Dokumen becomes "WPI-No Dokumen-SEG2". Pin every row to the date cell.
        date_ref = "=" + ws.Range(UP_DATE_CELL).Address  # "$C$1"
        ws.Range(ws.Cells(UP_FIRST_ROW, UP_DOCDATE), ws.Cells(last, UP_DOCDATE)).Formula = date_ref
        old = max(last_row(ws, c) for c in (1, UP_BARCODE, UP_SEC))
        if old > last:                                   # empty formula rows below the data
            ws.Range(f"{last + 1}:{old}").Delete()
        clear(ws, UP_FIRST_ROW, 1, last, 1)
        clear(ws, UP_FIRST_ROW, UP_INV3, last, UP_INV3)
        clear(ws, UP_FIRST_ROW, UP_INV6, last, UP_INV6)
        write(ws, UP_FIRST_ROW, 1, unique)

        # 3. date
        ws.Range(UP_DATE_CELL).Value = int(f"{data_day:%y%m%d}")
        xl.Calculation = XL_CALC_AUTO
        xl.CalculateFull()
        up = values(ws, UP_FIRST_ROW, 1, last, UP_LAST_COL)

        # 4. invoices
        for key, (sec, value_col, inv_col, label) in INVOICES.items():
            hit = [i for i, r in enumerate(up) if r[UP_SEC - 1] == sec and _num(r[value_col - 1]) > 0]
            if not hit:
                log(NAME, f"{label}: tidak ada baris")
                continue
            if key not in invoices:
                invoices[key] = _ask_invoice(label, len(hit))
            inv = invoices[key] or None
            for i in hit:
                up[i][inv_col - 1] = inv
            # one write for the whole column instead of one COM call per row
            write(ws, UP_FIRST_ROW, inv_col, [[r[inv_col - 1]] for r in up])
            log(NAME, f"{label}: {len(hit)} baris, invoice {inv or '(kosong)'}")
        wb.Save()
        wb.Close(False)

        # 5. TRX IN PART
        head, block, out_part, out_stone = [], [], [], []
        for i, r in enumerate(up):
            bc, nd, ed = r[UP_BARCODE - 1], r[UP_NODOK - 1], r[UP_EXDOK - 1]
            if any(is_error(v) or v in (None, "") for v in (bc, nd, ed)) or "FALSE" in str(nd).upper():
                log(NAME, f"PERINGATAN: {UP_SHEET} baris {UP_FIRST_ROW + i} barcode/dokumen tidak valid "
                          f"({r[0]}, {nd}) -> dilewati, cek manual")
                continue
            b = [_clean(v) for v in r[UP_METAL_IN - 1:UP_KET6]]
            b[B_DIAMOND:B_KET4 + 1] = [None] * 3
            outs = []
            for col, out in ((B_PART, out_part), (B_STONE, out_stone)):
                v = _num(b[col])
                if v < 0:
                    out.append([round(-v, 6), b[col + 1], b[col + 2]])
                    b[col:col + 3] = [None] * 3
                else:
                    out.append([0, None, None])
            head.append([bc, nd, ed])
            block.append(b)

        if not head:
            raise ProcessError(f"tidak ada baris valid di {UP_SHEET}")
        wb = open_workbook(xl, folder / TRX_FILE, NAME)
        ws = wb.Worksheets(TRX_SHEET)
        show_all(ws)
        ws.Columns(TRX_GREEN).Hidden = False
        kode_jenis = ws.Cells(TRX_FIRST_ROW, 2).Value or 2
        serial = excel_serial(data_day)
        write_trx_rows(ws, TRX_FIRST_ROW, [[serial, kode_jenis, *h] for h in head], TRX_BLOCK_COL, block)
        rows_last = TRX_FIRST_ROW + len(head) - 1
        clear(ws, TRX_FIRST_ROW, 24, rows_last, 41)
        for col, out, label in ((TRX_OUT_PART_COL, out_part, "Berat Part"),
                                (TRX_OUT_STONE_COL, out_stone, "Stone")):
            neg = [o[0] for o in out if o[0]]
            if not neg:
                continue
            write(ws, TRX_FIRST_ROW, col, out)
            ws.Range(ws.Cells(TRX_FIRST_ROW, col), ws.Cells(rows_last, col)).NumberFormat = "0.0000"
            log(NAME, f"Trx IN {label} minus: {len(neg)} baris ({sum(neg):,.2f}) -> Trx Out {label}")
        wb.Save()
        wb.Close(False)

    trx = folder / TRX_FILE
    log(NAME, f"{len(head)} baris -> {trx}")
    return trx
