const GLYPHS = { K: "♚", Q: "♛", R: "♜", B: "♝", N: "♞", P: "♟" };
const boardEl = document.getElementById("board");
const topLabel = document.getElementById("top-label");
const bottomLabel = document.getElementById("bottom-label");
const turnLabel = document.getElementById("turn-label");
const statusLabel = document.getElementById("status-label");
const messageEl = document.getElementById("message");
const errorEl = document.getElementById("error");
const engineEl = document.getElementById("engine");
const playerHistoryEl = document.getElementById("player-history");
const botHistoryEl = document.getElementById("bot-history");
const filesTop = document.getElementById("files-top");
const filesBottom = document.getElementById("files-bottom");
const ranksLeft = document.getElementById("ranks-left");
const ranksRight = document.getElementById("ranks-right");
const retryBtn = document.getElementById("retry");
const promotionEl = document.getElementById("promotion");
const buttons = {
  white: document.getElementById("play-white"),
  black: document.getElementById("play-black"),
  newGame: document.getElementById("new-game"),
  undo: document.getElementById("undo"),
  resign: document.getElementById("resign"),
  retry: retryBtn,
};

let state = null;
let selected = null;
let busy = false;
let busyLabel = "Bot sedang berpikir...";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function colorName(color) {
  return color === "white" ? "PUTIH" : "HITAM";
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    cache: "no-store",
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });
  let payload = {};
  try { payload = await response.json(); } catch (_) { /* noop */ }
  if (!response.ok) {
    throw new Error(payload.error || `HTTP ${response.status}`);
  }
  return payload;
}

function setBusy(value, text = "Bot sedang berpikir...") {
  busy = value;
  if (value && text) {
    busyLabel = text;
    turnLabel.textContent = text;
  }
  for (const button of Object.values(buttons)) {
    if (button) button.disabled = value;
  }
}

function showError(message) {
  if (!message) {
    errorEl.hidden = true;
    errorEl.textContent = "";
    return;
  }
  errorEl.hidden = false;
  errorEl.textContent = message;
}

function renderCoordinates() {
  if (!state) return;
  // The board is the player's normal view rotated 180 degrees, so the file
  // order depends on the player's color.
  const files = state.player_color === "white"
    ? ["h", "g", "f", "e", "d", "c", "b", "a"]
    : ["a", "b", "c", "d", "e", "f", "g", "h"];
  const ranks = state.player_color === "white"
    ? [1, 2, 3, 4, 5, 6, 7, 8]
    : [8, 7, 6, 5, 4, 3, 2, 1];
  filesTop.replaceChildren(...files.map((file) => {
    const span = document.createElement("span");
    span.textContent = file;
    return span;
  }));
  filesBottom.replaceChildren(...files.map((file) => {
    const span = document.createElement("span");
    span.textContent = file;
    return span;
  }));
  ranksLeft.replaceChildren(...ranks.map((rank) => {
    const span = document.createElement("span");
    span.textContent = String(rank);
    return span;
  }));
  ranksRight.replaceChildren(...ranks.map((rank) => {
    const span = document.createElement("span");
    span.textContent = String(rank);
    return span;
  }));
}

function renderBoard() {
  const legalTargets = new Set(
    (state.legal || [])
      .filter((move) => move.from === selected)
      .map((move) => move.to)
  );
  const lastMove = state.last_move || {};
  const lastFrom = lastMove.from;
  const lastTo = lastMove.to;
  const lastBy = lastMove.by;

  boardEl.innerHTML = "";
  for (const row of state.rows || []) {
    for (const cell of row) {
      const square = document.createElement("div");
      square.className = `square ${cell.light ? "light" : "dark"}`;
      square.dataset.square = cell.square;
      square.setAttribute("role", "gridcell");
      square.setAttribute("aria-label", `Kotak ${cell.square}`);
      if (cell.square === selected) square.classList.add("selected");
      if (legalTargets.has(cell.square)) square.classList.add("target");
      if (cell.square === lastFrom && lastBy === "player") {
        square.classList.add("player-from");
      }
      if (cell.square === lastFrom && lastBy === "bot") {
        square.classList.add("bot-from");
      }
      if (cell.square === lastTo) square.classList.add("last-to");
      if (cell.piece) {
        const span = document.createElement("span");
        span.className = `piece ${cell.piece[0]}`;
        span.textContent = GLYPHS[cell.piece[1]] || "?";
        span.setAttribute("aria-hidden", "true");
        square.appendChild(span);
      }
      square.addEventListener("click", () => onSquare(cell.square, cell.piece));
      boardEl.appendChild(square);
    }
  }
}

