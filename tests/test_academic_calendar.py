"""Mocked academic-calendar API tests - no network.

A FakeSession serves the JSON payloads the public API at
https://academicschedule.psgtech.ac.in/api exposes:
  GET /api/calendar/            -> index
  GET /api/calendar/{year}       -> year payload
  GET /api/calendar/{year}/planner/{id} -> planner with activities
"""
import unittest


class Resp:
    def __init__(self, json_data=None, status_code=200):
        self._json = json_data
        self.status_code = status_code

    def json(self):
        return self._json


class FakeSession:
    def __init__(self, routes=None):
        self.routes = routes or {}
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(url)
        path = url.replace("https://academicschedule.psgtech.ac.in", "")
        for key, data in self.routes.items():
            if path == key:
                return Resp(data)
        return Resp(None, status_code=404)


INDEX = [
    {"year": 2026,
     "holidays": [{"date": "2026-08-14T18:30:00.000Z", "name": "Independence Day"}],
     "planner": [
         {"id": 32, "name": "3rd & 4th Year BE/BTech, 1st & 2nd Year ME/MTech/MCA, All BSc and All MSc",
          "startDate": "2026-06-28T18:30:00.000Z", "lastDate": "2026-10-25T18:30:00.000Z",
          "totalWorkingDays": 79, "calendarYear": 2026, "isPublished": True},
         {"id": 39, "name": "First Year BE / BTech (Reg & SW)",
          "startDate": "2026-08-23T18:30:00.000Z", "lastDate": "2026-12-27T18:30:00.000Z",
          "totalWorkingDays": 83, "calendarYear": 2026, "isPublished": True},
     ]},
]

YEAR_2026 = {
    "year": 2026,
    "holidays": [{"date": "2026-08-14T18:30:00.000Z", "name": "Independence Day"}],
    "planner": [
        {"id": 32, "name": "3rd & 4th Year BE/BTech, 1st & 2nd Year ME/MTech/MCA, All BSc and All MSc",
         "startDate": "2026-06-28T18:30:00.000Z", "lastDate": "2026-10-25T18:30:00.000Z",
         "totalWorkingDays": 79, "calendarYear": 2026, "isPublished": True},
        {"id": 39, "name": "First Year BE / BTech (Reg & SW)",
         "startDate": "2026-08-23T18:30:00.000Z", "lastDate": "2026-12-27T18:30:00.000Z",
         "totalWorkingDays": 83, "calendarYear": 2026, "isPublished": True},
    ],
}

PLANNER_32 = {
    "id": 32,
    "name": "3rd & 4th Year BE/BTech, 1st & 2nd Year ME/MTech/MCA, All BSc and All MSc",
    "startDate": "2026-06-28T18:30:00.000Z", "lastDate": "2026-10-25T18:30:00.000Z",
    "totalWorkingDays": 79, "calendarYear": 2026, "isPublished": True,
    "activities": [
        {"id": 572, "name": "Reopening for the Odd Semester of the Academic Year 2026-27",
         "type": "RELATIVE", "relativeDays": 0, "relativeDate": None,
         "date": "2026-06-28T18:30:00.000Z", "order": 0, "plannerId": 32,
         "relativeToStart": 0},
        {"id": 568, "name": "CA 1 for ALL BSc, MSc & 2nd Year ME/MTech, MCA",
         "type": "RELATIVE", "relativeDays": 2, "relativeDate": None,
         "date": "2026-08-18T18:30:00.000Z", "order": 3, "plannerId": 32,
         "relativeToStart": 37},
        {"id": 788, "name": "Final Laboratory Exam", "type": "ABSOLUTE",
         "relativeDays": None, "relativeDate": "2026-04-07T18:30:00.000Z",
         "date": None, "order": 14, "plannerId": 32},
    ],
    "calendar": {"year": 2026, "holidays": []},
    "remainingDays": 0,
}

PLANNER_39 = {
    "id": 39, "name": "First Year BE / BTech (Reg & SW)",
    "startDate": "2026-08-23T18:30:00.000Z", "lastDate": "2026-12-27T18:30:00.000Z",
    "totalWorkingDays": 83, "calendarYear": 2026, "isPublished": True, "activities": [],
}


