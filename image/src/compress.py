"""Kompres gambar ke WebP dan tampilkan berapa ukuran yang dihemat."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from .common import human_size, list_images, require_pillow
from .prompt import ask_folder, ask_int


def plan(images: list[Path], dest: Path) -> list[tuple[Path, Path]]:
    """Pasangan (asal, hasil). a.jpg dan a.png sama-sama jadi a.webp, jadi nama yang kembar
    memakai ekstensi asalnya: a_jpg.webp dan a_png.webp."""
    count = Counter(p.stem.lower() for p in images)
    used: set[str] = set()
    pairs = []
    for path in images:
        stem = path.stem if count[path.stem.lower()] == 1 else f"{path.stem}_{path.suffix.lstrip('.').lower()}"
        name, n = f"{stem}.webp", 2
        while name.lower() in used:
            name, n = f"{stem}_{n}.webp", n + 1
        used.add(name.lower())
        pairs.append((path, dest / name))
    return pairs


def compress(src: Path, dest: Path, quality: int = 80) -> int:
    if not src.is_dir():
        print(f"Gagal: folder sumber tidak ada: {src}")
        return 1
    Image, ImageOps = require_pillow()
    images = list_images(src)
    if not images:
        print(f"tidak ada gambar di {src}")
        return 0
    pairs = plan(images, dest)
    originals = {p.resolve() for p in images}
    if clash := [t.name for _, t in pairs if t.resolve() in originals]:
        print(f"Gagal: {len(clash)} file asli akan tertimpa, mis. {clash[0]}. Pilih folder hasil lain.")
        return 1
    dest.mkdir(parents=True, exist_ok=True)

    before = after = failed = 0
    for path, target in pairs:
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
        print(f"  {path.name:<40} {human_size(size_in):>9} -> {human_size(size_out):>9}"
              + (f"  ({target.name})" if target.stem != path.stem else ""))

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
