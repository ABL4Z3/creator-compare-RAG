from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import yt_dlp
from yt_dlp.utils import DownloadError
from youtube_transcript_api import YouTubeTranscriptApi

from config import settings
from schemas import TranscriptSegment
from ytdlp_options import base_ytdlp_options


def _youtube_id_from_info(url: str) -> str | None:
    with yt_dlp.YoutubeDL(
        {
            **base_ytdlp_options(),
            "skip_download": True,
        }
    ) as ydl:
        info = ydl.extract_info(url, download=False)
    return info.get("id")


def _segments_from_subtitle_file(path: Path) -> list[TranscriptSegment]:
    if path.suffix == ".json3":
        payload = json.loads(path.read_text(encoding="utf-8"))
        segments: list[TranscriptSegment] = []
        for event in payload.get("events", []):
            pieces = event.get("segs") or []
            text = "".join(piece.get("utf8", "") for piece in pieces).strip()
            if text:
                start = (event.get("tStartMs") or 0) / 1000
                duration = (event.get("dDurationMs") or 0) / 1000
                segments.append(TranscriptSegment(text=text, start=start, duration=duration))
        return segments
    return [TranscriptSegment(text=path.read_text(encoding="utf-8", errors="ignore"))]


def youtube_transcript(url: str) -> tuple[list[TranscriptSegment], list[str]]:
    warnings: list[str] = []
    try:
        video_id = _youtube_id_from_info(url)
        if video_id:
            if hasattr(YouTubeTranscriptApi, "get_transcript"):
                transcript = YouTubeTranscriptApi.get_transcript(video_id, languages=["en"])
                return [
                    TranscriptSegment(
                        text=item["text"],
                        start=float(item.get("start", 0)),
                        duration=float(item.get("duration", 0)),
                    )
                    for item in transcript
                ], warnings

            fetched = YouTubeTranscriptApi().fetch(
                video_id,
                languages=["hi", "en"],
                preserve_formatting=True,
            )
            return [
                TranscriptSegment(
                    text=item.text,
                    start=float(item.start or 0),
                    duration=float(item.duration or 0),
                )
                for item in fetched
            ], warnings
    except Exception as exc:
        warnings.append(f"YouTube transcript API failed: {exc}")
    return [], warnings


def ytdlp_subtitles(url: str) -> tuple[list[TranscriptSegment], list[str]]:
    warnings: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        out = str(Path(tmp) / "subtitle.%(ext)s")
        options: dict[str, Any] = {
            **base_ytdlp_options(),
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": ["en", "en-US", "en.*"],
            "subtitlesformat": "json3/vtt/srt/best",
            "outtmpl": out,
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.extract_info(url, download=False)
            files = sorted(Path(tmp).glob("subtitle.*"))
            for file_path in files:
                segments = _segments_from_subtitle_file(file_path)
                if segments:
                    return segments, warnings
        except DownloadError as exc:
            warnings.append(
                "yt-dlp subtitle extraction was blocked by YouTube. "
                "Set YTDLP_COOKIES_FILE or YTDLP_PROXY if captions are required."
            )
        except Exception as exc:
            warnings.append(f"yt-dlp subtitle extraction failed: {exc}")
    return [], warnings


def whisper_transcript(url: str) -> tuple[list[TranscriptSegment], list[str]]:
    warnings: list[str] = []
    media_dir = Path(settings.media_cache_dir)
    media_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=media_dir) as tmp:
        output = str(Path(tmp) / "audio.%(ext)s")
        options: dict[str, Any] = {
            **base_ytdlp_options(),
            "format": "bestaudio/best",
            "outtmpl": output,
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.download([url])
            audio_files = list(Path(tmp).glob("audio.*"))
            if not audio_files:
                return [], ["Audio download completed but no audio file was found."]

            from faster_whisper import WhisperModel

            model = WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")
            raw_segments, _ = model.transcribe(str(audio_files[0]), vad_filter=True)
            segments = [
                TranscriptSegment(text=segment.text.strip(), start=float(segment.start), duration=float(segment.end - segment.start))
                for segment in raw_segments
                if segment.text.strip()
            ]
            return segments, warnings
        except DownloadError:
            warnings.append(
                "Whisper audio download was blocked by YouTube. "
                "Set YTDLP_COOKIES_FILE or YTDLP_PROXY if audio transcription is required."
            )
        except Exception as exc:
            warnings.append(f"Whisper fallback failed: {exc}")
    return [], warnings


def extract_transcript(url: str, platform: str) -> tuple[list[TranscriptSegment], list[str]]:
    warnings: list[str] = []
    if platform == "youtube":
        segments, transcript_warnings = youtube_transcript(url)
        warnings.extend(transcript_warnings)
        if segments:
            return segments, warnings

    segments, subtitle_warnings = ytdlp_subtitles(url)
    warnings.extend(subtitle_warnings)
    if segments:
        return segments, warnings

    if settings.enable_whisper_fallback:
        segments, whisper_warnings = whisper_transcript(url)
        warnings.extend(whisper_warnings)
        return segments, warnings

    warnings.append("Whisper fallback is disabled for fast demo mode. Set ENABLE_WHISPER_FALLBACK=true to transcribe audio.")
    return [], warnings
