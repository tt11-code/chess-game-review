"""Trends across a player's chess.com games: accuracy, rating, mistakes, phases and openings."""
import hashlib
import json
import logging
import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from statistics import mean, variance

import chess

from . import chesscom, db, games, scoring

TIME_CLASSES = ("blitz", "rapid")
LABELS = ("blunder", "mistake", "miss", "great", "brilliant")
RECENT = 20  # games compared with the same number before them
ROLLING = 10  # games in each point of a trend line
SHORT = 10  # games where the player made fewer moves are left out of everything but rating, wins and brilliants
MIN_OPENING = 5  # openings with fewer games are grouped together
PER = 40  # moves

# Measurements are saved, because scoring hundreds of games takes a while. A changed rule makes them stale.
_RULES = b"".join(Path(p).with_suffix(".py").read_bytes() for p in (__file__, scoring.__file__))
VERSION = hashlib.sha256(_RULES + json.dumps(scoring.TUNED).encode()).hexdigest()
_measuring = threading.Lock()


def measure(game, positions):
    """What the trends need from one reviewed game, for each side."""
    review = scoring.review(game, positions)
    result = {}
    for colour in chess.COLOR_NAMES:
        labels = [p["label"] for p in review["plies"] if p["color"] == colour]
        brilliants = [{"ply": i, **{key: p[key] for key in ("number", "san", "uci", "fen")}}
                      for i, p in enumerate(review["plies"], 1) if p["color"] == colour and p["label"] == "brilliant"]
        result[colour] = {
            "accuracy": review["accuracy"][colour], "moves": len(labels),
            "phases": {name: score[colour] for name, score in review["phases"].items() if score[colour] is not None},
            "labels": {label: labels.count(label) for label in LABELS}, "brilliants": brilliants}
    return result


def measured():
    """{game id: measure()} for every reviewed game."""
    with _measuring:
        for row in db.unmeasured(VERSION):
            try:
                measurement = measure(games.parse(row["pgn"]), json.loads(row["analysis"]))
            except Exception:  # one bad game must not take the lists and stats of all the others down
                logging.exception("Could not score game %s", row["id"])
                continue
            db.save_measure(row["id"], VERSION, measurement)
        return {row["id"]: json.loads(row["data"]) for row in db.measures(VERSION)}


@lru_cache(maxsize=None)
def opening_family(pgn):
    """"Vienna Game" for any of its variations, or None if the game never followed a named opening."""
    known, names = scoring.openings()
    game = games.parse(pgn)
    board, name = game.board(), None
    for move in game.mainline_moves():
        board.push(move)
        if board.epd() not in known:
            break
        name = names.get(board.epd(), name)
    return name and name.split(" ", 1)[1].split(":")[0].split(",")[0]


def record(g, username, measures):
    """One chess.com game from the player's side."""
    mine, theirs = ("white", "black") if g["white"]["username"].lower() == username.lower() else ("black", "white")
    game_id = games.pgn_id(g["pgn"])
    result = ("Win" if g[mine]["result"] == "win" else "Loss" if g[theirs]["result"] == "win" else "Draw")
    try:
        opening = opening_family(g["pgn"])
    except games.BadPgn:  # a game that ended before the first move
        opening = None
    return {"id": game_id, "date": datetime.fromtimestamp(g["end_time"]).strftime("%Y-%m-%d"), "color": mine,
            "opponent": g[theirs]["username"], "rating": g[mine]["rating"], "rated": g["rated"], "result": result,
            "opening": opening, "measure": measures.get(game_id, {}).get(mine)}


def per_moves(records, label):
    return PER * sum(r["measure"]["labels"][label] for r in records) / sum(r["measure"]["moves"] for r in records)


def rolling(records, value):
    """value() of each run of ROLLING games. The first games have no run yet."""
    return [None if i < ROLLING else round(value(records[i - ROLLING:i]), 2) for i in range(1, len(records) + 1)]


