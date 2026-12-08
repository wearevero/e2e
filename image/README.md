# image

Image and file utilities in one package (`src/`) with a single entry point. Runs on Windows, Linux and macOS.

| Command    | What it does                                                                         |
| ---------- | ------------------------------------------------------------------------------------ |
| `compare`  | Find files that are new within a date/time range, and optionally copy them elsewhere |
| `compress` | Convert images to WebP and report the size saved                                     |
| `resize`   | Resize by scale, width, height, or both                                              |
| `rename`   | Copy files to another folder with numbered names, e.g. `Comp_01.png`                 |

Supported image formats: jpg, jpeg, png, bmp, tif, tiff, webp. `compare` and `rename` work with any file type. Source files are never modified, and output folders are created if missing.

## Setup

Requires Python 3.10+ and [`just`](https://github.com/casey/just). Run once:

```bash
just setup        # creates .venv and installs Pillow
```

Without `just`: `python -m venv .venv`, then `pip install -r requirements.txt` inside it.

## Interactive menu

```bash
just              # or: python img.py
```

Pick a tool from the menu, then answer the questions. Press Enter to accept the value in `[ ]`. The last source and destination folders are remembered in `.terakhir.json` (gitignored). Paths pasted with quotes ("Copy as path") are accepted. Press Ctrl+C at any time to cancel.

## Direct commands

```bash
just compare D:/foto kemarin                                  # list only
just compare D:/foto 2026-12 --tujuan E:/arsip                # copy December's new files
just compare D:/foto --dari 01-12-2026 --sampai "05-12-2026 17:00" --tujuan E:/arsip
just compress D:/foto D:/foto-webp --kualitas 70
just resize D:/foto D:/kecil --lebar 1280                     # height keeps aspect ratio
just resize D:/foto D:/kecil --skala 0.5
just rename D:/foto D:/hasil --pola Comp_%n --digit 3 --mulai 1
just daftar                                                   # all recipes
just bantuan compare                                          # every option of one command
```

Relative paths resolve from the folder you run `just` in. Without `just`, use `python img.py <command> ...`.

### `compare` time formats

| Input                                                         | Meaning                                |
| ------------------------------------------------------------- | -------------------------------------- |
| `hari-ini`, `kemarin`, `minggu-ini`, `bulan-ini`, `tahun-ini` | current period                         |
| `2026`                                                        | whole year                             |
| `2026-12` / `12-2026`                                         | whole month                            |
| `2026-12-08` / `08-12-2026`                                   | whole day (`-`, `/` or `.` separators) |
| `"08-12-2026 14"`                                             | one hour (14:00–14:59)                 |
| `"08-12-2026 14:30"`                                          | one minute                             |
| `14:30`                                                       | today at 14:30                         |
| `30m`, `3j`, `2h`                                             | last 30 minutes / 3 hours / 2 days     |

`--sampai` includes its whole period: `--sampai 2026-12` means up to 31 December 23:59:59. Omitting `--sampai` means up to now.

`compare` options: `--tujuan DIR` copy results there, `--ext jpg,png` filter by extension, `--basis dibuat` use creation time instead of modified time, `--tanpa-subfolder`, `--datar` copy without subfolder structure, `--timpa` overwrite differing files, `--coba` dry run. Files already present at the destination with the same size and time are skipped, so reruns are safe.

## Layout

```
image/
├── Justfile           recipes (just)
├── img.py             launcher, works without installing the package
├── requirements.txt   Pillow
└── src/
    ├── cli.py         argument parsing and the interactive menu
    ├── prompt.py      terminal questions and remembered folders
    ├── common.py      shared helpers
    ├── compare.py
    ├── compress.py
    ├── resize.py
    └── rename.py
```

To add a tool, create a module with `add_parser(sub)` and `interactive(state)`, then register it in `TOOLS` in `cli.py`.
