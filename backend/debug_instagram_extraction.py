from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests
import yt_dlp

from instagram_extractor import (
    DEFAULT_HEADERS,
    _extract_counts,
    _hashtags_from_text,
    _meta_content,
    _playwright_counts,
    _profile_followers,
    _yt_dlp_instagram_metadata,
    extract_instagram_metadata,
    normalize_reel_url,
)
from ytdlp_options import base_ytdlp_options


def show(title: str, payload) -> None:
    print(f"\n=== {title} ===")
    if isinstance(payload, (dict, list)):
        text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    else:
        text = str(payload)
    sys.stdout.buffer.write(text.encode("utf-8", errors="replace"))
    sys.stdout.buffer.write(b"\n")


def inspect_ytdlp_raw(url: str) -> dict:
    options = {
        **base_ytdlp_options(),
        "skip_download": True,
        "extract_flat": False,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)

    interesting_keys = [
        "id",
        "title",
        "description",
        "uploader",
        "uploader_id",
        "channel",
        "channel_id",
        "display_name",
        "view_count",
        "like_count",
        "comment_count",
        "repost_count",
        "duration",
        "timestamp",
        "upload_date",
        "tags",
        "webpage_url",
    ]
    return {key: info.get(key) for key in interesting_keys if key in info}


def inspect_static_html(url: str, save_html: bool) -> dict:
    response = requests.get(url, headers=DEFAULT_HEADERS, timeout=30, allow_redirects=True)
    description = _meta_content(response.text, "og:description") or _meta_content(response.text, "description")
    title = _meta_content(response.text, "og:title")

    if save_html:
        Path("instagram_debug.html").write_text(response.text, encoding="utf-8", errors="ignore")

    return {
        "status_code": response.status_code,
        "final_url": response.url,
        "html_length": len(response.text),
        "title": title,
        "description": description,
        "counts_from_description": _extract_counts(description),
        "hashtags_from_description": _hashtags_from_text(description or title),
        "login_wall_hint": any(
            marker in response.text.lower()
            for marker in ["login", "accounts/login", "please wait", "csrf_token"]
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Debug Instagram Reel metadata extraction.")
    parser.add_argument("url", help="Instagram Reel URL")
    parser.add_argument("--save-html", action="store_true", help="Save static Instagram HTML to instagram_debug.html")
    parser.add_argument("--skip-playwright", action="store_true", help="Skip Playwright dynamic page scan")
    args = parser.parse_args()

    url = normalize_reel_url(args.url)
    show("Normalized URL", url)

    try:
        show("yt-dlp normalized metadata", _yt_dlp_instagram_metadata(url))
    except Exception as exc:
        show("yt-dlp normalized metadata error", repr(exc))

    try:
        show("yt-dlp raw interesting fields", inspect_ytdlp_raw(url))
    except Exception as exc:
        show("yt-dlp raw error", repr(exc))

    try:
        static_data = inspect_static_html(url, args.save_html)
        show("Static HTML/meta scrape", static_data)
    except Exception as exc:
        show("Static HTML/meta scrape error", repr(exc))
        static_data = {}

    if not args.skip_playwright:
        try:
            show("Playwright text scan", _playwright_counts(url, 30))
        except Exception as exc:
            show("Playwright text scan error", repr(exc))

    final = extract_instagram_metadata(url)
    show("Final app-normalized metadata", final.model_dump())

    if final.creator:
        try:
            show("Profile follower lookup", _profile_followers(final.creator, 30))
        except Exception as exc:
            show("Profile follower lookup error", repr(exc))

    print("\nReading guide:")
    print("- If yt-dlp raw has view_count/like_count/comment_count but final metadata is empty, the parser is the bug.")
    print("- If all sources show null/None, Instagram did not expose those metrics to this session/network.")
    print("- If static HTML says login wall, use cookies or another public Reel for the demo.")


if __name__ == "__main__":
    main()
