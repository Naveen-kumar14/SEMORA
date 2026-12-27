"""SQLite persistence tests (Stage A): init, migration, CRUD, isolation,
duplicate prevention, persistence across instances (simulated restart),
privacy (no raw roll numbers/passwords), deletion, fallback storage.
Run:  python -m unittest discover -s tests -v
"""
import tempfile
import unittest
from pathlib import Path

from src import database
from src.storage import SQLiteStorage, NullStorage, student_key_for


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "semora.db"
        self.storage = SQLiteStorage(self.db).init()
        self.key_a = student_key_for("23CS001")
        self.key_b = student_key_for("23CS002")

    def tearDown(self):
        self.tmp.cleanup()

    def test_init_creates_schema_and_version(self):
        conn = database.connect(self.db)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        conn.close()
        self.assertEqual(version, database.CURRENT_VERSION)
        for t in ["students", "student_achievements", "student_favourites",
                  "announcements", "notification_states", "attendance_snapshots",
                  "academic_snapshots", "user_preferences"]:
            self.assertIn(t, tables)

    def test_migration_from_v0(self):
        path = Path(self.tmp.name) / "old.db"
        conn = database.connect(path)  # empty db, user_version = 0
        conn.execute("PRAGMA user_version = 0")
        conn.close()
        SQLiteStorage(path).init()
        conn = database.connect(path)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        conn.close()
        self.assertEqual(version, database.CURRENT_VERSION)

    def test_rollno_never_stored_raw(self):
        self.storage.touch_student(self.key_a)
        self.assertNotIn("23CS001", self.key_a)
        self.assertEqual(len(self.key_a), 64)

    def test_achievement_dedupe_and_persistence_across_instances(self):
        badge = {"id": "gpa_star", "name": "GPA Star", "category": "GPA & CGPA",
                 "rarity": "epic"}
        created1, date1 = self.storage.record_achievement(self.key_a, badge)
        created2, date2 = self.storage.record_achievement(self.key_a, badge)
        self.assertTrue(created1)
        self.assertFalse(created2)          # duplicate prevented
        self.assertEqual(date1, date2)      # original unlock date kept

        restarted = SQLiteStorage(self.db).init()   # simulated app restart
        stored = restarted.list_achievements(self.key_a)
        self.assertIn("gpa_star", stored)
        self.assertEqual(stored["gpa_star"]["unlock_date"], date1)

    def test_student_isolation(self):
        badge = {"id": "gpa_star", "name": "GPA Star", "category": "GPA & CGPA",
                 "rarity": "epic"}
        self.storage.record_achievement(self.key_a, badge)
        self.assertEqual(self.storage.list_achievements(self.key_b), {})

    def test_favourites_persist(self):
        self.storage.set_favourite(self.key_a, "academic_weapon", True)
        self.assertEqual(self.storage.list_favourites(self.key_a), ["academic_weapon"])
        self.storage.set_favourite(self.key_a, "academic_weapon", False)
        self.assertEqual(self.storage.list_favourites(self.key_a), [])

    def test_announcement_dedupe_and_read_state(self):
        ann = {"id": "a1", "category": "CAT", "title": "CAT timetable",
               "hash": "h123", "important": False, "rows": [["CS101", "01/01", "FN"]],
               "detected_at": "2026-01-01T10:00:00", "detected_on": "01 Jan 2026"}
        self.assertTrue(self.storage.record_announcement(self.key_a, ann))
        self.assertFalse(self.storage.record_announcement(self.key_a, ann))  # dup hash
        anns, reads = self.storage.list_announcements(self.key_a)
        self.assertEqual(len(anns), 1)
        self.assertEqual(reads, [])
        self.storage.mark_read(self.key_a, "a1")
        _, reads = self.storage.list_announcements(self.key_a)
        self.assertEqual(reads, ["a1"])
        self.storage.mark_all_read(self.key_b)  # other student unaffected
        _, reads_b = self.storage.list_announcements(self.key_b)
        self.assertEqual(reads_b, [])

    def test_snapshots_upsert_same_day(self):
        rows = [{"code": "CS101", "name": "CN", "total": 10, "present": 9,
                 "exempt_hours": 0, "absent": 1, "pct_physical": 90.0,
                 "pct_exemption": 90.0, "pct_medical": 90.0}]
        self.storage.record_attendance_snapshots(self.key_a, rows, date="2026-01-01")
        rows[0]["present"] = 8
        self.storage.record_attendance_snapshots(self.key_a, rows, date="2026-01-01")
        hist = self.storage.attendance_history(self.key_a)
        self.assertEqual(len(hist), 1)  # same-day upsert, no duplicate
        self.assertEqual(hist[0]["present"], 8)

        self.storage.record_academic_snapshots(
            self.key_a, [{"semester": 1, "gpa": 8.5, "cgpa": 8.5, "credits": 20}],
            date="2026-01-01")
        self.assertEqual(len(self.storage.academic_history(self.key_a)), 1)

    def test_preferences_roundtrip(self):
        self.storage.set_preference(self.key_a, "sensory_sound", False)
        self.storage.set_preference(self.key_a, "sensory_volume", 40)
        prefs = self.storage.get_preferences(self.key_a)
        self.assertEqual(prefs, {"sensory_sound": False, "sensory_volume": 40})

    def test_delete_student_data(self):
        badge = {"id": "gpa_star", "name": "GPA Star", "category": "GPA & CGPA",
                 "rarity": "epic"}
        self.storage.record_achievement(self.key_a, badge)
        self.storage.set_favourite(self.key_a, "gpa_star", True)
        self.assertTrue(self.storage.delete_student_data(self.key_a))
        self.assertEqual(self.storage.list_achievements(self.key_a), {})
        self.assertEqual(self.storage.list_favourites(self.key_a), [])

    def test_null_storage_fallback(self):
        null = NullStorage()
        self.assertFalse(null.is_persistent)
        created, _ = null.record_achievement(self.key_a, {"id": "x"})
        self.assertFalse(created)
        self.assertEqual(null.list_announcements(self.key_a), ([], []))
        self.assertEqual(null.attendance_history(self.key_a), [])
        self.assertTrue(null.delete_student_data(self.key_a))


if __name__ == "__main__":
    unittest.main()
