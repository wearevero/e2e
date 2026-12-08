# image

Batch image utilities. Supported formats: jpg, jpeg, png, bmp, tiff, webp.

```bash
pip install -r requirements.txt
```

| Script | Usage |
|---|---|
| `compress.py` | `python compress.py <input_dir> <output_dir> [--quality 80]` — converts every image to WebP and prints the size saved |
| `resize.py` | `python resize.py <input_dir> <output_dir> (--width W --height H \| --scale 0.5)` |
| `rename.py` | `python rename.py [-z 2] <src_dir> "<dest_dir>/Comp_%n.png"` — copies files renamed with a zero-padded counter (`%n`) |

Output directories are created if missing. Source files are never modified.
