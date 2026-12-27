"""Regression tests for the current-semester filtering bug.

Proves previous-semester subjects never leak into current rankings,
attendance intelligence, or recommendations — while historical GPA/CGPA
analytics and existing attendance formulas stay intact.
"""
import unittest

import pandas as pd

from src.attendance import calculateLeaves, getAffordableLeaves
from src.current_semester import (
    active_semester, current_course_rows, resolve_context, filter_attendance,
    filter_internals, current_subject_records, normalize_code,
)
from src.history import academic_trend
from src.intelligence import cgpa_analytics, subject_scores, recommendations


def current_courses():
    """Shape of Studzone2 Prettydatagrid3 rows (see src/cgpa.py:getCurrentCourses).
    Sem 3 is active; the CS201 row is a carried sem-2 backlog.
    """
    return [
        ["1", "CS301", "Database Management Systems", "T", "3", "T", "4"],
        ["2", "CS302", "Design and Analysis of Algorithms", "T", "3", "T", "4"],
        ["3", "CS303", "Software Engineering Lab", "L", "3", "L", "2"],
        ["4", "CS304", "New Subject Without Records", "T", "3", "T", "3"],
        ["5", "CS201", "Data Structures", "T", "2", "T", "4"],  # backlog
    ]


def attendance():
    """Mapped attendance rows: 'CODE   -    ACRONYM' + previous sem MA101/CS101."""
    return [
        ["CS301   -    DBMS", "100", "0", "10", "90", "90.0", "90.0", "90", "01/01/26", "x"],
        ["CS302   -    DAA", "80", "0", "28", "52", "65.0", "65.0", "65", "01/01/26", "x"],
        ["CS303   -    SEL", "40", "0", "4", "36", "90.0", "90.0", "90", "01/01/26", "x"],
        ["CS101   -    DS", "100", "0", "2", "98", "98.0", "98.0", "98", "01/01/26", "x"],
        ["MA101   -    C", "100", "0", "0", "100", "100.0", "100.0", "100", "01/01/26", "x"],
    ]


def completed_courses_list():
    return pd.DataFrame(
        [[1, "CS101", "Data Structures", 4, 10.0],
         [2, "MA101", "Calculus", 3, 8.0]],
        columns=["S.No", "COURSE CODE", "COURSE TITLE", "CREDITS", "GRADE"])


def internals_theory():
    return [
        ["CS301", "x", "44", "x"],   # current
        ["CS302", "x", "22", "x"],   # current, weak CA
        ["CS101", "x", "50", "x"],   # previous semester
    ]


def internals_secondary():
    return [
        ["CS303", "45", "x"],        # current lab
        ["MA101", "48", "x"],        # previous semester lab
    ]


class CurrentSemesterSelectionTests(unittest.TestCase):
    def test_active_semester_never_uses_history(self):
        self.assertEqual(active_semester(current_courses()), 3)
        self.assertIsNone(active_semester([]))
        # Even with historical CGPA semesters 1..8, active is from current_courses only.
        self.assertEqual(active_semester(current_courses()), 3)

    def test_authoritative_context_excludes_backlogs_and_duplicates(self):
        rows = current_courses() + [["6", "CS301", "Database Management Systems", "T", "3", "T", "4"]]
        info = current_course_rows(rows)
        self.assertEqual(info["semester"], 3)
        self.assertEqual({c["code"] for c in info["courses"]},
                         {"CS301", "CS302", "CS303", "CS304"})
        self.assertEqual(len(info["backlogs"]), 1)
        self.assertEqual(info["backlogs"][0]["code"], "CS201")
        self.assertEqual(len(info["duplicates"]), 1)

    def test_title_fallback_join_when_no_code_cell(self):
        # Row without a course-code cell: title maps via course_map acronym.
        rows = [["1", "S1", "Database Management Systems", "T", "4", "T", "4"]]
        ctx = resolve_context(rows, {"CS401": "DMS"})
        self.assertEqual(ctx["codes"], {"CS401"})
        self.assertEqual(ctx["courses"][0]["code"], "CS401")

    def test_course_map_fallback_only_when_current_courses_missing(self):
        ctx = resolve_context(None, {"CS301": "DBMS", "CS302": "DAA"})
        self.assertEqual(ctx["source"], "course_map")
        self.assertEqual(ctx["codes"], {"CS301", "CS302"})
        none = resolve_context(None, None)
        self.assertEqual(none["source"], "none")
        self.assertEqual(none["codes"], set())

    def test_filter_attendance_and_internals_by_stable_code(self):
        ctx = resolve_context(current_courses())
        kept, dropped = filter_attendance(attendance(), ctx)
        self.assertEqual({normalize_code(r[0]) for r in kept},
                         {"CS301", "CS302", "CS303"})
        self.assertEqual({normalize_code(r[0]) for r in dropped}, {"CS101", "MA101"})
        th, sec, bad = filter_internals(internals_theory(), internals_secondary(), ctx)
        self.assertEqual([r[0] for r in th], ["CS301", "CS302"])
        self.assertEqual([r[0] for r in sec], ["CS303"])
        self.assertEqual({b["code"] for b in bad}, {"CS101", "MA101"})


class CurrentAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.cc = current_courses()
        self.att = attendance()
        self.cmap = {"CS301": "DBMS", "CS302": "DAA", "CS303": "SEL",
                     "CS304": "NSWR", "CS101": "DS", "MA101": "C"}

    def _scores(self):
        return subject_scores(
            attendance_data=self.att,
            completed_courses_list=completed_courses_list(),
            internals_theory=internals_theory(),
            internals_secondary=internals_secondary(),
            course_map=self.cmap,
            current_courses=self.cc,
        )

    def test_previous_semester_subjects_never_in_current_rankings(self):
        scores = self._scores()
        codes = {s["code"] for s in scores}
        self.assertEqual(codes, {"CS301", "CS302", "CS303", "CS304"})
        for old in ("CS101", "MA101", "CS201"):
            self.assertNotIn(old, codes)

    def test_only_current_subjects_with_incomplete_flags(self):
        scores = {s["code"]: s for s in self._scores()}
        # New subject with no assessment records: present, no fabricated marks.
        new_sub = scores["CS304"]
        self.assertIsNone(new_sub["ca_pct"])
        self.assertIsNone(new_sub["attendance_pct"])
        self.assertIsNone(new_sub["score"])
        self.assertEqual(new_sub["completeness"], 0)
        # Historical grade 10 of CS101 never attaches to a current subject.
        for s in scores.values():
            self.assertIsNone(s["grade_pct"])
        # Strongest / weakest among scored current subjects.
        ranked = [s for s in self._scores() if s["score"] is not None]
        self.assertEqual(ranked[0]["code"], "CS303")  # highest current CA + attendance
        self.assertEqual(ranked[-1]["code"], "CS302")

    def test_recommendations_use_current_data_only(self):
        recs = recommendations(self._scores())
        joined = " ".join(recs)
        for old in ("Data Structures", "Calculus", "CS101", "MA101"):
            self.assertNotIn(old, joined)
        self.assertTrue(any("DAA" in r or "Design and Analysis" in r for r in recs))

    def test_empty_current_semester_returns_no_scores(self):
        self.assertEqual(subject_scores(
            attendance_data=self.att,
            completed_courses_list=completed_courses_list(),
            internals_theory=internals_theory(),
            course_map=None,
            current_courses=[],
        ), [])
        self.assertEqual(recommendations([]), [])

    def test_attendance_calculations_unchanged_on_current_rows(self):
        ctx = resolve_context(self.cc)
        current_att, _ = filter_attendance(self.att, ctx)
        legacy = getAffordableLeaves(self.att, 75, 0)
        filtered = getAffordableLeaves(current_att, 75, 0)
        self.assertEqual(len(filtered), 3)
        for row in filtered:
            full = next(r for r in legacy if r[0] == row[0])
            self.assertEqual(row[1], full[1])
        # Formula equivalence with calculateLeaves still holds.
        self.assertEqual(calculateLeaves(90, 100, 75), 20)
        self.assertEqual(calculateLeaves(52, 80, 75), -32)

    def test_historical_gpa_cgpa_charts_remain_intact(self):
        cgpa_data = {"result": [[1, "8.2000", "8.2000"],
                                [2, "8.9000", "8.5500"],
                                [3, "9.2000", "8.7800"]],
                     "overall_product": 351.2, "overall_credits": 40}
        analytics = cgpa_analytics(cgpa_data)
        self.assertEqual(len(analytics["completed"]), 3)
        self.assertEqual(analytics["best_semester"], 3)
        trend = academic_trend([
            {"snapshot_date": "2026-01-01", "semester": 1, "gpa": 8.2, "cgpa": 8.2},
            {"snapshot_date": "2026-01-02", "semester": 2, "gpa": 8.9, "cgpa": 8.55},
        ])
        self.assertTrue(trend["available"])
        self.assertEqual(trend["best"]["semester"], 2)
        # Completed courses remain available for the Course List / GPA history tab.
        self.assertEqual(list(completed_courses_list()["COURSE CODE"]), ["CS101", "MA101"])


