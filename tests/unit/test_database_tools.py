"""Database status, integrity, and backup tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from chess_ai.errors import StorageError
from chess_ai.storage.database import Database


async def _database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "chess-ai.db")
    await database.initialize()
    return database


async def test_database_status_and_verify(tmp_path: Path) -> None:
    database = await _database(tmp_path)
    try:
        status = await database.status()
        assert status.exists is True
        assert status.ok is True
        assert status.integrity == "ok"
        assert status.schema_version == 2
        assert status.tables["game_sessions"] == 0
        verified = await database.verify()
        assert verified.ok is True
    finally:
        await database.close()


async def test_missing_database_status_is_not_ok(tmp_path: Path) -> None:
    status = await Database(tmp_path / "missing.db").status()
    assert status.exists is False
    assert status.ok is False
    assert status.integrity == "missing"


async def test_database_backup_is_integrity_checked(tmp_path: Path) -> None:
    database = await _database(tmp_path)
    try:
        backup = await database.backup(tmp_path / "backups" / "copy.db")
        assert backup.is_file()
        copy = Database(backup)
        await copy.initialize()
        copied_status = await copy.status()
        assert copied_status.ok is True
        assert copied_status.tables["game_sessions"] == 0
        await copy.close()
    finally:
        await database.close()


async def test_backup_rejects_missing_or_same_database(tmp_path: Path) -> None:
    missing = Database(tmp_path / "missing.db")
    with pytest.raises(StorageError):
        await missing.backup(tmp_path / "copy.db")
    database = await _database(tmp_path)
    try:
        with pytest.raises(StorageError):
            await database.backup(database.path)
    finally:
        await database.close()
