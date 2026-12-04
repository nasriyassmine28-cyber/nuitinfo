"""Full browser journey against a real server.  Needs Playwright:  python -m tests.e2e [screenshot_folder]"""
import json
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import WSGIRequestHandler, make_server

from archive import create_app


class Quiet(WSGIRequestHandler):
    def log(self, *args):
        pass


def main(shots):
    shots.mkdir(parents=True, exist_ok=True)
    folder = tempfile.TemporaryDirectory()
    app = create_app({"INSTANCE": folder.name})
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    problems = []

    def sql(query, *args):
        db = sqlite3.connect(app.config["DATABASE"])
        rows = db.execute(query, args).fetchall()
        db.close()
        return rows

    def watch(page):
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: problems.append(f"{page.url}: {m.text}") if m.type == "error" and "status of 40" not in m.text else None)
        page.on("response", lambda r: problems.append(f"{r.status} {r.url}") if r.status >= 500 or (r.status == 404 and "/assets/" in r.url) else None)

    def layout(page, name):
        over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        broken = page.evaluate("[...document.images].filter(i => i.complete && !i.naturalWidth).map(i => i.src)")
        if over > 0 or broken:
            problems.append(f"layout {name}: overflow {over} broken {broken}")

    def current(user):
        return sql("SELECT c.id, c.answer, c.level FROM challenges c JOIN games g ON g.id=c.game_id JOIN users u ON u.id=g.user_id"
                   " WHERE u.username=? AND g.status='active' AND c.solved_at IS NULL ORDER BY c.level LIMIT 1", user)[0]

    def score(page, value):
        expect(page.locator("#scoreValue")).to_have_text(str(value))

    def solve(page, user, shot=False):
        _, answers, level = current(user)
        expect(page.locator("#puzzleNumber")).to_have_text(f"{level:02d}")
        if shot:
            page.screenshot(path=shots / f"level-{level:02d}.png", full_page=True)
        layout(page, f"level {level}")
        page.fill("#puzzleAnswer", json.loads(answers)[0])
        page.click("#submitAnswer")
        expect(page.locator("#gameFeedback")).to_contain_text("Correct")
        page.click("#continueBtn")

    def wrong(page, value):
        page.fill("#puzzleAnswer", "definitely wrong")
        page.click("#submitAnswer")
        score(page, value)

    def register(page, user, first, last):
        page.goto(base + "/register")
        for key, text in dict(first_name=first, last_name=last, username=user, email=f"{user}@example.com",
                              password="Orbit-pass-2046", confirm_password="Orbit-pass-2046").items():
            page.fill(f"#{key}", text)
        page.click("button.btn-wide")
        expect(page.locator("#recoveryCode")).to_be_visible()

    def logout(page):
        if page.locator(".menu-toggle").is_visible():
            page.click(".menu-toggle")
        page.click(".nav-button")
        page.wait_for_url("**/login")

    def login(page, user):
        page.goto(base + "/login")
        page.fill("#identity", user)
        page.fill("#password", "Orbit-pass-2046")
        page.click("button.btn-wide")
        page.wait_for_url("**/dashboard.html")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1366, "height": 860}, accept_downloads=True)
        page = context.new_page()
        watch(page)
        for name in ("index", "museum", "about", "briefing", "leaderboard"):
            page.goto(f"{base}/{name}.html")
            page.wait_for_timeout(500)
            layout(page, name)
            page.screenshot(path=shots / f"d-{name}.png", full_page=True)
        page.goto(base + "/mission.html")
        assert "/login" in page.url
        print("0 protected route redirects")

        register(page, "ines", "Inès", "Ben Salah")
        print("1 registered")
        logout(page)
        login(page, "ines")
        print("2 logged in")
        page.goto(base + "/mission.html")
        page.click("#startBtn")
        score(page, 100)
        print("3 new game")
        solve(page, "ines")
        score(page, 100)
        print("4 correct answer keeps 100")
        wrong(page, 90)
        expect(page.locator("#gameFeedback")).to_contain_text("10 points deducted")
        print("5 wrong answer -10")
        page.click("#requestHint")
        score(page, 90)
        page.click("#requestHint")
        score(page, 75)
        expect(page.locator("#hintOutput")).to_be_visible()
        wrong(page, 65)
        print("6 hint -15 after confirmation, then 65")
        page.screenshot(path=shots / "d-mission.png", full_page=True)
        brief = page.inner_text("#puzzleContent")
        page.reload()
        score(page, 65)
        assert page.inner_text("#puzzleContent") == brief
        expect(page.locator("#hintOutput")).to_be_visible()
        print("7 refresh preserves progress")
        logout(page)
        login(page, "ines")
        expect(page.locator(".stat.big strong")).to_contain_text("65")
        page.goto(base + "/mission.html")
        score(page, 65)
        assert page.inner_text("#puzzleContent") == brief
        print("8-9 progress saved across logout")
        while sql("SELECT COUNT(*) FROM games WHERE status='active'")[0][0]:
            solve(page, "ines")
        page.wait_for_url("**/success.html*")
        expect(page.locator(".reward-locked")).to_be_visible()
        assert sql("SELECT COUNT(*) FROM certificates")[0][0] == 0
        page.screenshot(path=shots / "d-success-65.png", full_page=True)
        print("12 a 65-point finish gets no certificate")

        page.goto(base + "/mission.html")
        page.click("#againBtn")
        score(page, 100)
        while sql("SELECT COUNT(*) FROM games WHERE status='active'")[0][0]:
            solve(page, "ines", shot=True)
        page.wait_for_url("**/success.html*")
        expect(page.locator(".reward")).to_be_visible()
        page.screenshot(path=shots / "d-success-100.png", full_page=True)
        print("10 perfect game")
        page.click(".reward .btn-gold")
        page.wait_for_url("**/certificate/*")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(600)
        layout(page, "certificate")
        page.screenshot(path=shots / "d-certificate.png", full_page=True)
        with page.expect_download() as info:
            page.click("a[download]")
        info.value.save_as(shots / "certificate.pdf")
        assert (shots / "certificate.pdf").read_bytes().startswith(b"%PDF")
        page.emulate_media(media="print")
        page.pdf(path=shots / "printed.pdf", prefer_css_page_size=True, print_background=True)
        page.emulate_media(media="screen")
        page.evaluate("window.printed = 0; window.print = () => window.printed++")
        page.click("[data-print]")
        page.wait_for_function("window.printed === 1")
        context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.evaluate("Object.defineProperty(navigator, 'share', {value: undefined, configurable: true})")
        page.click("[data-share]")
        expect(page.locator(".copy-status")).to_contain_text("Copied")
        shared = page.evaluate("navigator.clipboard.readText()")
        assert "/verify/" in shared
        link = shared.split()[-1]
        print("11 certificate view, PDF download, print, share")
        visitor = browser.new_context().new_page()
        watch(visitor)
        visitor.goto(link)
        expect(visitor.locator(".verdict.ok")).to_contain_text("Inès Ben Salah")
        visitor.goto(base + "/leaderboard.html")
        expect(visitor.locator("tbody tr").first).to_contain_text("Archive Breaker")
        page.goto(base + "/dashboard.html")
        page.screenshot(path=shots / "d-dashboard.png", full_page=True)
        page.goto(base + "/museum.html")
        assert page.locator(".status-pill.recovered").count() == 3
        for summary in page.locator("summary").all():
            summary.click()
        page.screenshot(path=shots / "d-museum-open.png", full_page=True)

        for tag, width, height in (("m", 390, 844), ("s", 320, 700), ("t", 820, 1000), ("w", 1100, 800)):
            c = browser.new_context(viewport={"width": width, "height": height})
            q = c.new_page()
            watch(q)
            for name in ("register", "login", "recover"):
                q.goto(f"{base}/{name}")
                layout(q, f"{tag} {name}")
                if tag == "m":
                    q.screenshot(path=shots / f"m-{name}.png", full_page=True)
            user = f"agent_{tag}_longusername"[:20]
            register(q, user, "Maximiliana-Alexandrine", "Featherstonehaugh Worthington")
            q.goto(base + "/mission.html")
            q.click("#startBtn")
            score(q, 100)
            for _ in range(10 if tag == "s" else 2):
                solve(q, user)
            for name in ("index", "museum", "about", "briefing", "leaderboard", "dashboard", "mission", "success"):
                q.goto(f"{base}/{name}.html")
                q.wait_for_timeout(350)
                layout(q, f"{tag} {name}")
                if tag in "mw":
                    q.screenshot(path=shots / f"{tag}-{name}.png", full_page=True)
            if tag == "s":
                q.goto(base + "/dashboard.html")
                q.click(".panel a[href^='/certificate/']")
                q.wait_for_url("**/certificate/*")
                q.wait_for_timeout(500)
                layout(q, "s certificate")
                q.screenshot(path=shots / "s-certificate.png", full_page=True)
            q.goto(base + "/dashboard.html")
            logout(q)
            c.close()
        browser.close()
    server.shutdown()
    folder.cleanup()
    print("problems:", problems or "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())))
