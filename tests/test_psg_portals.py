"""PSG Portals directory tests — no network, no credentials.

Verifies the directory data (every URL, no duplicates, correct categories,
intranet flags) and the favourite / recently-opened persistence layer.
Run:  python -m unittest discover -s tests -v
"""
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse

from src import database
from src.psg_portals import (
    ACADEMIC, INTRANET, LIBRARY, STUDENT_SERVICES, all_portals, portal_by_id,
    validate,
)
from src.storage import SQLiteStorage


class PortalDirectoryTests(unittest.TestCase):
    def test_directory_validates_cleanly(self):
        self.assertEqual(validate(), [], validate())

    def test_no_duplicate_ids_or_urls(self):
        portals = all_portals()
        ids = [p.id for p in portals]
        urls = [p.url for p in portals]
        self.assertEqual(len(ids), len(set(ids)), "duplicate portal ids")
        self.assertEqual(len(urls), len(set(urls)), "duplicate portal URLs")

    def test_every_url_is_well_formed(self):
        for p in all_portals():
            parsed = urlparse(p.url)
            self.assertIn(parsed.scheme, ("http", "https"), p.url)
            self.assertTrue(parsed.netloc, p.url)

    def test_all_categories_known(self):
        known = {ACADEMIC, LIBRARY, "Career", "College", STUDENT_SERVICES,
                 "Research & Institutional", "Campus & Activities",
                 "Other Portals", INTRANET}
        for p in all_portals():
            self.assertIn(p.category, known)

    def test_expected_intranet_flags(self):
        intranet_ids = {p.id for p in all_portals() if p.intranet}
        self.assertEqual(
            intranet_ids,
            {"regulations", "question-papers", "halls", "intranet", "nptel",
             "cms"},
        )
        # Intranet portals are listed exactly once (not repeated under the
        # Intranet Portals category when already covered thematically).
        self.assertEqual(sum(1 for p in all_portals() if p.id == "regulations"), 1)
        self.assertEqual(sum(1 for p in all_portals() if p.id == "halls"), 1)
        self.assertEqual(sum(1 for p in all_portals() if p.id == "question-papers"), 1)

    def test_required_entries_present(self):
        by_id = {p.id: p for p in all_portals()}
        for pid in ["placement-chronicles", "campus-map", "psg-tech",
                    "moodle", "opac", "placements", "coe",
                    "institutional-repository"]:
            self.assertIn(pid, by_id, f"missing portal {pid}")
        self.assertEqual(len(all_portals()), 47)

    def test_portal_by_id_lookup(self):
        p = portal_by_id("moodle")
        self.assertIsNotNone(p)
        self.assertEqual(p.url, "https://moodle.psgtech.ac.in")
        self.assertEqual(p.category, ACADEMIC)
        self.assertFalse(p.intranet)
        self.assertIsNone(portal_by_id("does-not-exist"))

    def test_library_category_members(self):
        library = [p for p in all_portals() if p.category == LIBRARY]
        self.assertEqual({p.id for p in library},
                         {"library", "opac", "grd-library"})


class PortalPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "semora.db"
        self.storage = SQLiteStorage(self.db).init()
        self.key = "hashed-student-key"

    def tearDown(self):
        self.tmp.cleanup()

    def test_favourite_roundtrip(self):
        self.assertEqual(self.storage.list_portal_favourites(self.key), [])
        self.storage.set_portal_favourite(self.key, "moodle", True)
        self.storage.set_portal_favourite(self.key, "coe", True)
        self.assertEqual(self.storage.list_portal_favourites(self.key),
                         ["moodle", "coe"])
        self.storage.set_portal_favourite(self.key, "moodle", False)
        self.assertEqual(self.storage.list_portal_favourites(self.key), ["coe"])

    def test_favourite_persists_across_instances(self):
        self.storage.set_portal_favourite(self.key, "moodle", True)
        restarted = SQLiteStorage(self.db).init()  # simulated app restart
        self.assertEqual(restarted.list_portal_favourites(self.key), ["moodle"])

    def test_recent_portals_ordered_and_capped(self):
        for pid in ["moodle", "coe", "library", "opac", "placements"]:
            self.storage.record_portal_opened(self.key, pid)
        # Re-open moodle -> it moves to the front.
        self.storage.record_portal_opened(self.key, "moodle")
        recents = self.storage.list_recent_portals(self.key)
        self.assertEqual(recents[0], "moodle")
        self.assertEqual(len(recents), 5)

        # Open 10 more -> cap at 10, oldest evicted.
        for i in range(10):
            self.storage.record_portal_opened(self.key, f"extra-{i}")
        recents = self.storage.list_recent_portals(self.key)
        self.assertEqual(len(recents), SQLiteStorage.MAX_RECENT_PORTALS)
        self.assertEqual(recents[0], "extra-9")
        self.assertNotIn("library", recents)

    def test_student_isolation(self):
        self.storage.record_portal_opened("key-a", "moodle")
        self.storage.set_portal_favourite("key-b", "coe", True)
        self.assertEqual(self.storage.list_recent_portals("key-a"), ["moodle"])
        self.assertEqual(self.storage.list_recent_portals("key-b"), [])
        self.assertEqual(self.storage.list_portal_favourites("key-a"), [])
        self.assertEqual(self.storage.list_portal_favourites("key-b"), ["coe"])

    def test_schema_migration_adds_portal_tables(self):
        conn = database.connect(self.db)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        conn.close()
        self.assertEqual(version, database.CURRENT_VERSION)
        self.assertIn("student_portal_favourites", tables)
        self.assertIn("student_recent_portals", tables)


if __name__ == "__main__":
    unittest.main()
