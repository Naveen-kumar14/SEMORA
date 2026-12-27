"""ACADEMIC CALENDAR INTELLIGENCE - Streamlit tab.

Presents the PSG academic calendar (public JSON API at
https://academicschedule.psgtech.ac.in/api) in the Midnight Aurora Refined
style: a page header with live status, one compact filter toolbar, an
academic overview, the monthly calendar as the centrepiece, a chronological
agenda, a semester milestone timeline, collapsible public holidays and
duplicate-event details, plus grouped notification reminders.

Performance contract (measured with scripts/perf_audit_calendar.py and
scripts/perf_app_calendar.py):

  * calendar models are fetched at most once per monitoring interval - the
    tab and the 15-minute probe share ONE fetch path, so a page load never
    issues two back-to-back 46-request fan-outs;
  * the raw fetch is additionally memoised with st.cache_data whose TTL is
    monitor.MONITOR_INTERVAL_SECONDS (cache invalidation = the probe
    interval); the explicit Refresh Calendar action bypasses it;
  * derived data (per-date index, upcoming/past split, duplicates,
    milestones, month markup) is built once per
    (calendar content, planner, selection, day) signature and reused across
    Streamlit reruns and month navigation - notification toggles therefore
    never trigger a fetch or a re-parse.

All rendering helpers are pure functions (no Streamlit) so they can be
unit-tested without a running app.
"""
import html
import time
from datetime import date, datetime

import streamlit as st

from src import monitor, persistence
from src.announcements import detect
from src.ui.components import empty_state, section_header, status_badge
import src.academic_calendar as ac

PROGRAMMES = ["Five-year Integrated M.Sc. Software Systems"]

DEFAULT_REMINDER_RULES = {k: True for k in ac.NOTIFICATION_RULES}

# Reminder checkboxes grouped for the settings panel. Every key of
# ac.NOTIFICATION_RULES appears exactly once (asserted by the unit tests).
REMINDER_GROUPS = [
    ("Exams", ["CAT", "Laboratory", "Semester Exam", "End Semester Exam"]),
    ("Academic milestones", ["Last Working Day", "Feedback", "Reopening"]),
    ("Attendance", ["Attendance Review"]),
]

# How many rows the agenda and the milestone timeline show before the
# "showing n of m" caption. Keeps the DOM small and the page scannable.
AGENDA_LIMIT = 8
PAST_LIMIT = 12

# A milestone due within this many days is flagged "Due soon".
DUE_SOON_DAYS = 10

# Small FIFO caches for derived markup (month grid). Sized in entries, not
# bytes: one entry is a few KB of HTML.
_MONTH_HTML_CACHE_MAX = 12


# --------------------------------------------------------------- pure helpers

def _esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def month_grid(year, month):
    """Return the month as a list of weeks (lists of datetime.date/None)."""
    import calendar as _cal
    import datetime as _dt
    weeks = _cal.monthcalendar(year, month)
    out = []
    for week in weeks:
        row = []
        for d in week:
            row.append(_dt.date(year, month, d) if d else None)
        out.append(row)
    return out


def _matched_rule(name):
    """First notification rule matching an event name -> (key, label)."""
    name_l = str(name or "").lower()
    for key, label in ac.NOTIFICATION_RULES.items():
        if key.lower() in name_l:
            return key, label
    return None


def event_category(event):
    """Display category for one event (notification label when it matches)."""
    matched = _matched_rule(event.get("name"))
    if matched:
        return matched[1]
    if event.get("semester"):
        return "%s semester" % str(event["semester"]).upper()
    return "Academic event"


def _date_block(d):
    """Compact date block markup used by the agenda rows."""
    if d is None:
        return ('<div class="semora-agenda-date semora-agenda-date--none">'
                '<span class="semora-agenda-mon">—</span></div>')
    return ('<div class="semora-agenda-date">'
            '<span class="semora-agenda-mon">%s</span>'
            '<span class="semora-agenda-day">%s</span></div>'
            % (_esc(d.strftime("%b").upper()), d.day))


def _days_phrase(d, today):
    days = (d - today).days
    if days == 0:
        return "Today"
    if days == 1:
        return "Tomorrow"
    if days > 1:
        return "%d days remaining" % days
    if days == -1:
        return "1 day ago"
    return "%d days ago" % (-days)


def agenda_html(events, today=None, limit=AGENDA_LIMIT):
    """Chronological agenda rows: date block, name, category, status, days."""
    today = today or date.today()
    rows = []
    for event in (events or [])[:limit]:
        d = ac.parse_event_date(event.get("date"))
        confirmed = event.get("status") == "confirmed"
        badge = status_badge("CONFIRMED" if confirmed else "TENTATIVE",
                             "safe" if confirmed else "caution")
        days = _days_phrase(d, today) if d is not None else "Date unavailable"
        rows.append(
            '<div class="semora-agenda-row">'
            + _date_block(d)
            + '<div class="semora-agenda-body">'
            '<div class="semora-agenda-title">%s</div>'
            '<div class="semora-agenda-meta">'
            '<span class="semora-agenda-cat">%s</span>%s'
            '</div>'
            '<div class="semora-agenda-count">%s</div>'
            '</div></div>'
            % (_esc(event.get("name")), _esc(event_category(event)), badge, days)
        )
    if not rows:
        return ('<div class="semora-agenda-empty">No events in this range.</div>')
    return '<div class="semora-agenda">' + "".join(rows) + "</div>"


