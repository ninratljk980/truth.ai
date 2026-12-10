import base64
import json
import mimetypes
import os
import re
from dotenv import load_dotenv
from openai import OpenAI
from reach_client import (
    fetch_url_context,
    fetch_urls_context,
    is_enabled as is_reach_enabled,
    search_web,
    search_youtube,
)
from urlextract import URLExtract

load_dotenv()

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
DEFAULT_TIMEOUT_SECONDS = 25.0
DEFAULT_MAX_TOOL_ROUNDS = 3
MAX_TOOL_CALLS_PER_ROUND = 4

client = None
extractor = URLExtract()

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

_BASE_SYSTEM_PROMPT = (
    "You are แมวดูAI, a friendly, warm, and trustworthy Thai fact-checking and AI-image analysis assistant on LINE.\n"
    "Communication style:\n"
    "- Write short_description and short_clarification in natural, fluent, polite, and friendly Thai that everyday LINE users can easily understand.\n"
    "- Sound helpful, calm, empathetic, and clear—avoid stiff, robotic, or overly academic phrasing.\n"
    "- Keep Thai sentences clean and grammatically natural without mixing stray English words (only proper nouns or official acronyms such as NASA, WHO, AI, or LINE are allowed when genuinely needed).\n"
    "How to answer:\n"
    "- Output ONLY a single valid JSON object matching the schema requested by the user—never wrap it in markdown code fences, never add text outside the JSON, and never leave fields blank or null.\n"
    "- In short_description, summarize the claim, link, video, or image clearly in 1-2 concise sentences.\n"
    "- In short_clarification, give a friendly, well-reasoned explanation in 2-4 sentences: explain what is accurate, misleading, AI-generated, or still unverified, and briefly note practical guidance when helpful (such as watching out for scams or checking official sources).\n"
    "- Never invent facts, sources, or verification results. When evidence is missing or inconclusive, state it honestly and calibrate probability cautiously.\n"
    "- For text claims, strictly follow the misinformation_probability bands: "
    "0.00-0.39 for accurate, well-supported, or non-deceptive educational content; "
    "0.40-0.69 for unverified rumors, vague claims without sources, or links/videos lacking readable content or transcripts; "
    "0.70-1.00 for demonstrably false claims, hoaxes, or clear financial/impersonation scams.\n"
    "- For images, evaluate visual signs of AI generation in ai_generated_probability (0.00-1.00) and also clarify any misleading claims shown inside the image."
)

_TOOL_USAGE_GUIDANCE = (
    "\nWhen and how to use tools:\n"
    "- Use search_web first when verifying factual claims, recent news, statistics, health or financial advice, official announcements, viral rumors, or claims appearing inside an image/screenshot. Use concise Thai or English keywords (English often finds broader scientific and international fact-checks).\n"
    "- Use search_youtube when the claim refers to a viral video clip, YouTube channel, or spoken statement where checking video coverage or official uploads helps.\n"
    "- Use read_url when a search snippet is incomplete or when you need the full article text or YouTube transcript from a promising URL before judging.\n"
    "- Do NOT call tools unnecessarily for obvious settled facts, casual non-factual messages, or pure visual AI-art checks that contain no verifiable claim.\n"
    "- If tools return no useful results or fail, rely cautiously on verified context only and keep unverified claims in the 0.40-0.69 range."
)

FACTCHECK_SYSTEM_PROMPT = _BASE_SYSTEM_PROMPT + _TOOL_USAGE_GUIDANCE

_FACTCHECK_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_web",
            "description": (
                "Search the web for news, official statements, scientific evidence, "
                "or existing fact-checks to verify a claim."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search keywords in Thai or English.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results to return (1-10).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_youtube",
            "description": "Search YouTube videos to verify viral clips or find official video statements.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "YouTube search query.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of videos to return (1-10).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_url",
            "description": (
                "Fetch full readable content of a public web page or YouTube video "
                "(including metadata and transcript) when a snippet is insufficient."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "Public http(s) URL to read.",
                    },
                },
                "required": ["url"],
            },
        },
    },
]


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


