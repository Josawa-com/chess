"""Stockfish discovery, PE validation, and checksum handling."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from chess_ai.core.config import EngineSettings
from chess_ai.engine import engine_locator
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.errors import EngineConfigurationError, StockfishNotFoundError


def _fake_exe(path: Path) -> Path:
    path.write_bytes(b"MZ" + b"stockfish-fake" * 10)
    return path


def test_configured_engine_is_used(tmp_path: Path) -> None:
    binary = _fake_exe(tmp_path / "stockfish.exe")
    found = EngineLocator(EngineSettings(stockfish_path=binary)).discover()
    assert found.path == binary.resolve()
    assert found.source == "configuration"
    assert found.pe_header is True
    assert found.verified_checksum is False


def test_configured_missing_engine_is_not_configured(tmp_path: Path) -> None:
    with pytest.raises(StockfishNotFoundError):
        EngineLocator(
            EngineSettings(stockfish_path=tmp_path / "missing.exe")
        ).discover()


def test_non_pe_file_is_rejected(tmp_path: Path) -> None:
    binary = tmp_path / "stockfish.exe"
    binary.write_bytes(b"not a pe executable")
    with pytest.raises(StockfishNotFoundError, match="PE"):
        EngineLocator(EngineSettings(stockfish_path=binary)).discover()


def test_elf_binary_is_accepted_on_posix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = tmp_path / "stockfish"
    binary.write_bytes(b"\x7fELF\x02\x01\x01" + b"fake-stockfish")
    monkeypatch.setattr(engine_locator, "_platform_kind", lambda: "posix")
    found = EngineLocator(EngineSettings(stockfish_path=binary)).discover()
    assert found.path == binary.resolve()
    assert found.pe_header is False


def test_non_elf_file_is_rejected_on_posix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = tmp_path / "stockfish"
    binary.write_bytes(b"#!/bin/sh\necho not-stockfish\n")
    monkeypatch.setattr(engine_locator, "_platform_kind", lambda: "posix")
    with pytest.raises(StockfishNotFoundError, match="ELF"):
        EngineLocator(EngineSettings(stockfish_path=binary)).discover()


def test_window_extension_is_required(tmp_path: Path) -> None:
    binary = _fake_exe(tmp_path / "stockfish.bin")
    with pytest.raises(StockfishNotFoundError, match=".exe"):
        EngineLocator(EngineSettings(stockfish_path=binary)).discover()


def test_expected_checksum_is_enforced(tmp_path: Path) -> None:
    binary = _fake_exe(tmp_path / "stockfish.exe")
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    verified = EngineLocator(
        EngineSettings(stockfish_path=binary, expected_sha256=digest)
    ).discover()
    assert verified.verified_checksum is True

    with pytest.raises(EngineConfigurationError):
        EngineLocator(
            EngineSettings(stockfish_path=binary, expected_sha256="0" * 64)
        ).discover()


def test_candidate_source_is_reported(tmp_path: Path) -> None:
    binary = _fake_exe(tmp_path / "stockfish.exe")
    found = EngineLocator(
        EngineSettings(),
        candidates=[(binary, "explicit-test-location")],
    ).discover()
    assert found.source == "explicit-test-location"


def test_environment_path_has_priority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_binary = _fake_exe(tmp_path / "env-stockfish.exe")
    candidate_binary = _fake_exe(tmp_path / "candidate-stockfish.exe")
    monkeypatch.setenv("STOCKFISH_PATH", str(env_binary))
    found = EngineLocator(
        EngineSettings(),
        candidates=[(candidate_binary, "lower-priority")],
    ).discover()
    assert found.path == env_binary.resolve()
    assert found.source == "environment"
