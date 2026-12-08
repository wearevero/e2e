"""Pertanyaan di terminal untuk mode interaktif, plus ingatan folder terakhir."""

from __future__ import annotations

import json
from pathlib import Path

# disimpan di folder image/, di-gitignore
STATE_FILE = Path(__file__).resolve().parent.parent / ".terakhir.json"


class Cancel(Exception):
    """Pengguna menutup input (Ctrl+D / Ctrl+Z)."""


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    try:
        STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        pass


def ask(prompt: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    try:
        answer = input(f"{prompt}{hint}: ").strip()
    except EOFError:
        raise Cancel from None
    return answer or default


def ask_yes(prompt: str, default: bool = True) -> bool:
    answer = ask(f"{prompt} ({'Y/n' if default else 'y/N'})").lower()
    return default if not answer else answer in ("y", "ya", "yes")


def ask_choice(title: str, options: list[str], default: int = 1) -> int:
    """Tampilkan menu bernomor, kembalikan nomor yang dipilih (mulai 1)."""
    print(f"\n{title}")
    for i, label in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        choice = ask("Nomor", str(default))
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return int(choice)
        print(f"  pilih 1-{len(options)}")


def ask_int(prompt: str, default: str = "", minimum: int = 1, maximum: int | None = None) -> int:
    while True:
        text = ask(prompt, default)
        if text.lstrip("-").isdigit() and int(text) >= minimum and (maximum is None or int(text) <= maximum):
            return int(text)
        limit = f"{minimum}-{maximum}" if maximum is not None else f">= {minimum}"
        print(f"  isi dengan angka {limit}")


def ask_float(prompt: str, default: str = "") -> float:
    while True:
        text = ask(prompt, default).replace(",", ".")
        try:
            value = float(text)
        except ValueError:
            value = 0
        if value > 0:
            return value
        print("  isi dengan angka lebih dari 0, mis. 0.5")


def clean_path(text: str) -> Path:
    # "Copy as path" di Windows menambahkan tanda kutip
    return Path(text.strip().strip('"').strip("'")).expanduser()


def ask_folder(prompt: str, state: dict, key: str, must_exist: bool = True) -> Path:
    """Tanya path folder; nilai terakhir dari `state[key]` jadi default."""
    while True:
        path = clean_path(ask(prompt, state.get(key, "")))
        if not str(path) or str(path) == ".":
            print("  folder wajib diisi")
            continue
        if must_exist and not path.is_dir():
            print(f"  folder tidak ada: {path}")
            continue
        path = path.resolve()
        state[key] = str(path)
        save_state(state)
        return path
