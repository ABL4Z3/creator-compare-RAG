from __future__ import annotations

from typing import Iterable

from cerebras.cloud.sdk import Cerebras

from config import settings
from schemas import VideoMetadata


def _video_brief(videos: list[VideoMetadata]) -> str:
    lines: list[str] = []
    for video in videos:
        lines.append(
            "\n".join(
                [
                    f"Video {video.video_id} ({video.platform})",
                    f"Title: {video.title or 'unknown'}",
                    f"Creator: {video.creator or 'unknown'}",
                    f"Followers: {video.follower_count if video.follower_count is not None else 'unknown'}",
                    f"Views: {video.views if video.views is not None else 'unknown'}",
                    f"Likes: {video.likes if video.likes is not None else 'unknown'}",
                    f"Comments: {video.comments if video.comments is not None else 'unknown'}",
                    f"Engagement rate: {video.engagement_rate if video.engagement_rate is not None else 'unknown'}%",
                    f"Hashtags: {', '.join(video.hashtags) if video.hashtags else 'unknown'}",
                    f"Upload date: {video.upload_date or 'unknown'}",
                    f"Duration: {video.duration if video.duration is not None else 'unknown'} seconds",
                ]
            )
        )
    return "\n\n".join(lines)


def build_messages(
    query: str,
    videos: list[VideoMetadata],
    retrieved_context: str,
    history: list[dict[str, str]],
) -> list[dict[str, str]]:
    system_prompt = (
        "You are a creator performance analyst. Answer using only the video metadata, "
        "retrieved transcript chunks, and chat history provided. Be direct and practical. "
        "When you use transcript evidence, cite it inline as [Video A, chunk 1] or "
        "[Video B, chunk 2]. If a metric is missing, say it is unavailable and explain why "
        "that limits the conclusion. Do not invent platform data. Do not use Markdown tables. "
        "For comparisons, use short sections with bullets in this exact style: "
        "1. Verdict, 2. Video A signals, 3. Video B signals, 4. What to change next. "
        "Keep each bullet readable on a narrow chat panel."
    )
    context_prompt = (
        f"Video metadata:\n{_video_brief(videos)}\n\n"
        f"Retrieved transcript chunks:\n{retrieved_context or 'No transcript chunks retrieved.'}"
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": context_prompt},
        *history[-8:],
        {"role": "user", "content": query},
    ]


def stream_completion(messages: list[dict[str, str]]) -> Iterable[str]:
    if not settings.cerebras_api_key:
        raise RuntimeError("CEREBRAS_API_KEY is not configured.")
    client = Cerebras(api_key=settings.cerebras_api_key)
    stream = client.chat.completions.create(
        model=settings.cerebras_model,
        messages=messages,
        stream=True,
    )
    for event in stream:
        delta = event.choices[0].delta
        content = getattr(delta, "content", None)
        if content:
            yield content
