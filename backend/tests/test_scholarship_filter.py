import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import app


def predict(background, scores, marks=85, city="All"):
    body = dict(zip(app.SKILL_COLUMNS, scores))
    body.update(Background=background, Marks=marks, City=city)
    with patch.object(app, "log_activity"), patch.object(app, "save_json_records"):
        return app.app.test_client().post("/predict", json=body).get_json()


class ScholarshipDegreeFilterTests(unittest.TestCase):
    def test_university_scholarship_matching(self):
        names = ["comsats university islamabad", "national university of computer and emerging sciences"]
        self.assertEqual(
            app.scholarship_university({"name": "COMSATS Merit Scholarship (CAMS)", "provider": "COMSATS"}, names),
            "comsats university islamabad",
        )
        self.assertEqual(
            app.scholarship_university({"name": "FAST-NUCES Merit Scholarship", "provider": "FAST-NUCES (own funds)"}, names),
            "national university of computer and emerging sciences",
        )
        self.assertEqual(
            app.scholarship_university({"name": "PEEF Undergraduate Scholarship", "provider": "Punjab Educational Endowment Fund"}, names),
            "",
        )

    def test_law_does_not_get_comsats_scholarships(self):
        result = predict("Arts", [3, 3, 1, 5, 5, 5, 2, 5, 1])
        self.assertEqual(result["predicted_career"], "Law")
        names = " ".join(s["name"] for s in result["pakistan_scholarships"]).lower()
        self.assertNotIn("comsats", names)
        self.assertNotIn("fast-nuces", names)

    def test_city_shows_only_that_city(self):
        result = predict("ICS", [5, 5, 5, 3, 2, 2, 2, 2, 1], city="Islamabad")
        self.assertTrue(result["universities"])
        for uni in result["universities"]:
            self.assertIn("islamabad", uni["City"].lower(), uni["University"])

    def test_campus_city_shows_fast_and_comsats(self):
        result = predict("ICS", [5, 5, 5, 3, 2, 2, 2, 2, 1], city="Lahore")
        names = " ".join(u["University"] for u in result["universities"]).lower()
        self.assertIn("comsats", names)
        self.assertIn("computer and emerging sciences", names)


class CleanedUniversitiesTests(unittest.TestCase):
    def test_cleaned_programs_reach_the_recommender(self):
        df = app.load_university_programs_df()
        fast_lahore = df[df["university"] == "National University of Computer and Emerging Sciences (Lahore Campus)"]
        self.assertFalse(fast_lahore.empty)
        comsats = df[df["university"] == "COMSATS University Islamabad"]
        self.assertTrue(comsats["program"].str.contains("Civil Engineering").any())

    def test_engineering_shows_comsats_and_fast(self):
        result = predict("Pre-Engineering", [5, 5, 4, 3, 2, 4, 4, 3, 1], marks=80, city="Islamabad")
        self.assertEqual(result["predicted_career"], "Engineering")
        names = " ".join(u["University"] for u in result["universities"]).lower()
        self.assertIn("comsats", names)
        self.assertIn("computer and emerging sciences", names)


if __name__ == "__main__":
    unittest.main()
