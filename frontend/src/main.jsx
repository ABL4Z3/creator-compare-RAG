import React, { useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  MessageSquareText,
  Play,
  Send,
  Sparkles,
} from "lucide-react";
import "./styles.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const ANALYZE_TIMEOUT_MS = 180000;

const suggestedPrompts = [
  "Why did Video A get more engagement than Video B?",
  "What's the engagement rate of each?",
  "Compare the hooks in the first 5 seconds.",
  "Who's the creator of Video B and what's their follower count?",
  "Suggest improvements for B based on what worked in A.",
];

function formatNumber(value) {
  if (value === null || value === undefined) return "Unavailable";
  return new Intl.NumberFormat("en", { notation: value > 9999 ? "compact" : "standard" }).format(value);
}

function formatRate(value) {
  if (value === null || value === undefined) return "Unavailable";
  return `${value.toFixed(3)}%`;
}

function videoLabel(video) {
  return video.video_id === "A" ? "Video A" : "Video B";
}

async function readSse(response, handlers) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const raw of events) {
      const eventLine = raw.split("\n").find((line) => line.startsWith("event:"));
      const dataLine = raw.split("\n").find((line) => line.startsWith("data:"));
      if (!eventLine || !dataLine) continue;
      const event = eventLine.replace("event:", "").trim();
      const data = JSON.parse(dataLine.replace("data:", "").trim());
      handlers[event]?.(data);
    }
  }
}

