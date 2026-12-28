"""Persistent per-song key memory (Transpose/Pitch/Vocal Cut) and Favorites."""

from __future__ import annotations

import json
import os
import threading
from typing import Any

from core.paths import get_song_library_file


class SongLibrary:
    """Thread-safe JSON store for saved song keys and favorite songs."""

    def __init__(self, path: str | None = None) -> None:
        self._path = path or get_song_library_file()
        self._lock = threading.Lock()
        self._keys: dict[str, dict[str, Any]] = {}
        self._favorites: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not os.path.isfile(self._path):
            return
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                keys = raw.get("keys")
                if isinstance(keys, dict):
                    self._keys = keys
                favs = raw.get("favorites")
                if isinstance(favs, list):
                    self._favorites = [x for x in favs if isinstance(x, dict) and x.get("id")]
        except Exception:
            pass

    def _save_locked(self) -> None:
        try:
            tmp = f"{self._path}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(
                    {"keys": self._keys, "favorites": self._favorites},
                    fh,
                    ensure_ascii=False,
                    indent=2,
                )
            os.replace(tmp, self._path)
        except Exception:
            pass

    # ---- Per-song Key Memory ----

    def get_song_audio(self, video_id: str) -> dict[str, Any] | None:
        vid = (video_id or "").strip()
        if not vid:
            return None
        with self._lock:
            entry = self._keys.get(vid)
            return dict(entry) if entry else None

    def save_song_audio(
        self,
        video_id: str,
        transpose: int,
        pitch_fine: float,
        vocal_cut: bool,
    ) -> None:
        vid = (video_id or "").strip()
        if not vid:
            return
        with self._lock:
            t_val = int(transpose)
            p_val = round(float(pitch_fine), 1)
            v_val = bool(vocal_cut)
            if t_val == 0 and abs(p_val) < 0.05 and not v_val:
                # Keep the file tidy when song is back to default
                if vid in self._keys:
                    del self._keys[vid]
                    self._save_locked()
                return
            self._keys[vid] = {
                "transpose": t_val,
                "pitch_fine": p_val,
                "vocal_cut": v_val,
            }
            self._save_locked()

    # ---- Favorites ----

    def is_favorite(self, video_id: str) -> bool:
        vid = (video_id or "").strip()
        if not vid:
            return False
        with self._lock:
            return any(x.get("id") == vid for x in self._favorites)

    def get_favorites(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(x) for x in self._favorites]

    def toggle_favorite(self, song: dict[str, Any]) -> bool:
        """Toggle favorite status. Returns True if now favorited, False if removed."""
        vid = str(song.get("id") or "").strip()
        if not vid:
            return False
        with self._lock:
            for idx, item in enumerate(self._favorites):
                if item.get("id") == vid:
                    self._favorites.pop(idx)
                    self._save_locked()
                    return False
            self._favorites.insert(
                0,
                {
                    "id": vid,
                    "title": song.get("title") or "Untitled Video",
                    "channel": song.get("channel") or "YouTube",
                    "duration": song.get("duration"),
                    "duration_str": song.get("duration_str") or "--:--",
                    "url": song.get("url") or f"https://www.youtube.com/watch?v={vid}",
                    "thumbnail": song.get("thumbnail") or "",
                },
            )
            self._save_locked()
            return True
