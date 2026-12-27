"""Opt-in, token-gated synthetic fixtures for local Playwright runs only.

This module never authenticates with Studzone and is inert unless both an
explicit server environment flag and a strong per-run token are configured.
"""
import hmac
import os
import time
from datetime import date, timedelta

import pandas as pd

from src.class_status import now_ist


_ALLOWED_STATES = {"success", "empty", "loading", "failure", "today_only",
                   "calendar_empty", "calendar_failure", "calendar_loading"}
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


class _FixtureResponse:
    status_code = 200
    url = "https://ecampus.psgtech.ac.in/studzone/Attendance/TimeTable"
    headers = {"Content-Type": "text/html; charset=utf-8"}
    text = """<!doctype html><html><head><title>Class Timetable</title></head><body>
    <p>Programme: Synthetic Test Programme | Semester: 3</p>
    <table><tr><th>Day</th><th>Period 1</th><th>Period 2</th></tr>
    <tr><td>Monday</td><td>09:00 AM - 10:00 AM CS301</td><td>10:00 AM - 11:00 AM CS302</td></tr>
    <tr><td>Tuesday</td><td>09:00 AM - 10:00 AM CS303</td><td></td></tr>
    </table></body></html>"""


class _FixtureSession:
    """Small response stub; no HTTP client and no network access."""
    def __init__(self, delay=0):
        self.delay = delay

    def get(self, _url, **_kwargs):
        if self.delay:
            time.sleep(self.delay)
        return _FixtureResponse()


def _is_loopback_request(st):
    try:
        host = (st.context.headers.get("host") or "").strip().lower()
    except Exception:
        return False
    host = host.rsplit(":", 1)[0] if ":" in host and not host.startswith("[") else host
    if host.startswith("[") and "]" in host:
        host = host[1:host.index("]")]
    return host in _LOOPBACK_HOSTS


def _sample_state():
    courses = [
        ["1", "CS301", "Database Management Systems", "T", "3", "T", "4"],
        ["2", "CS302", "Design and Analysis of Algorithms", "T", "3", "T", "4"],
        ["3", "CS303", "Software Engineering Lab", "L", "3", "L", "2"],
    ]
    attendance = [
        ["CS301   -    DBMS", "100", "0", "10", "90", "90.0", "90.0", "90", "01/01/26", "x"],
        ["CS302   -    DAA", "80", "0", "28", "52", "65.0", "65.0", "65", "01/01/26", "x"],
        ["CS303   -    SEL", "40", "0", "4", "36", "90.0", "90.0", "90", "01/01/26", "x"],
    ]
    timetable = [
        {"weekday": 0, "period": 1, "start": "09:00", "end": "10:00", "course_code": "CS301",
         "subject": "Database Management Systems", "faculty": "Dr. Example", "classroom": "A-101"},
        {"weekday": 0, "period": 2, "start": "10:00", "end": "11:00", "course_code": "CS302",
         "subject": "Design and Analysis of Algorithms", "faculty": "Prof. Example", "classroom": "A-102"},
        {"weekday": 1, "period": 1, "start": "09:00", "end": "10:00", "course_code": "CS303",
         "subject": "Software Engineering Lab", "faculty": None, "classroom": "Lab-1"},
    ]
    return {
        "page": "dashboard",
        "dashboard_section": "Dashboard",
        "rollno": "SEMORA-E2E-SYNTHETIC",
        "password": "",
        "greeting": {"message": "Welcome, SEMORA tester!", "birthday": False, "balloons": False},
        "studzone1_session": _FixtureSession(),
        "studzone2_session": _FixtureSession(),
        "is_cgpa_processed": True,
        "cgpa_data": {"result": [[1, "8.20", "8.20"], [2, "8.60", "8.40"]], "overall_credits": 24},
        "current_courses": courses,
        "completed_courses_list": pd.DataFrame(
            [[1, "CS101", "Programming Fundamentals", 4, 9.0]],
            columns=["S.No", "COURSE CODE", "COURSE TITLE", "CREDITS", "GRADE"]),
        "course_map": {"CS301": "DBMS", "CS302": "DAA", "CS303": "SEL"},
        "attendance_data": attendance,
        "attendance_available": True,
        "attendance_slider": 75,
        "internals_theory": [["CS301", "x", "44", "x"], ["CS302", "x", "32", "x"]],
        "internals_secondary": [["CS303", "45", "x"]],
        "is_internals_processed": True,
        "is_cat_schedule_processed": False,
        "is_sem_schedule_processed": False,
        "is_feedback_processed": False,
        "feedback_duration": None,
        "available_feedback": None,
        "announcements": [{
            "id": "e2e-synthetic-announcement", "category": "CAT", "title": "Synthetic timetable update",
            "detected_on": date.today().isoformat(), "rows": [["CS301", "Monday", "09:00"]], "important": False,
        }],
        "announcement_read_ids": [],
        "announcements_probed": True,
        "last_probe_ts": time.time(),
        "academic_calendar_data": [{
            "year": now_ist().year,
            "holidays": [{"date": (now_ist().date() + timedelta(days=5)).isoformat(),
                          "name": "Synthetic Public Holiday"}],
            "planners": {
                "e2e-msce-planner": {
                    "id": "e2e-msce-planner", "name": "ALL MSc Software Systems",
                    "semester": "odd", "events": [{
                        "name": "Synthetic semester reopening", "date": (now_ist().date() + timedelta(days=3)).isoformat(),
                        "status": "confirmed", "semester": "odd", "days_from_start": 0,
                    }, {
                        "name": "Reopening for the Odd Semester (synthetic)", "date": (now_ist().date() - timedelta(days=20)).isoformat(),
                        "status": "confirmed", "semester": "odd", "days_from_start": 0,
                    }],
                },
                # A second planner carrying the same event exercises the
                # duplicate-events disclosure without affecting MSc selection.
                "e2e-be-planner": {
                    "id": "e2e-be-planner", "name": "First Year BE (synthetic)",
                    "semester": "odd", "events": [{
                        "name": "Synthetic semester reopening", "date": (now_ist().date() + timedelta(days=3)).isoformat(),
                        "status": "confirmed", "semester": "odd", "days_from_start": 0,
                    }],
                },
            },
        }],
        "last_calendar_probe_ts": time.time(),
        "academic_calendar_loaded": True,
        "academic_calendar_last_refresh": time.time(),
        "academic_calendar_fetch_stats": {"requests": 0, "seconds": 0.0,
                                          "source": "local fixture"},
        "weekly_timetable": timetable,
        "weekly_timetable_source": "Synthetic E2E fixture",
        "weekly_timetable_error": None,
        "timetable_auth_expired": False,
        "timetable_diagnostics": {
            "last_fetch_time": "Synthetic local fixture", "authentication": "authenticated",
            "http_status": 200, "table_found": True, "parsed_periods": len(timetable),
            "error_category": None,
        },
        "sensory_theme": "Midnight Aurora",
        "sensory_animations": "Reduced",
        "sensory_sound": False,
        "sensory_haptics": False,
        "favourite_badges": [],
        "achievement_unlock_dates": {},
        "achievement_celebrated": [],
        "psg_portal_favourites": [],
        "psg_recent_portals": [],
        "_persistence_loaded": True,
        "_e2e_fixture_active": True,
        "_smart_holiday_probe_" + now_ist().date().isoformat(): True,
    }


