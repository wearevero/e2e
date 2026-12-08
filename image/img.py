"""Jalankan imgtools tanpa instalasi: python img.py [perintah] ...

Bisa dipanggil dari folder mana pun, mis. python D:/Development/e2e/image/img.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from imgtools.cli import main  # noqa: E402

sys.exit(main())
