"""Sanitized timetable fetch/parser tests."""
import unittest

from src.timetable import parse_timetable_html, fetch_timetable


class Resp:
    status_code = 200
    url = "https://ecampus.psgtech.ac.in/studzone/Attendance/TimeTable"
    headers = {"Content-Type": "text/html; charset=utf-8"}
    text = ""


class FakeSession:
    def __init__(self, response):
        self.response = response

    def get(self, url, timeout=None):
        return self.response


SUCCESS_HTML = """
<html><head><title>Student Time Table</title></head><body>
<h3>Programme: B.E. Computer Science and Engineering</h3>
<h4>Semester : 5</h4>
<table id="TimeTable">
<tr><th></th><th>09:00 AM - 10:00 AM</th><th>10:00 AM - 11:00 AM</th><th>11:15 AM - 12:15 PM</th></tr>
<tr><th>Monday</th><td>CS301<br>Database Systems</td><td colspan="2">CS302 - Algorithms</td><td></td></tr>
<tr><td>Tuesday</td><td>Free</td><td>MA301<br>Discrete Mathematics</td><td></td></tr>
<tr><td>Wednesday</td><td colspan="3">-</td></tr>
</table></body></html>
"""

LOGIN_HTML = """
<html><head><title>Studzone Login</title></head><body>
<form>Enter Roll Number and Password to sign in</form>
</body></html>
"""

EMPTY_HTML = """
<html><head><title>Student Time Table</title></head><body>
<table><tr><th></th><th>09:00 AM - 10:00 AM</th></tr>
<tr><td>Monday</td><td>Free</td></tr></table>
</body></html>
"""


class TimetableParserTests(unittest.TestCase):
    def test_successful_html_extracts_metadata_weekdays_and_colspan(self):
        entries, info = parse_timetable_html(SUCCESS_HTML)
        self.assertTrue(info["table_found"])
        self.assertEqual(info["weekday_rows"], 3)
        self.assertEqual(info["semester"], 5)
        self.assertIn("Computer Science", info["programme"])
        self.assertEqual(info["parsed_periods"], 4)
        monday = [e for e in entries if e["weekday"] == 0]
        self.assertTrue(any(e["course_code"] == "CS301" for e in monday))
        combined = [e for e in monday if e["course_code"] == "CS302"]
        self.assertEqual(len(combined), 2)

    def test_empty_timetable_is_successfully_empty(self):
        entries, info = parse_timetable_html(EMPTY_HTML)
        self.assertEqual(entries, [])
        self.assertTrue(info["table_found"])
        self.assertEqual(info["parsed_periods"], 0)

    def test_parser_failure_has_no_table(self):
        entries, info = parse_timetable_html("<html><title>Portal</title><body>Unavailable</body></html>")
        self.assertIsNone(entries)
        self.assertFalse(info["table_found"])

    def test_login_response_is_detected_as_expired_auth(self):
        resp = Resp(); resp.text = LOGIN_HTML
        entries, diag = fetch_timetable(FakeSession(resp))
        self.assertIsNone(entries)
        self.assertEqual(diag["error_category"], "auth_expired")
        self.assertTrue(diag["login_page_returned"])

    def test_successful_response_reports_diagnostics(self):
        resp = Resp(); resp.text = SUCCESS_HTML
        entries, diag = fetch_timetable(FakeSession(resp))
        self.assertIsNotNone(entries)
        self.assertEqual(diag["http_status"], 200)
        self.assertEqual(diag["authentication"], "authenticated")
        self.assertTrue(diag["table_found"])
        self.assertGreater(diag["parsed_periods"], 0)
        self.assertIsNone(diag["error_category"])

    def test_expired_session_requires_no_network_request(self):
        entries, diag = fetch_timetable(None)
        self.assertIsNone(entries)
        self.assertEqual(diag["error_category"], "auth_expired")


if __name__ == "__main__":
    unittest.main()
