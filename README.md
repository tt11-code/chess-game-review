# Game Review

Reviews chess.com games on your own computer with Stockfish: move labels, accuracy, an evaluation graph,
key moments and the engine's better line.

## Start it

Double-click **Game Review.bat**. The first run installs what is missing, including Stockfish 19 (78 MB),
then opens http://127.0.0.1:8765. Close the window to stop it.

You need Windows, Python 3.12 and Node.js.

## See your progress

**Stats** shows trends in accuracy, rating and mistakes, plus results by phase, colour and opening. Ratings and wins
cover all your chess.com blitz and rapid games; accuracy only covers reviewed ones. **Review all** on the Games page
works through the rest in the background, about a minute each, while the app is open.

## Match chess.com's accuracy more closely

After chess.com has reviewed 50 or so more of your games, double-click **Retune Accuracy.bat**. It analyses them
(about a minute each), then changes the formula only if that does better on games it wasn't tuned on.

## How it works

| File | Job |
|---|---|
| `review/chesscom.py` | Fetches games from chess.com's public API |
| `review/engine.py` | Runs Stockfish on every position (0.75 seconds each, top two moves) |
| `review/scoring.py` | Turns raw results into labels, accuracy and explanations. **All the rules are here.** |
| `review/stats.py` | Turns reviewed games and chess.com results into trends |
| `review/db.py` | Saves games and raw results in `data/reviews.db` |
| `review/app.py` | Local web server |
| `web/` | React page |

Only raw engine results are saved, so changing a rule in `scoring.py` updates every old review without
re-analysing it. Restart the app after changing it.

Best to Blunder use chess.com's published cutoffs. Accuracy starts from Lichess's formula, tuned to land near
chess.com's scores (`review/accuracy.json`). Brilliant, Great and Miss
follow our own approximations, so they won't always match chess.com.

## For development

    .venv\Scripts\python -m unittest discover tests
    .venv\Scripts\python retune.py 0                         # accuracy report without analysing new games
    cd web && npm run dev                                   # live page, with the app also running

## Credits

Stockfish (GPL-3.0, downloaded separately), python-chess (GPL-3.0), react-chessboard (MIT),
lichess-org/chess-openings (CC0, copied into `openings/`) and the Maestro pieces by sadsnake1, recoloured (CC BY-NC-SA 4.0,
non-commercial, copied into `web/src/pieces/`).