def activate_from_request(st):
    """Activate a synthetic state for a validated local E2E request.

    Returns True for an already-activated session. A missing or invalid gate
    leaves the normal login flow untouched.
    """
    if st.session_state.get("_e2e_fixture_active"):
        return True
    if os.environ.get("SEMORA_E2E_FIXTURES") != "1" or not _is_loopback_request(st):
        return False
    expected = os.environ.get("SEMORA_E2E_TOKEN", "")
    if len(expected) < 32:
        return False
    supplied = st.query_params.get("semora_e2e", "")
    if not supplied or not hmac.compare_digest(str(supplied), expected):
        return False

    state_name = st.query_params.get("semora_e2e_state", "success")
    if state_name not in _ALLOWED_STATES:
        return False

    fixture = _sample_state()
    if state_name in {"empty", "failure", "loading", "today_only"}:
        fixture["dashboard_section"] = "Class Schedule"
    if state_name == "calendar_empty":
        fixture["dashboard_section"] = "Academic Calendar"
        fixture["academic_calendar_data"] = []
        fixture["academic_calendar_loaded"] = True
    elif state_name == "calendar_failure":
        fixture["dashboard_section"] = "Academic Calendar"
        fixture["academic_calendar_data"] = []
        fixture["academic_calendar_loaded"] = False
        fixture["calendar_probe_error"] = "Synthetic API failure (fixture)"
    elif state_name == "calendar_loading":
        fixture["dashboard_section"] = "Academic Calendar"
        fixture["_e2e_calendar_data"] = fixture["academic_calendar_data"]
        fixture["academic_calendar_data"] = None
    if state_name == "empty":
        fixture["weekly_timetable"] = []
        fixture["timetable_diagnostics"] = {
            "last_fetch_time": "Synthetic local fixture", "authentication": "authenticated",
            "http_status": 200, "table_found": True, "parsed_periods": 0, "error_category": None,
        }
    elif state_name == "failure":
        fixture.pop("weekly_timetable", None)
        fixture["timetable_auth_expired"] = True
        fixture["weekly_timetable_error"] = "auth_expired"
        fixture["timetable_diagnostics"] = {
            "last_fetch_time": None, "authentication": "expired", "http_status": None,
            "table_found": False, "parsed_periods": 0, "error_category": "auth_expired",
        }
    elif state_name == "today_only":
        fixture["today_classes"] = [{
            "period": 1, "start": "09:00", "end": "10:00", "course_code": "CS301",
            "subject": "Database Management Systems", "faculty": "Dr. Example", "classroom": "A-101",
        }]
        fixture.pop("weekly_timetable", None)
        fixture.pop("timetable_diagnostics", None)
        fixture["timetable_auth_expired"] = False
        fixture["weekly_timetable_error"] = None
        fixture["_timetable_force_refresh"] = False
    elif state_name == "loading":
        fixture.pop("weekly_timetable", None)
        fixture["studzone1_session"] = _FixtureSession(delay=1.5)
        fixture["dashboard_section"] = "Class Schedule"
        fixture["_smart_holiday_probe_" + date.today().isoformat()] = True

    fixture["_e2e_fixture_state"] = state_name
    st.session_state.update(fixture)
    # Remove the one-time token from the visible URL after consuming it.
    try:
        st.query_params.clear()
    except Exception:
        pass
    return True
