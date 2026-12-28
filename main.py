"""Neon KTV Desktop — Standalone YouTube Karaoke GUI Application."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from core.mpv_player import MPVPlayer
from core.paths import get_resource_path
from core.queue_manager import QueueManager
from core.remote_server import RemoteServer
from core.settings import SettingsManager
from core.song_library import SongLibrary
from core.updater import check_ytdlp_update_async
from core.youtube_engine import YouTubeEngine
from ui.disclaimer_dialog import DisclaimerDialog
from ui.player_panel import PlayerPanel
from ui.queue_panel import QueuePanel
from ui.remote_dialog import RemoteQRDialog
from ui.search_panel import SearchPanel
from ui.settings_dialog import SettingsDialog
from ui.support_dialog import SupportDialog
from ui.theme import COLORS, font


class NeonKTVApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title("TOP.SARAWUT Karaoke")
        self.geometry("1360x820")
        self.minsize(1080, 680)
        self.configure(fg_color=COLORS["bg_root"])
        self._apply_window_icon(self)

        # Core engines
        self.yt = YouTubeEngine()
        self.qm = QueueManager()
        self.player = MPVPlayer()
        self.settings = SettingsManager()
        self.library = SongLibrary()
        self._current_video_id: str = ""

        self._poll_job: str | None = None
        self._toast_job: str | None = None
        self._toast_win: ctk.CTkToplevel | None = None
        self._toast_card: ctk.CTkFrame | None = None
        self._toast_accent: ctk.CTkFrame | None = None
        self._toast_title: ctk.CTkLabel | None = None
        self._toast_body: ctk.CTkLabel | None = None
        self._is_loading_stream = False
        self._retry_job: str | None = None
        self._retry_count: int = 0
        self._max_retries: int = 2
        self._active_track_uid: str = ""
        self._sidebar_visible = True
        self._sidebar_tab = "search"  # "search" or "queue"
        self._is_expanded = False
        self._sidebar_visible_before_expand = True
        self._remote_dialog: RemoteQRDialog | None = None
        self._settings_dialog: SettingsDialog | None = None
        self._support_dialog: SupportDialog | None = None

        self.remote = RemoteServer(
            yt_engine=self.yt,
            queue_manager=self.qm,
            get_player_status=self._get_remote_player_status,
            on_action=lambda act, payload: self.after(0, lambda: self._handle_remote_action(act, payload)),
            get_settings=self.settings.get_all,
        )
        # Start Mobile Remote only on demand when user clicks the button (avoids unnecessary Firewall prompt)

        self._build_layout()
        self._bind_shortcuts()

        # Start maximized to full screen on launch
        self.after(50, self._maximize_window)

        # Show copyright/personal-use disclaimer popup on every launch
        self.after(260, self._show_disclaimer)

        # Non-blocking background check for newer yt-dlp release
        check_ytdlp_update_async(
            lambda cur, latest: self.after(
                0,
                lambda: self.show_toast(
                    f"พบ yt-dlp เวอร์ชันใหม่ {latest} (ปัจจุบัน {cur})",
                    color=COLORS["warning"],
                    duration_ms=4500,
                    title="🔔 แจ้งเตือนอัปเดต",
                ),
            )
        )

        self.qm.add_listener(lambda: self.after(0, self._on_queue_changed))
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Start periodic playback polling loop
        self._poll_playback()

    def _apply_window_icon(self, win) -> None:
        try:
            ico_path = get_resource_path("assets/app_icon.ico")
            win.iconbitmap(ico_path)
            win.after(200, lambda: win.iconbitmap(ico_path) if win.winfo_exists() else None)
        except Exception:
            pass

    def _show_disclaimer(self) -> None:
        DisclaimerDialog(
            self,
            on_accept=None,
            on_decline=self._on_close,
        )

    def _maximize_window(self) -> None:
        try:
            self.state("zoomed")
        except Exception:
            pass

    def _build_layout(self) -> None:
        # Left side: large full-height Player Panel
        self.player_panel = PlayerPanel(
            self,
            player=self.player,
            on_next=self.play_next_in_queue,
            on_replay=self.replay_current,
            on_stop=self.stop_playback,
            on_play_resume=self.resume_or_play_current,
            on_toggle_search=self.toggle_search_panel,
            on_toggle_queue=self.toggle_queue_panel,
            on_toggle_expand=self.toggle_expand_player,
            on_open_remote=self.open_remote_dialog,
            on_open_settings=self.open_settings_dialog,
            on_audio_effect_change=self._save_current_song_audio,
        )

        # Right sidebar container holding switchable Search / Queue panels
        # Fixed width + grid_propagate(False) keeps the video player size locked!
        self.sidebar = ctk.CTkFrame(self, fg_color="transparent", width=440)
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(1, weight=1)
        self.sidebar.grid_columnconfigure(0, weight=1)

        tab_bar = ctk.CTkFrame(
            self.sidebar,
            fg_color=COLORS["bg_panel"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
        )
        tab_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        tab_bar.grid_columnconfigure(0, weight=1)
        tab_bar.grid_columnconfigure(1, weight=1)
        tab_bar.grid_columnconfigure(2, weight=0)

        self._tab_search_btn = ctk.CTkButton(
            tab_bar,
            text="🔍 ค้นหาเพลง",
            height=36,
            corner_radius=9,
            fg_color=COLORS["neon_cyan"],
            hover_color=COLORS["neon_cyan_dim"],
            text_color=COLORS["bg_root"],
            font=font(13, "bold"),
            command=lambda: self.show_sidebar_tab("search"),
        )
        self._tab_search_btn.grid(row=0, column=0, sticky="ew", padx=(5, 3), pady=5)

        self._tab_queue_btn = ctk.CTkButton(
            tab_bar,
            text="🎤 คิวเพลง (0)",
            height=36,
            corner_radius=9,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(13, "bold"),
            command=lambda: self.show_sidebar_tab("queue"),
        )
        self._tab_queue_btn.grid(row=0, column=1, sticky="ew", padx=(3, 3), pady=5)

        self._tab_support_btn = ctk.CTkButton(
            tab_bar,
            text="☕ สนับสนุน",
            width=92,
            height=36,
            corner_radius=9,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["warning"],
            font=font(12, "bold"),
            command=self.open_support_dialog,
        )
        self._tab_support_btn.grid(row=0, column=2, sticky="e", padx=(3, 5), pady=5)

        self.search_panel = SearchPanel(
            self.sidebar,
            engine=self.yt,
            on_add_queue=self.handle_add_queue,
            on_play_next=self.handle_play_next,
            on_play_now=self.handle_play_now,
            song_library=self.library,
        )

        self.queue_panel = QueuePanel(
            self.sidebar,
            queue_manager=self.qm,
            on_play_queue_item=self.handle_play_queue_item,
        )

        self._apply_grid_layout()

    def _apply_grid_layout(self) -> None:
        if not hasattr(self, "player_panel") or not hasattr(self, "sidebar"):
            return

        self.grid_rowconfigure(0, weight=1)
        if self._sidebar_visible:
            self.grid_columnconfigure(0, weight=1, minsize=560)
            self.grid_columnconfigure(1, weight=0, minsize=440)
            self.player_panel.grid(row=0, column=0, columnspan=1, sticky="nsew", padx=(10, 6), pady=10)
            self.sidebar.grid(row=0, column=1, sticky="nsew", padx=(6, 10), pady=10)

            if self._sidebar_tab == "search":
                self.queue_panel.grid_remove()
                self.search_panel.grid(row=1, column=0, sticky="nsew")
                self._tab_search_btn.configure(
                    fg_color=COLORS["neon_cyan"],
                    hover_color=COLORS["neon_cyan_dim"],
                    text_color=COLORS["bg_root"],
                )
                self._tab_queue_btn.configure(
                    fg_color=COLORS["bg_card"],
                    hover_color=COLORS["bg_card_hover"],
                    text_color=COLORS["text_primary"],
                )
            else:
                self.search_panel.grid_remove()
                self.queue_panel.grid(row=1, column=0, sticky="nsew")
                self._tab_queue_btn.configure(
                    fg_color=COLORS["neon_pink"],
                    hover_color=COLORS["neon_pink_dim"],
                    text_color="#FFFFFF",
                )
                self._tab_search_btn.configure(
                    fg_color=COLORS["bg_card"],
                    hover_color=COLORS["bg_card_hover"],
                    text_color=COLORS["text_primary"],
                )
        else:
            self.grid_columnconfigure(0, weight=1, minsize=0)
            self.grid_columnconfigure(1, weight=0, minsize=0)
            self.sidebar.grid_remove()
            pad = 0 if self._is_expanded else 10
            self.player_panel.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=pad, pady=pad)

        q_count = len(self.qm.get_snapshot()["queue"])
        self._tab_queue_btn.configure(text=f"🎤 คิวเพลง ({q_count})")
        self.player_panel.set_search_toggle_state(self._sidebar_visible and self._sidebar_tab == "search")
        self.player_panel.set_queue_toggle_state(
            self._sidebar_visible and self._sidebar_tab == "queue", count=q_count
        )
        self.player_panel.set_expand_state(self._is_expanded)

    def show_sidebar_tab(self, tab: str) -> None:
        self._sidebar_tab = tab
        self._sidebar_visible = True
        self._apply_grid_layout()
        if tab == "search":
            self.search_panel.focus_search()

    def toggle_search_panel(self) -> None:
        if self._sidebar_visible and self._sidebar_tab == "search":
            self._sidebar_visible = False
        else:
            self._sidebar_tab = "search"
            self._sidebar_visible = True
        self._apply_grid_layout()
        if self._sidebar_visible and self._sidebar_tab == "search":
            self.search_panel.focus_search()

    def toggle_queue_panel(self) -> None:
        if self._sidebar_visible and self._sidebar_tab == "queue":
            self._sidebar_visible = False
        else:
            self._sidebar_tab = "queue"
            self._sidebar_visible = True
        self._apply_grid_layout()

    def toggle_expand_player(self) -> None:
        if not self._is_expanded:
            self._sidebar_visible_before_expand = self._sidebar_visible
            self._is_expanded = True
            self._sidebar_visible = False
            self.attributes("-fullscreen", True)
        else:
            self._is_expanded = False
            self.attributes("-fullscreen", False)
            self._sidebar_visible = self._sidebar_visible_before_expand
            self.after(20, self._maximize_window)
        self._apply_grid_layout()

    def _exit_expand_if_active(self) -> None:
        if self._is_expanded:
            self.toggle_expand_player()

    def _bind_shortcuts(self) -> None:
        self.bind("<space>", self._shortcut_space)
        self.bind("<Control-Right>", lambda _e: self.play_next_in_queue())
        self.bind("<Control-f>", lambda _e: self.show_sidebar_tab("search"))
        self.bind("<F11>", self._shortcut_f11)
        self.bind("<Escape>", lambda _e: self._exit_expand_if_active())

    def _shortcut_f11(self, _event) -> None:
        if self.player_panel.has_tv_popout():
            self.player_panel.toggle_tv_fullscreen()
        else:
            self.toggle_expand_player()

    def _shortcut_space(self, event) -> None:
        # Ignore space while typing inside an Entry/Text widget
        widget = event.widget
        if isinstance(widget, (tk.Entry, tk.Text, ctk.CTkEntry)):
            return
        self.player_panel.toggle_pause()

    def _on_queue_changed(self) -> None:
        self.queue_panel.refresh()
        snap = self.qm.get_snapshot()
        nxt_title = snap["queue"][0]["title"] if snap["queue"] else ""
        nxt_singer = (snap["queue"][0].get("singer") or "") if snap["queue"] else ""
        self.player_panel.set_next_title(nxt_title, nxt_singer)
        q_count = len(snap["queue"])
        self._tab_queue_btn.configure(text=f"🎤 คิวเพลง ({q_count})")
        self.player_panel.set_queue_toggle_state(
            self._sidebar_visible and self._sidebar_tab == "queue", count=q_count
        )

    # ---- Floating Top-Most Toast Card (always visible above VLC HWND video) ----

    def show_toast(
        self,
        message: str,
        color: str | None = None,
        duration_ms: int = 2500,
        title: str | None = None,
    ) -> None:
        accent = color or COLORS["neon_cyan"]
        if self._toast_job is not None:
            try:
                self.after_cancel(self._toast_job)
            except Exception:
                pass
            self._toast_job = None

        # Split optional "Header: body" into crisp 2-line floating card
        if title is None:
            if ": " in message:
                head, body = message.split(": ", 1)
            else:
                head, body = message, ""
        else:
            head, body = title, message

        if self._toast_win is None or not self._toast_win.winfo_exists():
            win = ctk.CTkToplevel(self)
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            win.configure(fg_color=COLORS["bg_root"])
            try:
                win.attributes("-alpha", 0.96)
            except Exception:
                pass

            card = ctk.CTkFrame(
                win,
                fg_color="#111831",
                corner_radius=12,
                border_width=2,
                border_color=accent,
            )
            card.pack(fill="both", expand=True)

            bar = ctk.CTkFrame(card, width=6, corner_radius=3, fg_color=accent)
            bar.pack(side="left", fill="y", padx=(6, 10), pady=8)

            text_box = ctk.CTkFrame(card, fg_color="transparent")
            text_box.pack(side="left", fill="both", expand=True, padx=(0, 14), pady=8)

            lbl_title = ctk.CTkLabel(
                text_box,
                text="",
                font=font(14, "bold"),
                text_color=accent,
                anchor="w",
                justify="left",
            )
            lbl_title.pack(fill="x", anchor="w")

            lbl_body = ctk.CTkLabel(
                text_box,
                text="",
                font=font(12),
                text_color=COLORS["text_primary"],
                anchor="w",
                justify="left",
                wraplength=310,
            )
            lbl_body.pack(fill="x", anchor="w", pady=(2, 0))

            # Allow click anywhere on card to dismiss immediately
            for w in (win, card, bar, text_box, lbl_title, lbl_body):
                w.bind("<Button-1>", lambda _e: self._hide_toast())

            self._toast_win = win
            self._toast_card = card
            self._toast_accent = bar
            self._toast_title = lbl_title
            self._toast_body = lbl_body

        self._toast_card.configure(border_color=accent)
        self._toast_accent.configure(fg_color=accent)
        self._toast_title.configure(text=head, text_color=accent)
        self._toast_body.configure(text=body)

        # Position cleanly at top-center of main window (always clear of taskbar & controls)
        self.update_idletasks()
        card_w = 370
        card_h = 72 if body else 52
        x = self.winfo_rootx() + (self.winfo_width() - card_w) // 2
        y = self.winfo_rooty() + 68
        self._toast_win.geometry(f"{card_w}x{card_h}+{max(12, x)}+{max(12, y)}")
        self._toast_win.deiconify()
        self._toast_win.lift()

        self._toast_job = self.after(duration_ms, self._hide_toast)

    def _hide_toast(self) -> None:
        self._toast_job = None
        if self._toast_win is not None and self._toast_win.winfo_exists():
            try:
                self._toast_win.withdraw()
            except Exception:
                pass

    def _find_duplicate_positions(self, song: dict) -> list[int]:
        vid = song.get("id") or ""
        if not vid:
            return []
        snap = self.qm.get_snapshot()
        return [i + 1 for i, item in enumerate(snap["queue"]) if item.get("id") == vid]

    # ---- Actions from Search / Queue Panels ----

    def handle_add_queue(self, song: dict) -> None:
        singer = self.queue_panel.get_singer_name()
        dup_pos = self._find_duplicate_positions(song)
        self.qm.add_song(song, singer=singer, play_next=False)
        title = song.get("title") or "เพลง"
        short = title if len(title) <= 32 else f"{title[:29]}..."
        q_len = len(self.qm.get_snapshot()["queue"])
        if dup_pos:
            self.show_toast(
                f"⚠ มีในคิวแล้ว (#{dup_pos[0]}) — เพิ่มซ้ำคิว #{q_len}: {short}",
                color=COLORS["warning"],
                duration_ms=2800,
            )
        else:
            self.show_toast(
                f"✓ เพิ่มลงคิว #{q_len} แล้ว: {short}",
                color=COLORS["neon_cyan"],
            )

    def handle_play_next(self, song: dict) -> None:
        singer = self.queue_panel.get_singer_name()
        dup_pos = self._find_duplicate_positions(song)
        self.qm.add_song(song, singer=singer, play_next=True)
        title = song.get("title") or "เพลง"
        short = title if len(title) <= 32 else f"{title[:29]}..."
        if dup_pos:
            self.show_toast(
                f"⚠ มีในคิวแล้ว — แทรกซ้ำเป็นคิว #1: {short}",
                color=COLORS["warning"],
                duration_ms=2800,
            )
        else:
            self.show_toast(
                f"⚡ แทรกเป็นคิว #1 แล้ว: {short}",
                color=COLORS["neon_purple"],
            )

    def handle_play_now(self, song: dict) -> None:
        singer = self.queue_panel.get_singer_name()
        item = self.qm.set_now_playing_direct(song, singer=singer)
        title = song.get("title") or "เพลง"
        short = title if len(title) <= 32 else f"{title[:29]}..."
        self.show_toast(f"▶ กำลังเปิดเพลง: {short}", color=COLORS["neon_pink"])
        self._start_track(item)

    def handle_play_queue_item(self, uid: str) -> None:
        item = self.qm.play_from_queue(uid)
        if item:
            self._start_track(item)

    def _save_current_song_audio(self) -> None:
        if not self._current_video_id or not self.settings.get("remember_song_key", True):
            return
        self.library.save_song_audio(
            self._current_video_id,
            transpose=self.player.get_transpose(),
            pitch_fine=self.player.get_fine_pitch(),
            vocal_cut=self.player.is_vocal_cut(),
        )

    def _apply_song_key_policy(self, video_id: str) -> None:
        self._current_video_id = video_id
        saved = self.library.get_song_audio(video_id) if self.settings.get("remember_song_key", True) else None
        if saved is not None:
            self.player.set_transpose_and_pitch(
                transpose=int(saved.get("transpose", 0)),
                pitch_fine=float(saved.get("pitch_fine", 0.0)),
            )
            self.player.set_vocal_cut(bool(saved.get("vocal_cut", False)))
            self.player_panel.refresh_key_ui()
            if saved.get("transpose") or saved.get("pitch_fine") or saved.get("vocal_cut"):
                self.show_toast(
                    f"Transpose {saved.get('transpose', 0):+d} • Pitch {saved.get('pitch_fine', 0.0):+.1f}",
                    color=COLORS["neon_cyan"],
                    duration_ms=2600,
                    title="🎵 โหลดคีย์ที่จำไว้",
                )
        elif self.settings.get("reset_key_on_new_song", True):
            self.player.set_transpose_and_pitch(transpose=0, pitch_fine=0.0)
            self.player.set_vocal_cut(False)
            self.player_panel.refresh_key_ui()

    def _autoplay_related_song(self, seed_vid: str) -> None:
        import threading

        def worker() -> None:
            try:
                recs = self.yt._fetch_mix_recommendations(seed_vid, limit=10)
            except Exception:
                recs = []
            picked = next((r for r in recs if r.get("id") and r.get("id") != seed_vid), None)
            if not picked:
                self.after(
                    0,
                    lambda: (
                        self.stop_playback(),
                        self.player_panel.show_overlay(
                            "🎉",
                            "ร้องครบทุกเพลงในคิวแล้ว!",
                            "ค้นหาเพลงใหม่ด้านล่างเพื่อเริ่มร้องต่อได้เลย",
                            COLORS["neon_cyan"],
                        ),
                    ),
                )
                return

            def play_it() -> None:
                if self.qm.get_snapshot()["queue"]:
                    return  # User added a song while fetching
                item = self.qm.set_now_playing_direct(picked, singer="Autoplay")
                self.show_toast(
                    picked.get("title") or "",
                    color=COLORS["warning"],
                    duration_ms=2800,
                    title="🔥 เล่นเพลงแนะนำต่ออัตโนมัติ",
                )
                self._start_track(item)

            self.after(0, play_it)

        threading.Thread(target=worker, daemon=True, name="yt-autoplay").start()

    def play_next_in_queue(self) -> None:
        prev_vid = self._current_video_id
        nxt = self.qm.pop_next()
        if nxt:
            self._start_track(nxt)
        elif prev_vid and self.settings.get("autoplay_related", False):
            self.player_panel.show_overlay(
                "🔥",
                "กำลังค้นหาเพลงแนะนำแนวเดียวกัน...",
                "เล่นต่อให้อัตโนมัติเมื่อคิวว่าง",
                COLORS["warning"],
            )
            self._autoplay_related_song(prev_vid)
        else:
            self.stop_playback()
            self.player_panel.show_overlay(
                "🎉",
                "ร้องครบทุกเพลงในคิวแล้ว!",
                "ค้นหาเพลงใหม่ด้านล่างเพื่อเริ่มร้องต่อได้เลย",
                COLORS["neon_cyan"],
            )

    def resume_or_play_current(self) -> None:
        """Restart current stopped track (or start first song in queue if none)."""
        if not self.player.is_available or self._is_loading_stream:
            return
        snap = self.qm.get_snapshot()
        if snap["now_playing"]:
            self._start_track(snap["now_playing"])
        elif snap["queue"]:
            self.play_next_in_queue()

    def replay_current(self) -> None:
        if not self.player.is_available:
            return
        snap = self.qm.get_snapshot()
        if snap["now_playing"]:
            if self.player.get_state_name() in ("ended", "stopped", "idle", "error"):
                self._start_track(snap["now_playing"])
            else:
                self.player.replay()

    def _cancel_retry(self) -> None:
        if self._retry_job is not None:
            try:
                self.after_cancel(self._retry_job)
            except Exception:
                pass
            self._retry_job = None

    def stop_playback(self) -> None:
        self._cancel_retry()
        self.yt.cancel_resolve()
        self._is_loading_stream = False
        self._active_track_uid = ""
        self._retry_count = 0
        self.player.stop()
        self.player_panel.set_status("STOPPED", COLORS["text_muted"])
        if self.player.is_available:
            self.player_panel.show_overlay(
                "🎤",
                "TOP.SARAWUT Karaoke",
                "หยุดเล่นแล้ว — กดเล่นเพลงถัดไปหรือค้นหาเพลงใหม่",
                COLORS["neon_cyan"],
            )

    def _start_track(self, item: dict, retry_attempt: int = 0) -> None:
        if not self.player.is_available:
            self.player_panel.show_overlay(
                "⚠",
                "ไม่พบไฟล์เล่นวิดีโอ libmpv-2.dll",
                self.player.error_message or "กรุณาตรวจสอบไฟล์ mpv/libmpv-2.dll",
                COLORS["warning"],
                action_text="ข้อมูล mpv Player",
                action_cmd=lambda: __import__("webbrowser").open("https://mpv.io/installation/"),
            )
            return

        self._cancel_retry()
        self._retry_count = retry_attempt
        track_uid = str(item.get("uid") or item.get("id") or "")
        self._active_track_uid = track_uid
        if retry_attempt == 0:
            self._apply_song_key_policy(str(item.get("id") or ""))

        title = item.get("title") or "Untitled"
        singer = item.get("singer") or "Guest"
        snap = self.qm.get_snapshot()
        nxt_title = snap["queue"][0]["title"] if snap["queue"] else ""

        self._is_loading_stream = True
        self.player.stop()
        self.player_panel.set_track_info(title, singer, nxt_title)
        if retry_attempt > 0:
            self.player_panel.set_status(f"RETRY {retry_attempt}/{self._max_retries}", COLORS["warning"])
            self.player_panel.show_overlay(
                "🔄",
                f"กำลังลองเชื่อมต่อใหม่ ({retry_attempt}/{self._max_retries})...",
                f"{title}\nร้องโดย: {singer}",
                COLORS["warning"],
            )
        else:
            self.player_panel.set_status("LOADING", COLORS["neon_cyan"])
            self.player_panel.show_overlay(
                "⏳",
                "กำลังเตรียมวิดีโอ...",
                f"{title}\nร้องโดย: {singer}",
                COLORS["neon_cyan"],
            )

        video_url = item.get("url") or f"https://www.youtube.com/watch?v={item.get('id')}"

        def on_done(stream_info: dict) -> None:
            def play_on_ui() -> None:
                if self._active_track_uid != track_uid:
                    return
                self._is_loading_stream = False
                self.player_panel.hide_overlay()
                self.player.play_stream(
                    stream_info["video_url"],
                    audio_url=stream_info.get("audio_url"),
                    http_headers=stream_info.get("http_headers"),
                )
                self.player_panel.set_status("PLAYING", COLORS["success"])

            self.after(0, play_on_ui)

        def on_error(err: str) -> None:
            def show_err() -> None:
                if self._active_track_uid != track_uid:
                    return
                if self._retry_count < self._max_retries:
                    nxt_try = self._retry_count + 1
                    self._retry_count = nxt_try
                    self.player_panel.set_status(f"RETRY {nxt_try}/{self._max_retries}", COLORS["warning"])
                    self.player_panel.show_overlay(
                        "🔄",
                        f"โหลดสะดุด กำลังลองใหม่อัตโนมัติ ({nxt_try}/{self._max_retries})...",
                        f"{title}",
                        COLORS["warning"],
                    )
                    self._retry_job = self.after(
                        800,
                        lambda: self._start_track(item, retry_attempt=nxt_try)
                        if self._active_track_uid == track_uid
                        else None,
                    )
                    return

                self._is_loading_stream = False
                self.player_panel.set_status("ERROR", COLORS["danger"])
                self.player_panel.show_overlay(
                    "❌",
                    "ไม่สามารถเปิดเพลงนี้ได้",
                    f"{err[:180]}\nกด 'ร้องซ้ำ' หรือ 'เพลงถัดไป'",
                    COLORS["danger"],
                )

            self.after(0, show_err)

        self.yt.resolve_stream(
            video_url,
            on_done=on_done,
            on_error=on_error,
            prefer_fallback=(retry_attempt > 0),
        )

    def _poll_playback(self) -> None:
        if not self._is_loading_stream:
            self.player_panel.refresh_playback_ui()

            if self.player.consume_end_flag():
                self.play_next_in_queue()
            elif self.player.consume_error_flag():
                snap = self.qm.get_snapshot()
                cur_item = snap.get("now_playing")
                if cur_item and self._retry_count < self._max_retries:
                    nxt_try = self._retry_count + 1
                    self._retry_count = nxt_try
                    self.player_panel.set_status(f"RETRY {nxt_try}/{self._max_retries}", COLORS["warning"])
                    self.player_panel.show_overlay(
                        "🔄",
                        f"สตรีมสะดุด กำลังโหลดใหม่อัตโนมัติ ({nxt_try}/{self._max_retries})...",
                        f"{cur_item.get('title') or ''}",
                        COLORS["warning"],
                    )
                    uid_snapshot = self._active_track_uid
                    self._retry_job = self.after(
                        700,
                        lambda: self._start_track(cur_item, retry_attempt=nxt_try)
                        if self._active_track_uid == uid_snapshot
                        else None,
                    )
                else:
                    self.player_panel.set_status("ERROR", COLORS["danger"])
                    self.player_panel.show_overlay(
                        "❌",
                        "เกิดข้อผิดพลาดขณะเล่นสตรีม",
                        "กด 'ร้องซ้ำ' เพื่อลองใหม่ หรือกด 'เพลงถัดไป'",
                        COLORS["danger"],
                    )

        self._poll_job = self.after(250, self._poll_playback)

    def open_settings_dialog(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog.focus()
            return
        self._settings_dialog = SettingsDialog(self, settings=self.settings)

    def open_support_dialog(self) -> None:
        if self._support_dialog is not None and self._support_dialog.winfo_exists():
            self._support_dialog.focus()
            return
        self._support_dialog = SupportDialog(self)

    def _stop_remote_server(self) -> None:
        self.remote.stop()
        self.player_panel.set_remote_state(False)
        self.show_toast("📱 ปิดการควบคุมผ่านมือถือแล้ว", color=COLORS["text_muted"])

    def open_remote_dialog(self) -> None:
        if self._remote_dialog is not None and self._remote_dialog.winfo_exists():
            self._remote_dialog.focus()
            return
        was_running = self.remote.is_running
        try:
            url = self.remote.start()
        except Exception as exc:
            self.player_panel.set_remote_state(False)
            self.show_toast(f"❌ เปิดการควบคุมผ่านมือถือไม่สำเร็จ: {exc}", color=COLORS["danger"], duration_ms=3200)
            return
        self.player_panel.set_remote_state(True)
        if not was_running:
            self.show_toast("📱 เปิดการควบคุมผ่านมือถือแล้ว", color=COLORS["success"])
        self._remote_dialog = RemoteQRDialog(
            self,
            url=url,
            token=self.remote.token,
            on_stop=self._stop_remote_server,
        )

    def _get_remote_player_status(self) -> dict:
        return {
            "state": self.player.get_state_name(),
            "volume": self.player.get_volume(),
            "muted": self.player.is_muted(),
            "time_ms": self.player.get_time_ms(),
            "length_ms": self.player.get_length_ms(),
            "transpose": self.player.get_transpose(),
            "pitch_fine": self.player.get_fine_pitch(),
            "vocal_cut": self.player.is_vocal_cut(),
        }

    def _handle_remote_action(self, action: str, payload: dict) -> None:
        if action == "toggle_pause":
            self.player_panel.toggle_pause()
        elif action == "next":
            self.play_next_in_queue()
        elif action == "replay":
            self.replay_current()
        elif action == "stop":
            self.stop_playback()
        elif action == "mute":
            self.player_panel._on_mute_toggle()
        elif action == "volume":
            val = payload.get("value")
            if val is not None:
                v = max(0, min(100, int(val)))
                self.player_panel._vol_slider.set(v)
                self.player_panel._on_volume_change(v)
        elif action == "transpose":
            val = payload.get("value")
            if val is not None:
                self.player.set_transpose(int(val))
                self.player_panel.refresh_key_ui()
                self._save_current_song_audio()
        elif action == "pitch_fine":
            val = payload.get("value")
            if val is not None:
                self.player.set_fine_pitch(float(val))
                self.player_panel.refresh_key_ui()
                self._save_current_song_audio()
        elif action == "vocal_cut":
            val = payload.get("value")
            if val is None:
                self.player.toggle_vocal_cut()
            else:
                self.player.set_vocal_cut(bool(val))
            self.player_panel.refresh_key_ui()
            self._save_current_song_audio()
        elif action == "play_now":
            song = payload.get("song") or {}
            singer = str(payload.get("singer") or "Guest")
            item = self.qm.set_now_playing_direct(song, singer=singer)
            self._start_track(item)
        elif action == "play_queue_item":
            uid = str(payload.get("uid") or "")
            if uid:
                self.handle_play_queue_item(uid)

    def _on_close(self) -> None:
        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
        if self._toast_job is not None:
            try:
                self.after_cancel(self._toast_job)
            except Exception:
                pass
        if self._toast_win is not None and self._toast_win.winfo_exists():
            try:
                self._toast_win.destroy()
            except Exception:
                pass
        self._cancel_retry()
        self.remote.stop()
        self.yt.cancel_resolve()
        self.player_panel.cleanup()
        self.player.release()
        self.destroy()


def main() -> None:
    app = NeonKTVApp()
    app.mainloop()


if __name__ == "__main__":
    main()