def agenda_caption_html(shown, total):
    """Small "showing n of m" caption under a truncated agenda list."""
    if total <= shown:
        return ""
    return ('<div class="semora-caption" style="margin-top:0.5rem;">'
            'Showing %d of %d events.</div>' % (shown, total))


def stat_card_html(label, value, sub=None):
    """Compact overview stat (not an oversized KPI card)."""
    sub_html = '<div class="semora-cal-stat-sub">%s</div>' % _esc(sub) if sub else ""
    return ('<div class="semora-cal-stat">'
            '<div class="semora-cal-stat-label">%s</div>'
            '<div class="semora-cal-stat-value">%s</div>%s</div>'
            % (_esc(label), _esc(value), sub_html))


def countdown_card_html(events, today=None):
    """Stat card for the next upcoming semester milestone ("" when none)."""
    today = today or date.today()
    upcoming = [r for r in milestone_records(events, today=today)
                if r["date"] is not None and r["date"] >= today]
    if not upcoming:
        return ""
    record = upcoming[0]
    days = (record["date"] - today).days
    value = "Today" if days == 0 else str(days)
    sub = "%s · %s" % (record["name"], record["date"].isoformat())
    return stat_card_html("Next semester milestone", value, sub)


def overview_html(view, today, month_label, month_count):
    """Four compact summary cards built from real calendar data."""
    upcoming = view.get("upcoming") or []
    next_event = upcoming[0] if upcoming else None
    upcoming_sub = ("next on " + next_event["date"]) if next_event else "nothing ahead"
    holidays = view.get("holidays") or []
    cards = [
        stat_card_html("Upcoming events", len(upcoming), upcoming_sub),
        stat_card_html("Public holidays", len(holidays),
                       "in %s" % view.get("year", "")),
        countdown_card_html(view.get("events") or [], today)
        or stat_card_html("Next semester milestone", "—", "nothing scheduled ahead"),
        stat_card_html("Events this month", month_count, month_label),
    ]
    return '<div class="semora-cal-stats">' + "".join(cards) + "</div>"


# ---------------------------------------------------------------- milestones

def _milestone_kinds(name):
    """Milestone labels matching an event name (same rules as before)."""
    n = str(name or "").lower()
    kinds = []
    if "reopening for the" in n:
        kinds.append("Semester reopening")
    if "last working day" in n:
        kinds.append("Last working day")
    if "end semester exam" in n or n.endswith("semester exam"):
        kinds.append("End semester exam")
    if "feedback" in n:
        kinds.append("Feedback deadline")
    if "laboratory exam" in n or "lab exam" in n:
        kinds.append("Lab exam")
    if "cat" in n and "exam" in n:
        kinds.append("CAT exam")
    return kinds


def milestone_items(events):
    """Sorted set of milestone labels derived from the planner events."""
    names = set()
    for e in events or []:
        names.update(_milestone_kinds(e.get("name")))
    return sorted(names)


def milestone_status(d, event, today=None):
    """Semantic status for one milestone occurrence.

    Returns (label, kind) where kind is safe|caution|critical|new|muted.

    The planner exposes no completion flag, so completion is only claimed
    when a *confirmed* source date has passed. A past date whose event is
    still tentative (date derived locally, never confirmed) is flagged
    "Overdue" instead, and an undated milestone is never shown as done.
    """
    today = today or date.today()
    if d is None:
        return "Unavailable", "muted"
    confirmed = (event or {}).get("status") == "confirmed"
    days = (d - today).days
    if days < 0:
        return ("Completed", "safe") if confirmed else ("Overdue", "critical")
    if days <= DUE_SOON_DAYS:
        return "Due soon", "caution"
    return "Upcoming", "new"


def milestone_records(events, today=None):
    """One record per milestone, chronologically ordered.

    Each record: {"name", "date", "status", "kind", "event"}. When a
    milestone occurs several times the soonest upcoming occurrence wins,
    otherwise the most recent past one.
    """
    today = today or date.today()
    best = {}
    for e in events or []:
        d = ac.parse_event_date(e.get("date"))
        for kind in _milestone_kinds(e.get("name")):
            current = best.get(kind)
            if current is None:
                best[kind] = {"name": kind, "date": d, "event": e}
                continue
            cur_date = current["date"]
            if cur_date is None:
                best[kind] = {"name": kind, "date": d, "event": e}
            elif d is None:
                continue
            elif (d >= today) and (cur_date < today or d < cur_date):
                best[kind] = {"name": kind, "date": d, "event": e}
            elif (d < today) and (cur_date >= today or d > cur_date):
                best[kind] = {"name": kind, "date": d, "event": e}
    records = list(best.values())
    for record in records:
        label, kind = milestone_status(record["date"], record["event"], today)
        record["status"], record["kind"] = label, kind
    records.sort(key=lambda r: (r["date"] is None,
                                r["date"] or date.max))
    return records


