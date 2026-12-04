"""CERTIFIED ARCHIVE BREAKER: awarded only by the server, drawn once for both PDF and screen."""
import hashlib
import hmac
import io
import math
import random
import secrets
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from flask import Blueprint, abort, current_app, g, render_template, request, send_file, url_for
from markupsafe import Markup
from reportlab.graphics.barcode import qrencoder
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .db import get_db, now
from .puzzles import TOTAL_LEVELS
from .security import login_required

bp = Blueprint("certificate", __name__)
WIDTH, HEIGHT = 842, 595  # A4 landscape in points
GREEN, GOLD, PALE_GOLD, TEXT, SOFT, DARK = "#2bff88", "#c9a85c", "#ecd9a0", "#e9fff2", "#8fc4a6", "#020905"
FONT_FILES = {"serif": "Cardo-Regular.ttf", "serif-bold": "Cardo-Bold.ttf", "serif-italic": "Cardo-Italic.ttf",
              "mono": "AnonymousPro-Regular.ttf", "mono-bold": "AnonymousPro-Bold.ttf"}


def _register_fonts():
    folder = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    for name, filename in FONT_FILES.items():
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(folder / filename)))


# ---------- awarding and verification ----------
def _signature(user_id, game_id, number, code, name, awarded):
    message = "|".join(map(str, (user_id, game_id, number, code, name, awarded))).encode()
    return hmac.new(current_app.config["SECRET_KEY"].encode(), message, hashlib.sha256).hexdigest()


def _qualifies(db, game_id):
    game = db.execute("SELECT * FROM games WHERE id=?", (game_id,)).fetchone()
    solved = db.execute("SELECT COUNT(*) FROM challenges WHERE game_id=? AND solved_at IS NOT NULL", (game_id,)).fetchone()[0]
    return bool(game and game["status"] == "completed" and game["score"] == 100 and game["wrong_count"] == 0
                and game["hint_count"] == 0 and solved == TOTAL_LEVELS)


def award_if_earned(db, game_id):
    """Called inside the transaction that completes a game. There is no web route that awards certificates."""
    if not _qualifies(db, game_id):
        return None
    game = db.execute("SELECT * FROM games WHERE id=?", (game_id,)).fetchone()
    user = db.execute("SELECT * FROM users WHERE id=?", (game["user_id"],)).fetchone()
    name = f"{user['first_name']} {user['last_name']}"
    awarded = now()
    number = f"TLA-2046-{secrets.token_hex(4).upper()}"
    code = secrets.token_urlsafe(15)
    db.execute("INSERT INTO certificates (user_id,game_id,number,verify_code,full_name,awarded_at,signature)"
               " VALUES (?,?,?,?,?,?,?)",
               (user["id"], game_id, number, code, name, awarded,
                _signature(user["id"], game_id, number, code, name, awarded)))
    return number


def _authentic(row):
    if row is None:
        return False
    expected = _signature(row["user_id"], row["game_id"], row["number"], row["verify_code"], row["full_name"], row["awarded_at"])
    return hmac.compare_digest(expected, row["signature"]) and _qualifies(get_db(), row["game_id"])


def _owned(number):
    row = get_db().execute("SELECT * FROM certificates WHERE number=? AND user_id=?", (number, g.user["id"])).fetchone()
    if not _authentic(row):
        abort(404, "No certificate with that number belongs to your account.")
    return row


def verify_url(row):
    path = url_for("certificate.verify", code=row["verify_code"])
    base = current_app.config["PUBLIC_URL"] or request.url_root.rstrip("/")
    return base + path


def pretty_date(value):
    moment = datetime.fromisoformat(value)
    return f"{moment.day} {moment.strftime('%B %Y')}"


