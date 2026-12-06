"""Local browser-based chess training against a strong local Stockfish bot."""

from chess_ai.trainer.engine import BotMove, StockfishBot
from chess_ai.trainer.game import TrainerGame
from chess_ai.trainer.server import TrainerServer

__all__ = ["BotMove", "StockfishBot", "TrainerGame", "TrainerServer"]
