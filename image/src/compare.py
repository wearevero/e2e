"""Cari file baru di sebuah folder berdasarkan rentang waktu, lalu (opsional) salin ke folder tujuan.

Tidak butuh Pillow: cukup library bawaan Python.

Format waktu (untuk WAKTU, --dari, --sampai):
    hari-ini | kemarin | minggu-ini | bulan-ini | tahun-ini
    2026                      satu tahun penuh
    2026-12  | 12-2026       satu bulan penuh
    2026-12-08 | 08-12-2026   satu hari penuh   (pemisah - / . boleh)
    "2026-12-08 14"           satu jam penuh (14:00-14:59)
    "2026-12-08 14:30"        satu menit
    14:30                     hari ini jam 14:30
    30m | 3j | 2h             relatif: 30 menit / 3 jam / 2 hari terakhir

Contoh:
    img compare D:/foto hari-ini
    img compare D:/foto 2026-12 --tujuan E:/arsip
    img compare D:/foto --dari "2026-12-01 08:00" --sampai "2026-12-05 17:00" --tujuan E:/arsip
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .common import human_size
from .prompt import ask, ask_choice, ask_folder, ask_int, ask_yes

# ---------------------------------------------------------------------------
# Parsing waktu
# ---------------------------------------------------------------------------

DATE_YMD = r"(?P<y>\d{4})[-/.](?P<m>\d{1,2})[-/.](?P<d>\d{1,2})"
DATE_DMY = r"(?P<d>\d{1,2})[-/.](?P<m>\d{1,2})[-/.](?P<y>\d{4})"
TIME = r"(?:[ Tt_](?P<H>\d{1,2})(?::(?P<M>\d{2})(?::(?P<S>\d{2}))?)?)?"
RELATIVE = {"m": "minutes", "j": "hours", "h": "days"}


def _add_month(dt: datetime, n: int = 1) -> datetime:
    month = dt.month - 1 + n
    return dt.replace(year=dt.year + month // 12, month=month % 12 + 1, day=1)


def _period_from_parts(y: int, m: int, d: int, H, M, S) -> tuple[datetime, datetime]:
    if H is None:
        start = datetime(y, m, d)
        return start, start + timedelta(days=1)
    if M is None:
        start = datetime(y, m, d, int(H))
        return start, start + timedelta(hours=1)
    if S is None:
        start = datetime(y, m, d, int(H), int(M))
        return start, start + timedelta(minutes=1)
    start = datetime(y, m, d, int(H), int(M), int(S))
    return start, start + timedelta(seconds=1)


def parse_period(text: str, now: datetime) -> tuple[datetime, datetime]:
    """Ubah teks waktu menjadi rentang [awal, akhir)."""
    t = text.strip().lower()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    keywords = {
        "hari-ini": (today, today + timedelta(days=1)),
        "today": (today, today + timedelta(days=1)),
        "kemarin": (today - timedelta(days=1), today),
        "yesterday": (today - timedelta(days=1), today),
        "minggu-ini": (today - timedelta(days=today.weekday()), today + timedelta(days=1)),
        "bulan-ini": (today.replace(day=1), _add_month(today)),
        "tahun-ini": (today.replace(month=1, day=1), today.replace(year=today.year + 1, month=1, day=1)),
    }
    if t in keywords:
        return keywords[t]

    if m := re.fullmatch(r"(\d+)\s*(m|j|h)", t):
        delta = timedelta(**{RELATIVE[m.group(2)]: int(m.group(1))})
        return now - delta, now + timedelta(seconds=1)

    if m := re.fullmatch(r"\d{4}", t):
        y = int(t)
        return datetime(y, 1, 1), datetime(y + 1, 1, 1)

    if m := re.fullmatch(r"(\d{4})[-/.](\d{1,2})|(\d{1,2})[-/.](\d{4})", t):
        y, mo = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        start = datetime(int(y), int(mo), 1)
        return start, _add_month(start)

    for pattern in (DATE_YMD, DATE_DMY):
        if m := re.fullmatch(pattern + TIME, t):
            g = m.groupdict()
            return _period_from_parts(int(g["y"]), int(g["m"]), int(g["d"]), g["H"], g["M"], g["S"])

    if m := re.fullmatch(r"(?P<H>\d{1,2})(?::(?P<M>\d{2})(?::(?P<S>\d{2}))?)?", t):
        if ":" in t:  # angka polos (mis. "14") sudah ditangani di atas sebagai format lain
            g = m.groupdict()
            return _period_from_parts(today.year, today.month, today.day, g["H"], g["M"], g["S"])

    raise ValueError(f"format waktu tidak dikenali: {text!r}")


def resolve_range(args: argparse.Namespace, now: datetime) -> tuple[datetime, datetime]:
    if args.waktu and (args.dari or args.sampai):
        raise ValueError("pakai WAKTU saja, atau --dari/--sampai, jangan keduanya")
    if args.dari or args.sampai:
        start = parse_period(args.dari, now)[0] if args.dari else datetime.min
        end = parse_period(args.sampai, now)[1] if args.sampai else now + timedelta(seconds=1)
    else:
        start, end = parse_period(args.waktu or "hari-ini", now)
    if start >= end:
        raise ValueError("waktu --dari harus sebelum --sampai")
    return start, end


# ---------------------------------------------------------------------------
# Mencari dan menyalin file
# ---------------------------------------------------------------------------


@dataclass
class Found:
    path: Path
    rel: Path
    time: datetime
    size: int


def file_time(st: os.stat_result, basis: str) -> datetime:
    if basis == "dibuat":
        # Windows/macOS: st_birthtime; Linux tanpa birthtime -> st_ctime (waktu perubahan metadata)
        ts = getattr(st, "st_birthtime", None)
        if ts is None:
            ts = st.st_ctime
    else:
        ts = st.st_mtime
    return datetime.fromtimestamp(ts)


def find_files(src: Path, start: datetime, end: datetime, basis: str,
               exts: set[str], recursive: bool, exclude: Path | None) -> list[Found]:
    found: list[Found] = []
    for root, dirs, files in os.walk(src):
        root_path = Path(root)
        if not recursive:
            dirs.clear()
        # jangan menelusuri folder tujuan kalau ada di dalam folder sumber
        dirs[:] = [d for d in dirs if exclude is None or (root_path / d).resolve() != exclude]
        for name in files:
            path = root_path / name
            if exts and path.suffix.lower().lstrip(".") not in exts:
                continue
            try:
                st = path.stat()
            except OSError:
                continue
            t = file_time(st, basis)
            if start <= t < end:
                found.append(Found(path, path.relative_to(src), t, st.st_size))
    found.sort(key=lambda f: f.time)
    return found


def same_file(a: Path, b: Path) -> bool:
    sa, sb = a.stat(), b.stat()
    return sa.st_size == sb.st_size and abs(sa.st_mtime - sb.st_mtime) < 2


def copy_files(found: list[Found], dest: Path, flat: bool, overwrite: bool, dry: bool) -> dict[str, int]:
    stats = {"disalin": 0, "sama": 0, "bentrok": 0, "gagal": 0}
    for f in found:
        target = dest / (f.rel.name if flat else f.rel)
        if target.exists():
            if same_file(f.path, target):
                stats["sama"] += 1
                continue
            if not overwrite:
                stats["bentrok"] += 1
                print(f"  ! lewati (sudah ada, isi berbeda): {target}")
                continue
        if dry:
            stats["disalin"] += 1
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f.path, target)
            stats["disalin"] += 1
        except OSError as e:
            stats["gagal"] += 1
            print(f"  x gagal menyalin {f.path}: {e}")
    return stats


# ---------------------------------------------------------------------------
# Tampilan
# ---------------------------------------------------------------------------


def fmt(dt: datetime) -> str:
    return "awal" if dt == datetime.min else dt.strftime("%Y-%m-%d %H:%M:%S")


def parse_exts(text: str | None) -> set[str]:
    if not text:
        return set()
    return {e.strip().lower().lstrip(".") for e in text.replace(" ", ",").split(",") if e.strip()}


def show_found(found: list[Found], limit: int | None = None) -> None:
    print()
    shown = found if limit is None else found[:limit]
    for f in shown:
        print(f"  {f.time:%Y-%m-%d %H:%M}  {human_size(f.size):>9}  {f.rel}")
    if len(found) > len(shown):
        print(f"  ... dan {len(found) - len(shown)} file lainnya")
    print(f"\n{len(found)} file ditemukan, total {human_size(sum(f.size for f in found))}")


def show_stats(stats: dict[str, int], dry: bool = False) -> None:
    label = "akan disalin" if dry else "disalin"
    print(f"{stats['disalin']} {label}, {stats['sama']} sudah ada (sama), "
          f"{stats['bentrok']} bentrok, {stats['gagal']} gagal")


# ---------------------------------------------------------------------------
# Mode perintah
# ---------------------------------------------------------------------------


def run(args: argparse.Namespace) -> int:
    for key in ("waktu", "dari", "sampai"):
        value = getattr(args, key)
        setattr(args, key, " ".join(value) if value else None)
    src = args.sumber.expanduser()
    if not src.is_dir():
        args.parser.error(f"folder sumber tidak ada: {src}")
    now = datetime.now()
    try:
        start, end = resolve_range(args, now)
    except ValueError as e:
        args.parser.error(str(e))

    exts = parse_exts(args.ext)
    dest = args.tujuan.expanduser().resolve() if args.tujuan else None

    print(f"sumber : {src.resolve()}")
    print(f"rentang: {fmt(start)}  s/d  {fmt(end - timedelta(seconds=1))}  (waktu {args.basis})")
    if exts:
        print(f"ekstensi: {', '.join(sorted(exts))}")

    found = find_files(src, start, end, args.basis, exts, not args.tanpa_subfolder, dest)
    show_found(found)

    if dest and found:
        stats = copy_files(found, dest, args.datar, args.timpa, args.coba)
        print(f"\ntujuan : {dest}")
        show_stats(stats, args.coba)
        if stats["bentrok"]:
            print("pakai --timpa untuk menimpa file yang bentrok")
        return 1 if stats["gagal"] else 0
    return 0


def add_parser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser(
        "compare", help="cari file baru per rentang waktu, lalu salin",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Format waktu" + __doc__.split("Format waktu", 1)[1],
    )
    p.add_argument("sumber", type=Path, help="folder yang dicek")
    # nargs + join: "08-12-2026 14:30" tetap terbaca walau tanda kutipnya hilang di jalan
    p.add_argument("waktu", nargs="*", help="satu periode (default: hari-ini)")
    p.add_argument("--dari", nargs="+", help="awal rentang")
    p.add_argument("--sampai", nargs="+", help="akhir rentang (periode ini ikut dihitung)")
    p.add_argument("--tujuan", "-t", type=Path, help="salin hasil ke folder ini")
    p.add_argument("--ext", help="hanya ekstensi tertentu, mis. jpg,png,pdf")
    p.add_argument("--basis", choices=["diubah", "dibuat"], default="diubah",
                   help="pakai waktu file diubah (default) atau dibuat")
    p.add_argument("--tanpa-subfolder", action="store_true", help="jangan cek subfolder")
    p.add_argument("--datar", action="store_true", help="salin tanpa struktur subfolder")
    p.add_argument("--timpa", action="store_true", help="timpa file tujuan yang isinya berbeda")
    p.add_argument("--coba", action="store_true", help="simulasi, tidak menyalin apa pun")
    p.set_defaults(func=run, parser=p)


# ---------------------------------------------------------------------------
# Mode interaktif
# ---------------------------------------------------------------------------

MENU = [
    "Hari ini",
    "Kemarin",
    "Beberapa hari terakhir (sampai sekarang)",
    "Beberapa jam terakhir",
    "Dari tanggal tertentu sampai sekarang",
    "Rentang tanggal (dari ... sampai ...)",
    "Satu tanggal tertentu",
    "Satu bulan tertentu",
]


def ask_time(prompt: str, now: datetime, example: str) -> tuple[datetime, datetime]:
    while True:
        text = ask(f"{prompt} (mis. {example})")
        try:
            return parse_period(text, now)
        except ValueError:
            print('  format tidak dikenali. Contoh: 08-12-2026, 2026-12-08, "08-12-2026 14:30"')


def ask_range(now: datetime) -> tuple[datetime, datetime]:
    c = ask_choice("Pilih periode:", MENU)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_now = now + timedelta(seconds=1)
    if c == 1:
        return parse_period("hari-ini", now)
    if c == 2:
        return parse_period("kemarin", now)
    if c == 3:
        n = ask_int("Berapa hari terakhir? (1 = hari ini saja)", "7")
        return today - timedelta(days=n - 1), end_now
    if c == 4:
        n = ask_int("Berapa jam terakhir?", "3")
        return now - timedelta(hours=n), end_now
    if c == 5:
        return ask_time("Dari tanggal", now, "01-12-2026")[0], end_now
    if c == 6:
        while True:
            start = ask_time("Dari tanggal", now, "01-12-2026")[0]
            end = ask_time("Sampai tanggal", now, "05-12-2026")[1]
            if start < end:
                return start, end
            print("  tanggal 'dari' harus sebelum 'sampai'")
    if c == 7:
        return ask_time("Tanggal", now, "08-12-2026")
    return ask_time("Bulan", now, "12-2026")


def interactive(state: dict) -> int:
    now = datetime.now()
    src = ask_folder("Folder sumber", state, "sumber")
    start, end = ask_range(now)
    exts = parse_exts(ask("Hanya ekstensi tertentu? (mis. jpg,png; kosong = semua)"))

    print(f"\nsumber : {src}")
    print(f"rentang: {fmt(start)}  s/d  {fmt(end - timedelta(seconds=1))}")
    found = find_files(src, start, end, "diubah", exts, True, None)
    show_found(found, limit=30)
    if not found or not ask_yes("\nSalin file ini ke folder lain?"):
        return 0

    dest = ask_folder("Folder tujuan (dibuat kalau belum ada)", state, "tujuan", must_exist=False)
    if dest == src or src in dest.parents:
        found = [f for f in found if dest not in f.path.parents]
    flat = not ask_yes("Pertahankan struktur subfolder?")

    conflicts = sum(
        1 for f in found
        if (t := dest / (f.rel.name if flat else f.rel)).exists() and not same_file(f.path, t)
    )
    overwrite = bool(conflicts) and ask_yes(
        f"{conflicts} file di tujuan bernama sama tapi isinya berbeda. Timpa?", default=False)

    print(f"\nmenyalin ke {dest} ...")
    stats = copy_files(found, dest, flat, overwrite, dry=False)
    show_stats(stats)
    return 1 if stats["gagal"] else 0
