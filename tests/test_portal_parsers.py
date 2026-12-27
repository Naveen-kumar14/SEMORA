"""Mocked Studzone portal-parser tests — no network, no credentials.

A FakeSession serves fixture HTML shaped exactly like the real portal
pages the scrapers expect, proving each integration module still parses
and computes correctly against the minimal dependency set.
Run:  python -m unittest discover -s tests -v
"""
import unittest
from unittest.mock import patch


class Resp:
    def __init__(self, text="", status_code=200, url="", json_data=None):
        self.text = text
        self.status_code = status_code
        self.url = url
        self._json = json_data

    def json(self):
        return self._json


class FakeSession:
    """Routes GET/POST by URL substring; records POST payloads."""

    def __init__(self, routes=None):
        self.routes = routes or {}
        self.posts = []

    def _lookup(self, url):
        for key, resp in self.routes.items():
            if key in url:
                return resp(url) if callable(resp) else resp
        return Resp(url=url)

    def get(self, url, headers=None):
        return self._lookup(url)

    def post(self, url, data=None, headers=None):
        self.posts.append((url, data or {}))
        return self._lookup(url)


def table(rows, table_id=None):
    id_attr = f' id="{table_id}"' if table_id else ""
    body = "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table{id_attr}><tbody>{body}</tbody></table>'


class StudzoneLoginTests(unittest.TestCase):
    MODERN_LOGIN_HTML = ('<input name="__RequestVerificationToken" value="tok123">')

    def _fake(self, post_url):
        return FakeSession({
            "/studzone": Resp(self.MODERN_LOGIN_HTML, url="https://ecampus.psgtech.ac.in/studzone"),
        })

    def test_modern_login_success_and_invalid(self):
        from src import pagerequests

        class S(FakeSession):
            def post(self, url, data=None, headers=None):
                self.posts.append((url, data or {}))
                return Resp(url=post_url)

        for post_url, ok in [("https://ecampus.psgtech.ac.in/studzone/Home", True),
                             ("https://ecampus.psgtech.ac.in/studzone", False)]:
            sess = S({"/studzone": Resp(self.MODERN_LOGIN_HTML,
                                        url="https://ecampus.psgtech.ac.in/studzone")})
            with patch.object(pagerequests, "Session", lambda: sess):
                if ok:
                    out = pagerequests.getStudzoneModern("23CS001", "pw")
                    self.assertIs(out, sess)
                    payload = sess.posts[0][1]
                    self.assertEqual(payload["__RequestVerificationToken"], "tok123")
                    self.assertEqual(payload["chkterms"], "on")
                else:
                    with self.assertRaises(Exception) as cm:
                        pagerequests.getStudzoneModern("23CS001", "bad")
                    self.assertIn("Invalid credentials", str(cm.exception))

    def test_legacy_login_extracts_tokens(self):
        from src import pagerequests
        html = "".join(f'<input name="{n}" value="v_{n}">'
                       for n in ["__VIEWSTATE", "__VIEWSTATEGENERATOR",
                                 "__EVENTVALIDATION", "abcd3"])
        sess = FakeSession({
            "/studzone2/": Resp(html, url="https://ecampus.psgtech.ac.in/studzone2/"),
        })
        with patch.object(pagerequests, "Session", lambda: sess):
            out = pagerequests.getStudzoneLegacy("23CS001", "pw")
            self.assertIs(out, sess)
            payload = sess.posts[0][1]
            self.assertEqual(payload["__VIEWSTATE"], "v___VIEWSTATE")
            self.assertEqual(payload["rdolst"], "S")

    def test_greet_user(self):
        from src.pagerequests import greetUser
        html = ('<table><tr><td class="personal-info"><table>'
                "<tr><td>Test Student</td><td>x</td><td>02/01/2000</td></tr>"
                "</table></td></tr></table>")
        sess = FakeSession({"VallalarScholarship": Resp(html)})
        g = greetUser(sess)
        self.assertIn("Test Student", g["message"])
        self.assertFalse(g["balloons"])


