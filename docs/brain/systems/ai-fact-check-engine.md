---
id: ai-fact-check-engine
title: AI Fact-Check Engine
type: system
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [deepseek, openai-sdk, vision]
concepts: ["[[thai-ai-fact-checking-bot]]"]
research: []
depends_on: ["[[agent-reach-content-fetcher]]"]
supersedes: []
links: ["[[line-webhook-and-flex-ui]]", "[[2026-12-10-initial-project-inspection-and-second-brain-setup]]", "[[2026-12-10-critical-bugs-fixed-and-unit-tests-added]]", "[[2026-12-10-reliability-config-validation-wsgi-and-expanded-tests]]", "[[2026-12-10-agent-reach-youtube-and-link-enrichment]]", "[[2026-12-10-reach-cache-cooldown-and-prompt-calibration]]"]
---
# AI Fact-Check Engine

## 1. System Overview & Boundaries
Implemented in `ai_module.py`, this subsystem wraps the OpenAI Python SDK configured against DeepSeek (`base_url="https://api.deepseek.com"`, `OPENAI_API_KEY`, model `"deepseek-flash"`) to analyze images (and planned text/URL inputs) and return structured Thai-language JSON verdicts.

## 2. Connected Concepts & Research
- Linked: [[2026-12-10-reach-cache-cooldown-and-prompt-calibration]]
- Linked: [[2026-12-10-agent-reach-youtube-and-link-enrichment]]
- Linked: [[2026-12-10-reliability-config-validation-wsgi-and-expanded-tests]]
- Linked: [[2026-12-10-critical-bugs-fixed-and-unit-tests-added]]
- Linked: [[2026-12-10-initial-project-inspection-and-second-brain-setup]]
- Concepts: [[thai-ai-fact-checking-bot]]
- Research: (none yet)

## 3. Components, Interfaces & Data Contracts
### 3.1 Public Interfaces / APIs
- `factcheck_image_bytes(image_bytes: bytes, mime_type: str | None = None, image_path: str = "") -> dict`:
  - Validates non-empty `image_bytes`, resolves MIME type from magic bytes (`_detect_image_mime_type`, fallback `mimetypes`), base64-encodes it, and sends a multimodal chat completion request (`model="deepseek-flash"`).
  - Returns validated dict with:
    - `ai_generated_probability` (`float`, clamped to `[0.0, 1.0]`)
    - `short_description` (`str`, Thai)
    - `short_clarification` (`str`, Thai)
- `factcheck_image(image_path: str) -> dict`: Reads an image file from disk and delegates to `factcheck_image_bytes`.
- `factcheck_text(text: str) -> dict`:
  - Validates non-empty input, extracts URLs via `URLExtract().find_urls(text)`, enriches up to 3 URLs via [[agent-reach-content-fetcher]] (`fetch_urls_context`), and sends a calibrated text + link/video fact-check prompt (`model="deepseek-flash"`):
    - `0.00–0.39`: Factually accurate, well-supported, or non-deceptive demo/educational warning.
    - `0.40–0.69`: Unverified rumor, ambiguous claim lacking sources, or bare link/video with unavailable transcript/content.
    - `0.70–1.00`: Demonstrably false claim, known hoax, or financial/impersonation scam.
  - Instructs natural Thai-only prose (no stray English words mixed into Thai sentences unless proper nouns/acronyms).
  - Returns validated dict with:
    - `misinformation_probability` (`float`, clamped to `[0.0, 1.0]`)
    - `short_description` (`str`, Thai)
    - `short_clarification` (`str`, Thai)
- `_format_url_contexts(contexts: list[dict]) -> str`: Formats fetched URL metadata and YouTube transcripts into the DeepSeek prompt, explicitly marking YouTube entries without captions as `Transcript: (unavailable - judge cautiously from metadata only)`.
- `_parse_factcheck_response(raw_content: str, probability_key: str) -> dict`: Strips optional markdown code fences, parses JSON, clamps probability, and enforces non-empty description/clarification fields.
- `_get_client()` / `_get_timeout_seconds()`: Lazily initializes `OpenAI(api_key=..., base_url="https://api.deepseek.com", timeout=...)` using `OPENAI_API_KEY` and `DEEPSEEK_TIMEOUT_SECONDS` (default `25.0`).

### 3.2 Internal Data Flow
1. `factcheck_image` / `factcheck_text` builds prompt (and `image_url` data URI for images) and calls `_request_json_completion`.
2. `_parse_factcheck_response` cleans, validates, and returns the structured Thai dict to [[line-webhook-and-flex-ui]].

## 4. Dependencies & Downstream Consumers
- Depends On: [[agent-reach-content-fetcher]], `openai`, `python-dotenv`, `urlextract`, DeepSeek API (`https://api.deepseek.com`)
- Consumers: [[line-webhook-and-flex-ui]]
