"""Page routes. The original file names are kept so existing links continue to work."""
from datetime import datetime

from flask import Blueprint, g, render_template, request

from . import game, puzzles
from .db import get_db
from .security import login_required

bp = Blueprint("pages", __name__)


@bp.app_template_filter("day")
def day(value):
    return datetime.fromisoformat(value).strftime("%d %b %Y, %H:%M UTC") if value else "—"


@bp.app_template_filter("duration")
def duration(seconds):
    if seconds is None:
        return "—"
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours}h {rest // 60:02d}m" if hours else f"{rest // 60}m {rest % 60:02d}s"


@bp.get("/")
@bp.get("/index.html")
def home():
    return render_template("index.html", page="home")


@bp.get("/museum.html")
def museum():
    return render_template("museum.html", page="museum")


@bp.get("/about.html")
def about():
    return render_template("about.html", page="about")


@bp.get("/briefing.html")
def briefing():
    return render_template("briefing.html", page="briefing")


@bp.get("/mission.html")
@login_required
def mission():
    return render_template("mission.html", page="mission")


@bp.get("/success.html")
@login_required
def success():
    db = get_db()
    wanted = request.args.get("game", type=int)
    row = None
    if wanted and 0 < wanted < 2 ** 62:
        row = db.execute("SELECT * FROM games WHERE id=? AND user_id=?", (wanted, g.user["id"])).fetchone()
    row = row or db.execute("SELECT * FROM games WHERE user_id=? AND status='completed' ORDER BY id DESC LIMIT 1",
                            (g.user["id"],)).fetchone() or game.latest_game(g.user["id"])
    flags = game.tier_progress(row["id"]) if row else [False, False, False]
    cert = db.execute("SELECT number FROM certificates WHERE game_id=?", (row["id"],)).fetchone() if row else None
    return render_template("success.html", page="success", result=row, flags=flags, cert=cert,
                           complete=bool(row and row["status"] == "completed"))


@bp.get("/dashboard.html")
@login_required
def dashboard():
    db, uid = get_db(), g.user["id"]
    state = game.state(uid)
    totals = db.execute(
        "SELECT COUNT(*) AS played, COALESCE(SUM(wrong_count),0) AS wrong, COALESCE(SUM(hint_count),0) AS hints,"
        " COALESCE(SUM(status='completed'),0) AS completed, MAX(CASE WHEN status='completed' THEN score END) AS best"
        " FROM games WHERE user_id=?", (uid,)).fetchone()
    history = db.execute(
        "SELECT g.*, (SELECT COUNT(*) FROM challenges c WHERE c.game_id=g.id AND c.solved_at IS NOT NULL) AS solved,"
        " (SELECT number FROM certificates x WHERE x.game_id=g.id) AS certificate"
        " FROM games g WHERE g.user_id=? ORDER BY g.id DESC LIMIT 25", (uid,)).fetchall()
    certificates = db.execute("SELECT * FROM certificates WHERE user_id=? ORDER BY id DESC", (uid,)).fetchall()
    return render_template("dashboard.html", page="dashboard", state=state, totals=totals, history=history,
                           certificates=certificates, total_levels=puzzles.TOTAL_LEVELS)


@bp.get("/leaderboard.html")
def leaderboard():
    rows = get_db().execute(
        "SELECT * FROM (SELECT u.id AS user_id, u.username, g.score,"
        " CAST(strftime('%s', g.finished_at) AS INTEGER) - CAST(strftime('%s', g.started_at) AS INTEGER) AS seconds,"
        " g.finished_at,"
        " EXISTS(SELECT 1 FROM certificates c WHERE c.user_id=u.id) AS certified,"
        " ROW_NUMBER() OVER (PARTITION BY u.id ORDER BY g.score DESC,"
        "   CAST(strftime('%s', g.finished_at) AS INTEGER) - CAST(strftime('%s', g.started_at) AS INTEGER), g.id) AS place"
        " FROM games g JOIN users u ON u.id=g.user_id WHERE g.status='completed')"
        " WHERE place=1 ORDER BY score DESC, seconds, finished_at LIMIT 20").fetchall()
    return render_template("leaderboard.html", page="leaderboard", rows=rows)