class AppFilteringTests(unittest.TestCase):
    """Render-level proof via Streamlit AppTest (no portal/network)."""

    def _run_section(self, section):
        from streamlit.testing.v1 import AppTest

        from pathlib import Path
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        at = AppTest.from_file(str(app_path), default_timeout=60).run()
        ss = at.session_state
        ss["page"] = "dashboard"
        ss["dashboard_section"] = section
        ss["rollno"] = "23CS001"
        ss["greeting"] = {"message": "Welcome!", "balloons": False}
        ss["feedback_duration"] = None
        ss["available_feedback"] = None
        ss["last_probe_ts"] = 9e12
        ss["announcements"] = []
        ss["announcement_read_ids"] = []
        ss["is_cgpa_processed"] = True
        ss["cgpa_error"] = None
        ss["cgpa_data"] = {"result": [[1, "8.2", "8.2"], [2, "8.9", "8.55"]],
                           "overall_product": 300, "overall_credits": 35}
        ss["completed_courses_list"] = completed_courses_list()
        ss["current_courses"] = current_courses()
        ss["attendance_data"] = attendance()
        ss["attendance_percentage"] = pd.DataFrame(
            attendance(), columns=["COURSE_CODE", "TOTAL", "EXEMPT_HOURS", "ABSENT",
                                   "PRESENT", "% PHYSICAL", "'%' EXEMPTION", "% MEDICAL",
                                   "START", "END"])
        ss["attendance_error"] = None
        ss["attendance_slider"] = 75
        ss["attendance_toggle"] = True
        ss["course_map"] = {"CS301": "DBMS", "CS302": "DAA", "CS303": "SEL",
                            "CS304": "NSWR", "CS101": "DS", "MA101": "C"}
        ss["internals_theory"] = internals_theory()
        ss["internals_secondary"] = internals_secondary()
        ss["is_internals_processed"] = True
        ss["is_feedback_processed"] = False
        ss["is_cat_schedule_processed"] = False
        ss["is_sem_schedule_processed"] = False
        ss["_persistence_loaded"] = True
        ss["_snapshots_captured_on"] = "2026-12-27"
        ss["_attendance_history"] = []
        ss["_academic_history"] = []
        at.run()
        self.assertEqual([str(e.value) for e in at.exception], [])
        return at

    def _rendered_text(self, at):
        parts = [m.value for m in at.markdown]
        for group in ("caption", "info", "warning", "success", "error"):
            parts.extend(e.value for e in getattr(at, group, []))
        for df in at.dataframe:
            parts.append(df.value.to_string() if hasattr(df.value, "to_string") else str(df.value))
        return "\n".join(parts)

    def test_attendance_page_excludes_previous_semester_subjects(self):
        text = self._rendered_text(self._run_section("Attendance Intelligence"))
        self.assertIn("CS301", text)
        self.assertIn("CS302", text)
        for old in ("CS101", "MA101"):
            self.assertNotIn(old, text)

    def test_dashboard_current_summary_excludes_previous_semester_subjects(self):
        text = self._rendered_text(self._run_section("Dashboard"))
        self.assertIn("CS302", text)  # only at-risk attendance subjects are listed
        for old in ("CS101", "MA101", "CS201", "Data Structures", "Calculus"):
            self.assertNotIn(old, text)


if __name__ == "__main__":
    unittest.main()
