"""Registration, login, logout and password recovery."""
import re
import secrets
import smtplib
import ssl
import sqlite3
import threading
import unicodedata
from email.message import EmailMessage

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db, now
from .security import login_required, login_user, record_attempt, too_many

bp = Blueprint("auth", __name__)
USERNAME = re.compile(r"[A-Za-z0-9_]{3,20}")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")
_DUMMY = generate_password_hash("timing-equaliser")


def _name_ok(value):
    """Latin letters (accents included), so every accepted name can be printed on the certificate."""
    if not 1 <= len(value) <= 40 or not value[0].isalpha():
        return False
    return all(c in " -'’." or (c.isalpha() and unicodedata.name(c, "").startswith("LATIN")) for c in value)


def password_problem(password):
    if not 8 <= len(password) <= 128:
        return "Use 8 to 128 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Include at least one letter and one number."
    return None


def _password_errors(form, errors):
    password, confirm = form.get("password", ""), form.get("confirm_password", "")
    problem = password_problem(password)
    if problem:
        errors["password"] = problem
    if password != confirm:
        errors["confirm_password"] = "The two passwords do not match."


def new_recovery_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(4))


def _clean_code(code):
    return re.sub(r"[^A-Z0-9]", "", code.upper())


def _safe_next(target):
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target \
            and all(ord(c) > 31 for c in target):
        return target
    return url_for("pages.dashboard")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("pages.dashboard"))
    form, errors = request.form, {}
    if request.method == "POST":
        bucket = f"register:{request.remote_addr}"
        first = unicodedata.normalize("NFC", " ".join(form.get("first_name", "").split()))
        last = unicodedata.normalize("NFC", " ".join(form.get("last_name", "").split()))
        username = form.get("username", "").strip()
        email = form.get("email", "").strip().lower()
        if not _name_ok(first):
            errors["first_name"] = "Enter your first name in Latin letters (max 40)."
        if not _name_ok(last):
            errors["last_name"] = "Enter your last name in Latin letters (max 40)."
        if not USERNAME.fullmatch(username):
            errors["username"] = "3 to 20 letters, numbers or underscores."
        if len(email) > 254 or not EMAIL.fullmatch(email):
            errors["email"] = "Enter a valid email address."
        _password_errors(form, errors)
        db = get_db()
        if "username" not in errors and db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            errors["username"] = "That username is already taken."
        if "email" not in errors and db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            errors["email"] = "An account with that email already exists."
        if too_many(bucket, 20, 3600):
            errors["form"] = "Too many new accounts from this network. Try again later."
        if not errors:
            code = new_recovery_code()
            try:
                cursor = db.execute(
                    "INSERT INTO users (first_name,last_name,username,email,password_hash,recovery_hash,created_at)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (first, last, username, email, generate_password_hash(form["password"]),
                     generate_password_hash(_clean_code(code)), now()))
            except sqlite3.IntegrityError:
                errors["form"] = "That username or email was just taken. Choose another."
            else:
                record_attempt(bucket)
                login_user(db.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone())
                return render_template("recovery_code.html", code=code, user=db.execute(
                    "SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone())
    return render_template("register.html", form=form, errors=errors), 400 if errors else 200


@bp.route("/login", methods=["GET", "POST"])
def login():
    target = request.values.get("next", "")
    if g.user:
        return redirect(_safe_next(target))
    error, identity = None, ""
    if request.method == "POST":
        identity = request.form.get("identity", "").strip()
        password = request.form.get("password", "")
        bucket = f"login:{request.remote_addr}:{identity.lower()[:80]}"
        if too_many(bucket, 8) or too_many(f"login-ip:{request.remote_addr}", 40):
            error = "Too many failed attempts. Wait 10 minutes and try again."
        else:
            user = get_db().execute("SELECT * FROM users WHERE username = ? OR email = ?",
                                    (identity, identity)).fetchone()
            valid = check_password_hash(user["password_hash"] if user else _DUMMY, password[:128])
            if user and valid:
                login_user(user)
                return redirect(_safe_next(target))
            record_attempt(bucket)
            record_attempt(f"login-ip:{request.remote_addr}")
            error = "Username, email or password is incorrect."
    return render_template("login.html", error=error, identity=identity, next=target), 400 if error else 200


@bp.post("/logout")
def logout():
    if g.user:
        # retire the session version so a copied cookie stops working too (signs out every device)
        get_db().execute("UPDATE users SET session_version=session_version+1 WHERE id=?", (g.user["id"],))
    session.clear()
    flash("You are signed out. Your progress is saved.", "info")
    return redirect(url_for("auth.login"))


def email_enabled():
    c = current_app.config
    return bool(c["SMTP_HOST"] and c["MAIL_FROM"] and c["PUBLIC_URL"])


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="password-reset")


def send_mail(config, recipient, link):
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = "Reset your Last Archive password", config["MAIL_FROM"], recipient
    message.set_content(f"Use this link within 30 minutes to choose a new password:\n\n{link}\n\n"
                        "If you did not ask for this, ignore this message.")
    with smtplib.SMTP(config["SMTP_HOST"], config["SMTP_PORT"], timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if config["SMTP_USER"]:
            smtp.login(config["SMTP_USER"], config["SMTP_PASSWORD"])
        smtp.send_message(message)


def _deliver(config, logger, recipient, link):
    try:
        send_mail(config, recipient, link)
    except Exception:  # never reveal delivery state to the visitor
        logger.exception("Password reset email could not be sent")


def _set_password(user_id, password):
    """Changing the password also signs out every other session and retires the old recovery code."""
    code = new_recovery_code()
    db = get_db()
    db.execute("UPDATE users SET password_hash=?, recovery_hash=?, session_version=session_version+1 WHERE id=?",
               (generate_password_hash(password), generate_password_hash(_clean_code(code)), user_id))
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    login_user(user)
    return render_template("recovery_code.html", code=code, user=user)


@bp.route("/recover", methods=["GET", "POST"])
def recover():
    errors, sent, form = {}, False, request.form
    if request.method == "POST":
        email = form.get("email", "").strip().lower()
        bucket = f"recover:{request.remote_addr}"
        if too_many(bucket, 8):
            errors["form"] = "Too many recovery attempts. Wait 10 minutes."
        elif form.get("method") == "email" and email_enabled():
            record_attempt(bucket)
            user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if user:
                token = _serializer().dumps([user["id"], user["session_version"]])
                link = current_app.config["PUBLIC_URL"] + url_for("auth.reset", token=token)
                threading.Thread(target=_deliver, daemon=True,
                                 args=(dict(current_app.config), current_app.logger, user["email"], link)).start()
            sent = True
        else:
            _password_errors(form, errors)
            if not errors:
                user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
                valid = check_password_hash(user["recovery_hash"] if user else _DUMMY,
                                            _clean_code(form.get("recovery_code", "")[:60]))
                if user and valid:
                    return _set_password(user["id"], form["password"])
                record_attempt(bucket)
                errors["form"] = "That email and recovery code do not match."
    return render_template("recover.html", errors=errors, sent=sent, form=form,
                           email_enabled=email_enabled()), 400 if errors else 200


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    try:
        user_id, version = _serializer().loads(token, max_age=1800)
    except (BadSignature, ValueError, TypeError):
        user_id = version = None
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user or user["session_version"] != version:
        flash("That reset link has expired or was already used.", "error")
        return redirect(url_for("auth.recover"))
    errors = {}
    if request.method == "POST":
        _password_errors(request.form, errors)
        if not errors:
            return _set_password(user["id"], request.form["password"])
    return render_template("reset.html", errors=errors, token=token), 400 if errors else 200


@bp.post("/account/recovery-code")
@login_required
def regenerate_code():
    bucket = f"code:{g.user['id']}"
    if too_many(bucket, 8):
        flash("Too many incorrect passwords. Wait 10 minutes.", "error")
        return redirect(url_for("pages.dashboard"))
    if not check_password_hash(g.user["password_hash"], request.form.get("password", "")[:128]):
        record_attempt(bucket)
        flash("Password incorrect. Your recovery code was not changed.", "error")
        return redirect(url_for("pages.dashboard"))
    code = new_recovery_code()
    get_db().execute("UPDATE users SET recovery_hash=? WHERE id=?",
                     (generate_password_hash(_clean_code(code)), g.user["id"]))
    return render_template("recovery_code.html", code=code)
