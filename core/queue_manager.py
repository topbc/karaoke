"""Thread-safe JSON-backed karaoke queue and playback history manager."""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime
from typing import Callable

from core.paths import get_queue_file

MAX_HISTORY = 50


class QueueManager:
    def __init__(self, json_path: str | None = None) -> None:
        self._path = json_path or get_queue_file()
        self._lock = threading.RLock()
        self._listeners: list[Callable[[], None]] = []

        self.queue: list[dict] = []
        self.history: list[dict] = []
        self.now_playing: dict | None = None
        self.last_singer: str = ""

        self.load()

    def add_listener(self, callback: Callable[[], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def _notify(self) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb()
            except Exception:
                pass

    def load(self) -> None:
        with self._lock:
            if not os.path.isfile(self._path):
                return
            try:
                with open(self._path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self.queue = list(data.get("queue") or [])
                    self.history = list(data.get("history") or [])
                    self.last_singer = str(data.get("last_singer") or "")
            except Exception:
                # Start cleanly if JSON file is corrupted
                self.queue = []
                self.history = []

    def save(self) -> None:
        with self._lock:
            payload = {
                "queue": self.queue,
                "history": self.history[:MAX_HISTORY],
                "last_singer": self.last_singer,
                "updated_at": datetime.now().isoformat(timespec="seconds"),
            }
            tmp_path = f"{self._path}.tmp"
            try:
                os.makedirs(os.path.dirname(self._path), exist_ok=True)
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, self._path)
            except Exception:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

    def _make_item(self, song: dict, singer: str = "") -> dict:
        clean_singer = (singer or "").strip()
        if clean_singer:
            self.last_singer = clean_singer
        return {
            "uid": uuid.uuid4().hex[:10],
            "id": song.get("id") or "",
            "title": song.get("title") or "Untitled Video",
            "channel": song.get("channel") or "YouTube",
            "duration": song.get("duration"),
            "duration_str": song.get("duration_str") or "--:--",
            "url": song.get("url") or "",
            "thumbnail": song.get("thumbnail") or "",
            "singer": clean_singer or "Guest",
            "added_at": datetime.now().strftime("%H:%M"),
        }

    def add_song(self, song: dict, singer: str = "", play_next: bool = False) -> dict:
        with self._lock:
            item = self._make_item(song, singer)
            if play_next:
                self.queue.insert(0, item)
            else:
                self.queue.append(item)
            self.save()
        self._notify()
        return item

    def set_now_playing_direct(self, song: dict, singer: str = "") -> dict:
        with self._lock:
            if self.now_playing:
                self._push_history(self.now_playing)
            item = self._make_item(song, singer)
            item["played_at"] = datetime.now().strftime("%H:%M")
            self.now_playing = item
            self.save()
        self._notify()
        return item

    def _push_history(self, item: dict) -> None:
        hist_item = dict(item)
        hist_item["played_at"] = datetime.now().strftime("%H:%M")
        self.history.insert(0, hist_item)
        if len(self.history) > MAX_HISTORY:
            self.history = self.history[:MAX_HISTORY]

    def pop_next(self) -> dict | None:
        with self._lock:
            if self.now_playing:
                self._push_history(self.now_playing)
                self.now_playing = None
            if not self.queue:
                self.save()
                nxt = None
            else:
                nxt = self.queue.pop(0)
                nxt["played_at"] = datetime.now().strftime("%H:%M")
                self.now_playing = nxt
                self.save()
        self._notify()
        return nxt

    def finish_current(self) -> dict | None:
        """Archive current song to history and pop next song if available."""
        return self.pop_next()

    def play_from_queue(self, uid: str) -> dict | None:
        with self._lock:
            idx = self._find_index(uid)
            if idx is None:
                return None
            if self.now_playing:
                self._push_history(self.now_playing)
            item = self.queue.pop(idx)
            item["played_at"] = datetime.now().strftime("%H:%M")
            self.now_playing = item
            self.save()
        self._notify()
        return item

    def remove_song(self, uid: str) -> bool:
        with self._lock:
            idx = self._find_index(uid)
            if idx is None:
                return False
            self.queue.pop(idx)
            self.save()
        self._notify()
        return True

    def move_up(self, uid: str) -> bool:
        with self._lock:
            idx = self._find_index(uid)
            if idx is None or idx <= 0:
                return False
            self.queue[idx - 1], self.queue[idx] = self.queue[idx], self.queue[idx - 1]
            self.save()
        self._notify()
        return True

    def move_down(self, uid: str) -> bool:
        with self._lock:
            idx = self._find_index(uid)
            if idx is None or idx >= len(self.queue) - 1:
                return False
            self.queue[idx + 1], self.queue[idx] = self.queue[idx], self.queue[idx + 1]
            self.save()
        self._notify()
        return True

    def requeue_from_history(self, uid: str, singer: str = "") -> dict | None:
        with self._lock:
            found = next((h for h in self.history if h.get("uid") == uid), None)
            if not found:
                return None
            item = self._make_item(found, singer or found.get("singer") or "")
            self.queue.append(item)
            self.save()
        self._notify()
        return item

    def clear_queue(self) -> None:
        with self._lock:
            self.queue.clear()
            self.save()
        self._notify()

    def clear_history(self) -> None:
        with self._lock:
            self.history.clear()
            self.save()
        self._notify()

    def get_snapshot(self) -> dict:
        with self._lock:
            return {
                "queue": list(self.queue),
                "history": list(self.history),
                "now_playing": dict(self.now_playing) if self.now_playing else None,
                "last_singer": self.last_singer,
            }

    def _find_index(self, uid: str) -> int | None:
        for i, item in enumerate(self.queue):
            if item.get("uid") == uid:
                return i
        return None
