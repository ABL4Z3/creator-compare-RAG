# Creator Compare RAG

Creator Compare RAG is a small full-stack product demo for the Creatorjoy screening assignment. It accepts one YouTube URL and one Instagram Reel URL, pulls public transcript and performance signals, embeds the transcripts into Chroma, and lets a creator ask streamed, cited follow-up questions about what worked and what should change.

This started as a PDF RAG chatbot. I rewired it into the actual task surface instead of stretching the document-upload flow into something it was not.

## What It Does

- Ingests two mandatory videos: Video A is YouTube, Video B is Instagram Reel.
- Extracts transcript and metadata where platforms expose it: views, likes, comments, creator, follower count, hashtags, upload date, and duration.
- Computes engagement rate as `(likes + comments) / views * 100`.
- Splits transcripts with LangChain and stores chunks in Chroma with `video_id` metadata.
- Streams Cerebras chat responses and asks the model to cite chunks inline as `[Video A, chunk 2]`.
- Keeps short in-memory chat history per session so follow-up questions have context.
- Provides a React workspace with side-by-side video cards, suggested prompts, chat, citations, and extraction warnings.

## Stack

- Frontend: Vite + React
- Backend: FastAPI
- Orchestration: LangChain document splitting and retrieval
- Embeddings: fast local hash embeddings by default, with `Qwen/Qwen3-Embedding-8B` available through `sentence-transformers`
- Vector DB: ChromaDB
- Chat model: Cerebras `gpt-oss-120b`
- Video/transcript extraction: `yt-dlp`, `youtube-transcript-api`, optional Playwright scrape, optional Whisper fallback through `faster-whisper`

## Setup

Create `.env` from the example:

```bash
copy .env.example .env
```

Set at least:

```env
CEREBRAS_API_KEY=your_key
```

For a fast local demo, keep:

```env
EMBEDDING_BACKEND=local_hash
```

To use the requested Qwen embedding model instead, set:

```env
EMBEDDING_BACKEND=huggingface
EMBEDDING_MODEL=Qwen/Qwen3-Embedding-8B
```

The 8B embedding model is large. First load can take a long time and may feel like Analyze is stuck on a normal laptop.

Backend:

```bash
cd backend
python -m venv myenv
myenv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev -- --port 5173
```

Open `http://localhost:5173`.

Docker:

```bash
docker-compose up --build
```

## API

`POST /ingest`

```json
{
  "video_a_url": "https://www.youtube.com/watch?v=...",
  "video_b_url": "https://www.instagram.com/reel/..."
}
```

Returns session id, normalized metadata, transcript status, warning list, and number of indexed chunks.

`POST /chat/stream`

```json
{
  "session_id": "returned-by-ingest",
  "query": "Compare the hooks in the first 5 seconds."
}
```

Streams Server-Sent Events:

- `citations`: retrieved chunks
- `token`: answer text chunks
- `done`: final answer and citations
- `error`: runtime issue

## Platform Notes

YouTube is usually the stable side of this demo. `yt-dlp` exposes most metadata, and `youtube-transcript-api` often finds captions quickly.

If YouTube says `Sign in to confirm you're not a bot` or `current session has been rate-limited`, use cookies from a real browser session:

```env
YTDLP_COOKIES_FROM_BROWSER=chrome
```

If Chrome cookie extraction is locked by the browser, export cookies to a Netscape-format text file and set:

```env
YTDLP_COOKIES_FILE=C:\path\to\youtube-cookies.txt
```

On Windows this file-based option is more reliable than `YTDLP_COOKIES_FROM_BROWSER`, because Chrome/Edge cookie databases are often locked or DPAPI-protected.

If your network/IP is temporarily rate-limited, wait for the window to clear or set a working proxy:

```env
YTDLP_PROXY=http://user:pass@host:port
```

Instagram is less predictable. Public pages can hide likes, comments, views, followers, upload date, and duration depending on login state, region, and recent platform changes. The app reports missing fields as warnings instead of inventing values. For production I would use the official Instagram Graph API for owned/authorized accounts and keep scraping only as a best-effort public fallback.

Whisper fallback is intentionally last. It is reliable for transcript coverage but costs more latency and CPU than captions. For the fastest screening demo, `ENABLE_WHISPER_FALLBACK=false` by default; switch it to `true` when you need audio transcription for videos without captions.

## Cost and Scaling Notes

For 1,000 creators per day, the expensive parts are not Chroma or FastAPI. They are video fetching, transcription, and LLM calls.

The lowest-cost high-quality path:

- Prefer platform captions before Whisper.
- Cache extraction results by canonical URL and video id.
- Store transcript chunks once and reuse embeddings across sessions.
- Keep the production embedding model local or behind a shared embedding service instead of embedding per request. The repo defaults to local hash embeddings so the screening demo starts quickly; switch to Qwen for the quality pass.
- Stream Cerebras responses for perceived speed, but cap retrieval context to the top few chunks.
- Move session memory from process memory to Redis or Postgres before deploying more than one backend worker.
- Use a queue for ingestion so slow Instagram/Whisper work does not block API workers.

Chroma is fine for a demo and small internal tools. At higher concurrency or multi-tenant scale, I would move to Qdrant or pgvector with durable per-creator namespaces and explicit retention rules.

## Loom Demo Checklist

1. Start backend and frontend from a clean terminal.
2. Paste one real YouTube URL and one public Instagram Reel URL.
3. Show the side-by-side metadata cards and engagement rates.
4. Ask the five assignment prompts.
5. Open the citation section and point to video/chunk references.
6. Ask a follow-up question to demonstrate memory.
7. Explain the Instagram limitations and the scale/cost strategy above.

## Submission Format

Project URL:

Project Description:

Loom URL:

Github repo:
