from __future__ import annotations

import json
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from typing import Callable, TypeVar

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from cerebras_client import build_messages, stream_completion
from config import settings
from instagram_extractor import extract_instagram_metadata
from metrics import detect_platform
from rag_pipeline import index_videos, retrieve_context
from schemas import ChatRequest, HealthResponse, IngestRequest, IngestResponse, VideoMetadata
from transcripts import extract_transcript
from youtube_extractor import extract_youtube_metadata


app = FastAPI(title="Creator Video RAG API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SESSION_STATE: dict[str, dict[str, object]] = {}
T = TypeVar("T")


def _run_step(label: str, fn: Callable[[], T]) -> T:
    print(f"[ingest] {label} started", flush=True)
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fn)
    try:
        result = future.result(timeout=settings.extraction_timeout_seconds)
    except TimeoutError as exc:
        future.cancel()
        executor.shutdown(wait=False, cancel_futures=True)
        raise TimeoutError(f"{label} timed out after {settings.extraction_timeout_seconds}s") from exc
    executor.shutdown(wait=False)
    print(f"[ingest] {label} finished", flush=True)
    return result


def _sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=True)}\n\n"


def _video_with_transcript(video: VideoMetadata) -> tuple[VideoMetadata, list]:
    segments, warnings = extract_transcript(video.url, video.platform)
    video.warnings.extend(warnings)
    if segments:
        preview = " ".join(segment.text for segment in segments[:5]).strip()
        video.transcript_preview = preview[:420]
        video.transcript_status = "ready"
    else:
        video.transcript_status = "missing"
        video.warnings.append("No transcript could be extracted for this video.")
    return video, segments


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        vector_db=settings.chroma_path,
        embedding_model=f"{settings.embedding_backend}:{settings.embedding_model}",
        chat_model=settings.cerebras_model,
    )


@app.post("/ingest", response_model=IngestResponse)
def ingest(payload: IngestRequest) -> IngestResponse:
    platform_a = detect_platform(payload.video_a_url)
    platform_b = detect_platform(payload.video_b_url)
    if platform_a != "youtube":
        raise HTTPException(status_code=400, detail="Video A must be a YouTube URL.")
    if platform_b != "instagram":
        raise HTTPException(status_code=400, detail="Video B must be an Instagram Reel URL.")

    session_id = str(uuid.uuid4())
    try:
        video_a = _run_step("YouTube metadata", lambda: extract_youtube_metadata(payload.video_a_url, video_id="A"))
        video_b = _run_step("Instagram metadata", lambda: extract_instagram_metadata(payload.video_b_url, video_id="B"))
        video_a, segments_a = _run_step("YouTube transcript", lambda: _video_with_transcript(video_a))
        video_b, segments_b = _run_step("Instagram transcript", lambda: _video_with_transcript(video_b))
        chunk_count = _run_step("Vector indexing", lambda: index_videos(session_id, [(video_a, segments_a), (video_b, segments_b)]))
    except Exception as exc:
        print(f"[ingest] failed: {exc}", flush=True)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc

    videos = [video_a, video_b]
    SESSION_STATE[session_id] = {"videos": videos, "history": []}
    warnings = [warning for video in videos for warning in video.warnings]

    return IngestResponse(session_id=session_id, videos=videos, chunk_count=chunk_count, warnings=warnings)


@app.post("/chat/stream")
def chat_stream(payload: ChatRequest) -> StreamingResponse:
    session = SESSION_STATE.get(payload.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found. Analyze two videos first.")

    videos = session["videos"]
    history = session["history"]
    if not isinstance(videos, list) or not isinstance(history, list):
        raise HTTPException(status_code=500, detail="Session state is corrupted.")

    context, citations = retrieve_context(payload.session_id, payload.query)
    messages = build_messages(payload.query, videos, context, history)

    def events():
        answer_parts: list[str] = []
        yield _sse("citations", [citation.model_dump() for citation in citations])
        try:
            for token in stream_completion(messages):
                answer_parts.append(token)
                yield _sse("token", {"text": token})
            answer = "".join(answer_parts)
            history.append({"role": "user", "content": payload.query})
            history.append({"role": "assistant", "content": answer})
            yield _sse("done", {"answer": answer, "citations": [citation.model_dump() for citation in citations]})
        except Exception as exc:
            yield _sse("error", {"message": str(exc)})

    return StreamingResponse(events(), media_type="text/event-stream")