def milestones_html(records):
    """Compact horizontal/vertical timeline of semester milestones."""
    if not records:
        return ""
    items = []
    for record in records:
        if record["date"] is not None:
            when = record["date"].strftime("%d %b %Y")
            source = record["event"].get("name") or ""
        else:
            when = "Date unavailable"
            source = record["event"].get("name") if record.get("event") else ""
        related = ('<div class="semora-timeline-meta">%s</div>' % _esc(source)) if source else ""
        items.append(
            '<div class="semora-timeline-item semora-timeline-item--%s">'
            '<div class="semora-timeline-head">'
            '<span class="semora-timeline-dot" aria-hidden="true"></span>'
            '<span class="semora-timeline-title">%s</span>'
            '%s</div>'
            '<div class="semora-timeline-when">%s</div>%s</div>'
            % (record["kind"], _esc(record["name"]),
               status_badge(record["status"].upper(), record["kind"]),
               _esc(when), related)
        )
    return '<div class="semora-timeline">' + "".join(items) + "</div>"


# ------------------------------------------------------ holidays / duplicates

def _pretty_date(iso_value):
    d = ac.parse_event_date(iso_value)
    if d is None:
        return _esc(iso_value)
    return _esc(d.strftime("%d %b %Y"))


def holidays_html(holidays):
    """Chronological, compact public-holiday rows."""
    if not holidays:
        return '<div class="semora-caption">No public holidays in this calendar.</div>'
    rows = []
    for h in sorted(holidays or [], key=lambda r: str(r.get("date") or "")):
        rows.append(
            '<div class="semora-holiday-row">'
            '<span class="semora-holiday-date">%s</span>'
            '<span class="semora-holiday-name">%s</span></div>'
            % (_pretty_date(h.get("date")), _esc(h.get("name")))
        )
    return '<div class="semora-holiday-list">' + "".join(rows) + "</div>"


def duplicate_details(events):
    """(name, date) pairs appearing more than once, with occurrence counts.

    Read-only: the source data is never modified or de-duplicated here.
    """
    counts = {}
    order = []
    for e in events or []:
        key = (e.get("name"), e.get("date"))
        if key not in counts:
            counts[key] = 0
            order.append(key)
        counts[key] += 1
    return [{"name": name, "date": date_value, "count": counts[(name, date_value)]}
            for name, date_value in order if counts[(name, date_value)] > 1]


def duplicate_summary_html(count):
    """One-line warning instead of a wall of duplicate event names."""
    noun = "event" if count == 1 else "events"
    return ('<div class="semora-dup-summary" role="status">'
            '<span class="semora-dup-icon" aria-hidden="true">⚠</span>'
            '<span><b>%d duplicate %s</b> detected across planner sources.</span>'
            '</div>' % (count, noun))


def duplicate_details_html(details):
    rows = []
    for item in details:
        rows.append(
            '<div class="semora-dup-row">'
            '<span class="semora-dup-name">%s</span>'
            '<span class="semora-dup-meta">%s · %d occurrences</span></div>'
            % (_esc(item["name"]), _pretty_date(item["date"]), item["count"])
        )
    return '<div class="semora-dup-list">' + "".join(rows) + "</div>"


# ----------------------------------------------------------- notifications

def notifications_html(notifs, today=None):
    """Compact rows for the active reminder list."""
    today = today or date.today()
    rows = []
    for n in notifs or []:
        rows.append(
            '<div class="semora-notif-row">'
            '<span class="semora-notif-dot" aria-hidden="true"></span>'
            '<span class="semora-notif-body"><b>%s</b> · %s</span>'
            '<span class="semora-notif-days">%s</span></div>'
            % (_esc(n.get("name")), _esc(n.get("label")),
               _esc(_days_phrase(ac.parse_event_date(n.get("date")) or today, today)))
        )
    if not rows:
        return ""
    return '<div class="semora-notif-list">' + "".join(rows) + "</div>"


# ------------------------------------------------------------ monthly calendar