# ---------- two drawing back-ends sharing one layout; coordinates start at the top left ----------
class PdfSurface:
    def __init__(self, canvas):
        self.c = canvas

    def shape(self, points, fill=None, stroke=None, width=1, opacity=1, closed=True):
        path = self.c.beginPath()
        path.moveTo(points[0][0], HEIGHT - points[0][1])
        for x, y in points[1:]:
            path.lineTo(x, HEIGHT - y)
        if closed:
            path.close()
        self._paint(fill, stroke, width, opacity)
        self.c.drawPath(path, fill=bool(fill), stroke=bool(stroke))
        self.c.restoreState()

    def circle(self, x, y, radius, fill=None, stroke=None, width=1, opacity=1):
        self._paint(fill, stroke, width, opacity)
        self.c.circle(x, HEIGHT - y, radius, fill=bool(fill), stroke=bool(stroke))
        self.c.restoreState()

    def text(self, x, y, value, font, size, color, anchor="middle", spacing=0, opacity=1):
        total = text_width(value, font, size, spacing)
        x -= total / 2 if anchor == "middle" else total if anchor == "end" else 0
        self._paint(color, None, 1, opacity)
        item = self.c.beginText(x, HEIGHT - y)
        item.setFont(font, size)
        item.setCharSpace(spacing)
        item.textOut(value)
        self.c.drawText(item)
        self.c.restoreState()

    def _paint(self, fill, stroke, width, opacity):
        self.c.saveState()
        if fill:
            self.c.setFillColor(HexColor(fill))
            self.c.setFillAlpha(opacity)
        if stroke:
            self.c.setStrokeColor(HexColor(stroke))
            self.c.setStrokeAlpha(opacity)
            self.c.setLineWidth(width)


class SvgSurface:
    def __init__(self):
        self.parts = []

    def shape(self, points, fill=None, stroke=None, width=1, opacity=1, closed=True):
        d = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in points) + (" Z" if closed else "")
        self.parts.append(f'<path d="{d}" fill="{fill or "none"}" stroke="{stroke or "none"}" stroke-width="{width}" opacity="{opacity}"/>')

    def circle(self, x, y, radius, fill=None, stroke=None, width=1, opacity=1):
        self.parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:.2f}" fill="{fill or "none"}" stroke="{stroke or "none"}" stroke-width="{width}" opacity="{opacity}"/>')

    def text(self, x, y, value, font, size, color, anchor="middle", spacing=0, opacity=1):
        total = text_width(value, font, size, spacing)
        x -= total / 2 if anchor == "middle" else total if anchor == "end" else 0
        family = "Cert Serif" if font.startswith("serif") else "Archive Mono"
        weight = "700" if font.endswith("bold") else "400"
        style = "italic" if font.endswith("italic") else "normal"
        self.parts.append(f'<text x="{x:.2f}" y="{y:.2f}" font-family="{family}" font-weight="{weight}" font-style="{style}" '
                          f'font-size="{size}" letter-spacing="{spacing}" textLength="{total:.2f}" lengthAdjust="spacingAndGlyphs" '
                          f'fill="{color}" opacity="{opacity}" xml:space="preserve">{escape(value)}</text>')


def text_width(value, font, size, spacing=0):
    return pdfmetrics.stringWidth(value, font, size) + spacing * max(len(value) - 1, 0)


def box(surface, x, y, w, h, **style):
    surface.shape([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], **style)