function App() {
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [instagramUrl, setInstagramUrl] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [videos, setVideos] = useState([]);
  const [messages, setMessages] = useState([]);
  const [citations, setCitations] = useState([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("idle");
  const [notice, setNotice] = useState("");

  const allWarnings = useMemo(() => videos.flatMap((video) => video.warnings || []), [videos]);

  async function analyzeVideos(event) {
    event.preventDefault();
    setStatus("ingesting");
    setNotice("Analyzing public metadata and transcripts. First run can take a bit while models initialize.");
    setMessages([]);
    setCitations([]);
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), ANALYZE_TIMEOUT_MS);

    try {
      const response = await fetch(`${API_BASE}/ingest`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({ video_a_url: youtubeUrl, video_b_url: instagramUrl }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Ingestion failed");
      setSessionId(data.session_id);
      setVideos(data.videos || []);
      setNotice(`Indexed ${data.chunk_count} transcript chunks.`);
      setStatus("ready");
    } catch (error) {
      setStatus("idle");
      setNotice(
        error.name === "AbortError"
          ? "Analyze took more than 3 minutes. Try a shorter/public video, or disable slow fallbacks in .env."
          : error.message
      );
    } finally {
      window.clearTimeout(timeoutId);
    }
  }

  async function sendMessage(text = query) {
    const clean = text.trim();
    if (!clean || !sessionId) return;

    const userMessage = { role: "user", content: clean };
    const assistantMessage = { role: "assistant", content: "", streaming: true };
    setMessages((current) => [...current, userMessage, assistantMessage]);
    setQuery("");
    setStatus("chatting");

    try {
      const response = await fetch(`${API_BASE}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, query: clean }),
      });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || "Chat failed");
      }

      await readSse(response, {
        citations: (data) => setCitations(data),
        token: (data) => {
          setMessages((current) => {
            const copy = [...current];
            const last = copy[copy.length - 1];
            copy[copy.length - 1] = { ...last, content: last.content + data.text };
            return copy;
          });
        },
        done: () => {
          setMessages((current) => {
            const copy = [...current];
            const last = copy[copy.length - 1];
            copy[copy.length - 1] = { ...last, streaming: false };
            return copy;
          });
          setStatus("ready");
        },
        error: (data) => {
          throw new Error(data.message);
        },
      });
    } catch (error) {
      setMessages((current) => {
        const copy = [...current];
        copy[copy.length - 1] = { role: "assistant", content: error.message, error: true };
        return copy;
      });
      setStatus("ready");
    }
  }

  return (
    <main className="shell">
      <section className="topbar">
        <div>
          <p className="eyebrow">Creatorjoy technical screen</p>
          <h1>Creator Compare RAG</h1>
        </div>
        <div className={`system-state ${status}`}>
          {status === "ready" ? <CheckCircle2 size={18} /> : <Sparkles size={18} />}
          <span>{status === "idle" ? "Waiting" : status === "ingesting" ? "Analyzing" : status === "chatting" ? "Streaming" : "Ready"}</span>
        </div>
      </section>

      <form className="url-strip" onSubmit={analyzeVideos}>
        <label>
          <span>YouTube URL</span>
          <input value={youtubeUrl} onChange={(event) => setYoutubeUrl(event.target.value)} placeholder="https://www.youtube.com/watch?v=..." />
        </label>
        <label>
          <span>Instagram Reel URL</span>
          <input value={instagramUrl} onChange={(event) => setInstagramUrl(event.target.value)} placeholder="https://www.instagram.com/reel/..." />
        </label>
        <button disabled={status === "ingesting"} type="submit">
          <Play size={18} />
          Analyze
        </button>
      </form>

      {notice && (
        <div className={`notice ${status === "idle" ? "bad" : ""}`}>
          <AlertTriangle size={17} />
          <span>{notice}</span>
        </div>
      )}

      <section className="workspace">
        <div className="video-grid">
          {["A", "B"].map((id) => {
            const video = videos.find((item) => item.video_id === id);
            return <VideoCard key={id} video={video} id={id} />;
          })}
        </div>

        <section className="chat-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">RAG chat</p>
              <h2>Ask the comparison layer</h2>
            </div>
            <MessageSquareText size={22} />
          </div>

          <div className="prompt-row">
            {suggestedPrompts.map((prompt) => (
              <button key={prompt} type="button" disabled={!sessionId || status === "chatting"} onClick={() => sendMessage(prompt)}>
                {prompt}
              </button>
            ))}
          </div>

          <div className="messages">
            {messages.length === 0 && (
              <div className="empty-chat">
                <BarChart3 size={28} />
                <span>Analyze two videos, then ask about hooks, engagement, creator context, or improvements.</span>
              </div>
            )}
            {messages.map((message, index) => (
              <article key={`${message.role}-${index}`} className={`message ${message.role} ${message.error ? "error" : ""}`}>
                <p>{message.content || (message.streaming ? "Thinking..." : "")}</p>
              </article>
            ))}
          </div>

          <div className="composer">
            <input
              value={query}
              disabled={!sessionId || status === "chatting"}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") sendMessage();
              }}
              placeholder={sessionId ? "Ask a follow-up..." : "Analyze videos first"}
            />
            <button type="button" disabled={!sessionId || status === "chatting"} onClick={() => sendMessage()}>
              <Send size={18} />
            </button>
          </div>
        </section>
      </section>

      <section className="evidence">
        <div>
          <p className="eyebrow">Sources</p>
          <h2>Cited chunks</h2>
        </div>
        <div className="citation-list">
          {citations.length === 0 ? (
            <p className="muted">Citations appear after the first chat response.</p>
          ) : (
            citations.map((citation) => (
              <article key={`${citation.video_id}-${citation.chunk_id}`}>
                <strong>
                  Video {citation.video_id}, chunk {citation.chunk_id}
                </strong>
                <p>{citation.text}</p>
              </article>
            ))
          )}
        </div>
      </section>

      {allWarnings.length > 0 && (
        <section className="warnings">
          <p className="eyebrow">Extraction warnings</p>
          {allWarnings.map((warning, index) => (
            <p key={`${warning}-${index}`}>{warning}</p>
          ))}
        </section>
      )}
    </main>
  );
}

function VideoCard({ video, id }) {
  if (!video) {
    return (
      <article className="video-card empty">
        <p className="eyebrow">Video {id}</p>
        <h2>{id === "A" ? "YouTube" : "Instagram Reel"}</h2>
        <span>Pending analysis</span>
      </article>
    );
  }

  return (
    <article className="video-card">
      <div className="card-head">
        <div>
          <p className="eyebrow">{videoLabel(video)}</p>
          <h2>{video.title || `${video.platform} video`}</h2>
        </div>
        <span className="platform">{video.platform}</span>
      </div>
      <div className="creator-line">
        <span>{video.creator || "Creator unavailable"}</span>
        <span>{formatNumber(video.follower_count)} followers</span>
      </div>
      <dl className="metric-grid">
        <div>
          <dt>Views</dt>
          <dd>{formatNumber(video.views)}</dd>
        </div>
        <div>
          <dt>Likes</dt>
          <dd>{formatNumber(video.likes)}</dd>
        </div>
        <div>
          <dt>Comments</dt>
          <dd>{formatNumber(video.comments)}</dd>
        </div>
        <div>
          <dt>Engagement</dt>
          <dd>{formatRate(video.engagement_rate)}</dd>
        </div>
      </dl>
      <div className="meta-row">
        <span>{video.upload_date || "Upload date unavailable"}</span>
        <span>{video.duration ? `${Math.round(video.duration)}s` : "Duration unavailable"}</span>
        <span>{video.transcript_status}</span>
      </div>
      <div className="tag-row">
        {(video.hashtags || []).slice(0, 6).map((tag) => (
          <span key={tag}>{tag}</span>
        ))}
      </div>
      {video.transcript_preview && <p className="preview">{video.transcript_preview}</p>}
    </article>
  );
}

createRoot(document.getElementById("root")).render(<App />);
