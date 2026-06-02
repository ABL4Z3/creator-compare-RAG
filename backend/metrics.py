from urllib.parse import urlparse


def engagement_rate(likes: int | None, comments: int | None, views: int | None) -> float | None:
    if not views or views <= 0:
        return None
    safe_likes = likes or 0
    safe_comments = comments or 0
    return round(((safe_likes + safe_comments) / views) * 100, 3)


def detect_platform(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if "youtube.com" in host or "youtu.be" in host:
        return "youtube"
    if "instagram.com" in host:
        return "instagram"
    return "unknown"


def parse_compact_number(value: str | int | float | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)

    text = str(value).strip().replace(",", "")
    if not text:
        return None

    multiplier = 1
    suffix = text[-1].lower()
    if suffix == "k":
        multiplier = 1_000
        text = text[:-1]
    elif suffix == "m":
        multiplier = 1_000_000
        text = text[:-1]
    elif suffix == "b":
        multiplier = 1_000_000_000
        text = text[:-1]

    try:
        return int(float(text) * multiplier)
    except ValueError:
        return None
