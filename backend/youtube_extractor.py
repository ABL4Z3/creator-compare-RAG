from __future__ import annotations

from datetime import datetime
from typing import Any

import yt_dlp
from yt_dlp.utils import DownloadError

from config import settings
from metrics import engagement_rate
from schemas import VideoMetadata
from ytdlp_options import base_ytdlp_options


def _format_upload_date(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y%m%d").date().isoformat()
    except ValueError:
        return raw


def extract_youtube_metadata(url: str, video_id: str = "A") -> VideoMetadata:
    options: dict[str, Any] = {
        **base_ytdlp_options(),
        "skip_download": True,
        "extract_flat": False,
    }
    warnings: list[str] = []

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except DownloadError as exc:
        message = str(exc)
        if "Sign in to confirm" in message or "not a bot" in message or "rate-limited" in message:
            raise RuntimeError(
                "YouTube blocked anonymous scraping for this video/session. "
                "Export YouTube cookies to a Netscape-format txt file and set YTDLP_COOKIES_FILE in .env. "
                "If your IP is rate-limited, wait for the limit to clear or set YTDLP_PROXY."
            ) from exc
        if "Could not copy Chrome cookie database" in message or "Failed to decrypt with DPAPI" in message:
            raise RuntimeError(
                "yt-dlp could not read browser cookies directly on Windows. "
                "Export cookies manually and set YTDLP_COOKIES_FILE instead of YTDLP_COOKIES_FROM_BROWSER."
            ) from exc
        raise

    tags = info.get("tags") or []
    hashtags = [tag if str(tag).startswith("#") else f"#{tag}" for tag in tags[:16]]
    follower_count = info.get("channel_follower_count") or info.get("uploader_subscriber_count")

    if follower_count is None:
        warnings.append("YouTube did not expose channel follower count for this video.")
    if info.get("comment_count") is None:
        warnings.append("YouTube did not expose comment count for this video.")

    return VideoMetadata(
        video_id=video_id,
        platform="youtube",
        url=url,
        title=info.get("title"),
        creator=info.get("uploader") or info.get("channel"),
        follower_count=follower_count,
        views=info.get("view_count"),
        likes=info.get("like_count"),
        comments=info.get("comment_count"),
        hashtags=hashtags,
        upload_date=_format_upload_date(info.get("upload_date")),
        duration=info.get("duration"),
        engagement_rate=engagement_rate(info.get("like_count"), info.get("comment_count"), info.get("view_count")),
        warnings=warnings,
    )
