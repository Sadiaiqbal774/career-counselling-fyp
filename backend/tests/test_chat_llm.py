import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import app  # noqa: E402
import chat_llm  # noqa: E402


def _text(text):
    return SimpleNamespace(type="text", text=text)


def _tool(name, tool_input, tool_id="tu_1"):
    return SimpleNamespace(type="tool_use", name=name, input=tool_input, id=tool_id)


def _response(stop_reason, *blocks):
    return SimpleNamespace(stop_reason=stop_reason, content=list(blocks))


class ChatSearchToolTests(unittest.TestCase):
    def test_university_search_uses_our_program_data(self):
        result, links = app.chat_search_universities({"program": "computer science"})
        self.assertGreater(result["total_matches"], 0)
        for row in result["shown"]:
            # Every word must appear, so "BS Computer & Information Sciences" also counts.
            self.assertIn("computer", row["program"].lower())
            self.assertIn("science", row["program"].lower())
        self.assertTrue(any(link["link"] == "/university-recommender" for link in links))

    def test_university_search_respects_marks(self):
        result, _links = app.chat_search_universities({"program": "computer science", "marks": 65})
        for row in result["shown"]:
            if row["minimum_marks_pct"] is not None:
                self.assertLessEqual(row["minimum_marks_pct"], 65)

    def test_short_names_find_the_university(self):
        result, _links = app.chat_search_universities({"university": "NUST"})
        self.assertGreater(result["total_matches"], 0)
        self.assertTrue(all("national university of sciences" in r["university"].lower() for r in result["shown"]))

    def test_scholarship_search_filters_by_marks(self):
        result, _links = app.chat_search_scholarships({"keywords": "need based", "marks": 60})
        for row in result["shown"]:
            if row["minimum_marks_pct"] is not None:
                self.assertLessEqual(row["minimum_marks_pct"], 60)


class GeminiAnswerTests(unittest.TestCase):
    def test_gemini_key_is_used_first(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "g", "ANTHROPIC_API_KEY": "a"}):
            self.assertEqual(chat_llm.provider(), "gemini")
        with patch.dict("os.environ", {"GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": "a"}):
            self.assertEqual(chat_llm.provider(), "claude")
        with patch.dict("os.environ", {"GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": ""}):
            self.assertFalse(chat_llm.is_enabled())

    def test_gemini_tools_search_our_data_and_return_links(self):
        def fake_generate(model, contents, config):
            # What the SDK does on its own when Gemini asks for a tool.
            uni_tool = config.tools[0]
            uni_tool(program="mbbs", marks=0)
            self.assertEqual(contents[-1].role, "user")
            return SimpleNamespace(text="• King Edward Medical University, Lahore")

        client = MagicMock()
        client.models.generate_content.side_effect = fake_generate
        uni_search = MagicMock(return_value=({"total_matches": 1, "shown": []},
                                              [{"label": "KEMU website", "link": "https://kemu.edu.pk"}]))
        with patch.dict("os.environ", {"GEMINI_API_KEY": "g"}), \
                patch.object(chat_llm, "_get_gemini_client", return_value=client):
            result = chat_llm.answer("MBBS kahan se karun?", [], "", uni_search, MagicMock())
        self.assertIn("King Edward", result["response"])
        self.assertEqual(result["links"][0]["link"], "https://kemu.edu.pk")
        uni_search.assert_called_once_with({"program": "mbbs", "university": "", "city": "", "marks": None})
        self.assertEqual(client.models.generate_content.call_args.kwargs["model"], chat_llm.GEMINI_MODEL)


