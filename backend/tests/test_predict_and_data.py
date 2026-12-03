import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import app
from test_predict_cases import SKILL_ORDER, TEST_CASES


class PredictAndDataRegressionTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.p1 = patch.object(app, "load_json_records", return_value=[])
        self.p2 = patch.object(app, "save_json_records")
        self.p3 = patch.object(app, "log_activity")
        self.p4 = patch.object(app, "supabase_admin_request")
        self.p1.start()
        self.p2.start()
        self.p3.start()
        self.p4.start()

    def tearDown(self):
        self.p4.stop()
        self.p3.stop()
        self.p2.stop()
        self.p1.stop()

    def _payload(self, background, scores, marks=85, city="All"):
        data = dict(zip(SKILL_ORDER, scores))
        data["Background"] = background
        data["Marks"] = marks
        data["City"] = city
        return data

    def test_all_rule_pairs_present_in_training_dataset(self):
        with (BACKEND_DIR / "background_eligibility.json").open("r", encoding="utf-8") as f:
            elig = json.load(f)
        df = pd.read_csv(BACKEND_DIR / "student_dataset_v2.csv")
        present_pairs = set(zip(df["Background"], df["Career"]))
        for bg, allowed_fields in elig["rules"].items():
            for career, field in elig["career_to_field"].items():
                if field in allowed_fields:
                    self.assertIn((bg, career), present_pairs)

    def test_predict_endpoint_passes_all_regression_cases(self):
        for bg, scores, expected in TEST_CASES:
            resp = self.client.post("/predict", json=self._payload(bg, scores, marks=88))
            self.assertEqual(resp.status_code, 200)
            body = resp.get_json()
            self.assertEqual(body["predicted_career"], expected)

    def test_background_warning_for_high_tech_does_not_claim_engineering_for_pre_medical(self):
        # Commerce student with strong BSCS profile triggers Technical & Digital Skills notice
        resp = self.client.post(
            "/predict",
            json=self._payload("Commerce", [4, 5, 5, 3, 2, 3, 2, 2, 1], marks=80),
        )
        self.assertEqual(resp.status_code, 200)
        notice = resp.get_json().get("background_notice") or ""
        self.assertIn("Computer Science", notice)
        self.assertNotIn("Computer Science and Engineering", notice)

    def test_programs_csv_clean_names_and_aligned_universities(self):
        progs = pd.read_csv(BACKEND_DIR / "programs.csv")
        unis = pd.read_csv(BACKEND_DIR / "universities_deduped.csv")
        self.assertFalse(progs["degree_name"].astype(str).str.contains("/").any())

        uni_df = app.load_university_programs_df()
        nust_progs = uni_df[uni_df["university"] == "National University of Sciences and Technology"]
        self.assertTrue(any("BS Computer Science" in p for p in nust_progs["program"]))
        self.assertTrue(any(pd.notna(m) and m >= 70 for m in nust_progs["eligibility_pct"]))

        lums_progs = uni_df[uni_df["university"] == "Lahore University of Management Sciences"]
        self.assertTrue(any("Management Science" in p for p in lums_progs["program"]))
        self.assertEqual(len(unis["id"].unique()), len(unis))

    def test_missing_merit_message_and_exact_before_broader_order(self):
        # Request a career with few exact matches in a specific city or nationwide
        resp = self.client.post(
            "/predict",
            json=self._payload("Pre-Medical", [2, 3, 4, 3, 5, 3, 5, 3, 2], marks=85, city="Lahore"),
        )
        self.assertEqual(resp.status_code, 200)
        unis = resp.get_json()["universities"]
        self.assertTrue(len(unis) > 0)

        # Exact matches (is_broader_match=False) must precede broader ones (is_broader_match=True)
        seen_broader = False
        for u in unis:
            self.assertIn("match_label", u)
            if u["is_broader_match"]:
                seen_broader = True
                self.assertIn("Broader", u["match_label"])
            else:
                self.assertFalse(seen_broader)
            if u["Merit"] is None:
                self.assertEqual(u["requirements"], "Merit not confirmed, check the university website")

    def test_marks_do_not_change_predicted_career_and_report_notes_present(self):
        scores = [4, 5, 5, 3, 2, 3, 2, 2, 1]
        r_low = self.client.post("/predict", json=self._payload("ICS", scores, marks=55)).get_json()
        r_high = self.client.post("/predict", json=self._payload("ICS", scores, marks=95)).get_json()
        self.assertEqual(r_low["predicted_career"], r_high["predicted_career"])
        self.assertEqual(r_low["matched_field"], r_high["matched_field"])

        notes_text = " ".join(r_high.get("report_notes", [])).lower()
        self.assertIn("synthetic", notes_text)
        self.assertIn("every year", notes_text)
        self.assertIn("eligible", notes_text)


if __name__ == "__main__":
    unittest.main()
