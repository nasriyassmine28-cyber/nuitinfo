import io
import json
import re
import sqlite3
import tempfile
import time
import unittest
from unittest import mock
from concurrent.futures import ThreadPoolExecutor

from pypdf import PdfReader

from archive import create_app

PASSWORD = "Orbit-pass-2046"


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.app = create_app({"INSTANCE": self.folder.name, "TESTING": True})
        self.client = self.app.test_client()

    def tearDown(self):
        self.folder.cleanup()

    def sql(self, query, *args):
        db = sqlite3.connect(self.app.config["DATABASE"])
        with db:
            rows = db.execute(query, args).fetchall()
        db.close()
        return rows

    def token(self, client=None):
        client = client or self.client
        client.get("/about.html")
        with client.session_transaction() as s:
            return s["csrf"]

    def register(self, client=None, **change):
        client = client or self.client
        data = dict(first_name="Inès", last_name="Ben Salah", username="ines", email="ines@example.com",
                    password=PASSWORD, confirm_password=PASSWORD, csrf_token=self.token(client))
        data.update(change)
        return client.post("/register", data=data)

    def login(self, identity="ines", password=PASSWORD, client=None):
        client = client or self.client
        return client.post("/login", data=dict(identity=identity, password=password, csrf_token=self.token(client)))

    def api(self, path, body=None, client=None):
        client = client or self.client
        if body is None:
            return client.get("/api/game" + path)
        return client.post("/api/game" + path, json=body, headers={"X-CSRF-Token": self.token(client)})

    def new_game(self):
        return self.api("/new", {}).get_json()["state"]

    def current(self):
        return self.api("").get_json()["state"]["game"]["current"]

    def right(self, challenge_id):
        return json.loads(self.sql("SELECT answer FROM challenges WHERE id=?", challenge_id)[0][0])[0]

    def solve(self):
        cid = self.current()["id"]
        return self.api("/answer", {"challenge_id": cid, "answer": self.right(cid)}).get_json()

    def wrong(self):
        return self.api("/answer", {"challenge_id": self.current()["id"], "answer": "definitely wrong"}).get_json()

    def hint(self):
        return self.api("/hint", {"challenge_id": self.current()["id"]}).get_json()

    def finish(self):
        while self.api("").get_json()["state"]["game"]["status"] == "active":
            self.solve()
        return self.api("").get_json()["state"]["game"]


