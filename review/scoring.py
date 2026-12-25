"""Turn raw engine results into labels, accuracy, key moments and explanations."""
import csv
import json
import math
from functools import lru_cache
from pathlib import Path
from statistics import mean

import chess

from .paths import DATA

OPENINGS_DIR = Path(__file__).parent.parent / "openings"
TUNED_PATH = DATA / "accuracy.json"  # written by retune.py, and used instead of the settings that come with the app
TUNED = json.loads((TUNED_PATH if TUNED_PATH.exists() else Path(__file__).parent / "accuracy.json").read_text())
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
PHASES = ["opening", "middlegame", "endgame"]

# Upper limits of expected points lost, from chess.com's support article on move classification.
CUTOFFS = [(0.02, "excellent"), (0.05, "good"), (0.10, "inaccuracy"), (0.20, "mistake"), (1, "blunder")]
MISTAKE = 0.10
# Our own approximations: chess.com does not publish these.
GREAT_GAP = 0.10
LOSING = 0.40
COMPLETELY_WINNING = 0.90
SACRIFICE_NET = 2  # a bishop for a pawn, or a rook for a minor piece


# --- Accuracy, starting from Lichess's formulas (lila AccuracyPercent.scala, scalachess eval.scala) ---

def expected_points(line, colour=chess.WHITE):
    """Expected points for colour, 0 to 1, from a line scored for White."""
    cp = line["cp"] if line["mate"] is None else math.copysign(1000, line["mate"])
    white = 1 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, cp))))
    return white if colour == chess.WHITE else 1 - white


def move_accuracy(loss, decay):
    """Lichess's curve, with a decay tuned by retune.py."""
    if loss <= 0:
        return 100.0
    return max(0.0, min(100.0, 103.1668100711649 * math.exp(-decay * loss * 100) - 2.166924740191411))


def move_losses(whites, turns, counted, colour):
    """Expected points lost on each counted move. whites has one more entry than turns and counted."""
    sign = 1 if colour == chess.WHITE else -1
    return [max(0.0, sign * (whites[i] - whites[i + 1]))
            for i, turn in enumerate(turns) if turn == colour and counted[i]]


def accuracy(losses, decay=TUNED["decay"], power=TUNED["power"]):
    """A plain average of the moves, curved so that it lands near chess.com's score. Perfect play is always 100."""
    if not losses:
        return None
    return 100 * (mean(move_accuracy(loss, decay) for loss in losses) / 100) ** power


def game_accuracy(whites, turns, counted):
    result = {}
    for colour in chess.COLORS:
        score = accuracy(move_losses(whites, turns, counted, colour))
        result[chess.COLOR_NAMES[colour]] = None if score is None else round(score, 1)
    return result


# --- Openings and phases ---

@lru_cache(maxsize=1)
def openings():
    """(every position on a known line, names of the positions that have one)"""
    known, names = set(), {}
    for path in sorted(OPENINGS_DIR.glob("*.tsv")):
        with path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                board = chess.Board()
                for token in row["pgn"].split():
                    if not token.endswith("."):
                        board.push_san(token)
                        known.add(board.epd())
                names[board.epd()] = f"{row['eco']} {row['name']}"
    return known, names


def phase_of(board):
    # shortcut: Lichess also measures how mixed the two armies are; add that if phases start too late.
    pieces = chess.popcount(board.occupied & ~board.pawns & ~board.kings)
    if pieces <= 6:
        return "endgame"
    sparse = (chess.popcount(board.occupied_co[chess.WHITE] & chess.BB_RANK_1) < 4
              or chess.popcount(board.occupied_co[chess.BLACK] & chess.BB_RANK_8) < 4)
    return "middlegame" if pieces <= 10 or sparse else "opening"


# --- Material ---

def pushed(board, move):
    after = board.copy(stack=False)
    after.push(move)
    return after


def captured_value(board, move):
    if board.is_en_passant(move):
        return 1
    piece = board.piece_type_at(move.to_square)
    return VALUES[piece] if piece else 0


def exchange_gain(board, square):
    """Material the side to move wins by capturing on square, if both sides recapture sensibly."""
    captures = list(board.generate_legal_moves(to_mask=chess.BB_SQUARES[square]))
    if not captures or not board.piece_at(square):
        return 0
    move = min(captures, key=lambda m: VALUES[board.piece_type_at(m.from_square)])
    return max(0, captured_value(board, move) - exchange_gain(pushed(board, move), square))


