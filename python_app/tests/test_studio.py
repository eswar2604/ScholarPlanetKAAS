"""Storage, grounding, uploads and the web app, with stand-ins for the language model and voices."""
import io
import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

TEMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["KAAS_DB_PATH"] = str(Path(TEMP.name) / "test.db")
os.environ["KAAS_DEMO_LOGIN"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import db  # noqa: E402
import llm_client  # noqa: E402
import web  # noqa: E402
from grounding import SourceIndex, condense, split_pages  # noqa: E402
from pdf_parser import SourceError, extract_text_from_upload  # noqa: E402

TEXT = (
    "[Page 1] Evaporation\nEvaporation is the change of liquid water into water vapour. About 86 percent of global "
    "evaporation takes place over the oceans. The Sun supplies the energy that drives this step.\n\n"
    "[Page 2] Condensation\nCondensation happens when water vapour cools and turns back into liquid droplets. The droplets "
    "form around dust, salt or smoke particles known as condensation nuclei. Millions of droplets together make a cloud."
)
NOTES = {
    "summary": "Water evaporates from the oceans, then condenses into droplets that make clouds.",
    "keyTakeaways": [
        "Evaporation is the change of liquid water into water vapour.",
        "About 86 percent of evaporation takes place over the oceans.",
        "Condensation happens when water vapour cools into liquid droplets.",
        "Droplets form around dust, salt or smoke particles.",
    ],
    "glossary": [{"term": "Condensation nuclei", "definition": "Dust, salt or smoke particles that droplets form around."}],
}


def use_database(name: str) -> None:
    db.DB_PATH = Path(TEMP.name) / f"{name}.db"
    db.MEDIA_DIR = Path(TEMP.name) / f"{name}-media"


class Storage(unittest.TestCase):
    def test_old_database_is_upgraded_in_place(self):
        use_database("old")
        conn = sqlite3.connect(db.DB_PATH)
        conn.executescript("""
            CREATE TABLE wallet (id INTEGER PRIMARY KEY, balance INTEGER NOT NULL);
            INSERT INTO wallet VALUES (1, 77);
            CREATE TABLE sources (id TEXT PRIMARY KEY, title TEXT NOT NULL, source_type TEXT NOT NULL, content TEXT NOT NULL,
                word_count INTEGER NOT NULL, added_at TEXT NOT NULL);
            INSERT INTO sources VALUES ('src-1', 'Old chapter', 'pdf', 'Some text', 2, '2026-07-01T00:00:00+00:00');
            CREATE TABLE transactions (id TEXT PRIMARY KEY, txn_type TEXT NOT NULL, amount INTEGER NOT NULL,
                balance_after INTEGER NOT NULL, description TEXT NOT NULL, service_type TEXT, timestamp TEXT NOT NULL);
        """)
        conn.close()
        db.init_db()
        db.init_db()  # starting twice changes nothing
        self.assertEqual(db.get_balance(db.DEFAULT_USER), 77)
        self.assertEqual([s["title"] for s in db.list_sources(db.DEFAULT_USER)], ["Old chapter"])
        self.assertEqual(db.list_sources("someone-else"), [])

    def test_credits_cannot_be_overspent(self):
        use_database("credits")
        db.init_db()
        self.assertEqual(db.get_balance("a"), db.STARTER_CREDITS)
        db.create_job("a", "video", ["x"])
        db.create_job("a", "video", ["x"])
        with self.assertRaises(db.InsufficientCredits):  # 130 covers two videos, queued ones included
            db.create_job("a", "video", ["x"])
        with self.assertRaises(db.InsufficientCredits):
            db.deduct_credits("b", db.STARTER_CREDITS + 1, "Too much", "video")
        self.assertEqual(db.get_balance("b"), db.STARTER_CREDITS)

    def test_a_request_is_reviewed_once(self):
        use_database("requests")
        db.init_db()
        app_id = db.submit_application("a", "Ann", "School", "", "a@example.com", "Academic", {"video": 2}, "For class", 60)
        db.sanction_application(app_id, "partial", 60, "One for now", 60)
        self.assertEqual(db.get_balance("a"), db.STARTER_CREDITS + 60)
        with self.assertRaises(db.ReviewError):
            db.sanction_application(app_id, "approved", 0, "", 60)

    def test_setting_a_password_ends_demo_access_to_the_account(self):
        use_database("passwords")
        db.init_db()
        self.assertTrue(db.authenticate_user(db.DEFAULT_ADMIN, db.DEMO_PASSWORDS[db.DEFAULT_ADMIN])["is_demo"])
        with patch.dict(os.environ, {"KAAS_ADMIN_PASSWORD": "a-long-private-one"}):
            db.init_db()
        self.assertIsNone(db.authenticate_user(db.DEFAULT_ADMIN, db.DEMO_PASSWORDS[db.DEFAULT_ADMIN]))
        self.assertFalse(db.authenticate_user(db.DEFAULT_ADMIN, "a-long-private-one")["is_demo"])


class Grounding(unittest.TestCase):
    def setUp(self):
        self.index = SourceIndex([{"id": "s", "title": "Water", "content": TEXT}])

    def test_facts_get_their_page_and_inventions_get_none(self):
        self.assertEqual(self.index.find("Water vapor cools and becomes liquid droplets")["page"], 2)
        self.assertIsNone(self.index.find("Napoleon lost the battle of Waterloo in 1815"))

    def test_long_sources_keep_every_page(self):
        long = "\n\n".join(f"[Page {i}] Part {i}. " + "Words fill this page. " * 60 for i in range(1, 7))
        short = condense(long, 3000)
        self.assertLessEqual(len(short), 3200)
        self.assertEqual([p["page"] for p in split_pages(short)], [1, 2, 3, 4, 5, 6])


class Uploads(unittest.TestCase):
    def refused(self, name, raw, message):
        with self.assertRaisesRegex(SourceError, message):
            extract_text_from_upload(name, raw)

    def test_unusable_files_are_explained(self):
        self.refused("a.txt", b"", "empty")
        self.refused("a.txt", b"  \n ", "")
        self.refused("a.pdf", b"not a pdf at all", "damaged")
        locked = pymupdf.open()
        locked.new_page().insert_text((72, 72), "secret")
        self.refused("a.pdf", locked.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"), "password")

    def test_text_and_pdf_are_read(self):
        self.assertIn("नमस्ते", extract_text_from_upload("a.txt", ("नमस्ते दुनिया. " + "Plants make food from light. " * 4).encode("utf-16")).text)
        doc = pymupdf.open()
        for words in ("Evaporation turns water into vapour over the warm oceans.", "Condensation turns vapour back into droplets."):
            doc.new_page().insert_text((72, 72), words)
        result = extract_text_from_upload("a.pdf", doc.tobytes())
        self.assertEqual(result.pages, 2)
        self.assertEqual([p["page"] for p in split_pages(result.text)], [1, 2])


class Writing(unittest.TestCase):
    AI = {"provider": "ollama", "endpoint": "http://unused", "model": "stand-in", "api_key": ""}
    SOURCES = [{"id": "s", "title": "Water", "content": TEXT}]

    @classmethod
    def setUpClass(cls):
        use_database("writing")
        db.init_db()

    def generate(self, kind, *answers):
        with patch("llm_client._call", side_effect=[json.dumps(a) for a in answers]):
            return llm_client.generate(kind, self.SOURCES, self.AI)

    def test_quiz_keeps_only_supported_questions_with_the_right_key(self):
        def question(text, answer, wrong, why):
            return {"question": text, "answer": answer, "wrongOptions": wrong, "explanation": why, "difficulty": "Easy"}

        good = [
            question("What share of evaporation happens over the oceans?", "86 percent", ["10 percent", "50 percent", "75 percent"], "About 86 percent does."),
            question("What supplies the energy for evaporation?", "The Sun", ["The Moon", "Wind", "Soil"], "The Sun supplies the energy."),
            question("What do droplets form around?", "Dust, salt or smoke particles", ["Ice", "Leaves", "Stones"], "They form around dust, salt or smoke particles."),
        ]
        invented = question("At what temperature does water freeze?", "0 degrees", ["5 degrees", "10 degrees", "20 degrees"], "Water freezes at 0 degrees.")
        quiz = self.generate("mcqs", {"questions": [*good, invented]})["questions"]
        self.assertEqual(len(quiz), 3)
        self.assertEqual([q["options"][q["correctIndex"]] for q in quiz], [q["answer"] for q in good])

    def test_notes_ask_again_about_a_page_that_was_missed(self):
        first = {**NOTES, "keyTakeaways": [*NOTES["keyTakeaways"][:2], "The Sun supplies the energy that drives evaporation."]}
        notes = self.generate("notes", first, {"keyTakeaways": NOTES["keyTakeaways"][2:]})
        self.assertEqual([p["ref"]["page"] for p in notes["keyTakeaways"]], [1, 1, 1, 2, 2])

    def test_unusable_answers_fail_instead_of_becoming_filler(self):
        with self.assertRaises(llm_client.EngineError):
            self.generate("notes", {"nope": 1}, {"nope": 1}, {"nope": 1})

    def test_questions_outside_the_source_get_no_answer(self):
        with patch("llm_client._call", side_effect=AssertionError("should not be asked")):
            self.assertEqual(llm_client.answer_question("Who won the cricket world cup?", [], self.SOURCES, self.AI)["answer"], "")
        with patch("llm_client._call", return_value="According to the text, the Sun supplies the energy. The text does not say more."):
            result = llm_client.answer_question("What supplies the energy for evaporation?", [], self.SOURCES, self.AI)
        self.assertEqual((result["answer"], result["refs"][0]["page"]), ("The Sun supplies the energy.", 1))


class WebApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        use_database("web")
        cls.user, cls.admin = TestClient(web.app), TestClient(web.app)
        cls.user.__enter__()
        cls.user.post("/api/session/demo", json={"role": "user"})
        cls.admin.post("/api/session/demo", json={"role": "admin"})

    @classmethod
    def tearDownClass(cls):
        cls.user.__exit__(None, None, None)

    def source(self):
        return self.user.post("/api/sources/text", json={"title": "Water", "content": TEXT}).json()["id"]

    def finish(self, job):
        for _ in range(200):
            job = self.user.get(f"/api/jobs/{job['id']}").json()
            if job["status"] in {"done", "failed"}:
                return job
            time.sleep(0.02)
        self.fail("The job never finished")

    def make(self, kind="notes", **stand_in):
        with patch("llm_client._call", **stand_in):
            return self.finish(self.user.post("/api/jobs", json={"kind": kind, "source_ids": [self.source()]}).json())

    def balance(self):
        return self.user.get("/api/credits").json()["balance"]

    def test_everything_private_needs_the_right_account(self):
        stranger = TestClient(web.app)
        for path in ("/api/studio", "/api/credits", "/api/admin/requests", "/api/sources/x", "/api/items/x/file"):
            self.assertEqual(stranger.get(path).status_code, 401, path)
        self.assertEqual(self.user.get("/api/admin/requests").status_code, 403)
        self.assertEqual(self.admin.get("/api/studio").status_code, 403)
        self.assertEqual(self.admin.delete("/api/admin/prompts/notes").status_code, 403)
        self.assertEqual(self.user.post("/api/sources/sample", headers={"Origin": "https://elsewhere.example"}).status_code, 403)

    def test_finished_work_is_charged_saved_and_downloadable(self):
        before = self.balance()
        job = self.make(return_value=json.dumps(NOTES))
        self.assertEqual(job["status"], "done", job)
        self.assertEqual(self.balance(), before - 10)
        item = self.user.get(f"/api/items/{job['artifact_id']}").json()
        self.assertEqual(item["data"]["keyTakeaways"][0]["ref"]["page"], 1)
        self.assertIn("page 2", self.user.get(f"/api/items/{item['id']}/file").text)
        self.assertEqual(TestClient(web.app).get(f"/api/items/{item['id']}").status_code, 401)

    def test_failed_work_is_free(self):
        before = self.balance()
        job = self.make(side_effect=RuntimeError("secret detail"))
        self.assertEqual((job["status"], self.balance()), ("failed", before))
        self.assertNotIn("secret", job["error"])

    def test_saved_key_is_never_sent_or_reused_for_another_server(self):
        db.save_ai_settings("openai-compatible", "https://one.example/v1", "m", "top-secret")
        self.assertNotIn("top-secret", self.admin.get("/api/admin/engine").text)
        same = web._merged_engine(web.Engine(provider="openai-compatible", endpoint="https://one.example/v1", model="n"))
        moved = web._merged_engine(web.Engine(provider="openai-compatible", endpoint="https://two.example/v1", model="n"))
        self.assertEqual((same["api_key"], moved["api_key"]), ("top-secret", ""))

    def test_pages_and_missing_addresses(self):
        self.assertIn("Scholar Planet", self.user.get("/credits").text)
        self.assertEqual(self.user.get("/api/nothing").status_code, 404)
        self.assertEqual(self.user.get("/js/../web.py").headers["content-type"].split(";")[0], "text/html")

    def test_wrong_passwords_are_slowed_down(self):
        stranger = TestClient(web.app)
        codes = [stranger.post("/api/session", json={"identifier": "nobody", "password": "x"}).status_code for _ in range(11)]
        self.assertEqual((codes[0], codes[-1]), (401, 429))


class PartnerApi(unittest.TestCase):
    def test_organisations_are_separate(self):
        use_database("partners")
        keys = {"key-a": {"org_id": "A", "org_name": "A", "role": "org_user"}, "key-b": {"org_id": "B", "org_name": "B", "role": "org_user"}}
        with patch.dict(os.environ, {"KAAS_ORG_KEYS": json.dumps(keys), "KAAS_DEMO_LOGIN": "0"}), TestClient(api.app) as client:
            a, b = {"X-API-Key": "key-a"}, {"X-API-Key": "key-b"}
            made = client.post("/v1/sources/text", headers=a, json={"title": "Water", "content": TEXT}).json()
            self.assertEqual(len(client.get("/v1/sources", headers=a).json()["sources"]), 1)
            self.assertEqual(client.get("/v1/sources", headers=b).json()["sources"], [])
            self.assertEqual(client.post("/v1/kaas/notes", headers=b, json={"source_ids": [made["source_id"]]}).status_code, 404)
            for key in ("", "sp_org_demo_key_123", "sp_sanctioner_admin_999"):
                self.assertEqual(client.get("/v1/sources", headers={"X-API-Key": key}).status_code, 401)
            self.assertEqual(client.post("/v1/credits/sanction/x", headers=a, json={"decision": "approved"}).status_code, 403)
            with patch("llm_client._call", return_value=json.dumps(NOTES)):
                notes = client.post("/v1/kaas/notes", headers=a, json={"source_ids": [made["source_id"]]}).json()
            self.assertEqual((notes["credits_charged"], notes["balance_remaining"]), (10, db.STARTER_CREDITS - 10))


if __name__ == "__main__":
    unittest.main()
