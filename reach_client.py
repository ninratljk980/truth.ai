import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_REACH_TIMEOUT_SECONDS = 15.0
DEFAULT_SUBTITLE_LANGS = "th,th-orig,en,en-orig"
DEFAULT_CACHE_TTL_SECONDS = 300.0
DEFAULT_RATE_LIMIT_COOLDOWN_SECONDS = 60.0
DEFAULT_SEARCH_LIMIT = 5
MAX_SEARCH_LIMIT = 10
MAX_CACHE_ENTRIES = 128
MAX_URLS_PER_MESSAGE = 3
MAX_URL_CONTEXT_CHARS = 4000
MAX_SEARCH_ITEM_CHARS = 1500

_RETRY_AFTER_RE = re.compile(r"(\d+)\s*seconds?", re.IGNORECASE)
_CHANNEL_NAME_RE = re.compile(r"^[a-z0-9_-]+$")
_STATE_LOCK = threading.Lock()
_URL_CACHE: dict[str, tuple[float, dict]] = {}
_SEARCH_CACHE: dict[tuple[str, str, int], tuple[float, list[dict]]] = {}
_CHANNEL_COOLDOWN_UNTIL: dict[str, float] = {}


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


def _get_cache_ttl_seconds() -> float:
    """Read URL context cache TTL in seconds (`0` disables caching)."""
    raw = os.getenv("AGENT_REACH_CACHE_TTL_SECONDS")
    if raw is None or not raw.strip():
        return DEFAULT_CACHE_TTL_SECONDS
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid AGENT_REACH_CACHE_TTL_SECONDS value: {raw!r}") from exc
    if value < 0:
        raise ValueError("AGENT_REACH_CACHE_TTL_SECONDS must be greater than or equal to 0.")
    return value


def clear_cache() -> None:
    """Clear in-memory URL/search caches and per-channel rate-limit cooldowns."""
    with _STATE_LOCK:
        _URL_CACHE.clear()
        _SEARCH_CACHE.clear()
        _CHANNEL_COOLDOWN_UNTIL.clear()


def _truncate(text: str, limit: int = MAX_URL_CONTEXT_CHARS) -> str:
    """Truncate text cleanly to avoid overflowing LLM prompt budgets."""
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "..."


def _is_youtube_url(url: str) -> bool:
    lowered = url.lower()
    return "youtube.com/" in lowered or "youtu.be/" in lowered


def _predicted_channel(url: str) -> str:
    """Return the channel name most likely to handle `url` for cooldown checks."""
    return "youtube" if _is_youtube_url(url) else "web"


def _is_channel_in_cooldown(channel: str) -> bool:
    """Return True if `channel` is currently paused due to an upstream rate limit."""
    now = time.monotonic()
    with _STATE_LOCK:
        until = _CHANNEL_COOLDOWN_UNTIL.get(channel)
        if until is None:
            return False
        if now >= until:
            _CHANNEL_COOLDOWN_UNTIL.pop(channel, None)
            return False
        return True


def _record_rate_limit(channel: str, error_obj: object) -> None:
    """Pause `channel` temporarily when Agent Reach reports RATE_LIMITED."""
    if not isinstance(error_obj, dict) or error_obj.get("code") != "RATE_LIMITED":
        return

    retry_after = error_obj.get("retry_after_seconds")
    seconds: Optional[float] = None
    if isinstance(retry_after, (int, float)) and retry_after > 0:
        seconds = float(retry_after)
    else:
        for field in ("hint", "message"):
            text = error_obj.get(field)
            if isinstance(text, str):
                match = _RETRY_AFTER_RE.search(text)
                if match:
                    seconds = float(match.group(1))
                    break

    cooldown = max(1.0, seconds if seconds is not None else DEFAULT_RATE_LIMIT_COOLDOWN_SECONDS)
    with _STATE_LOCK:
        _CHANNEL_COOLDOWN_UNTIL[channel] = time.monotonic() + cooldown
    logger.warning("Pausing Agent Reach channel %r for %.0fs due to RATE_LIMITED.", channel, cooldown)


