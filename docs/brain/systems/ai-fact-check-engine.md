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
depends_on: []
supersedes: []
links: ["[[line-webhook-and-flex-ui]]", "[[2026-12-10-initial-project-inspection-and-second-brain-setup]]"]
---
# AI Fact-Check Engine

## 1. System Overview & Boundaries
Implemented in `ai_module.py`, this subsystem wraps the OpenAI Python SDK configured against DeepSeek (`base_url="https://api.deepseek.com"`, `OPENAI_API_KEY`, model `"deepseek-flash"`) to analyze images (and planned text/URL inputs) and return structured Thai-language JSON verdicts.

## 2. Connected Concepts & Research
- Linked: [[2026-12-10-initial-project-inspection-and-second-brain-setup]]
- Concepts: [[thai-ai-fact-checking-bot]]
- Research: (none yet)

## 3. Components, Interfaces & Data Contracts
### 3.1 Public Interfaces / APIs
- `factcheck_image(image_path: str) -> dict`:
  - Reads `image_path` from disk, base64-encodes it, and sends a multimodal chat completion request (`model="deepseek-flash"`).
  - Prompts for strict JSON (no markdown) with fields:
    - `ai_generated_probability` (`float`)
    - `short_description` (`str`, Thai)
    - `short_clarification` (`str`, Thai)
  - Parses response via `json.loads(response.choices[0].message.content)`.
  - Note: Data URI currently uses `data:image/png;base64,...` even when passed a `.jpg` file.
- `factcheck_text(text: str)` (`# VERY WIP`):
  - Extracts URLs via `URLExtract().find_urls(text)`.
  - Currently incomplete/broken: still contains the image prompt referencing undefined `base64_image`, and leaves `response` unbound when `len(urls) == 0`.

### 3.2 Internal Data Flow
1. `factcheck_image` reads local image bytes -> base64 encodes -> sends prompt + `image_url` data URI to DeepSeek chat completions API.
2. Parses `response.choices[0].message.content` with `json.loads` and returns the dictionary to [[line-webhook-and-flex-ui]].

## 4. Dependencies & Downstream Consumers
- Depends On: `openai`, `python-dotenv`, `urlextract`, DeepSeek API (`https://api.deepseek.com`)
- Consumers: [[line-webhook-and-flex-ui]]
