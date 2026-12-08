#!/usr/bin/env bash
# Run the NEXUS trainer on Ubuntu/Linux without the Windows-only CLI surface.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"

if [[ -z "${CHESS_AI_ENGINE__STOCKFISH_PATH:-}" ]]; then
  if command -v stockfish >/dev/null 2>&1; then
    export CHESS_AI_ENGINE__STOCKFISH_PATH="$(command -v stockfish)"
  elif [[ -x /usr/games/stockfish ]]; then
    export CHESS_AI_ENGINE__STOCKFISH_PATH=/usr/games/stockfish
  fi
fi

if [[ -n "${CHESS_AI_ENGINE__STOCKFISH_PATH:-}" ]]; then
  echo "Using Stockfish: $CHESS_AI_ENGINE__STOCKFISH_PATH"
else
  echo "Stockfish not found. Install it with: sudo apt install stockfish" >&2
fi

if command -v uv >/dev/null 2>&1; then
  exec uv run --no-project \
    --with python-chess --with pydantic --with pydantic-settings \
    python -m chess_ai.trainer "$@"
fi

if python3 -c "import chess, pydantic, pydantic_settings" >/dev/null 2>&1; then
  exec python3 -m chess_ai.trainer "$@"
fi

cat >&2 <<'MSG'
python3 or the required packages are missing. Install them with:
  python3 -m venv .venv-trainer
  . .venv-trainer/bin/activate
  pip install python-chess pydantic pydantic-settings
Then run this script again.
MSG
exit 1
