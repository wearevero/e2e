"""Save scraped rows to .xlsx, turning numeric text into numbers with the
same number of decimals the web page shows."""

from __future__ import annotations

import re
from pathlib import Path

from openpyxl import Workbook

_NUMBER = re.compile(r"^-?\d+\.?\d*$")


def _number_format(text: str) -> str:
    if "." in text:
        return "0." + "0" * max(1, len(text.split(".")[-1]))
    return "0"


def save_rows(rows: list[list[str]], filename: Path, numeric_from_col: int = 1) -> int:
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)

    for row in ws.iter_rows(min_col=numeric_from_col):
        for cell in row:
            text = str(cell.value).strip() if cell.value is not None else ""
            cleaned = text.replace(",", "")
            if text and _NUMBER.match(cleaned):
                cell.value = float(cleaned)
                cell.number_format = _number_format(text)

    filename.parent.mkdir(parents=True, exist_ok=True)
    from ..excel import wait_unlocked          # lazy: keeps pywin32 out of plain imports
    wait_unlocked(filename, filename.stem.split("-")[0])
    wb.save(filename)
    return ws.max_row
