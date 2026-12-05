"""Privacy, URL redaction, endpoint, and tab-id validation."""

from __future__ import annotations

import pytest

from chess_ai.browser.privacy import (
    is_sensitive_name,
    normalize_cdp_endpoint,
    redact_url,
    safe_attribute_value,
    sanitize_text,
    validate_tab_id,
)
from chess_ai.errors import BrowserConnectionError, InvalidTabError


def test_redact_url_hides_common_credentials() -> None:
    url = "http://127.0.0.1:8000/game?token=abc&password=secret&safe=yes#board"
    redacted = redact_url(url)
    assert "abc" not in redacted
    assert "secret" not in redacted
    assert "safe=yes" in redacted
    assert redacted.startswith("http://127.0.0.1:8000/game?")


def test_redact_url_keeps_clean_url() -> None:
    assert redact_url("http://127.0.0.1:8000/chess") == "http://127.0.0.1:8000/chess"


def test_sensitive_attribute_names_are_redacted() -> None:
    assert is_sensitive_name("data-auth-token") is True
    assert safe_attribute_value("data-auth-token", "abc") == "[redacted]"
    assert safe_attribute_value("data-square", "e4") == "e4"


def test_sanitize_text_is_bounded_and_single_line() -> None:
    value = "hello\nworld\t" + ("x" * 300)
    cleaned = sanitize_text(value, max_length=40)
    assert "\n" not in cleaned
    assert len(cleaned) == 40
    assert cleaned.endswith("…")


def test_loopback_endpoints_are_normalized() -> None:
    assert normalize_cdp_endpoint("http://127.0.0.1:9222") == "http://127.0.0.1:9222"
    assert normalize_cdp_endpoint("http://localhost:9223/") == "http://localhost:9223"
    assert normalize_cdp_endpoint("http://[::1]:9224") == "http://[::1]:9224"


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://0.0.0.0:9222",
        "http://192.168.1.10:9222",
        "https://example.com:9222",
        "http://user:pass@127.0.0.1:9222",
        "http://127.0.0.1:80",
        "http://127.0.0.1:9222/devtools",
        "ftp://127.0.0.1:9222",
    ],
)
def test_unsafe_endpoints_are_rejected(endpoint: str) -> None:
    with pytest.raises(BrowserConnectionError):
        normalize_cdp_endpoint(endpoint)


def test_tab_id_validation() -> None:
    assert validate_tab_id("A1B2C3D4E5F6") == "A1B2C3D4E5F6"
    for bad in ("", "x", "../../etc/passwd", "tab id with spaces", "a" * 200):
        with pytest.raises(InvalidTabError):
            validate_tab_id(bad)