def compare(recent, before):
    """Whether two groups of scores differ by more than their normal ups and downs would explain."""
    if len(before) < ROLLING:
        return "unknown"
    difference = mean(recent) - mean(before)
    noise = (variance(recent) / len(recent) + variance(before) / len(before)) ** 0.5
    return "same" if abs(difference) <= 2 * noise else "up" if difference > 0 else "down"


def group(name, records):
    scores = [r["measure"]["accuracy"] for r in scored(records)]
    return {"name": name, "games": len(records), "wins": sum(r["result"] == "Win" for r in records),
            "accuracy": round(mean(scores), 1) if scores else None, "reviewed": len(scores)}


def scored(records):
    return [r for r in records if r["measure"] and r["measure"]["moves"] >= SHORT and r["measure"]["accuracy"] is not None]


def point(r, value):
    return {**{key: r[key] for key in ("id", "date", "opponent", "result", "color")}, "value": value}


def trends(records):
    """Everything the stats page shows for one time control. records are oldest first."""
    counted = scored(records)
    recent, before = counted[-RECENT:], counted[-2 * RECENT:-RECENT]
    accuracy = lambda rs: [r["measure"]["accuracy"] for r in rs]
    ratings = [r for r in records if r["rated"]]

    openings = defaultdict(list)
    for r in records:
        openings[r["opening"]].append(r)
    common = [name for name, rs in openings.items() if name and len(rs) >= MIN_OPENING]
    other = [r for r in records if r["opening"] not in common]
    phases = {name: [r["measure"]["phases"][name] for r in counted if name in r["measure"]["phases"]]
              for name in scoring.PHASES}
    return {
        "games": len(records), "wins": sum(r["result"] == "Win" for r in records),
        "reviewed": sum(r["measure"] is not None for r in records), "counted": len(counted),
        "recent": round(mean(accuracy(recent)), 1) if recent else None, "recentGames": len(recent),
        "before": round(mean(accuracy(before)), 1) if before else None, "beforeGames": len(before),
        "change": compare(accuracy(recent), accuracy(before)),
        "accuracy": [point(r, r["measure"]["accuracy"]) for r in counted],
        "accuracyLine": rolling(counted, lambda rs: mean(accuracy(rs))),
        "rating": [point(r, r["rating"]) for r in ratings],
        "labels": [{"label": label, "recent": round(per_moves(recent, label), 1) if recent else None,
                    "before": round(per_moves(before, label), 1) if before else None,
                    "line": rolling(counted, lambda rs: per_moves(rs, label))} for label in LABELS],
        "brilliants": [{**{key: r[key] for key in ("id", "date", "opponent", "result", "color")}, **b}
                       for r in reversed(records) if r["measure"] for b in reversed(r["measure"]["brilliants"])],
        "phases": [{"name": name, "accuracy": round(mean(scores), 1), "games": len(scores)}
                   for name, scores in phases.items() if scores],
        "colors": [group(c, [r for r in records if r["color"] == c]) for c in ("white", "black")],
        "openings": [*(group(name, openings[name]) for name in sorted(common, key=lambda n: -len(openings[n]))),
                     *([group("Other", other)] if other else [])],
    }


def stats(username, days):
    """trends() for each time control played in the last days, or ever if days is 0."""
    since = time.time() - days * 86400 if days else 0
    # A day early, because chess.com's months may not start at midnight UTC.
    first_month = datetime.fromtimestamp(max(0, since - 86400), timezone.utc).strftime("%Y/%m") if days else ""
    found = [g for month in chesscom.months(username) if month >= first_month
             for g in chesscom.games(username, month)
             if g["end_time"] >= since and g["rules"] == "chess" and g["time_class"] in TIME_CLASSES]
    measures = measured()
    by_class = defaultdict(list)
    for g in sorted(found, key=lambda g: g["end_time"]):
        by_class[g["time_class"]].append(record(g, username, measures))
    return {name: trends(by_class[name]) for name in TIME_CLASSES if by_class[name]}
