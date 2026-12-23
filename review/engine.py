"""Run Stockfish over a game and return raw results, with no judgement about the moves."""
import os
import sys
from pathlib import Path

import chess.engine

ENGINE_NAME = "stockfish.exe" if sys.platform == "win32" else "stockfish"
ENGINE_PATH = Path(os.environ.get("STOCKFISH_PATH") or Path(__file__).parent.parent / "engine" / ENGINE_NAME)
SECONDS_PER_POSITION = 0.75
PV_LENGTH = 12
ATTEMPTS = 3


def search(engine, board, game):
    """The computer going to sleep mid-search looks like a timeout on waking, so try that position again."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return engine.analyse(board, chess.engine.Limit(time=SECONDS_PER_POSITION), multipv=2, game=game)
        except TimeoutError:
            if attempt == ATTEMPTS:
                raise RuntimeError("Stockfish stopped responding.") from None


def analyse(game, on_progress=lambda done, total: None):
    """One entry per position, including the start: up to two lines, best first, scored for White."""
    boards = [game.board()]
    for move in game.mainline_moves():
        boards.append(boards[-1].copy())
        boards[-1].push(move)

    positions = []
    with chess.engine.SimpleEngine.popen_uci(str(ENGINE_PATH)) as engine:
        engine.configure({"Threads": max(1, (os.cpu_count() or 2) - 2), "Hash": 256})
        for i, board in enumerate(boards):
            lines = []
            if any(board.legal_moves):
                for info in search(engine, board, game):
                    if info.get("pv"):
                        score = info["score"].white()
                        lines.append({"cp": score.score(), "mate": score.mate(), "depth": info.get("depth"),
                                      "pv": [m.uci() for m in info["pv"][:PV_LENGTH]]})
                if not lines:
                    raise RuntimeError(f"Stockfish returned no line for {board.fen()}")
            positions.append(lines)
            on_progress(i + 1, len(boards))
    return positions
