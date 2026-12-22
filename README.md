# Game Review

Reviews chess.com games on your own computer with Stockfish: move labels, accuracy, an evaluation graph,
key moments and the engine's better line.

## Start it

Double-click **Start Game Review.bat**. The first run installs what is missing, including Stockfish 19 (78 MB),
then opens http://127.0.0.1:8765. Close the window to stop it.

You need Windows, Python 3.12 and Node.js.

## How it works

| File | Job |
|---|---|
| `review/chesscom.py` | Fetches games from chess.com's public API |
| `review/engine.py` | Runs Stockfish on every position (0.75 seconds each, top two moves) |
| `review/scoring.py` | Turns raw results into labels, accuracy and explanations. **All the rules are here.** |
| `review/db.py` | Saves games and raw results in `data/reviews.db` |
| `review/app.py` | Local web server |
| `web/` | React page |

Only raw engine results are saved, so changing a rule in `scoring.py` updates every old review without
re-analysing it. Restart the app after changing it.

Best to Blunder use chess.com's published cutoffs. Accuracy uses Lichess's formula. Brilliant, Great and Miss
follow our own approximations, so they won't always match chess.com.

## For development

    .venv\Scripts\python -m unittest discover tests
    .venv\Scripts\python compare_accuracy.py USERNAME 20    # our accuracy against chess.com's
    cd web && npm run dev                                   # live page, with the app also running

## Credits

Stockfish (GPL-3.0, downloaded separately), python-chess (GPL-3.0), react-chessboard (MIT) and
lichess-org/chess-openings (CC0, copied into `openings/`).
