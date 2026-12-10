---
id: 2026-12-10-reach-cache-cooldown-and-prompt-calibration
title: Reach Cache, Cooldowns, and Fact-Check Prompt Calibration
type: progression
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [agent-reach, caching, rate-limit, prompt-calibration]
systems: ["[[agent-reach-content-fetcher]]", "[[ai-fact-check-engine]]"]
milestones: []
---
# Reach Cache, Cooldowns, and Fact-Check Prompt Calibration

## 1. Progress Summary
Hardened URL fetching in `reach_client.py` and calibrated Thai fact-checking prompts in `ai_module.py` based on live testing findings.

## 2. Impacted Systems & Architecture Changes
- [[agent-reach-content-fetcher]] (`reach_client.py`):
  - Added thread-safe bounded TTL caching (`AGENT_REACH_CACHE_TTL_SECONDS`, default `300.0`, `MAX_CACHE_ENTRIES = 128`) and `clear_cache()`.
  - Added per-channel `RATE_LIMITED` cooldown tracking so a rate-limited channel (e.g., `youtube`) pauses cleanly without blocking unrelated channels (e.g., `web`).
- [[ai-fact-check-engine]] (`ai_module.py`):
  - Added explicit `misinformation_probability` calibration bands (`0.00–0.39` factual/demo, `0.40–0.69` unverified rumor/missing context, `0.70–1.00` confirmed false/hoax/scam).
  - Explicitly annotated YouTube contexts lacking captions with `Transcript: (unavailable - judge cautiously from metadata only)`.
  - Added strict Thai-only prose guidance for `short_description` and `short_clarification`.
- Expanded `tests/test_truth_ai.py` to 23 passing unit tests and verified live rumor calibration (`0.5`), Thai prose hygiene, and URL cache hits (`3.99s` -> `0.000011s`).

## 3. Next Steps & Open Items
- [ ] Configure `.env` with LINE Messaging API and Cloudinary credentials and verify live webhook + image upload end-to-end.