def month_view_html(year, month, events, by_date=None, today=None, selected=None):
    """Accessible monthly calendar rendered as responsive day cells (no table).

    by_date: optional prebuilt {date: [event]} index (the cached view model)
    so month navigation never re-parses every event date.
    """
    if by_date is None:
        by_date = {}
        for event in events or []:
            event_date = ac.parse_event_date(event.get("date"))
            if event_date is not None:
                by_date.setdefault(event_date, []).append(event)

    today = today or date.today()
    cells = []
    for week in month_grid(year, month):
        for day in week:
            if day is None:
                cells.append('<div class="semora-cal-cell semora-cal-cell--empty" '
                             'aria-hidden="true"></div>')
                continue
            events_for_day = by_date.get(day, [])
            upcoming_day = day >= today
            dots = []
            for event in events_for_day[:3]:
                tone = "" if upcoming_day else " semora-cal-dot--past"
                dots.append('<span class="semora-cal-dot%s" title="%s" aria-hidden="true"></span>'
                            % (tone, _esc(event.get("name"))))
            if len(events_for_day) > 3:
                dots.append('<span class="semora-cal-more" aria-hidden="true">+%d</span>'
                            % (len(events_for_day) - 3))
            classes = ["semora-cal-cell"]
            if not upcoming_day:
                classes.append("semora-cal-cell--past")
            else:
                classes.append("semora-cal-cell--future")
            if day == today:
                classes.append("semora-cal-cell--today")
            if (selected is not None and day == selected) or (
                    selected is None and day == today):
                classes.append("semora-cal-cell--selected")
            aria = day.strftime("%A, %B %d")
            events_note = ""
            if events_for_day:
                events_note = (
                    '<span class="semora-sr-only">, %d event%s: %s</span>' % (
                        len(events_for_day),
                        "" if len(events_for_day) == 1 else "s",
                        _esc(", ".join(str(e.get("name") or "") for e in events_for_day[:3]))))
            today_label = '<span class="semora-cal-today">Today</span>' if day == today else ""
            cells.append(
                '<div class="%s" aria-label="%s" data-events="%d">'
                '<span class="semora-cal-day">%d</span>%s%s'
                '<div class="semora-cal-dots">%s</div></div>'
                % (" ".join(classes), _esc(aria), len(events_for_day),
                   day.day, today_label, events_note, "".join(dots))
            )
    headings = "".join(
        f'<div class="semora-cal-weekday">{name}</div>'
        for name in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    )
    legend = (
        '<div class="semora-cal-legend">'
        '<span class="semora-legend-item"><span class="semora-cal-dot"></span>Upcoming</span>'
        '<span class="semora-legend-item"><span class="semora-cal-dot semora-cal-dot--past"></span>Past</span>'
        '<span class="semora-legend-item"><span class="semora-cal-key semora-cal-key--today"></span>Today</span>'
        '<span class="semora-legend-item"><span class="semora-cal-key semora-cal-key--selected"></span>Selected</span>'
        '</div>')
    return ('<div class="semora-cal-grid">' + headings + "".join(cells) + "</div>" + legend)


def month_heading_html(year, month):
    """Month and year heading for the calendar panel."""
    label = date(year, month, 1).strftime("%B %Y")
    return ('<div class="semora-cal-month">%s</div>' % _esc(label))


def event_card_html(event, today=None):
    """Compact event card (HTML string) - used for the past-events list."""
    today = today or date.today()
    if event.get("status") != "confirmed":
        badge = status_badge("TENTATIVE", "caution")
    else:
        badge = status_badge("CONFIRMED", "safe")
    name = _esc(event.get("name"))
    dstr = _esc(event.get("date") or "-")
    info = []
    if event.get("days_from_start") is not None:
        info.append("day %s from semester start" % event["days_from_start"])
    if event.get("semester"):
        info.append(str(event["semester"]).upper() + " semester")
    body = " ".join(info) if info else "no date"
    cls = "semora-cal-event"
    event_date = ac.parse_event_date(event.get("date"))
    if event_date is not None and event_date >= today:
        cls += " semora-cal-event-upcoming"
    return (
        '<div class="%s" style="margin:0.4rem 0;">'
        '<div style="font-weight:700;">%s</div>'
        '<div class="semora-caption">%s &middot; %s</div>'
        '<div>%s</div>'
        '</div>' % (cls, name, dstr, body, badge)
    )


# ------------------------------------------------------------------ data flow

def build_view(cal, planner, today=None):
    """Derived calendar model for one selection (pure, no Streamlit).

    Everything the page needs that is expensive to recompute: the per-date
    index, the upcoming/past split, holidays, duplicate detection across
    planner sources and the milestone timeline.
    """
    today = today or date.today()
    events = list(planner.get("events") or [])
    by_date = {}
    upcoming, past = [], []
    for e in events:
        d = ac.parse_event_date(e.get("date"))
        if d is None:
            continue
        by_date.setdefault(d, []).append(e)
        (upcoming if d >= today else past).append(e)
    upcoming.sort(key=lambda e: (e.get("date") or ""))
    past.sort(key=lambda e: (e.get("date") or ""))

    all_events = []
    for p in (cal.get("planners") or {}).values():
        all_events.extend(p.get("events") or [])

    return {
        "year": cal.get("year"),
        "events": events,
        "by_date": by_date,
        "upcoming": upcoming,
        "past": past,
        "holidays": list(cal.get("holidays") or []),
        "duplicates": ac.find_duplicate_events(all_events),
        "duplicate_details": duplicate_details(all_events),
        "milestones": milestone_records(events, today=today),
    }