class Accounts(Base):
    def test_password_is_hashed_and_duplicates_are_refused(self):
        self.assertEqual(self.register().status_code, 200)
        stored = self.sql("SELECT password_hash, recovery_hash FROM users")[0]
        self.assertNotIn(PASSWORD, "".join(stored))
        self.assertTrue(stored[0].startswith(("scrypt:", "pbkdf2:")))
        other = self.app.test_client()
        r = self.register(other, username="INES", email="INES@example.com")
        self.assertEqual(r.status_code, 400)
        self.assertIn("already taken", r.text)
        self.assertIn("already exists", r.text)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM users")[0][0], 1)

    def test_validation(self):
        r = self.register(first_name="<b>", username="a b", email="nope", password="short", confirm_password="other")
        self.assertEqual(r.status_code, 400)
        for text in ("Latin letters", "3 to 20", "valid email", "8 to 128", "do not match"):
            self.assertIn(text, r.text)

    def test_protected_routes_and_csrf(self):
        for path in ("/mission.html", "/dashboard.html", "/success.html"):
            self.assertIn("/login", self.client.get(path).headers["Location"])
        self.assertEqual(self.client.get("/api/game").status_code, 401)
        self.register()
        self.assertEqual(self.client.post("/api/game/new", json={}).status_code, 400)

    def test_login_logout_and_copied_cookie_stops_working(self):
        self.register()
        stolen = self.client.get_cookie("session").value
        self.client.post("/logout", data={"csrf_token": self.token()})
        self.assertEqual(self.client.get("/api/game").status_code, 401)
        thief = self.app.test_client()
        thief.set_cookie("session", stolen)
        self.assertEqual(thief.get("/api/game").status_code, 401)
        self.assertEqual(self.login(password="wrong-pass-1").status_code, 400)
        self.assertEqual(self.login("ines@example.com").status_code, 302)

    def test_brute_force_is_limited(self):
        self.register()
        other = self.app.test_client()
        for _ in range(8):
            self.login(password="wrong-pass-1", client=other)
        self.assertIn("Too many", self.login(client=other).text)

    def test_open_redirect_blocked(self):
        self.register()
        other = self.app.test_client()
        r = other.post("/login", data=dict(identity="ines", password=PASSWORD, next="//evil.example", csrf_token=self.token(other)))
        self.assertEqual(r.headers["Location"], "/dashboard.html")

    def test_recovery_code_resets_password_once(self):
        code = re.search(r'id="recoveryCode">([A-Z0-9-]+)<', self.register().text)[1]
        other = self.app.test_client()
        data = dict(method="code", email="ines@example.com", recovery_code=code, password="Fresh-pass-77",
                    confirm_password="Fresh-pass-77")
        self.assertIn("recoveryCode", other.post("/recover", data={**data, "csrf_token": self.token(other)}).text)
        self.assertEqual(self.client.get("/api/game").status_code, 401, "old sessions must end")
        third = self.app.test_client()
        self.assertEqual(third.post("/recover", data={**data, "csrf_token": self.token(third)}).status_code, 400)
        self.assertEqual(self.login(password="Fresh-pass-77", client=third).status_code, 302)


class EmailReset(Base):
    def test_link_is_emailed_works_once_and_unknown_addresses_look_the_same(self):
        self.app.config.update(SMTP_HOST="smtp.invalid", MAIL_FROM="a@example.com", PUBLIC_URL="http://localhost")
        self.register()
        other, sent = self.app.test_client(), []
        with mock.patch("archive.auth.send_mail", lambda config, to, link: sent.append(link)):
            replies = []
            for email in ("ines@example.com", "nobody@example.com"):
                replies.append(other.post("/recover", data=dict(method="email", email=email, csrf_token=self.token(other))))
            for _ in range(50):
                if sent:
                    break
                time.sleep(.05)
        self.assertEqual([r.status_code for r in replies], [200, 200])
        self.assertEqual(len(sent), 1)
        path = sent[0].replace("http://localhost", "")
        data = dict(password="Mailed-pass-9", confirm_password="Mailed-pass-9")
        self.assertIn("recoveryCode", other.post(path, data={**data, "csrf_token": self.token(other)}).text)
        self.assertEqual(self.app.test_client().get(path).status_code, 302)


