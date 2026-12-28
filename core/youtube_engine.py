"""Threaded yt-dlp search and direct stream URL resolver."""

from __future__ import annotations

import re
import threading
from typing import Callable

import yt_dlp

_YOUTUBE_URL_RE = re.compile(
    r"^(https?://)?(www\.|m\.|music\.)?(youtube\.com/(watch\?v=|shorts/|live/)|youtu\.be/)[\w\-]+"
)

_NOISE_TAG_RE = re.compile(
    r"[\[\(【「][^\]\)】」]*(official|mv|audio|lyric|lyrics|เนื้อเพลง|karaoke|คาราโอเกะ|ver|version|ost|ft\.?|feat\.?|cover|live|hd|4k|1080p)[^\]\)】」]*[\]\)】」]",
    re.IGNORECASE,
)

_GENERIC_ARTIST_WORDS = {
    "official", "music", "mv", "audio", "video", "lyric", "lyrics", "karaoke",
    "คาราโอเกะ", "เนื้อเพลง", "ดนตรีเปล่า", "cover", "live", "version", "ost",
    "hd", "4k", "รวมเพลง", "เพลงฮิต", "playlist", "mix", "nonstop", "youtube",
    "topic", "vevo", "channel", "studio", "records", "grammy", "gmm", "rs",
    "genie", "genierock", "spicydisc", "whattheduck", "smallroom", "boxx",
    "the mask", "masked", "the voice", "sing", "song", "เพลง", "เพลงไทย",
}