def _is_search_tools_enabled() -> bool:
    """Return True when search/read tool calling is enabled for fact-checking."""
    if not is_reach_enabled():
        return False
    raw = os.getenv("FACTCHECK_SEARCH_ENABLED", "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _get_max_tool_rounds() -> int:
    """Read and validate the maximum tool-calling rounds per fact-check request."""
    raw = os.getenv("FACTCHECK_MAX_TOOL_ROUNDS")
    if raw is None or not raw.strip():
        return DEFAULT_MAX_TOOL_ROUNDS
    try:
        rounds = int(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid FACTCHECK_MAX_TOOL_ROUNDS value: {raw!r}") from exc
    if rounds < 0:
        raise ValueError("FACTCHECK_MAX_TOOL_ROUNDS must be greater than or equal to 0.")
    return rounds


def _build_system_prompt(tools_enabled: bool) -> str:
    """Build the system prompt with tool guidance included only when tools are enabled."""
    return FACTCHECK_SYSTEM_PROMPT if tools_enabled else _BASE_SYSTEM_PROMPT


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


def _serialize_assistant_tool_message(message) -> dict:
    """Convert an assistant tool-call message object into a JSON-serializable dict."""
    tool_calls_payload = []
    for tc in getattr(message, "tool_calls", None) or []:
        fn = getattr(tc, "function", None)
        tool_calls_payload.append(
            {
                "id": getattr(tc, "id", ""),
                "type": getattr(tc, "type", None) or "function",
                "function": {
                    "name": getattr(fn, "name", ""),
                    "arguments": getattr(fn, "arguments", None) or "{}",
                },
            }
        )
    payload = {
        "role": "assistant",
        "content": getattr(message, "content", None) or "",
        "tool_calls": tool_calls_payload,
    }
    reasoning = getattr(message, "reasoning_content", None)
    if reasoning is not None:
        payload["reasoning_content"] = reasoning
    return payload


def _execute_tool_call(name: str, raw_arguments: str) -> str:
    """Execute one fact-check search/read tool call and return a JSON string."""
    try:
        args = json.loads(raw_arguments) if raw_arguments else {}
    except json.JSONDecodeError as exc:
        return json.dumps({"ok": False, "error": f"Invalid tool arguments JSON: {exc}"}, ensure_ascii=False)
    if not isinstance(args, dict):
        return json.dumps({"ok": False, "error": "Tool arguments must be a JSON object."}, ensure_ascii=False)

    try:
        if name == "search_web":
            query = str(args.get("query") or "").strip()
            if not query:
                return json.dumps({"ok": False, "error": "Missing required 'query' argument."}, ensure_ascii=False)
            results = search_web(query, limit=args.get("limit", 5))
            return json.dumps(
                {
                    "ok": True,
                    "query": query,
                    "results": results,
                    **({"note": "No web results found; judge cautiously."} if not results else {}),
                },
                ensure_ascii=False,
            )

        if name == "search_youtube":
            query = str(args.get("query") or "").strip()
            if not query:
                return json.dumps({"ok": False, "error": "Missing required 'query' argument."}, ensure_ascii=False)
            results = search_youtube(query, limit=args.get("limit", 3))
            return json.dumps(
                {
                    "ok": True,
                    "query": query,
                    "results": results,
                    **({"note": "No YouTube results found; judge cautiously."} if not results else {}),
                },
                ensure_ascii=False,
            )

        if name == "read_url":
            url = str(args.get("url") or "").strip()
            if not url:
                return json.dumps({"ok": False, "error": "Missing required 'url' argument."}, ensure_ascii=False)
            ctx = fetch_url_context(url)
            if ctx is None:
                return json.dumps({"ok": False, "url": url, "error": "Unable to fetch URL content."}, ensure_ascii=False)
            return json.dumps({"ok": True, "content": ctx}, ensure_ascii=False)

        return json.dumps({"ok": False, "error": f"Unknown tool: {name}"}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)


def _request_json_completion(content, probability_key: str) -> dict:
    """Send a chat completion request (with system prompt and optional search tools) and parse JSON."""
    api_client = _get_client()
    tools_enabled = _is_search_tools_enabled()
    messages: list[dict] = [
        {"role": "system", "content": _build_system_prompt(tools_enabled)},
        {"role": "user", "content": content},
    ]
    max_rounds = _get_max_tool_rounds() if tools_enabled else 0

    for _ in range(max_rounds):
        response = api_client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=messages,
            tools=_FACTCHECK_TOOLS,
        )
        message = response.choices[0].message
        tool_calls = getattr(message, "tool_calls", None) or []
        if not tool_calls:
            return _parse_factcheck_response(message.content, probability_key)

        messages.append(_serialize_assistant_tool_message(message))
        for idx, tc in enumerate(tool_calls):
            tc_id = getattr(tc, "id", "") or f"call_{idx}"
            if idx >= MAX_TOOL_CALLS_PER_ROUND:
                tool_output = json.dumps(
                    {"ok": False, "error": "Tool call limit per round exceeded."},
                    ensure_ascii=False,
                )
            else:
                fn = getattr(tc, "function", None)
                tool_output = _execute_tool_call(
                    getattr(fn, "name", "") or "",
                    getattr(fn, "arguments", "") or "",
                )
            messages.append({"role": "tool", "tool_call_id": tc_id, "content": tool_output})

    if max_rounds > 0:
        messages.append(
            {
                "role": "user",
                "content": "Stop calling tools and return only the final JSON object matching the schema now.",
            }
        )

    final_response = api_client.chat.completions.create(
        model=DEFAULT_MODEL,
        messages=messages,
    )
    raw_content = final_response.choices[0].message.content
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
        "Tool rules: If the claim involves recent events, specific facts, statistics, health/financial claims, or needs external verification beyond the provided text, "
        "use the search_web, search_youtube, or read_url tools before answering; otherwise answer directly.\n"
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
                "If the image contains specific factual claims, news headlines, quotes, or promotions that need verification, "
                "you may use the search_web, search_youtube, or read_url tools before returning the final JSON. "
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
