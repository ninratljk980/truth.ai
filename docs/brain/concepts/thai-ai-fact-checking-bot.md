---
id: thai-ai-fact-checking-bot
title: Thai AI Fact-Checking Bot
type: concept
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [line-bot, fact-check, thai]
links: ["[[line-webhook-and-flex-ui]]", "[[media-hosting-pipeline]]", "[[ai-fact-check-engine]]", "[[agent-reach-content-fetcher]]"]
---
# Thai AI Fact-Checking Bot

## 1. Core Vision & Problem Statement
`truth.ai` is a Thai-language LINE Messaging API bot designed to help users evaluate whether shared images (and eventually text/URLs) are AI-generated or contain misinformation, returning structured explanations in Thai via LINE Flex Messages.

## 2. Key Principles & Invariants
- **Thai-first output**: Both the AI evaluation fields (`short_description`, `short_clarification`) and the LINE Flex Message UI labels are presented in Thai.
- **Structured evaluation contract**: Image evaluations return a JSON object with `ai_generated_probability` (float in `[0.0, 1.0]`), `short_description` (non-null string), and `short_clarification` (non-null string).
- **Secrets via environment**: External credentials (`LINE_CHANNEL_ACCESS_TOKEN`, `LINE_CHANNEL_SECRET`, `OPENAI_API_KEY`, `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`) are loaded from `.env` via `python-dotenv` and excluded from Git via `.gitignore`.

## 3. Related Systems & Research
- Systems: [[line-webhook-and-flex-ui]], [[media-hosting-pipeline]], [[ai-fact-check-engine]]
- Research: (none yet)