def view_signature(cal, planner, programme=None, year=None, semester=None, today=None):
    """Stable cache key: calendar content + planner + selection + day."""
    today = today or date.today()
    return (ac.calendar_hash(cal), str(planner.get("id")), str(programme),
            str(year), str(semester), today.isoformat())


def view_for(cal, planner, programme=None, year=None, semester=None, today=None):
    """Cached view model - rebuilt only when the inputs actually change."""
    today = today or date.today()
    try:
        signature = view_signature(cal, planner, programme, year, semester, today)
    except Exception:
        signature = None
    cached = st.session_state.get("_calendar_view_cache")
    if signature is not None and cached is not None and cached.get("key") == signature:
        return cached["value"]
    value = build_view(cal, planner, today)
    value["signature"] = signature
    if signature is not None:
        st.session_state["_calendar_view_cache"] = {"key": signature, "value": value}
    return value


def month_html_for(view, year, month, today, selected=None):
    """Month markup cache - switching months never re-parses the events."""
    key = (view.get("signature"), year, month, today.isoformat(),
           selected.isoformat() if selected else None)
    store = st.session_state.setdefault("_calendar_month_html_cache", {})
    hit = store.get(key)
    if hit is None:
        if len(store) >= _MONTH_HTML_CACHE_MAX:
            store.pop(next(iter(store)))  # FIFO eviction
        hit = month_view_html(year, month, view.get("events") or [],
                              by_date=view.get("by_date"),
                              today=today, selected=selected)
        store[key] = hit
    return hit


@st.cache_data(ttl=monitor.MONITOR_INTERVAL_SECONDS, show_spinner=False, max_entries=4)
def _fetch_calendars_cached(refresh_token=0):
    """TTL-memoised network fetch, shared across sessions.

    The TTL equals the monitoring interval, so the cache expires in step
    with the scheduled probe (a probe therefore still sees fresh data).
    refresh_token is part of the cache key: the explicit Refresh Calendar
    action passes a unique token and always performs a real fetch.
    """
    stats = {}
    calendars = ac.fetch_all_calendars(stats=stats)
    return {"calendars": calendars, "stats": stats}


def _load_calendars(refresh_token=0):
    """The single network path used by both the tab and the monitoring probe."""
    st.session_state["_calendar_fetch_attempted"] = True
    started = time.perf_counter()
    if st.session_state.get("_e2e_fixture_active"):
        # Token-gated local fixture runs must never reach the real API.
        if st.session_state.get("_e2e_fixture_state") == "calendar_loading":
            time.sleep(1.2)  # let the loading spinner be observed by Playwright
        st.session_state["academic_calendar_fetch_stats"] = {
            "requests": 0, "seconds": 0.0, "source": "local fixture"}
        st.session_state["academic_calendar_last_refresh"] = time.time()
        fixture_data = (st.session_state.get("academic_calendar_data")
                        or st.session_state.get("_e2e_calendar_data") or [])
        st.session_state["academic_calendar_data"] = fixture_data
        return fixture_data
    try:
        payload = _fetch_calendars_cached(refresh_token)
    except Exception as exc:
        st.session_state["calendar_probe_error"] = str(exc)
        st.session_state["academic_calendar_fetch_stats"] = {
            "requests": None,
            "seconds": round(time.perf_counter() - started, 3),
            "error": str(exc)}
        return None
    st.session_state.pop("calendar_probe_error", None)
    st.session_state["academic_calendar_data"] = payload["calendars"]
    st.session_state["academic_calendar_fetch_stats"] = payload["stats"]
    st.session_state["academic_calendar_last_refresh"] = time.time()
    st.session_state["academic_calendar_loaded"] = True
    return payload["calendars"]


def fetch_calendar_data(force=False):
    """Return the calendar models, fetching only when they are actually missing."""
    cached = st.session_state.get("academic_calendar_data")
    attempted = st.session_state.pop("_calendar_fetch_attempted", False)
    if not force and cached is not None:
        return cached
    if attempted and not force:
        # The monitoring probe already fetched (or failed) during this run:
        # never issue a second back-to-back fan-out of ~46 requests.
        return st.session_state.get("academic_calendar_data") or []
    return _load_calendars(refresh_token=0) or []


def probe_calendar(force=False):
    """Periodic check: compare fresh calendar hashes against announcements."""
    now = time.time()
    if not force and not monitor.should_probe(st.session_state.get("last_calendar_probe_ts"), now):
        return
    st.session_state["last_calendar_probe_ts"] = now
    existing = st.session_state.setdefault("announcements", [])
    fresh = _load_calendars(refresh_token=0)
    if fresh is None:
        return  # transport failure already recorded as calendar_probe_error
    known = [a for a in existing if a.get("category") == "AcademicCalendar"]
    for cal in fresh:
        year = cal["year"]
        rows = [[str(year), ac.calendar_hash(cal)]]
        title = "Academic calendar %s (%s-%s)" % (year, year, year + 1)
        ann, kind = detect(known, "AcademicCalendar", title, rows, important=False)
        if ann is not None and kind in ("new", "updated"):
            if persistence.persist_announcement(ann):
                existing.insert(0, ann)


