"""Vercel entrypoint.

Vercel looks for a FastAPI instance named ``app`` in files such as ``main.py``
at the project root. The real application lives in ``api/app`` so the local
Docker image and the Vercel function share exactly the same code.
"""
from __future__ import annotations

import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parent / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.main import app  # noqa: E402

__all__ = ["app"]
