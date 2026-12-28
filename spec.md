# Project Specification & Execution Guide: Neon KTV Desktop (.exe)

## 1. Project Overview
Build a standalone, native Windows Desktop Karaoke application in Python using `CustomTkinter` for the modern dark neon UI and `python-vlc` (paired with `yt-dlp`) for direct in-window video playback. The architecture avoids local web servers (`Flask`) and embedded browsers so it compiles cleanly via `PyInstaller` into a single portable `.exe` file, supports Dual-Screen TV pop-out, and plays YouTube videos directly via stream URLs (bypassing IFrame embed restrictions).

## 2. Tech Stack & Dependencies
- **Language:** Python 3.10+
- **GUI Framework:** `customtkinter` (Dark mode, neon cyan/pink accents, custom scrollable frames)
- **Image Handling:** `Pillow` (`PIL.Image`, `CTkImage` for async YouTube thumbnail rendering)
- **YouTube Engine:** `yt-dlp` (fast metadata search + direct audio/video stream URL extraction)
- **Video Playback Engine:** `python-vlc` (requires VLC Media Player 64-bit installed on host Windows, embedded via `HWND` `player.set_hwnd(frame.winfo_id())`)
- **Packaging Tool:** `pyinstaller` (builds standalone `.exe`)
- **Persistence:** Local JSON file (`karaoke_queue.json`) stored in the executable's directory (`os.path.dirname(sys.executable)` when frozen).

## 3. Directory Structure
```text
neon-ktv-desktop/
├── spec.md                     # Unified specification & agent prompt file
├── requirements.txt            # Python dependencies
├── build.bat                   # One-click PyInstaller build script
├── main.py                     # Application entry point & main window layout
├── core/
│   ├── paths.py                # Frozen (.exe) vs Dev path resolver
│   ├── youtube_engine.py       # Threaded yt-dlp search & stream URL resolver
│   ├── queue_manager.py        # Thread-safe JSON queue state & history
│   └── vlc_player.py           # Embedded VLC player wrapper + Dual-Screen pop-out
└── ui/
    ├── theme.py                # Color palette, fonts, and styling constants
    ├── player_panel.py         # Left-top video frame, transport controls, TV pop-out button
    ├── search_panel.py         # Left-bottom YouTube search bar & thumbnail result cards
    └── queue_panel.py          # Right-side singer input & interactive queue list