def is_sacrifice(board, move):
    """After move, the opponent can take a piece and we can't win enough back straight away, on any square."""
    taken = captured_value(board, move)
    after = pushed(board, move)
    pieces = after.occupied_co[board.turn] & ~after.pawns & ~after.kings
    for capture in after.generate_legal_moves(to_mask=pieces):
        reply = pushed(after, capture)
        won_back = max(exchange_gain(reply, square) for square in chess.SquareSet(reply.occupied_co[not board.turn]))
        if captured_value(after, capture) - won_back - taken >= SACRIFICE_NET:
            return True
    return False


def balance(board, colour):
    return sum(VALUES[p.piece_type] * (1 if p.color == colour else -1)
               for p in board.piece_map().values() if p.piece_type != chess.KING)


def line_balance(board, moves, colour):
    """Material at the last quiet point of an engine line, so half-finished trades don't count."""
    board = board.copy(stack=False)
    settled = balance(board, colour)
    for move, following in zip(moves, moves[1:]):
        board.push(move)
        if not board.is_capture(following) and not following.promotion:
            settled = balance(board, colour)
    return settled


# --- Labels ---

def classify(ply, previous):
    """ply and previous are the "raw" dicts built in review()."""
    if ply["book"]:
        return "book"
    if ply["forced"]:
        return "forced"
    loss, after, alternative = ply["loss"], ply["after"], ply["alternative"]
    if (ply["sacrifice"] and loss <= 0.02 and after >= 0.5
            and (alternative is None or alternative < COMPLETELY_WINNING)):
        return "brilliant"
    if ply["is_best"]:
        great = ply["gap"] is not None and ply["gap"] >= GREAT_GAP and not ply["recapture"]
        return "great" if great else "best"
    if previous and previous["loss"] >= MISTAKE and loss >= MISTAKE and after >= LOSING:
        return "miss"
    return next(label for limit, label in CUTOFFS if loss <= limit)


NOTES = {
    "forced": "The only legal move.",
    "brilliant": "A sacrifice that works.",
    "great": "The only good move here.",
    "miss": "Misses the chance to punish the last move.",
}


def points(n):
    return f"{n} point{'' if n == 1 else 's'} of material"


def explain(ply, label, board, best_pv, next_pv, left_book):
    parts = ["Leaves the opening book."] if left_book else []
    after = pushed(board, ply["move"])
    if after.is_checkmate():
        parts.append("Checkmate.")
    elif label in NOTES:
        parts.append(NOTES[label])
    if label in ("book", "forced") or ply["is_best"]:
        return " ".join(parts)

    parts.append(f"Best was {board.san(best_pv[0])}.")
    had, has = ply["mate_before"] or 0, ply["mate_after"] or 0  # positive: the mover is mating
    if had > 0 and has <= 0:
        parts.append(f"It missed a forced mate in {had}.")
    elif has < 0 and had >= 0:
        parts.append(f"It allows a forced mate in {-has}.")
    elif ply["loss"] > 0.05:
        now = balance(board, board.turn)
        played = line_balance(after, next_pv, board.turn) - now
        wanted = line_balance(board, best_pv, board.turn) - now
        if played < 0 and played < wanted:
            parts.append(f"This move loses {points(-played)}.")
        elif wanted > 0 and played < wanted:
            parts.append(f"The best line wins {points(wanted)}.")
    return " ".join(parts)


# --- The whole review ---

def final_line(board):
    """Stands in for an engine line once the game is over on the board."""
    if board.is_checkmate():
        return {"cp": None, "mate": -1 if board.turn == chess.WHITE else 1, "over": True}
    return {"cp": 0, "mate": None}


def losses_by_colour(game, positions):
    """What accuracy() needs for each side, straight from the raw results."""
    boards = [game.board(), *(node.board() for node in game.mainline())]
    whites = [expected_points(lines[0] if lines else final_line(board)) for lines, board in zip(positions, boards)]
    turns = [board.turn for board in boards[:-1]]
    counted = [board.legal_moves.count() > 1 for board in boards[:-1]]
    return {name: move_losses(whites, turns, counted, colour)
            for colour, name in ((chess.WHITE, "white"), (chess.BLACK, "black"))}


