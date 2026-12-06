"""Executable architecture rules.

The import graph is parsed from source; documentation alone is not accepted as
proof that boundaries hold.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "chess_ai"

pytestmark = pytest.mark.architecture


def _module_name(path: Path) -> str:
    relative = path.relative_to(SRC.parent).with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _module_files() -> list[Path]:
    return sorted(path for path in SRC.rglob("*.py") if "__pycache__" not in path.parts)


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def _local_imports(path: Path) -> set[str]:
    return {name for name in _imports(path) if name == "chess_ai" or name.startswith("chess_ai.")}


def _violations(package: str, forbidden_prefixes: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for path in (SRC / package).rglob("*.py"):
        for imported in _local_imports(path):
            if any(imported.startswith(prefix) for prefix in forbidden_prefixes):
                found.append(f"{path.relative_to(SRC)} imports {imported}")
    return found


def test_core_does_not_depend_on_adapters_or_interfaces() -> None:
    assert (
        _violations(
            "core",
            (
                "chess_ai.browser",
                "chess_ai.engine",
                "chess_ai.perception",
                "chess_ai.chess",
                "chess_ai.execution",
                "chess_ai.cli",
                "chess_ai.bootstrap",
            ),
        )
        == []
    )


def test_engine_does_not_control_mouse() -> None:
    assert _violations("engine", ("chess_ai.execution", "chess_ai.browser")) == []


def test_browser_does_not_implement_chess_rules() -> None:
    assert _violations("browser", ("chess_ai.chess", "chess_ai.engine")) == []


def test_execution_does_not_choose_chess_strategy() -> None:
    """Execution consumes validated positions; it must not analyze or choose moves."""

    allowed_chess_modules = {
        "chess_ai.chess.board_observation",
        "chess_ai.chess.fen_manager",
        "chess_ai.chess.observation_reconciler",
    }
    found: list[str] = []
    for path in (SRC / "execution").rglob("*.py"):
        for imported in _local_imports(path):
            if imported.startswith("chess_ai.engine") or (
                imported.startswith("chess_ai.chess")
                and imported not in allowed_chess_modules
            ):
                found.append(f"{path.relative_to(SRC)} imports {imported}")
    assert found == []


def test_chess_domain_does_not_import_engines_browser_or_execution() -> None:
    assert (
        _violations(
            "chess",
            ("chess_ai.engine", "chess_ai.browser", "chess_ai.execution", "chess_ai.cli"),
        )
        == []
    )


def test_contracts_are_independent() -> None:
    forbidden = (
        "chess_ai.core",
        "chess_ai.browser",
        "chess_ai.engine",
        "chess_ai.perception",
        "chess_ai.chess",
        "chess_ai.execution",
        "chess_ai.safety",
        "chess_ai.storage",
        "chess_ai.cli",
        "chess_ai.bootstrap",
    )
    imports = _local_imports(SRC / "contracts.py")
    assert not any(imported.startswith(forbidden) for imported in imports)


def test_no_circular_dependencies() -> None:
    graph: dict[str, set[str]] = {}
    for path in _module_files():
        module = _module_name(path)
        local = _local_imports(path)
        known_modules = {_module_name(p) for p in _module_files()}
        graph[module] = {name for name in local if name in known_modules}

    visited: set[str] = set()
    active: set[str] = set()
    cycle: list[str] = []

    def visit(node: str) -> bool:
        if node in active:
            cycle.append(node)
            return True
        if node in visited:
            return False
        active.add(node)
        for imported in graph.get(node, set()):
            if visit(imported):
                cycle.append(node)
                return True
        active.remove(node)
        visited.add(node)
        return False

    for module in graph:
        if visit(module):
            break
    assert cycle == [], f"circular dependency: {' -> '.join(reversed(cycle))}"