def _cache_get(cache: dict, key):
    """Return a cached value for `key` if present and unexpired, else None."""
    if _get_cache_ttl_seconds() <= 0:
        return None
    now = time.monotonic()
    with _STATE_LOCK:
        entry = cache.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if now >= expires_at:
            cache.pop(key, None)
            return None
        return value


def _cache_set(cache: dict, key, value) -> None:
    """Store `value` in a bounded TTL cache."""
    ttl = _get_cache_ttl_seconds()
    if ttl <= 0:
        return
    now = time.monotonic()
    with _STATE_LOCK:
        expired = [k for k, (exp, _) in cache.items() if now >= exp]
        for k in expired:
            cache.pop(k, None)
        if len(cache) >= MAX_CACHE_ENTRIES and key not in cache:
            oldest_key = min(cache, key=lambda k: cache[k][0])
            cache.pop(oldest_key, None)
        cache[key] = (now + ttl, value)


def _get_cached_context(url: str) -> Optional[dict]:
    """Return a cached context copy for `url` if present and unexpired."""
    ctx = _cache_get(_URL_CACHE, url)
    return dict(ctx) if ctx is not None else None


def _set_cached_context(url: str, ctx: dict) -> None:
    """Cache a normalized URL context in memory with bounded capacity."""
    _cache_set(_URL_CACHE, url, dict(ctx))


def _get_cached_search(channel: str, query: str, limit: int) -> Optional[list[dict]]:
    """Return a cached search results copy if present and unexpired."""
    items = _cache_get(_SEARCH_CACHE, (channel, query.lower(), limit))
    return [dict(item) for item in items] if items is not None else None


def _set_cached_search(channel: str, query: str, limit: int, items: list[dict]) -> None:
    """Cache normalized search results in memory with bounded capacity."""
    _cache_set(_SEARCH_CACHE, (channel, query.lower(), limit), [dict(item) for item in items])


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
        if yt_channel and find_action(yt_channel, "subtitle") and not _is_channel_in_cooldown("youtube"):
            sub_env = run_action(
                yt_channel,
                "subtitle",
                {"target": url, "lang": _get_subtitle_langs()},
                timeout=timeout,
            )
            if sub_env.get("ok") and sub_env.get("items"):
                envelope = {**envelope, "subtitle_items": sub_env["items"]}
            elif sub_env and not sub_env.get("ok"):
                _record_rate_limit(sub_env.get("channel") or "youtube", sub_env.get("error"))
    return envelope


def _run_in_process_search(query: str, channel: str, limit: int, timeout: float) -> Optional[dict]:
    """Invoke an Agent Reach channel's `search` action directly if installed."""
    try:
        from agent_reach.channels import get_all_channels
        from agent_reach.runtime.dispatch import find_action, run_action
    except ImportError:
        return None

    channels = get_all_channels()
    target = next((ch for ch in channels if ch.name == channel and find_action(ch, "search")), None)
    if target is None:
        return None
    return run_action(target, "search", {"query": query, "limit": limit}, timeout=timeout)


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
        if not _is_channel_in_cooldown("youtube"):
            sub_env = _run_cli_json(
                ["youtube", "subtitle", url, "--lang", _get_subtitle_langs(), "--timeout", str(timeout)],
                timeout,
            )
            if sub_env and sub_env.get("ok") and sub_env.get("items"):
                envelope = {**envelope, "subtitle_items": sub_env["items"]}
            elif sub_env and not sub_env.get("ok"):
                _record_rate_limit(sub_env.get("channel") or "youtube", sub_env.get("error"))
    return envelope


def _run_cli_search(query: str, channel: str, limit: int, timeout: float) -> Optional[dict]:
    """Invoke Agent Reach CLI (`agent-reach <channel> search <query>`) as fallback."""
    safe_query = query.lstrip("-").strip() if query.startswith("-") else query
    if not safe_query:
        return None
    return _run_cli_json(
        [channel, "search", safe_query, "--limit", str(limit), "--timeout", str(timeout)],
        timeout,
    )


