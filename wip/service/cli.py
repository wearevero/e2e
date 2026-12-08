"""Command line:  wip <perintah> [tanggal] [jenis ...]

  run       tarik dari sistem + proses jadi file TRX (end to end)
  tarik     hanya tarik data mentah
  proses    hanya proses data mentah yang sudah ada
  siapkan   buat folder tanggal + salin template
  status    lihat isi folder tanggal
  driver    cek / update chromedriver (opsi: --latest, --version X, --force, --check)

  tanggal   2026-12-04 | 04-12-2026 | kemarin | hari-ini
            (kosong: run/tarik/siapkan = hari ini, proses/status = folder terbaru)
  jenis     filling, loss, komponen (kosong = semua)
  --file    proses file mentah tertentu (satu jenis)
  --inv-seg2, --inv-pnr
            invoice komponen (kosong = ditanya di terminal)

Contoh:  wip run kemarin        wip run 2026-12-04 loss        wip proses filling
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path

from . import workspace
from .config import DATA_DIR
from .excel import ProcessError
from .processing import PROCESSORS

REPORT_NAMES = ["filling", "loss", "komponen"]
COMMANDS = ["run", "tarik", "proses", "siapkan", "status", "driver"]


def _title(text: str) -> None:
    print(f"\n{'=' * 8} {text} {'=' * max(4, 50 - len(text))}", flush=True)


def _process(day: dt.date | None, names: list[str], raw: Path | None = None,
             options: dict[str, dict] | None = None) -> list[str]:
    failed = []
    for name in [n for n in PROCESSORS if n in names]:
        _title(f"PROSES {name.upper()}")
        start = time.time()
        try:
            PROCESSORS[name](day, raw, **(options or {}).get(name, {}))
            print(f"-> {name} OK ({time.time() - start:.1f} dtk)", flush=True)
        except ProcessError as e:
            print(f"!! {name} gagal: {e}", flush=True)
            failed.append(f"proses {name}")
        except Exception as e:  # keep going with the next report
            print(f"!! {name} error: {type(e).__name__}: {e}", flush=True)
            failed.append(f"proses {name}")
    return failed


def _scrape(day: dt.date, names: list[str]) -> tuple[list[str], list[str]]:
    from .scraper import scrape  # selenium is only needed here
    result = scrape(day, [n for n in REPORT_NAMES if n in names])
    ok = [n for n, path in result.items() if path]
    return ok, [f"tarik {n}" for n, path in result.items() if not path]


def _status(day: dt.date) -> None:
    root = workspace.day_dir(day)
    _title(f"STATUS {day:%Y-%m-%d} ({workspace.label(day)})")
    print(root)
    if not root.is_dir():
        print("  (folder belum ada)")
        return
    for path in sorted(p for p in root.rglob("*") if p.is_file() and not p.name.startswith("~$")):
        mtime = dt.datetime.fromtimestamp(path.stat().st_mtime)
        print(f"  {mtime:%Y-%m-%d %H:%M}  {path.relative_to(root)}")


def _parse(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="wip", description="WIP automation",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    ap.add_argument("perintah", choices=COMMANDS)
    ap.add_argument("args", nargs="*", help="tanggal dan/atau jenis")
    ap.add_argument("--file", type=Path, help="file mentah tertentu (perintah proses, satu jenis)")
    ap.add_argument("--inv-seg2", help="invoice komponen SEG2 (PART IN > 0 -> INV 3)")
    ap.add_argument("--inv-pnr", help="invoice komponen PNR (PURE METAL > 0 -> INV 6)")
    args = ap.parse_args(argv)
    invoices = {k: v for k, v in (("seg2", args.inv_seg2), ("pnr", args.inv_pnr)) if v is not None}
    args.options = {"komponen": {"invoices": invoices}}

    args.day, args.names = None, []
    for item in args.args:
        if item.lower() in REPORT_NAMES:
            args.names.append(item.lower())
        elif args.day is None:
            try:
                args.day = workspace.parse_date(item)
            except ValueError as e:
                ap.error(f"{e}; jenis yang ada: {', '.join(REPORT_NAMES)}")
        else:
            ap.error(f"argumen tidak dikenal: {item}")
    args.names = args.names or list(REPORT_NAMES)

    if args.file and (args.perintah != "proses" or len([n for n in args.names if n in PROCESSORS]) != 1):
        ap.error("--file hanya untuk 'proses' dengan satu jenis")
    if args.day is None and not args.file:
        if args.perintah in ("proses", "status"):
            args.day = workspace.latest_day()
            if args.day is None:
                ap.error(f"belum ada data di {DATA_DIR}")
            print(f"(tanggal kosong -> folder terbaru {args.day:%Y-%m-%d})", flush=True)
        else:
            args.day = dt.date.today()
    return args


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["driver"]:
        from .scraper.chromedriver import main as driver_main
        sys.exit(driver_main(argv[1:]))

    args = _parse(argv)
    started = time.time()
    failed: list[str] = []

    if args.perintah == "siapkan":
        print(f"Folder siap: {workspace.prepare(args.day)}")
        return
    if args.perintah == "status":
        _status(args.day)
        return
    if args.perintah == "tarik":
        _, failed = _scrape(args.day, args.names)
    elif args.perintah == "proses":
        failed = _process(args.day, args.names, args.file, args.options)
    else:  # run: process only what was scraped successfully
        ok, failed = _scrape(args.day, args.names)
        failed += _process(args.day, ok, options=args.options)

    if args.day:
        print(f"\nFolder : {workspace.day_dir(args.day)}")
    print(f"Waktu  : {time.time() - started:.1f} dtk")
    if failed:
        sys.exit(f"Gagal  : {', '.join(failed)}")
    print("Status : semua OK")