class AttendanceParserTests(unittest.TestCase):
    ROWS = [
        ["CS101", "100", "0", "10", "90", "90.0", "90.0", "90", "01/01/26", "02/01/26"],
        ["MA101", "80", "0", "30", "50", "62.5", "62.5", "62", "01/01/26", "02/01/26"],
    ]

    def test_parse_and_course_map(self):
        from src.attendance import getStudentAttendance, getCourseNames, mapCodeWithName, getAffordableLeaves
        courses_html = ('<div class="col-md-8"><h5>CS101</h5><h6>Computer Networks</h6></div>'
                        '<div class="col-md-8"><h5>MA101</h5><h6>Calculus</h6></div>')
        sess = FakeSession({
            "StudentPercentage": Resp(table(self.ROWS, "example")),
            "courseplan": Resp(courses_html),
        })
        data = getStudentAttendance(sess)
        self.assertEqual(len(data), 2)
        cmap = getCourseNames(sess)
        self.assertEqual(cmap["CS101"], "CN")
        mapped = mapCodeWithName([list(r) for r in data], cmap)
        self.assertIn("CS101   -    CN", mapped[0][0])
        leaves = getAffordableLeaves(data, 75, 0)
        # CS101: floor((90-75)/0.75)=20 ; MA101 below 75 -> negative recovery
        self.assertEqual(leaves[0][1], 20)
        self.assertLess(leaves[1][1], 0)


class CGPAParserTests(unittest.TestCase):
    def test_courses_and_cgpa_end_to_end(self):
        from src.cgpa import getStudentCourses, getCompletedSemester, getCGPA
        courses_page = (
            # Portal lists completed courses newest-semester first.
            table([["S.No", "CODE", "TITLE", "X", "SEM", "X", "GRADE", "CREDITS"],
                   ["3", "CS201", "DS", "x", "2", "x", "A+", "4"],
                   ["2", "MA101", "Calc", "x", "1", "x", "A", "3"],
                   ["1", "CS101", "Intro", "x", "1", "x", "O", "4"]], "PDGCourse")
            + table([["H1", "H2", "H3", "H4", "H5", "H6", "H7"],
                     ["1", "x", "Operating Systems", "x", "3", "x", "4"]], "Prettydatagrid3"))
        sess = FakeSession({"AttWfStudCourseSelection": Resp(courses_page)})
        completed, current = getStudentCourses(sess, "23CS001")
        self.assertEqual(current[0][2], "Operating Systems")

        sess2 = FakeSession({"FrmEpsStudResult": Resp(
            table([["SEM", "a", "b", "c", "d", "RES"],
                   ["1", "", "", "", "", "Pass"],
                   ["2", "", "", "", "", "Pass"]], "DgResult"))})
        completed_sem = getCompletedSemester(sess2)
        self.assertEqual(completed_sem, 3)

        result = getCGPA(completed, completed_sem)
        rows = {r[0]: r for r in result["result"]}
        self.assertAlmostEqual(float(rows[1][1]), 9.1428, places=3)
        self.assertAlmostEqual(float(rows[2][2]), 9.0909, places=3)
        self.assertEqual(result["overall_credits"], 11)


class ExamParserTests(unittest.TestCase):
    def test_cat_schedule(self):
        from src.exams import getCATExamSchedule
        exam = ('<div class="text-left">'
                '<span class="sol">:CS101</span><span class="sol">:x</span>'
                '<span class="sol">:01/02/2026</span><span class="sol">:x</span>'
                '<span class="sol">:10:00 AM</span></div>')
        sess = FakeSession({"CATestTimeTable": Resp(f'<div class="Test-card"></div>{exam}')})
        rows = getCATExamSchedule(sess)
        self.assertEqual(rows, [["CS101", "01/02/2026", "10:00 AM"]])

    def test_sem_seating_preferred(self):
        from src.exams import getSemExamSchedule
        # Real seating rows carry 5 cells; the parser folds session into
        # column 0 and pops it, leaving SESSION/COURSE/HALL/SEAT.
        seating = table([["H1", "H2", "H3", "H4", "H5"],
                         ["01/03/2026", "FN", "CS101 - Computer Networks", "HALL1", "A1"]], "DgSeat")
        sess = FakeSession({"EpsWfSeating": Resp(seating)})
        df = getSemExamSchedule(sess)
        self.assertEqual(df.columns.tolist(), ["SESSION", "COURSE", "HALL", "SEAT"])
        self.assertEqual(df.iloc[0]["COURSE"].strip(), "CS101  - CN".strip())


