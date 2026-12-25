import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from review import app as web, chesscom, db, games, stats

PGN = '[White "Me"]\n[Black "You"]\n[Link "https://www.chess.com/game/live/{}"]\n\n1. e4 e5 2. Nc3 *'


def played(n, accuracy=70, moves=20, blunders=1, result="Win", opening="Vienna Game", color="white"):
    measure = accuracy is not None and {
        "accuracy": accuracy, "moves": moves, "phases": {"opening": accuracy},
        "labels": {label: blunders if label == "blunder" else 0 for label in stats.LABELS}, "brilliants": []}
    return {"id": str(n), "date": "2026-12-01", "color": color, "opponent": "You", "rating": 200 + n, "rated": True,
            "result": result, "opening": opening, "measure": measure or None}


class Trends(unittest.TestCase):
    def test_improvement_and_noise(self):
        wobble = [-10, 10] * 10
        flat = [played(i, 60 + w) for i, w in enumerate(wobble)]
        self.assertEqual(stats.trends(flat + [played(i, 63 + w) for i, w in enumerate(wobble)])["change"], "same")
        better = stats.trends(flat + [played(i, 80 + w) for i, w in enumerate(wobble)])
        self.assertEqual((better["change"], better["recent"], better["before"]), ("up", 80, 60))
        self.assertEqual(stats.trends(flat)["change"], "unknown")

    def test_rates_and_lines(self):
        t = stats.trends([played(i) for i in range(12)])
        self.assertEqual(t["labels"][0]["recent"], 2)  # one blunder in 20 moves is two in 40
        self.assertEqual(t["accuracyLine"], [None] * 9 + [70, 70, 70])

    def test_short_and_unreviewed_games_only_count_for_results(self):
        t = stats.trends([played(0), played(1, 5, moves=4, result="Loss"), played(2, None, result="Draw")])
        self.assertEqual((t["games"], t["wins"], t["reviewed"], t["recent"], len(t["rating"])), (3, 1, 2, 70, 3))
        self.assertIsNone(stats.trends([played(0, None)])["recent"])

    def test_rare_openings_are_grouped(self):
        t = stats.trends([played(i) for i in range(5)] + [played(9, opening="Bird Opening"), played(8, opening=None)])
        self.assertEqual([(o["name"], o["games"]) for o in t["openings"]], [("Vienna Game", 5), ("Other", 2)])

    def test_brilliants_are_listed_newest_first(self):
        old, unreviewed, short = played(1), played(2, None), played(3, moves=4)
        old["measure"]["brilliants"] = [{"ply": 5, "san": "a"}, {"ply": 9, "san": "b"}]
        short["measure"]["brilliants"] = [{"ply": 3, "san": "c"}]
        found = stats.trends([old, unreviewed, short])["brilliants"]
        self.assertEqual([(b["id"], b["ply"]) for b in found], [("3", 3), ("1", 9), ("1", 5)])

    def test_measure_keeps_each_sides_own_brilliants(self):
        ply = {"number": 1, "san": "e4", "uci": "e2e4", "fen": "after", "color": "white", "label": "brilliant"}
        plies = [ply, {**ply, "color": "black", "label": "best"}, {**ply, "number": 2},
                 {**ply, "number": 2, "color": "black"}]
        review = {"plies": plies, "phases": {}, "accuracy": {"white": 90, "black": 80}}
        with patch.object(stats.scoring, "review", return_value=review):
            measure = stats.measure(None, None)
        self.assertEqual([b["ply"] for b in measure["white"]["brilliants"]], [1, 3])
        self.assertEqual(measure["black"]["brilliants"],
                         [{"ply": 4, "number": 2, "san": "e4", "uci": "e2e4", "fen": "after"}])

    def test_opening_family(self):
        self.assertEqual(stats.opening_family(PGN.format(1)), "Vienna Game")


class Database(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        changed = patch.object(db, "DB_PATH", Path(folder.name) / "test.db")
        changed.start()
        self.addCleanup(changed.stop)

    def test_one_bad_game_does_not_break_the_rest(self):
        good = [[{"cp": 0, "mate": None, "pv": ["a2a3"]}]] * 4
        for n, positions in enumerate([good, good[:1]]):
            db.add_game(str(n), PGN.format(n), None)
            db.save_analysis(str(n), positions)
        with self.assertLogs(level="ERROR"):
            self.assertEqual(list(stats.measured()), ["0"])

    def test_old_ids_are_updated_once(self):
        with closing(sqlite3.connect(db.DB_PATH)) as con, con:
            con.executescript(db.SCHEMA)
            con.execute("INSERT INTO games (id, pgn, analysis) VALUES ('old', ?, '[1]')", (PGN.format(1),))
        new = games.pgn_id(PGN.format(1))
        self.assertEqual([(g["id"], g["reviewed"]) for g in db.all_games()], [(new, 1)])
        db.add_game("kept", PGN.format(2), None)
        self.assertEqual({g["id"] for g in db.all_games()}, {new, "kept"})


class Bulk(unittest.TestCase):
    def test_bulk_review(self):
        """Newest first, one bad game doesn't stop the rest, and stopping leaves the others unsaved."""
        listed = [{"pgn": PGN.format(n), "rules": "chess", "end_time": 9 - n} for n in range(4)]
        analysed = []

        def analyse(game, report):
            analysed.append(game.headers["Link"][-1])
            if analysed[-1] == "1":
                raise RuntimeError("no engine")
            if analysed[-1] == "2":
                client.post("/api/bulk/stop", json={})
            line = {"cp": 0, "mate": None, "pv": ["a2a3"]}
            return [[line]] * 4

        client = web.app.test_client()
        with tempfile.TemporaryDirectory() as folder, patch.object(db, "DB_PATH", Path(folder) / "test.db"), \
                patch.object(chesscom, "months", return_value=["2026/12"]), \
                patch.object(chesscom, "games", return_value=listed), \
                patch.object(web.engine, "analyse", analyse), patch.object(web.app.logger, "exception"):
            db.set_username("Me")
            self.assertEqual(client.post("/api/bulk", json={"months": 0}).json["total"], 4)
            deadline = time.time() + 10
            while time.time() < deadline and sum(g["reviewed"] for g in db.all_games()) < 2:
                time.sleep(0.05)
            self.assertEqual(analysed, ["0", "1", "2"])
            self.assertEqual(sorted(g["reviewed"] for g in db.all_games()), [0, 1, 1])
            self.assertEqual(client.get("/api/bulk").json, {"total": 0, "left": 0, "failed": 0, "busy": False})
            self.assertEqual(client.post("/api/bulk", json={"months": 7}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
