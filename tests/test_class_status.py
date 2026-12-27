"""Smart Class Status tests — spec Section 9 validation matrix.

Pure-logic tests (injected IST datetimes, no network, no Streamlit
runtime needed): weekday current/between/after-last, weekend with and
without scheduled classes, verified holiday, missing vs empty timetable,
plus the meme engine and the session timetable loader.

Run:  python -m unittest discover -s tests -v
"""
import unittest
from datetime import datetime

from src import class_status as cs
from src.timetable import load_class_timetable, today_holiday

# 2026-01-01 is a Thursday, so: 5=Mon, 10=Sat, 11=Sun.
MON, SAT, SUN = 5, 10, 11


def at(day, hh, mm=0):
    return datetime(2026, 1, day, hh, mm, tzinfo=cs.IST)


def entry(subject="Computer Networks", code="CS101", period=1,
          start="09:00 AM", end="10:00 AM", day="Monday", **kw):
    raw = {"subject": subject, "course_code": code, "period": period,
           "start": start, "end": end, "day": day}
    raw.update(kw)
    return raw


MONDAY = [
    entry(),
    entry(subject="Mathematics", code="MA101", period=2,
          start="11:00 AM", end="12:00 PM"),
]
WEEK = MONDAY + [
    entry(subject="Weekend Subject", code="WK101", period=1,
          start="09:00 AM", end="10:00 AM", day="Saturday"),
    entry(subject="Sunday Subject", code="SU101", period=1,
          start="09:00 AM", end="10:00 AM", day="Sunday"),
]


def norm(raw):
    out = cs.normalize_timetable(raw)
    assert out is not None
    return out


class WeekdayClassTests(unittest.TestCase):
    def test_current_class(self):
        st = cs.resolve_status(norm(MONDAY), at(MON, 9, 30))
        self.assertEqual(st["kind"], "current")
        self.assertEqual(st["current"]["subject"], "Computer Networks")
        self.assertEqual(st["current"]["course_code"], "CS101")
        self.assertEqual(st["current"]["period"], 1)
        self.assertEqual(st["next"]["subject"], "Mathematics")
        self.assertEqual((st["total"], st["completed"], st["remaining"]), (2, 0, 2))
        self.assertEqual(st["seconds_until_current_ends"], 1800)
        self.assertEqual(st["seconds_to_next"], 5400)

    def test_between_classes_is_a_break(self):
        st = cs.resolve_status(norm(MONDAY), at(MON, 10, 30))
        self.assertEqual(st["kind"], "between")
        self.assertIsNone(st["current"])
        self.assertEqual(st["next"]["subject"], "Mathematics")
        self.assertIsNotNone(st["current_break"])
        self.assertEqual(st["current_break"]["minutes"], 60)
        self.assertEqual(st["seconds_to_next"], 1800)
        self.assertEqual((st["completed"], st["remaining"]), (1, 1))

    def test_before_first_class(self):
        st = cs.resolve_status(norm(MONDAY), at(MON, 8, 0))
        self.assertEqual(st["kind"], "before_first")
        self.assertEqual(st["next"]["period"], 1)
        self.assertEqual(st["seconds_to_next"], 3600)

    def test_after_last_class(self):
        st = cs.resolve_status(norm(MONDAY), at(MON, 12, 30))
        self.assertEqual(st["kind"], "after_last")
        self.assertEqual((st["completed"], st["remaining"]), (2, 0))
        self.assertIsNone(st["next"])
        self.assertIsNone(st["next_break"])

    def test_next_break_after_current_class(self):
        st = cs.resolve_status(norm(MONDAY), at(MON, 9, 30))
        self.assertIsNone(st["current_break"])
        self.assertIsNotNone(st["next_break"])
        self.assertEqual(st["next_break"]["minutes"], 60)


