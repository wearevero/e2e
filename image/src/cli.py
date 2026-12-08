"""Titik masuk: `img <perintah> ...`, atau tanpa argumen untuk menu interaktif."""

from __future__ import annotations

import argparse
import sys

from . import compare, compress, rename, resize
from .common import setup_console
from .prompt import Cancel, ask_choice, ask_yes, load_state

TOOLS = [
    ("Cari file baru per tanggal/jam, lalu salin", compare),
    ("Kompres gambar ke WebP", compress),
    ("Ubah ukuran gambar", resize),
    ("Salin dengan nama bernomor urut", rename),
]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="img",
        description="Alat bantu gambar dan file. Jalankan tanpa perintah untuk menu interaktif.",
    )
    sub = p.add_subparsers(dest="perintah", metavar="perintah")
    for _, tool in TOOLS:
        tool.add_parser(sub)
    return p


def menu() -> int:
    state = load_state()
    print("== image tools ==  (Enter = pakai nilai dalam [ ], Ctrl+C = batal)")
    while True:
        choice = ask_choice("Mau apa?", [label for label, _ in TOOLS])
        _, tool = TOOLS[choice - 1]
        print()
        code = tool.interactive(state)
        if not ask_yes("\nLakukan hal lain?", default=False):
            return code


def main(argv: list[str] | None = None) -> int:
    setup_console()
    argv = sys.argv[1:] if argv is None else argv
    try:
        if not argv:
            return menu()
        args = build_parser().parse_args(argv)
        if not args.perintah:
            build_parser().print_help()
            return 0
        return args.func(args)
    except (KeyboardInterrupt, Cancel):
        print("\nbatal.")
        return 0
