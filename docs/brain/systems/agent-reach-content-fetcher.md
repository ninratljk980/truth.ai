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
links: ["[[ai-fact-check-engine]]", "[[2026-12-10-agent-reach-youtube-and-link-enrichment]]", "[[2026-12-10-reach-cache-cooldown-and-prompt-calibration]]"]
---
# Agent Reach Content Fetcher

## 1. System Overview & Boundaries
Implemented in `reach_client.py`, this subsystem integrates `Panniantong/Agent-Reach` (`v1.6.1`) to fetch readable metadata, page content, and YouTube transcripts for URLs extracted from user messages. It operates fail-open so network or upstream extraction errors degrade gracefully to plain text fact-checking.

## 2. Connected Concepts & Research
- Linked: [[2026-12-10-reach-cache-cooldown-and-prompt-calibration]]
- Linked: [[2026-12-10-agent-reach-youtube-and-link-enrichment]]
- Concepts: [[thai-ai-fact-checking-bot]]
- Research: (none yet)

## 3. Components, Interfaces & Data Contracts
### 3.1 Public Interfaces / APIs
- `fetch_url_context(url: str) -> dict | None`: Fetches normalized context for a single `http(s)` URL, returning `{url, channel, title, author, published_at, text, transcript}` (with text/transcript truncated to `MAX_URL_CONTEXT_CHARS = 4000`). Uses a thread-safe bounded in-memory TTL cache (`MAX_CACHE_ENTRIES = 128`) and respects per-channel `RATE_LIMITED` cooldowns.
- `fetch_urls_context(urls: list[str], max_urls: int = 3) -> list[dict]`: Deduplicates URLs and fetches up to `max_urls` contexts.
- `search_reach(query: str, channel: str = "web", limit: int = 5) -> list[dict]`: Searches a search-capable Agent Reach channel (in-process `run_action(..., "search", ...)` with `agent-reach <channel> search` CLI fallback), normalizing up to `MAX_SEARCH_LIMIT = 10` items with `MAX_SEARCH_ITEM_CHARS = 1500`, bounded TTL search caching, and per-channel `RATE_LIMITED` cooldowns.
- `search_web(query: str, limit: int = 5) -> list[dict]` and `search_youtube(query: str, limit: int = 3) -> list[dict]`: Convenience search wrappers for `web` (Exa) and `youtube` (`yt-dlp`).
- `clear_cache() -> None`: Clears the in-memory URL/search caches and per-channel rate-limit cooldown state.
- Environment toggles:
  - `AGENT_REACH_ENABLED` (default `true`)
  - `AGENT_REACH_TIMEOUT_SECONDS` (default `15.0`)
  - `AGENT_REACH_SUBTITLE_LANGS` (default `th,th-orig,en,en-orig`)
  - `AGENT_REACH_CACHE_TTL_SECONDS` (default `300.0`; `0` disables caching)

### 3.2 Internal Data Flow
1. Check `AGENT_REACH_ENABLED`, `http(s)://` scheme, in-memory TTL cache, and per-channel rate-limit cooldown before invoking Agent Reach.
2. Attempt in-process invocation via `agent_reach.channels.get_all_channels()` and `agent_reach.runtime.dispatch.run_action(..., "read", ...)`.
3. If `agent_reach` is not importable in-process, fall back to `agent-reach read <url>` CLI subprocess JSON output.
4. For YouTube URLs (`youtube.com` / `youtu.be`), additionally invoke `youtube subtitle` (when not in cooldown) to capture Thai/English captions alongside video title, channel, and description.
5. On `RATE_LIMITED` error envelopes, parse `retry_after_seconds` or hint duration and pause that channel temporarily without blocking other channels (e.g., `web`).

## 4. Dependencies & Downstream Consumers
- Depends On: `Panniantong/Agent-Reach` (`agent_reach` Python package or `agent-reach` CLI, `yt-dlp`)
- Consumers: [[ai-fact-check-engine]]
