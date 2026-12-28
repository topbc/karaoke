"""Background update checker for yt-dlp (PyPI) so users know when to update."""

from __future__ import annotations

import threading
from typing import Callable

import requests


def _parse_version_tuple(ver: str) -> tuple[int, ...]:
    parts: list[int] = []
    for token in (ver or "").strip().split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        if digits:
            parts.append(int(digits))
        else:
            break
    return tuple(parts)


def get_installed_ytdlp_version() -> str:
    try:
        import yt_dlp.version

        return str(getattr(yt_dlp.version, "__version__", "") or "")
    except Exception:
        return ""


def check_ytdlp_update_async(
    on_update_available: Callable[[str, str], None],
) -> None:
    """Check PyPI for a newer yt-dlp version without blocking startup."""

    def worker() -> None:
        try:
            current = get_installed_ytdlp_version()
            if not current:
                return
            resp = requests.get("https://pypi.org/pypi/yt-dlp/json", timeout=5)
            if resp.status_code != 200:
                return
            latest = str((resp.json().get("info") or {}).get("version") or "").strip()
            if not latest:
                return
            if _parse_version_tuple(latest) > _parse_version_tuple(current):
                on_update_available(current, latest)
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True, name="ytdlp-update-check").start()
