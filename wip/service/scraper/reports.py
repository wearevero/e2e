"""Reports pulled from the WIP system: URL path, sections and row layout."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

# section name -> id (b=) on the loss / komponen report pages
LOSS_SECTIONS = {
    "CUTTING 2": 7,
    "TAMBAH PART": 125,
    "RE-CASTING": 101,
    "REPAIR PART": 126,
    "ILCA": 103,
    "STRIPING": 9,
    "PENDING": 15,
    "PERBAIKAN": 16,
    "RANGKAI 1": 12,
    "SEGONG REPAIR": 2,
    "FILLLING1": 13,
    "FILLING 2": 17,
    "POLISHING 1": 100,
    "POLISHING 2": 11,
    "POLISHING CVD": 122,
}


def _section_first(section: str, row: list[str]) -> list[str]:
    return [section] + row


def _section_last(section: str, row: list[str]) -> list[str]:
    # the last 2 cells (BAGIAN, TANGGAL) are not needed
    return row[:-2] + [section]


@dataclass(frozen=True)
class Report:
    name: str                                   # file prefix: <name>-YYYY-MM-DD.xlsx
    label: str
    path: str                                   # page under WEB_URL
    sections: dict[str, int]
    make_row: Callable[[str, list[str]], list[str]]
    numeric_from_col: int                       # first column converted to numbers (1-based)

    def urls(self, base_url: str, day: str) -> dict[str, str]:
        return {name: f"{base_url}/{self.path}?d={day}&s=&b={sid}&m=all"
                for name, sid in self.sections.items()}


REPORTS = {
    r.name: r for r in (
        Report("filling", "Filling TEM", "laporan/loss_bagian_cetak",
               {"FILLING TEM": 8}, _section_first, 2),
        Report("loss", "Loss", "laporan/loss_bagian_cetak",
               LOSS_SECTIONS, _section_first, 2),
        Report("komponen", "Komponen", "laporan/komponen_cetak",
               LOSS_SECTIONS, _section_last, 1),
    )
}
