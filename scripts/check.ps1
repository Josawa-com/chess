# Quality gate for NEXUS CHESS AI (PowerShell).

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

uv sync --python 3.12
uv run ruff check src tests
uv run mypy
uv run pytest -q
