---
id: 2026-12-10-factcheck-search-tools
title: On-Demand Web and YouTube Search Tools for Fact-Checking
type: progression
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [agent-reach, search, tool-calling, deepseek, fact-check]
systems: ["[[agent-reach-content-fetcher]]", "[[ai-fact-check-engine]]"]
milestones: []
---
# On-Demand Web and YouTube Search Tools for Fact-Checking

## 1. Progress Summary
Added Agent Reach search capabilities and wired OpenAI-compatible function calling (`search_web`, `search_youtube`, `read_url`) into the DeepSeek fact-checking loop so both text claims and image claims can search external sources when verification is needed.

## 2. Impacted Systems & Architecture Changes
- [[agent-reach-content-fetcher]] (`reach_client.py`):
  - Added `search_reach`, `search_web`, and `search_youtube` backed by Agent Reach in-process dispatch with CLI fallback (`agent-reach <channel> search`).
  - Added shared bounded TTL caching (`_URL_CACHE` and `_SEARCH_CACHE`) and per-channel `RATE_LIMITED` cooldown enforcement.
- [[ai-fact-check-engine]] (`ai_module.py`):
  - Added `FACTCHECK_SYSTEM_PROMPT` / `_build_system_prompt` establishing the friendly **แมวดูAI** Thai persona, clean Thai prose rules, answer structure, and explicit tool-selection guidance (`search_web` vs. `search_youtube` vs. `read_url`, plus when not to call tools).
  - Added `_FACTCHECK_TOOLS` (`search_web`, `search_youtube`, `read_url`), `_execute_tool_call`, and a bounded multi-turn tool loop in `_request_json_completion` controlled by `FACTCHECK_SEARCH_ENABLED` (default `true`) and `FACTCHECK_MAX_TOOL_ROUNDS` (default `3`).
  - Updated text and image fact-check prompts to allow on-demand tool usage when claims require external verification.
- Updated `.env.example`, `README.md`, and expanded `tests/test_truth_ai.py` to 29 passing unit tests.

## 3. Next Steps & Open Items
- [ ] Configure `.env` with `OPENAI_API_KEY`, LINE Messaging API, and Cloudinary credentials and verify live tool-calling fact-checks end-to-end.