def make_session():
    return FakeSession({
        "/api/calendar/": INDEX,
        "/api/calendar/2026": YEAR_2026,
        "/api/calendar/2026/planner/32": PLANNER_32,
        "/api/calendar/2026/planner/39": PLANNER_39,
    })


class AcademicCalendarDiscoveryTests(unittest.TestCase):
    def test_fetch_all_calendars_builds_model(self):
        from src import academic_calendar as ac
        cals = ac.fetch_all_calendars(make_session())
        self.assertEqual(len(cals), 1)
        cal = cals[0]
        self.assertEqual(cal["year"], 2026)
        self.assertEqual(len(cal["holidays"]), 1)
        # BE-only planner is present in the model but never selected
        self.assertIn("39", cal["planners"])
        self.assertIn("32", cal["planners"])
        # holidays normalized to date/name
        self.assertEqual(cal["holidays"][0]["name"], "Independence Day")

    def test_planner_events_parsed(self):
        from src import academic_calendar as ac
        cals = ac.fetch_all_calendars(make_session())
        p = cals[0]["planners"]["32"]
        names = [e["name"] for e in p["events"]]
        self.assertIn("Reopening for the Odd Semester of the Academic Year 2026-27", names)
        self.assertIn("CA 1 for ALL BSc, MSc & 2nd Year ME/MTech, MCA", names)
        # ABSOLUTE activity resolved via relativeDate
        lab = [e for e in p["events"] if e["name"] == "Final Laboratory Exam"][0]
        self.assertEqual(lab["date"], "2026-04-07")
        self.assertEqual(lab["status"], "confirmed")
        # RELATIVE activity kept its source date
        ca1 = [e for e in p["events"] if e["name"].startswith("CA 1")][0]
        self.assertEqual(ca1["date"], "2026-08-18")
        # semester resolved from the reopening activity
        self.assertEqual(p["semester"], "odd")
        for e in p["events"]:
            self.assertEqual(e["status"], "confirmed")

    def test_msce_selection_not_be(self):
        from src import academic_calendar as ac
        cals = ac.fetch_all_calendars(make_session())
        sel, ambiguous = ac.select_calendar(cals)
        self.assertFalse(ambiguous)
        self.assertEqual(sel["planner"]["id"], 32)
        self.assertTrue(ac.is_msce_planner(sel["planner"]["name"]))
        # BE-only planner must not be selected even if it is the only one
        be_only = [{"year": 2026, "holidays": [], "planners": {"39": cals[0]["planners"]["39"]}}]
        sel2, amb2 = ac.select_calendar(be_only)
        self.assertIsNone(sel2)
        self.assertFalse(amb2)

    def test_odd_even_filter(self):
        from src import academic_calendar as ac
        cals = ac.fetch_all_calendars(make_session())
        sel, amb = ac.select_calendar(cals, semester="odd")
        self.assertEqual(sel["planner"]["id"], 32)
        sel_even, amb_even = ac.select_calendar(cals, semester="even")
        self.assertIsNone(sel_even)
        self.assertFalse(amb_even)

    def test_compare_calendars_update_detection(self):
        from src import academic_calendar as ac
        cals = ac.fetch_all_calendars(make_session())
        fresh = ac.fetch_all_calendars(make_session())
        # revise one event date in the fresh copy
        p = fresh[0]["planners"]["32"]
        for e in p["events"]:
            if e["name"].startswith("CA 1"):
                e["date"] = "2026-08-19"
        cmp = ac.compare_calendars(cals[0], fresh[0])
        self.assertEqual(cmp["planner_status"]["32"], "updated")
        self.assertEqual(cmp["planner_status"]["39"], "unchanged")
        changed = [c for c in cmp["event_changes"] if c["action"] == "changed"]
        self.assertEqual(len(changed), 1)
        self.assertTrue(changed[0]["event"]["name"].startswith("CA 1"))
        # identical calendars -> all unchanged
        cmp2 = ac.compare_calendars(cals[0], cals[0])
        self.assertFalse(cmp2["calendar_hash_changed"])
        self.assertTrue(all(v == "unchanged" for v in cmp2["planner_status"].values()))

    def test_find_duplicate_events(self):
        from src import academic_calendar as ac
        ev1 = {"name": "CAT 1", "date": "2027-01-05"}
        ev2 = {"name": "CAT 1", "date": "2027-01-05"}
        ev3 = {"name": "Other", "date": "2027-01-06"}
        dups = ac.find_duplicate_events([ev1, ev2, ev3])
        self.assertEqual(dups, [("CAT 1", "2027-01-05")])

    def test_upcoming_notifications(self):
        from src import academic_calendar as ac
        from datetime import date
        today = date(2026, 12, 27)
        events = [
            {"name": "Reopening for the EVEN Semester of the Academic Year 2026-27",
             "date": "2026-12-06", "status": "confirmed"},
            {"name": "Final Laboratory Exam", "date": "2027-01-05", "status": "confirmed"},
            {"name": "Last Working Day", "date": "2027-01-10", "status": "confirmed"},
            {"name": "Intermediate Feedback 1", "date": "2027-01-07", "status": "confirmed"},
        ]
        notifs = ac.upcoming_notifications(events, today=today)
        labels = sorted(n["label"] for n in notifs)
        self.assertIn("Lab exam", labels)
        self.assertIn("Last working day", labels)
        self.assertIn("Feedback deadline", labels)
        self.assertNotIn("Semester reopening", labels)
        # rule disabled -> no notification
        rules = {k: False for k in ac.NOTIFICATION_RULES}
        rules["Laboratory"] = True
        notifs2 = ac.upcoming_notifications(events, today=today, rules=rules)
        self.assertEqual([n["label"] for n in notifs2], ["Lab exam"])

    def test_calendar_hash_stable(self):
        from src import academic_calendar as ac
        cals = ac.fetch_all_calendars(make_session())
        h1 = ac.calendar_hash(cals[0])
        h2 = ac.calendar_hash(ac.fetch_all_calendars(make_session())[0])
        self.assertEqual(h1, h2)

    def test_tentative_status_for_derived_dates(self):
        from src import academic_calendar as ac
        planner = {"id": 1, "name": "ALL MSc", "startDate": "2026-06-28T18:30:00.000Z",
                   "lastDate": "2026-10-25T18:30:00.000Z",
                   "totalWorkingDays": 79, "calendarYear": 2026, "isPublished": True,
                   "activities": [
                       {"id": 1, "name": "Mystery Event", "type": "RELATIVE",
                        "relativeDays": 5, "relativeDate": None, "date": None,
                        "order": 0, "plannerId": 1, "relativeToStart": None},
                   ]}
        p = ac.build_planner(planner)
        ev = p["events"][0]
        # no source date -> tentative even though a computed date is attached
        self.assertEqual(ev["status"], "tentative")
        self.assertIsNotNone(ev["date"])
        # source date -> confirmed
        planner2 = {"id": 1, "name": "ALL MSc", "startDate": "2026-06-28T18:30:00.000Z",
                     "lastDate": "2026-10-25T18:30:00.000Z",
                     "totalWorkingDays": 79, "calendarYear": 2026, "isPublished": True,
                     "activities": [
                         {"id": 2, "name": "Known Event", "type": "RELATIVE",
                          "relativeDays": 5, "relativeDate": None,
                          "date": "2026-07-10T18:30:00.000Z", "order": 0,
                          "plannerId": 1, "relativeToStart": None},
                     ]}
        ev2 = ac.build_planner(planner2)["events"][0]
        self.assertEqual(ev2["status"], "confirmed")

    def test_month_grid_and_month_view_no_table(self):
        from src.tabs import academicCalendarTab as tab
        weeks = tab.month_grid(2026, 1)
        flat = [d for w in weeks for d in w if d is not None]
        self.assertEqual(len(flat), 31)
        self.assertEqual(flat[0].day, 1)
        self.assertEqual(flat[-1].day, 31)
        html_out = tab.month_view_html(2026, 1, [])
        self.assertNotIn("<table", html_out)
        self.assertIn("div", html_out)


