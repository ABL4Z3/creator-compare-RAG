from __future__ import annotations

import html
import re
from typing import Optional

import requests
import yt_dlp

from metrics import engagement_rate, parse_compact_number
from schemas import VideoMetadata
from ytdlp_options import base_ytdlp_options

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - optional runtime fallback
    sync_playwright = None


DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.8",
}


def normalize_reel_url(url: str) -> str:
    clean = url.strip().rstrip("/")
    if "?" in clean:
        clean = clean.split("?", 1)[0]
    if not clean.startswith(("http://", "https://")):
        clean = f"https://{clean}"
    if "instagram.com" not in clean or not re.search(r"/reel[s]?/", clean):
        raise ValueError("Expected a public Instagram Reel URL.")
    return clean


def extract_shortcode(url: str) -> Optional[str]:
    match = re.search(r"/reel[s]?/([^/?#&]+)", url)
    return match.group(1) if match else None


def _meta_content(html_text: str, key: str) -> Optional[str]:
    patterns = [
        rf'<meta\s+property="{re.escape(key)}"\s+content="([^"]*)"',
        rf'<meta\s+content="([^"]*)"\s+property="{re.escape(key)}"',
        rf'<meta\s+name="{re.escape(key)}"\s+content="([^"]*)"',
    ]
    for pattern in patterns:
        match = re.search(pattern, html_text, re.IGNORECASE)
        if match:
            return html.unescape(match.group(1))
    return None


def _hashtags_from_text(text: str | None) -> list[str]:
    if not text:
        return []
    seen: list[str] = []
    for tag in re.findall(r"#[\w.]+", text):
        if tag not in seen:
            seen.append(tag)
    return seen[:16]


def _format_timestamp(value: int | float | None) -> str | None:
    if value is None:
        return None
    try:
        from datetime import datetime, timezone

        return datetime.fromtimestamp(value, tz=timezone.utc).date().isoformat()
    except (OSError, ValueError, TypeError):
        return None


def _yt_dlp_instagram_metadata(url: str) -> tuple[dict[str, object], list[str]]:
    warnings: list[str] = []
    options = {
        **base_ytdlp_options(),
        "skip_download": True,
        "extract_flat": False,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        warnings.append(f"yt-dlp Instagram metadata failed: {exc}")
        return {}, warnings

    description = info.get("description") or ""
    handle = info.get("channel") or info.get("uploader_id") or info.get("channel_id")
    display_name = info.get("uploader")
    creator = handle or display_name
    if isinstance(creator, str):
        creator = creator.lstrip("@")

    return {
        "title": info.get("title"),
        "creator": creator,
        "display_name": display_name,
        "views": info.get("view_count"),
        "likes": info.get("like_count"),
        "comments": info.get("comment_count"),
        "duration": info.get("duration"),
        "upload_date": _format_timestamp(info.get("timestamp")) or info.get("upload_date"),
        "hashtags": list(dict.fromkeys((info.get("tags") or []) + _hashtags_from_text(description)))[:16],
        "description": description,
    }, warnings


def _extract_username(url: str, description: str | None) -> Optional[str]:
    url_match = re.search(r"instagram\.com/([^/]+)/reel", url)
    if url_match and url_match.group(1) not in {"reel", "reels"}:
        return url_match.group(1)
    if description:
        desc_match = re.search(r"-\s+@?([\w.]+)\s+on\s+", description)
        if desc_match:
            return desc_match.group(1)
    return None


def _extract_counts(description: str | None) -> dict[str, int | None]:
    counts = {"likes": None, "comments": None, "views": None}
    if not description:
        return counts
    for field in counts:
        match = re.search(rf"([\d,.]+[KMBkmb]?)\s+{field[:-1] if field.endswith('s') else field}s?", description, re.I)
        if match:
            counts[field] = parse_compact_number(match.group(1))
    return counts


def _profile_followers(username: str, timeout_seconds: int) -> tuple[int | None, list[str]]:
    warnings: list[str] = []
    try:
        resp = requests.get(
            f"https://www.instagram.com/{username}/",
            headers=DEFAULT_HEADERS,
            timeout=timeout_seconds,
            allow_redirects=True,
        )
        desc = _meta_content(resp.text, "og:description")
        if desc:
            match = re.search(r"([\d,.]+[KMBkmb]?)\s+Followers", desc, re.I)
            if match:
                return parse_compact_number(match.group(1)), warnings
        warnings.append("Instagram did not expose follower count on the public profile page.")
    except Exception as exc:
        warnings.append(f"Follower count lookup failed: {exc}")
    return None, warnings


def _playwright_counts(url: str, timeout_seconds: int) -> dict[str, int | str | None]:
    if sync_playwright is None:
        return {}
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(user_agent=DEFAULT_HEADERS["User-Agent"])
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_seconds * 1000)
            page.wait_for_timeout(2500)
            data = page.evaluate(
                """() => {
                    const body = document.body.innerText || "";
                    const meta = document.querySelector('meta[property="og:description"]')?.content || "";
                    const text = `${meta}\n${body}`;
                    const pick = (label) => {
                        const re = new RegExp("([\\\\d,.]+[KMBkmb]?)\\\\s+" + label, "i");
                        const m = text.match(re);
                        return m ? m[1] : null;
                    };
                    const title = document.querySelector('meta[property="og:title"]')?.content || document.title || null;
                    return { views: pick("views"), likes: pick("likes"), comments: pick("comments"), title };
                }"""
            )
            browser.close()
            return {
                "views": parse_compact_number(data.get("views")),
                "likes": parse_compact_number(data.get("likes")),
                "comments": parse_compact_number(data.get("comments")),
                "title": data.get("title"),
            }
    except Exception:
        return {}


