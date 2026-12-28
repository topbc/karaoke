"""Path resolver for both development and PyInstaller frozen (.exe) modes."""

import os
import sys
from pathlib import Path

_dll_dir_handles = []


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_app_dir() -> str:
    """Return directory containing the .exe (when frozen) or project root (in dev)."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return str(Path(__file__).resolve().parent.parent)


def get_resource_path(relative_path: str) -> str:
    """Return path to a bundled read-only resource."""
    base = getattr(sys, "_MEIPASS", get_app_dir())
    return os.path.join(base, relative_path)


def get_queue_file() -> str:
    """Return absolute path to the persistent JSON queue file."""
    return os.path.join(get_app_dir(), "karaoke_queue.json")


def get_settings_file() -> str:
    """Return absolute path to the persistent JSON app settings file."""
    return os.path.join(get_app_dir(), "app_settings.json")


def get_song_library_file() -> str:
    """Return absolute path to the persistent JSON song key memory & favorites file."""
    return os.path.join(get_app_dir(), "song_library.json")


def ensure_mpv_environment() -> tuple[bool, str | None]:
    """Configure Windows DLL search path so python-mpv locates libmpv-2.dll cleanly.

    Checks bundled locations first (PyInstaller _MEIPASS, app_dir/mpv, app_dir)
    and then system PATH.
    """
    if sys.platform != "win32":
        return True, None

    candidates = [
        get_resource_path("mpv"),
        get_resource_path(""),
        os.path.join(get_app_dir(), "mpv"),
        get_app_dir(),
    ]
    for path in candidates:
        if path and os.path.isfile(os.path.join(path, "libmpv-2.dll")):
            os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")
            try:
                handle = os.add_dll_directory(path)
                _dll_dir_handles.append(handle)
            except Exception:
                pass
            return True, path

    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = entry.strip()
        if entry and os.path.isfile(os.path.join(entry, "libmpv-2.dll")):
            return True, entry

    return False, None
