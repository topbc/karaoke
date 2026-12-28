"""Popup dialog for configuring Mobile Remote permissions and playback rules."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from core.paths import get_resource_path
from core.settings import SettingsManager
from ui.theme import COLORS, font

PLAYBACK_ITEMS = [
    (
        "reset_key_on_new_song",
        "คืนคีย์และปิดตัดเสียงร้องเมื่อขึ้นเพลงใหม่",
        "รีเซ็ต Transpose/Pitch เป็น 0 และปิดตัดเสียงร้องอัตโนมัติทุกครั้งที่เปลี่ยนเพลง",
    ),
    (
        "remember_song_key",
        "จำคีย์ประจำเพลง",
        "จดจำค่า Transpose, Pitch และตัดเสียงร้องของแต่ละเพลงไว้ใช้ครั้งถัดไป",
    ),
    (
        "autoplay_related",
        "เปิดเพลงแนะนำต่ออัตโนมัติเมื่อคิวว่าง",
        "ดึงเพลงฮิตแนวเดียวกันจาก YouTube Mix มาเล่นต่อให้เองเมื่อร้องหมดคิว",
    ),
]

REMOTE_ITEMS = [
    (
        "remote_disable_delete",
        "ห้ามลบคิวผ่านมือถือ",
        "ซ่อนปุ่มลบเพลงและบล็อกการลบ/ล้างคิวจากเครื่องมือถือ",
    ),
    (
        "remote_disable_insert",
        "ห้ามแทรกคิว / เลื่อนคิวผ่านมือถือ",
        "ซ่อนปุ่มแทรกคิว (#1) และปุ่มเลื่อนลำดับขึ้น-ลง (▲▼) บนมือถือ",
    ),
    (
        "remote_disable_play_now",
        "ห้ามกด \"เล่นเลย\" ตัดหน้าเพลงผ่านมือถือ",
        "ซ่อนปุ่มเล่นเลยและปุ่มเปิดเพลงจากคิวทันที (กันตัดเพลงที่กำลังร้อง)",
    ),
    (
        "remote_disable_controls",
        "ห้ามควบคุมเครื่องเล่นผ่านมือถือ",
        "ปิดปุ่มเล่น/พัก, ถัดไป, เสียง, Transpose, Pitch และตัดเสียงบนมือถือ",
    ),
    (
        "remote_block_duplicates",
        "ห้ามเพิ่มเพลงซ้ำในคิว",
        "ป้องกันการกดเพิ่มเพลงที่มีอยู่แล้วในคิวซ้ำผ่านมือถือ",
    ),
]

MAX_QUEUE_OPTIONS = [
    ("ไม่จำกัด", 0),
    ("2 เพลง", 2),
    ("3 เพลง", 3),
    ("5 เพลง", 5),
]


class SettingsDialog(ctk.CTkToplevel):
    """Neon-themed settings dialog with instant persistent toggle switches."""

    def __init__(
        self,
        master,
        settings: SettingsManager,
        on_changed: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._settings = settings
        self._on_changed = on_changed
        self._vars: dict[str, ctk.BooleanVar] = {}
        self._max_q_var = ctk.StringVar(value="ไม่จำกัด")

        self.title("ตั้งค่า — TOP.SARAWUT Karaoke")
        self.geometry("560x640")
        self.resizable(False, False)
        self.configure(fg_color=COLORS["bg_panel"])
        self.attributes("-topmost", True)
        self.grab_set()
        try:
            ico_path = get_resource_path("assets/app_icon.ico")
            self.after(150, lambda: self.iconbitmap(ico_path) if self.winfo_exists() else None)
        except Exception:
            pass

        self.after(20, self._center_over_parent)

        ctk.CTkLabel(
            self,
            text="⚙ ตั้งค่าโปรแกรมและสิทธิ์มือถือ",
            font=font(17, "bold"),
            text_color=COLORS["neon_cyan"],
        ).pack(pady=(16, 2))

        ctk.CTkLabel(
            self,
            text="การตั้งค่าจะบันทึกอัตโนมัติและมีผลทันที",
            font=font(12),
            text_color=COLORS["text_secondary"],
        ).pack(pady=(0, 8))

        scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            scrollbar_button_color=COLORS["border"],
            scrollbar_button_hover_color=COLORS["neon_cyan_dim"],
        )
        scroll.pack(fill="both", expand=True, padx=18, pady=(0, 8))

        current = self._settings.get_all()

        self._section_label(scroll, "🎵 การเล่นเพลงและคีย์เสียง", COLORS["neon_cyan"])
        for key, title, desc in PLAYBACK_ITEMS:
            self._build_switch_row(scroll, key, title, desc, bool(current.get(key, False)))

        self._section_label(scroll, "📱 สิทธิ์ผู้ใช้งานผ่านมือถือ (เครื่องคอมหลักยังควบคุมได้เต็มที่)", COLORS["warning"])
        for key, title, desc in REMOTE_ITEMS:
            self._build_switch_row(scroll, key, title, desc, bool(current.get(key, False)))

        # Max queue per singer dropdown row
        limit_row = ctk.CTkFrame(
            scroll,
            fg_color=COLORS["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
        )
        limit_row.pack(fill="x", pady=5, padx=2)
        text_col = ctk.CTkFrame(limit_row, fg_color="transparent")
        text_col.pack(side="left", fill="both", expand=True, padx=(14, 8), pady=10)
        ctk.CTkLabel(
            text_col,
            text="จำกัดจำนวนคิวต่อคน (ผ่านมือถือ)",
            font=font(13, "bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            text_col,
            text="ป้องกันคนเดียวกดเพิ่มเพลงจนเต็มคิว (นับตามชื่อผู้ร้อง)",
            font=font(11),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        cur_limit = int(current.get("remote_max_queue_per_singer", 0) or 0)
        cur_label = next((lbl for lbl, val in MAX_QUEUE_OPTIONS if val == cur_limit), "ไม่จำกัด")
        self._max_q_var.set(cur_label)
        self._max_q_seg = ctk.CTkSegmentedButton(
            limit_row,
            values=[lbl for lbl, _ in MAX_QUEUE_OPTIONS],
            variable=self._max_q_var,
            height=28,
            corner_radius=7,
            selected_color=COLORS["neon_pink"],
            selected_hover_color=COLORS["neon_pink_dim"],
            unselected_color=COLORS["bg_input"],
            unselected_hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(11, "bold"),
            command=self._on_limit_change,
        )
        self._max_q_seg.pack(side="right", padx=(4, 12))

        self._saved_lbl = ctk.CTkLabel(
            self,
            text="พร้อมใช้งาน",
            font=font(11),
            text_color=COLORS["text_muted"],
        )
        self._saved_lbl.pack(pady=(0, 6))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=22, pady=(0, 14))

        ctk.CTkButton(
            btn_row,
            text="↺ คืนค่าเริ่มต้น",
            width=136,
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["text_secondary"],
            font=font(12, "bold"),
            command=self._reset_defaults,
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="เสร็จสิ้น",
            width=120,
            height=34,
            corner_radius=8,
            fg_color=COLORS["neon_cyan"],
            hover_color=COLORS["neon_cyan_dim"],
            text_color=COLORS["bg_root"],
            font=font(13, "bold"),
            command=self.destroy,
        ).pack(side="right")

    def _section_label(self, parent, text: str, color: str) -> None:
        ctk.CTkLabel(
            parent,
            text=text,
            font=font(12, "bold"),
            text_color=color,
            anchor="w",
        ).pack(fill="x", padx=4, pady=(10, 2))

    def _build_switch_row(self, parent, key: str, title: str, desc: str, initial: bool) -> None:
        row = ctk.CTkFrame(
            parent,
            fg_color=COLORS["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
        )
        row.pack(fill="x", pady=4, padx=2)

        text_col = ctk.CTkFrame(row, fg_color="transparent")
        text_col.pack(side="left", fill="both", expand=True, padx=(14, 8), pady=9)

        ctk.CTkLabel(
            text_col,
            text=title,
            font=font(13, "bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            text_col,
            text=desc,
            font=font(11),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        var = ctk.BooleanVar(value=initial)
        self._vars[key] = var
        ctk.CTkSwitch(
            row,
            text="",
            width=46,
            variable=var,
            onvalue=True,
            offvalue=False,
            progress_color=COLORS["neon_pink"],
            button_color="#FFFFFF",
            fg_color=COLORS["bg_input"],
            command=lambda k=key, v=var: self._on_toggle(k, v),
        ).pack(side="right", padx=(4, 14))

    def _on_toggle(self, key: str, var: ctk.BooleanVar) -> None:
        self._settings.set(key, var.get())
        self._saved_lbl.configure(text="✓ บันทึกการตั้งค่าแล้ว", text_color=COLORS["success"])
        if self._on_changed is not None:
            self._on_changed()

    def _on_limit_change(self, label: str) -> None:
        val = next((v for lbl, v in MAX_QUEUE_OPTIONS if lbl == label), 0)
        self._settings.set("remote_max_queue_per_singer", val)
        self._saved_lbl.configure(text="✓ บันทึกการตั้งค่าแล้ว", text_color=COLORS["success"])
        if self._on_changed is not None:
            self._on_changed()

    def _reset_defaults(self) -> None:
        defaults = self._settings.reset_defaults()
        for key, var in self._vars.items():
            var.set(bool(defaults.get(key, False)))
        cur_limit = int(defaults.get("remote_max_queue_per_singer", 0) or 0)
        cur_label = next((lbl for lbl, val in MAX_QUEUE_OPTIONS if val == cur_limit), "ไม่จำกัด")
        self._max_q_var.set(cur_label)
        self._saved_lbl.configure(text="✓ คืนค่าเริ่มต้นเรียบร้อยแล้ว", text_color=COLORS["success"])
        if self._on_changed is not None:
            self._on_changed()

    def _center_over_parent(self) -> None:
        try:
            self.update_idletasks()
            parent = self.master
            px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(20, px)}+{max(20, py)}")
        except Exception:
            pass
