"""Sessions, CSRF protection, rate limiting and response headers."""
import functools
import hmac
import secrets
import time

from flask import abort, flash, g, jsonify, redirect, request, session, url_for

from .db import get_db


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def load_user():
    g.user = None
    uid = session.get("uid")
    if uid is None:
        return
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if user is None or user["session_version"] != session.get("ver"):
        session.clear()
        return
    g.user = user


def check_csrf():
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
    expected = session.get("csrf", "")
    if not expected or not hmac.compare_digest(sent.encode(), expected.encode()):
        abort(400, "Your session expired. Reload the page and try again.")


def login_user(user):
    session.clear()
    session.permanent = True
    session["uid"] = user["id"]
    session["ver"] = user["session_version"]
    csrf_token()


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify(error="Sign in to continue."), 401
            flash("Sign in or create an account to enter the archive.", "info")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)
    return wrapped


def too_many(bucket, limit, window=600):
    db = get_db()
    db.execute("DELETE FROM attempts WHERE created_at < ?", (time.time() - 3600,))
    count = db.execute("SELECT COUNT(*) FROM attempts WHERE bucket = ? AND created_at > ?",
                       (bucket, time.time() - window)).fetchone()[0]
    return count >= limit


def record_attempt(bucket):
    get_db().execute("INSERT INTO attempts VALUES (?, ?)", (bucket, time.time()))


def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if response.mimetype == "text/html":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
    if not request.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "no-store"
    return response
