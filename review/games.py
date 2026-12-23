"""Reading PGNs: validation, identity and headers."""
import hashlib
import io

import chess.pgn


class BadPgn(ValueError):
    pass


def parse(pgn):
    game = chess.pgn.read_game(io.StringIO(pgn.strip()))
    if game is None:
        raise BadPgn("That doesn't look like a PGN.")
    if game.headers.get("Variant", "Standard").lower() not in ("standard", "chess", "from position"):
        raise BadPgn("Only standard chess is supported.")
    if game.errors:
        raise BadPgn(f"The PGN has a move that can't be read ({str(game.errors[0]).split(' in ')[0]}).")
    moves = list(game.mainline_moves())
    if not moves or not all(moves):
        raise BadPgn("That PGN has no moves to review.")
    return game


def read_headers(pgn):
    return chess.pgn.read_headers(io.StringIO(pgn))


def game_id(game):
    """The same chess.com game always gets the same ID, whether it was fetched or pasted."""
    h = game.headers
    key = h.get("Link", "")
    if "chess.com/" not in key:
        key = "|".join([h.get("White", ""), h.get("Black", ""), h.get("Date", ""), h.get("UTCTime", ""),
                        h.get("FEN", ""), *(m.uci() for m in game.mainline_moves())])
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def summary(headers):
    return {"white": headers.get("White", "White"), "black": headers.get("Black", "Black"),
            "whiteElo": headers.get("WhiteElo"), "blackElo": headers.get("BlackElo"),
            "result": headers.get("Result", "*"), "date": headers.get("Date", "").replace(".", "-"),
            "timeControl": headers.get("TimeControl"), "termination": headers.get("Termination")}
