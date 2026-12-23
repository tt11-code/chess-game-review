"""chess.com's public Published-Data API, called one request at a time."""
import json
import threading
import time
import urllib.error
import urllib.request

API = "https://api.chess.com/pub/player"
_lock = threading.Lock()
_past = {}  # (username, month) -> games, for months that are over


class ChessComError(Exception):
    pass


def _get(username, path):
    request = urllib.request.Request(f"{API}/{username.lower()}/{path}", headers={
        "User-Agent": f"chess-game-review (chess.com username: {username})"})
    try:
        with _lock, urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            raise ChessComError(f"chess.com has no public games for “{username}”.") from e
        if e.code == 429:
            raise ChessComError("chess.com is limiting requests. Wait a minute and try again.") from e
        raise ChessComError(f"chess.com returned an error ({e.code}). Try again later.") from e
    except (OSError, ValueError) as e:
        raise ChessComError("Could not reach chess.com. Check your connection, or paste a PGN.") from e


def months(username):
    """Months with games, newest first, as YYYY/MM."""
    return [url[-7:] for url in reversed(_get(username, "games/archives")["archives"])]


def games(username, month):
    """That month's games, newest first."""
    key = (username.lower(), month)
    if key not in _past:
        found = _get(username, f"games/{month}")["games"]
        found = sorted((g for g in found if g.get("pgn")), key=lambda g: g["end_time"], reverse=True)
        # A day late, because chess.com's months may not end at midnight UTC.
        if month >= time.strftime("%Y/%m", time.gmtime(time.time() - 86400)):
            return found
        _past[key] = found
    return _past[key]