class InternalsParserTests(unittest.TestCase):
    def test_theory_and_lab_tables(self):
        from src.internals import getInternals, getTargetScore, calculateTarget
        html = ('<div class="table-responsive">' + table([["CS102", "45", "z"]]) + "</div>"
                '<div class="table-responsive">' + table([["CS101", "a", "40", "b"]]) + "</div>")
        sess = FakeSession({"CAMarksView": Resp(html)})
        theory, secondary = getInternals(sess)
        self.assertEqual(theory[0][-2], "40")
        self.assertEqual(secondary[0][-2], "45")
        # 40/50 CA, target 50 -> endsem floor of 45 (formula gives 30 -> 45)
        self.assertEqual(calculateTarget(40, 50), 45)
        rows = getTargetScore(theory, 50)
        self.assertEqual(rows[0], ["CS101", "40.00", 45, 45])


class FeedbackParserTests(unittest.TestCase):
    def test_duration_and_intermediate_fill(self):
        from src.feedback import getFeedbackDuration, fillform_intermediate, fillform_endsem
        index_html = (
            '<div class="me-3">Intermediate <span id="InterStartDate">01/Jan/26</span>'
            '<span id="InterEndDate">10/Jan/26</span></div>'
            '<div class="me-3">End Semester</div>')
        sess = FakeSession({"Feedback/Index": Resp(index_html)})
        dur = getFeedbackDuration(sess, "Intermediate")
        self.assertEqual(dur, {"start": "01/Jan/26", "end": "10/Jan/26"})

        form = ('<div class="intermediate-body"><h5>Staff One</h5><h5>STAFF42</h5>'
                '<h6>Computer Networks</h6><h6>CS101</h6></div>')
        sess2 = FakeSession({"Feedback/Intermediate": Resp(form)})
        fillform_intermediate(sess2)
        self.assertEqual(len(sess2.posts), 12)
        self.assertEqual(sess2.posts[0][1]["ansid"], 1)
        self.assertEqual(sess2.posts[0][1]["staffid"], "STAFF42")

        sess3 = FakeSession({
            "endsemester": Resp("", url="https://ecampus.psgtech.ac.in/studzone/Feedback/endsemester"),
            "LoadStaffs_endSem": Resp(json_data=[
                {"staffId": "S1", "courseCode": "CS101", "courseType": "T"}]),
        })
        fillform_endsem(sess3)
        self.assertEqual(len(sess3.posts), 1)
        payload = sess3.posts[0][1]
        self.assertEqual(len(payload["quesID"].split("^")), 31)
        self.assertTrue(all(w == "4" for w in payload["scorWeight"].split("^")))


class SEMORAModuleTests(unittest.TestCase):
    def test_announcement_probe_flow_with_cat_rows(self):
        from src.announcements import detect
        rows = [["CS101", "01/02/2026", "10:00 AM"]]
        ann, kind = detect([], "CAT", "📅 CAT timetable available", rows)
        self.assertEqual(kind, "new")
        ann2, kind2 = detect([ann], "CAT", "📅 CAT timetable available", rows)
        self.assertEqual((ann2, kind2), (None, "unchanged"))  # never re-notifies

    def test_achievement_evaluator_on_parsed_shapes(self):
        from src.achievements import evaluate_all
        att = AttendanceParserTests.ROWS
        badges = {b["id"]: b for b in evaluate_all(attendance_data=att)}
        self.assertFalse(badges["attendance_champion"]["unlocked"])  # 140/180 = 77.8%


if __name__ == "__main__":
    unittest.main()
