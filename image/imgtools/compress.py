"""Kompres gambar ke WebP dan tampilkan berapa ukuran yang dihemat."""

from __future__ import annotations

import argparse
from pathlib import Path

from .common import human_size, list_images, require_pillow
from .prompt import ask_folder, ask_int


def compress(src: Path, dest: Path, quality: int = 80) -> int:
    Image, ImageOps = require_pillow()
    images = list_images(src)
    if not images:
        print(f"tidak ada gambar di {src}")
        return 0
    dest.mkdir(parents=True, exist_ok=True)

    before = after = failed = 0
    for path in images:
        target = dest / f"{path.stem}.webp"
        try:
            with Image.open(path) as img:
                img = ImageOps.exif_transpose(img)  # ikuti rotasi dari kamera
                if img.mode not in ("RGB", "RGBA"):
                    img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
                img.save(target, "webp", quality=quality)
        except OSError as e:
            failed += 1
            print(f"  x {path.name}: {e}")
            continue
        size_in, size_out = path.stat().st_size, target.stat().st_size
        before += size_in
        after += size_out
        print(f"  {path.name:<40} {human_size(size_in):>9} -> {human_size(size_out):>9}")

    done = len(images) - failed
    saved = before - after
    pct = saved / before * 100 if before else 0
    print(f"\n{done} gambar dikompres ke {dest}")
    print(f"total {human_size(before)} -> {human_size(after)}, hemat {human_size(max(saved, 0))} ({pct:.1f}%)")
    if failed:
        print(f"{failed} gagal")
    return 1 if failed else 0


def add_parser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("compress", help="kompres gambar ke WebP")
    p.add_argument("sumber", type=Path, help="folder gambar")
    p.add_argument("tujuan", type=Path, help="folder hasil (dibuat kalau belum ada)")
    p.add_argument("--kualitas", "-q", type=int, default=80, help="0-100 (default 80)")
    p.set_defaults(func=lambda a: compress(a.sumber, a.tujuan, a.kualitas))


def interactive(state: dict) -> int:
    src = ask_folder("Folder gambar", state, "sumber")
    dest = ask_folder("Folder hasil", state, "tujuan", must_exist=False)
    quality = ask_int("Kualitas 1-100 (makin kecil makin hemat)", "80", 1, 100)
    print()
    return compress(src, dest, quality)
