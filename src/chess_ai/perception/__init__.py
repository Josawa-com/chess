"""Screen capture, board detection, calibration, and vision perception."""

from chess_ai.perception.board_detector import BoardDetector
from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.calibration import CalibrationManager
from chess_ai.perception.perception_manager import PerceptionManager
from chess_ai.perception.piece_recognition import PieceRecognizer
from chess_ai.perception.screen_capture import ScreenCapture

__all__ = [
    "BoardDetector",
    "BoardGeometry",
    "CalibrationManager",
    "PerceptionManager",
    "PieceRecognizer",
    "ScreenCapture",
]