def draw(s, cert, link):
    _register_fonts()
    rng = random.Random(cert["number"])
    cx = WIDTH / 2
    box(s, 0, 0, WIDTH, HEIGHT, fill=DARK)
    # security patterns: grid, guilloche rosettes, binary micro-print and circuit traces
    for x in range(0, WIDTH, 26):
        s.shape([(x, 0), (x, HEIGHT)], stroke=GREEN, width=.25, opacity=.07, closed=False)
    for y in range(0, HEIGHT, 26):
        s.shape([(0, y), (WIDTH, y)], stroke=GREEN, width=.25, opacity=.07, closed=False)
    for lobes, radius, color in ((11, 220, GREEN), (17, 196, GOLD), (23, 168, GREEN)):
        points = []
        for step in range(0, 721):
            angle = math.radians(step / 2)
            rr = radius + 22 * math.sin(lobes * angle)
            points.append((cx + rr * 1.35 * math.cos(angle), 300 + rr * math.sin(angle)))
        s.shape(points, stroke=color, width=.45, opacity=.13)
    for y in (39.5, 561):
        s.text(cx, y, "".join(rng.choice("01") for _ in range(168)), "mono", 6.4, GREEN, opacity=.5)
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        def at(x, y):
            return (x if sx > 0 else WIDTH - x, y if sy > 0 else HEIGHT - y)
        for i in range(4):
            trace = [at(34, 66 + i * 13), at(54 + i * 9, 66 + i * 13), at(72 + i * 9, 84 + i * 13), at(72 + i * 9, 106 + i * 15)]
            s.shape(trace, stroke=GREEN, width=.8, opacity=.5, closed=False)
            s.circle(*trace[-1], 1.8, fill=GREEN, opacity=.8)
    box(s, 16, 16, WIDTH - 32, HEIGHT - 32, stroke=GOLD, width=2.4)
    box(s, 24, 24, WIDTH - 48, HEIGHT - 48, stroke=GOLD, width=.6)
    box(s, 30, 30, WIDTH - 60, HEIGHT - 60, stroke=GREEN, width=.6, opacity=.55)
    for x, y in ((16, 16), (WIDTH - 16, 16), (16, HEIGHT - 16), (WIDTH - 16, HEIGHT - 16)):
        s.shape([(x, y - 9), (x + 9, y), (x, y + 9), (x - 9, y)], fill=DARK, stroke=GOLD, width=1.4)

    s.text(cx, 74, "THE LAST ARCHIVE  ·  2046", "mono-bold", 13, GREEN, spacing=4)
    s.text(cx, 91, "THE MUSEUM OF HUMANITY'S ACHIEVEMENTS", "mono", 8.5, SOFT, spacing=2.5)
    s.shape([(cx, 102), (cx + 7, 109), (cx, 116), (cx - 7, 109)], fill=GOLD)
    s.shape([(cx - 150, 109), (cx - 16, 109)], stroke=GOLD, width=.7, closed=False)
    s.shape([(cx + 16, 109), (cx + 150, 109)], stroke=GOLD, width=.7, closed=False)
    s.text(cx, 145, "CERTIFICATE OF ACHIEVEMENT", "serif", 14, PALE_GOLD, spacing=5)
    s.text(cx, 191, "CERTIFIED ARCHIVE BREAKER", "serif-bold", 36, PALE_GOLD, spacing=2)
    s.text(cx, 222, "This certifies that", "serif-italic", 14, SOFT)
    name, size = cert["full_name"], 46
    while text_width(name, "serif-italic", size) > 610 and size > 14:
        size -= 1
    s.text(cx, 276, name, "serif-italic", size, TEXT)
    s.shape([(cx - 250, 293), (cx + 250, 293)], stroke=GOLD, width=.8, closed=False)
    s.text(cx, 320, f"restored the Museum of Humanity's Achievements by solving all {TOTAL_LEVELS} cybersecurity", "serif", 13.5, TEXT)
    s.text(cx, 339, "challenges without a single incorrect answer and without using a hint.", "serif", 13.5, TEXT)

    for x, label, value in ((cx - 175, "FINAL SCORE", "100/100"), (cx, "DATE OF ACHIEVEMENT", pretty_date(cert["awarded_at"])),
                            (cx + 175, "CERTIFICATE NUMBER", cert["number"])):
        box(s, x - 80, 361, 160, 48, fill="#04150b", stroke=GREEN, width=.7, opacity=.95)
        s.text(x, 376, label, "mono", 7.5, SOFT, spacing=1.2)
        s.text(x, 397, value, "mono-bold", 13, GREEN)

    # signature
    stroke = [(104, 481), (112, 455), (119, 447), (121, 458), (110, 489), (124, 470), (134, 462), (133, 478), (143, 476),
              (152, 463), (154, 477), (165, 474), (176, 450), (172, 478), (184, 469), (193, 468), (196, 478), (214, 466), (246, 462)]
    smooth = []
    for i in range(len(stroke) - 1):
        p0, p1, p2, p3 = (stroke[max(i - 1, 0)], stroke[i], stroke[i + 1], stroke[min(i + 2, len(stroke) - 1)])
        for k in range(8):
            t = k / 8
            smooth.append(tuple(.5 * (2 * p1[a] + (p2[a] - p0[a]) * t + (2 * p0[a] - 5 * p1[a] + 4 * p2[a] - p3[a]) * t * t
                                      + (3 * p1[a] - p0[a] - 3 * p2[a] + p3[a]) * t ** 3) for a in (0, 1)))
    s.shape(smooth + [stroke[-1]], stroke=TEXT, width=1.3, closed=False)
    s.shape([(86, 494), (270, 494)], stroke=GOLD, width=.8, closed=False)
    s.text(178, 509, "The Archive Curator", "serif-bold", 12, PALE_GOLD)
    s.text(178, 522, "MUSEUM OF HUMANITY'S ACHIEVEMENTS", "mono", 7, SOFT)

    # seal
    sy = 478
    for dx in (-1, 1):
        s.shape([(cx + dx * 8, sy + 20), (cx + dx * 36, sy + 54), (cx + dx * 23, sy + 51), (cx + dx * 15, sy + 60), (cx - dx * 6, sy + 30)], fill="#0d5a30")
    teeth = [(cx + (50 if i % 2 else 44) * math.cos(i * math.pi / 36), sy + (50 if i % 2 else 44) * math.sin(i * math.pi / 36)) for i in range(72)]
    s.shape(teeth, fill=GOLD)
    s.circle(cx, sy, 39, fill="#07170d", stroke=PALE_GOLD, width=1.2)
    s.circle(cx, sy, 33, stroke=GOLD, width=.5)
    s.shape([(cx, sy - 24), (cx + 13, sy - 11), (cx, sy + 2), (cx - 13, sy - 11)], stroke=GREEN, width=1.5)
    s.shape([(cx, sy - 17), (cx + 6, sy - 11), (cx, sy - 5), (cx - 6, sy - 11)], fill=GREEN)
    s.text(cx, sy + 15, "VERIFIED", "mono-bold", 9, PALE_GOLD, spacing=1)
    s.text(cx, sy + 25, "2046", "mono", 8, SOFT, spacing=2)

    # QR code that opens the public verification page
    qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    qr.addData(link)
    qr.make()
    count = qr.getModuleCount()
    side, left, top = 82, 654, 430
    module = side / count
    box(s, left - 8, top - 8, side + 16, side + 16, fill="#ffffff", stroke=GOLD, width=1.5)
    for row in range(count):
        for col in range(count):
            if qr.isDark(row, col):
                box(s, left + col * module, top + row * module, module + .12, module + .12, fill="#000000")
    s.text(left + side / 2, 533, "SCAN TO VERIFY", "mono-bold", 8, GREEN, spacing=1)
    s.text(cx, 577 - 28, f"Verification ID  {cert['verify_code']}   ·   Awarded in The Last Archive 2046 cybersecurity game", "mono", 7.2, SOFT)


