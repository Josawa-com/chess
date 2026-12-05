"""Privacy and input validation for browser inspection."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from chess_ai.errors import BrowserConnectionError, InvalidTabError

_TAB_ID = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
_SENSITIVE_KEY_PARTS = (
    "password",
    "passwd",
    "pwd",
    "token",
    "secret",
    "authorization",
    "cookie",
    "session",
    "apikey",
    "api_key",
    "access_key",
    "private_key",
)
_SENSITIVE_URL_KEYS = {
    "password",
    "passwd",
    "pwd",
    "token",
    "access_token",
    "id_token",
    "refresh_token",
    "auth",
    "authorization",
    "session",
    "sessionid",
    "sid",
    "key",
    "api_key",
    "apikey",
    "secret",
    "code",
}
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def validate_tab_id(tab_id: str) -> str:
    value = tab_id.strip()
    if not _TAB_ID.fullmatch(value):
        raise InvalidTabError(
            "tab id is malformed; run 'chess-ai browser tabs' and use the reported id",
            details={"tab_id": value[:80]},
        )
    return value


def normalize_cdp_endpoint(endpoint: str) -> str:
    """Validate a loopback HTTP CDP endpoint and return a normalized value."""
    parsed = urlparse(endpoint.strip())
    if parsed.scheme not in {"http", "https"}:
        raise BrowserConnectionError("CDP endpoint must use http or https")
    if parsed.username or parsed.password:
        raise BrowserConnectionError("credentials in a CDP endpoint are not allowed")
    host = (parsed.hostname or "").lower()
    if host not in _LOOPBACK_HOSTS:
        raise BrowserConnectionError(
            "CDP endpoint must use a loopback host",
            details={"host": host or None},
        )
    try:
        port = parsed.port
    except ValueError as exc:
        raise BrowserConnectionError("CDP endpoint port is invalid") from exc
    if port is None or not (1024 <= port <= 65535):
        raise BrowserConnectionError("CDP endpoint port must be between 1024 and 65535")
    if parsed.path not in {"", "/"}:
        raise BrowserConnectionError("CDP endpoint must not include a path")
    rendered_host = f"[{host}]" if ":" in host else host
    return f"http://{rendered_host}:{port}"


def redact_url(url: str, *, max_length: int = 500) -> str:
    """Hide common credential-like query values without dropping the URL."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return _bounded(url, max_length)
    if not parsed.query:
        return _bounded(url, max_length)
    pairs = parse_qsl(parsed.query, keep_blank_values=True)
    redacted = [
        (key, "[redacted]" if key.lower() in _SENSITIVE_URL_KEYS else value)
        for key, value in pairs
    ]
    clean = urlunparse(parsed._replace(query=urlencode(redacted, doseq=True)))
    return _bounded(clean, max_length)


def is_sensitive_name(name: str) -> bool:
    lowered = name.strip().lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def safe_attribute_value(name: str, value: str, *, max_length: int = 120) -> str:
    if is_sensitive_name(name):
        return "[redacted]"
    return _bounded(value, max_length)


def sanitize_text(value: str, *, max_length: int = 160) -> str:
    """Remove control characters and collapse whitespace."""
    cleaned = "".join(char if char.isprintable() else " " for char in value)
    return _bounded(" ".join(cleaned.split()), max_length)


def sanitize_identifier(value: str, *, max_length: int = 120) -> str:
    return _bounded(sanitize_text(value, max_length=max_length), max_length)


def _bounded(value: str, max_length: int) -> str:
    if len(value) <= max_length:
        return value
    return value[: max(0, max_length - 1)] + "…"
