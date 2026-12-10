---
id: 2026-12-10-critical-bugs-fixed-and-unit-tests-added
title: Critical Bugs Fixed and Unit Tests Added
type: progression
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [bugfix, testing]
systems: ["[[ai-fact-check-engine]]", "[[line-webhook-and-flex-ui]]", "[[media-hosting-pipeline]]"]
milestones: []
---
# Critical Bugs Fixed and Unit Tests Added

## 1. Progress Summary
Resolved critical runtime bugs across `ai_module.py` and `index.py`, added defensive error handling and temp-file cleanup, and verified behavior with 9 unit tests in `tests/test_truth_ai.py` (with third-party SDKs mocked in the stdlib-only local Python environment).

## 2. Impacted Systems & Architecture Changes
- System updates:
  - [[ai-fact-check-engine]]: Implemented `factcheck_text`, fixed JPEG/PNG/GIF/WebP MIME detection, added `_parse_factcheck_response` fence stripping/clamping, and lazy `_get_client()` initialization.
  - [[line-webhook-and-flex-ui]]: Wired `handle_message` to `factcheck_text` + `generate_text_flex_message`, shared `_build_flex_message`, dynamic probability verdict tiers/colors, hero URI fix, safe `X-Line-Signature` check, and Thai error fallbacks.
  - [[media-hosting-pipeline]]: Added `RGBA -> RGB` conversion before JPEG export and `tempfile` + `try/finally` cleanup.
- New capabilities: Added `tests/test_truth_ai.py` unit test suite (9 passing tests).

## 3. Next Steps & Open Items
- [ ] Run end-to-end integration test in a virtualenv with `requirements.txt` installed and real `.env` credentials.
- [ ] Add `.env.example`, pin dependency versions in `requirements.txt`, and configure a WSGI server (`gunicorn`/`waitress`) for production.
