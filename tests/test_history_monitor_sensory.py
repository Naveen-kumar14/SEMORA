"""P2 tests: historical tracking, comeback detection, timetable monitor,
sensory (sound/haptics) logic. Run: python -m unittest discover -s tests -v
"""
import unittest

from src import history, monitor, sensory
from src.achievements import evaluate_all


def att_rows():
    return [
        ["CS101 - CN", "100", "0", "31", "69", "69.0", "69.0", "69", "01/01/26", "x"],
        ["MA101 - C", "50", "0", "5", "45", "90.0", "90.0", "90", "01/01/26", "x"],
    ]


def snap(date, code, pct):
    return {"snapshot_date": date, "subject_code": code, "subject_name": code,
            "pct_physical": pct, "present": int(pct), "total": 100}


class HistoryTests(unittest.TestCase):
    def test_snapshot_rows_from_scraped_shape(self):
        rows = history.attendance_snapshot_rows(att_rows(), {"CS101": "Computer Networks"})
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["code"], "CS101")
        self.assertEqual(rows[0]["name"], "Computer Networks")
        self.assertEqual(rows[0]["pct_physical"], 69.0)

    def test_academic_rows_skip_backlogs(self):
        rows = history.academic_snapshot_rows(
            {"result": [[1, "8.5000", "8.5000"], [2, "-", "-"]]})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["gpa"], 8.5)

    def test_subject_trends(self):
        hist = [snap("2026-01-01", "CS101", 90.0), snap("2026-01-08", "CS101", 75.0),
                snap("2026-01-01", "MA101", 60.0), snap("2026-01-08", "MA101", 80.0),
                snap("2026-01-01", "PH101", 80.0)]
        trends = {t["code"]: t for t in history.subject_trends(hist)}
        self.assertEqual(trends["CS101"]["direction"], "declining")
        self.assertEqual(trends["MA101"]["direction"], "improving")
        self.assertEqual(trends["PH101"]["direction"], "insufficient")

    def test_comeback_requires_real_evidence(self):
        # Dip below 75 then recovery >= 75 with >=5pp climb -> awarded.
        hist = [snap("2026-01-01", "CS101", 88.0), snap("2026-01-08", "CS101", 65.0),
                snap("2026-01-15", "CS101", 82.0)]
        ok, detail = history.detect_attendance_comeback(hist)
        self.assertTrue(ok)
        self.assertIn("CS101", detail)

        # Never dipped -> not awarded.
        steady = [snap("2026-01-01", "CS101", 85.0), snap("2026-01-08", "CS101", 87.0),
                  snap("2026-01-15", "CS101", 90.0)]
        ok2, _ = history.detect_attendance_comeback(steady)
        self.assertFalse(ok2)

        # Too little history -> not awarded.
        thin = [snap("2026-01-01", "CS101", 60.0), snap("2026-01-08", "CS101", 95.0)]
        ok3, detail3 = history.detect_attendance_comeback(thin)
        self.assertFalse(ok3)
        self.assertIn("history", detail3)

    def test_comeback_badge_uses_history(self):
        hist = [snap("2026-01-01", "CS101", 88.0), snap("2026-01-08", "CS101", 65.0),
                snap("2026-01-15", "CS101", 82.0)]
        badges = {b["id"]: b for b in evaluate_all(attendance_history=hist)}
        self.assertTrue(badges["attendance_comeback"]["unlocked"])
        badges_none = {b["id"]: b for b in evaluate_all()}
        self.assertFalse(badges_none["attendance_comeback"]["unlocked"])

    def test_academic_trend_best_lowest(self):
        hist = [
            {"snapshot_date": "2026-01-01", "semester": 1, "gpa": 8.0, "cgpa": 8.0},
            {"snapshot_date": "2026-02-01", "semester": 1, "gpa": 8.0, "cgpa": 8.0},
            {"snapshot_date": "2026-02-01", "semester": 2, "gpa": 9.0, "cgpa": 8.5},
        ]
        trend = history.academic_trend(hist)
        self.assertTrue(trend["available"])
        self.assertEqual(trend["best"]["semester"], 2)
        self.assertEqual(trend["lowest"]["semester"], 1)
        self.assertAlmostEqual(trend["improvement"], 1.0)

    def test_overall_progression_weighted(self):
        hist = [snap("2026-01-01", "A", 90.0), snap("2026-01-01", "B", 50.0),
                snap("2026-01-08", "A", 100.0)]
        prog = history.overall_progression(hist)
        self.assertEqual(len(prog), 2)
        self.assertAlmostEqual(prog[0]["pct"], 70.0)


