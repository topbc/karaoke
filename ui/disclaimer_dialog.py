"""Startup disclaimer popup dialog for user acknowledgement (shown every launch)."""

from __future__ import annotations

import os
from typing import Callable

import customtkinter as ctk
from PIL import Image

from core.paths import get_resource_path
from ui.theme import COLORS, font


class DisclaimerDialog(ctk.CTkToplevel):
    """Modal startup notice explaining personal-use and copyright responsibility."""

    def __init__(
        self,
        master,
        on_accept: Callable[[], None] | None = None,
        on_decline: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._on_accept = on_accept
        self._on_decline = on_decline
        self._qr_img: ctk.CTkImage | None = None

        self.title("ข้อตกลงการใช้งาน — TOP.SARAWUT Karaoke")
        self.geometry("840x520")
        self.resizable(False, False)
        self.configure(fg_color=COLORS["bg_panel"])
        self.attributes("-topmost", True)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._decline)

        try:
            ico_path = get_resource_path("assets/app_icon.ico")
            self.after(150, lambda: self.iconbitmap(ico_path) if self.winfo_exists() else None)
        except Exception:
            pass

        self.after(20, self._center_over_parent)

        ctk.CTkLabel(
            self,
            text="⚠ คำชี้แจงและข้อตกลงการใช้งาน",
            font=font(22, "bold"),
            text_color=COLORS["warning"],
        ).pack(pady=(20, 2))

        ctk.CTkLabel(
            self,
            text="TOP.SARAWUT Karaoke",
            font=font(14, "bold"),
            text_color=COLORS["neon_cyan"],
        ).pack(pady=(0, 12))

        # Two-column content: Terms (left) + Optional Support QR (right)
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=0)
        content.grid_rowconfigure(0, weight=1)

        box = ctk.CTkFrame(
            content,
            fg_color=COLORS["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
        )
        box.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        notice_text = (
            "1. โปรแกรมนี้แจกฟรีเพื่อการศึกษาและการร้องเล่นส่วนตัว\n"
            "    ในบ้าน/ครอบครัวเท่านั้น\n\n"
            "2. ไม่ใช่ผลิตภัณฑ์ของ YouTube หรือ Google และไม่ได้จัดเก็บหรือ\n"
            "    แจกจ่ายไฟล์เพลงหรือวิดีโอที่มีลิขสิทธิ์ใด ๆ\n\n"
            "3. ห้ามนำไปใช้เชิงพาณิชย์ ร้านอาหาร ร้านคาราโอเกะ\n"
            "    หรือจำหน่ายต่อโดยไม่ได้รับอนุญาตจากเจ้าของลิขสิทธิ์\n\n"
            "4. ผู้ใช้งานต้องรับผิดชอบการใช้งานตามกฎหมายลิขสิทธิ์\n"
            "    และเงื่อนไขการให้บริการของแพลตฟอร์มด้วยตนเอง"
        )
        ctk.CTkLabel(
            box,
            text=notice_text,
            font=font(14),
            text_color=COLORS["text_primary"],
            justify="left",
            anchor="nw",
        ).pack(fill="both", expand=True, padx=20, pady=18)

        # Optional developer support QR card
        support_box = ctk.CTkFrame(
            content,
            fg_color=COLORS["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
            width=230,
        )
        support_box.grid(row=0, column=1, sticky="ns")
        support_box.pack_propagate(False)

        ctk.CTkLabel(
            support_box,
            text="☕ สนับสนุนผู้พัฒนา",
            font=font(13, "bold"),
            text_color=COLORS["neon_cyan"],
        ).pack(pady=(12, 1))

        ctk.CTkLabel(
            support_box,
            text="(ตามสมัครใจ • ไม่บังคับ)",
            font=font(11),
            text_color=COLORS["text_muted"],
        ).pack(pady=(0, 8))

        qr_card = ctk.CTkFrame(support_box, fg_color="#FFFFFF", corner_radius=10)
        qr_card.pack(padx=14)

        qr_path = get_resource_path(os.path.join("assets", "qrcode-kbank.jpg"))
        if os.path.isfile(qr_path):
            try:
                with Image.open(qr_path) as raw:
                    pil_img = raw.convert("RGB")
                max_w, max_h = 160, 232
                scale = min(max_w / pil_img.width, max_h / pil_img.height)
                new_size = (max(1, int(pil_img.width * scale)), max(1, int(pil_img.height * scale)))
                pil_img = pil_img.resize(new_size, Image.Resampling.LANCZOS)
                self._qr_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=new_size)
                ctk.CTkLabel(qr_card, image=self._qr_img, text="").pack(padx=6, pady=6)
            except Exception:
                ctk.CTkLabel(
                    qr_card,
                    text="โหลด QR ไม่สำเร็จ",
                    font=font(11),
                    text_color=COLORS["danger"],
                ).pack(padx=16, pady=30)
        else:
            ctk.CTkLabel(
                qr_card,
                text="ไม่พบไฟล์ QR",
                font=font(11),
                text_color=COLORS["danger"],
            ).pack(padx=16, pady=30)

        ctk.CTkLabel(
            support_box,
            text="เลี้ยงกาแฟผู้พัฒนาได้ครับ\nขอบคุณทุกกำลังใจ 🙏",
            font=font(11),
            text_color=COLORS["text_secondary"],
            justify="center",
        ).pack(pady=(8, 10))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=24, pady=(0, 20))

        ctk.CTkButton(
            btn_row,
            text="ปิดโปรแกรม",
            width=140,
            height=44,
            corner_radius=10,
            fg_color="#331626",
            hover_color=COLORS["danger_dim"],
            border_width=1,
            border_color=COLORS["danger"],
            text_color="#FF6B6B",
            font=font(14, "bold"),
            command=self._decline,
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="✓ รับทราบและเข้าใช้งาน",
            height=44,
            corner_radius=10,
            fg_color=COLORS["neon_cyan"],
            hover_color=COLORS["neon_cyan_dim"],
            text_color=COLORS["bg_root"],
            font=font(15, "bold"),
            command=self._accept,
        ).pack(side="right", fill="x", expand=True, padx=(14, 0))

    def _accept(self) -> None:
        self.grab_release()
        self.destroy()
        if self._on_accept:
            self._on_accept()

    def _decline(self) -> None:
        self.grab_release()
        self.destroy()
        if self._on_decline:
            self._on_decline()

    def _center_over_parent(self) -> None:
        try:
            self.update_idletasks()
            parent = self.master
            px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(20, px)}+{max(20, py)}")
        except Exception:
            pass
