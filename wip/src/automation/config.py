"""Project paths and settings from `.env` (the only place credentials live)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]   # src/automation/config.py -> project root
ENV_FILE = ROOT_DIR / ".env"
ENV_EXAMPLE_FILE = ROOT_DIR / ".env.example"

load_dotenv(ENV_FILE)


def _path(env_name: str, default: Path) -> Path:
    value = os.getenv(env_name)
    if not value:
        return default
    path = Path(os.path.expandvars(value))
    return path if path.is_absolute() else ROOT_DIR / path


DATA_DIR = _path("WIP_DATA_DIR", ROOT_DIR / "data")
TEMPLATE_DIR = _path("WIP_TEMPLATE_DIR", ROOT_DIR / "templates")
DRIVER_DIR = ROOT_DIR / "drivers"


def env(key: str) -> str:
    """Required setting from .env (WEB_URL, EMAIL, PASSWORD, ...)."""
    value = os.getenv(key, "").strip()
    if not value:
        raise RuntimeError(f"{key} belum diisi di {ENV_FILE} (jalankan: just setup)")
    return value


def chromedriver_path() -> Path | None:
    """CHROMEDRIVER_PATH from .env, resolved against the project root."""
    value = os.getenv("CHROMEDRIVER_PATH", "").strip()
    if not value:
        return None
    path = Path(os.path.expandvars(value))
    return (path if path.is_absolute() else ROOT_DIR / path).resolve()