@st.fragment(run_every=monitor.MONITOR_INTERVAL_SECONDS)
def calendar_monitoring_fragment():
    if monitor.should_probe(st.session_state.get("last_calendar_probe_ts")):
        probe_calendar(force=True)


def _reminder_rules():
    rules = st.session_state.get("calendar_reminder_rules") or DEFAULT_REMINDER_RULES
    return dict(rules)


def _set_reminder_rules(rules):
    st.session_state["calendar_reminder_rules"] = rules


def refresh_calendars():
    """Explicit Refresh Calendar action: bypass the TTL cache, keep the page up."""
    st.session_state.pop("_calendar_month_html_cache", None)
    st.session_state.pop("_calendar_view_cache", None)
    return _load_calendars(refresh_token=time.time_ns())


def fetch_stats_html():
    """Last-refreshed read-out for the page header (honest about its source)."""
    stats = st.session_state.get("academic_calendar_fetch_stats") or {}
    refreshed = st.session_state.get("academic_calendar_last_refresh")
    parts = []
    if refreshed:
        parts.append("Last refreshed " +
                     datetime.fromtimestamp(refreshed).strftime("%H:%M:%S"))
    if stats.get("requests"):
        parts.append("%d API requests · %.1fs" % (stats["requests"],
                                                  float(stats.get("seconds") or 0)))
    elif stats.get("source"):
        parts.append(str(stats["source"]))
    if stats.get("error"):
        parts.append("last attempt failed")
    return " · ".join(parts) if parts else "Not fetched yet"


def availability_status():
    """(label, kind) for the data-availability chip in the header."""
    if st.session_state.get("calendar_probe_error") and not (
            st.session_state.get("academic_calendar_data")):
        return "Unavailable", "critical"
    if st.session_state.get("calendar_probe_error"):
        return "Stale · refresh failed", "caution"
    if st.session_state.get("academic_calendar_data"):
        return "Available", "safe"
    return "Loading", "muted"


def header_meta_html(programme, year, semester, planner_name):
    """Compact meta strip: programme, academic year, semester, planner."""
    status_label, status_kind = availability_status()
    chips = [
        ("Programme", str(programme)),
        ("Academic year", str(year)),
        ("Semester", str(semester or "Any")),
        ("Planner", str(planner_name or "-")),
    ]
    markup = "".join(
        '<span class="semora-chip"><span class="semora-chip-label">%s</span>'
        '<span class="semora-chip-value">%s</span></span>'
        % (_esc(label), _esc(value)) for label, value in chips)
    markup += ('<span class="semora-chip semora-chip--status">%s</span>'
               % status_badge(status_label.upper(), status_kind))
    return ('<div class="semora-cal-meta">'
            '<div class="semora-cal-meta-chips">%s</div>'
            '<div class="semora-caption semora-cal-meta-refresh">%s</div>'
            '</div>' % (markup, _esc(fetch_stats_html())))


# ------------------------------------------------------------------ tab UI

def _planner_label(candidate):
    return "%s - %s" % (candidate["calendar"]["year"], candidate["planner"]["name"])


def _preset_values(cals):
    """Widget values as they will be after the toolbar is created.

    Used to paint the page header (and to lay the toolbar out) before the
    widgets exist. Reads the same session-state keys with the same defaults
    the widgets use, so the pre-read and the live values always agree.
    """
    years = sorted({c["year"] for c in cals})
    programme = st.session_state.get("academic_calendar_programme", PROGRAMMES[0])
    if programme not in PROGRAMMES:
        programme = PROGRAMMES[0]
    year = st.session_state.get("academic_calendar_year",
                                years[0] if years else None)
    if years and year not in years:
        year = years[0]
    semester_label = st.session_state.get("academic_calendar_semester", "Any")
    if semester_label not in ("Any", "Odd", "Even"):
        semester_label = "Any"
    semester = None if semester_label == "Any" else str(semester_label).lower()
    choice = st.session_state.get("academic_calendar_ambiguous_choice")
    return {"years": years, "programme": programme, "year": year,
            "semester_label": semester_label, "semester": semester,
            "choice": choice}


def resolve_selection(cals, programme, year, semester, choice=None):
    """Programme/year/semester/planner selection (unchanged rules).

    Returns (selection, ambiguous, candidates). When several MSc planners
    match, ``choice`` (the planner toolbar control, defaulting to the first
    option exactly like the widget does) picks one.
    """
    selection, ambiguous = ac.select_calendar(cals, programme=programme,
                                              semester=semester, year=year)
    candidates = []
    if ambiguous:
        candidates = ac.find_programme_planners(cals, programme=programme,
                                                semester=semester)
        if choice is None and candidates:
            choice = _planner_label(candidates[0])
        matched = [c for c in candidates if _planner_label(c) == choice]
        if matched:
            selection = matched[0]
        elif candidates:
            # Stale stored choice (filters changed): fall back to the first
            # candidate, exactly like a widget value outside its options.
            selection = candidates[0]
    return selection, ambiguous, candidates