def extract_instagram_metadata(url: str, video_id: str = "B", timeout_seconds: int = 30) -> VideoMetadata:
    normalized = normalize_reel_url(url)
    warnings: list[str] = []
    shortcode = extract_shortcode(normalized)

    title = None
    creator = None
    views = likes = comments = None
    hashtags: list[str] = []
    duration = None
    upload_date = None

    ytdlp_data, ytdlp_warnings = _yt_dlp_instagram_metadata(normalized)
    warnings.extend(ytdlp_warnings)
    if ytdlp_data:
        title = ytdlp_data.get("title") if isinstance(ytdlp_data.get("title"), str) else None
        creator = ytdlp_data.get("creator") if isinstance(ytdlp_data.get("creator"), str) else None
        views = ytdlp_data.get("views") if isinstance(ytdlp_data.get("views"), int) else None
        likes = ytdlp_data.get("likes") if isinstance(ytdlp_data.get("likes"), int) else None
        comments = ytdlp_data.get("comments") if isinstance(ytdlp_data.get("comments"), int) else None
        duration = ytdlp_data.get("duration") if isinstance(ytdlp_data.get("duration"), (int, float)) else None
        upload_date = ytdlp_data.get("upload_date") if isinstance(ytdlp_data.get("upload_date"), str) else None
        hashtags = [tag if str(tag).startswith("#") else f"#{tag}" for tag in ytdlp_data.get("hashtags", []) if str(tag)]

    try:
        resp = requests.get(normalized, headers=DEFAULT_HEADERS, timeout=timeout_seconds, allow_redirects=True)
        description = _meta_content(resp.text, "og:description") or _meta_content(resp.text, "description")
        title = title or _meta_content(resp.text, "og:title")
        counts = _extract_counts(description)
        views = views if views is not None else counts["views"]
        likes = likes if likes is not None else counts["likes"]
        comments = comments if comments is not None else counts["comments"]
        creator = creator or _extract_username(normalized, description)
        if not hashtags:
            hashtags = _hashtags_from_text(description or title)
    except Exception as exc:
        warnings.append(f"Static Instagram scrape failed: {exc}")

    if views is None or likes is None or comments is None:
        dynamic = _playwright_counts(normalized, timeout_seconds)
        title = title or dynamic.get("title")  # type: ignore[assignment]
        views = views if views is not None else dynamic.get("views")  # type: ignore[assignment]
        likes = likes if likes is not None else dynamic.get("likes")  # type: ignore[assignment]
        comments = comments if comments is not None else dynamic.get("comments")  # type: ignore[assignment]

    if creator is None and title:
        creator = _extract_username(normalized, str(title))

    follower_count = None
    if creator:
        follower_count, follower_warnings = _profile_followers(creator, timeout_seconds)
        warnings.extend(follower_warnings)
    else:
        warnings.append("Could not identify Instagram creator from public page data.")

    for label, value in {"views": views, "likes": likes, "comments": comments}.items():
        if value is None:
            warnings.append(f"Instagram did not expose {label} for this Reel.")

    return VideoMetadata(
        video_id=video_id,
        platform="instagram",
        url=normalized,
        title=title or f"Instagram Reel {shortcode or ''}".strip(),
        creator=creator,
        follower_count=follower_count,
        views=views,
        likes=likes,
        comments=comments,
        hashtags=hashtags,
        upload_date=upload_date,
        duration=duration,
        engagement_rate=engagement_rate(likes, comments, views),
        warnings=warnings,
    )
