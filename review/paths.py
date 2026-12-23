"""Where this computer keeps the player's games and settings, outside the app so that updating it can't delete them."""
import os
import sys
from pathlib import Path


def _default():
    # The same folder as Electron's userData, so the desktop app and Game Review.bat share one set of games.
    if sys.platform == "win32":
        base = Path(os.environ["APPDATA"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "Game Review"


DATA = Path(os.environ.get("GAME_REVIEW_DATA") or _default())
