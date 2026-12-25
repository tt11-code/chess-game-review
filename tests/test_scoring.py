import unittest
from unittest.mock import Mock

import chess

from review import engine, games, scoring
from review.app import app


def line(pv, cp=None, mate=None):
    return {"cp": cp, "mate": mate, "depth": 20, "pv": pv.split()}


def raw(**changes):
    return {**dict(book=False, forced=False, loss=0.0, after=0.5, alternative=0.5, is_best=False,
                   sacrifice=False, gap=0.0, recapture=False), **changes}


class Labels(unittest.TestCase):
    def label(self, previous=None, **changes):
        return scoring.classify(raw(**changes), previous)

    def test_cutoffs(self):
        for loss, want in [(0.0, "excellent"), (0.02, "excellent"), (0.04, "good"), (0.10, "inaccuracy"),
                           (0.15, "mistake"), (0.21, "blunder"), (1.0, "blunder")]:
            self.assertEqual(self.label(loss=loss), want)

    def test_special_labels(self):
        self.assertEqual(self.label(is_best=True, gap=0.05), "best")
        self.assertEqual(self.label(is_best=True, gap=0.10), "great")
        self.assertEqual(self.label(is_best=True, gap=0.30, recapture=True), "best")
        self.assertEqual(self.label(is_best=True, sacrifice=True), "brilliant")
        self.assertEqual(self.label(is_best=True, sacrifice=True, alternative=0.95), "best")
        self.assertEqual(self.label(is_best=True, sacrifice=True, after=0.4), "best")
        self.assertEqual(self.label(is_best=True, book=True, gap=0.5), "book")
        self.assertEqual(self.label(is_best=True, forced=True), "forced")

    def test_miss(self):
        self.assertEqual(self.label(raw(loss=0.3), loss=0.25), "miss")
        self.assertEqual(self.label(raw(loss=0.3), loss=0.25, after=0.2), "blunder")
        self.assertEqual(self.label(raw(loss=0.03), loss=0.25), "blunder")


class Material(unittest.TestCase):
    def test_sacrifice(self):
        greek_gift = chess.Board("rnbq1rk1/pppn1ppp/4p3/3pP3/1b1P4/2NB1N2/PPP2PPP/R1BQK2R w KQ - 0 1")
        self.assertTrue(scoring.is_sacrifice(greek_gift, chess.Move.from_uci("d3h7")))
        self.assertFalse(scoring.is_sacrifice(greek_gift, chess.Move.from_uci("e1g1")))

    def test_queens_traded_on_different_squares_is_not_a_sacrifice(self):
        board = chess.Board("r1b1kb1r/ppp3pp/5n2/3QP3/7q/8/PPPB2PP/RN2KBNR w KQkq - 0 1")
        self.assertFalse(scoring.is_sacrifice(board, chess.Move.from_uci("g2g3")))

    def test_even_trade_is_not_a_sacrifice(self):
        board = chess.Board("3qk3/8/8/8/8/8/8/3QK3 w - - 0 1")
        self.assertFalse(scoring.is_sacrifice(board, chess.Move.from_uci("d1d8")))
        self.assertTrue(scoring.is_sacrifice(board, chess.Move.from_uci("d1d7")))


class Accuracy(unittest.TestCase):
    def test_perfect_and_bad(self):
        turns = [chess.WHITE, chess.BLACK] * 5
        self.assertEqual(scoring.game_accuracy([0.5] * 11, turns, [True] * 10), {"white": 100, "black": 100})
        dropped = scoring.game_accuracy([0.5] + [0.1] * 10, turns, [True] * 10)
        self.assertLess(dropped["white"], 80)
        self.assertEqual(dropped["black"], 100)
        self.assertIsNone(scoring.game_accuracy([0.5, 0.5], [chess.WHITE], [True])["black"])

    def test_expected_points(self):
        self.assertEqual(scoring.expected_points(line("e2e4", 0)), 0.5)
        self.assertGreater(scoring.expected_points(line("e2e4", mate=3)), 0.97)
        self.assertGreater(scoring.expected_points(line("e2e4", mate=-3), chess.BLACK), 0.97)


