import base64
import json
import mimetypes
import os
import re
from dotenv import load_dotenv
from openai import OpenAI
from reach_client import fetch_urls_context
from urlextract import URLExtract

load_dotenv()

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
DEFAULT_TIMEOUT_SECONDS = 25.0

client = None
extractor = URLExtract()

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _get_timeout_seconds() -> float:
    """Read and validate the DeepSeek API request timeout from environment."""
    raw = os.getenv("DEEPSEEK_TIMEOUT_SECONDS")
    if raw is None or not raw.strip():
        return DEFAULT_TIMEOUT_SECONDS
    try:
        timeout = float(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid DEEPSEEK_TIMEOUT_SECONDS value: {raw!r}") from exc
    if timeout <= 0:
        raise ValueError("DEEPSEEK_TIMEOUT_SECONDS must be greater than 0.")
    return timeout


def _get_client():
    """Return the configured OpenAI-compatible DeepSeek client."""
    global client
    if client is not None:
        return client
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY environment variable is not set.")
    client = OpenAI(
        api_key=api_key,
        base_url=DEEPSEEK_BASE_URL,
        timeout=_get_timeout_seconds(),
    )
    return client


def _detect_image_mime_type(image_bytes: bytes, image_path: str = "") -> str:
    """Detect image MIME type from magic bytes, falling back to file extension."""
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_bytes.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    if image_path:
        guessed, _ = mimetypes.guess_type(image_path)
        if guessed:
            return guessed
    return "image/jpeg"


def _parse_factcheck_response(raw_content: str, probability_key: str) -> dict:
    """Parse and validate a JSON fact-check payload returned by the model."""
    if not raw_content or not raw_content.strip():
        raise ValueError("Model returned an empty response.")

    cleaned = _CODE_FENCE_RE.sub("", raw_content.strip())
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("Model response JSON must be an object.")

    try:
        probability = float(data.get(probability_key, 0.0))
    except (TypeError, ValueError):
        probability = 0.0
    probability = max(0.0, min(1.0, probability))

    short_description = str(data.get("short_description") or "").strip()
    short_clarification = str(data.get("short_clarification") or "").strip()
    if not short_description or not short_clarification:
        raise ValueError("Model response is missing required description or clarification fields.")

    return {
        probability_key: probability,
        "short_description": short_description,
        "short_clarification": short_clarification,
    }


def _request_json_completion(content, probability_key: str) -> dict:
    """Send a chat completion request and parse the structured Thai fact-check JSON."""
    response = _get_client().chat.completions.create(
        model=DEFAULT_MODEL,
        messages=[{"role": "user", "content": content}],
    )
    raw_content = response.choices[0].message.content
    return _parse_factcheck_response(raw_content, probability_key)


def _format_url_contexts(contexts: list[dict]) -> str:
    """Format fetched Agent Reach URL metadata and transcripts for prompt injection."""
    if not contexts:
        return ""
    blocks = []
    for ctx in contexts:
        lines = [f"- Source ({ctx.get('channel', 'web')}): {ctx.get('url', '')}"]
        if ctx.get("title"):
            lines.append(f"  Title: {ctx['title']}")
        if ctx.get("author"):
            lines.append(f"  Author: {ctx['author']}")
        if ctx.get("published_at"):
            lines.append(f"  Published: {ctx['published_at']}")
        if ctx.get("text"):
            lines.append(f"  Content: {ctx['text']}")
        if ctx.get("transcript"):
            lines.append(f"  Transcript: {ctx['transcript']}")
        elif ctx.get("channel") == "youtube":
            lines.append("  Transcript: (unavailable - judge cautiously from metadata only)")
        blocks.append("\n".join(lines))
    return "\n\nFetched link content:\n" + "\n".join(blocks)


def factcheck_text(text: str) -> tuple[dict, list[str] | None]:
    """Analyze Thai/multilingual text and linked YouTube/web content for misinformation."""
    if not text or not text.strip():
        raise ValueError("Input text must not be empty.")

    urls = extractor.find_urls(text)
    url_contexts = fetch_urls_context(urls) if urls else []

    schema = json.dumps({
        "misinformation_probability": 0.0,
        "short_description": "This is a short summary of the claim, video, or article. (Required)",
        "short_clarification": "This is a short fact-check clarification in Thai. (Required)",
    })
    url_note = f" Extracted URLs: {', '.join(urls)}." if urls else ""
    context_block = _format_url_contexts(url_contexts)
    prompt = (
        "Make a JSON response (no markdowns and do not generate texts outside the structure) "
        "with the following structure based on this text claim and any fetched link/video content. "
        "DO NOT leave any fields blank (null).\n"
        "Scoring rules for misinformation_probability (0.0 to 1.0):\n"
        "- 0.00 to 0.39: Factually accurate, well-supported, or an informational/educational warning or demo with no deceptive claim.\n"
        "- 0.40 to 0.69: Unverified rumor, vague/ambiguous claim lacking sources or evidence, or a bare link/video whose content or transcript is unavailable (needs further verification; do NOT mark unverified rumors above 0.69 unless directly contradicted by known facts).\n"
        "- 0.70 to 1.00: Demonstrably false claim, scientifically contradicted, known hoax, or clear financial/impersonation scam.\n"
        "Language rules: Write short_description and short_clarification in natural, grammatically clean Thai only. "
        "Do NOT mix stray English words into Thai sentences (only proper nouns or official acronyms such as NASA or WHO are allowed when necessary).\n"
        "If the content is uncited, find and cite reputable sources to support the legitimacy of the content. If the content is a video, summarize the transcript if available, otherwise summarize the metadata and judge cautiously.\n"
        f"JSON schema: {schema}\n\n"
        f"Text: {text.strip()}{url_note}{context_block}"
    )
    return _request_json_completion(prompt, "misinformation_probability"), urls if len(url_contexts) > 0 else None


def factcheck_image_bytes(image_bytes: bytes, mime_type: str | None = None, image_path: str = "") -> dict:
    """Analyze raw image bytes for AI generation probability and misinformation in Thai."""
    if not image_bytes:
        raise ValueError("Image bytes must not be empty.")

    resolved_mime = mime_type or _detect_image_mime_type(image_bytes, image_path=image_path)
    base64_image = base64.b64encode(image_bytes).decode("utf-8")

    schema = json.dumps({
        "ai_generated_probability": 0.0,
        "short_description": "This is a short description of what is inside this picture. (Required)",
        "short_clarification": "This is a short clarification to correct the misinformation if there is any (Required).",
    })
    content = [
        {
            "type": "text",
            "text": (
                "Make a JSON response (no markdowns and do not generate texts outside the structure) "
                "with the following structure based on this image. DO NOT leave any fields blank (null). "
                "Write short_description and short_clarification in natural, grammatically clean Thai only, "
                "without mixing stray English words into Thai sentences. "
                "If the content is uncited, find and cite reputable sources to support the legitimacy of the content. If the content is a video, summarize the transcript if available, otherwise summarize the metadata and judge cautiously.\n"
                f"JSON schema: {schema}"
            ),
        },
        {
            "type": "image_url",
            "image_url": {
                "url": f"data:{resolved_mime};base64,{base64_image}"
            },
        },
    ]
    return _request_json_completion(content, "ai_generated_probability")


def factcheck_image(image_path: str) -> dict:
    """Analyze an image file on disk for AI generation probability and misinformation in Thai."""
    with open(image_path, "rb") as f:
        image_bytes = f.read()
    return factcheck_image_bytes(image_bytes, image_path=image_path)