class AcademicCalendarViewModelTests(unittest.TestCase):
    """Redesigned tab: derived view model, milestones, agenda, caching."""

    TODAY = None  # set per-test via datetime.date for determinism

    def _today(self):
        from datetime import date
        return date(2026, 12, 27)

    def _planner(self):
        return {
            "id": 32, "name": "ALL MSc", "semester": "odd",
            "events": [
                {"name": "Reopening for the Odd Semester of the Academic Year 2026-27",
                 "date": "2026-12-20", "status": "confirmed", "semester": "odd"},
                {"name": "Intermediate Feedback 1", "date": "2027-01-24",
                 "status": "confirmed", "semester": "odd"},
                {"name": "Mystery derived event", "date": "2026-12-01",
                 "status": "tentative", "semester": "odd"},
                {"name": "Undated event", "date": None,
                 "status": "tentative", "semester": "odd"},
            ],
        }

    def _cal(self, planner=None):
        planner = planner or self._planner()
        other = {"id": 39, "name": "First Year BE", "semester": "odd",
                 "events": [dict(planner["events"][1])]}  # duplicate across planners
        return {"year": 2026,
                "holidays": [{"date": "2027-01-26", "name": "Republic Day"},
                             {"date": "2026-12-25", "name": "Christmas"}],
                "planners": {"32": planner, "39": other}}

    def test_build_view_splits_upcoming_and_past(self):
        from src.tabs import academicCalendarTab as tab
        planner = self._planner()
        view = tab.build_view(self._cal(planner), planner, today=self._today())
        self.assertEqual([e["name"] for e in view["upcoming"]],
                         ["Intermediate Feedback 1"])
        self.assertEqual(len(view["past"]), 2)  # undated event excluded
        from datetime import date
        self.assertIn(date(2027, 1, 24), view["by_date"])
        self.assertEqual(len(view["holidays"]), 2)
        # duplicate detection spans planner sources without mutating them
        self.assertEqual(view["duplicates"], [("Intermediate Feedback 1", "2027-01-24")])
        self.assertEqual(view["duplicate_details"][0]["count"], 2)

    def test_milestone_status_semantics(self):
        from src.tabs import academicCalendarTab as tab
        from datetime import date, timedelta
        today = self._today()
        confirmed_past = {"status": "confirmed"}
        tentative_past = {"status": "tentative"}
        self.assertEqual(tab.milestone_status(today - timedelta(days=1), confirmed_past, today),
                         ("Completed", "safe"))
        self.assertEqual(tab.milestone_status(today - timedelta(days=1), tentative_past, today),
                         ("Overdue", "critical"))
        self.assertEqual(tab.milestone_status(today, tentative_past, today),
                         ("Due soon", "caution"))
        self.assertEqual(tab.milestone_status(today + timedelta(days=5), tentative_past, today),
                         ("Due soon", "caution"))
        self.assertEqual(tab.milestone_status(today + timedelta(days=30), tentative_past, today),
                         ("Upcoming", "new"))
        self.assertEqual(tab.milestone_status(None, tentative_past, today),
                         ("Unavailable", "muted"))
        self.assertIsInstance(date, type)

    def test_milestone_records_chronological_with_status(self):
        from src.tabs import academicCalendarTab as tab
        planner = self._planner()
        records = tab.milestone_records(planner["events"] + [
            {"name": "Attendance Review 1", "date": "2027-01-28", "status": "confirmed"},
        ], today=self._today())
        names = [r["name"] for r in records]
        self.assertIn("Semester reopening", names)
        self.assertIn("Feedback deadline", names)
        reopening = records[names.index("Semester reopening")]
        self.assertEqual(reopening["status"], "Completed")
        html_out = tab.milestones_html(records)
        self.assertIn("semora-timeline", html_out)
        self.assertIn("COMPLETED", html_out)

    def test_reminder_groups_cover_every_rule_once(self):
        from src.tabs import academicCalendarTab as tab
        from src import academic_calendar as ac
        grouped = [k for _group, keys in tab.REMINDER_GROUPS for k in keys]
        self.assertEqual(sorted(grouped), sorted(ac.NOTIFICATION_RULES.keys()))
        self.assertEqual(len(grouped), len(set(grouped)))

    def test_agenda_html_date_block_category_and_days(self):
        from src.tabs import academicCalendarTab as tab
        out = tab.agenda_html([{
            "name": "Intermediate <b>Feedback</b> 1", "date": "2027-01-24",
            "status": "confirmed", "semester": "odd",
        }], today=self._today())
        self.assertIn('class="semora-agenda-date"', out)
        self.assertIn("JAN", out)
        self.assertIn("24", out)
        self.assertIn("Feedback deadline", out)
        self.assertIn("28 days remaining", out)
        self.assertIn("CONFIRMED", out)
        self.assertNotIn("<b>Feedback</b>", out.replace("&lt;b&gt;", ""))

    def test_duplicate_summary_pluralisation(self):
        from src.tabs import academicCalendarTab as tab
        self.assertIn("1 duplicate event", tab.duplicate_summary_html(1))
        self.assertIn("12 duplicate events", tab.duplicate_summary_html(12))

    def test_holidays_html_is_chronological(self):
        from src.tabs import academicCalendarTab as tab
        out = tab.holidays_html([
            {"date": "2027-01-26", "name": "Republic Day"},
            {"date": "2026-12-25", "name": "Christmas"},
        ])
        self.assertLess(out.index("Christmas"), out.index("Republic Day"))

    def test_month_view_today_selected_and_past_dots(self):
        from src.tabs import academicCalendarTab as tab
        from datetime import date
        events = (
            [{"name": "Past event", "date": "2026-01-10", "status": "confirmed"}]
            + [{"name": "Event %d" % i, "date": "2026-01-20", "status": "confirmed"}
               for i in range(4)]
        )
        out = tab.month_view_html(2026, 1, events, today=date(2026, 1, 15),
                                  selected=date(2026, 1, 20))
        self.assertIn("semora-cal-cell--today", out)
        self.assertIn("semora-cal-cell--selected", out)
        self.assertIn("semora-cal-dot--past", out)
        self.assertIn("+1", out)  # 4 events on one day -> capped dots + count
        self.assertIn("semora-cal-legend", out)

    def test_overview_html_has_four_compact_stats(self):
        from src.tabs import academicCalendarTab as tab
        planner = self._planner()
        view = tab.build_view(self._cal(planner), planner, today=self._today())
        out = tab.overview_html(view, self._today(), "December 2026", 2)
        self.assertEqual(out.count("semora-cal-stat-label"), 4)
        self.assertIn("Upcoming events", out)
        self.assertIn("Public holidays", out)
        self.assertIn("Next semester milestone", out)
        self.assertIn("Events this month", out)

    def test_fetch_all_calendars_reports_stats(self):
        from src import academic_calendar as ac
        stats = {}
        cals = ac.fetch_all_calendars(make_session(), stats=stats)
        self.assertEqual(len(cals), 1)
        # 1 index + 1 year + 2 planner details
        self.assertEqual(stats["requests"], 4)
        self.assertEqual(stats["years"], 1)
        self.assertGreaterEqual(stats["seconds"], 0)

    def test_fetch_calendar_data_reuses_session_state(self):
        import streamlit as st
        from unittest import mock
        from src.tabs import academicCalendarTab as tab
        sentinel = [{"year": 2026, "holidays": [], "planners": {}}]
        st.session_state["academic_calendar_data"] = sentinel
        st.session_state.pop("_calendar_fetch_attempted", None)
        with mock.patch.object(tab.ac, "fetch_all_calendars",
                               side_effect=AssertionError("network must not be called")):
            self.assertIs(tab.fetch_calendar_data(), sentinel)
        st.session_state["academic_calendar_data"] = None

    def test_cached_fetch_memoises_by_refresh_token(self):
        import time as _time
        from unittest import mock
        from src.tabs import academicCalendarTab as tab
        calls = {"n": 0}

        def fake_fetch(session=None, stats=None):
            calls["n"] += 1
            if stats is not None:
                stats.update({"requests": 3, "seconds": 0.01, "years": 0})
            return []

        tab._fetch_calendars_cached.clear()
        token = _time.time_ns()
        with mock.patch.object(tab.ac, "fetch_all_calendars", side_effect=fake_fetch):
            tab._fetch_calendars_cached(token)
            tab._fetch_calendars_cached(token)
            self.assertEqual(calls["n"], 1)
            tab._fetch_calendars_cached(token + 1)  # explicit refresh bypasses
            self.assertEqual(calls["n"], 2)
        tab._fetch_calendars_cached.clear()


if __name__ == "__main__":
    unittest.main()
