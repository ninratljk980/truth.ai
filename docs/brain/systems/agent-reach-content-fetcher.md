---
id: agent-reach-content-fetcher
title: Agent Reach Content Fetcher
type: system
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [agent-reach, youtube, web-reader]
concepts: ["[[thai-ai-fact-checking-bot]]"]
research: []
depends_on: []
supersedes: []
links: ["[[ai-fact-check-engine]]", "[[2026-12-10-agent-reach-youtube-and-link-enrichment]]"]
---
# Agent Reach Content Fetcher

## 1. System Overview & Boundaries
Implemented in `reach_client.py`, this subsystem integrates `Panniantong/Agent-Reach` (`v1.6.1`) to fetch readable metadata, page content, and YouTube transcripts for URLs extracted from user messages. It operates fail-open so network or upstream extraction errors degrade gracefully to plain text fact-checking.

## 2. Connected Concepts & Research
- Linked: [[2026-12-10-agent-reach-youtube-and-link-enrichment]]
- Concepts: [[thai-ai-fact-checking-bot]]
- Research: (none yet)

## 3. Components, Interfaces & Data Contracts
### 3.1 Public Interfaces / APIs
- `fetch_url_context(url: str) -> dict | None`: Fetches normalized context for a single `http(s)` URL, returning `{url, channel, title, author, published_at, text, transcript}` (with text/transcript truncated to `MAX_URL_CONTEXT_CHARS = 4000`).
- `fetch_urls_context(urls: list[str], max_urls: int = 3) -> list[dict]`: Deduplicates URLs and fetches up to `max_urls` contexts.
- Environment toggles:
  - `AGENT_REACH_ENABLED` (default `true`)
  - `AGENT_REACH_TIMEOUT_SECONDS` (default `15.0`)
  - `AGENT_REACH_SUBTITLE_LANGS` (default `th,th-orig,en,en-orig`)

### 3.2 Internal Data Flow
1. Attempt in-process invocation via `agent_reach.channels.get_all_channels()` and `agent_reach.runtime.dispatch.run_action(..., "read", ...)`.
2. If `agent_reach` is not importable in-process, fall back to `agent-reach read <url>` CLI subprocess JSON output.
3. For YouTube URLs (`youtube.com` / `youtu.be`), additionally invoke `youtube subtitle` to capture Thai/English captions alongside video title, channel, and description.

## 4. Dependencies & Downstream Consumers
- Depends On: `Panniantong/Agent-Reach` (`agent_reach` Python package or `agent-reach` CLI, `yt-dlp`)
- Consumers: [[ai-fact-check-engine]]
