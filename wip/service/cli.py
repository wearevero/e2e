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
  --lanjut  run/tarik: pakai data mentah yang sudah ada, hanya tarik yang belum ada
  --klasik  tarik satu halaman per satu (lebih lambat, cadangan kalau mode cepat bermasalah)

File yang sedang dibuka di Excel tidak membuat proses gagal: proses menunggu sampai file
ditutup (maks WIP_LOCK_WAIT detik, bawaan 300) lalu lanjut dari langkah itu.

Contoh:  wip run kemarin        wip run 2026-12-04 loss        wip proses filling
         wip run 2026-12-04 --lanjut
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from . import workspace
from .config import DATA_DIR
from .excel import ProcessError, buffered, is_locked, is_transient, log, wait_unlocked
from .processing import PROCESSORS, output_files

REPORT_NAMES = ["filling", "loss", "komponen"]
COMMANDS = ["run", "tarik", "proses", "siapkan", "status", "driver"]
TRANSIENT_RETRIES = 2


def _title(text: str) -> None:
    print(f"\n{'=' * 8} {text} {'=' * max(4, 50 - len(text))}", flush=True)


# ---------------------------------------------------------------------------
# Processing
# ---------------------------------------------------------------------------

def _run_processor(name: str, day: dt.date | None, raw: Path | None, options: dict) -> tuple[str | None, float]:
    """Run one processor; retry when Excel was only busy. Returns (error or None, seconds)."""
    start = time.time()
    for attempt in range(TRANSIENT_RETRIES + 1):
        try:
            PROCESSORS[name](day, raw, **options.get(name, {}))
            return None, time.time() - start
        except ProcessError as e:
            return f"gagal: {e}", time.time() - start
        except Exception as e:  # keep going with the next report
            if is_transient(e) and attempt < TRANSIENT_RETRIES:
                log(name, f"Excel sedang sibuk ({type(e).__name__}); coba lagi {attempt + 1}/{TRANSIENT_RETRIES}...")
                time.sleep(3)
                continue
            return f"error: {type(e).__name__}: {e}", time.time() - start
    return "error: Excel terus sibuk", time.time() - start


def _print_result(name: str, error: str | None, seconds: float, lines: list[str] = (), note: str = "") -> None:
    _title(f"PROSES {name.upper()}")
    for line in lines:
        print(line, flush=True)
    if error:
        print(f"!! {name} {error}", flush=True)
    else:
        print(f"-> {name} OK ({seconds:.1f} dtk{note})", flush=True)


def _process(day: dt.date | None, names: list[str], raw: Path | None = None,
             options: dict[str, dict] | None = None) -> list[str]:
    """Process one report after another, printing as it goes."""
    failed = []
    for name in [n for n in PROCESSORS if n in names]:
        _title(f"PROSES {name.upper()}")
        error, seconds = _run_processor(name, day, raw, options or {})
        if error:
            print(f"!! {name} {error}", flush=True)
            failed.append(name)
        else:
            print(f"-> {name} OK ({seconds:.1f} dtk)", flush=True)
    return failed


class Pipeline:
    """Process each report in its own thread (own Excel) as soon as its raw file is saved,
    while the scraper keeps pulling the next report. Output is printed per report afterwards,
    except "please close this file" messages, which show up right away."""

    def __init__(self, day: dt.date, options: dict, background: set[str]):
        self.day, self.options, self.background = day, options, background
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="proses")
        self.jobs: dict[str, Future] = {}

    def saved(self, name: str, path: Path) -> None:
        if name in self.background and name in PROCESSORS:
            self.jobs[name] = self.pool.submit(self._work, name)

    def _work(self, name: str):
        with buffered() as lines:
            error, seconds = _run_processor(name, self.day, None, self.options)
        return error, seconds, list(lines)

    def finish(self, scraped_ok: list[str]) -> list[str]:
        """Print background results, process the rest here (e.g. komponen asking for invoices)."""
        failed = []
        for name in [n for n in PROCESSORS if n in scraped_ok]:
            if name in self.jobs:
                error, seconds, lines = self.jobs[name].result()
                _print_result(name, error, seconds, lines, note=", sambil menarik")
                if error:
                    failed.append(name)
            else:
                failed += _process(self.day, [name], options=self.options)
        self.pool.shutdown()
        return failed


# ---------------------------------------------------------------------------
# Checks and hints
# ---------------------------------------------------------------------------

def _preflight(args) -> None:
    """Before a long run: wait for every file we are going to write to be closed in Excel,
    so a forgotten open workbook is noticed now and not after the scraping."""
    if args.day is None:
        return
    root = workspace.day_dir(args.day)
    files: list[Path] = []
    if args.perintah in ("run", "tarik"):
        files += [workspace.raw_file(n, args.day) for n in args.names]
    if args.perintah in ("run", "proses"):
        for n in args.names:
            files += output_files(n, root)
    locked = [p for p in files if is_locked(p)]
    if not locked:
        return
    print("\nFile berikut sedang dibuka (Excel?) dan akan ditulis. Tutup dulu:", flush=True)
    for p in locked:
        print(f"  - {p}", flush=True)
    for p in locked:
        wait_unlocked(p, "cek")


