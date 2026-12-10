---
id: 2026-12-10-initial-project-inspection-and-second-brain-setup
title: Initial Project Inspection and Second Brain Setup
type: progression
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [onboarding, audit]
systems: ["[[line-webhook-and-flex-ui]]", "[[media-hosting-pipeline]]", "[[ai-fact-check-engine]]"]
milestones: []
---
# Initial Project Inspection and Second Brain Setup

## 1. Progress Summary
Initialized the `docs/brain/` Project Management Second Brain and documented the baseline architecture of `truth.ai` from `index.py`, `ai_module.py`, and `requirements.txt`.

## 2. Impacted Systems & Architecture Changes
- System updates: Documented [[line-webhook-and-flex-ui]], [[media-hosting-pipeline]], and [[ai-fact-check-engine]], plus concept [[thai-ai-fact-checking-bot]].
- New capabilities: Initialized `docs/brain/` knowledge graph and `MOC.md`.

## 3. Next Steps & Open Items
- [ ] Fix `handle_message` in `index.py` (currently passes 1 `str` argument to `generate_flex_message(data, image_url)`).
- [ ] Implement `factcheck_text(text)` in `ai_module.py` (remove `base64_image` leftover, handle empty URL lists, and fetch/analyze text or URL content).
- [ ] Derive Flex header verdict dynamically from `ai_generated_probability` in `generate_flex_message` (`index.py` line 72).
- [ ] Wrap `{event.message.id}.jpg` creation/cleanup in `try/finally` (or process in-memory), convert non-RGB images before saving JPEG, and align MIME type in `factcheck_image`.
- [ ] Add defensive JSON parsing around `response.choices[0].message.content` and add automated tests.
