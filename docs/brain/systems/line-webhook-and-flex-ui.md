---
id: line-webhook-and-flex-ui
title: LINE Webhook and Flex UI
type: system
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [flask, line-sdk, flex-message]
concepts: ["[[thai-ai-fact-checking-bot]]"]
research: []
depends_on: ["[[media-hosting-pipeline]]", "[[ai-fact-check-engine]]"]
supersedes: []
links: ["[[2026-12-10-initial-project-inspection-and-second-brain-setup]]", "[[2026-12-10-critical-bugs-fixed-and-unit-tests-added]]", "[[2026-12-10-reliability-config-validation-wsgi-and-expanded-tests]]"]
---
# LINE Webhook and Flex UI

## 1. System Overview & Boundaries
Implemented in `index.py`, this subsystem exposes the Flask HTTP webhook (`POST /callback` on `0.0.0.0:25990`), validates LINE signatures (`X-Line-Signature` via `WebhookHandler`), dispatches LINE `MessageEvent` payloads (`ImageMessageContent` and `TextMessageContent`), and formats Thai-language LINE `FlexMessage` replies.

## 2. Connected Concepts & Research
- Linked: [[2026-12-10-reliability-config-validation-wsgi-and-expanded-tests]]
- Linked: [[2026-12-10-critical-bugs-fixed-and-unit-tests-added]]
- Linked: [[2026-12-10-initial-project-inspection-and-second-brain-setup]]
- Concepts: [[thai-ai-fact-checking-bot]]
- Research: (none yet)

## 3. Components, Interfaces & Data Contracts
### 3.1 Public Interfaces / APIs
- `GET /health` (`health()`): Returns `({"status": "ok"}, 200)` for readiness/liveness probes.
- `POST /callback` (`callback()`): Checks `request.headers.get("X-Line-Signature")` (returns HTTP `400` if missing); passes body and signature to `handler.handle(body, signature)` and aborts with HTTP `400` on `InvalidSignatureError`.
- `validate_config()`: Checks `REQUIRED_ENV_VARS` (`LINE_CHANNEL_ACCESS_TOKEN`, `LINE_CHANNEL_SECRET`, `OPENAI_API_KEY`, `CLOUDINARY_*`) at startup and raises `RuntimeError` listing any missing keys.
- `generate_flex_message(data: dict, image_url: str) -> FlexMessage`:
  - Uses shared `_build_flex_message` helper with `ai_generated_probability`, `short_description`, `short_clarification`, and hero `image_url` (with hero tap action set to `image_url`).
  - Computes dynamic Thai verdict headline and hex color across three probability tiers (`>= 0.7` red, `>= 0.4` amber, `< 0.4` green).
- `generate_text_flex_message(data: dict) -> FlexMessage`:
  - Uses shared `_build_flex_message` helper without a hero image for `misinformation_probability`, `short_description`, and `short_clarification`.
- `handle_image_message(event)` (`ImageMessageContent`): Sends `ShowLoadingAnimationRequest` (when `user_id` is present), converts image to JPEG bytes in-memory, uploads to Cloudinary, calls `factcheck_image_bytes`, and replies with `FlexMessage` (or a Thai `TextMessage` fallback on error).
- `handle_message(event)` (`TextMessageContent`): Sends `ShowLoadingAnimationRequest` (when `user_id` is present), calls `factcheck_text(event.message.text)`, and replies with `generate_text_flex_message` (or a Thai `TextMessage` fallback on error).
- `on_follow(event)` (`FollowEvent`): Replies with a Thai `TextMessage(text=WELCOME_MESSAGE)` greeting introducing `truth.ai` image and text/link fact-checking when added as a friend (with a placeholder for an upcoming `FlexMessage`).
- Runtime entrypoint: Configurable `HOST`/`PORT` env vars (`0.0.0.0:25990` default), served with `waitress.serve` when available.

### 3.2 Internal Data Flow
1. LINE platform sends webhook `POST /callback`.
2. Signature presence and validity are verified; `WebhookHandler` routes to `handle_image_message` or `handle_message`.
3. Image messages flow through [[media-hosting-pipeline]] and [[ai-fact-check-engine]]; text messages flow directly to [[ai-fact-check-engine]].
4. Shared `_build_flex_message` formats the Thai Flex bubble and sends `ReplyMessageRequest`.

## 4. Dependencies & Downstream Consumers
- Depends On: [[media-hosting-pipeline]], [[ai-fact-check-engine]]
- Consumers: LINE Messaging API platform users
