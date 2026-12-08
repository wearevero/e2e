"""Salin file ke folder lain dengan nama baru bernomor urut, mis. Comp_01.png, Comp_02.png."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from .prompt import ask, ask_folder, ask_int, ask_yes

PLACEHOLDER = "%n"


def plan(src: Path, dest: Path, pattern: str, digits: int, start: int) -> list[tuple[Path, Path]]:
    if PLACEHOLDER not in pattern:
        pattern += f"_{PLACEHOLDER}"
    files = sorted((p for p in src.iterdir() if p.is_file()), key=lambda p: p.name.lower())
    pairs = []
    for i, path in enumerate(files, start):
        name = pattern.replace(PLACEHOLDER, f"{i:0{digits}d}")
        if not Path(name).suffix:
            name += path.suffix  # pertahankan ekstensi asli kalau pola tidak menyebutkannya
        pairs.append((path, dest / name))
    return pairs


def rename(src: Path, dest: Path, pattern: str = PLACEHOLDER, digits: int = 2, start: int = 1,
           overwrite: bool = False) -> int:
    pairs = plan(src, dest, pattern, digits, start)
    if not pairs:
        print(f"tidak ada file di {src}")
        return 0

    exists = [t for _, t in pairs if t.exists()]
    if exists and not overwrite:
        print(f"{len(exists)} nama sudah ada di tujuan, mis. {exists[0].name}. Tidak ada yang disalin.")
        print("pakai --timpa untuk menimpa, atau ganti pola nama / angka mulai")
        return 1

    dest.mkdir(parents=True, exist_ok=True)
    for path, target in pairs:
        shutil.copy2(path, target)
        print(f"  {path.name:<40} -> {target.name}")
    print(f"\n{len(pairs)} file disalin ke {dest}")
    return 0


def add_parser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("rename", help="salin file dengan nama bernomor urut")
    p.add_argument("sumber", type=Path, help="folder asal")
    p.add_argument("tujuan", type=Path, help="folder hasil (dibuat kalau belum ada)")
    p.add_argument("--pola", "-p", default=PLACEHOLDER,
                   help="pola nama, %%n diganti nomor. mis. Comp_%%n atau Comp_%%n.png (default: %%n)")
    p.add_argument("--digit", "-z", type=int, default=2, help="jumlah digit nomor (default 2 -> 01)")
    p.add_argument("--mulai", type=int, default=1, help="nomor pertama (default 1)")
    p.add_argument("--timpa", action="store_true", help="timpa file tujuan yang namanya sama")
    p.set_defaults(func=lambda a: rename(a.sumber, a.tujuan, a.pola, a.digit, a.mulai, a.timpa))


def interactive(state: dict) -> int:
    src = ask_folder("Folder asal", state, "sumber")
    dest = ask_folder("Folder hasil", state, "tujuan", must_exist=False)
    pattern = ask("Pola nama, %n = nomor (mis. Comp_%n)", "%n")
    digits = ask_int("Jumlah digit nomor (2 -> 01, 3 -> 001)", "2", 1, 10)
    start = ask_int("Mulai dari nomor", "1", 0)

    pairs = plan(src, dest, pattern, digits, start)
    if not pairs:
        print(f"tidak ada file di {src}")
        return 0
    print(f"\ncontoh: {pairs[0][0].name} -> {pairs[0][1].name}  ({len(pairs)} file)")
    exists = sum(1 for _, t in pairs if t.exists())
    overwrite = bool(exists) and ask_yes(f"{exists} nama sudah ada di tujuan. Timpa?", default=False)
    if exists and not overwrite:
        print("batal, tidak ada yang disalin.")
        return 0
    if not ask_yes("Lanjut?"):
        return 0
    print()
    return rename(src, dest, pattern, digits, start, overwrite)
