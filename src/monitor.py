"""Timetable monitoring (Stage D).

While the app is running and the student's Studzone session is valid,
checks run at most once per MONITOR_INTERVAL_SECONDS (15 min), never in
parallel (single-threaded fragment + session guard), and failures —
including session expiry — are captured, not fatal.

Honesty boundary: Streamlit has no background execution when the browser
is closed, and we never store passwords for re-authentication. Checks
therefore happen only during an active signed-in session (on load and
every 15 minutes via a run_every fragment). True out-of-session
monitoring would need an external scheduler + secure reauth, which does
not exist here and is documented as such in the UI.
"""
import time

from src.announcements import detect

MONITOR_INTERVAL_SECONDS = 15 * 60

# category -> (title, important)
CATEGORIES = {
    "CAT": ("📅 CAT timetable available", False),
    "Semester": ("🎓 Semester exam schedule updated", True),
}


def should_probe(last_probe_ts, now=None, interval=MONITOR_INTERVAL_SECONDS):
    if not last_probe_ts:
        return True
    return (now or time.time()) - float(last_probe_ts) >= interval


def run_checks(fetchers, existing, record_fn=None):
    """Run fetchers {category: callable()->rows}; return (new_announcements, errors).

    record_fn(ann) -> bool persists + dedupes in storage; returning False
    suppresses session duplicates. Fetcher exceptions (expired session,
    portal down) land in errors — never raised.
    """
    new_announcements = []
    errors = {}
    known = list(existing or [])
    for category, fetch in fetchers.items():
        title, important = CATEGORIES.get(category, (category, False))
        try:
            rows = fetch()
        except Exception as e:  # expired session / portal failure
            errors[category] = str(e)
            continue
        ann, kind = detect(known, category, title, rows, important=important)
        if ann is None:
            continue
        if record_fn is not None and not record_fn(ann):
            continue  # already stored (previous session) — no re-notify
        known.insert(0, ann)
        new_announcements.append(ann)
    return new_announcements, errors
