"""Popup dialog displaying optional developer support QR Code."""

from __future__ import annotations

import os

import customtkinter as ctk
from PIL import Image

from core.paths import get_resource_path
from ui.theme import COLORS, font


class SupportDialog(ctk.CTkToplevel):
    """Subtle, voluntary 'buy me a coffee' dialog showing assets/qrcode-kbank.jpg."""

    def __init__(self, master) -> None:
        super().__init__(master)
        self.title("สนับสนุนผู้พัฒนา — TOP.SARAWUT Karaoke")
        self.geometry("400x620")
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
            text="☕ สนับสนุนผู้พัฒนา (ตามสมัครใจ)",
            font=font(16, "bold"),
            text_color=COLORS["neon_cyan"],
        ).pack(pady=(18, 4))

        ctk.CTkLabel(
            self,
            text="โปรแกรมนี้แจกฟรี 100% ทุกฟีเจอร์ใช้งานได้ครบ\nหากถูกใจสามารถร่วมเลี้ยงกาแฟผู้พัฒนาได้ครับ",
            font=font(12),
            text_color=COLORS["text_secondary"],
            justify="center",
        ).pack(pady=(0, 12))

        # White rounded card keeping the QR image crisp and easy to scan
        qr_box = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=14)
        qr_box.pack(pady=2)

        self._qr_img: ctk.CTkImage | None = None
        qr_path = get_resource_path(os.path.join("assets", "qrcode-kbank.jpg"))
        if os.path.isfile(qr_path):
            try:
                with Image.open(qr_path) as raw:
                    pil_img = raw.convert("RGB")
                max_w, max_h = 250, 365
                scale = min(max_w / pil_img.width, max_h / pil_img.height)
                new_size = (max(1, int(pil_img.width * scale)), max(1, int(pil_img.height * scale)))
                pil_img = pil_img.resize(new_size, Image.Resampling.LANCZOS)
                self._qr_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=new_size)
                ctk.CTkLabel(qr_box, image=self._qr_img, text="").pack(padx=10, pady=10)
            except Exception:
                ctk.CTkLabel(
                    qr_box,
                    text="ไม่สามารถโหลดภาพ QR Code ได้",
                    font=font(12),
                    text_color=COLORS["danger"],
                ).pack(padx=24, pady=40)
        else:
            ctk.CTkLabel(
                qr_box,
                text="ไม่พบไฟล์ assets/qrcode-kbank.jpg",
                font=font(12),
                text_color=COLORS["danger"],
            ).pack(padx=24, pady=40)

        ctk.CTkLabel(
            self,
            text="• ไม่บังคับ และไม่มีผลต่อการใช้งานโปรแกรม\n• ขอบคุณทุกกำลังใจและคำแนะนำครับ",
            font=font(11),
            text_color=COLORS["text_muted"],
            justify="center",
        ).pack(pady=(12, 12))

        ctk.CTkButton(
            self,
            text="ปิดหน้าต่าง",
            width=140,
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["bg_card_hover"],
            text_color=COLORS["text_primary"],
            font=font(13, "bold"),
            command=self.destroy,
        ).pack(pady=(0, 14))

    def _center_over_parent(self) -> None:
        try:
            self.update_idletasks()
            parent = self.master
            px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(20, px)}+{max(20, py)}")
        except Exception:
            pass