def _format_envelope(url: str, envelope: Optional[dict]) -> Optional[dict]:
    """Normalize an Agent Reach response envelope into compact prompt context."""
    if not envelope or not envelope.get("ok"):
        if envelope and envelope.get("error"):
            _record_rate_limit(envelope.get("channel") or _predicted_channel(url), envelope["error"])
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
    cleaned_url = url.strip()
    if not is_enabled() or not cleaned_url.lower().startswith(("http://", "https://")):
        return None

    cached = _get_cached_context(cleaned_url)
    if cached is not None:
        return cached

    channel = _predicted_channel(cleaned_url)
    if _is_channel_in_cooldown(channel):
        logger.info("Skipping Agent Reach fetch for %s because channel %r is in cooldown.", cleaned_url, channel)
        return None

    timeout = _get_timeout_seconds()
    try:
        envelope = _run_in_process_read(cleaned_url, timeout)
        if envelope is None:
            envelope = _run_cli_read(cleaned_url, timeout)
    except Exception as exc:
        logger.warning("Agent Reach failed for %s: %s", cleaned_url, exc)
        return None

    formatted = _format_envelope(cleaned_url, envelope)
    if formatted is not None:
        _set_cached_context(cleaned_url, formatted)
    return formatted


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


def _format_search_items(channel: str, envelope: Optional[dict], limit: int) -> list[dict]:
    """Normalize an Agent Reach search response envelope into compact result items."""
    if not envelope or not envelope.get("ok"):
        if envelope and envelope.get("error"):
            _record_rate_limit(envelope.get("channel") or channel, envelope["error"])
            logger.info("Agent Reach search failed on %r: %s", channel, envelope["error"])
        return []

    resolved_channel = envelope.get("channel") or channel
    results: list[dict] = []
    for raw_item in envelope.get("items") or []:
        if not isinstance(raw_item, dict):
            continue
        title = (raw_item.get("title") or "").strip()
        url = (raw_item.get("url") or "").strip()
        author = (raw_item.get("author") or "").strip()
        published_at = (raw_item.get("published_at") or "").strip()
        body_text = (raw_item.get("text") or "").strip()
        if not any((title, url, body_text)):
            continue
        results.append(
            {
                "channel": resolved_channel,
                "title": title,
                "url": url,
                "author": author,
                "published_at": published_at,
                "text": _truncate(body_text, MAX_SEARCH_ITEM_CHARS) if body_text else "",
            }
        )
        if len(results) >= limit:
            break
    return results


def search_reach(query: str, channel: str = "web", limit: int = DEFAULT_SEARCH_LIMIT) -> list[dict]:
    """Search an Agent Reach channel (e.g. `web` or `youtube`) for fact-checking evidence."""
    cleaned_query = (query or "").strip()
    cleaned_channel = (channel or "web").strip().lower()
    if not is_enabled() or not cleaned_query or not _CHANNEL_NAME_RE.fullmatch(cleaned_channel):
        return []

    try:
        resolved_limit = max(1, min(MAX_SEARCH_LIMIT, int(limit)))
    except (TypeError, ValueError):
        resolved_limit = DEFAULT_SEARCH_LIMIT

    cached = _get_cached_search(cleaned_channel, cleaned_query, resolved_limit)
    if cached is not None:
        return cached

    if _is_channel_in_cooldown(cleaned_channel):
        logger.info(
            "Skipping Agent Reach search for %r because channel %r is in cooldown.",
            cleaned_query,
            cleaned_channel,
        )
        return []

    timeout = _get_timeout_seconds()
    try:
        envelope = _run_in_process_search(cleaned_query, cleaned_channel, resolved_limit, timeout)
        if envelope is None:
            envelope = _run_cli_search(cleaned_query, cleaned_channel, resolved_limit, timeout)
    except Exception as exc:
        logger.warning("Agent Reach search failed on %r for %r: %s", cleaned_channel, cleaned_query, exc)
        return []

    items = _format_search_items(cleaned_channel, envelope, resolved_limit)
    if items:
        _set_cached_search(cleaned_channel, cleaned_query, resolved_limit, items)
    return items


def search_web(query: str, limit: int = DEFAULT_SEARCH_LIMIT) -> list[dict]:
    """Search the web via Agent Reach (`web` channel) for fact-checking sources."""
    return search_reach(query, channel="web", limit=limit)


def search_youtube(query: str, limit: int = 3) -> list[dict]:
    """Search YouTube via Agent Reach (`youtube` channel) for relevant videos."""
    return search_reach(query, channel="youtube", limit=limit)
