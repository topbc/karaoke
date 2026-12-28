"""Left-bottom YouTube search bar and async thumbnail result cards."""

from __future__ import annotations

import io
import threading
from typing import Callable

import customtkinter as ctk
import requests
from PIL import Image

from core.song_library import SongLibrary
from core.youtube_engine import YouTubeEngine, is_youtube_url
from ui.theme import COLORS, font

THUMB_SIZE = (112, 63)
AUTO_SEARCH_DELAY_MS = 650

_IGNORE_KEYS = {
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
    "Caps_Lock", "Tab", "Escape", "Left", "Right", "Up", "Down",
    "Home", "End", "Prior", "Next", "Insert", "Return", "Win_L", "Win_R",
}

QUICK_CHIPS = [
    ("เพลงฮิตไทย", "เพลงไทยฮิต"),
    ("ลูกทุ่ง", "เพลงลูกทุ่งฮิต"),
    ("ร็อกไทย", "เพลงร็อกไทย"),
    ("Karaoke Hits", "karaoke hits"),
]

SEARCH_MODES = ["ทั้งหมด", "คาราโอเกะ", "เนื้อเพลง", "Cover/สด"]


class SearchPanel(ctk.CTkFrame):
    """YouTube search UI with cached async thumbnail loading."""

    def __init__(
        self,
        master,
        engine: YouTubeEngine,
        on_add_queue: Callable[[dict], None],
        on_play_next: Callable[[dict], None],
        on_play_now: Callable[[dict], None],
        song_library: SongLibrary | None = None,
    ) -> None:
        super().__init__(
            master,
            fg_color=COLORS["bg_panel"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        self._engine = engine
        self._on_add_queue = on_add_queue
        self._on_play_next = on_play_next
        self._on_play_now = on_play_now
        self._library = song_library

        self._thumb_cache: dict[str, ctk.CTkImage] = {}
        self._render_gen = 0
        self._auto_search_job: str | None = None
        self._last_search_key: tuple[str, str] = ("", "")
        self._search_mode_var = ctk.StringVar(value="ทั้งหมด")

        self._build_ui()

    def _build_ui(self) -> None:
        # Search bar row
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 6))

        self._search_entry = ctk.CTkEntry(
            top,
            placeholder_text="ค้นหาชื่อเพลง ศิลปิน หรือวางลิงก์ YouTube...",
            height=38,
            corner_radius=10,
            fg_color=COLORS["bg_input"],
            border_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            placeholder_text_color=COLORS["text_muted"],
            font=font(13),
        )
        self._search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._search_entry.bind("<Return>", lambda _e: self.run_search(force=True))
        self._search_entry.bind("<KeyRelease>", self._on_key_release)

        self._search_btn = ctk.CTkButton(
            top,
            text="🔍 ค้นหา",
            width=96,
            height=38,
            corner_radius=10,
            fg_color=COLORS["neon_cyan"],
            hover_color=COLORS["neon_cyan_dim"],
            text_color=COLORS["bg_root"],
            font=font(13, "bold"),
            command=lambda: self.run_search(force=True),
        )
        self._search_btn.pack(side="right")

        # Options row: YouTube-style search mode filter (All by default for maximum diversity)
        mode_row = ctk.CTkFrame(self, fg_color="transparent")
        mode_row.pack(fill="x", padx=14, pady=(0, 4))

        self._mode_seg = ctk.CTkSegmentedButton(
            mode_row,
            values=SEARCH_MODES,
            variable=self._search_mode_var,
            height=30,
            corner_radius=8,
            fg_color=COLORS["bg_card"],
            selected_color=COLORS["neon_pink"],
            selected_hover_color=COLORS["neon_pink_dim"],
            unselected_color=COLORS["bg_card"],
            unselected_hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(12, "bold"),
            command=self._on_mode_change,
        )
        self._mode_seg.pack(fill="x")

        status_row = ctk.CTkFrame(self, fg_color="transparent")
        status_row.pack(fill="x", padx=14, pady=(0, 4))

        self._status_lbl = ctk.CTkLabel(
            status_row,
            text="โหมดทั้งหมด: ค้นหาหลากหลายเหมือน YouTube",
            font=font(11),
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        self._status_lbl.pack(side="left", fill="x", expand=True)

        # Quick suggestion chips
        chips_row = ctk.CTkFrame(self, fg_color="transparent")
        chips_row.pack(fill="x", padx=14, pady=(0, 6))

        for label, query in QUICK_CHIPS:
            btn = ctk.CTkButton(
                chips_row,
                text=label,
                height=28,
                width=20,
                corner_radius=12,
                fg_color=COLORS["bg_card"],
                hover_color=COLORS["bg_card_hover"],
                text_color=COLORS["neon_cyan"],
                border_width=1,
                border_color=COLORS["border"],
                font=font(12),
                command=lambda q=query: self.search_for(q),
            )
            btn.pack(side="left", padx=(0, 6))

        if self._library is not None:
            ctk.CTkButton(
                chips_row,
                text="⭐ เพลงโปรด",
                height=28,
                width=20,
                corner_radius=12,
                fg_color=COLORS["bg_card"],
                hover_color=COLORS["bg_card_hover"],
                text_color=COLORS["warning"],
                border_width=1,
                border_color=COLORS["warning"],
                font=font(12, "bold"),
                command=self.show_favorites,
            ).pack(side="right")

        # Scrollable results list
        self._scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=8,
            scrollbar_button_color=COLORS["border"],
            scrollbar_button_hover_color=COLORS["neon_cyan_dim"],
        )
        self._scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._show_empty_state("พิมพ์ชื่อเพลงแล้วกด ค้นหา หรือเลือกหมวดด้านบน")

    def focus_search(self) -> None:
        self._search_entry.focus_set()

    def _build_queries(self, raw_query: str) -> tuple[str, list[str]]:
        """Build primary + optional extra queries based on the selected search mode."""
        clean = (raw_query or "").strip()
        if not clean:
            return "", []
        if is_youtube_url(clean):
            return clean, []

        mode = self._search_mode_var.get()
        lowered = clean.lower()

        if mode == "คาราโอเกะ":
            if "คาราโอเกะ" in clean or "karaoke" in lowered:
                return clean, []
            return f"{clean} คาราโอเกะ", [f"{clean} karaoke"]
        if mode == "เนื้อเพลง":
            if "เนื้อเพลง" in clean or "lyric" in lowered:
                return clean, []
            return f"{clean} เนื้อเพลง", [f"{clean} lyrics"]
        if mode == "Cover/สด":
            return f"{clean} cover", [f"{clean} live"]
        # Default "ทั้งหมด": search directly like YouTube for maximum diversity
        return clean, []

    def _cancel_auto_search(self) -> None:
        if self._auto_search_job is not None:
            try:
                self.after_cancel(self._auto_search_job)
            except Exception:
                pass
            self._auto_search_job = None

    def _on_key_release(self, event) -> None:
        if event.keysym in _IGNORE_KEYS:
            return
        self._cancel_auto_search()
        raw = self._search_entry.get().strip()
        if not raw:
            self._last_search_key = ("", "")
            self._status_lbl.configure(
                text="โหมดทั้งหมด: ค้นหาหลากหลายเหมือน YouTube",
                text_color=COLORS["text_secondary"],
            )
            return
        if len(raw) < 2 and not is_youtube_url(raw):
            return
        self._status_lbl.configure(text="รอค้นหาอัตโนมัติ...", text_color=COLORS["text_muted"])
        self._auto_search_job = self.after(AUTO_SEARCH_DELAY_MS, lambda: self.run_search(force=False))

    def _on_mode_change(self, _value: str) -> None:
        if self._search_entry.get().strip():
            self.run_search(force=True)

    def show_favorites(self) -> None:
        self._cancel_auto_search()
        self._render_gen += 1
        self._clear_results()
        if self._library is None:
            return
        favs = self._library.get_favorites()
        if not favs:
            self._status_lbl.configure(text="ยังไม่มีเพลงโปรด", text_color=COLORS["warning"])
            self._show_empty_state("ยังไม่มีเพลงโปรด กดปุ่ม ☆ ที่เพลงเพื่อบันทึกไว้ร้องคราวหน้า")
            return
        self._status_lbl.configure(text=f"⭐ เพลงโปรด ({len(favs)} เพลง)", text_color=COLORS["warning"])
        current_gen = self._render_gen
        for song in favs:
            self._create_result_card(song, current_gen)

    def search_for(self, query: str) -> None:
        self._cancel_auto_search()
        self._search_entry.delete(0, "end")
        self._search_entry.insert(0, query)
        self.run_search(force=True)

    def run_search(self, force: bool = False) -> None:
        self._cancel_auto_search()
        raw_query = self._search_entry.get().strip()
        if not raw_query:
            return
        mode = self._search_mode_var.get()
        primary_query, extra_queries = self._build_queries(raw_query)
        search_key = (mode, primary_query)
        if not force and search_key == self._last_search_key:
            return
        self._last_search_key = search_key

        self._render_gen += 1
        label = raw_query if mode == "ทั้งหมด" else f"{raw_query} ({mode})"
        self._status_lbl.configure(
            text=f'กำลังค้นหา "{label}"...',
            text_color=COLORS["neon_cyan"],
        )
        self._search_btn.configure(state="disabled", text="กำลังหา...")
        self._clear_results()
        self._show_empty_state(f'กำลังค้นหา "{label}" บน YouTube...')

        def on_done(results: list[dict]) -> None:
            self.after(0, lambda: self._display_results(results, label))

        def on_error(err: str) -> None:
            self.after(0, lambda: self._display_error(err))

        smart_suffix = ""
        if mode == "คาราโอเกะ":
            smart_suffix = "คาราโอเกะ"
        elif mode == "เนื้อเพลง":
            smart_suffix = "เนื้อเพลง"
        elif mode == "Cover/สด":
            smart_suffix = "cover"

        self._engine.search(
            primary_query,
            max_results=14,
            extra_queries=extra_queries,
            smart_search=True,
            smart_suffix=smart_suffix,
            on_done=on_done,
            on_error=on_error,
        )

    def _clear_results(self) -> None:
        for child in self._scroll.winfo_children():
            child.destroy()

    def _show_empty_state(self, message: str) -> None:
        lbl = ctk.CTkLabel(
            self._scroll,
            text=message,
            font=font(12),
            text_color=COLORS["text_muted"],
            pady=28,
        )
        lbl.pack(fill="x", expand=True)

    def _display_error(self, err: str) -> None:
        self._search_btn.configure(state="normal", text="🔍 ค้นหา")
        self._status_lbl.configure(text="ค้นหาไม่สำเร็จ", text_color=COLORS["danger"])
        self._clear_results()
        self._show_empty_state(f"เกิดข้อผิดพลาดในการค้นหา:\n{err[:180]}")

    def _display_results(self, results: list[dict], query: str) -> None:
        self._search_btn.configure(state="normal", text="🔍 ค้นหา")
        self._clear_results()
        if not results:
            self._status_lbl.configure(text="ไม่พบผลลัพธ์", text_color=COLORS["warning"])
            self._show_empty_state(f'ไม่พบเพลงที่ตรงกับ "{query}"')
            return

        has_rec = any(s.get("group") in ("artist", "related") for s in results)
        if has_rec:
            self._status_lbl.configure(
                text=f"พบ {len(results)} เพลง (รวมเพลงศิลปิน & แนวเดียวกัน)",
                text_color=COLORS["success"],
            )
        else:
            self._status_lbl.configure(text=f"พบ {len(results)} เพลง", text_color=COLORS["success"])
        current_gen = self._render_gen

        last_group = "direct"
        for song in results:
            grp = song.get("group") or "direct"
            if grp != last_group and grp in ("artist", "related"):
                icon = "✨" if grp == "artist" else "🔥"
                color = COLORS["neon_cyan"] if grp == "artist" else COLORS["warning"]
                label = song.get("group_label") or ("เพลงอื่นของศิลปินนี้" if grp == "artist" else "เพลงฮิต / แนวเดียวกัน")
                self._create_section_header(f"{icon} {label}", color)
            last_group = grp
            self._create_result_card(song, current_gen)

    def _create_section_header(self, text: str, color: str) -> None:
        hdr = ctk.CTkFrame(
            self._scroll,
            fg_color=COLORS["bg_input"],
            corner_radius=8,
            border_width=1,
            border_color=COLORS["border"],
        )
        hdr.pack(fill="x", padx=2, pady=(10, 4))
        ctk.CTkLabel(
            hdr,
            text=text,
            font=font(12, "bold"),
            text_color=color,
            anchor="w",
        ).pack(fill="x", padx=10, pady=5)

    def _create_result_card(self, song: dict, gen: int) -> None:
        card = ctk.CTkFrame(
            self._scroll,
            fg_color=COLORS["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
        )
        card.pack(fill="x", padx=2, pady=4)
        card.grid_columnconfigure(0, weight=0)
        card.grid_columnconfigure(1, weight=1)

        # Thumbnail placeholder (left column spanning both rows)
        thumb_lbl = ctk.CTkLabel(
            card,
            text="🎵",
            width=THUMB_SIZE[0],
            height=THUMB_SIZE[1],
            fg_color="#0B0F1F",
            corner_radius=8,
            text_color=COLORS["text_muted"],
            font=font(18),
        )
        thumb_lbl.grid(row=0, column=0, rowspan=2, padx=8, pady=8, sticky="n")

        thumb_url = song.get("thumbnail") or ""
        if thumb_url:
            cached = self._thumb_cache.get(thumb_url)
            if cached is not None:
                thumb_lbl.configure(image=cached, text="")
            else:
                self._load_thumbnail_async(thumb_url, thumb_lbl, gen)

        # Metadata (top-right) — truncated tightly so it never stretches the sidebar
        meta = ctk.CTkFrame(card, fg_color="transparent")
        meta.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=(8, 4))

        title = song.get("title") or "Untitled"
        short_title = title if len(title) <= 44 else f"{title[:41]}..."
        ctk.CTkLabel(
            meta,
            text=short_title,
            font=font(13, "bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
            justify="left",
        ).pack(fill="x", anchor="w")

        channel = song.get("channel") or "YouTube"
        short_ch = channel if len(channel) <= 28 else f"{channel[:25]}..."
        sub_text = f"{short_ch}  •  ⏱ {song.get('duration_str') or '--:--'}"
        ctk.CTkLabel(
            meta,
            text=sub_text,
            font=font(12),
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill="x", anchor="w", pady=(2, 0))

        # Action buttons (bottom-right) — ALWAYS fully visible regardless of title length
        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.grid(row=1, column=1, sticky="w", padx=(0, 8), pady=(0, 8))

        ctk.CTkButton(
            btns,
            text="+ คิว",
            width=72,
            height=30,
            corner_radius=7,
            fg_color=COLORS["neon_cyan"],
            hover_color=COLORS["neon_cyan_dim"],
            text_color=COLORS["bg_root"],
            font=font(12, "bold"),
            command=lambda s=song: self._on_add_queue(s),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            btns,
            text="แทรกคิว",
            width=76,
            height=30,
            corner_radius=7,
            fg_color=COLORS["neon_purple"],
            hover_color=COLORS["neon_purple_dim"],
            text_color="#FFFFFF",
            font=font(12, "bold"),
            command=lambda s=song: self._on_play_next(s),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            btns,
            text="▶ เล่นเลย",
            width=84,
            height=30,
            corner_radius=7,
            fg_color=COLORS["neon_pink"],
            hover_color=COLORS["neon_pink_dim"],
            text_color="#FFFFFF",
            font=font(12, "bold"),
            command=lambda s=song: self._on_play_now(s),
        ).pack(side="left")

        if self._library is not None and song.get("id"):
            is_fav = self._library.is_favorite(str(song.get("id")))
            fav_btn = ctk.CTkButton(
                btns,
                text="★" if is_fav else "☆",
                width=32,
                height=30,
                corner_radius=7,
                fg_color=COLORS["bg_input"],
                hover_color=COLORS["bg_card_hover"],
                border_width=1,
                border_color=COLORS["warning"] if is_fav else COLORS["border"],
                text_color=COLORS["warning"] if is_fav else COLORS["text_muted"],
                font=font(14, "bold"),
            )

            def _toggle_fav(s=song, b=fav_btn) -> None:
                now_fav = self._library.toggle_favorite(s)
                b.configure(
                    text="★" if now_fav else "☆",
                    border_color=COLORS["warning"] if now_fav else COLORS["border"],
                    text_color=COLORS["warning"] if now_fav else COLORS["text_muted"],
                )

            fav_btn.configure(command=_toggle_fav)
            fav_btn.pack(side="left", padx=(6, 0))

    def _load_thumbnail_async(self, url: str, target_label: ctk.CTkLabel, gen: int) -> None:
        def worker() -> None:
            try:
                resp = requests.get(url, timeout=6)
                if resp.status_code != 200:
                    return
                img = Image.open(io.BytesIO(resp.content)).convert("RGB")
                img = img.resize(THUMB_SIZE, Image.Resampling.LANCZOS)

                def apply() -> None:
                    if gen != self._render_gen:
                        return
                    if not target_label.winfo_exists():
                        return
                    ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=THUMB_SIZE)
                    self._thumb_cache[url] = ctk_img
                    target_label.configure(image=ctk_img, text="")

                self.after(0, apply)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True, name="yt-thumb").start()
