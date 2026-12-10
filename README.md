# truth.ai

Thai-language LINE Messaging API bot for detecting AI-generated images and fact-checking text claims using DeepSeek and Cloudinary.

## Features

- **Image Analysis (`handle_image_message`)**: Downloads images from LINE, converts to JPEG in-memory, hosts via Cloudinary for LINE Flex hero rendering, and evaluates AI-generation probability + Thai clarification via `deepseek-flash` (with optional web/YouTube search tools when image claims need fact-checking).
- **Text & URL Fact-Checking (`handle_message`)**: Extracts URLs with `URLExtract`, enriches YouTube videos (metadata + subtitles) and web links via [Agent Reach](https://github.com/Panniantong/Agent-Reach), gives `deepseek-flash` `search_web`, `search_youtube`, and `read_url` tools for on-demand fact verification, and returns a Thai Flex Message summarizing the claim, misinformation probability, and clarification.
- **Health Probe**: `GET /health` returns `{"status": "ok"}`.

## Setup

1. Create and activate a virtual environment, then install dependencies:

   ```bash
   python -m venv .venv
   pip install -r requirements.txt
   ```

   Initialize Agent Reach default channels (optional for standalone CLI fallback, recommended to verify `yt-dlp` / `web` health):

   ```bash
   agent-reach setup
   agent-reach doctor --text
   ```

2. Copy `.env.example` to `.env` and fill in your credentials:

   ```bash
   cp .env.example .env
   ```

   Required environment variables:
   - `LINE_CHANNEL_ACCESS_TOKEN`
   - `LINE_CHANNEL_SECRET`
   - `OPENAI_API_KEY` (DeepSeek API key)
   - `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`

   Optional environment variables:
   - `HOST` (default: `0.0.0.0`)
   - `PORT` (default: `25990`)
   - `DEEPSEEK_TIMEOUT_SECONDS` (default: `25.0`)
   - `FACTCHECK_SEARCH_ENABLED` (default: `true`)
   - `FACTCHECK_MAX_TOOL_ROUNDS` (default: `3`)
   - `AGENT_REACH_ENABLED` (default: `true`)
   - `AGENT_REACH_TIMEOUT_SECONDS` (default: `15.0`)
   - `AGENT_REACH_SUBTITLE_LANGS` (default: `th,th-orig,en,en-orig`)
   - `AGENT_REACH_CACHE_TTL_SECONDS` (default: `300.0`, `0` disables caching)

## Running the Server

```bash
python index.py
```

When `waitress` is installed, `python index.py` serves the Flask app with Waitress automatically. You can also run a WSGI server explicitly:

```bash
waitress-serve --host=0.0.0.0 --port=25990 index:app
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```
