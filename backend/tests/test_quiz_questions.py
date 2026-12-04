import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import app


class QuizQuestionsAdminTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.temp_file = Path(self.tmpdir.name) / "quiz_questions.json"
        seed = json.loads((BACKEND_DIR / "quiz_questions.json").read_text(encoding="utf-8"))
        self.temp_file.write_text(json.dumps(seed), encoding="utf-8")

    def tearDown(self):
        self.tmpdir.cleanup()

    def _patched_env(self):
        return (
            patch.dict(app.admin_json_resources, {"quiz-questions": self.temp_file}),
            patch.object(app, "read_supabase_storage_object", return_value=None),
            patch.object(app, "write_supabase_storage_object", return_value=True),
            patch.object(app, "log_activity", return_value={"id": "act_test"}),
        )

    def test_public_endpoint_returns_seeded_questions(self):
        p1, p2, p3, p4 = self._patched_env()
        with p1, p2, p3, p4:
            resp = self.client.get("/api/quiz/questions")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("questions", data)
        self.assertGreaterEqual(len(data["questions"]), 30)
        eng_general = [q for q in data["questions"] if q.get("category") == "Engineering" and q.get("quizType") == "general"]
        eng_specific = [q for q in data["questions"] if q.get("category") == "Engineering" and q.get("quizType") == "specific"]
        self.assertGreaterEqual(len(eng_general), 2)
        self.assertGreaterEqual(len(eng_specific), 4)

    def test_admin_can_add_engineering_mcq_with_alias_normalization(self):
        p1, p2, p3, p4 = self._patched_env()
        with p1, p2, p3, p4, patch.object(app, "get_authenticated_admin", return_value={"id": "admin-1", "email": "admin@example.com"}):
            resp = self.client.post(
                "/api/admin/quiz-questions",
                json={
                    "quizType": "general",
                    "category": "eng",
                    "text": "Do you enjoy structural and mechanical design?",
                },
            )
            self.assertEqual(resp.status_code, 201)
            self.assertEqual(resp.get_json()["record"]["category"], "Engineering")

    def test_admin_can_add_edit_and_delete_mcq_with_category_normalization(self):
        p1, p2, p3, p4 = self._patched_env()
        with p1, p2, p3, p4, patch.object(app, "get_authenticated_admin", return_value={"id": "admin-1", "email": "admin@example.com"}):
            create_resp = self.client.post(
                "/api/admin/quiz-questions",
                json={
                    "quizType": "general",
                    "category": "Technical",
                    "text": "Do you enjoy writing Python scripts?",
                    "options": [
                        {"label": "Yes, a lot", "points": 10},
                        {"label": "No", "points": 0},
                    ],
                },
            )
            self.assertEqual(create_resp.status_code, 201)
            created = create_resp.get_json()["record"]
            self.assertEqual(created["category"], "Technology")
            self.assertEqual(created["text"], "Do you enjoy writing Python scripts?")

            # Verify public endpoint now exposes the newly added question
            public_resp = self.client.get("/api/quiz/questions?quizType=general")
            self.assertEqual(public_resp.status_code, 200)
            public_ids = [q["id"] for q in public_resp.get_json()["questions"]]
            self.assertIn(created["id"], public_ids)

            # Edit the question
            edit_resp = self.client.put(
                f"/api/admin/quiz-questions/{created['id']}",
                json={
                    "quizType": "specific",
                    "category": "Technology",
                    "text": "Do you enjoy building backend APIs?",
                    "options": [
                        {"label": "Love it", "points": 8},
                        {"label": "Not really", "points": 1},
                    ],
                },
            )
            self.assertEqual(edit_resp.status_code, 200)
            updated = edit_resp.get_json()["record"]
            self.assertEqual(updated["quizType"], "specific")
            self.assertEqual(updated["text"], "Do you enjoy building backend APIs?")

            # Delete the question
            del_resp = self.client.delete(f"/api/admin/quiz-questions/{created['id']}")
            self.assertEqual(del_resp.status_code, 200)

            after_resp = self.client.get("/api/quiz/questions")
            after_ids = [q["id"] for q in after_resp.get_json()["questions"]]
            self.assertNotIn(created["id"], after_ids)

    def test_invalid_category_and_options_are_rejected(self):
        p1, p2, p3, p4 = self._patched_env()
        with p1, p2, p3, p4, patch.object(app, "get_authenticated_admin", return_value={"id": "admin-1", "email": "admin@example.com"}):
            bad_cat = self.client.post(
                "/api/admin/quiz-questions",
                json={
                    "quizType": "general",
                    "category": "InvalidCategory",
                    "text": "Sample question",
                },
            )
            self.assertEqual(bad_cat.status_code, 400)

            bad_opts = self.client.post(
                "/api/admin/quiz-questions",
                json={
                    "quizType": "general",
                    "category": "Technology",
                    "text": "Sample question",
                    "options": [{"label": "Only one", "points": 5}],
                },
            )
            self.assertEqual(bad_opts.status_code, 400)

    def test_cannot_delete_last_general_question(self):
        only_one = [{
            "id": "gen_only",
            "quizType": "general",
            "category": "Technology",
            "text": "Only general question",
            "options": [{"label": "Yes", "points": 5}, {"label": "No", "points": 1}],
        }]
        self.temp_file.write_text(json.dumps(only_one), encoding="utf-8")
        p1, p2, p3, p4 = self._patched_env()
        with p1, p2, p3, p4, patch.object(app, "get_authenticated_admin", return_value={"id": "admin-1", "email": "admin@example.com"}):
            del_resp = self.client.delete("/api/admin/quiz-questions/gen_only")
            self.assertEqual(del_resp.status_code, 400)


class QuizTopCategoryTests(unittest.TestCase):
    def test_admin_uses_the_tie_breaker_winner(self):
        scores = {"Technology": 26, "Engineering": 6, "Medical": 26, "Business": 6, "Arts": 6}
        self.assertEqual(app.quiz_top_category(scores, ["Medical"]), "Medical")
        self.assertEqual(app.quiz_top_category(scores, ["Technology", "Medical"]), "Technology")
        self.assertEqual(app.quiz_top_category({"Technology": 9, "Medical": 12}, ["Technology"]), "Medical")
        self.assertIsNone(app.quiz_top_category({}))


class ArtsQuestionUpdateTests(unittest.TestCase):
    def test_old_arts_wording_is_replaced_but_admin_edits_are_kept(self):
        stored = [
            {"id": "gen_4", "category": "Arts", "text": "I enjoy drawing, music, writing, or other creative activities."},
            {"id": "spec_arts_4", "category": "Arts", "text": "An admin-written question."},
            {"id": "gen_1", "category": "Technology", "text": "I enjoy solving problems with computers, apps, or digital tools."},
        ]
        with patch.object(app, "_load_json_records", return_value=stored):
            response = app.app.test_client().get("/api/quiz/questions")
        texts = [q["text"] for q in response.get_json()["questions"]]
        self.assertEqual(texts[0], "I enjoy writing, public speaking, or creating content for media and social platforms.")
        self.assertEqual(texts[1], "An admin-written question.")
        self.assertEqual(texts[2], stored[2]["text"])

    def test_local_questions_file_has_no_old_arts_wording(self):
        records = json.loads((BACKEND_DIR / "quiz_questions.json").read_text(encoding="utf-8"))
        old = set(app.ARTS_QUESTION_UPDATES)
        self.assertFalse([r for r in records if r.get("text") in old])


if __name__ == "__main__":
    unittest.main()