class WeekendTests(unittest.TestCase):
    def test_saturday_with_classes_shows_normal_info(self):
        st = cs.resolve_status(norm(WEEK), at(SAT, 9, 30))
        self.assertEqual(st["kind"], "current")
        self.assertEqual(st["current"]["subject"], "Weekend Subject")
        self.assertTrue(st["is_weekend_day"])

    def test_saturday_without_classes_is_weekend_mode(self):
        st = cs.resolve_status(norm(MONDAY), at(SAT, 9, 30))
        self.assertEqual(st["kind"], "weekend")

    def test_sunday_with_classes_shows_normal_info(self):
        st = cs.resolve_status(norm(WEEK), at(SUN, 9, 30))
        self.assertEqual(st["kind"], "current")
        self.assertEqual(st["current"]["subject"], "Sunday Subject")

    def test_sunday_without_classes_is_weekend_mode(self):
        st = cs.resolve_status(norm(MONDAY), at(SUN, 9, 30))
        self.assertEqual(st["kind"], "weekend")


class HolidayAndMissingDataTests(unittest.TestCase):
    def test_holiday_does_not_hide_scheduled_classes(self):
        # Today is Monday with scheduled classes: a listed holiday must
        # NOT hide them (a holiday is not assumed to mean closed).
        st = cs.resolve_status(norm(MONDAY), at(MON, 9, 30),
                               holiday_name="Independence Day")
        self.assertEqual(st["kind"], "current")

    def test_verified_holiday_on_class_free_day(self):
        # Entries fetched, but none scheduled today (use a Tuesday date:
        # 2026-01-06) + verified holiday name.
        st = cs.resolve_status(norm(MONDAY), at(6, 9, 30),
                               holiday_name="Independence Day")
        self.assertEqual(st["kind"], "holiday")
        self.assertEqual(st["holiday"], "Independence Day")

    def test_holiday_lookup_from_calendar_records(self):
        holidays = [{"date": "2026-01-06", "name": "Pongal"}]
        self.assertEqual(
            cs.holiday_for_date(holidays, at(6, 9).date()), "Pongal")
        self.assertIsNone(cs.holiday_for_date(holidays, at(5, 9).date()))
        calendars = [{"year": 2026, "holidays": holidays, "planners": {}}]
        self.assertEqual(
            cs.holiday_for_date(calendars, at(6, 9).date()), "Pongal")

    def test_missing_timetable_is_unavailable_not_weekend(self):
        for day in (MON, SAT, SUN):
            st = cs.resolve_status(None, at(day, 9, 30))
            self.assertEqual(st["kind"], "unavailable", day)

    def test_fetched_empty_timetable_is_not_unavailable(self):
        st = cs.resolve_status([], at(MON, 9, 30))
        self.assertEqual(st["kind"], "no_classes")
        st = cs.resolve_status([], at(SAT, 9, 30))
        self.assertEqual(st["kind"], "weekend")

    def test_all_invalid_payload_is_unavailable(self):
        self.assertIsNone(cs.normalize_timetable([{"nonsense": 1}]))
        self.assertIsNone(cs.normalize_timetable(None))
        self.assertEqual(cs.normalize_timetable([]), [])


class NormalizeTests(unittest.TestCase):
    def test_time_and_day_parsing(self):
        e = cs.normalize_entry(entry(start="9:00 AM", end="09:55",
                                     day="tue", faculty="Dr. X",
                                     classroom="R-12"))
        self.assertEqual((e["start"].hour, e["end"].hour), (9, 9))
        self.assertEqual(e["weekday"], 1)
        self.assertEqual(e["faculty"], "Dr. X")
        self.assertEqual(e["classroom"], "R-12")

    def test_invalid_entries_dropped(self):
        self.assertIsNone(cs.normalize_entry(
            entry(start="10:00 AM", end="09:00 AM")))  # end <= start
        self.assertIsNone(cs.normalize_entry({"subject": "X"}))  # no times
        self.assertIsNone(cs.normalize_entry("not-a-dict"))

    def test_weekday_keyed_mapping(self):
        out = cs.normalize_timetable({"Wednesday": [entry(day=None)]})
        # entry() sets day=None explicitly; weekday stamped from key.
        self.assertEqual(out[0]["weekday"], 2)

    def test_countdown_and_time_formatting(self):
        self.assertEqual(cs.format_countdown(7500), "2h 05m")
        self.assertEqual(cs.format_countdown(2700), "45m")
        self.assertEqual(cs.format_countdown(30), "30s")
        self.assertEqual(cs.format_countdown(0), "now")
        self.assertEqual(cs.format_time_range(norm(MONDAY)[0]),
                         "9:00 AM – 10:00 AM")


