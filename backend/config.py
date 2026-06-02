import os
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env", override=True)


class Settings:
    cors_origins = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        ).split(",")
        if origin.strip()
    ]
    chroma_path = os.getenv("CHROMA_PATH", str(Path(__file__).resolve().parent / "chroma_video_db"))
    media_cache_dir = os.getenv("MEDIA_CACHE_DIR", str(Path(__file__).resolve().parent / "media_cache"))
    embedding_model = os.getenv("EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-8B")
    embedding_backend = os.getenv("EMBEDDING_BACKEND", "local_hash")
    hash_embedding_dimensions = int(os.getenv("HASH_EMBEDDING_DIMENSIONS", "768"))
    cerebras_model = os.getenv("CEREBRAS_MODEL") or os.getenv("LLM_MODEL", "gpt-oss-120b")
    whisper_model = os.getenv("WHISPER_MODEL", "base")
    enable_whisper_fallback = os.getenv("ENABLE_WHISPER_FALLBACK", "false").lower() == "true"
    extraction_timeout_seconds = int(os.getenv("EXTRACTION_TIMEOUT_SECONDS", "45"))
    ytdlp_socket_timeout_seconds = int(os.getenv("YTDLP_SOCKET_TIMEOUT_SECONDS", "15"))
    ytdlp_proxy = os.getenv("YTDLP_PROXY")
    ytdlp_cookies_file = os.getenv("YTDLP_COOKIES_FILE")
    ytdlp_cookies_from_browser = os.getenv("YTDLP_COOKIES_FROM_BROWSER")
    ytdlp_sleep_interval_seconds = float(os.getenv("YTDLP_SLEEP_INTERVAL_SECONDS", "1.5"))
    ytdlp_user_agent = os.getenv(
        "YTDLP_USER_AGENT",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    )
    ytdlp_youtube_player_clients = [
        client.strip()
        for client in os.getenv("YTDLP_YOUTUBE_PLAYER_CLIENTS", "android,web").split(",")
        if client.strip()
    ]
    chunk_size = int(os.getenv("CHUNK_SIZE", "950"))
    chunk_overlap = int(os.getenv("CHUNK_OVERLAP", "140"))
    retrieval_k = int(os.getenv("RETRIEVAL_K", "8"))
    cerebras_api_key = os.getenv("CEREBRAS_API_KEY")


settings = Settings()
