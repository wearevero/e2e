"""Per-date workspace.

    data/<YYYY>/<YYYY-MM>/<YYYY-MM-DD>/        e.g. data/2026/2026-12/2026-12-07/
        raw/        filling-YYYY-MM-DD.xlsx, loss-..., komponen-...   (scraped)
        filling/    copy of templates/filling  -> filled, trx file ready to upload
        loss/       copy of templates/loss     -> filled, trx file ready to upload
        part/       copy of templates/part
"""

from __future__ import annotations

import datetime as dt
import re
import shutil
from pathlib import Path

from .config import DATA_DIR, TEMPLATE_DIR

BULAN = ["januari", "februari", "maret", "april", "mei", "juni", "juli",
         "agustus", "september", "oktober", "november", "desember"]

DATE_ALIASES = {"hari-ini": 0, "today": 0, "kemarin": 1, "yesterday": 1}


def parse_date(value: str | dt.date | dt.datetime) -> dt.date:
    """2026-12-04 | 04-12-2026 | 04/12/2026 | kemarin | hari-ini -> date."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = str(value).strip().lower()
    if text in DATE_ALIASES:
        return dt.date.today() - dt.timedelta(days=DATE_ALIASES[text])
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(text[:10], fmt).date()
        except ValueError:
            pass
    raise ValueError(f"format tanggal tidak dikenali: {value!r} "
                     "(contoh: 2026-12-04, 04-12-2026, kemarin, hari-ini)")


HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def label(day: dt.date) -> str:
    """2026-12-07 -> 'Senin, 7 Desember 2026'."""
    return f"{HARI[day.weekday()]}, {day.day} {BULAN[day.month - 1].capitalize()} {day.year}"


_migrated = False


def _migrate_legacy() -> None:
    """Old layout used data/<YYYY>/<MM-bulan>/ (e.g. "12-desember"), which reads like a day
    of the month. Move those into data/<YYYY>/<YYYY-MM>/ once."""
    global _migrated
    if _migrated:
        return
    _migrated = True
    for old in DATA_DIR.glob("*/*"):
        m = re.fullmatch(r"(\d{2})-([a-z]+)", old.name)
        if not (old.is_dir() and m and old.parent.name.isdigit()):
            continue
        new = old.parent / f"{old.parent.name}-{m.group(1)}"
        try:
            if not new.exists():
                old.rename(new)
                continue
            for child in old.iterdir():
                if not (new / child.name).exists():
                    shutil.move(str(child), new / child.name)
            if not any(old.iterdir()):
                old.rmdir()
        except OSError as e:  # e.g. a file is open in Excel: try again next run
            print(f"(gagal memindah {old} -> {new}: {e})", flush=True)


def day_dir(day: dt.date) -> Path:
    _migrate_legacy()
    return DATA_DIR / f"{day:%Y}" / f"{day:%Y-%m}" / f"{day:%Y-%m-%d}"


def raw_file(report: str, day: dt.date) -> Path:
    return day_dir(day) / "raw" / f"{report}-{day:%Y-%m-%d}.xlsx"


def prepare(day: dt.date) -> Path:
    """Create the day folder and copy templates into it (never overwrites)."""
    root = day_dir(day)
    (root / "raw").mkdir(parents=True, exist_ok=True)
    for src in TEMPLATE_DIR.rglob("*"):
        if src.is_file() and not src.name.startswith("~$"):
            dst = root / src.relative_to(TEMPLATE_DIR)
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    return root


def latest_day() -> dt.date | None:
    _migrate_legacy()
    days = []
    for path in DATA_DIR.glob("*/*/*"):
        try:
            days.append(dt.datetime.strptime(path.name, "%Y-%m-%d").date())
        except ValueError:
            pass
    return max(days, default=None)
