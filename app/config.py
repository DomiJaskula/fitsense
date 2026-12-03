"""Application configuration and local storage paths."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _project_path(value: str) -> Path:
    """Resolve a configured path relative to the project root when needed."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
DATABASE_PATH = _project_path(os.getenv("DATABASE_PATH", "data/wardrobe.db"))
IMAGE_DIR = _project_path(os.getenv("IMAGE_DIR", "data/images"))
