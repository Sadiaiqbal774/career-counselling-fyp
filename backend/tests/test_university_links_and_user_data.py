import csv
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import app  # noqa: E402
from university_websites import official_university_website  # noqa: E402


class UniversityLinkTests(unittest.TestCase):
    def test_names_get_their_own_website_not_a_lookalike(self):
        cases = {
            # These used to open another university's site through substring matches.
            "Pakistan Institute of Engineering and Applied Sciences": "https://pieas.edu.pk",
            "Institute of Space Technology": "https://ist.edu.pk",
            "Information Technology University of the Punjab": "https://itu.edu.pk",
            "University of the Punjab": "https://pu.edu.pk",
            "Government College University Faisalabad": "https://gcuf.edu.pk",
            "Government College University Lahore": "https://gcu.edu.pk",
            "Jinnah University for Women": "https://juw.edu.pk",
            "Sardar Bahadur Khan Women's University": "https://sbkwu.edu.pk",
            "University of Sindh": "https://usindh.edu.pk",
            "Ghazi University": "https://gudgk.edu.pk",
            "COMSATS University Islamabad (Lahore Campus)": "https://lahore.comsats.edu.pk",
            "FAST Islamabad": "https://isb.nu.edu.pk",
        }
        for name, url in cases.items():
            with self.subTest(name=name):
                self.assertEqual(app.get_university_link(name), url)

    def test_unknown_university_gets_a_search_not_a_guess(self):
        link = app.get_university_link("Some New University Karachi")
        self.assertTrue(link.startswith("https://www.google.com/search?q="))
        self.assertNotIn("uok.edu.pk", link)

    def test_third_party_data_urls_are_replaced(self):
        self.assertEqual(
            app.university_link("Lahore University of Management Sciences", "https://www.vstudents.org/education/lums"),
            "https://lums.edu.pk",
        )
        # A page on the university's own site is kept.
        own = "https://giki.edu.pk/admissions/admissions-undergraduates/eligibility-criteria/"
        self.assertEqual(app.university_link("Ghulam Ishaq Khan Institute", own), own)

    def test_every_university_in_the_data_has_a_link(self):
        with (BACKEND_DIR / "universities_deduped.csv").open(encoding="utf-8-sig") as f:
            names = [row["name"] for row in csv.DictReader(f) if row["name"] != "Test University of Tech"]
        missing = [n for n in names if not official_university_website(n)]
        # Only universities whose site could not be reached are left to a search.
        self.assertLessEqual(len(missing), 10, missing)


class UserDataEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.store = {}
        self.patches = [
            patch.object(app, "get_authenticated_user", return_value=({"sub": "11111111-2222-3333-4444-555555555555"}, "t")),
            patch.object(app, "read_supabase_storage_object", side_effect=lambda name, **_: self.store.get(name)),
            patch.object(app, "write_supabase_storage_object", side_effect=self._write),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def _write(self, name, data):
        self.store[name] = data
        return True

    def test_old_saved_links_are_replaced_when_loaded(self):
        # Saved before the name fix: the old code sent Al-Karam to ITU's website.
        stale = {"University": "Al-Karam International Institute", "link": "https://itu.edu.pk",
                 "logo": "https://www.google.com/s2/favicons?sz=128&domain=itu.edu.pk"}
        self.client.put("/api/me/bookmarks", json={"universities": [stale], "scholarships": [
            {"name": "NED", "provider": "NED", "link": "https://www.neduet.edu.pk/scholarships"}]})
        self.client.put("/api/me/recommender", json={"form": {}, "result": {"universities": [stale]}})
        data = self.client.get("/api/me/data").get_json()
        for item in (data["bookmarks"]["universities"][0], data["recommender"]["result"]["universities"][0]):
            self.assertEqual(item["link"], "https://akii.edu.pk")
            self.assertIn("akii.edu.pk", item["logo"])
        sch = data["bookmarks"]["scholarships"][0]
        self.assertEqual(sch["link"], "https://www.neduet.edu.pk")
        self.assertIn("neduet.edu.pk", sch["logo"])

    def test_bookmarks_and_recommender_are_saved_in_supabase_storage(self):
        empty = self.client.get("/api/me/data").get_json()
        self.assertEqual(empty["bookmarks"], {"universities": [], "scholarships": []})
        self.assertIsNone(empty["recommender"])

        uni = "National University of Sciences and Technology"
        saved = self.client.put("/api/me/bookmarks", json={"universities": [{"University": uni}], "scholarships": []})
        self.assertEqual(saved.status_code, 200)
        rec = self.client.put("/api/me/recommender", json={"form": {"City": "Lahore"}, "result": {"universities": [{"University": uni}]}})
        self.assertEqual(rec.status_code, 200)

        data = self.client.get("/api/me/data").get_json()
        self.assertEqual(data["bookmarks"]["universities"][0]["University"], uni)
        self.assertEqual(data["bookmarks"]["universities"][0]["link"], "https://nust.edu.pk")
        self.assertEqual(data["recommender"]["form"], {"City": "Lahore"})
        self.assertIn("user_data/11111111-2222-3333-4444-555555555555.json", self.store)

        self.client.delete("/api/me/recommender")
        self.assertIsNone(self.client.get("/api/me/data").get_json()["recommender"])
        # Clearing the result keeps the saved items.
        self.assertEqual(len(self.client.get("/api/me/data").get_json()["bookmarks"]["universities"]), 1)

    def test_signed_out_requests_are_refused(self):
        with patch.object(app, "get_authenticated_user", return_value=(None, None)):
            self.assertEqual(self.client.get("/api/me/data").status_code, 401)
            self.assertEqual(self.client.put("/api/me/bookmarks", json={}).status_code, 401)

    def test_bad_bookmark_payload_is_rejected(self):
        resp = self.client.put("/api/me/bookmarks", json={"universities": "not a list"})
        self.assertEqual(resp.status_code, 400)


if __name__ == "__main__":
    unittest.main()