class WholeGame(unittest.TestCase):
    def test_fools_mate(self):
        game = games.parse("1. f3 e5 2. h3 d6 3. g4 Qh4# 0-1")
        quiet = [line("e2e4", -50), line("d2d4", -60)], [line("d7d5", -60), line("b8c6", -50)]
        positions = [*quiet, *quiet, [line("e2e4", -70), line("d2d4", -80)],
                     [line("d8h4", mate=-1), line("d6d5", -150)], []]
        result = scoring.review(game, positions)
        self.assertEqual([p["san"] for p in result["plies"]], ["f3", "e5", "h3", "d6", "g4", "Qh4#"])
        self.assertEqual(result["plies"][4]["label"], "blunder")
        self.assertIn("allows a forced mate in 1", result["plies"][4]["text"])
        self.assertEqual(result["plies"][5]["eval"], "#")
        self.assertIn(4, result["keyMoments"])

    def test_bad_pgns(self):
        for pgn in ("", "hello", "1. e4 e5 2. Ke3", '[Variant "Chess960"]\n\n1. e4 *'):
            with self.assertRaises(games.BadPgn, msg=pgn):
                games.parse(pgn)

    def test_same_link_is_the_same_game(self):
        link = '[Link "https://www.chess.com/game/live/1"]\n\n'
        self.assertEqual(games.game_id(games.parse(link + "1. e4 *")),
                         games.game_id(games.parse(link + "1. e4 {x} *")))
        self.assertNotEqual(games.game_id(games.parse(link + "1. e4 *")), games.game_id(games.parse(link + "1. d4 *")))

    def test_too_long(self):
        shuffle = "Nf3 Nf6 Ng1 Ng8 "
        self.assertTrue(games.parse(shuffle * 250))
        with self.assertRaisesRegex(games.BadPgn, "too long"):
            games.parse(shuffle * 250 + "e4")

    def test_absurd_clocks(self):
        for clock, want in [("0:01:05", 65), ("9" * 400 + ":00:00", None), ("9" * 5000 + ":00:00", None),
                            ("0:00:" + "9" * 400, None)]:
            game = games.parse(f"1. e4 {{[%clk {clock}]}} *")
            result = scoring.review(game, [[line("e2e4", 0)], [line("e7e5", 0)]])
            self.assertEqual(result["plies"][0]["clock"], want)


class Engine(unittest.TestCase):
    def test_retries_after_the_computer_sleeps(self):
        stockfish = Mock()
        stockfish.analyse.side_effect = [TimeoutError, "result"]
        self.assertEqual(engine.search(stockfish, chess.Board(), None), "result")
        stockfish.analyse.side_effect = TimeoutError
        with self.assertRaisesRegex(RuntimeError, "stopped responding"):
            engine.search(stockfish, chess.Board(), None)


class Server(unittest.TestCase):
    def test_rejects_foreign_hosts_and_bad_input(self):
        client = app.test_client()
        self.assertEqual(client.get("/api/settings", headers={"Host": "evil.example"}).status_code, 400)
        self.assertEqual(client.get("/api/months?username=../x").status_code, 400)
        self.assertEqual(client.post("/api/reviews", data="{}", content_type="text/plain").status_code, 415)

    def test_refuses_other_websites(self):
        client = app.test_client()
        for site, want in [("cross-site", 403), ("same-site", 403), ("same-origin", 400), ("none", 400)]:
            response = client.get("/api/months?username=../x", headers={"Sec-Fetch-Site": site})
            self.assertEqual(response.status_code, want, site)
            self.assertEqual(response.headers["X-Frame-Options"], "DENY")


if __name__ == "__main__":
    unittest.main()
