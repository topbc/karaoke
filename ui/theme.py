"""Neon KTV Dark Theme palette, typography, and layout constants."""

COLORS = {
    "bg_root": "#070913",
    "bg_panel": "#0F1426",
    "bg_card": "#151C36",
    "bg_card_hover": "#1E284D",
    "bg_input": "#0B1020",
    "bg_video": "#000000",
    "border": "#243059",
    "border_glow": "#00E5FF",
    "neon_cyan": "#00E5FF",
    "neon_cyan_dim": "#0099B8",
    "neon_pink": "#FF2E93",
    "neon_pink_dim": "#C91E72",
    "neon_purple": "#A855F7",
    "neon_purple_dim": "#7E22CE",
    "success": "#10B981",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "danger_dim": "#B91C1C",
    "text_primary": "#F1F5F9",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
}

FONT_FAMILY = "Leelawadee UI"
_resolved_family: str | None = None


def _resolve_thai_font() -> str:
    """Resolve the sharpest installed Thai-capable UI font on Windows lazily."""
    global _resolved_family
    if _resolved_family is not None:
        return _resolved_family
    try:
        import tkinter as tk
        import tkinter.font as tkfont

        root = tk._default_root
        if root is not None:
            fams = set(tkfont.families(root))
            for candidate in ("Leelawadee UI", "Tahoma", "Noto Sans Thai", "Segoe UI"):
                if candidate in fams:
                    _resolved_family = candidate
                    return _resolved_family
    except Exception:
        pass
    return FONT_FAMILY


def font(size: int = 13, weight: str = "normal") -> tuple:
    # Bump slightly for crisp Thai vowels/tone marks on Windows high-DPI displays
    safe_size = max(12, int(size))
    return (_resolve_thai_font(), safe_size, weight)