class Scoring(Base):
    def setUp(self):
        super().setUp()
        self.register()

    def test_the_example_table(self):
        self.assertEqual(self.new_game()["score"], 100)
        self.assertEqual(self.solve()["state"]["score"], 100)
        self.assertEqual(self.wrong()["state"]["score"], 90)
        self.assertEqual(self.hint()["state"]["score"], 75)
        self.assertEqual(self.wrong()["state"]["score"], 65)
        again = self.hint()
        self.assertEqual((again["result"]["lost"], again["state"]["score"]), (0, 65), "same hint is not charged twice")

    def test_score_stops_at_zero(self):
        self.new_game()
        for _ in range(12):
            last = self.wrong()
        self.assertEqual(last["state"]["score"], 0)
        self.assertEqual(self.hint()["state"]["score"], 0)

    def test_client_cannot_set_score_skip_levels_or_read_answers(self):
        state = self.new_game()
        raw = self.api("").text
        self.assertNotIn('"answer', raw)
        self.assertIsNone(state["game"]["current"]["hint"])
        cid = state["game"]["current"]["id"]
        r = self.api("/answer", {"challenge_id": cid + 1, "answer": self.right(cid + 1)})
        self.assertEqual(r.status_code, 409)
        r = self.api("/answer", {"challenge_id": cid, "answer": "x", "score": 100})
        self.assertEqual(r.get_json()["state"]["score"], 90)
        self.assertEqual(self.api("/answer", {"challenge_id": cid, "answer": "  "}).status_code, 400)
        self.assertEqual(self.api("/answer", {"challenge_id": str(cid), "answer": "x"}).status_code, 400)
        self.assertEqual(self.api("").get_json()["state"]["score"], 90)

    def test_parallel_requests_each_count(self):
        cid = self.new_game()["game"]["current"]["id"]
        cookie, token = self.client.get_cookie("session").value, self.token()

        def fire(_):
            c = self.app.test_client()
            c.set_cookie("session", cookie)
            return c.post("/api/game/answer", json={"challenge_id": cid, "answer": "nope"}, headers={"X-CSRF-Token": token})

        with ThreadPoolExecutor(6) as pool:
            list(pool.map(fire, range(6)))
        self.assertEqual(self.sql("SELECT score, wrong_count FROM games")[0], (40, 6))

    def test_progress_survives_logout(self):
        self.new_game()
        self.solve()
        self.wrong()
        before = self.api("").get_json()["state"]
        self.client.post("/logout", data={"csrf_token": self.token()})
        self.login()
        self.assertEqual(self.api("").get_json()["state"], before)

    def test_new_game_needs_confirmation_and_changes_content(self):
        first = self.new_game()
        self.assertEqual(self.api("/new", {}).status_code, 409)
        second = self.api("/new", {"abandon": True}).get_json()["state"]
        self.assertNotEqual(first["game"]["id"], second["game"]["id"])
        prints = self.sql("SELECT fingerprint FROM challenges")
        self.assertEqual(len(prints), len(set(prints)))


class Certificates(Base):
    def setUp(self):
        super().setUp()
        self.register()
        self.new_game()

    def test_perfect_game_earns_a_verifiable_pdf(self):
        game = self.finish()
        self.assertEqual(game["score"], 100)
        number = game["certificate"]
        page = self.client.get(f"/certificate/{number}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Inès Ben Salah", page.text)
        pdf = self.client.get(f"/certificate/{number}/download.pdf")
        self.assertEqual(pdf.mimetype, "application/pdf")
        text = PdfReader(io.BytesIO(pdf.data)).pages[0].extract_text()
        for expected in ("CERTIFIED ARCHIVE BREAKER", "Inès Ben Salah", "100/100", number):
            self.assertIn(expected, text)
        code = self.sql("SELECT verify_code FROM certificates")[0][0]
        public = self.app.test_client()
        self.assertIn("Authentic certificate", public.get(f"/verify/{code}").text)
        self.assertIn("/login", public.get(f"/certificate/{number}").headers["Location"])
        self.register(public, username="other", email="other@example.com")
        self.assertEqual(public.get(f"/certificate/{number}/download.pdf").status_code, 404)

    def test_one_wrong_answer_means_no_certificate(self):
        self.wrong()
        game = self.finish()
        self.assertEqual((game["score"], game["certificate"]), (90, None))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM certificates")[0][0], 0)
        self.assertIn("requires 100/100", self.client.get("/success.html").text)

    def test_one_hint_means_no_certificate(self):
        self.hint()
        game = self.finish()
        self.assertEqual((game["score"], game["certificate"]), (85, None))

    def test_tampered_or_forged_records_are_rejected(self):
        number = self.finish()["certificate"]
        code = self.sql("SELECT verify_code FROM certificates")[0][0]
        self.sql("UPDATE certificates SET full_name='Somebody Else'")
        self.assertEqual(self.client.get(f"/certificate/{number}").status_code, 404)
        self.assertEqual(self.client.get(f"/verify/{code}").status_code, 404)
        self.assertEqual(self.client.get("/verify/made-up").status_code, 404)


if __name__ == "__main__":
    unittest.main()
