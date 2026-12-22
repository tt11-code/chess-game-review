"""Tune accuracy to match chess.com, using games it has already scored: python retune.py [NEW_GAMES]"""
import json
import sys
from pathlib import Path
from statistics import mean

from review import chesscom, db, engine, games, scoring

# Games by stronger players, kept out of the saved games list so the formula holds up as you improve.
REFERENCE_DB = Path("data/reference.db")
DECAYS = [d / 1000 for d in range(6, 61, 2)]
POWERS = [p / 10 for p in range(10, 71)]
FOLDS = 10
MIN_GAIN = 0.2  # points; anything smaller is noise


def analyse_new(username, count):
    """Analyse up to count recent games that chess.com has scored and this app hasn't seen."""
    for month in chesscom.months(username):
        for g in chesscom.games(username, month):
            if count <= 0:
                return
            if g["rules"] != "chess" or not g.get("accuracies"):
                continue
            game = games.parse(g["pgn"])
            game_id = games.game_id(game)
            db.add_game(game_id, g["pgn"], g["accuracies"])
            if db.get_game(game_id)["analysis"] is None:
                db.save_analysis(game_id, engine.analyse(game))
                count -= 1
                print(f"Analysed {g['white']['username']} v {g['black']['username']}", flush=True)


def load(path):
    """One entry per game: [(losses, chess.com's accuracy), ...] for its two players."""
    db.DB_PATH, original = path, db.DB_PATH
    try:
        rows = [db.get_game(row["id"]) for row in db.all_games() if row["reviewed"]]
    finally:
        db.DB_PATH = original
    result = []
    for row in rows:
        target = json.loads(row["chesscom_accuracy"] or "null")
        if target:
            losses = scoring.losses_by_colour(games.parse(row["pgn"]), json.loads(row["analysis"]))
            result.append([(losses[c], target[c]) for c in ("white", "black") if losses[c]])
    return result


def gaps(sample, decay, power):
    return [scoring.accuracy(losses, decay, power) - target for game in sample for losses, target in game]


def tune(sample):
    best = None
    for decay in DECAYS:
        means = [(scoring.accuracy(losses, decay, 1) / 100, target) for game in sample for losses, target in game]
        for power in POWERS:
            error = mean(abs(100 * m ** power - target) for m, target in means)
            if best is None or error < best[0]:
                best = error, decay, power
    return best[1:]


def held_out_gaps(sample):
    """Score every game with settings tuned only on other games."""
    result = []
    for fold in range(FOLDS):
        settings = tune([g for i, g in enumerate(sample) if i % FOLDS != fold])
        result += gaps(sample[fold::FOLDS], *settings)
    return result


def describe(name, errors):
    print(f"{name:28} average gap {mean(map(abs, errors)):4.1f}   direction {mean(errors):+4.1f}   "
          f"within 5 points {sum(abs(e) <= 5 for e in errors)}/{len(errors)}   worst {max(map(abs, errors)):.1f}")


def main(new_games=50):
    username = db.get_username()
    if not username:
        sys.exit("Open Game Review and enter your username first.")
    analyse_new(username, int(new_games))
    mine = load(db.DB_PATH)
    sample = mine + (load(REFERENCE_DB) if REFERENCE_DB.exists() else [])
    if len(sample) < 20:
        sys.exit(f"Only {len(sample)} games have a chess.com score. At least 20 are needed.")

    current = gaps(sample, **scoring.TUNED)
    candidate = held_out_gaps(sample)
    describe("Current settings", current)
    describe("Retuned, on unseen games", candidate)
    describe("Current, your games only", gaps(mine, **scoring.TUNED))
    if mean(map(abs, current)) - mean(map(abs, candidate)) < MIN_GAIN:
        print("Kept the current settings, because retuning did not do clearly better.")
        return
    decay, power = tune(sample)
    scoring.TUNED_PATH.write_text(json.dumps({"decay": decay, "power": power}) + "\n")
    describe("New, your games only", gaps(mine, decay, power))
    print(f"Saved new settings (decay {decay}, power {power}). Restart Game Review to use them.")


if __name__ == "__main__":
    main(*sys.argv[1:])
