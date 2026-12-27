"""Escaping and boundary tests for the shared SEMORA presentation helpers."""
import unittest

from src.ui.components import kpi_card_html, progress_bar, status_badge
from src.tabs.academicCalendarTab import event_card_html, month_view_html
from src.tabs.classScheduleTab import _weekly_board, _day_timeline_html, _week_days


class SafeMarkupTests(unittest.TestCase):
    def test_kpi_text_is_escaped(self):
        rendered = kpi_card_html('<img src=x onerror=alert(1)>', '" onmouseover="x')
        self.assertNotIn("<img", rendered)
        self.assertIn("&lt;img", rendered)
        self.assertIn("&quot; onmouseover=&quot;x", rendered)

    def test_status_badge_text_is_escaped(self):
        self.assertIn("&lt;script&gt;", status_badge("<script>alert(1)</script>"))
        self.assertNotIn("<script>", status_badge("<script>alert(1)</script>"))

    def test_progress_bar_is_clamped(self):
        self.assertIn('aria-valuenow="100.0"', progress_bar(160))
        self.assertIn('aria-valuenow="0.0"', progress_bar(-10))

    def test_academic_calendar_event_escapes_attribute_quotes(self):
        rendered = event_card_html({
            "name": '" onmouseover="alert(1)',
            "date": "2026-12-30",
            "status": "confirmed",
        })
        self.assertNotIn('title="" onmouseover=', rendered)
        self.assertIn("&quot; onmouseover=&quot;alert(1)", rendered)

    def test_month_calendar_has_accessible_day_cells_and_escaped_events(self):
        rendered = month_view_html(2026, 1, [{
            "name": '" onmouseover="alert(1)', "date": "2026-01-01",
        }])
        self.assertNotIn("<table", rendered)
        self.assertIn('class="semora-cal-weekday">Mon</div>', rendered)
        self.assertIn('aria-label="Thursday, January 01"', rendered)
        self.assertIn("&quot; onmouseover=&quot;alert(1)", rendered)

    def test_timetable_course_data_is_escaped(self):
        rendered = _weekly_board([{
            "weekday": 0, "period": 1, "start": "09:00", "end": "10:00",
            "course_code": "CS301", "subject": "<svg onload=alert(1)>",
        }])
        self.assertNotIn("<svg", rendered)
        self.assertIn("&lt;svg", rendered)


class WeeklyBoardStructureTests(unittest.TestCase):
    @staticmethod
    def sample_entries():
        return [{
            "weekday": 0, "period": 1, "start": "09:00", "end": "10:00",
            "course_code": "CS301", "subject": "Database Management Systems",
            "faculty": "Dr. Example", "classroom": "A-101",
        }]

    def test_weekday_columns_and_counts(self):
        rendered = _weekly_board(self.sample_entries())
        for name in ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]:
            self.assertIn(f'<span class="semora-weekday-name">{name}</span>', rendered)
        self.assertIn('<span class="semora-weekday-count">1</span>', rendered)
        self.assertIn('<span class="semora-weekday-count">0</span>', rendered)

    def test_empty_day_shows_zero_and_placeholder(self):
        rendered = _weekly_board(self.sample_entries())
        self.assertIn("No classes scheduled", rendered)
        self.assertIn('<span class="semora-weekday-empty-count">0</span>', rendered)

    def test_card_top_middle_bottom_structure(self):
        rendered = _weekly_board(self.sample_entries())
        self.assertIn('<div class="semora-week-card-top"><span class="semora-week-chip">CS301</span> <span class="semora-week-period-badge">Period 1</span></div>', rendered)
        self.assertIn('<div class="semora-week-card-title">Database Management Systems</div>', rendered)
        self.assertIn('<div class="semora-week-card-meta">9:00 AM', rendered)
        self.assertIn("Faculty: Dr. Example", rendered)
        self.assertIn("Room: A-101", rendered)

    def test_day_timeline_renders_selected_day_cards(self):
        rendered = _day_timeline_html(self.sample_entries(), 0)
        self.assertIn('<div class="semora-day-timeline">', rendered)
        self.assertIn('<div class="semora-week-card-top"><span class="semora-week-chip">CS301</span>', rendered)
        self.assertIn('<div class="semora-week-card-meta">9:00 AM', rendered)

    def test_week_days_includes_sunday_only_when_data_has_it(self):
        self.assertEqual(_week_days([]), list(range(6)))
        self.assertEqual(_week_days([{"weekday": 6}]), list(range(7)))


if __name__ == "__main__":
    unittest.main()
