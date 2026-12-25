"""Local web server: a JSON API plus the built page."""
import itertools
import json
import logging
import queue
import re
import threading
from datetime import date
from pathlib import Path

import chess
from flask import Flask, jsonify, request

from . import chesscom, db, engine, games, scoring, stats

app = Flask(__name__, static_folder=str(Path(__file__).parent.parent / "web" / "dist"), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 1_000_000
# Stops other websites reaching this server through a rebound domain name.
app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
logging.getLogger("werkzeug").setLevel(logging.WARNING)

jobs = queue.PriorityQueue()  # (OPENED or BULK, order, game id)
OPENED, BULK = 0, 1  # a game someone is waiting for goes before the rest of a bulk review
order = itertools.count()
progress = {}  # game id -> {"done", "total"} while waiting or running, or {"error"} after a failure
bulk = {"waiting": {}, "total": 0, "failed": 0}  # waiting: game id -> (pgn, chess.com's accuracy)
progress_lock = threading.Lock()  # guards progress and bulk


def worker():
    while True:
        kind, _, game_id = jobs.get()
        with progress_lock:
            if kind == BULK:
                if game_id not in bulk["waiting"]:  # stopped, or already done because someone opened it
                    continue
                if "error" not in progress.get(game_id, {"error": ""}):  # someone just opened it, so it's queued twice
                    del bulk["waiting"][game_id]
                    continue
                progress[game_id] = {"done": 0, "total": 0}
            from_bulk = bulk["waiting"].get(game_id)

        def report(done, total):
            progress[game_id] = {"done": done, "total": total}

        try:
            game = games.parse(from_bulk[0] if kind == BULK else db.get_game(game_id)["pgn"])
            if kind == BULK:
                db.add_game(game_id, *from_bulk)
            db.save_analysis(game_id, engine.analyse(game, report))
            del progress[game_id]
        except Exception as e:
            app.logger.exception("Analysis failed")
            progress[game_id] = {"error": f"The analysis failed: {e}"}
            if kind == BULK:
                bulk["failed"] += 1
        with progress_lock:
            bulk["waiting"].pop(game_id, None)


threading.Thread(target=worker, daemon=True).start()


def fail(message, status=400):
    return jsonify(error=message), status


@app.errorhandler(chesscom.ChessComError)
def chesscom_failed(e):
    return fail(str(e), 502)


@app.errorhandler(games.BadPgn)
def bad_pgn(e):
    return fail(str(e))


@app.before_request
def refuse_other_websites():
    """Browsers say where a request comes from. A plain GET needs this check, because it sends no JSON."""
    if request.path.startswith("/api/") and request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
        return fail("Other websites can't use Game Review.", 403)


@app.after_request
def refuse_framing(response):
    response.headers["X-Frame-Options"] = "DENY"  # another website could trick you into clicking a hidden button
    return response


def valid_username(name):
    return re.fullmatch(r"[A-Za-z0-9_-]{1,50}", name)


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/api/settings")
def read_settings():
    return jsonify(username=db.get_username())


@app.get("/api/months")
def read_months():
    username = request.args.get("username", "").strip()
    if not valid_username(username):
        return fail("Enter a chess.com username.")
    months = chesscom.months(username)
    db.set_username(username)
    return jsonify(months=months)


def reviewed(measures, game_id):
    """Whether a game is reviewed, and our accuracy for both sides if so."""
    measure = measures.get(game_id)
    return {"reviewed": measure is not None,
            "accuracy": measure and {colour: measure[colour]["accuracy"] for colour in chess.COLOR_NAMES}}


@app.get("/api/games")
def read_games():
    username, month = request.args.get("username", "").strip(), request.args.get("month", "")
    if not valid_username(username) or not re.fullmatch(r"\d{4}/\d{2}", month):
        return fail("Unknown username or month.")
    measures = stats.measured()
    result = []
    for g in chesscom.games(username, month):
        game_id = games.pgn_id(g["pgn"])
        result.append({**games.summary(games.read_headers(g["pgn"])), "id": game_id, **reviewed(measures, game_id), "pgn": g["pgn"],
                       "supported": g["rules"] == "chess", "rules": g["rules"], "timeClass": g["time_class"],
                       "accuracies": g.get("accuracies")})
    return jsonify(games=result)


@app.get("/api/reviews")
def list_reviews():
    measures = stats.measured()
    return jsonify(games=[{**games.summary(games.read_headers(g["pgn"])), "id": g["id"], **reviewed(measures, g["id"])}
                          for g in db.all_games()])


@app.post("/api/reviews")
def add_review():
    body = request.get_json()
    if not isinstance(body, dict) or not isinstance(body.get("pgn"), str):
        return fail("Paste a PGN first.")
    game = games.parse(body["pgn"])
    accuracy = body.get("accuracies")
    if not (isinstance(accuracy, dict) and all(isinstance(accuracy.get(c), (int, float)) for c in ("white", "black"))):
        accuracy = None
    game_id = games.game_id(game)
    db.add_game(game_id, body["pgn"], accuracy)
    return jsonify(id=game_id)


@app.get("/api/reviews/<game_id>")
def read_review(game_id):
    """The finished review, or its progress. Opening an unfinished game starts it."""
    with progress_lock:
        state = progress.get(game_id)
        if state and "error" in state:
            del progress[game_id]  # so that trying again restarts it
            return fail(state["error"], 500)
        row = db.get_game(game_id)
        if row is None:
            return fail("That game isn't saved here.", 404)
        if row["analysis"] is None:
            if state is None:
                state = progress[game_id] = {"done": 0, "total": 0}
                jobs.put((OPENED, next(order), game_id))
            return jsonify(progress=state)
    game = games.parse(row["pgn"])
    return jsonify(review={
        **games.summary(game.headers), **scoring.review(game, json.loads(row["analysis"])),
        "id": game_id, "username": db.get_username(),
        "chesscomAccuracy": json.loads(row["chesscom_accuracy"] or "null")})


@app.get("/api/stats")
def read_stats():
    username, days = db.get_username(), request.args.get("days")
    if not username:
        return fail("Enter your chess.com username on the Games page first.")
    if days not in ("30", "90", "0"):
        return fail("Unknown date range.")
    return jsonify(stats=stats.stats(username, int(days)))


def bulk_state():
    """busy covers a single opened game too, for the desktop app's question before closing."""
    return jsonify(total=bulk["total"], left=len(bulk["waiting"]), failed=bulk["failed"],
                   busy=any("error" not in state for state in list(progress.values())))


@app.get("/api/bulk")
def read_bulk():
    return bulk_state()


@app.post("/api/bulk")
def start_bulk():
    """Reviews this month's games, or the last few months', or all of them if months is 0. Newest first."""
    username, body = db.get_username(), request.get_json()
    count = body.get("months") if isinstance(body, dict) else None
    if not username or count not in (0, 1, 3):
        return fail("Unknown username or date range.")
    year, month = divmod(date.today().year * 12 + date.today().month - count, 12)
    first_month = f"{year}/{month + 1:02}" if count else ""
    done = {g["id"] for g in db.all_games() if g["reviewed"]}
    found = {}
    for m in chesscom.months(username):
        for g in chesscom.games(username, m) if m >= first_month else []:
            game_id = games.pgn_id(g["pgn"])
            if g["rules"] == "chess" and game_id not in done:
                found[game_id] = (g["pgn"], g.get("accuracies"))
    with progress_lock:
        if bulk["waiting"]:
            return fail("A bulk review is already running.", 409)
        bulk.update(waiting=found, total=len(found), failed=0)
        for game_id in found:
            jobs.put((BULK, next(order), game_id))
        return bulk_state()


@app.post("/api/bulk/stop")
def stop_bulk():
    """The game being analysed right now still finishes."""
    request.get_json()  # other websites can't send JSON here
    with progress_lock:
        bulk.update(waiting={}, total=0, failed=0)
        return bulk_state()