function render() {
  if (!state) return;
  const player = state.player_color;
  const bot = state.bot_color;
  topLabel.textContent = `ANDA — ${colorName(player)}`;
  topLabel.className = "side-label player";
  bottomLabel.textContent = `BOT — ${colorName(bot)}`;
  bottomLabel.className = "side-label bot";
  renderCoordinates();
  renderBoard();

  if (!state.game_over) {
    turnLabel.textContent = busy
      ? busyLabel
      : state.player_turn
        ? "Giliran Anda"
        : "Giliran bot";
  } else {
    turnLabel.textContent = "Permainan selesai";
  }
  statusLabel.textContent = state.result
    ? `${state.status} • ${state.result}`
    : state.status || "";

  messageEl.textContent = state.message || "";
  showError(state.engine_error || "");

  if (state.engine) {
    const move = state.engine.move ? ` • ${state.engine.move}` : "";
    const evaluation = state.engine.evaluation ? ` • eval ${state.engine.evaluation}` : "";
    const depth = state.engine.depth ? ` • depth ${state.engine.depth}` : "";
    const time = state.engine.elapsed_seconds
      ? ` • ${Number(state.engine.elapsed_seconds).toFixed(2)} s`
      : "";
    engineEl.textContent = `${state.engine.name}${move}${evaluation}${depth}${time}`;
  } else {
    engineEl.textContent = state.engine_available
      ? `${state.engine_label} siap. Menunggu langkah bot.`
      : "Stockfish tidak ditemukan. Periksa CHESS_AI_ENGINE__STOCKFISH_PATH.";
  }

  playerHistoryEl.textContent = formatHistory(state.player_history || []);
  botHistoryEl.textContent = formatHistory(state.bot_history || []);
  retryBtn.hidden = !state.engine_error || state.game_over;
}

function formatHistory(history) {
  if (!history.length) return "Belum ada langkah.";
  return history.map((san, index) => `${index + 1}. ${san}`).join(" ");
}

async function animateMove(from, to) {
  if (!from || !to) return;
  const sourceCell = boardEl.querySelector(`.square[data-square="${from}"]`);
  const targetPiece = boardEl.querySelector(`.square[data-square="${to}"] .piece`);
  if (!sourceCell || !targetPiece) return;
  const sourceRect = sourceCell.getBoundingClientRect();
  const targetRect = targetPiece.getBoundingClientRect();
  const dx = sourceRect.left + sourceRect.width / 2 - (targetRect.left + targetRect.width / 2);
  const dy = sourceRect.top + sourceRect.height / 2 - (targetRect.top + targetRect.height / 2);
  // Place the piece on its origin square before the browser paints, then slide it
  // to the destination. This avoids a one-frame flash at the target square.
  targetPiece.style.transition = "none";
  targetPiece.style.transform = `translate(${dx}px, ${dy}px)`;
  void targetPiece.getBoundingClientRect();
  await new Promise((resolve) => {
    requestAnimationFrame(() => {
      targetPiece.style.transition = "transform 240ms cubic-bezier(.22,.61,.36,1)";
      targetPiece.style.transform = "translate(0, 0)";
      targetPiece.classList.add("arriving");
      setTimeout(resolve, 250);
    });
  });
}

async function startGame(color) {
  setBusy(true, color === "black" ? "Bot bergerak lebih dulu..." : "Menyiapkan papan...");
  selected = null;
  try {
    state = await api("/api/start", {
      method: "POST",
      body: JSON.stringify({ color }),
    });
    showError("");
    render();
    if (!state.game_over && !state.player_turn) {
      await requestBot(500);
    }
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
    render();
  }
}

async function requestBot(delay = 0) {
  if (delay) await sleep(delay);
  if (!state || state.game_over || state.player_turn) return;
  setBusy(true, "Bot sedang berpikir...");
  try {
    state = await api("/api/bot", { method: "POST", body: "{}" });
    const last = state.last_move;
    render();
    showError("");
    if (last && last.by === "bot") await animateMove(last.from, last.to);
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
    render();
  }
}

async function onSquare(square, piece) {
  if (!state || busy || state.game_over) return;
  if (!state.player_turn) return;

  if (selected === square) {
    selected = null;
    render();
    return;
  }

  if (selected) {
    const candidates = (state.legal || []).filter(
      (move) => move.from === selected && move.to === square
    );
    if (candidates.length) {
      const needsPromotion = candidates.some((move) => move.promotion);
      await sendMove(selected, square, needsPromotion ? promotionEl.value : null);
      return;
    }
  }

  if (piece && piece[0] === state.player_color[0]) {
    selected = square;
  } else {
    selected = null;
  }
  render();
}

async function sendMove(from, to, promotion) {
  setBusy(true, "Langkah Anda...");
  selected = null;
  try {
    state = await api("/api/move", {
      method: "POST",
      body: JSON.stringify({ from, to, promotion }),
    });
    render();
    showError("");
    await animateMove(from, to);
    if (!state.game_over && !state.player_turn) {
      // Give the player's move a clear, visible pause before the bot replies.
      await sleep(300);
      await requestBot();
    }
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
    render();
  }
}

async function command(path) {
  setBusy(true, "Memproses...");
  try {
    state = await api(path, { method: "POST", body: "{}" });
    selected = null;
    showError("");
    render();
    if (!state.game_over && !state.player_turn) {
      await requestBot(350);
    }
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
    render();
  }
}

buttons.white.addEventListener("click", () => startGame("white"));
buttons.black.addEventListener("click", () => startGame("black"));
buttons.newGame.addEventListener("click", () => startGame(state?.player_color || "white"));
buttons.undo.addEventListener("click", () => command("/api/undo"));
buttons.resign.addEventListener("click", () => command("/api/resign"));
buttons.retry.addEventListener("click", () => requestBot());

fetch("/api/state", { cache: "no-store" })
  .then((response) => response.json())
  .then((payload) => {
    state = payload;
    render();
  })
  .catch((error) => showError(error.message));
