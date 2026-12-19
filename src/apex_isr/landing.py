"""HTML console served at ``GET /``.

The console is a single-page application made of static files in ``static/``
(stylesheet + ES modules, no external requests). This module only injects the
package version into ``index.html`` so the served page matches the build.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

__all__ = ["render_index"]

_STATIC_DIR = Path(__file__).resolve().parent / "static"


def render_index(info: dict[str, Any]) -> str:
    """Return the console page with the package version substituted."""
    page = (_STATIC_DIR / "index.html").read_text(encoding="utf-8")
    version = html.escape(str(info.get("version", "unknown")), quote=True)
    return page.replace("__VERSION__", version)
