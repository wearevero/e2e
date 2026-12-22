"""Hal-hal kecil yang dipakai bersama oleh semua alat."""

from __future__ import annotations

import sys
from pathlib import Path

IMAGE_EXTS = {"jpg", "jpeg", "png", "bmp", "tif", "tiff", "webp"}


def list_images(folder: Path) -> list[Path]:
    """Semua file gambar langsung di dalam folder (tanpa subfolder), urut nama."""
    return sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower().lstrip(".") in IMAGE_EXTS),
        key=lambda p: p.name.lower(),
    )


def check_folders(src: Path, dest: Path) -> str | None:
    """Pesan kesalahan kalau folder tidak bisa dipakai, None kalau aman."""
    if not src.is_dir():
        return f"folder sumber tidak ada: {src}"
    if src.resolve() == dest.resolve():
        return "folder hasil sama dengan folder sumber: file asli akan tertimpa. Pilih folder lain."
    return None


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def require_pillow():
    """Import Pillow saat dibutuhkan saja, supaya `compare` tetap jalan tanpa Pillow."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        sys.exit("Pillow belum terpasang. Jalankan: just setup   (atau: pip install -r requirements.txt)")
    return Image, ImageOps


def setup_console() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
