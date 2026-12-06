window.CHESS_SCENARIOS = {
  start: {
    initial: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    current: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    moves: [], side: "white", status: "normal"
  },
  normal: {
    initial: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    current: "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2",
    moves: ["e4", "e5", "Nf3"], side: "black", status: "normal"
  },
  capture: {
    initial: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    current: "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2",
    moves: ["e4", "d5", "exd5"], side: "black", status: "normal"
  },
  check: {
    initial: "4k3/8/8/8/8/8/4R3/4K3 b - - 0 1",
    current: "4k3/8/8/8/8/8/4R3/4K3 b - - 0 1",
    moves: [], side: "black", status: "check"
  },
  checkmate: {
    initial: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    current: "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3",
    moves: ["f3", "e5", "g4", "Qh4#"], side: "white", status: "checkmate"
  },
  castling: {
    initial: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    current: "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQ1RK1 b kq - 5 4",
    moves: ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O"], side: "black", status: "normal"
  },
  en_passant: {
    initial: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    current: "rnbqkbnr/1pp1pppp/p2P4/8/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 3",
    moves: ["e4", "a6", "e5", "d5", "exd6"], side: "black", status: "normal"
  },
  promotion: {
    initial: "4k3/1P6/8/8/8/8/6K1/8 w - - 0 1",
    current: "1Q2k3/8/8/8/8/8/6K1/8 b - - 0 1",
    moves: ["b8=Q+"], side: "black", status: "check"
  },
  stalemate: {
    initial: "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
    current: "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
    moves: [], side: "black", status: "stalemate"
  },
  draw: {
    initial: "8/8/8/8/8/8/4K3/7k w - - 100 80",
    current: "8/8/8/8/8/8/4K3/7k w - - 100 80",
    moves: [], side: "white", status: "draw"
  },
  desync: {
    initial: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    current: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    moves: [],
    side: "white",
    status: "desync",
    display: "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2"
  },
  position_only: {
    display: "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2",
    status: "position-only"
  }
};