def _extract_artist(title: str, channel: str = "") -> str:
    """Best-effort artist extraction from a YouTube music video title."""
    cleaned = _NOISE_TAG_RE.sub(" ", title or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    # Check common "Title - Artist" or "Artist - Title" separators
    for sep in (" - ", " – ", " — ", " | ", " l ", "「"):
        if sep not in cleaned:
            continue
        parts = [p.strip(" -–—|[]()「」【】") for p in cleaned.split(sep)]
        parts = [p for p in parts if 2 <= len(p) <= 32]
        if len(parts) < 2:
            continue
        for candidate in (parts[1], parts[0]):
            low = candidate.lower()
            if any(bad in low for bad in ("รวมเพลง", "ตำนาน", "อันดับ", "เพลงอกหัก", "เพลงฮิต", "ost.", "คาราโอเกะ", "karaoke", "เนื้อเพลง")):
                continue
            if low in _GENERIC_ARTIST_WORDS:
                continue
            # Prefer shorter token that looks like a band/artist name
            if len(candidate.split()) <= 4:
                return candidate

    ch = re.sub(r"\s*-\s*topic$", "", (channel or ""), flags=re.IGNORECASE).strip()
    ch_low = ch.lower()
    if ch and 2 <= len(ch) <= 28 and not any(w in ch_low for w in ("official", "karaoke", "คาราโอเกะ", "topic", "vevo", "youtube", "grammy", "music", "records", "channel", "รวมเพลง")):
        return ch
    return ""


def _is_singable_duration(duration: int | float | None) -> bool:
    """Filter out long 1-hour compilation mixes from recommendation buckets."""
    if duration is None:
        return True
    try:
        return int(duration) <= 900  # <= 15 minutes
    except (TypeError, ValueError):
        return True


def format_duration(seconds: int | float | None) -> str:
    if seconds is None:
        return "--:--"
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def is_youtube_url(text: str) -> bool:
    return bool(_YOUTUBE_URL_RE.match((text or "").strip()))


def _best_thumbnail(entry: dict) -> str:
    vid = entry.get("id") or ""
    thumbs = entry.get("thumbnails") or []
    if thumbs:
        # Prefer a medium-quality thumbnail (~320-480px wide) for fast loading
        for t in reversed(thumbs):
            url = t.get("url")
            if url and "ytimg.com" in url:
                return url
        if thumbs[-1].get("url"):
            return thumbs[-1]["url"]
    if vid:
        return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"
    return ""


class YouTubeEngine:
    """Non-blocking wrapper around yt-dlp for searching and resolving stream URLs."""

    def __init__(self) -> None:
        self._search_gen = 0
        self._search_lock = threading.Lock()
        self._resolve_gen = 0
        self._resolve_lock = threading.Lock()

    def search(
        self,
        query: str,
        max_results: int = 20,
        on_done: Callable[[list[dict]], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        extra_queries: list[str] | None = None,
        smart_search: bool = False,
        smart_suffix: str = "",
    ) -> int:
        """Run a YouTube search (optionally smart-expanding with artist & Mix hits)."""
        clean_query = (query or "").strip()
        if not clean_query:
            if on_done:
                on_done([])
            return 0

        all_queries = [clean_query]
        if extra_queries and not is_youtube_url(clean_query):
            for eq in extra_queries:
                q = (eq or "").strip()
                if q and q.lower() not in {x.lower() for x in all_queries}:
                    all_queries.append(q)

        with self._search_lock:
            self._search_gen += 1
            gen = self._search_gen

        def worker() -> None:
            try:
                if is_youtube_url(clean_query):
                    results = self._lookup_single_url(clean_query)
                elif smart_search:
                    results = self._run_smart_search(all_queries, max_results, smart_suffix)
                elif len(all_queries) == 1:
                    results = self._run_flat_search(clean_query, max_results)
                else:
                    results = self._run_blended_search(all_queries, max_results)
                with self._search_lock:
                    if gen != self._search_gen:
                        return
                if on_done:
                    on_done(results)
            except Exception as exc:
                with self._search_lock:
                    if gen != self._search_gen:
                        return
                if on_error:
                    on_error(str(exc))

        threading.Thread(target=worker, daemon=True, name="yt-search").start()
        return gen

    def _fetch_mix_recommendations(self, video_id: str, limit: int = 20) -> list[dict]:
        """Fetch YouTube's real Mix (RD<id>) recommendations for similar hits & artist tracks."""
        if not video_id:
            return []
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "ignoreerrors": True,
            "playlistend": limit,
        }
        mix_url = f"https://www.youtube.com/watch?v={video_id}&list=RD{video_id}"
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(mix_url, download=False)

        entries = (info or {}).get("entries") or []
        results: list[dict] = []
        seen: set[str] = set()
        for entry in entries:
            if not entry:
                continue
            vid = entry.get("id")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            duration = entry.get("duration")
            url = entry.get("url") or f"https://www.youtube.com/watch?v={vid}"
            if not url.startswith("http"):
                url = f"https://www.youtube.com/watch?v={vid}"
            results.append(
                {
                    "id": vid,
                    "title": entry.get("title") or "Untitled Video",
                    "channel": entry.get("channel") or entry.get("uploader") or "YouTube",
                    "duration": duration,
                    "duration_str": format_duration(duration),
                    "url": url,
                    "thumbnail": _best_thumbnail(entry),
                }
            )
        return results

    def _run_smart_search(
        self,
        queries: list[str],
        direct_max: int = 14,
        smart_suffix: str = "",
    ) -> list[dict]:
        """Combine direct search + same-artist hits + YouTube Mix similar songs."""
        if len(queries) == 1:
            direct = self._run_flat_search(queries[0], direct_max)
        else:
            direct = self._run_blended_search(queries, direct_max)

        if not direct:
            return []

        seen_ids: set[str] = set()
        for item in direct:
            item["group"] = "direct"
            item["group_label"] = ""
            if item.get("id"):
                seen_ids.add(item["id"])

        # Pick seed video for YouTube Mix (prefer a normal-length song, not a 1-hr mix)
        seed_item = next(
            (x for x in direct if x.get("id") and _is_singable_duration(x.get("duration"))),
            direct[0],
        )
        seed_vid = seed_item.get("id") or ""

        # Detect artist from top results
        artist = ""
        for item in direct[:4]:
            guess = _extract_artist(item.get("title") or "", item.get("channel") or "")
            if guess:
                artist = guess
                break

        mix_items: list[dict] = []
        artist_search_items: list[dict] = []

        def fetch_mix() -> None:
            nonlocal mix_items
            try:
                mix_items = self._fetch_mix_recommendations(seed_vid, limit=22)
            except Exception:
                mix_items = []

        def fetch_artist() -> None:
            nonlocal artist_search_items
            if not artist:
                return
            try:
                suffix = f" {smart_suffix.strip()}" if smart_suffix.strip() else " เพลงฮิต"
                artist_search_items = self._run_flat_search(f"{artist}{suffix}", 12)
            except Exception:
                artist_search_items = []

        threads = [threading.Thread(target=fetch_mix, daemon=True, name="yt-mix")]
        if artist:
            threads.append(threading.Thread(target=fetch_artist, daemon=True, name="yt-artist"))
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=8)

        artist_low = artist.lower()
        artist_bucket: list[dict] = []
        related_bucket: list[dict] = []

        # Pull same-artist tracks from Mix first (already personalized & high quality), then artist search
        for source in (mix_items, artist_search_items):
            for item in source:
                vid = item.get("id") or ""
                if not vid or vid in seen_ids:
                    continue
                if not _is_singable_duration(item.get("duration")):
                    continue
                title_low = (item.get("title") or "").lower()
                ch_low = (item.get("channel") or "").lower()
                is_same_artist = bool(artist_low) and (artist_low in title_low or artist_low in ch_low)
                if is_same_artist and len(artist_bucket) < 6:
                    item["group"] = "artist"
                    item["group_label"] = f"เพลงอื่นของ {artist}"
                    artist_bucket.append(item)
                    seen_ids.add(vid)
                elif source is mix_items and len(related_bucket) < 10:
                    item["group"] = "related"
                    item["group_label"] = "เพลงฮิต / แนวเดียวกัน"
                    related_bucket.append(item)
                    seen_ids.add(vid)

        return direct + artist_bucket + related_bucket

    def _run_blended_search(self, queries: list[str], max_results: int) -> list[dict]:
        """Run multiple queries in parallel, interleave, and deduplicate by video ID."""
        per_query = max(10, (max_results + len(queries) - 1) // len(queries) + 4)
        buckets: list[list[dict]] = [[] for _ in queries]

        def fetch(idx: int, q: str) -> None:
            try:
                buckets[idx] = self._run_flat_search(q, per_query)
            except Exception:
                buckets[idx] = []

        threads = [
            threading.Thread(target=fetch, args=(i, q), daemon=True, name=f"yt-search-{i}")
            for i, q in enumerate(queries)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=12)

        merged: list[dict] = []
        seen: set[str] = set()
        max_len = max((len(b) for b in buckets), default=0)
        for pos in range(max_len):
            for bucket in buckets:
                if pos >= len(bucket):
                    continue
                item = bucket[pos]
                vid = item.get("id") or ""
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                merged.append(item)
                if len(merged) >= max_results:
                    return merged
        return merged

    def _run_flat_search(self, query: str, max_results: int) -> list[dict]:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "ignoreerrors": True,
            "noplaylist": True,
            "default_search": "ytsearch",
        }
        target = f"ytsearch{max_results}:{query}"
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=False)

        entries = (info or {}).get("entries") or []
        results: list[dict] = []
        seen: set[str] = set()
        for entry in entries:
            if not entry:
                continue
            vid = entry.get("id")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            duration = entry.get("duration")
            url = entry.get("url") or f"https://www.youtube.com/watch?v={vid}"
            if not url.startswith("http"):
                url = f"https://www.youtube.com/watch?v={vid}"
            results.append(
                {
                    "id": vid,
                    "title": entry.get("title") or "Untitled Video",
                    "channel": entry.get("channel") or entry.get("uploader") or "YouTube",
                    "duration": duration,
                    "duration_str": format_duration(duration),
                    "url": url,
                    "thumbnail": _best_thumbnail(entry),
                }
            )
        return results

    def _lookup_single_url(self, url: str) -> list[dict]:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        if not info:
            return []
        vid = info.get("id") or ""
        duration = info.get("duration")
        return [
            {
                "id": vid,
                "title": info.get("title") or "Untitled Video",
                "channel": info.get("channel") or info.get("uploader") or "YouTube",
                "duration": duration,
                "duration_str": format_duration(duration),
                "url": info.get("webpage_url") or url,
                "thumbnail": _best_thumbnail(info),
            }
        ]

    def resolve_stream(
        self,
        video_url: str,
        on_done: Callable[[dict], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        prefer_fallback: bool = False,
    ) -> int:
        """Resolve a YouTube watch URL into direct playable stream URL(s) for VLC."""
        with self._resolve_lock:
            self._resolve_gen += 1
            gen = self._resolve_gen

        def worker() -> None:
            try:
                stream_info = self.resolve_stream_sync(video_url, prefer_fallback=prefer_fallback)
                with self._resolve_lock:
                    if gen != self._resolve_gen:
                        return
                if on_done:
                    on_done(stream_info)
            except Exception as exc:
                with self._resolve_lock:
                    if gen != self._resolve_gen:
                        return
                if on_error:
                    on_error(str(exc))

        threading.Thread(target=worker, daemon=True, name="yt-resolve").start()
        return gen

    def cancel_resolve(self) -> None:
        with self._resolve_lock:
            self._resolve_gen += 1

    def resolve_stream_sync(self, video_url: str, prefer_fallback: bool = False) -> dict:
        """Synchronously resolve direct playable video (and optional separate audio) URL."""
        if prefer_fallback:
            fmt = (
                "best[ext=mp4][vcodec!=none][acodec!=none][height<=480]/"
                "best[vcodec!=none][acodec!=none][height<=480]/"
                "best[vcodec!=none][acodec!=none]/"
                "bestvideo[height<=480]+bestaudio/bestvideo+bestaudio/best"
            )
        else:
            fmt = (
                "best[ext=mp4][vcodec!=none][acodec!=none][height<=720]/"
                "best[vcodec!=none][acodec!=none][height<=720]/"
                "best[ext=mp4][vcodec!=none][acodec!=none]/"
                "best[vcodec!=none][acodec!=none]/"
                "bestvideo[height<=720]+bestaudio/bestvideo+bestaudio/best"
            )
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "socket_timeout": 15,
            "retries": 2,
            "format": fmt,
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(video_url, download=False)
        except Exception:
            # Final safety net: fetch metadata without format filter and pick manually
            fallback_opts = {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "noplaylist": True,
                "socket_timeout": 15,
                "retries": 2,
            }
            with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                info = ydl.extract_info(video_url, download=False)

        if not info:
            raise RuntimeError("ไม่พบข้อมูลวิดีโอจาก YouTube")

        video_stream_url = None
        audio_stream_url = None
        http_headers = info.get("http_headers") or {}

        requested = info.get("requested_formats")
        if requested and len(requested) >= 2:
            # Separate video + audio streams (adaptive)
            video_stream_url = requested[0].get("url")
            audio_stream_url = requested[1].get("url")
            http_headers = requested[0].get("http_headers") or http_headers
        elif info.get("url"):
            # Combined progressive stream
            video_stream_url = info["url"]
        else:
            # Manual fallback across available formats
            formats = info.get("formats") or []
            muxed = [
                f
                for f in formats
                if f.get("url")
                and f.get("vcodec") not in (None, "none")
                and f.get("acodec") not in (None, "none")
            ]
            if muxed:
                muxed.sort(key=lambda f: f.get("height") or 0, reverse=True)
                chosen = muxed[0]
                video_stream_url = chosen["url"]
                http_headers = chosen.get("http_headers") or http_headers
            else:
                v_only = [
                    f for f in formats if f.get("url") and f.get("vcodec") not in (None, "none")
                ]
                a_only = [
                    f for f in formats if f.get("url") and f.get("acodec") not in (None, "none")
                ]
                if v_only:
                    v_only.sort(key=lambda f: f.get("height") or 0, reverse=True)
                    video_stream_url = v_only[0]["url"]
                    http_headers = v_only[0].get("http_headers") or http_headers
                if a_only:
                    a_only.sort(key=lambda f: f.get("abr") or 0, reverse=True)
                    audio_stream_url = a_only[0]["url"]

        if not video_stream_url:
            raise RuntimeError("ไม่สามารถดึง URL สตรีมวิดีโอได้")

        return {
            "id": info.get("id") or "",
            "title": info.get("title") or "Untitled Video",
            "duration": info.get("duration"),
            "duration_str": format_duration(info.get("duration")),
            "video_url": video_stream_url,
            "audio_url": audio_stream_url,
            "http_headers": http_headers,
        }
