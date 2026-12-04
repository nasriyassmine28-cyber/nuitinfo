"""Application factory for THE LAST ARCHIVE 2046."""
import os
import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from . import db, security

ROOT = Path(__file__).resolve().parent.parent


def _secret_key(instance):
    """Use SECRET_KEY from the environment, otherwise create one once and keep it server-side."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = instance / "secret.key"
    if not path.exists():
        instance.mkdir(parents=True, exist_ok=True)
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
                handle.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    return path.read_text().strip()


def create_app(overrides=None):
    overrides = overrides or {}
    instance = Path(overrides.get("INSTANCE") or os.environ.get("ARCHIVE_DATA") or ROOT / "instance")
    app = Flask(__name__, static_folder=str(ROOT / "assets"), static_url_path="/assets",
                template_folder=str(ROOT / "templates"))
    app.config.update(
        DATABASE=str(instance / "archive.db"),
        PUBLIC_URL=os.environ.get("PUBLIC_URL", "").rstrip("/"),
        SMTP_HOST=os.environ.get("SMTP_HOST", ""),
        SMTP_PORT=int(os.environ.get("SMTP_PORT", "587")),
        SMTP_USER=os.environ.get("SMTP_USER", ""),
        SMTP_PASSWORD=os.environ.get("SMTP_PASSWORD", ""),
        MAIL_FROM=os.environ.get("MAIL_FROM", ""),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        MAX_CONTENT_LENGTH=32 * 1024,
    )
    app.config.update(overrides)
    app.config.setdefault("SECRET_KEY", None)
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = _secret_key(instance)
    db.init_db(app)

    from . import auth, certificate, game, pages
    app.register_blueprint(auth.bp)
    app.register_blueprint(game.bp)
    app.register_blueprint(certificate.bp)
    app.register_blueprint(pages.bp)

    app.before_request(security.load_user)
    app.before_request(security.check_csrf)
    app.after_request(security.security_headers)

    @app.context_processor
    def shared():
        user = g.get("user")
        return {"user": user, "csrf_token": security.csrf_token,
                "records": game.recovered_ever(user["id"]) if user else [False, False, False],
                "live_score": game.current_score(user["id"]) if user else None}

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            return jsonify(error=error.description), error.code
        if not hasattr(g, "user"):
            g.user = None
        return render_template("error.html", code=error.code, message=error.description), error.code

    return app
