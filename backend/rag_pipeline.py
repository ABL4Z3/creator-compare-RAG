from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain.schema import Document
from langchain.text_splitter import RecursiveCharacterTextSplitter

from config import settings
from embedding_utils import HashEmbeddings
from schemas import Citation, TranscriptSegment, VideoMetadata


_embeddings: Any | None = None
_vectorstores: dict[str, Any] = {}


def get_embeddings() -> Any:
    global _embeddings
    if _embeddings is None:
        if settings.embedding_backend == "local_hash":
            _embeddings = HashEmbeddings(dimensions=settings.hash_embedding_dimensions)
            return _embeddings

        from langchain_community.embeddings import HuggingFaceEmbeddings

        _embeddings = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embeddings


def _collection_name(session_id: str) -> str:
    safe_id = "".join(char if char.isalnum() else "_" for char in session_id)
    return f"creator_video_chunks_{safe_id}"


def create_vectorstore(session_id: str) -> Any:
    from langchain_community.vectorstores import Chroma

    path = Path(settings.chroma_path)
    path.mkdir(parents=True, exist_ok=True)
    vectorstore = Chroma(
        collection_name=_collection_name(session_id),
        persist_directory=str(path),
        embedding_function=get_embeddings(),
    )
    _vectorstores[session_id] = vectorstore
    return vectorstore


def get_vectorstore(session_id: str) -> Any:
    from langchain_community.vectorstores import Chroma

    if session_id not in _vectorstores:
        Path(settings.chroma_path).mkdir(parents=True, exist_ok=True)
        _vectorstores[session_id] = Chroma(
            collection_name=_collection_name(session_id),
            persist_directory=settings.chroma_path,
            embedding_function=get_embeddings(),
        )
    return _vectorstores[session_id]


def _segment_text(segments: list[TranscriptSegment]) -> str:
    lines: list[str] = []
    for segment in segments:
        prefix = ""
        if segment.start is not None:
            prefix = f"[{segment.start:.1f}s] "
        lines.append(f"{prefix}{segment.text}")
    return "\n".join(lines)


def index_videos(session_id: str, videos: list[tuple[VideoMetadata, list[TranscriptSegment]]]) -> int:
    vectorstore = create_vectorstore(session_id)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    docs: list[Document] = []
    for video, segments in videos:
        base_doc = Document(
            page_content=_segment_text(segments),
            metadata={
                "video_id": video.video_id,
                "platform": video.platform,
                "url": video.url,
                "creator": video.creator or "",
            },
        )
        chunks = splitter.split_documents([base_doc])
        for index, chunk in enumerate(chunks, start=1):
            chunk.metadata["chunk_id"] = str(index)
            docs.append(chunk)

    if docs:
        vectorstore.add_documents(docs)
        vectorstore.persist()
    return len(docs)


def retrieve_context(session_id: str, query: str) -> tuple[str, list[Citation]]:
    vectorstore = get_vectorstore(session_id)
    docs = vectorstore.similarity_search(query, k=settings.retrieval_k)
    citations: list[Citation] = []
    context_blocks: list[str] = []

    for doc in docs:
        metadata = doc.metadata
        citation = Citation(
            video_id=str(metadata.get("video_id", "")),
            chunk_id=str(metadata.get("chunk_id", "")),
            platform=str(metadata.get("platform", "")),
            creator=metadata.get("creator") or None,
            text=doc.page_content[:900],
        )
        citations.append(citation)
        context_blocks.append(
            f"[Video {citation.video_id}, chunk {citation.chunk_id}, {citation.platform}] "
            f"{doc.page_content}"
        )

    return "\n\n".join(context_blocks), citations