def eval_text(line):
    if line.get("over"):
        return "#"
    if line["mate"] is not None:
        return f"{'-' if line['mate'] < 0 else ''}M{abs(line['mate'])}"
    return f"{line['cp'] / 100:+.1f}"


def playable(board, pv):
    steps = []
    for move in pv:
        san = board.san(move)
        board = pushed(board, move)
        steps.append({"san": san, "uci": move.uci(), "fen": board.fen()})
    return steps


def clock(node):
    """Seconds left, or None if the PGN doesn't say or the number is absurd."""
    try:
        seconds = node.clock()
    except (OverflowError, ValueError):
        return None
    return seconds if seconds is not None and math.isfinite(seconds) else None


def review(game, positions):
    known, names = openings()
    board = game.board()
    evals = [positions[0][0]]
    raws, plies, turns = [], [], []
    opening, in_book, last_capture, phase = None, True, None, "opening"

    for i, node in enumerate(game.mainline()):
        move, lines, turn, after = node.move, positions[i], board.turn, node.board()
        reply = positions[i + 1][0] if positions[i + 1] else final_line(after)
        evals.append(reply)
        turns.append(turn)
        phase = max(phase, phase_of(board), key=PHASES.index)

        was_book = in_book
        in_book = in_book and after.epd() in known
        if in_book:
            opening = names.get(after.epd(), opening)

        values = [expected_points(line, turn) for line in lines]
        is_best = move.uci() == lines[0]["pv"][0]
        sign = 1 if turn == chess.WHITE else -1
        raw = {
            "move": move, "is_best": is_best, "book": in_book,
            "forced": board.legal_moves.count() == 1,
            "loss": 0.0 if is_best else max(0.0, values[0] - expected_points(reply, turn)),
            "after": expected_points(reply, turn),
            "alternative": max((v for v, line in zip(values, lines) if line["pv"][0] != move.uci()), default=None),
            "gap": values[0] - values[1] if len(values) > 1 else None,
            "recapture": board.is_capture(move) and move.to_square == last_capture,
            "sacrifice": is_sacrifice(board, move),
            "mate_before": lines[0]["mate"] and lines[0]["mate"] * sign,
            "mate_after": reply["mate"] and reply["mate"] * sign,
        }
        label = classify(raw, raws[-1] if raws else None)
        raws.append(raw)
        best_pv = [chess.Move.from_uci(m) for m in lines[0]["pv"]]
        next_pv = [chess.Move.from_uci(m) for m in reply.get("pv", [])]
        plies.append({
            "san": board.san(move), "uci": move.uci(), "fen": after.fen(), "label": label,
            "number": board.fullmove_number, "color": chess.COLOR_NAMES[turn], "phase": phase,
            "white": round(expected_points(reply), 4), "eval": eval_text(reply), "clock": clock(node),
            "line": playable(board, best_pv),
            "text": explain(raw, label, board, best_pv, next_pv, was_book and not in_book and i > 0),
        })
        last_capture = move.to_square if board.is_capture(move) else None
        board = after

    whites = [expected_points(e) for e in evals]
    counted = [not raw["forced"] for raw in raws]
    by_phase = {}
    for name in PHASES:
        index = [i for i, p in enumerate(plies) if p["phase"] == name]
        if index:
            a, b = index[0], index[-1] + 1
            by_phase[name] = game_accuracy(whites[a:b + 1], turns[a:b], counted[a:b])

    def swing(i):
        label = plies[i]["label"]
        if label == "brilliant":
            return 1
        if label == "great":
            return raws[i]["gap"]
        return raws[i]["loss"] if label in ("inaccuracy", "mistake", "blunder", "miss") else 0

    key_moments = sorted(filter(swing, range(len(plies))), key=swing, reverse=True)[:5]
    return {
        "startFen": game.board().fen(), "startWhite": round(whites[0], 4), "startEval": eval_text(evals[0]),
        "opening": opening, "accuracy": game_accuracy(whites, turns, counted), "phases": by_phase,
        "keyMoments": sorted(key_moments), "plies": plies,
    }