class ChatAnswerLoopTests(unittest.TestCase):
    def setUp(self):
        chat_llm._client = None
        patcher = patch.dict("os.environ", {"GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": "a"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_tool_call_then_answer_returns_text_and_links(self):
        client = MagicMock()
        client.beta.messages.create.side_effect = [
            _response("tool_use", _tool("search_universities", {"program": "mbbs"})),
            _response("end_turn", _text("• King Edward Medical University, Lahore")),
        ]
        uni_search = MagicMock(return_value=({"total_matches": 1, "shown": []},
                                              [{"label": "KEMU website", "link": "https://kemu.edu.pk"}]))
        with patch.object(chat_llm, "_get_client", return_value=client):
            result = chat_llm.answer("MBBS kahan se karun?", [], "", uni_search, MagicMock())
        self.assertIn("King Edward", result["response"])
        self.assertEqual(result["links"][0]["link"], "https://kemu.edu.pk")
        uni_search.assert_called_once_with({"program": "mbbs"})
        second_call = client.beta.messages.create.call_args_list[1].kwargs
        self.assertEqual(second_call["messages"][-1]["content"][0]["type"], "tool_result")
        self.assertEqual(second_call["model"], chat_llm.MODEL)

    def test_history_must_start_with_the_student(self):
        history = [
            {"sender": "bot", "text": "Hi! I'm the CareerGuide assistant."},
            {"sender": "user", "text": "CS ka scope?"},
            {"sender": "bot", "text": "Bohat acha hai."},
        ]
        messages = chat_llm.build_history(history)
        self.assertEqual(messages[0], {"role": "user", "content": "CS ka scope?"})
        self.assertEqual(messages[-1]["role"], "assistant")

    def test_refusal_gives_a_polite_reply(self):
        client = MagicMock()
        client.beta.messages.create.return_value = _response("refusal")
        with patch.object(chat_llm, "_get_client", return_value=client):
            result = chat_llm.answer("something", [], "", MagicMock(), MagicMock())
        self.assertIn("careers", result["response"])


class ChatRouteTests(unittest.TestCase):
    def setUp(self):
        app.app.config["TESTING"] = True
        self.client = app.app.test_client()

    def test_claude_answer_is_used_when_enabled(self):
        fake = {"response": "Claude says hi", "links": []}
        with patch.object(app.chat_llm, "is_enabled", return_value=True), \
                patch.object(app.chat_llm, "provider", return_value="gemini"), \
                patch.object(app.chat_llm, "answer", return_value=fake), \
                patch.object(app, "save_json_records"), patch.object(app, "log_activity"):
            res = self.client.post("/api/chat", json={"message": "Which universities offer CS in Lahore?"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["response"], "Claude says hi")
        self.assertEqual(res.get_json()["matchedTopic"], "gemini")

    def test_rule_based_engine_answers_when_claude_fails(self):
        with patch.object(app.chat_llm, "is_enabled", return_value=True), \
                patch.object(app.chat_llm, "answer", side_effect=RuntimeError("down")), \
                patch.object(app, "save_json_records"), patch.object(app, "log_activity"):
            res = self.client.post("/api/chat", json={"message": "What is the scope of computer science?"})
        self.assertEqual(res.status_code, 200)
        self.assertNotEqual(res.get_json()["matchedTopic"], "claude")
        self.assertTrue(res.get_json()["response"])

    def test_chat_history_is_not_open_to_everyone(self):
        with patch.object(app, "get_authenticated_admin", return_value=None), \
                patch.object(app, "get_authenticated_user", return_value=(None, None)):
            res = self.client.get("/api/chatbot/history")
        self.assertEqual(res.status_code, 401)

    def test_student_sees_only_their_own_chats(self):
        chats = [{"userId": "aaa", "message": "mine"}, {"userId": "bbb", "message": "theirs"}]
        with patch.object(app, "get_authenticated_admin", return_value=None), \
                patch.object(app, "get_authenticated_user", return_value=({"sub": "aaa"}, "t")), \
                patch.object(app, "load_json_records", return_value=chats):
            res = self.client.get("/api/chatbot/history?userId=bbb")
        self.assertEqual([c["message"] for c in res.get_json()["history"]], ["mine"])

    def test_chat_log_ignores_identity_in_the_body(self):
        saved = []
        with patch.object(app.chat_llm, "is_enabled", return_value=False), \
                patch.object(app, "get_authenticated_user", return_value=(None, None)), \
                patch.object(app, "save_json_records", side_effect=lambda _r, recs: saved.append(recs[-1])), \
                patch.object(app, "log_activity"):
            self.client.post("/api/chat", json={"message": "hello", "userId": "victim", "userEmail": "v@x.com"})
        self.assertIsNone(saved[-1]["userId"])
        self.assertIsNone(saved[-1]["userEmail"])

    def test_without_a_key_the_rule_based_engine_answers(self):
        with patch.object(app.chat_llm, "is_enabled", return_value=False), \
                patch.object(app.chat_llm, "answer") as answer, \
                patch.object(app, "save_json_records"), patch.object(app, "log_activity"):
            res = self.client.post("/api/chat", json={"message": "hello"})
        self.assertEqual(res.status_code, 200)
        answer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
