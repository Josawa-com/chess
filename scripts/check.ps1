# Quality gate for NEXUS CHESS AI (PowerShell).

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

uv sync --python 3.12 --group browser
uv run ruff check src tests
uv run mypy
uv run pytest -q
uv run pytest tests/performance -q -s
