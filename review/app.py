"""Local web server: a JSON API plus the built page."""
import io
import json
import logging
import queue
import re
import threading
from pathlib import Path

import chess.pgn
from flask import Flask, jsonify, request

from . import chesscom, db, engine, games, scoring

app = Flask(__name__, static_folder=str(Path(__file__).parent.parent / "web" / "dist"), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 1_000_000
# Stops other websites reaching this server through a rebound domain name.
app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
logging.getLogger("werkzeug").setLevel(logging.WARNING)

jobs = queue.Queue()
progress = {}  # game id -> {"done", "total"} while waiting or running, or {"error"} after a failure
progress_lock = threading.Lock()


def worker():
    while True:
        game_id = jobs.get()

        def report(done, total):
            progress[game_id] = {"done": done, "total": total}

        try:
            game = games.parse(db.get_game(game_id)["pgn"])
            db.save_analysis(game_id, engine.analyse(game, report))
            del progress[game_id]
        except Exception as e:
            app.logger.exception("Analysis failed")
            progress[game_id] = {"error": f"The analysis failed: {e}"}


threading.Thread(target=worker, daemon=True).start()


def fail(message, status=400):
    return jsonify(error=message), status


@app.errorhandler(chesscom.ChessComError)
def chesscom_failed(e):
    return fail(str(e), 502)


@app.errorhandler(games.BadPgn)
def bad_pgn(e):
    return fail(str(e))


def valid_username(name):
    return re.fullmatch(r"[A-Za-z0-9_-]{1,50}", name)


def read_headers(pgn):
    return chess.pgn.read_headers(io.StringIO(pgn))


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


@app.get("/api/games")
def read_games():
    username, month = request.args.get("username", "").strip(), request.args.get("month", "")
    if not valid_username(username) or not re.fullmatch(r"\d{4}/\d{2}", month):
        return fail("Unknown username or month.")
    reviewed = {g["id"] for g in db.all_games() if g["reviewed"]}
    result = []
    for g in chesscom.games(username, month):
        headers = read_headers(g["pgn"])
        game_id = games.game_id(chess.pgn.Game(headers))
        result.append({**games.summary(headers), "id": game_id, "reviewed": game_id in reviewed, "pgn": g["pgn"],
                       "supported": g["rules"] == "chess", "rules": g["rules"], "timeClass": g["time_class"],
                       "accuracies": g.get("accuracies")})
    return jsonify(games=result)


@app.get("/api/reviews")
def list_reviews():
    return jsonify(games=[{**games.summary(read_headers(g["pgn"])), "id": g["id"], "reviewed": bool(g["reviewed"])}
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
                jobs.put(game_id)
            return jsonify(progress=state)
    game = games.parse(row["pgn"])
    return jsonify(review={
        **games.summary(game.headers), **scoring.review(game, json.loads(row["analysis"])),
        "id": game_id, "username": db.get_username(),
        "chesscomAccuracy": json.loads(row["chesscom_accuracy"] or "null")})
