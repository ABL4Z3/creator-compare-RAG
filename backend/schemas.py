from typing import Optional

from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    video_a_url: str = Field(..., description="YouTube video URL")
    video_b_url: str = Field(..., description="Instagram Reel URL")


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1)


class TranscriptSegment(BaseModel):
    text: str
    start: Optional[float] = None
    duration: Optional[float] = None


class VideoMetadata(BaseModel):
    video_id: str
    platform: str
    url: str
    title: Optional[str] = None
    creator: Optional[str] = None
    follower_count: Optional[int] = None
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    hashtags: list[str] = []
    upload_date: Optional[str] = None
    duration: Optional[float] = None
    engagement_rate: Optional[float] = None
    transcript_status: str = "missing"
    transcript_preview: Optional[str] = None
    warnings: list[str] = []


class IngestResponse(BaseModel):
    session_id: str
    videos: list[VideoMetadata]
    chunk_count: int
    warnings: list[str] = []


class Citation(BaseModel):
    video_id: str
    chunk_id: str
    platform: str
    creator: Optional[str] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    text: str


class HealthResponse(BaseModel):
    status: str
    vector_db: str
    embedding_model: str
    chat_model: str
