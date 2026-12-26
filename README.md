# Game Review

Reviews chess.com games on your own computer with Stockfish: move labels, accuracy, an evaluation graph,
key moments and the engine's better line.

## Install it

Get the file for your computer from this repo's Releases page. Nothing else is needed.

| Computer | File | First time |
|---|---|---|
| Windows | `.exe` | If Windows warns you, choose **More info**, then **Run anyway** |
| Mac with an Apple chip | `.dmg` | Drag the app to Applications and open it. When it is blocked, go to System Settings, **Privacy & Security**, and choose **Open Anyway** |
| Linux (x86-64) | `.AppImage` | Make it executable, then open it |

To update, install the new version over the old one. Your games are kept in the usual place for app data, outside the
app: `%APPDATA%\Game Review`, `~/Library/Application Support/Game Review` or `~/.config/Game Review`.

**Without installing (Windows):** double-click `Game Review.bat`, which needs Python 3.12 and Node.js and uses the
same games. It shows errors in its window, so it also helps when the app won't start.

## See your progress

**Stats** shows trends in accuracy, rating and mistakes, plus results by phase, colour and opening, and a gallery of your brilliant moves. Ratings and wins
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
| `review/db.py` | Saves games and raw results in `reviews.db` |
| `review/app.py` | Local web server |
| `review/paths.py` | Where games are saved |
| `web/` | React page |
| `desktop/` | The Electron window, and the installers |

Only raw engine results are saved, so changing a rule in `scoring.py` updates every old review without
re-analysing it. Restart the app after changing it.

Best to Blunder use chess.com's published cutoffs. Accuracy starts from Lichess's formula, tuned to land near
chess.com's scores (`review/accuracy.json`, or `accuracy.json` beside your games after a retune). Brilliant, Great and Miss
follow our own approximations, so they won't always match chess.com.

## For development

    .venv\Scripts\python -m unittest discover tests
    .venv\Scripts\python retune.py 0                         # accuracy report without analysing new games
    cd web && npm run dev                                   # live page, with the app also running

### Build the desktop app

    .venv\Scripts\python -m pip install --require-hashes -r desktop/requirements.txt
    .venv\Scripts\python desktop/build.py                   # the installer for this computer, in desktop/dist
    cd desktop && npm run check -- "dist/win-unpacked/Game Review.exe"

### Release a new version

Every pull request and every push to `main` runs the tests and builds the page. To release:

1. Change the version in `desktop/package.json` and `desktop/package-lock.json` (`npm version 1.2.3` in `desktop/` does
   both), and get that onto `main`.
2. Push a tag called `v` plus that number: `git tag v1.2.3`, then `git push origin v1.2.3`.
3. GitHub builds and checks the Windows, Mac and Linux apps. If all three work, it puts them in a draft release.
4. Try the installer, write the notes and publish the draft.

To try a build without releasing, start the **Desktop apps** workflow by hand. Its files are kept for a day.

### Update the Python packages

`requirements.in` and `desktop/requirements.in` list what the app needs. The `.txt` files lock every package to an exact
version and hash, and are made from them (`pip install uv` first):

    uv pip compile --universal --python-version 3.12 --generate-hashes --upgrade requirements.in -o requirements.txt
    uv pip compile --universal --python-version 3.12 --generate-hashes --upgrade desktop/requirements.in -o desktop/requirements.txt

## Sharing it

This is a private project for one person. Before giving it to anyone else:

- Publish the source under GPL-3.0, because it uses python-chess.
- Replace the Maestro pieces and the icon. Their licence is non-commercial, which doesn't fit with GPL.
- Start a new repo without this one's history, which contains a personal email address.
- Read chess.com's terms again, and include the full licence text of every part listed in
  `desktop/licenses/CREDITS.md`.

## Credits

Stockfish (GPL-3.0), python-chess (GPL-3.0), react-chessboard (MIT),
lichess-org/chess-openings (CC0, copied into `openings/`) and the Maestro pieces by sadsnake1, recoloured (CC BY-NC-SA 4.0,
non-commercial, copied into `web/src/pieces/`).
