"""Core configuration, validation, and environment loading."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from chess_ai.errors import ConfigurationError

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
ObservationMode = Literal["dom", "screenshot", "hybrid"]
MouseExecutionMode = Literal["disabled", "dry_run", "enabled"]


def default_data_dir() -> Path:
    """Return a per-user data directory without touching the network."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "NexusChessAI"
    return Path.home() / ".local" / "share" / "NexusChessAI"


def default_chrome_profile_dir() -> Path:
    """Dedicated Chrome profile, separate from the user's main profile."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "NexusChess" / "ChromeProfile"
    return Path.home() / ".local" / "share" / "NexusChess" / "ChromeProfile"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ObserverSettings(_StrictModel):
    """Bounded MutationObserver behavior. Values are deliberately conservative."""

    batch_interval_ms: int = Field(default=150, ge=25, le=2000)
    max_events_per_batch: int = Field(default=50, ge=1, le=200)
    queue_size: int = Field(default=500, ge=25, le=10_000)
    dedupe_window_ms: int = Field(default=500, ge=0, le=10_000)
    max_text_length: int = Field(default=160, ge=20, le=1000)
    max_events_kept: int = Field(default=200, ge=10, le=2000)
    max_events_per_second: int = Field(default=500, ge=10, le=5000)
    include_iframes: bool = True
    include_shadow_dom: bool = True


class BrowserSettings(_StrictModel):
    """Chrome/CDP configuration for the managed browser."""

    chrome_executable: Path | None = None
    debug_host: Literal["127.0.0.1", "localhost", "::1"] = "127.0.0.1"
    debug_port: int = Field(default=9222, ge=1024, le=65535)
    user_data_dir: Path | None = None
    headless: bool = False
    connection_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    startup_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    shutdown_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    request_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    page_load_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    observation_mode: ObservationMode = "dom"
    max_tabs: int = Field(default=16, ge=1, le=32)
    observer: ObserverSettings = Field(default_factory=ObserverSettings)

    @field_validator("chrome_executable", "user_data_dir", mode="before")
    @classmethod
    def _expand_path(cls, value: object) -> object:
        if value in (None, ""):
            return None
        if isinstance(value, Path):
            return value.expanduser()
        if isinstance(value, str):
            return Path(value).expanduser()
        return value

    @property
    def cdp_endpoint(self) -> str:
        host = f"[{self.debug_host}]" if ":" in self.debug_host else self.debug_host
        return f"http://{host}:{self.debug_port}"


class EngineSettings(_StrictModel):
    """Local Stockfish process and analysis settings."""

    stockfish_path: Path | None = None
    extra_search_paths: tuple[Path, ...] = ()
    expected_sha256: str | None = None
    threads: int = Field(default=2, ge=1, le=64)
    hash_mb: int = Field(default=128, ge=16, le=4096)
    multipv: int = Field(default=1, ge=1, le=10)
    show_wdl: bool = True
    skill_level: int | None = Field(default=None, ge=0, le=20)
    analysis_time_limit_seconds: float = Field(default=2.0, gt=0, le=60)
    analysis_depth: int = Field(default=18, ge=1, le=60)
    analysis_nodes: int | None = Field(default=None, ge=1)
    startup_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    shutdown_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    analysis_timeout_grace_seconds: float = Field(default=3.0, ge=0, le=30)

    @field_validator("stockfish_path", mode="before")
    @classmethod
    def _expand_engine_path(cls, value: object) -> object:
        if value in (None, ""):
            return None
        if isinstance(value, Path):
            return value.expanduser()
        if isinstance(value, str):
            return Path(value).expanduser()
        return value

    @field_validator("extra_search_paths", mode="before")
    @classmethod
    def _expand_search_paths(cls, value: object) -> object:
        if value in (None, ""):
            return ()
        if isinstance(value, str):
            return (Path(value).expanduser(),)
        if isinstance(value, (list, tuple)):
            return tuple(
                item.expanduser() if isinstance(item, Path) else Path(str(item)).expanduser()
                for item in value
            )
        return value


class ChessSettings(_StrictModel):
    """Chess input bounds and defaults."""

    max_fen_chars: int = Field(default=500, ge=50, le=5000)
    max_pgn_chars: int = Field(default=1_000_000, ge=100, le=10_000_000)
    max_history_moves: int = Field(default=2000, ge=1, le=20_000)
    position_only_default_side: Literal["white", "black"] = "white"


class PerceptionSettings(_StrictModel):
    """Vision pipeline settings."""

    screenshot_interval_ms: int = Field(default=500, ge=100, le=10_000)
    board_confidence_threshold: float = Field(default=0.90, ge=0.0, le=1.0)
    piece_confidence_threshold: float = Field(default=0.48, ge=0.0, le=1.0)
    board_theme: str = "standard"
    board_light_color: str = "#f0d9b5"
    board_dark_color: str = "#b58863"
    board_color_tolerance: int = Field(default=45, ge=5, le=150)
    max_frame_bytes: int = Field(default=8 * 1024 * 1024, ge=1024)
    capture_monitor: str | None = None


class ExecutionSettings(_StrictModel):
    """Guarded local mouse execution settings."""

    mouse_execution_mode: MouseExecutionMode = "disabled"
    require_verification: bool = True
    dry_run: bool = True
    action_delay_ms: int = Field(default=30, ge=0, le=5000)
    click_settle_ms: int = Field(default=150, ge=0, le=5000)
    click_move_delay_ms: int = Field(default=60, ge=0, le=1000)
    click_hold_ms: int = Field(default=60, ge=0, le=2000)
    input_timeout_ms: int = Field(default=2000, ge=100, le=10_000)
    verification_timeout_ms: int = Field(default=3000, ge=100, le=30_000)
    max_actions_per_minute: int = Field(default=30, ge=1, le=600)
    allowed_origins: tuple[str, ...] = ("http://127.0.0.1", "http://localhost")
    authorization_ttl_seconds: float = Field(default=60.0, gt=0, le=3600)
    require_calibration: bool = True
    click_strategy: Literal["click", "drag"] = "click"


class GameSettings(_StrictModel):
    """Phase 5 autonomous session and game-loop settings."""

    mode: Literal[
        "observe_only",
        "analysis_only",
        "authorized_sandbox_execution",
    ] = "observe_only"
    fixture_url: str = "http://127.0.0.1:8765/index.html"
    analysis_time_s: float = Field(default=1.5, gt=0, le=60)
    multipv: int = Field(default=1, ge=1, le=3)
    stable_observations: int = Field(default=2, ge=2, le=5)
    stable_interval_ms: int = Field(default=150, ge=50, le=2000)
    observation_timeout_s: float = Field(default=10.0, gt=0, le=120)
    opponent_timeout_s: float = Field(default=300.0, gt=0, le=3600)
    idle_poll_ms: int = Field(default=1000, ge=250, le=5000)
    max_cycles: int = Field(default=200, ge=1, le=2000)
    max_plies: int = Field(default=400, ge=1, le=4000)
    max_recoveries: int = Field(default=3, ge=0, le=20)
    auto_calibrate_local: bool = True
    close_engine_on_stop: bool = True
    control_poll_ms: int = Field(default=250, ge=50, le=2000)


class SafetySettings(_StrictModel):
    """Safety controls for the local process and persisted latch."""

    emergency_stop_enabled: bool = True
    emergency_stop_file: Path | None = None
    require_loopback_only: bool = True

    @field_validator("emergency_stop_file", mode="before")
    @classmethod
    def _expand_latch_path(cls, value: object) -> object:
        if value in (None, ""):
            return None
        if isinstance(value, Path):
            return value.expanduser()
        if isinstance(value, str):
            return Path(value).expanduser()
        return value


class LoggingSettings(_StrictModel):
    """Structured logging; file logging is enabled, console logging is opt-in."""

    level: LogLevel = "INFO"
    json_logs: bool = True
    console: bool = False
    file_name: str = "chess-ai.log"


class StorageSettings(_StrictModel):
    """SQLite location. Defaults below the data directory."""

    database_path: Path | None = None

    @field_validator("database_path", mode="before")
    @classmethod
    def _expand_database_path(cls, value: object) -> object:
        if value in (None, ""):
            return None
        if isinstance(value, Path):
            return value.expanduser()
        if isinstance(value, str):
            return Path(value).expanduser()
        return value


class Settings(BaseSettings):
    """Resolved application settings.

    Precedence: defaults < `.env` < environment variables. Nested values use
    ``CHESS_AI_<SECTION>__<FIELD>``. Unknown fields are rejected so a typo never
    silently disables a safety control.
    """

    model_config = SettingsConfigDict(
        env_prefix="CHESS_AI_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="forbid",
        case_sensitive=False,
    )

    data_dir: Path = Field(default_factory=default_data_dir)
    browser: BrowserSettings = Field(default_factory=BrowserSettings)
    chess: ChessSettings = Field(default_factory=ChessSettings)
    engine: EngineSettings = Field(default_factory=EngineSettings)
    perception: PerceptionSettings = Field(default_factory=PerceptionSettings)
    execution: ExecutionSettings = Field(default_factory=ExecutionSettings)
    game: GameSettings = Field(default_factory=GameSettings)
    safety: SafetySettings = Field(default_factory=SafetySettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)

    @field_validator("data_dir", mode="before")
    @classmethod
    def _expand_data_dir(cls, value: object) -> object:
        if isinstance(value, Path):
            return value.expanduser()
        if isinstance(value, str):
            return Path(value).expanduser()
        return value

    @model_validator(mode="after")
    def _resolve_derived_paths(self) -> Settings:
        data_dir = self.data_dir
        if not data_dir.is_absolute():
            data_dir = (Path.cwd() / data_dir).resolve()
        object.__setattr__(self, "data_dir", data_dir)

        browser = self.browser
        user_data_dir = browser.user_data_dir or default_chrome_profile_dir()
        if not user_data_dir.is_absolute():
            user_data_dir = (Path.cwd() / user_data_dir).resolve()
        _reject_main_chrome_profile(user_data_dir)
        object.__setattr__(
            self,
            "browser",
            browser.model_copy(update={"user_data_dir": user_data_dir}),
        )

        if self.storage.database_path is None:
            object.__setattr__(
                self,
                "storage",
                self.storage.model_copy(update={"database_path": data_dir / "chess-ai.db"}),
            )

        if self.safety.emergency_stop_file is None:
            object.__setattr__(
                self,
                "safety",
                self.safety.model_copy(update={"emergency_stop_file": data_dir / "EMERGENCY_STOP"}),
            )
        return self

    @property
    def database_path(self) -> Path:
        assert self.storage.database_path is not None
        return self.storage.database_path

    @property
    def emergency_stop_path(self) -> Path:
        assert self.safety.emergency_stop_file is not None
        return self.safety.emergency_stop_file

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)

    def safe_dump(self) -> dict[str, Any]:
        """Return JSON-ready settings with secret-like keys redacted."""
        payload = self.model_dump(mode="json")
        return cast(dict[str, Any], _redact(payload))


def load_settings() -> Settings:
    """Load settings and convert validation errors to an application error."""
    try:
        return Settings()
    except Exception as exc:
        raise ConfigurationError(
            "configuration is invalid; check CHESS_AI_* environment variables and .env"
        ) from exc


def _reject_main_chrome_profile(path: Path) -> None:
    normalized = str(path).replace("\\", "/").lower()
    forbidden_fragments = (
        "google/chrome/user data",
        "google/chrome/user data/",
        "/chrome/user data",
    )
    if any(fragment in normalized for fragment in forbidden_fragments):
        raise ValueError(
            "browser.user_data_dir must be a dedicated profile, not the main Chrome profile"
        )


def _redact(value: Any) -> Any:
    secret_tokens = ("password", "cookie", "token", "secret", "api_key", "authorization")
    if isinstance(value, dict):
        return {
            key: "[redacted]" if any(token in str(key).lower() for token in secret_tokens)
            else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value