def _retry_hint(args, scrape_failed: list[str], process_failed: list[str]) -> None:
    """Print the shortest command that redoes only what failed."""
    day = f"{args.day:%Y-%m-%d}" if args.day else ""
    inv = ""
    if "komponen" in scrape_failed + process_failed:
        if args.inv_seg2 is not None:
            inv += f' --inv-seg2 "{args.inv_seg2}"'
        if args.inv_pnr is not None:
            inv += f' --inv-pnr "{args.inv_pnr}"'
    cmds = []
    if scrape_failed:
        cmds.append(f"wip run {day} {' '.join(scrape_failed)}{inv}  (yang sudah tertarik tidak diulang: --lanjut)")
    only_process = [n for n in process_failed if n not in scrape_failed]
    if only_process:
        cmds.append(f"wip proses {day} {' '.join(only_process)}{inv}")
    if cmds:
        print("Ulangi yang gagal saja (data mentah yang sudah ada tidak ditarik lagi):")
        for c in cmds:
            print(f"  -> {' '.join(c.split())}")
        print("     di web: 'Proses ulang', atau 'Tarik + proses' dengan centang 'Lanjutkan'")


# ---------------------------------------------------------------------------

def _status(day: dt.date) -> None:
    root = workspace.day_dir(day)
    _title(f"STATUS {day:%Y-%m-%d} ({workspace.label(day)})")
    print(root)
    if not root.is_dir():
        print("  (folder belum ada)")
        return
    for path in sorted(p for p in root.rglob("*") if p.is_file() and not p.name.startswith("~$")):
        mtime = dt.datetime.fromtimestamp(path.stat().st_mtime)
        flag = "  [DIBUKA]" if is_locked(path) else ""
        print(f"  {mtime:%Y-%m-%d %H:%M}  {path.relative_to(root)}{flag}")


def _parse(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="wip", description="WIP automation",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    ap.add_argument("perintah", choices=COMMANDS)
    ap.add_argument("args", nargs="*", help="tanggal dan/atau jenis")
    ap.add_argument("--file", type=Path, help="file mentah tertentu (perintah proses, satu jenis)")
    ap.add_argument("--inv-seg2", help="invoice komponen SEG2 (PART IN > 0 -> INV 3)")
    ap.add_argument("--inv-pnr", help="invoice komponen PNR (PURE METAL > 0 -> INV 6)")
    ap.add_argument("--lanjut", action="store_true", help="pakai data mentah yang sudah ada")
    ap.add_argument("--klasik", action="store_true", help="tarik satu halaman per satu (tanpa paralel)")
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
    args.names = [n for n in REPORT_NAMES if n in args.names] or list(REPORT_NAMES)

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
    scrape_failed: list[str] = []
    process_failed: list[str] = []

    if args.perintah == "siapkan":
        print(f"Folder siap: {workspace.prepare(args.day)}")
        return
    if args.perintah == "status":
        _status(args.day)
        return

    try:
        _preflight(args)
    except ProcessError as e:
        sys.exit(f"Gagal  : {e}")

    if args.perintah in ("tarik", "run"):
        from .scraper import scrape  # selenium is only needed here
        pipeline = None
        if args.perintah == "run":
            # komponen may ask for invoices in the terminal: then it runs after scraping, in front
            ask = sys.stdin is not None and sys.stdin.isatty() and len(args.options["komponen"]["invoices"]) < 2
            background = {n for n in args.names if not (n == "komponen" and ask)}
            pipeline = Pipeline(args.day, args.options, background)
        result = scrape(args.day, args.names, fast=not args.klasik, reuse=args.lanjut,
                        on_saved=pipeline.saved if pipeline else None)
        ok = [n for n, path in result.items() if path]
        scrape_failed = [n for n, path in result.items() if not path]
        if pipeline:
            process_failed = pipeline.finish(ok)
    else:
        process_failed = _process(args.day, args.names, args.file, args.options)

    if args.day:
        print(f"\nTanggal: {workspace.label(args.day)}")
        print(f"Folder : {workspace.day_dir(args.day)}")
    print(f"Waktu  : {time.time() - started:.1f} dtk")
    failed = [f"tarik {n}" for n in scrape_failed] + [f"proses {n}" for n in process_failed]
    if failed:
        _retry_hint(args, scrape_failed, process_failed)
        sys.exit(f"Gagal  : {', '.join(failed)}")
    print("Status : semua OK")