def render_pdf(cert, link):
    _register_fonts()
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=(WIDTH, HEIGHT))
    canvas.setTitle(f"Certified Archive Breaker - {cert['full_name']}")
    canvas.setAuthor("The Last Archive 2046")
    canvas.setSubject(f"Certificate {cert['number']}")
    draw(PdfSurface(canvas), cert, link)
    canvas.showPage()
    canvas.save()
    buffer.seek(0)
    return buffer


def render_svg(cert, link):
    surface = SvgSurface()
    draw(surface, cert, link)
    label = escape(f"Certified Archive Breaker certificate for {cert['full_name']}", {'"': "&quot;"})
    return Markup(f'<svg class="certificate-svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{label}">'
                  + "".join(surface.parts) + "</svg>")


@bp.get("/certificate/<number>")
@login_required
def view(number):
    row = _owned(number)
    link = verify_url(row)
    return render_template("certificate.html", cert=row, svg=render_svg(row, link), link=link,
                           public=bool(current_app.config["PUBLIC_URL"]))


@bp.get("/certificate/<number>/download.pdf")
@login_required
def download(number):
    row = _owned(number)
    return send_file(render_pdf(row, verify_url(row)), mimetype="application/pdf", as_attachment=True,
                     download_name=f"Archive-Breaker-{row['number']}.pdf")


@bp.get("/verify/<code>")
def verify(code):
    row = get_db().execute("SELECT * FROM certificates WHERE verify_code=?", (code,)).fetchone()
    if not _authentic(row):
        return render_template("verify.html", cert=None), 404
    return render_template("verify.html", cert=row, date=pretty_date(row["awarded_at"]),
                           svg=render_svg(row, verify_url(row)))
