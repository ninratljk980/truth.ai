---
id: media-hosting-pipeline
title: Media Hosting Pipeline
type: system
status: active
created: 2026-12-10
updated: 2026-12-10
tags: [pillow, cloudinary, images]
concepts: ["[[thai-ai-fact-checking-bot]]"]
research: []
depends_on: []
supersedes: []
links: ["[[line-webhook-and-flex-ui]]", "[[2026-12-10-initial-project-inspection-and-second-brain-setup]]", "[[2026-12-10-critical-bugs-fixed-and-unit-tests-added]]", "[[2026-12-10-reliability-config-validation-wsgi-and-expanded-tests]]"]
---
# Media Hosting Pipeline

## 1. System Overview & Boundaries
Currently embedded inside `handle_image_message` in `index.py`, this subsystem downloads raw image binaries from LINE's content API, persists a temporary JPEG file for local analysis, uploads the image to Cloudinary, and generates an auto-optimized HTTPS URL required by LINE Flex Message hero images.

## 2. Connected Concepts & Research
- Linked: [[2026-12-10-reliability-config-validation-wsgi-and-expanded-tests]]
- Linked: [[2026-12-10-critical-bugs-fixed-and-unit-tests-added]]
- Linked: [[2026-12-10-initial-project-inspection-and-second-brain-setup]]
- Concepts: [[thai-ai-fact-checking-bot]]
- Research: (none yet)

## 3. Components, Interfaces & Data Contracts
### 3.1 Public Interfaces / APIs
- **LINE Blob Fetch**: `MessagingApiBlob(api_client).get_message_content(event.message.id)` returns image bytes.
- **Cloudinary Configuration**: Configured at module import in `index.py` via `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` (`secure=True`).
- **Upload & Delivery**:
  - `upload(image_bytes, public_id=f"{event.message.id}")["secure_url"]`
  - `cloudinary_url(f"{event.message.id}", fetch_format="auto", quality="auto")` -> returns `(optimize_url, options)`.

### 3.2 Internal Data Flow
1. Receive `msg_content` bytes from LINE `MessagingApiBlob`.
2. `_encode_jpeg_bytes` opens with `PIL.Image.open(io.BytesIO(msg_content))`, converts non-RGB images (e.g. `RGBA`) to `"RGB"`, and encodes JPEG bytes in-memory via `io.BytesIO` (no disk temp files).
3. Upload the JPEG bytes to Cloudinary under `public_id = "{event.message.id}"`.
4. Pass the in-memory JPEG bytes directly to [[ai-fact-check-engine]] (`factcheck_image_bytes`).

## 4. Dependencies & Downstream Consumers
- Depends On: LINE `MessagingApiBlob`, `Pillow`, `cloudinary`
- Consumers: [[line-webhook-and-flex-ui]]