class MonitorTests(unittest.TestCase):
    def test_interval_gate(self):
        self.assertTrue(monitor.should_probe(None))
        self.assertTrue(monitor.should_probe(0))
        self.assertFalse(monitor.should_probe(1000.0, now=1000.0 + 60))
        self.assertTrue(monitor.should_probe(1000.0, now=1000.0 + monitor.MONITOR_INTERVAL_SECONDS))

    def test_run_checks_new_unchanged_updated(self):
        rows_v1 = [["CS101", "01/01", "FN"]]
        fetchers = {"CAT": lambda: rows_v1}
        new, errors = monitor.run_checks(fetchers, [])
        self.assertEqual(len(new), 1)
        self.assertEqual(errors, {})

        new2, _ = monitor.run_checks(fetchers, new)
        self.assertEqual(new2, [])  # identical hash: silent, no duplicate

        fetchers2 = {"CAT": lambda: [["CS101", "02/01", "FN"]]}
        new3, _ = monitor.run_checks(fetchers2, new)
        self.assertEqual(len(new3), 1)  # changed content: updated announcement

    def test_run_checks_storage_dedupe_across_sessions(self):
        fetchers = {"CAT": lambda: [["CS101", "01/01", "FN"]]}
        stored = set()

        def record(ann):
            if ann["hash"] in stored:
                return False
            stored.add(ann["hash"])
            return True

        new1, _ = monitor.run_checks(fetchers, [], record_fn=record)
        self.assertEqual(len(new1), 1)
        # New session (empty session list) but DB already has this hash.
        new2, _ = monitor.run_checks(fetchers, [], record_fn=record)
        self.assertEqual(new2, [])

    def test_run_checks_auth_expiry_captured_not_raised(self):
        def expired():
            raise Exception("session expired")

        new, errors = monitor.run_checks({"CAT": expired, "Semester": expired}, [])
        self.assertEqual(new, [])
        self.assertIn("CAT", errors)
        self.assertIn("Semester", errors)


class SensoryTests(unittest.TestCase):
    def test_should_play_dedupes_and_respects_prefs(self):
        prefs_on = {"sensory_sound": True, "sensory_haptics": False}
        self.assertTrue(sensory.should_play("login-1", set(), prefs_on))
        self.assertFalse(sensory.should_play("login-1", {"login-1"}, prefs_on))
        prefs_off = {"sensory_sound": False, "sensory_haptics": False}
        self.assertFalse(sensory.should_play("login-2", set(), prefs_off))

    def test_html_contains_vibrate_only_when_enabled(self):
        html_on = sensory.build_html("achievement", sound=True, volume=70, haptic=True)
        self.assertIn("navigator.vibrate([40, 60, 40])", html_on)
        self.assertIn("AudioContext", html_on)
        html_off = sensory.build_html("achievement", sound=False, volume=70, haptic=False)
        self.assertNotIn("vibrate(", html_off)
        self.assertNotIn("AudioContext", html_off)

    def test_login_and_announcement_patterns(self):
        self.assertIn("navigator.vibrate([35])",
                      sensory.build_html("login", haptic=True))
        self.assertIn("navigator.vibrate([25])",
                      sensory.build_html("announcement", haptic=True))

    def test_prefs_defaults(self):
        # Bare-mode (no streamlit run) get_prefs must fall back to defaults.
        prefs = sensory.get_prefs()
        self.assertEqual(prefs["sensory_animations"], "Full")
        self.assertEqual(prefs["sensory_theme"], "Midnight Aurora")
        self.assertTrue(0 <= prefs["sensory_volume"] <= 100)


if __name__ == "__main__":
    unittest.main()
