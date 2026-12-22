"""Ubah ukuran gambar: lebar dan/atau tinggi tertentu, atau skala."""

from __future__ import annotations

import argparse
from pathlib import Path

from .common import check_folders, list_images, require_pillow
from .prompt import ask_choice, ask_float, ask_folder, ask_int


def target_size(w: int, h: int, width: int | None, height: int | None, scale: float | None) -> tuple[int, int]:
    """Hitung ukuran baru. Kalau hanya lebar atau tinggi yang diisi, rasio dijaga."""
    if scale:
        return max(1, round(w * scale)), max(1, round(h * scale))
    if width and height:
        return width, height
    if width:
        return width, max(1, round(h * width / w))
    return max(1, round(w * height / h)), height


def resize(src: Path, dest: Path, width: int | None = None, height: int | None = None,
           scale: float | None = None) -> int:
    if problem := check_folders(src, dest):
        print(f"Gagal: {problem}")
        return 1
    Image, ImageOps = require_pillow()
    images = list_images(src)
    if not images:
        print(f"tidak ada gambar di {src}")
        return 0
    dest.mkdir(parents=True, exist_ok=True)

    failed = 0
    for path in images:
        target = dest / path.name
        try:
            with Image.open(path) as img:
                img = ImageOps.exif_transpose(img)
                size = target_size(img.width, img.height, width, height, scale)
                out = img.resize(size, Image.LANCZOS)
                if path.suffix.lower() in (".jpg", ".jpeg") and out.mode not in ("RGB", "L"):
                    out = out.convert("RGB")
                out.save(target)
        except OSError as e:
            failed += 1
            print(f"  x {path.name}: {e}")
            continue
        print(f"  {path.name:<40} {img.width}x{img.height} -> {size[0]}x{size[1]}")

    print(f"\n{len(images) - failed} gambar disimpan ke {dest}")
    if failed:
        print(f"{failed} gagal")
    return 1 if failed else 0


def add_parser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("resize", help="ubah ukuran gambar")
    p.add_argument("sumber", type=Path, help="folder gambar")
    p.add_argument("tujuan", type=Path, help="folder hasil (dibuat kalau belum ada)")
    p.add_argument("--lebar", "-W", type=int, help="lebar baru (px)")
    p.add_argument("--tinggi", "-H", type=int, help="tinggi baru (px)")
    p.add_argument("--skala", "-s", type=float, help="faktor skala, mis. 0.5")

    def run(a: argparse.Namespace) -> int:
        if not a.skala and not a.lebar and not a.tinggi:
            p.error("isi --skala, atau --lebar dan/atau --tinggi")
        if a.skala and (a.lebar or a.tinggi):
            p.error("pakai --skala saja, atau --lebar/--tinggi saja")
        return resize(a.sumber, a.tujuan, a.lebar, a.tinggi, a.skala)

    p.set_defaults(func=run)


def interactive(state: dict) -> int:
    src = ask_folder("Folder gambar", state, "sumber")
    dest = ask_folder("Folder hasil", state, "tujuan", must_exist=False)
    mode = ask_choice("Ubah ukuran berdasarkan:", [
        "Skala (mis. 0.5 = setengah)",
        "Lebar saja (tinggi menyesuaikan)",
        "Tinggi saja (lebar menyesuaikan)",
        "Lebar dan tinggi tertentu",
    ])
    width = height = scale = None
    if mode == 1:
        scale = ask_float("Skala", "0.5")
    if mode in (2, 4):
        width = ask_int("Lebar (px)", "1280")
    if mode in (3, 4):
        height = ask_int("Tinggi (px)", "720")
    print()
    return resize(src, dest, width, height, scale)
