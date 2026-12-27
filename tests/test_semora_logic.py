"""SEMORA pure-logic regression tests (no portal/network needed).

Run:  python -m unittest discover -s tests -v
"""
import random
import unittest

from src.attendance import calculateLeaves
from src.intelligence import (
    safe_bunks, recovery_classes, attendance_after, risk_level,
    smart_attendance_rows, overall_attendance, cgpa_analytics,
    subject_scores, recommendations,
)
from src.achievements import evaluate_all
from src.announcements import detect, unread_count, content_hash


class AttendanceEquivalenceTests(unittest.TestCase):
    def test_matches_calculateLeaves_fuzz(self):
        rng = random.Random(42)
        for _ in range(5000):
            total = rng.randint(0, 200)
            present = rng.randint(0, total) if total else 0
            req = rng.randint(50, 99)
            legacy = calculateLeaves(present, total, req)
            if total == 0:
                self.assertEqual(safe_bunks(present, total, req), 0)
                self.assertEqual(recovery_classes(present, total, req), 0)
                continue
            if present / total >= req / 100:
                self.assertEqual(safe_bunks(present, total, req), legacy,
                                 (present, total, req))
                self.assertEqual(recovery_classes(present, total, req), 0)
                # safe_bunks must actually keep attendance >= requirement
                if legacy > 0:
                    self.assertGreaterEqual(
                        attendance_after(present, total, missed=legacy), req - 1e-9)
            else:
                self.assertEqual(safe_bunks(present, total, req), 0)
                self.assertEqual(recovery_classes(present, total, req), -legacy,
                                 (present, total, req))
                rec = recovery_classes(present, total, req)
                self.assertGreaterEqual(
                    attendance_after(present, total, attended_extra=rec), req - 1e-9)

    def test_full_requirement_edge(self):
        self.assertEqual(safe_bunks(50, 50, 100), 0)
        self.assertEqual(recovery_classes(40, 50, 100), 0)

    def test_risk_levels(self):
        self.assertEqual(risk_level(95, 75, 10), "SAFE")
        self.assertEqual(risk_level(80, 75, 1), "CAUTION")
        self.assertEqual(risk_level(70, 75, 0), "CRITICAL")

    def test_smart_rows_and_overall(self):
        data = [
            ["CS1 - CN", "100", "0", "10", "90", "90.0", "90.0", "90", "01/01/26", "x"],
            ["MA1 - M", "50", "0", "30", "20", "40.0", "40.0", "40", "01/01/26", "x"],
        ]
        rows = smart_attendance_rows(data, 75, mode=0)
        self.assertEqual(rows[0]["code"], "CS1")
        self.assertEqual(rows[0]["risk"], "SAFE")
        self.assertEqual(rows[1]["risk"], "CRITICAL")
        self.assertGreater(rows[1]["recovery"], 0)
        self.assertAlmostEqual(overall_attendance(data, mode=0), 110 / 150 * 100)


class AnalyticsTests(unittest.TestCase):
    def test_cgpa_analytics(self):
        data = {"result": [[1, "8.0000", "8.0000"], [2, "9.0000", "8.5000"],
                           [3, "-", "-"]],
                "overall_product": 100.0, "overall_credits": 20.0}
        a = cgpa_analytics(data)
        self.assertEqual(a["latest_gpa"], 9.0)
        self.assertEqual(a["latest_cgpa"], 8.5)
        self.assertEqual(a["best_semester"], 2)
        self.assertAlmostEqual(a["improvement"], 1.0)
        self.assertEqual(a["improved_streak"], 1)

    def test_subject_scores_missing_data_never_invented(self):
        scores = subject_scores(
            attendance_data=[["CS1 - CN", "10", "0", "0", "9", "90.0", "90", "90", "", ""]],
            course_map={"CS1": "CN"},
            current_courses=[["1", "CS1", "Computer Networks", "T", "3", "T", "4"]])
        self.assertEqual(len(scores), 1)
        self.assertEqual(scores[0]["completeness"], 1)  # attendance only
        self.assertIsNone(scores[0]["ca_pct"])
        self.assertAlmostEqual(scores[0]["score"], 90.0)

    def test_recommendations_reference_real_weakness(self):
        scores = subject_scores(
            internals_theory=[["CS1", "20", "x"]],  # CA 20/50 at record[-2] = 40%
            course_map={"CS1": "CN"},
            current_courses=[["1", "CS1", "Computer Networks", "T", "3", "T", "4"]])
        recs = recommendations(scores)
        self.assertTrue(any("Computer Networks" in r for r in recs))


class AchievementTests(unittest.TestCase):
    def _badges(self, **kw):
        return {b["id"]: b for b in evaluate_all(**kw)}

    def test_champion_and_perfect(self):
        data = [["CS1", "100", "0", "0", "100", "100", "100", "100", "", ""],
                ["MA1", "100", "0", "5", "95", "95", "95", "95", "", ""]]
        badges = self._badges(attendance_data=data)
        self.assertTrue(badges["attendance_champion"]["unlocked"])
        self.assertTrue(badges["consistency_king"]["unlocked"])
        self.assertFalse(badges["perfect_attendance"]["unlocked"])

    def test_blocked_badges_stay_locked(self):
        badges = self._badges()
        self.assertFalse(badges["attendance_comeback"]["unlocked"])
        self.assertIn("history", badges["attendance_comeback"]["detail"])
        self.assertFalse(badges["cat_crusher"]["unlocked"])

    def test_cgpa_badges(self):
        data = {"result": [[1, "9.6000", "9.6000"]],
                "overall_product": 0, "overall_credits": 0}
        badges = self._badges(cgpa_data=data)
        self.assertTrue(badges["gpa_star"]["unlocked"])
        self.assertTrue(badges["semester_legend"]["unlocked"])
        self.assertTrue(badges["academic_weapon"]["unlocked"])


class AnnouncementTests(unittest.TestCase):
    def test_detect_new_then_unchanged_then_updated(self):
        rows_v1 = [["CS1", "01/01", "FN"]]
        ann, kind = detect([], "CAT", "CAT timetable", rows_v1)
        self.assertEqual(kind, "new")
        ann2, kind2 = detect([ann], "CAT", "CAT timetable", rows_v1)
        self.assertIsNone(ann2)
        self.assertEqual(kind2, "unchanged")
        rows_v2 = [["CS1", "02/01", "FN"]]
        ann3, kind3 = detect([ann], "CAT", "CAT timetable", rows_v2)
        self.assertEqual(kind3, "updated")
        self.assertNotEqual(ann3["hash"], content_hash(rows_v1))

    def test_unread_count(self):
        ann, _ = detect([], "CAT", "t", [["A", "1", "FN"]])
        self.assertEqual(unread_count([ann], []), 1)
        self.assertEqual(unread_count([ann], [ann["id"]]), 0)


if __name__ == "__main__":
    unittest.main()
