"""Right-side singer input and interactive karaoke queue / history panel."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from core.paths import get_resource_path
from core.queue_manager import QueueManager
from ui.theme import COLORS, font


class _ConfirmDialog(ctk.CTkToplevel):
    """Dark neon modal confirmation dialog for destructive actions."""

    def __init__(
        self,
        master,
        title: str,
        message: str,
        confirm_text: str,
        on_confirm: Callable[[], None],
    ) -> None:
        super().__init__(master)
        self._on_confirm = on_confirm
        self.title(title)
        self.geometry("380x200")
        self.resizable(False, False)
        self.configure(fg_color=COLORS["bg_panel"])
        self.attributes("-topmost", True)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        try:
            ico_path = get_resource_path("assets/app_icon.ico")
            self.after(120, lambda: self.iconbitmap(ico_path) if self.winfo_exists() else None)
        except Exception:
            pass

        ctk.CTkLabel(
            self,
            text=f"⚠ {title}",
            font=font(16, "bold"),
            text_color=COLORS["warning"],
        ).pack(pady=(22, 8))

        ctk.CTkLabel(
            self,
            text=message,
            font=font(13),
            text_color=COLORS["text_primary"],
            wraplength=330,
            justify="center",
        ).pack(pady=(0, 22), padx=20)

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=24, pady=(0, 20))

        ctk.CTkButton(
            btn_row,
            text="ยกเลิก",
            height=38,
            corner_radius=8,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(13, "bold"),
            command=self.destroy,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text=confirm_text,
            height=38,
            corner_radius=8,
            fg_color=COLORS["danger"],
            hover_color=COLORS["danger_dim"],
            text_color="#FFFFFF",
            font=font(13, "bold"),
            command=self._confirm,
        ).pack(side="right", fill="x", expand=True, padx=(8, 0))

        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(20, self._center_over_parent)

    def _confirm(self) -> None:
        self.grab_release()
        self.destroy()
        self._on_confirm()

    def _center_over_parent(self) -> None:
        try:
            self.update_idletasks()
            top = self.master.winfo_toplevel()
            px = top.winfo_rootx() + (top.winfo_width() - self.winfo_width()) // 2
            py = top.winfo_rooty() + (top.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(20, px)}+{max(20, py)}")
        except Exception:
            pass


class QueuePanel(ctk.CTkFrame):
    """Interactive queue management and playback history panel."""

    def __init__(
        self,
        master,
        queue_manager: QueueManager,
        on_play_queue_item: Callable[[str], None],
    ) -> None:
        super().__init__(
            master,
            fg_color=COLORS["bg_panel"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        self._qm = queue_manager
        self._on_play_queue_item = on_play_queue_item
        self._active_tab = "queue"

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        # Panel title
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(12, 6))

        ctk.CTkLabel(
            header,
            text="🎤 คิวร้องคาราโอเกะ",
            font=font(16, "bold"),
            text_color=COLORS["neon_cyan"],
            anchor="w",
        ).pack(side="left")

        self._clear_btn = ctk.CTkButton(
            header,
            text="ล้างคิว",
            width=66,
            height=26,
            corner_radius=7,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["danger_dim"],
            text_color=COLORS["text_secondary"],
            font=font(11),
            command=self._on_clear_click,
        )
        self._clear_btn.pack(side="right")

        # Singer input box
        singer_box = ctk.CTkFrame(
            self,
            fg_color=COLORS["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
        )
        singer_box.pack(fill="x", padx=14, pady=(2, 8))

        ctk.CTkLabel(
            singer_box,
            text="ชื่อผู้ร้อง (ก่อนกดเพิ่มคิว)",
            font=font(11, "bold"),
            text_color=COLORS["neon_pink"],
            anchor="w",
        ).pack(fill="x", padx=10, pady=(7, 2))

        self._singer_entry = ctk.CTkEntry(
            singer_box,
            placeholder_text="เช่น โต้ง, มิ้นท์, โต๊ะ 3 (เว้นว่างได้)",
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_input"],
            border_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            font=font(12),
        )
        self._singer_entry.pack(fill="x", padx=10, pady=(0, 8))
        if self._qm.last_singer:
            self._singer_entry.insert(0, self._qm.last_singer)

        # Now Playing summary card
        self._now_card = ctk.CTkFrame(
            self,
            fg_color="#1A1233",
            corner_radius=10,
            border_width=1,
            border_color=COLORS["neon_pink"],
        )
        self._now_card.pack(fill="x", padx=14, pady=(0, 8))

        self._now_tag = ctk.CTkLabel(
            self._now_card,
            text="NOW PLAYING",
            font=font(11, "bold"),
            text_color=COLORS["neon_pink"],
            anchor="w",
        )
        self._now_tag.pack(fill="x", padx=10, pady=(6, 0))

        self._now_title = ctk.CTkLabel(
            self._now_card,
            text="ยังไม่มีเพลงกำลังเล่น",
            font=font(12, "bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
            wraplength=310,
            justify="left",
        )
        self._now_title.pack(fill="x", padx=10, pady=(1, 2))

        self._now_singer = ctk.CTkLabel(
            self._now_card,
            text="",
            font=font(11),
            text_color=COLORS["neon_cyan"],
            anchor="w",
        )
        self._now_singer.pack(fill="x", padx=10, pady=(0, 6))

        # Tabs: Queue vs History
        self._tabs = ctk.CTkSegmentedButton(
            self,
            values=["คิวเพลง (0)", "ประวัติ (0)"],
            selected_color=COLORS["neon_cyan"],
            selected_hover_color=COLORS["neon_cyan_dim"],
            unselected_color=COLORS["bg_card"],
            unselected_hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(13, "bold"),
            command=self._on_tab_change,
        )
        self._tabs.pack(fill="x", padx=14, pady=(0, 8))
        self._tabs.set("คิวเพลง (0)")

        # Scrollable list
        self._scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=8,
            scrollbar_button_color=COLORS["border"],
            scrollbar_button_hover_color=COLORS["neon_pink_dim"],
        )
        self._scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def get_singer_name(self) -> str:
        return self._singer_entry.get().strip() or "Guest"

    def _on_tab_change(self, value: str) -> None:
        if value.startswith("ประวัติ"):
            self._active_tab = "history"
            self._clear_btn.configure(text="ล้างประวัติ")
        else:
            self._active_tab = "queue"
            self._clear_btn.configure(text="ล้างคิว")
        self.refresh()

    def _on_clear_click(self) -> None:
        snap = self._qm.get_snapshot()
        if self._active_tab == "history":
            count = len(snap["history"])
            if count == 0:
                return
            _ConfirmDialog(
                self,
                title="ยืนยันล้างประวัติ",
                message=f"ต้องการล้างประวัติการร้องทั้งหมด {count} เพลงใช่ไหม?\n(ไม่สามารถกู้คืนได้)",
                confirm_text="ล้างประวัติ",
                on_confirm=self._qm.clear_history,
            )
        else:
            count = len(snap["queue"])
            if count == 0:
                return
            _ConfirmDialog(
                self,
                title="ยืนยันล้างคิวเพลง",
                message=f"ต้องการล้างคิวเพลงทั้งหมด {count} เพลงใช่ไหม?\n(ไม่สามารถกู้คืนได้)",
                confirm_text="ล้างคิว",
                on_confirm=self._qm.clear_queue,
            )

    def refresh(self) -> None:
        snap = self._qm.get_snapshot()
        queue = snap["queue"]
        history = snap["history"]
        now = snap["now_playing"]

        q_label = f"คิวเพลง ({len(queue)})"
        h_label = f"ประวัติ ({len(history)})"
        self._tabs.configure(values=[q_label, h_label])
        self._tabs.set(h_label if self._active_tab == "history" else q_label)

        if now:
            title = now.get("title") or "Untitled"
            self._now_title.configure(text=title if len(title) <= 68 else f"{title[:65]}...")
            self._now_singer.configure(
                text=f"🎤 {now.get('singer') or 'Guest'}  •  ⏱ {now.get('duration_str') or '--:--'}"
            )
        else:
            self._now_title.configure(text="ยังไม่มีเพลงกำลังเล่น")
            self._now_singer.configure(text="กดเพิ่มคิวหรือกดเล่นจากผลค้นหา")

        for child in self._scroll.winfo_children():
            child.destroy()

        if self._active_tab == "queue":
            if not queue:
                self._empty_label("คิวเพลงว่างอยู่\nเพิ่มเพลงจากด้านซ้ายได้เลย")
                return
            for idx, item in enumerate(queue):
                self._create_queue_card(idx, item, len(queue))
        else:
            if not history:
                self._empty_label("ยังไม่มีประวัติการร้องเพลง")
                return
            for item in history:
                self._create_history_card(item)

    def _empty_label(self, text: str) -> None:
        ctk.CTkLabel(
            self._scroll,
            text=text,
            font=font(12),
            text_color=COLORS["text_muted"],
            justify="center",
            pady=32,
        ).pack(fill="x", expand=True)

    def _create_queue_card(self, idx: int, item: dict, total: int) -> None:
        uid = item["uid"]
        card = ctk.CTkFrame(
            self._scroll,
            fg_color=COLORS["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=COLORS["neon_cyan_dim"] if idx == 0 else COLORS["border"],
        )
        card.pack(fill="x", padx=2, pady=4)

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=8, pady=(8, 4))

        num_badge = ctk.CTkLabel(
            top,
            text=f"#{idx + 1}",
            width=30,
            height=22,
            corner_radius=6,
            fg_color=COLORS["neon_pink"] if idx == 0 else COLORS["bg_input"],
            text_color="#FFFFFF" if idx == 0 else COLORS["neon_cyan"],
            font=font(11, "bold"),
        )
        num_badge.pack(side="left", padx=(0, 6))

        title = item.get("title") or "Untitled"
        short_title = title if len(title) <= 38 else f"{title[:35]}..."
        ctk.CTkLabel(
            top,
            text=short_title,
            font=font(13, "bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        bottom = ctk.CTkFrame(card, fg_color="transparent")
        bottom.pack(fill="x", padx=8, pady=(0, 8))

        info = f"🎤 {item.get('singer') or 'Guest'}  •  {item.get('duration_str') or '--:--'}"
        ctk.CTkLabel(
            bottom,
            text=info,
            font=font(11),
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        # Controls — bold, high-contrast buttons
        ctk.CTkButton(
            bottom,
            text="▶",
            width=36,
            height=30,
            corner_radius=7,
            fg_color=COLORS["neon_pink"],
            hover_color=COLORS["neon_pink_dim"],
            text_color="#FFFFFF",
            font=font(13, "bold"),
            command=lambda u=uid: self._on_play_queue_item(u),
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            bottom,
            text="▲",
            width=36,
            height=30,
            corner_radius=7,
            fg_color="#23315C" if idx > 0 else "#101628",
            hover_color="#30447D",
            border_width=1,
            border_color=COLORS["neon_cyan"] if idx > 0 else COLORS["border"],
            text_color=COLORS["neon_cyan"] if idx > 0 else "#475569",
            font=font(13, "bold"),
            state="normal" if idx > 0 else "disabled",
            command=lambda u=uid: self._qm.move_up(u),
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            bottom,
            text="▼",
            width=36,
            height=30,
            corner_radius=7,
            fg_color="#23315C" if idx < total - 1 else "#101628",
            hover_color="#30447D",
            border_width=1,
            border_color=COLORS["neon_cyan"] if idx < total - 1 else COLORS["border"],
            text_color=COLORS["neon_cyan"] if idx < total - 1 else "#475569",
            font=font(13, "bold"),
            state="normal" if idx < total - 1 else "disabled",
            command=lambda u=uid: self._qm.move_down(u),
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            bottom,
            text="✕",
            width=34,
            height=30,
            corner_radius=7,
            fg_color="#331626",
            hover_color=COLORS["danger_dim"],
            border_width=1,
            border_color=COLORS["danger"],
            text_color="#FF6B6B",
            font=font(13, "bold"),
            command=lambda u=uid: self._qm.remove_song(u),
        ).pack(side="left", padx=(3, 0))

    def _create_history_card(self, item: dict) -> None:
        uid = item["uid"]
        card = ctk.CTkFrame(
            self._scroll,
            fg_color=COLORS["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
        )
        card.pack(fill="x", padx=2, pady=3)

        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=7)

        meta = ctk.CTkFrame(row, fg_color="transparent")
        meta.pack(side="left", fill="x", expand=True)

        title = item.get("title") or "Untitled"
        short_title = title if len(title) <= 40 else f"{title[:37]}..."
        ctk.CTkLabel(
            meta,
            text=short_title,
            font=font(11, "bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x", anchor="w")

        played = item.get("played_at") or ""
        sub = f"🎤 {item.get('singer') or 'Guest'}" + (f"  •  {played}" if played else "")
        ctk.CTkLabel(
            meta,
            text=sub,
            font=font(11),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", anchor="w")

        ctk.CTkButton(
            row,
            text="+ เพิ่มซ้ำ",
            width=70,
            height=28,
            corner_radius=6,
            fg_color=COLORS["bg_input"],
            border_width=1,
            border_color=COLORS["neon_cyan_dim"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["neon_cyan"],
            font=font(11, "bold"),
            command=lambda u=uid: self._qm.requeue_from_history(u, self.get_singer_name()),
        ).pack(side="right", padx=(6, 0))
