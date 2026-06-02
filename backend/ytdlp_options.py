from __future__ import annotations

from pathlib import Path
from typing import Any

from config import settings


def base_ytdlp_options() -> dict[str, Any]:
    options: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": settings.ytdlp_socket_timeout_seconds,
        "retries": 1,
        "fragment_retries": 1,
        "extractor_retries": 1,
        "sleep_interval": settings.ytdlp_sleep_interval_seconds,
        "max_sleep_interval": settings.ytdlp_sleep_interval_seconds,
        "http_headers": {
            "User-Agent": settings.ytdlp_user_agent,
            "Accept-Language": "en-US,en;q=0.9",
        },
        "extractor_args": {
            "youtube": {
                "player_client": settings.ytdlp_youtube_player_clients,
            }
        },
    }

    if settings.ytdlp_proxy:
        options["proxy"] = settings.ytdlp_proxy

    if settings.ytdlp_cookies_file:
        cookie_path = Path(settings.ytdlp_cookies_file).expanduser()
        if cookie_path.exists():
            options["cookiefile"] = str(cookie_path)

    if settings.ytdlp_cookies_from_browser:
        options["cookiesfrombrowser"] = (settings.ytdlp_cookies_from_browser,)

    return options
