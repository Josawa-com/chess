"""Verified Stockfish executable discovery."""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
from collections.abc import Iterable
from pathlib import Path

from chess_ai.core.config import EngineSettings
from chess_ai.engine.engine_models import EngineInstallation
from chess_ai.errors import EngineConfigurationError, StockfishNotFoundError

_ELF_MAGIC = b"\x7fELF"
_MACHO_MAGICS = {
    b"\xcf\xfa\xed\xfe",
    b"\xce\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
}


def _platform_kind() -> str:
    """Classify the host platform without depending on mutable ``os.name``."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "darwin"
    return "posix"


class EngineLocator:
    """Find and validate a Stockfish executable for the current platform."""

    def __init__(
        self,
        settings: EngineSettings,
        *,
        candidates: Iterable[tuple[Path, str]] | None = None,
    ) -> None:
        self._settings = settings
        self._candidates = (
            list(candidates) if candidates is not None else self._default_candidates()
        )

    def discover(self) -> EngineInstallation:
        checked: list[str] = []
        configured = self._settings.stockfish_path
        if configured is not None:
            candidate = configured.expanduser()
            checked.append(f"configured: {candidate}")
            if not candidate.is_file():
                raise StockfishNotFoundError(
                    "configured Stockfish executable does not exist",
                    details={
                        "path": str(candidate),
                        "hint": "fix CHESS_AI_ENGINE__STOCKFISH_PATH or remove it to use discovery",
                    },
                )
            return self._validate(candidate, "configuration")

        env_value = os.environ.get("STOCKFISH_PATH") or os.environ.get("STOCKFISH_BINARY")
        if env_value:
            checked.append(f"environment: {env_value}")
            candidate = Path(env_value).expanduser()
            if candidate.is_file():
                return self._validate(candidate, "environment")

        for path, source in self._candidates:
            checked.append(f"{source}: {path}")
            if path.is_file():
                return self._validate(path, source)

        raise StockfishNotFoundError(
            "Stockfish was not found",
            details={
                "checked": "; ".join(checked[:20]),
                "hint": (
                    "place stockfish (stockfish.exe on Windows) in "
                    "engines/stockfish/ or set "
                    "CHESS_AI_ENGINE__STOCKFISH_PATH"
                ),
            },
        )

    def _validate(self, path: Path, source: str) -> EngineInstallation:
        resolved = path.resolve()
        kind = _platform_kind()
        if kind == "windows" and resolved.suffix.lower() != ".exe":
            raise StockfishNotFoundError(
                "Stockfish executable must use the .exe extension on Windows",
                details={"path": str(resolved)},
            )
        try:
            with resolved.open("rb") as handle:
                header = handle.read(4)
        except OSError as exc:
            raise StockfishNotFoundError(
                "Stockfish executable could not be read",
                details={"path": str(resolved), "error": str(exc)},
            ) from exc
        if kind == "windows":
            expected_label = "Windows PE"
            valid_header = header.startswith(b"MZ")
        elif kind == "darwin":
            expected_label = "Mach-O"
            valid_header = header in _MACHO_MAGICS
        else:
            expected_label = "ELF"
            valid_header = header.startswith(_ELF_MAGIC)
        if not valid_header:
            raise StockfishNotFoundError(
                f"Stockfish file is not a valid {expected_label} executable",
                details={"path": str(resolved)},
            )
        digest = self._sha256(resolved)
        expected = (self._settings.expected_sha256 or "").strip().lower()
        if expected and digest != expected:
            raise EngineConfigurationError(
                "Stockfish executable checksum does not match the configured digest",
                details={"sha256": digest, "expected": expected, "path": str(resolved)},
            )
        return EngineInstallation(
            path=resolved,
            source=source,
            sha256=digest,
            pe_header=header.startswith(b"MZ"),
            verified_checksum=bool(expected),
        )

    def _default_candidates(self) -> list[tuple[Path, str]]:
        candidates: list[tuple[Path, str]] = []
        for extra in self._settings.extra_search_paths:
            candidates.extend(self._expand_path(extra, "configured search path"))

        roots = [Path.cwd()]
        package_root = Path(__file__).resolve().parents[3]
        if package_root != Path.cwd():
            roots.append(package_root)
        for root in roots:
            candidates.extend(self._engine_dir_candidates(root / "engines" / "stockfish"))

        for env_name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(env_name)
            if base:
                directory = Path(base) / "Stockfish"
                candidates.extend(self._engine_dir_candidates(directory))
        home = Path.home() / "stockfish"
        candidates.extend(self._engine_dir_candidates(home))

        for executable in ("stockfish.exe", "stockfish"):
            found = shutil.which(executable)
            if found:
                candidates.append((Path(found), "PATH"))
        return candidates

    @staticmethod
    def _expand_path(path: Path, source: str) -> list[tuple[Path, str]]:
        resolved = path.expanduser()
        if resolved.is_file():
            return [(resolved, source)]
        if resolved.is_dir():
            return EngineLocator._engine_dir_candidates(resolved, source)
        return [(resolved, source)]

    @staticmethod
    def _engine_dir_candidates(
        directory: Path,
        source: str = "engines/stockfish",
    ) -> list[tuple[Path, str]]:
        if not directory.is_dir():
            return []
        windows = _platform_kind() == "windows"
        direct_name = "stockfish.exe" if windows else "stockfish"
        direct = directory / direct_name
        patterns = ("stockfish*.exe",) if windows else ("stockfish", "stockfish-*")
        result: list[tuple[Path, str]] = []
        seen: set[Path] = set()
        if direct.is_file():
            result.append((direct, source))
            seen.add(direct)
        for pattern in patterns:
            for path in sorted(directory.rglob(pattern)):
                if path.is_file() and path not in seen:
                    result.append((path, source))
                    seen.add(path)
        return result

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
