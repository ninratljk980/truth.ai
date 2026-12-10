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
links: ["[[2026-12-10-initial-project-inspection-and-second-brain-setup]]"]
---
# LINE Webhook and Flex UI

## 1. System Overview & Boundaries
Implemented in `index.py`, this subsystem exposes the Flask HTTP webhook (`POST /callback` on `0.0.0.0:25990`), validates LINE signatures (`X-Line-Signature` via `WebhookHandler`), dispatches LINE `MessageEvent` payloads (`ImageMessageContent` and `TextMessageContent`), and formats Thai-language LINE `FlexMessage` replies.

## 2. Connected Concepts & Research
- Linked: [[2026-12-10-initial-project-inspection-and-second-brain-setup]]
- Concepts: [[thai-ai-fact-checking-bot]]
- Research: (none yet)

## 3. Components, Interfaces & Data Contracts
### 3.1 Public Interfaces / APIs
- `POST /callback` (`callback()`): Reads `X-Line-Signature` header and request body; passes to `handler.handle(body, signature)` and aborts with HTTP `400` on `InvalidSignatureError`.
- `generate_flex_message(data, image_url) -> FlexMessage`:
  - Expects `data` dict containing `ai_generated_probability` (number), `short_description` (str), and `short_clarification` (str), plus `image_url` (str) for the Flex hero image.
  - Note: Header text `"ภาพนี้ไม่ใช่ภาพจาก AI"` is currently hardcoded (`# to do: change text based on probability`).
- `handle_image_message(event)` (`ImageMessageContent`): Sends `ShowLoadingAnimationRequest`, orchestrates media download/hosting and fact-checking, and replies with `FlexMessage`.
- `handle_message(event)` (`TextMessageContent`): Currently broken/incomplete — calls `generate_flex_message(event.message.text)` with 1 string argument instead of `(data, image_url)`.

### 3.2 Internal Data Flow
1. LINE platform sends webhook `POST /callback`.
2. Signature is verified; `WebhookHandler` routes to `handle_image_message` or `handle_message`.
3. For images: triggers loading animation -> delegates download/upload to [[media-hosting-pipeline]] -> delegates analysis to [[ai-fact-check-engine]] -> builds Flex bubble -> sends `ReplyMessageRequest`.

## 4. Dependencies & Downstream Consumers
- Depends On: [[media-hosting-pipeline]], [[ai-fact-check-engine]]
- Consumers: LINE Messaging API platform users
