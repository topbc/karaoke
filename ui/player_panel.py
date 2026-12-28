"""Left-top embedded VLC player panel, transport controls, and Dual-Screen TV pop-out."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from typing import Callable

import customtkinter as ctk

from core.mpv_player import MPVPlayer, MPV_DOWNLOAD_URL
from core.paths import get_resource_path
from core.youtube_engine import format_duration
from ui.theme import COLORS, font


class TVPopoutWindow(ctk.CTkToplevel):
    """Separate TV output window for Dual-Screen karaoke."""

    def __init__(
        self,
        master,
        on_close: Callable[[], None],
        on_next: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._on_close = on_close
        self._on_next = on_next
        self._is_fullscreen = False

        self.title("TOP.SARAWUT Karaoke | TV Output (F11: เต็มจอ / Esc: ออก)")
        self.geometry("960x580")
        self.minsize(640, 400)
        self.configure(fg_color=COLORS["bg_video"])
        try:
            ico_path = get_resource_path("assets/app_icon.ico")
            self.after(150, lambda: self.iconbitmap(ico_path) if self.winfo_exists() else None)
        except Exception:
            pass

        # Top slim header bar
        self._topbar = ctk.CTkFrame(
            self,
            fg_color="#0A0E1C",
            height=40,
            corner_radius=0,
        )
        self._topbar.pack(fill="x", side="top")
        self._topbar.pack_propagate(False)

        self._title_lbl = ctk.CTkLabel(
            self._topbar,
            text="🎤 TOP.SARAWUT Karaoke",
            font=font(13, "bold"),
            text_color=COLORS["neon_cyan"],
            anchor="w",
        )
        self._title_lbl.pack(side="left", padx=14, fill="x", expand=True)

        self._next_lbl = ctk.CTkLabel(
            self._topbar,
            text="",
            font=font(11),
            text_color=COLORS["text_secondary"],
        )
        self._next_lbl.pack(side="left", padx=10)

        self._fs_btn = ctk.CTkButton(
            self._topbar,
            text="⛶ เต็มจอ (F11)",
            width=110,
            height=26,
            corner_radius=6,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["neon_cyan"],
            font=font(11, "bold"),
            command=self.toggle_fullscreen,
        )
        self._fs_btn.pack(side="right", padx=(4, 10))

        # Pure black Tk frame for reliable Windows HWND binding
        self.video_frame = tk.Frame(self, bg="#000000", highlightthickness=0, bd=0)
        self.video_frame.pack(fill="both", expand=True)

        self.video_frame.bind("<Double-Button-1>", lambda _e: self.toggle_fullscreen())
        self.bind("<F11>", lambda _e: self.toggle_fullscreen())
        self.bind("<Escape>", lambda _e: self.exit_fullscreen())
        self.protocol("WM_DELETE_WINDOW", self._handle_close)

    def get_hwnd(self) -> int:
        self.update_idletasks()
        return int(self.video_frame.winfo_id())

    def set_now_playing_text(
        self,
        title: str,
        singer: str = "",
        next_title: str = "",
        next_singer: str = "",
        highlight_next: bool = False,
    ) -> None:
        if title:
            s_part = f"  •  🎤 {singer}" if singer else ""
            self._title_lbl.configure(text=f"NOW PLAYING: {title}{s_part}")
        else:
            self._title_lbl.configure(text="🎤 TOP.SARAWUT Karaoke")
        if next_title:
            ns_part = f"  •  🎤 {next_singer}" if next_singer else ""
            self._next_lbl.configure(
                text=f"ถัดไป: {next_title[:32]}{ns_part}",
                text_color=COLORS["warning"] if highlight_next else COLORS["text_secondary"],
            )
        else:
            self._next_lbl.configure(text="", text_color=COLORS["text_secondary"])

    def toggle_fullscreen(self) -> None:
        self._is_fullscreen = not self._is_fullscreen
        self.attributes("-fullscreen", self._is_fullscreen)
        if self._is_fullscreen:
            self._topbar.pack_forget()
        else:
            self._topbar.pack(fill="x", side="top", before=self.video_frame)
            self._fs_btn.configure(text="⛶ เต็มจอ (F11)")

    def exit_fullscreen(self) -> None:
        if self._is_fullscreen:
            self.toggle_fullscreen()

    def _handle_close(self) -> None:
        cb = self._on_close
        self._on_close = None
        if cb:
            cb()


class PlayerPanel(ctk.CTkFrame):
    """Main video playback panel with transport controls and TV Pop-out toggle."""

    def __init__(
        self,
        master,
        player: MPVPlayer,
        on_next: Callable[[], None],
        on_replay: Callable[[], None],
        on_stop: Callable[[], None],
        on_play_resume: Callable[[], None] | None = None,
        on_toggle_search: Callable[[], None] | None = None,
        on_toggle_queue: Callable[[], None] | None = None,
        on_toggle_expand: Callable[[], None] | None = None,
        on_open_remote: Callable[[], None] | None = None,
        on_open_settings: Callable[[], None] | None = None,
        on_audio_effect_change: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            master,
            fg_color=COLORS["bg_panel"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        self._player = player
        self._on_next = on_next
        self._on_replay = on_replay
        self._on_stop = on_stop
        self._on_play_resume = on_play_resume
        self._on_toggle_search = on_toggle_search
        self._on_toggle_queue = on_toggle_queue
        self._on_toggle_expand = on_toggle_expand
        self._on_open_remote = on_open_remote
        self._on_open_settings = on_open_settings
        self._on_audio_effect_change = on_audio_effect_change

        self._tv_window: TVPopoutWindow | None = None
        self._is_dragging_seek = False
        self._current_length_ms = 0
        self._current_title = ""
        self._current_singer = ""
        self._next_title = ""
        self._next_singer = ""

        self._build_ui()
        self.after(150, self._bind_embedded_hwnd)

    def _build_ui(self) -> None:
        # Header bar
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(10, 6))

        self._badge = ctk.CTkLabel(
            header,
            text="READY",
            font=font(10, "bold"),
            text_color=COLORS["bg_root"],
            fg_color=COLORS["neon_cyan"],
            corner_radius=6,
            width=76,
            height=22,
        )
        self._badge.pack(side="left", padx=(0, 10))

        # Pack fixed-width right-side buttons BEFORE expanding title so they never clip!
        if self._on_toggle_queue is not None:
            self._toggle_queue_btn = ctk.CTkButton(
                header,
                text="🎤 คิว",
                width=96,
                height=30,
                corner_radius=7,
                fg_color=COLORS["bg_card"],
                hover_color=COLORS["bg_card_hover"],
                border_width=1,
                border_color=COLORS["border"],
                text_color=COLORS["neon_pink"],
                font=font(12, "bold"),
                command=self._on_toggle_queue,
            )
            self._toggle_queue_btn.pack(side="right", padx=(4, 0))
        else:
            self._toggle_queue_btn = None

        if self._on_toggle_search is not None:
            self._toggle_search_btn = ctk.CTkButton(
                header,
                text="🔍 ค้นหา",
                width=102,
                height=30,
                corner_radius=7,
                fg_color=COLORS["bg_card"],
                hover_color=COLORS["bg_card_hover"],
                border_width=1,
                border_color=COLORS["border"],
                text_color=COLORS["neon_cyan"],
                font=font(12, "bold"),
                command=self._on_toggle_search,
            )
            self._toggle_search_btn.pack(side="right", padx=(4, 0))
        else:
            self._toggle_search_btn = None

        if self._on_open_remote is not None:
            self._remote_btn = ctk.CTkButton(
                header,
                text="📱 ควบคุมผ่านมือถือ: ปิด",
                width=184,
                height=30,
                corner_radius=7,
                fg_color=COLORS["bg_card"],
                hover_color=COLORS["bg_card_hover"],
                border_width=1,
                border_color=COLORS["text_muted"],
                text_color=COLORS["text_secondary"],
                font=font(12, "bold"),
                command=self._on_open_remote,
            )
            self._remote_btn.pack(side="right", padx=(4, 0))
        else:
            self._remote_btn = None

        if self._on_open_settings is not None:
            self._settings_btn = ctk.CTkButton(
                header,
                text="⚙",
                width=34,
                height=30,
                corner_radius=7,
                fg_color=COLORS["bg_card"],
                hover_color=COLORS["bg_card_hover"],
                border_width=1,
                border_color=COLORS["border"],
                text_color=COLORS["neon_cyan"],
                font=font(14, "bold"),
                command=self._on_open_settings,
            )
            self._settings_btn.pack(side="right", padx=(4, 0))
        else:
            self._settings_btn = None

        self._singer_badge = ctk.CTkLabel(
            header,
            text="",
            font=font(12, "bold"),
            text_color=COLORS["neon_pink"],
            anchor="e",
        )
        self._singer_badge.pack(side="right", padx=(8, 8))

        self._title_label = ctk.CTkLabel(
            header,
            text="เลือกเพลงคาราโอเกะจากช่องค้นหา",
            font=font(14, "bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        )
        self._title_label.pack(side="left", fill="x", expand=True)

        # Video viewport container
        self._video_container = tk.Frame(
            self,
            bg="#000000",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            bd=0,
        )
        self._video_container.pack(fill="both", expand=True, padx=14, pady=(2, 8))

        # Embedded native video frame
        self._video_frame = tk.Frame(self._video_container, bg="#000000", bd=0)
        self._video_frame.pack(fill="both", expand=True)

        # Placeholder overlay (shown when idle or TV popped out)
        self._overlay = ctk.CTkFrame(
            self._video_container,
            fg_color="#070A16",
            corner_radius=0,
        )
        self._overlay_icon = ctk.CTkLabel(
            self._overlay,
            text="🎤",
            font=font(44),
            text_color=COLORS["neon_pink"],
        )
        self._overlay_icon.pack(pady=(36, 4))

        self._overlay_title = ctk.CTkLabel(
            self._overlay,
            text="TOP.SARAWUT Karaoke",
            font=font(20, "bold"),
            text_color=COLORS["neon_cyan"],
        )
        self._overlay_title.pack(pady=2)

        self._overlay_sub = ctk.CTkLabel(
            self._overlay,
            text="ค้นหาเพลง YouTube แล้วกดเล่นหรือเพิ่มลงคิวได้เลย",
            font=font(12),
            text_color=COLORS["text_secondary"],
            justify="center",
        )
        self._overlay_sub.pack(pady=(2, 16))

        self._overlay_action_btn = ctk.CTkButton(
            self._overlay,
            text="",
            height=38,
            corner_radius=9,
            fg_color=COLORS["neon_cyan"],
            hover_color=COLORS["neon_cyan_dim"],
            text_color=COLORS["bg_root"],
            font=font(13, "bold"),
        )

        if not self._player.is_available and self._player.error_message:
            self.show_overlay(
                "⚠",
                "ไม่พบไฟล์เล่นวิดีโอ libmpv-2.dll",
                self._player.error_message,
                COLORS["warning"],
                action_text="ข้อมูล mpv Player",
                action_cmd=lambda: webbrowser.open(MPV_DOWNLOAD_URL),
            )
        else:
            self._overlay.place(relx=0, rely=0, relwidth=1, relheight=1)

        # Seek row
        seek_row = ctk.CTkFrame(self, fg_color="transparent")
        seek_row.pack(fill="x", padx=14, pady=(0, 4))

        self._time_cur = ctk.CTkLabel(
            seek_row,
            text="0:00",
            font=font(11, "bold"),
            text_color=COLORS["neon_cyan"],
            width=46,
            anchor="w",
        )
        self._time_cur.pack(side="left")

        self._seek_slider = ctk.CTkSlider(
            seek_row,
            from_=0.0,
            to=1.0,
            number_of_steps=500,
            height=16,
            progress_color=COLORS["neon_pink"],
            button_color=COLORS["neon_cyan"],
            button_hover_color="#FFFFFF",
            fg_color=COLORS["bg_card"],
            command=self._on_seek_drag,
        )
        self._seek_slider.set(0.0)
        self._seek_slider.pack(side="left", fill="x", expand=True, padx=8)
        self._seek_slider.bind("<ButtonPress-1>", self._on_seek_press)
        self._seek_slider.bind("<ButtonRelease-1>", self._on_seek_release)

        self._time_total = ctk.CTkLabel(
            seek_row,
            text="0:00",
            font=font(11),
            text_color=COLORS["text_secondary"],
            width=46,
            anchor="e",
        )
        self._time_total.pack(side="right")

        # Real-time Vocal Cut toggle button (center-channel reduction)
        self._vocal_cut_btn = ctk.CTkButton(
            seek_row,
            text="ตัดเสียงร้อง",
            width=84,
            height=26,
            corner_radius=7,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["text_secondary"],
            font=font(11, "bold"),
            command=self._toggle_vocal_cut,
        )
        self._vocal_cut_btn.pack(side="right", padx=(6, 4))

        # Compact Fine Pitch control (-0.5 to +0.5 semitones, click center to reset)
        pitch_box = ctk.CTkFrame(
            seek_row,
            fg_color=COLORS["bg_card"],
            corner_radius=7,
            border_width=1,
            border_color=COLORS["border"],
        )
        pitch_box.pack(side="right", padx=(4, 8))

        self._pitch_down_btn = ctk.CTkButton(
            pitch_box,
            text="−",
            width=24,
            height=22,
            corner_radius=5,
            fg_color="transparent",
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["neon_cyan"],
            font=font(14, "bold"),
            command=lambda: self._change_fine_pitch(-0.1),
        )
        self._pitch_down_btn.pack(side="left", padx=(2, 0), pady=2)

        self._pitch_reset_btn = ctk.CTkButton(
            pitch_box,
            text="Pitch 0.0",
            width=64,
            height=22,
            corner_radius=5,
            fg_color="transparent",
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_secondary"],
            font=font(11, "bold"),
            command=lambda: self._set_fine_pitch(0.0),
        )
        self._pitch_reset_btn.pack(side="left", padx=1, pady=2)

        self._pitch_up_btn = ctk.CTkButton(
            pitch_box,
            text="+",
            width=24,
            height=22,
            corner_radius=5,
            fg_color="transparent",
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["neon_pink"],
            font=font(14, "bold"),
            command=lambda: self._change_fine_pitch(0.1),
        )
        self._pitch_up_btn.pack(side="left", padx=(0, 2), pady=2)

        # Compact Key / Transpose control (-6 to +6 semitones, click center to reset)
        key_box = ctk.CTkFrame(
            seek_row,
            fg_color=COLORS["bg_card"],
            corner_radius=7,
            border_width=1,
            border_color=COLORS["border"],
        )
        key_box.pack(side="right", padx=(10, 4))

        self._key_down_btn = ctk.CTkButton(
            key_box,
            text="−",
            width=24,
            height=22,
            corner_radius=5,
            fg_color="transparent",
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["neon_cyan"],
            font=font(14, "bold"),
            command=lambda: self._change_transpose(-1),
        )
        self._key_down_btn.pack(side="left", padx=(2, 0), pady=2)

        self._key_reset_btn = ctk.CTkButton(
            key_box,
            text="คีย์ 0",
            width=52,
            height=22,
            corner_radius=5,
            fg_color="transparent",
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_secondary"],
            font=font(11, "bold"),
            command=lambda: self._set_transpose(0),
        )
        self._key_reset_btn.pack(side="left", padx=1, pady=2)

        self._key_up_btn = ctk.CTkButton(
            key_box,
            text="+",
            width=24,
            height=22,
            corner_radius=5,
            fg_color="transparent",
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["neon_pink"],
            font=font(14, "bold"),
            command=lambda: self._change_transpose(1),
        )
        self._key_up_btn.pack(side="left", padx=(0, 2), pady=2)

        # Controls row
        ctrl = ctk.CTkFrame(self, fg_color="transparent")
        ctrl.pack(fill="x", padx=14, pady=(0, 12))

        self._play_btn = ctk.CTkButton(
            ctrl,
            text="▶ เล่น / พัก",
            width=120,
            height=36,
            corner_radius=8,
            fg_color=COLORS["neon_pink"],
            hover_color=COLORS["neon_pink_dim"],
            text_color="#FFFFFF",
            font=font(13, "bold"),
            command=self.toggle_pause,
        )
        self._play_btn.pack(side="left", padx=(0, 6))

        self._stop_btn = ctk.CTkButton(
            ctrl,
            text="■ หยุด",
            width=76,
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(13),
            command=self._on_stop,
        )
        self._stop_btn.pack(side="left", padx=(0, 6))

        self._replay_btn = ctk.CTkButton(
            ctrl,
            text="↺ ร้องซ้ำ",
            width=88,
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(13),
            command=self._on_replay,
        )
        self._replay_btn.pack(side="left", padx=(0, 6))

        self._next_btn = ctk.CTkButton(
            ctrl,
            text="⏭ เพลงถัดไป",
            width=110,
            height=36,
            corner_radius=8,
            fg_color=COLORS["neon_purple"],
            hover_color=COLORS["neon_purple_dim"],
            text_color="#FFFFFF",
            font=font(13, "bold"),
            command=self._on_next,
        )
        self._next_btn.pack(side="left", padx=(0, 10))

        # Right side: Expand, TV pop-out + Volume
        if self._on_toggle_expand is not None:
            self._expand_btn = ctk.CTkButton(
                ctrl,
                text="⛶ ขยายจอ",
                width=102,
                height=36,
                corner_radius=8,
                fg_color=COLORS["bg_card"],
                border_width=1,
                border_color=COLORS["neon_pink"],
                hover_color=COLORS["neon_pink_dim"],
                text_color=COLORS["neon_pink"],
                font=font(13, "bold"),
                command=self._on_toggle_expand,
            )
            self._expand_btn.pack(side="right", padx=(6, 0))
        else:
            self._expand_btn = None

        self._tv_btn = ctk.CTkButton(
            ctrl,
            text="🖥 แยกจอ TV",
            width=116,
            height=36,
            corner_radius=8,
            fg_color="transparent",
            border_width=1,
            border_color=COLORS["neon_cyan"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["neon_cyan"],
            font=font(13, "bold"),
            command=self.toggle_tv_popout,
        )
        self._tv_btn.pack(side="right", padx=(6, 0))

        self._vol_slider = ctk.CTkSlider(
            ctrl,
            from_=0,
            to=100,
            number_of_steps=100,
            width=96,
            height=14,
            progress_color=COLORS["neon_cyan"],
            button_color="#FFFFFF",
            fg_color=COLORS["bg_card"],
            command=self._on_volume_change,
        )
        self._vol_slider.set(self._player.get_volume())
        self._vol_slider.pack(side="right", padx=(4, 0))

        self._mute_btn = ctk.CTkButton(
            ctrl,
            text="🔊",
            width=36,
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(13),
            command=self._on_mute_toggle,
        )
        self._mute_btn.pack(side="right")

    def _change_transpose(self, delta: int) -> None:
        self._player.set_transpose(self._player.get_transpose() + delta)
        self.refresh_key_ui()
        if self._on_audio_effect_change is not None:
            self._on_audio_effect_change()

    def _set_transpose(self, target: int) -> None:
        self._player.set_transpose(target)
        self.refresh_key_ui()
        if self._on_audio_effect_change is not None:
            self._on_audio_effect_change()

    def _change_fine_pitch(self, delta: float) -> None:
        self._player.set_fine_pitch(self._player.get_fine_pitch() + delta)
        self.refresh_key_ui()
        if self._on_audio_effect_change is not None:
            self._on_audio_effect_change()

    def _set_fine_pitch(self, target: float) -> None:
        self._player.set_fine_pitch(target)
        self.refresh_key_ui()
        if self._on_audio_effect_change is not None:
            self._on_audio_effect_change()

    def _toggle_vocal_cut(self) -> None:
        self._player.toggle_vocal_cut()
        self.refresh_key_ui()
        if self._on_audio_effect_change is not None:
            self._on_audio_effect_change()

    def refresh_key_ui(self) -> None:
        val = self._player.get_transpose()
        if val > 0:
            self._key_reset_btn.configure(text=f"คีย์ +{val}", text_color=COLORS["neon_pink"])
        elif val < 0:
            self._key_reset_btn.configure(text=f"คีย์ {val}", text_color=COLORS["neon_cyan"])
        else:
            self._key_reset_btn.configure(text="คีย์ 0", text_color=COLORS["text_secondary"])

        fp = self._player.get_fine_pitch()
        if fp > 0:
            self._pitch_reset_btn.configure(text=f"Pitch +{fp:.1f}", text_color=COLORS["neon_pink"])
        elif fp < 0:
            self._pitch_reset_btn.configure(text=f"Pitch {fp:.1f}", text_color=COLORS["neon_cyan"])
        else:
            self._pitch_reset_btn.configure(text="Pitch 0.0", text_color=COLORS["text_secondary"])

        if self._player.is_vocal_cut():
            self._vocal_cut_btn.configure(
                text="ตัดเสียงร้อง: เปิด",
                fg_color=COLORS["neon_pink"],
                hover_color=COLORS["neon_pink_dim"],
                border_color=COLORS["neon_pink"],
                text_color="#FFFFFF",
            )
        else:
            self._vocal_cut_btn.configure(
                text="ตัดเสียงร้อง",
                fg_color=COLORS["bg_card"],
                hover_color=COLORS["bg_card_hover"],
                border_color=COLORS["border"],
                text_color=COLORS["text_secondary"],
            )

    def _bind_embedded_hwnd(self) -> None:
        self.update_idletasks()
        if self._tv_window is None:
            self._player.attach_hwnd(int(self._video_frame.winfo_id()))

    def show_overlay(
        self,
        icon: str,
        title: str,
        subtitle: str,
        title_color: str | None = None,
        action_text: str | None = None,
        action_cmd: Callable[[], None] | None = None,
    ) -> None:
        self._overlay_icon.configure(text=icon)
        self._overlay_title.configure(text=title, text_color=title_color or COLORS["neon_cyan"])
        self._overlay_sub.configure(text=subtitle)
        if action_text and action_cmd:
            self._overlay_action_btn.configure(text=action_text, command=action_cmd)
            self._overlay_action_btn.pack(pady=(0, 20))
        else:
            self._overlay_action_btn.pack_forget()
        self._overlay.place(relx=0, rely=0, relwidth=1, relheight=1)

    def hide_overlay(self) -> None:
        if self._tv_window is None:
            self._overlay.place_forget()

    def set_search_toggle_state(self, active: bool) -> None:
        if self._toggle_search_btn is not None:
            self._toggle_search_btn.configure(
                text="🔍 ค้นหา (ซ่อน)" if active else "🔍 ค้นหา",
                fg_color=COLORS["neon_cyan"] if active else COLORS["bg_card"],
                text_color=COLORS["bg_root"] if active else COLORS["neon_cyan"],
            )

    def set_queue_toggle_state(self, active: bool, count: int = 0) -> None:
        if self._toggle_queue_btn is not None:
            suffix = f" ({count})" if count > 0 else ""
            self._toggle_queue_btn.configure(
                text=f"🎤 คิว{suffix} (ซ่อน)" if active else f"🎤 คิว{suffix}",
                fg_color=COLORS["neon_pink"] if active else COLORS["bg_card"],
                text_color="#FFFFFF" if active else COLORS["neon_pink"],
            )

    def set_expand_state(self, expanded: bool) -> None:
        if self._expand_btn is not None:
            self._expand_btn.configure(
                text="🗗 ย่อจอ" if expanded else "⛶ ขยายจอ",
                fg_color=COLORS["neon_pink"] if expanded else COLORS["bg_card"],
                text_color="#FFFFFF" if expanded else COLORS["neon_pink"],
            )

    def set_remote_state(self, running: bool) -> None:
        if self._remote_btn is None:
            return
        if running:
            self._remote_btn.configure(
                text="📱 ควบคุมผ่านมือถือ: เปิด",
                fg_color=COLORS["success"],
                hover_color="#059669",
                border_color=COLORS["success"],
                text_color="#FFFFFF",
            )
        else:
            self._remote_btn.configure(
                text="📱 ควบคุมผ่านมือถือ: ปิด",
                fg_color=COLORS["bg_card"],
                hover_color=COLORS["bg_card_hover"],
                border_color=COLORS["text_muted"],
                text_color=COLORS["text_secondary"],
            )

    def set_status(self, label: str, color: str) -> None:
        self._badge.configure(text=label, fg_color=color)

    def set_track_info(self, title: str, singer: str = "", next_title: str = "") -> None:
        self._current_title = title
        self._current_singer = singer
        self._next_title = next_title

        if title:
            short = title if len(title) <= 46 else f"{title[:43]}..."
            self._title_label.configure(text=short)
            self._singer_badge.configure(text=f"🎤 {singer}" if singer else "")
        else:
            self._title_label.configure(text="เลือกเพลงคาราโอเกะจากช่องค้นหา")
            self._singer_badge.configure(text="")

        if self._tv_window is not None:
            self._tv_window.set_now_playing_text(title, singer, next_title)

    def set_next_title(self, next_title: str, next_singer: str = "") -> None:
        self._next_title = next_title
        self._next_singer = next_singer
        if self._tv_window is not None:
            self._tv_window.set_now_playing_text(
                self._current_title, self._current_singer, self._next_title, self._next_singer
            )

    def toggle_pause(self) -> None:
        if not self._player.is_available:
            return
        state = self._player.get_state_name()
        if state in ("stopped", "ended", "idle", "error"):
            if self._on_play_resume is not None:
                self._on_play_resume()
            return
        self._player.toggle_pause()

    def _on_seek_press(self, _event) -> None:
        self._is_dragging_seek = True

    def _on_seek_release(self, _event) -> None:
        if self._current_length_ms > 0:
            self._player.seek_percent(self._seek_slider.get())
        self._is_dragging_seek = False

    def _on_seek_drag(self, value: float) -> None:
        if self._is_dragging_seek and self._current_length_ms > 0:
            preview_ms = int(float(value) * self._current_length_ms)
            self._time_cur.configure(text=format_duration(preview_ms / 1000.0))

    def _on_volume_change(self, value: float) -> None:
        vol = int(value)
        self._player.set_volume(vol)
        self._mute_btn.configure(text="🔇" if vol == 0 or self._player.is_muted() else "🔊")

    def _on_mute_toggle(self) -> None:
        muted = self._player.toggle_mute()
        self._mute_btn.configure(text="🔇" if muted else "🔊")

    def toggle_tv_popout(self) -> None:
        if self._tv_window is None:
            self.open_tv_popout()
        else:
            self.close_tv_popout()

    def open_tv_popout(self) -> None:
        if self._tv_window is not None:
            self._tv_window.focus()
            return
        win = TVPopoutWindow(self.winfo_toplevel(), on_close=self.close_tv_popout, on_next=self._on_next)
        win.set_now_playing_text(self._current_title, self._current_singer, self._next_title)
        self._tv_window = win
        self._tv_btn.configure(
            text="↩ ดึงจอกลับ",
            fg_color=COLORS["neon_cyan"],
            text_color=COLORS["bg_root"],
        )
        self.show_overlay(
            "📺",
            "กำลังแสดงภาพบนหน้าจอ TV แยก",
            "ดับเบิลคลิกที่หน้าจอ TV หรือกด F11 เพื่อขยายเต็มจอ\nกด 'ดึงจอกลับ' หรือปิดหน้าต่าง TV เพื่อคืนจอมาที่นี่",
            COLORS["neon_cyan"],
        )
        self.after(100, lambda: self._player.reattach_hwnd(win.get_hwnd()))

    def close_tv_popout(self) -> None:
        win = self._tv_window
        self._tv_window = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
        self._tv_btn.configure(
            text="🖥 แยกจอ TV",
            fg_color="transparent",
            text_color=COLORS["neon_cyan"],
        )
        self.update_idletasks()
        self._player.reattach_hwnd(int(self._video_frame.winfo_id()))
        if self._player.get_state_name() in ("playing", "paused", "buffering"):
            self.hide_overlay()
        else:
            self.show_overlay(
                "🎤",
                "TOP.SARAWUT Karaoke",
                "ค้นหาเพลง YouTube แล้วกดเล่นหรือเพิ่มลงคิวได้เลย",
                COLORS["neon_cyan"],
            )

    def refresh_playback_ui(self) -> None:
        state = self._player.get_state_name()
        cur_ms = self._player.get_time_ms()
        len_ms = self._player.get_length_ms()
        self._current_length_ms = len_ms

        if not self._is_dragging_seek:
            self._time_cur.configure(text=format_duration(cur_ms / 1000.0))
            self._time_total.configure(text=format_duration(len_ms / 1000.0) if len_ms > 0 else "--:--")
            if len_ms > 0:
                self._seek_slider.set(max(0.0, min(1.0, cur_ms / len_ms)))
            else:
                self._seek_slider.set(0.0)

        if state == "playing":
            self.set_status("PLAYING", COLORS["success"])
            self._play_btn.configure(text="⏸ พักเพลง")
            # Highlight next singer on TV screen during final 25 seconds of a song
            if self._tv_window is not None and self._next_title and len_ms > 30000:
                highlight = (len_ms - cur_ms) <= 25000
                self._tv_window.set_now_playing_text(
                    self._current_title,
                    self._current_singer,
                    self._next_title,
                    self._next_singer,
                    highlight_next=highlight,
                )
            if self._tv_window is None:
                self.hide_overlay()
        elif state == "paused":
            self.set_status("PAUSED", COLORS["warning"])
            self._play_btn.configure(text="▶ เล่นต่อ")
        elif state == "buffering":
            self.set_status("BUFFERING", COLORS["neon_purple"])
        elif state == "error":
            self.set_status("ERROR", COLORS["danger"])
        elif state == "unavailable":
            self.set_status("NO VLC", COLORS["warning"])
        else:
            self._play_btn.configure(text="▶ เล่น / พัก")

    def has_tv_popout(self) -> bool:
        return self._tv_window is not None

    def toggle_tv_fullscreen(self) -> None:
        if self._tv_window is not None:
            self._tv_window.toggle_fullscreen()

    def cleanup(self) -> None:
        if self._tv_window is not None:
            try:
                self._tv_window.destroy()
            except Exception:
                pass
            self._tv_window = None
