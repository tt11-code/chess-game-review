"""Compare our accuracy with chess.com's on your recent games: python compare_accuracy.py USERNAME [COUNT]"""
import json
import sys
import time
from statistics import mean

from review import chesscom, db, engine, games, scoring


def recent_reviewed(username, count):
    for month in chesscom.months(username):
        for g in chesscom.games(username, month):
            if g["rules"] == "chess" and g.get("accuracies") and count > 0:
                count -= 1
                yield g
        if count <= 0:
            return


def main(username, count=20):
    gaps = []
    for g in recent_reviewed(username, int(count)):
        game = games.parse(g["pgn"])
        game_id = games.game_id(game)
        db.add_game(game_id, g["pgn"], g["accuracies"])
        saved, started = db.get_game(game_id)["analysis"], time.time()
        if saved is None:
            db.save_analysis(game_id, engine.analyse(game))
            saved = db.get_game(game_id)["analysis"]
        ours = scoring.review(game, json.loads(saved))["accuracy"]
        for colour in ("white", "black"):
            if ours[colour] is not None:
                gaps.append(ours[colour] - g["accuracies"][colour])
        print(f"{game_id} {len(list(game.mainline_moves())):3} plies {time.time() - started:4.0f}s  "
              f"ours {ours['white']}/{ours['black']}  chess.com {g['accuracies']['white']}/{g['accuracies']['black']}",
              flush=True)
    if not gaps:
        sys.exit("No games with chess.com accuracy were found.")
    print(f"{len(gaps)} scores. Average gap {mean(map(abs, gaps)):.1f} points, average direction {mean(gaps):+.1f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
