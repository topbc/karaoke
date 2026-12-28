"""Popup dialog displaying scannable QR Code for Mobile Remote over Wi-Fi."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk
import qrcode

from core.paths import get_resource_path
from ui.theme import COLORS, font


class RemoteQRDialog(ctk.CTkToplevel):
    """Modal-like neon dialog showing QR code & LAN URL for phone control."""

    def __init__(
        self,
        master,
        url: str,
        token: str = "",
        on_stop: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._url = url
        self._on_stop = on_stop
        self.title("ควบคุมผ่านมือถือ — TOP.SARAWUT Karaoke")
        self.geometry("420x585")
        self.resizable(False, False)
        self.configure(fg_color=COLORS["bg_panel"])
        self.attributes("-topmost", True)
        self.grab_set()
        try:
            ico_path = get_resource_path("assets/app_icon.ico")
            self.after(150, lambda: self.iconbitmap(ico_path) if self.winfo_exists() else None)
        except Exception:
            pass

        # Center slightly over parent
        self.after(20, self._center_over_parent)

        ctk.CTkLabel(
            self,
            text="📱 สแกนเพื่อคุมคาราโอเกะจากมือถือ",
            font=font(16, "bold"),
            text_color=COLORS["neon_cyan"],
        ).pack(pady=(18, 4))

        ctk.CTkLabel(
            self,
            text="  ● สถานะ: เปิดใช้งานอยู่  ",
            font=font(12, "bold"),
            text_color="#FFFFFF",
            fg_color=COLORS["success"],
            corner_radius=999,
            height=26,
        ).pack(pady=(0, 6))

        ctk.CTkLabel(
            self,
            text="ค้นหาเพลง • เพิ่ม/จัดคิว • เล่น/พัก/ข้ามเพลง",
            font=font(12),
            text_color=COLORS["text_secondary"],
        ).pack(pady=(0, 14))

        # Generate crisp QR code on white rounded card for instant phone scanning
        qr_box = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=14)
        qr_box.pack(pady=4)

        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(url)
        qr.make(fit=True)
        pil_img = qr.make_image(fill_color="#070913", back_color="#FFFFFF").convert("RGB")
        pil_img = pil_img.resize((220, 220))
        self._qr_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(220, 220))

        ctk.CTkLabel(qr_box, image=self._qr_img, text="").pack(padx=12, pady=12)

        # URL display + copy button
        url_row = ctk.CTkFrame(
            self,
            fg_color=COLORS["bg_input"],
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
        )
        url_row.pack(fill="x", padx=28, pady=(16, 8))

        self._url_entry = ctk.CTkEntry(
            url_row,
            fg_color="transparent",
            border_width=0,
            text_color=COLORS["neon_cyan"],
            font=font(13, "bold"),
            justify="center",
        )
        self._url_entry.insert(0, url)
        self._url_entry.configure(state="readonly")
        self._url_entry.pack(side="left", fill="x", expand=True, padx=(8, 4), pady=4)

        self._copy_btn = ctk.CTkButton(
            url_row,
            text="คัดลอก",
            width=74,
            height=30,
            corner_radius=7,
            fg_color=COLORS["neon_pink"],
            hover_color=COLORS["neon_pink_dim"],
            text_color="#FFFFFF",
            font=font(12, "bold"),
            command=self._copy_url,
        )
        self._copy_btn.pack(side="right", padx=6, pady=6)

        if token:
            ctk.CTkLabel(
                self,
                text=f"🔑 รหัสเชื่อมต่อ (Token): {token}",
                font=font(13, "bold"),
                text_color=COLORS["success"],
            ).pack(pady=(2, 4))

        ctk.CTkLabel(
            self,
            text="• มือถือและคอมต้องต่อ Wi-Fi วงเดียวกัน\n• หาก Windows Firewall ถาม ให้กด Allow (Private network)\n• รหัสนี้จะสุ่มใหม่ทุกครั้งที่เปิดใช้งาน",
            font=font(12),
            text_color=COLORS["text_muted"],
            justify="center",
        ).pack(pady=(4, 12))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=28, pady=(0, 14))

        if self._on_stop is not None:
            ctk.CTkButton(
                btn_row,
                text="⏹ ปิดการควบคุมผ่านมือถือ",
                width=180,
                height=34,
                corner_radius=8,
                fg_color="#331626",
                hover_color=COLORS["danger_dim"],
                border_width=1,
                border_color=COLORS["danger"],
                text_color="#FF6B6B",
                font=font(13, "bold"),
                command=self._stop_remote,
            ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="ปิดหน้าต่าง",
            width=120,
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(13, "bold"),
            command=self.destroy,
        ).pack(side="right" if self._on_stop is not None else "top")

    def _stop_remote(self) -> None:
        if self._on_stop is not None:
            self._on_stop()
        self.destroy()

    def _copy_url(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self._url)
        self._copy_btn.configure(text="คัดลอกแล้ว!", fg_color=COLORS["success"])
        self.after(1500, lambda: self._copy_btn.configure(text="คัดลอก", fg_color=COLORS["neon_pink"]) if self.winfo_exists() else None)

    def _center_over_parent(self) -> None:
        try:
            self.update_idletasks()
            parent = self.master
            px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(20, px)}+{max(20, py)}")
        except Exception:
            pass
