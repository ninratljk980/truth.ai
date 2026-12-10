import json
import logging
import os
import shutil
import subprocess
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_REACH_TIMEOUT_SECONDS = 15.0
DEFAULT_SUBTITLE_LANGS = "th,th-orig,en,en-orig"
MAX_URLS_PER_MESSAGE = 3
MAX_URL_CONTEXT_CHARS = 4000


def is_enabled() -> bool:
    """Return True unless Agent Reach fetching is explicitly disabled via env."""
    raw = os.getenv("AGENT_REACH_ENABLED", "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _get_timeout_seconds() -> float:
    """Read Agent Reach per-request timeout from environment."""
    raw = os.getenv("AGENT_REACH_TIMEOUT_SECONDS")
    if raw is None or not raw.strip():
        return DEFAULT_REACH_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid AGENT_REACH_TIMEOUT_SECONDS value: {raw!r}") from exc
    if value <= 0:
        raise ValueError("AGENT_REACH_TIMEOUT_SECONDS must be greater than 0.")
    return value


def _get_subtitle_langs() -> str:
    """Return preferred subtitle languages for YouTube transcript extraction."""
    return (os.getenv("AGENT_REACH_SUBTITLE_LANGS") or DEFAULT_SUBTITLE_LANGS).strip()


def _truncate(text: str, limit: int = MAX_URL_CONTEXT_CHARS) -> str:
    """Truncate text cleanly to avoid overflowing LLM prompt budgets."""
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "..."


def _is_youtube_url(url: str) -> bool:
    lowered = url.lower()
    return "youtube.com/" in lowered or "youtu.be/" in lowered


def _run_in_process_read(url: str, timeout: float) -> Optional[dict]:
    """Invoke Agent Reach Python runtime directly if installed in-environment."""
    try:
        from agent_reach.channels import get_all_channels
        from agent_reach.runtime.dispatch import find_action, run_action
    except ImportError:
        return None

    channels = get_all_channels()
    readers = [ch for ch in channels if find_action(ch, "read")]
    specific = [ch for ch in readers if ch.name != "web"]
    target = next((ch for ch in specific if ch.can_handle(url)), None)
    target = target or next((ch for ch in readers if ch.name == "web"), None)
    if target is None:
        return None

    envelope = run_action(target, "read", {"target": url}, timeout=timeout)
    if envelope.get("ok") and (_is_youtube_url(url) or envelope.get("channel") == "youtube"):
        yt_channel = next((ch for ch in channels if ch.name == "youtube"), None)
        if yt_channel and find_action(yt_channel, "subtitle"):
            sub_env = run_action(
                yt_channel,
                "subtitle",
                {"target": url, "lang": _get_subtitle_langs()},
                timeout=timeout,
            )
            if sub_env.get("ok") and sub_env.get("items"):
                envelope = {**envelope, "subtitle_items": sub_env["items"]}
    return envelope


def _run_cli_json(args: list[str], timeout: float) -> Optional[dict]:
    """Run an `agent-reach` CLI command and parse its single-JSON stdout."""
    exe = shutil.which("agent-reach")
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout + 2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Agent Reach CLI execution failed: %s", exc)
        return None

    stdout = (proc.stdout or "").strip()
    if not stdout:
        return None
    try:
        return json.loads(stdout.splitlines()[-1])
    except json.JSONDecodeError:
        logger.warning("Agent Reach CLI returned non-JSON output: %s", stdout[:200])
        return None


def _run_cli_read(url: str, timeout: float) -> Optional[dict]:
    """Invoke Agent Reach CLI (`agent-reach read <url>`) as fallback."""
    envelope = _run_cli_json(["read", url, "--timeout", str(timeout)], timeout)
    if envelope is None:
        return None
    if (_is_youtube_url(url) or envelope.get("channel") == "youtube") and envelope.get("ok"):
        sub_env = _run_cli_json(
            ["youtube", "subtitle", url, "--lang", _get_subtitle_langs(), "--timeout", str(timeout)],
            timeout,
        )
        if sub_env and sub_env.get("ok") and sub_env.get("items"):
            envelope = {**envelope, "subtitle_items": sub_env["items"]}
    return envelope


def _format_envelope(url: str, envelope: Optional[dict]) -> Optional[dict]:
    """Normalize an Agent Reach response envelope into compact prompt context."""
    if not envelope or not envelope.get("ok"):
        if envelope and envelope.get("error"):
            logger.info("Agent Reach could not read %s: %s", url, envelope["error"])
        return None

    items = envelope.get("items") or []
    first = items[0] if items and isinstance(items[0], dict) else {}
    sub_items = envelope.get("subtitle_items") or []
    sub_first = sub_items[0] if sub_items and isinstance(sub_items[0], dict) else {}

    title = (first.get("title") or sub_first.get("title") or "").strip()
    author = (first.get("author") or "").strip()
    published_at = (first.get("published_at") or "").strip()
    body_text = (first.get("text") or "").strip()
    transcript = (sub_first.get("text") or "").strip()

    if not any((title, body_text, transcript)):
        return None

    return {
        "url": first.get("url") or url,
        "channel": envelope.get("channel") or "web",
        "title": title,
        "author": author,
        "published_at": published_at,
        "text": _truncate(body_text) if body_text else "",
        "transcript": _truncate(transcript) if transcript else "",
    }


def fetch_url_context(url: str) -> Optional[dict]:
    """Fetch normalized content (and YouTube transcripts) for a single URL."""
    if not is_enabled() or not url.lower().startswith(("http://", "https://")):
        return None

    timeout = _get_timeout_seconds()
    try:
        envelope = _run_in_process_read(url, timeout)
        if envelope is None:
            envelope = _run_cli_read(url, timeout)
    except Exception as exc:
        logger.warning("Agent Reach failed for %s: %s", url, exc)
        return None

    return _format_envelope(url, envelope)


def fetch_urls_context(urls: list[str], max_urls: int = MAX_URLS_PER_MESSAGE) -> list[dict]:
    """Fetch normalized Agent Reach context for up to `max_urls` unique URLs."""
    if not is_enabled() or not urls:
        return []

    seen: set[str] = set()
    results: list[dict] = []
    for url in urls:
        cleaned = url.strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        ctx = fetch_url_context(cleaned)
        if ctx:
            results.append(ctx)
        if len(results) >= max_urls:
            break
    return results
