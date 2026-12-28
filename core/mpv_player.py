"""Embedded python-mpv player wrapper with real-time Transpose, Pitch, Vocal Cut, and Dual-Screen TV pop-out."""

from __future__ import annotations

import math
import threading
from typing import Callable

from core.paths import ensure_mpv_environment

MPV_DOWNLOAD_URL = "https://mpv.io/installation/"

_MPV_FOUND, _MPV_DIR = ensure_mpv_environment()
try:
    import mpv  # type: ignore
except Exception as _exc:
    mpv = None
    _MPV_IMPORT_ERROR = str(_exc)
else:
    _MPV_IMPORT_ERROR = None


class MPVPlayer:
    """Manages an embedded libmpv media player bound to a Tk HWND.

    Supports zero-stutter real-time:
    - Transpose (-6 to +6 semitones) via native rubberband filter
    - Fine Pitch (-0.5 to +0.5 semitones, step 0.1) via native rubberband filter
    - Vocal Cut (center-channel reduction) via FFmpeg stereotools filter
    """

    def __init__(self, on_end: Callable[[], None] | None = None) -> None:
        self._on_end = on_end
        self._lock = threading.RLock()
        self._hwnd: int | None = None
        self._current_volume: int = 80
        self._is_muted: bool = False
        self._transpose: int = 0
        self._pitch_fine: float = 0.0
        self._vocal_cut: bool = False
        self._end_flag: bool = False
        self._error_flag: bool = False
        self._has_loaded_file: bool = False
        self._current_stream: dict | None = None

        self.is_available: bool = False
        self.error_message: str | None = None
        self._player = None

        if mpv is None:
            self.error_message = (
                "ไม่พบ libmpv-2.dll สำหรับเล่นวิดีโอ\n"
                "กรุณาตรวจสอบว่ามีไฟล์ mpv/libmpv-2.dll อยู่ในโฟลเดอร์โปรแกรม\n"
                f"({_MPV_IMPORT_ERROR or 'libmpv-2.dll not found'})"
            )
            return

        try:
            self._player = mpv.MPV(
                ytdl=False,
                input_default_bindings=False,
                input_vo_keyboard=False,
                osc=False,
                keep_open=False,
                hwdec="auto-safe",
                cache=True,
                demuxer_max_bytes="64MiB",
                demuxer_readahead_secs=15,
                volume=self._current_volume,
                mute=self._is_muted,
                loglevel="error",
            )
            self._player.event_callback("end-file")(self._on_end_file)
            self.is_available = True
        except Exception as exc:
            self.is_available = False
            self.error_message = (
                "เริ่มต้นใช้งาน mpv Player ไม่สำเร็จ\n"
                "โปรดตรวจสอบไฟล์ mpv/libmpv-2.dll (64-bit)\n"
                f"({exc})"
            )

    def _on_end_file(self, event) -> None:
        """python-mpv delivers end-file as MpvEvent; as_dict() gives {'reason': b'eof'|b'stop'|b'error'...}."""
        try:
            data = event.as_dict() if hasattr(event, "as_dict") else dict(event)
            reason = data.get("reason")
            if isinstance(reason, bytes):
                reason = reason.decode("utf-8", "ignore")
            if not self._has_loaded_file:
                return
            if reason == "eof":
                self._trigger_end()
            elif reason == "error":
                self._has_loaded_file = False
                self._error_flag = True
            # 'stop' / 'quit' / 'redirect' are triggered by our own play()/stop() calls: ignore
        except Exception:
            pass

    def _trigger_end(self) -> None:
        self._has_loaded_file = False
        self._end_flag = True
        if self._on_end:
            try:
                self._on_end()
            except Exception:
                pass

    def consume_end_flag(self) -> bool:
        if self._end_flag:
            self._end_flag = False
            return True
        return False

    def consume_error_flag(self) -> bool:
        if self._error_flag:
            self._error_flag = False
            return True
        return False

    def _build_af_string(self) -> str:
        """Build real-time mpv audio-filter chain combining Vocal Cut and Pitch/Transpose."""
        filters: list[str] = []
        if self._vocal_cut:
            # Attenuate center-panned lead vocals while preserving stereo accompaniment
            filters.append("lavfi=[stereotools=mlev=0.015625]")
        total_semitones = round(self._transpose + self._pitch_fine, 2)
        if total_semitones != 0:
            pitch_scale = math.pow(2.0, total_semitones / 12.0)
            filters.append(f"rubberband=pitch-scale={pitch_scale:.6f}")
        return ",".join(filters)

    def _apply_audio_filters_locked(self) -> None:
        if not self.is_available or self._player is None:
            return
        try:
            self._player.af = self._build_af_string()
        except Exception:
            pass

    def attach_hwnd(self, hwnd: int) -> None:
        """Attach mpv video output to a Windows HWND (e.g. frame.winfo_id())."""
        with self._lock:
            self._hwnd = hwnd
            if self._player is not None and hwnd:
                try:
                    self._player.wid = int(hwnd)
                except Exception:
                    pass

    def reattach_hwnd(self, new_hwnd: int) -> None:
        """Move video output to a new HWND (for Dual-Screen TV pop-out/in)."""
        with self._lock:
            if not self.is_available or self._player is None:
                self._hwnd = new_hwnd
                return

            saved_time = self.get_time_ms()
            was_paused = bool(self.get_state_name() == "paused")
            stream = self._current_stream
            self._hwnd = new_hwnd

            try:
                self._player.wid = int(new_hwnd)
            except Exception:
                pass

            if not stream:
                return

            # Reloading gently at saved position guarantees clean Windows HWND surface rebinding
            self._load_and_play_locked(
                stream["video_url"],
                audio_url=stream.get("audio_url"),
                http_headers=stream.get("http_headers"),
                start_ms=max(0, saved_time),
                auto_pause=was_paused,
            )

    def play_stream(
        self,
        video_url: str,
        audio_url: str | None = None,
        http_headers: dict | None = None,
        start_ms: int = 0,
    ) -> None:
        with self._lock:
            if not self.is_available or self._player is None:
                return
            self._end_flag = False
            self._error_flag = False
            self._current_stream = {
                "video_url": video_url,
                "audio_url": audio_url,
                "http_headers": http_headers or {},
            }
            if self._hwnd:
                try:
                    self._player.wid = int(self._hwnd)
                except Exception:
                    pass
            self._load_and_play_locked(
                video_url, audio_url=audio_url, http_headers=http_headers, start_ms=start_ms
            )

    def _load_and_play_locked(
        self,
        video_url: str,
        audio_url: str | None = None,
        http_headers: dict | None = None,
        start_ms: int = 0,
        auto_pause: bool = False,
    ) -> None:
        self._has_loaded_file = True
        start_ms = max(0, int(start_ms or 0))
        try:
            # Per-file start position (used by TV pop-out reattach / retry resume)
            self._player["start"] = f"{start_ms / 1000.0:.2f}" if start_ms > 0 else "none"
        except Exception:
            pass

        try:
            if http_headers and http_headers.get("User-Agent"):
                self._player.user_agent = str(http_headers["User-Agent"])
        except Exception:
            pass

        try:
            self._player.audio_files = [audio_url] if audio_url else []
        except Exception:
            pass

        self._apply_audio_filters_locked()
        try:
            self._player.volume = self._current_volume
            self._player.mute = self._is_muted
            self._player.pause = bool(auto_pause)
        except Exception:
            pass

        self._player.play(video_url)

    def replay(self) -> None:
        with self._lock:
            if not self.is_available or self._player is None:
                return
            if self._current_stream:
                try:
                    self._player.seek(0, reference="absolute")
                    self._player.pause = False
                except Exception:
                    pass

    def toggle_pause(self) -> bool:
        """Toggle play/pause. Returns True if now playing, False if now paused."""
        with self._lock:
            if not self.is_available or self._player is None:
                return False
            try:
                cur_paused = bool(self._player.pause)
                self._player.pause = not cur_paused
                return cur_paused  # was paused -> now playing
            except Exception:
                return False

    def stop(self) -> None:
        with self._lock:
            self._end_flag = False
            self._error_flag = False
            self._has_loaded_file = False
            self._current_stream = None
            if self._player is not None:
                try:
                    self._player.command("stop")
                except Exception:
                    pass

    def seek_ms(self, ms: int) -> None:
        with self._lock:
            if not self.is_available or self._player is None:
                return
            try:
                target_sec = max(0.0, float(ms) / 1000.0)
                self._player.seek(target_sec, reference="absolute")
            except Exception:
                pass

    def seek_percent(self, percent: float) -> None:
        with self._lock:
            if not self.is_available or self._player is None:
                return
            try:
                pos = max(0.0, min(100.0, float(percent) * 100.0))
                self._player.seek(pos, reference="absolute-percent")
            except Exception:
                pass

    def set_volume(self, volume: int) -> None:
        with self._lock:
            vol = max(0, min(100, int(volume)))
            self._current_volume = vol
            if self._player is not None:
                try:
                    self._player.volume = vol
                    if vol > 0 and self._is_muted:
                        self._is_muted = False
                        self._player.mute = False
                except Exception:
                    pass

    def toggle_mute(self) -> bool:
        with self._lock:
            self._is_muted = not self._is_muted
            if self._player is not None:
                try:
                    self._player.mute = self._is_muted
                except Exception:
                    pass
            return self._is_muted

    def is_muted(self) -> bool:
        return self._is_muted

    def get_volume(self) -> int:
        return self._current_volume

    # ---- Real-time Karaoke Audio Effects (0ms stutter!) ----

    def get_transpose(self) -> int:
        return self._transpose

    def set_transpose(self, semitones: int) -> int:
        """Set key transpose in whole semitones (-6 to +6) in real time."""
        target = max(-6, min(6, int(semitones)))
        with self._lock:
            self._transpose = target
            self._apply_audio_filters_locked()
            return self._transpose

    def get_fine_pitch(self) -> float:
        return self._pitch_fine

    def set_fine_pitch(self, value: float) -> float:
        """Set fine pitch adjustment (-0.5 to +0.5, step 0.1) in real time."""
        target = round(max(-0.5, min(0.5, float(value))), 1)
        if abs(target) < 0.05:
            target = 0.0
        with self._lock:
            self._pitch_fine = target
            self._apply_audio_filters_locked()
            return self._pitch_fine

    def set_transpose_and_pitch(
        self,
        transpose: int | None = None,
        pitch_fine: float | None = None,
    ) -> tuple[int, float]:
        with self._lock:
            if transpose is not None:
                self._transpose = max(-6, min(6, int(transpose)))
            if pitch_fine is not None:
                target = round(max(-0.5, min(0.5, float(pitch_fine))), 1)
                self._pitch_fine = 0.0 if abs(target) < 0.05 else target
            self._apply_audio_filters_locked()
            return self._transpose, self._pitch_fine

    def get_total_pitch(self) -> float:
        return round(self._transpose + self._pitch_fine, 2)

    def get_pitch(self) -> int:
        return self._transpose

    def set_pitch(self, semitones: int) -> int:
        return self.set_transpose(semitones)

    def is_vocal_cut(self) -> bool:
        return self._vocal_cut

    def set_vocal_cut(self, enabled: bool) -> bool:
        """Toggle real-time center-channel vocal reduction (karaoke mode)."""
        with self._lock:
            self._vocal_cut = bool(enabled)
            self._apply_audio_filters_locked()
            return self._vocal_cut

    def toggle_vocal_cut(self) -> bool:
        return self.set_vocal_cut(not self._vocal_cut)

    # ---- Playback State Queries ----

    def is_playing(self) -> bool:
        if not self.is_available or self._player is None:
            return False
        try:
            idle = bool(self._player.core_idle)
            paused = bool(self._player.pause)
            return self._has_loaded_file and not idle and not paused
        except Exception:
            return False

    def get_time_ms(self) -> int:
        if not self.is_available or self._player is None:
            return 0
        try:
            pos = self._player.time_pos
            return int(pos * 1000) if pos and pos > 0 else 0
        except Exception:
            return 0

    def get_length_ms(self) -> int:
        if not self.is_available or self._player is None:
            return 0
        try:
            dur = self._player.duration
            return int(dur * 1000) if dur and dur > 0 else 0
        except Exception:
            return 0

    def get_state_name(self) -> str:
        if not self.is_available or self._player is None:
            return "unavailable"
        try:
            if not self._has_loaded_file:
                return "idle"
            if self._player.paused_for_cache:
                return "buffering"
            if self._player.pause:
                return "paused"
            if self._player.core_idle:
                return "buffering"
            return "playing"
        except Exception:
            return "idle"

    def release(self) -> None:
        with self._lock:
            try:
                if self._player is not None:
                    self._player.terminate()
                    self._player = None
            except Exception:
                pass
