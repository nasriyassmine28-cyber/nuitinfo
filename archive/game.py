"""Game rules. The browser only ever sends an answer or asks for a hint; the score lives here."""
import json
import random

from flask import Blueprint, g, jsonify, request

from . import certificate, puzzles
from .db import get_db, now, transaction
from .security import login_required

bp = Blueprint("game", __name__, url_prefix="/api/game")
START_SCORE, WRONG_PENALTY, HINT_PENALTY = 100, 10, 15


class Refused(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


@bp.errorhandler(Refused)
def refused(error):
    return jsonify(error=str(error), state=state(g.user["id"])), error.status


def latest_game(user_id):
    return get_db().execute(
        "SELECT * FROM games WHERE user_id=? AND status IN ('active','completed')"
        " ORDER BY (status='active') DESC, id DESC LIMIT 1", (user_id,)).fetchone()


def current_score(user_id):
    game = latest_game(user_id)
    return game["score"] if game else START_SCORE


def tier_progress(game_id):
    """Which of the three museum records are recovered within one game."""
    solved = {row["level"] for row in get_db().execute(
        "SELECT level FROM challenges WHERE game_id=? AND solved_at IS NOT NULL", (game_id,))}
    result, first = [], 1
    for _, _, categories in puzzles.TIERS:
        result.append(all(level in solved for level in range(first, first + len(categories))))
        first += len(categories)
    return result


def recovered_ever(user_id):
    flags = [False, False, False]
    for row in get_db().execute("SELECT id FROM games WHERE user_id=?", (user_id,)):
        flags = [a or b for a, b in zip(flags, tier_progress(row["id"]))]
    return flags


def state(user_id):
    game = latest_game(user_id)
    if game is None:
        return {"game": None, "total": puzzles.TOTAL_LEVELS, "score": START_SCORE}
    rows = get_db().execute("SELECT * FROM challenges WHERE game_id=? ORDER BY level", (game["id"],)).fetchall()
    current = next((r for r in rows if r["solved_at"] is None), None) if game["status"] == "active" else None
    levels, first = [], 1
    tiers = []
    for tier, record, categories in puzzles.TIERS:
        tiers.append({"tier": tier, "record": record, "from": first, "to": first + len(categories) - 1})
        first += len(categories)
    for row in rows:
        label, title = puzzles.CATEGORIES[row["category"]]
        tier = next(t["tier"] for t in tiers if t["from"] <= row["level"] <= t["to"])
        status = "solved" if row["solved_at"] else "current" if current and row["id"] == current["id"] else "locked"
        levels.append({"level": row["level"], "category": label, "title": title, "tier": tier, "status": status})
    shown = None
    if current:
        payload = json.loads(current["payload"])
        meta = levels[current["level"] - 1]
        shown = {"id": current["id"], **meta, **payload,
                 "hint": current["hint"] if current["hint_used"] else None, "wrong": current["wrong_count"]}
    certificate_row = get_db().execute("SELECT number FROM certificates WHERE game_id=?", (game["id"],)).fetchone()
    return {"total": puzzles.TOTAL_LEVELS, "score": game["score"],
            "game": {"id": game["id"], "status": game["status"], "score": game["score"], "wrong": game["wrong_count"],
                     "hints": game["hint_count"], "solved": sum(1 for r in rows if r["solved_at"]),
                     "records": tier_progress(game["id"]), "tiers": tiers, "levels": levels, "current": shown,
                     "certificate": certificate_row["number"] if certificate_row else None}}


def start_game(user_id, abandon):
    rng = random.SystemRandom()
    with transaction() as db:
        active = db.execute("SELECT id FROM games WHERE user_id=? AND status='active'", (user_id,)).fetchone()
        if active:
            if not abandon:
                raise Refused("You already have a game in progress.")
            db.execute("UPDATE games SET status='abandoned', finished_at=? WHERE id=?", (now(), active["id"]))
        history = db.execute("SELECT c.template, c.fingerprint FROM challenges c JOIN games g ON g.id=c.game_id"
                             " WHERE g.user_id=?", (user_id,)).fetchall()
        use = {}
        for row in history:
            use[row["template"]] = use.get(row["template"], 0) + 1
        game_id = db.execute("INSERT INTO games (user_id,status,score,started_at) VALUES (?,'active',?,?)",
                             (user_id, START_SCORE, now())).lastrowid
        for item in puzzles.build_game(rng, use, {row["fingerprint"] for row in history}):
            payload = {k: item[k] for k in ("brief", "blocks", "label", "placeholder")}
            db.execute("INSERT INTO challenges (game_id,level,category,template,fingerprint,payload,answer,normaliser,hint)"
                       " VALUES (?,?,?,?,?,?,?,?,?)",
                       (game_id, item["level"], item["category"], item["template"], item["fingerprint"],
                        json.dumps(payload), json.dumps(item["answers"]), item["norm"], item["hint"]))


def _current_challenge(db, user_id, challenge_id):
    """Only the lowest unsolved level of the player's own active game may be acted on."""
    row = db.execute(
        "SELECT c.*, g.score FROM challenges c JOIN games g ON g.id=c.game_id"
        " WHERE g.user_id=? AND g.status='active' AND c.solved_at IS NULL ORDER BY c.level LIMIT 1", (user_id,)).fetchone()
    if row is None or row["id"] != challenge_id:
        raise Refused("That challenge is no longer current. Your screen has been refreshed; no points were deducted.")
    return row


def _log(db, row, kind, score):
    db.execute("INSERT INTO events (game_id,challenge_id,kind,score_after,created_at) VALUES (?,?,?,?,?)",
               (row["game_id"], row["id"], kind, score, now()))


def submit_answer(user_id, challenge_id, answer):
    with transaction() as db:
        row = _current_challenge(db, user_id, challenge_id)
        norm = row["normaliser"]
        correct = puzzles.normalise(answer, norm) in {puzzles.normalise(a, norm) for a in json.loads(row["answer"])}
        if not correct:
            score = max(0, row["score"] - WRONG_PENALTY)
            db.execute("UPDATE games SET score=?, wrong_count=wrong_count+1 WHERE id=?", (score, row["game_id"]))
            db.execute("UPDATE challenges SET wrong_count=wrong_count+1 WHERE id=?", (row["id"],))
            _log(db, row, "wrong", score)
            return {"correct": False, "lost": row["score"] - score}
        db.execute("UPDATE challenges SET solved_at=? WHERE id=?", (now(), row["id"]))
        _log(db, row, "correct", row["score"])
        left = db.execute("SELECT COUNT(*) FROM challenges WHERE game_id=? AND solved_at IS NULL",
                          (row["game_id"],)).fetchone()[0]
        if left == 0:
            db.execute("UPDATE games SET status='completed', finished_at=? WHERE id=?", (now(), row["game_id"]))
            certificate.award_if_earned(db, row["game_id"])
        return {"correct": True, "completed": left == 0}


def use_hint(user_id, challenge_id):
    with transaction() as db:
        row = _current_challenge(db, user_id, challenge_id)
        if row["hint_used"]:
            return {"hint": row["hint"], "lost": 0}
        score = max(0, row["score"] - HINT_PENALTY)
        db.execute("UPDATE games SET score=?, hint_count=hint_count+1 WHERE id=?", (score, row["game_id"]))
        db.execute("UPDATE challenges SET hint_used=1 WHERE id=?", (row["id"],))
        _log(db, row, "hint", score)
        return {"hint": row["hint"], "lost": row["score"] - score}


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise Refused("Invalid request.", 400)
    return data


def _challenge_id(data):
    value = data.get("challenge_id")
    if type(value) is not int or not 0 < value < 2 ** 62:
        raise Refused("Invalid challenge.", 400)
    return value


@bp.get("")
@login_required
def get_state():
    return jsonify(state=state(g.user["id"]))


@bp.post("/new")
@login_required
def new():
    start_game(g.user["id"], _body().get("abandon") is True)
    return jsonify(state=state(g.user["id"]))


@bp.post("/answer")
@login_required
def answer():
    data = _body()
    challenge_id, value = _challenge_id(data), data.get("answer")
    if not isinstance(value, str) or not value.strip():
        raise Refused("Type an answer first. Nothing was deducted.", 400)
    if len(value) > 200:
        raise Refused("That answer is too long. Nothing was deducted.", 400)
    result = submit_answer(g.user["id"], challenge_id, value)
    return jsonify(result=result, state=state(g.user["id"]))


@bp.post("/hint")
@login_required
def hint():
    result = use_hint(g.user["id"], _challenge_id(_body()))
    return jsonify(result=result, state=state(g.user["id"]))
