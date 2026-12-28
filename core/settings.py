"""Thread-safe persistent application settings (stored in app_settings.json)."""

from __future__ import annotations

import json
import os
import threading
from typing import Any

from core.paths import get_settings_file

DEFAULT_SETTINGS: dict[str, Any] = {
    "remote_disable_delete": False,
    "remote_disable_insert": False,
    "remote_disable_play_now": False,
    "remote_disable_controls": False,
    "remote_block_duplicates": False,
    "remote_max_queue_per_singer": 0,  # 0 = unlimited
    "reset_key_on_new_song": True,
    "remember_song_key": True,
    "autoplay_related": False,
}


class SettingsManager:
    """Loads, stores, and persists boolean/int app settings safely."""

    def __init__(self, path: str | None = None) -> None:
        self._path = path or get_settings_file()
        self._lock = threading.Lock()
        self._data: dict[str, Any] = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self) -> None:
        if not os.path.isfile(self._path):
            return
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                for key, default_val in DEFAULT_SETTINGS.items():
                    if key in raw:
                        if isinstance(default_val, bool):
                            self._data[key] = bool(raw[key])
                        elif isinstance(default_val, int):
                            try:
                                self._data[key] = max(0, int(raw[key]))
                            except (TypeError, ValueError):
                                self._data[key] = default_val
                        else:
                            self._data[key] = raw[key]
        except Exception:
            pass

    def _save_locked(self) -> None:
        try:
            tmp = f"{self._path}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self._path)
        except Exception:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, DEFAULT_SETTINGS.get(key, default))

    def get_all(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            default_val = DEFAULT_SETTINGS.get(key)
            if isinstance(default_val, bool):
                self._data[key] = bool(value)
            elif isinstance(default_val, int):
                try:
                    self._data[key] = max(0, int(value))
                except (TypeError, ValueError):
                    self._data[key] = default_val
            else:
                self._data[key] = value
            self._save_locked()

    def reset_defaults(self) -> dict[str, Any]:
        with self._lock:
            self._data = dict(DEFAULT_SETTINGS)
            self._save_locked()
            return dict(self._data)
