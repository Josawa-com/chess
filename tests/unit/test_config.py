"""Configuration validation and environment precedence tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from chess_ai.core.config import (
    BrowserSettings,
    Settings,
    _redact,
    default_data_dir,
    load_settings,
)


def test_safe_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in list(__import__("os").environ):
        if key.startswith("CHESS_AI_"):
            monkeypatch.delenv(key, raising=False)
    settings = Settings(data_dir=tmp_path / "data")
    assert settings.execution.mouse_execution_mode == "disabled"
    assert settings.browser.debug_host == "127.0.0.1"
    assert settings.browser.debug_port == 9222
    assert settings.browser.user_data_dir is not None
    assert "ChromeProfile" in str(settings.browser.user_data_dir)
    assert settings.browser.headless is False
    assert settings.browser.observer.batch_interval_ms == 150
    assert settings.safety.emergency_stop_enabled is True
    assert str(settings.database_path).endswith("chess-ai.db")
    assert settings.engine.stockfish_path is None
    assert settings.engine.threads == 2
    assert settings.engine.hash_mb == 128
    assert settings.engine.multipv == 1
    assert settings.engine.startup_timeout_seconds == 10.0
    assert settings.chess.max_fen_chars == 500


def test_user_data_dir_is_dedicated_by_default(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    assert settings.browser.user_data_dir is not None
    assert "NexusChess" in str(settings.browser.user_data_dir)
    assert "ChromeProfile" in str(settings.browser.user_data_dir)


def test_main_chrome_profile_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(
            data_dir=tmp_path / "data",
            browser=BrowserSettings(
                user_data_dir=Path("C:/Users/example/AppData/Local/Google/Chrome/User Data")
            ),
        )


def test_remote_debugging_cannot_bind_publicly() -> None:
    with pytest.raises(ValidationError):
        BrowserSettings(debug_host="0.0.0.0")  # type: ignore[arg-type]


def test_invalid_debug_port_is_rejected() -> None:
    with pytest.raises(ValidationError):
        BrowserSettings(debug_port=80)


def test_environment_nested_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "env-data"))
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", "9444")
    monkeypatch.setenv("CHESS_AI_ENGINE__THREADS", "4")
    monkeypatch.setenv("CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE", "dry_run")
    settings = Settings()
    assert settings.data_dir == tmp_path / "env-data"
    assert settings.browser.debug_port == 9444
    assert settings.engine.threads == 4
    assert settings.execution.mouse_execution_mode == "dry_run"


def test_load_settings_wraps_invalid_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", "not-a-port")
    with pytest.raises(Exception) as excinfo:
        load_settings()
    assert "configuration is invalid" in str(excinfo.value)


def test_ensure_directories_creates_runtime_paths(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    settings.ensure_directories()
    assert settings.data_dir.is_dir()
    assert settings.logs_dir.is_dir()
    assert settings.database_path.parent.is_dir()


def test_safe_dump_redacts_secret_like_values() -> None:
    payload = {"password": "hunter2", "nested": {"cookie": "abc", "safe": "ok"}}
    redacted = _redact(payload)
    assert redacted["password"] == "[redacted]"
    assert redacted["nested"]["cookie"] == "[redacted]"
    assert redacted["nested"]["safe"] == "ok"


def test_default_data_dir_is_per_user() -> None:
    assert "NexusChessAI" in str(default_data_dir())
