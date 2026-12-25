"""One SQLite file: raw games and raw engine results. Labels are always recalculated;
measures only caches them for the stats page, until a rule changes."""
import json
import sqlite3
from contextlib import closing

from . import games
from .paths import DATA

DB_PATH = DATA / "reviews.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS games (
    id TEXT PRIMARY KEY,
    pgn TEXT NOT NULL,
    chesscom_accuracy TEXT,
    analysis TEXT,
    added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS measures (id TEXT PRIMARY KEY, version TEXT NOT NULL, data TEXT NOT NULL);
"""


def _update_ids(con):
    """Once per database: IDs used to leave out the moves of games with a chess.com link."""
    if con.execute("PRAGMA user_version").fetchone()[0]:
        return
    con.execute("BEGIN IMMEDIATE")  # another request may be doing the same
    if not con.execute("PRAGMA user_version").fetchone()[0]:
        for row in con.execute("SELECT id, pgn FROM games").fetchall():
            con.execute("UPDATE games SET id = ? WHERE id = ?", (games.pgn_id(row["pgn"]), row["id"]))
        con.execute("DELETE FROM measures")  # recalculated when needed
        con.execute("PRAGMA user_version = 1")


def _run(sql, args=()):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH, timeout=10)) as con, con:
        con.row_factory = sqlite3.Row
        con.executescript(SCHEMA)
        _update_ids(con)
        return con.execute(sql, args).fetchall()


def get_username():
    rows = _run("SELECT value FROM settings WHERE key = 'username'")
    return rows[0]["value"] if rows else None


def set_username(name):
    _run("INSERT OR REPLACE INTO settings VALUES ('username', ?)", (name,))


def add_game(game_id, pgn, accuracy):
    """Keeps an existing game, but fills in chess.com's accuracy if it has since appeared."""
    _run("""INSERT INTO games (id, pgn, chesscom_accuracy) VALUES (?, ?, ?)
            ON CONFLICT (id) DO UPDATE
            SET chesscom_accuracy = COALESCE(excluded.chesscom_accuracy, chesscom_accuracy)""",
         (game_id, pgn, json.dumps(accuracy) if accuracy else None))


def get_game(game_id):
    rows = _run("SELECT * FROM games WHERE id = ?", (game_id,))
    return rows[0] if rows else None


def save_analysis(game_id, positions):
    _run("UPDATE games SET analysis = ? WHERE id = ?", (json.dumps(positions), game_id))


def all_games():
    return _run("SELECT id, pgn, analysis IS NOT NULL AS reviewed FROM games ORDER BY added DESC, rowid DESC")


def measures(version):
    return _run("SELECT id, data FROM measures WHERE version = ?", (version,))


def unmeasured(version):
    return _run("""SELECT id, pgn, analysis FROM games WHERE analysis IS NOT NULL
                   AND id NOT IN (SELECT id FROM measures WHERE version = ?)""", (version,))


def save_measure(game_id, version, data):
    _run("INSERT OR REPLACE INTO measures VALUES (?, ?, ?)", (game_id, version, json.dumps(data)))
