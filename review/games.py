"""Reading PGNs: validation, identity and headers."""
import hashlib
import io
from functools import lru_cache

import chess.pgn


MAX_MOVES = 1000  # by both sides together, and far longer than real games


class BadPgn(ValueError):
    pass


def _read(pgn):
    return chess.pgn.read_game(io.StringIO(pgn.strip()))


def parse(pgn):
    game = _read(pgn)
    if game is None:
        raise BadPgn("That doesn't look like a PGN.")
    if game.headers.get("Variant", "Standard").lower() not in ("standard", "chess", "from position"):
        raise BadPgn("Only standard chess is supported.")
    if game.errors:
        raise BadPgn(f"The PGN has a move that can't be read ({str(game.errors[0]).split(' in ')[0]}).")
    moves = list(game.mainline_moves())
    if not moves or not all(moves):
        raise BadPgn("That PGN has no moves to review.")
    if len(moves) > MAX_MOVES:
        raise BadPgn("That game is too long to review.")
    return game


def read_headers(pgn):
    return chess.pgn.read_headers(io.StringIO(pgn))


def game_id(game):
    """The same chess.com game always gets the same ID, whether it was fetched or pasted.
    The moves are part of it, so a made-up game can't take a real one's place by copying its link."""
    h = game.headers
    link = h.get("Link", "")
    who = [link] if "chess.com/" in link else [h.get(k, "") for k in ("White", "Black", "Date", "UTCTime")]
    key = "|".join([*who, h.get("FEN", ""), *(m.uci() for m in game.mainline_moves())])
    return hashlib.sha256(key.encode()).hexdigest()[:16]


@lru_cache(maxsize=None)
def pgn_id(pgn):
    """game_id() of a PGN that may not be reviewable, such as a variant."""
    return game_id(_read(pgn))


def summary(headers):
    return {"white": headers.get("White", "White"), "black": headers.get("Black", "Black"),
            "whiteElo": headers.get("WhiteElo"), "blackElo": headers.get("BlackElo"),
            "result": headers.get("Result", "*"), "date": headers.get("Date", "").replace(".", "-"),
            "timeControl": headers.get("TimeControl"), "termination": headers.get("Termination")}