def academicCalendarTab():
    section_header(
        "Academic Calendar",
        "Your academic year, events and important milestones in one place.")

    # The monitoring probe and the tab share one fetch path; only announce a
    # loading state when a real network round-trip is about to happen.
    needs_fetch = (st.session_state.get("academic_calendar_data") is None
                   and not st.session_state.get("_calendar_fetch_attempted"))
    if needs_fetch:
        with st.spinner("Loading the academic calendar from the PSG planner API…"):
            calendar_monitoring_fragment()
            cals = fetch_calendar_data()
    else:
        calendar_monitoring_fragment()
        cals = fetch_calendar_data()
    if not cals:
        error = st.session_state.get("calendar_probe_error")
        if error:
            st.warning("Couldn't reach the academic calendar API - " + error)
        elif st.session_state.get("academic_calendar_loaded"):
            st.info("The academic calendar API responded but returned no calendars.")
        else:
            st.info("Loading the academic calendar. If this stays empty, retry below.")
        if st.button("Retry academic calendar", type="primary",
                     key="academic_calendar_retry"):
            st.session_state["academic_calendar_data"] = None
            st.session_state.pop("calendar_probe_error", None)
            st.session_state.pop("_calendar_fetch_attempted", None)
            st.rerun()
        if error or not st.session_state.get("academic_calendar_loaded"):
            empty_state("Academic calendar unavailable",
                        "The PSG academic calendar API did not return calendar data.")
        else:
            empty_state("No academic calendars",
                        "The PSG academic calendar API returned an empty calendar list.")
        return

    # ---- page header: selection summary, status and actions -------------
    preset = _preset_values(cals)
    preset_selection, preset_ambiguous, preset_candidates = resolve_selection(
        cals, preset["programme"], preset["year"], preset["semester"],
        preset["choice"])
    preset_planner = preset_selection["planner"].get("name") if preset_selection else "-"

    st.markdown(header_meta_html(preset["programme"], preset["year"],
                                 preset["semester_label"], preset_planner),
                unsafe_allow_html=True)
    refresh_col, link_col = st.columns([1, 1])
    with refresh_col:
        if st.button("Refresh Calendar", key="academic_calendar_refresh",
                     icon=":material/refresh:", width="stretch",
                     help="Re-fetch the calendar from the PSG planner API now."):
            with st.spinner("Refreshing the academic calendar…"):
                refresh_calendars()
            st.rerun()
    with link_col:
        st.link_button("Open official calendar API ↗",
                       "https://academicschedule.psgtech.ac.in/api",
                       icon=":material/open_in_new:", width="stretch")

    # ---- compact filter toolbar ----------------------------------------
    widths = [2.1, 0.9, 1.4, 1.8] if preset_ambiguous else [2.1, 0.9, 1.4]
    toolbar = st.columns(widths)
    with toolbar[0]:
        programme = st.selectbox("Programme", PROGRAMMES,
                                key="academic_calendar_programme")
    with toolbar[1]:
        year = (st.selectbox("Academic year", preset["years"],
                             key="academic_calendar_year")
                if preset["years"] else None)
    with toolbar[2]:
        sem_choice = st.radio("Semester", ["Any", "Odd", "Even"],
                              key="academic_calendar_semester", horizontal=True)
    choice = None
    if preset_ambiguous and len(toolbar) > 3:
        with toolbar[3]:
            choice = st.selectbox("Planner", [_planner_label(c) for c in preset_candidates],
                                  key="academic_calendar_ambiguous_choice",
                                  help="Several MSc calendars match your filters.")
    semester = None if sem_choice == "Any" else str(sem_choice).lower()

    selection, ambiguous, candidates = resolve_selection(
        cals, programme, year, semester, choice)
    if ambiguous and choice is None:
        # Layout was decided before the widgets existed - keep the prompt.
        options = [_planner_label(c) for c in candidates]
        choice = st.radio("Multiple MSc calendars match - pick one", options,
                          key="academic_calendar_ambiguous_choice")
        selection, ambiguous, candidates = resolve_selection(
            cals, programme, year, semester, choice)

    if selection is None:
        cands = ac.find_programme_planners(cals, programme=programme)
        if cands:
            empty_state("Selection needed",
                        "Several MSc calendars match. Choose one from the prompt above.")
        else:
            empty_state("No MSc calendar found",
                        "No ALL MSc calendar matched this programme/semester/year.")
        return

    cal = selection["calendar"]
    planner = selection["planner"]
    today = date.today()
    view = view_for(cal, planner, programme=programme, year=year,
                    semester=semester, today=today)
    events = view["events"]
    holidays = view["holidays"]

    # ---- duplicate-events disclosure ------------------------------------
    if view["duplicates"]:
        st.markdown(duplicate_summary_html(len(view["duplicates"])),
                    unsafe_allow_html=True)
        with st.expander("Duplicate event details (%d)" % len(view["duplicates"])):
            st.markdown(duplicate_details_html(view["duplicate_details"]),
                        unsafe_allow_html=True)
            st.caption("Duplicates are reported, never removed: every planner "
                       "keeps its original entries.")

    # ---- month navigation (behaviour unchanged: today's month + delta) --
    m_year = cal["year"]
    m_month = date.today().month

    cal_col, agenda_col = st.columns([7, 5])
    with cal_col:
        heading_col, nav_col = st.columns([3, 1.4])
        # Buttons run first (same order as the original code) so the heading,
        # grid and overview below all describe the month this run displays.
        with nav_col:
            # Stacked full-width buttons: at tablet widths a side-by-side
            # pair truncates the labels, which must never happen.
            if st.button("Previous", key="academic_calendar_prev_month",
                         icon=":material/chevron_left:", width="stretch",
                         help="Previous month"):
                m_month -= 1
                if m_month == 0:
                    m_month = 12
                    m_year -= 1
            if st.button("Next", key="academic_calendar_next_month",
                         icon=":material/chevron_right:", width="stretch",
                         help="Next month"):
                m_month += 1
                if m_month > 12:
                    m_month = 1
                    m_year += 1
        with heading_col:
            st.markdown(month_heading_html(m_year, m_month), unsafe_allow_html=True)
            selected = st.date_input(
                "Selected date", value=date.today(),
                key="academic_calendar_focus_date", label_visibility="collapsed",
                help="Date to highlight inside the monthly calendar.")
        st.markdown(month_html_for(view, m_year, m_month, today, selected),
                    unsafe_allow_html=True)

    with agenda_col:
        month_label = date(m_year, m_month, 1).strftime("%B %Y")
        month_count = sum(len(evs) for d, evs in view["by_date"].items()
                          if d.year == m_year and d.month == m_month)
        st.markdown(overview_html(view, today, month_label, month_count),
                    unsafe_allow_html=True)
        st.markdown('<div class="semora-panel-title">Upcoming events</div>',
                    unsafe_allow_html=True)
        st.markdown(agenda_html(view["upcoming"], today), unsafe_allow_html=True)
        caption = agenda_caption_html(min(len(view["upcoming"]), AGENDA_LIMIT),
                                      len(view["upcoming"]))
        if caption:
            st.markdown(caption, unsafe_allow_html=True)
        if view["past"]:
            with st.expander("Past events (%d)" % len(view["past"])):
                for e in view["past"][-PAST_LIMIT:]:
                    st.markdown(event_card_html(e, today), unsafe_allow_html=True)

    # ---- semester milestones --------------------------------------------
    st.markdown('<div class="semora-panel-title">Semester milestones</div>',
                unsafe_allow_html=True)
    st.markdown(milestones_html(view["milestones"]), unsafe_allow_html=True)

    # ---- public holidays -------------------------------------------------
    with st.expander("Public holidays (%d)" % len(holidays)):
        st.markdown(holidays_html(holidays), unsafe_allow_html=True)

    # ---- smart notifications (settings first so the rules are current) ---
    st.markdown('<div class="semora-panel-title">Smart notifications</div>',
                unsafe_allow_html=True)
    rules = _reminder_rules()
    with st.expander("Notification reminders"):
        grouped = set()
        for group, keys in REMINDER_GROUPS:
            st.markdown('<div class="semora-rem-group">%s</div>' % _esc(group),
                        unsafe_allow_html=True)
            cols = st.columns(len(keys))
            for col, key in zip(cols, keys):
                with col:
                    rules[key] = st.checkbox(
                        "Remind me about " + ac.NOTIFICATION_RULES[key],
                        value=rules.get(key, True),
                        key="academic_calendar_reminder_" + key.lower().replace(" ", "_"),
                    )
                grouped.add(key)
        for key in ac.NOTIFICATION_RULES:  # never drop a rule if groups drift
            if key not in grouped:
                rules[key] = st.checkbox(
                    "Remind me about " + ac.NOTIFICATION_RULES[key],
                    value=rules.get(key, True),
                    key="academic_calendar_reminder_" + key.lower().replace(" ", "_"),
                )
        _set_reminder_rules(rules)
        enabled = sum(1 for v in rules.values() if v)
        st.caption("%d of %d reminders enabled." % (enabled, len(ac.NOTIFICATION_RULES)))

    notifs = ac.upcoming_notifications(events, today=today,
                                       rules=_reminder_rules())
    notif_html = notifications_html(notifs, today=today)
    if notif_html:
        st.markdown(notif_html, unsafe_allow_html=True)
    else:
        st.markdown('<div class="semora-caption">No upcoming reminders match '
                    'the enabled rules.</div>', unsafe_allow_html=True)