class LoaderTests(unittest.TestCase):
    def test_no_session_is_auth_expired(self):
        entries, failure = load_class_timetable({})
        self.assertIsNone(entries)
        self.assertEqual(failure, "auth_expired")

    def test_signed_in_without_timetable_is_unavailable(self):
        entries, failure = load_class_timetable(
            {"studzone1_session": object()})
        self.assertIsNone(entries)
        self.assertEqual(failure, "unavailable")

    def test_explicit_auth_flag(self):
        entries, failure = load_class_timetable(
            {"timetable_auth_expired": True, "studzone1_session": object()})
        self.assertEqual(failure, "auth_expired")

    def test_weekly_timetable_from_session(self):
        entries, failure = load_class_timetable(
            {"weekly_timetable": MONDAY, "studzone1_session": object()})
        self.assertIsNone(failure)
        self.assertEqual(len(entries), 2)

    def test_fetched_empty_timetable_stays_empty(self):
        entries, failure = load_class_timetable(
            {"weekly_timetable": [], "studzone1_session": object()})
        self.assertEqual((entries, failure), ([], None))

    def test_cached_holiday_lookup(self):
        ss = {"academic_calendar_data": [
            {"year": 2026, "holidays": [{"date": "2026-01-06", "name": "Pongal"}]}]}
        self.assertEqual(today_holiday(ss, today=at(6, 9).date()), "Pongal")
        self.assertIsNone(today_holiday(ss, today=at(5, 9).date()))


class MemeEngineTests(unittest.TestCase):
    def test_spec_examples_present(self):
        self.assertIn("Saturday detected. Attendance anxiety temporarily disabled. 💀",
                      cs.SATURDAY_MESSAGES)
        self.assertIn("No classes. No alarms. Just peace. 🧘", cs.SUNDAY_MESSAGES)
        self.assertIn("Academic weapon.exe has stopped responding.",
                      cs.GENERAL_WEEKEND_MESSAGES)

    def test_pools_are_day_aware(self):
        sat = cs.weekend_messages_for_weekday(5)
        sun = cs.weekend_messages_for_weekday(6)
        self.assertIn(cs.SATURDAY_MESSAGES[0], sat)
        self.assertNotIn(cs.SATURDAY_MESSAGES[0], sun)
        self.assertIn(cs.SUNDAY_MESSAGES[0], sun)
        self.assertIn(cs.GENERAL_WEEKEND_MESSAGES[0], sat)

    def test_pick_never_repeats_last_and_is_deterministic(self):
        pool = cs.weekend_messages_for_weekday(5)
        for seed in range(20):
            pick = cs.pick_weekend_message(pool, last=pool[0], seed=seed)
            self.assertNotEqual(pick, pool[0])
            self.assertEqual(pick, cs.pick_weekend_message(pool, last=pool[0], seed=seed))


class WidgetHtmlTests(unittest.TestCase):
    def test_current_class_card_shows_all_fields(self):
        from src.ui.smart_class import class_status_html
        raw = [entry(faculty="Dr. X", classroom="R-12")]
        st = cs.resolve_status(norm(raw), at(MON, 9, 30))
        html = class_status_html(st)
        for text in ("LIVE NOW", "Computer Networks", "CS101", "Period 1",
                     "Dr. X", "R-12", "Ends in 30m", "10:00 AM"):
            self.assertIn(text, html)

    def test_weekend_and_holiday_and_unavailable_cards(self):
        from src.ui.smart_class import holiday_html, unavailable_html, weekend_html
        st = cs.resolve_status(norm(MONDAY), at(SAT, 9, 30))
        html = weekend_html(st, "Saturday detected. Attendance anxiety temporarily disabled. 💀")
        self.assertIn("WEEKEND MODE", html)
        self.assertIn("anxiety temporarily disabled", html)

        st = cs.resolve_status([], at(6, 9, 30), holiday_name="Pongal")
        self.assertIn("Pongal", holiday_html(st))

        self.assertIn("Sign-in needed", unavailable_html("auth_expired"))
        self.assertIn("unavailable", unavailable_html("unavailable").lower())


if __name__ == "__main__":
    unittest.main()
