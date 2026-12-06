const GLYPHS = { K: "♚", Q: "♛", R: "♜", B: "♝", N: "♞", P: "♟" };
const boardEl = document.getElementById("board");
const topLabel = document.getElementById("top-label");
const bottomLabel = document.getElementById("bottom-label");
const turnLabel = document.getElementById("turn-label");
const statusLabel = document.getElementById("status-label");
const messageEl = document.getElementById("message");
const errorEl = document.getElementById("error");
const engineEl = document.getElementById("engine");
const historyEl = document.getElementById("history");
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
  for (const button of Object.values(buttons)) {
    if (button) button.disabled = value;
  }
  if (value) {
    turnLabel.textContent = text;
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

function render() {
  if (!state) return;
  const player = state.player_color;
  const bot = state.bot_color;
  topLabel.textContent = `ANDA — ${colorName(player)}`;
  topLabel.className = "side-label player";
  bottomLabel.textContent = `BOT — ${colorName(bot)}`;
  bottomLabel.className = "side-label bot";

  const legalTargets = new Set(
    (state.legal || [])
      .filter((move) => move.from === selected)
      .map((move) => move.to)
  );
  const lastFrom = state.last_move?.from;
  const lastTo = state.last_move?.to;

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
      if (cell.square === lastFrom) square.classList.add("last-from");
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

  if (!state.game_over) {
    turnLabel.textContent = busy
      ? "Bot sedang berpikir..."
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

  historyEl.textContent = formatHistory(state.history || []);
  retryBtn.hidden = !state.engine_error || state.game_over;
}

function formatHistory(history) {
  if (!history.length) return "Belum ada langkah.";
  const chunks = [];
  for (let index = 0; index < history.length; index += 2) {
    const number = Math.floor(index / 2) + 1;
    const white = history[index] || "";
    const black = history[index + 1] || "";
    chunks.push(`${number}. ${white}${black ? ` ${black}` : ""}`);
  }
  return chunks.join("  ");
}

async function startGame(color) {
  setBusy(true, color === "black" ? "Bot putih menyiapkan langkah..." : "Menyiapkan papan...");
  selected = null;
  try {
    state = await api("/api/start", {
      method: "POST",
      body: JSON.stringify({ color }),
    });
    showError("");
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
  setBusy(true, "Bot sedang berpikir...");
  try {
    state = await api("/api/move", {
      method: "POST",
      body: JSON.stringify({ from, to, promotion }),
    });
    selected = null;
    showError("");
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
    busy = false;
    render();
  }
}

async function command(path) {
  setBusy(true, "Memproses...");
  try {
    state = await api(path, { method: "POST", body: "{}" });
    selected = null;
    showError("");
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
buttons.retry.addEventListener("click", () => command("/api/retry"));

fetch("/api/state", { cache: "no-store" })
  .then((response) => response.json())
  .then((payload) => {
    state = payload;
    render();
  })
  .catch((error) => showError(error.message));
