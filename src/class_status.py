"""Smart Class Status — pure timetable logic (no Streamlit, no network).

SEMORA's dashboard class companion. This module never fetches anything and
never invents classes: it consumes timetable entries in one canonical shape
(see ``normalize_entry``) and derives the current/next class, today's
summary, breaks, weekend and holiday states from them.

Honesty contract (see src/timetable.py for how entries are loaded):
  * ``entries is None``  -> timetable *unavailable* (missing/failed fetch).
    This is deliberately distinct from an explicitly fetched empty list.
  * ``entries == []``    -> timetable was fetched and today genuinely has
    no classes. Only then may a Saturday/Sunday become Weekend Mode, or a
    verified calendar holiday become the Holiday state.
  * A public holiday name never overrides scheduled classes: if classes
    exist today they are shown normally (a holiday does not automatically
    mean the college is closed, and classes may still be scheduled).

All "now" handling is Asia/Kolkata (IST), per spec.
"""
import random
import re
from datetime import datetime, time, timezone

try:
    from zoneinfo import ZoneInfo

    IST = ZoneInfo("Asia/Kolkata")
except Exception:  # pragma: no cover - zoneinfo fallback
    import pytz

    IST = pytz.timezone("Asia/Kolkata")


def now_ist():
    return datetime.now(IST)


# --------------------------------------------------------------------- parsing

_TIME_RE = re.compile(
    r"^\s*(\d{1,2})[:.](\d{2})(?::(\d{2}))?\s*([AaPp][Mm])?\s*$"
)

_WEEKDAYS = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}


def parse_time(value):
    """Parse a class start/end value into a ``datetime.time`` or None.

    Accepts time/datetime objects and strings like ``"09:00"``,
    ``"9:00 AM"``, ``"09:00:00"``. Anything else -> None (entry dropped).
    """
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, time):
        return value
    if value is None:
        return None
    m = _TIME_RE.match(str(value))
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2))
    second = int(m.group(3) or 0)
    ampm = (m.group(4) or "").upper()
    if ampm == "PM" and hour < 12:
        hour += 12
    elif ampm == "AM" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59 or second > 59:
        return None
    return time(hour, minute, second)


def parse_weekday(value):
    """Weekday as Mon=0..Sun=6 from an int or a day name/abbreviation."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value <= 6 else None
    key = str(value).strip().lower()
    return _WEEKDAYS.get(key)


def _first(raw, *keys):
    for key in keys:
        if key in raw and raw[key] not in (None, ""):
            return raw[key]
    return None


def _parse_period(value):
    if value is None:
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def normalize_entry(raw):
    """Normalize one raw timetable entry, or None if it is unusable.

    Canonical output keys: subject, course_code, period, start, end,
    faculty, classroom, weekday (Mon=0..Sun=6, or None when the source
    does not say which day the entry belongs to). Faculty/classroom are
    None when the source does not provide them — never invented.
    """
    if not isinstance(raw, dict):
        return None
    subject = _first(raw, "subject", "name", "title", "course_name", "courseTitle")
    code = _first(raw, "course_code", "code", "courseCode", "COURSE_CODE")
    start = parse_time(_first(raw, "start", "start_time", "from", "begin"))
    end = parse_time(_first(raw, "end", "end_time", "to", "finish"))
    if start is None or end is None or end <= start:
        return None
    if subject is None and code is None:
        return None
    return {
        "subject": str(subject).strip() if subject is not None else None,
        "course_code": str(code).strip() if code is not None else None,
        "period": _parse_period(
            _first(raw, "period", "period_no", "period_number", "hour")),
        "start": start,
        "end": end,
        "faculty": (str(_first(raw, "faculty", "teacher", "staff", "instructor")).strip()
                    or None) if _first(raw, "faculty", "teacher", "staff", "instructor") else None,
        "classroom": (str(_first(raw, "classroom", "room", "venue", "hall")).strip()
                      or None) if _first(raw, "classroom", "room", "venue", "hall") else None,
        "weekday": parse_weekday(_first(raw, "weekday", "day", "day_of_week")),
    }


def normalize_timetable(raw):
    """Normalize a fetched timetable.

    Returns None when the timetable is *unavailable* (raw is None, or no
    entry in a non-empty payload could be understood). Returns [] only
    when the payload itself was an explicitly empty fetch. Accepts a flat
    list, a ``{"classes": [...]}`` mapping, or a weekday-keyed mapping
    like ``{"Monday": [...], "Tuesday": [...]}``.
    """
    if raw is None:
        return None
    entries_raw = []
    if isinstance(raw, dict):
        for key in ("classes", "timetable", "entries", "schedule"):
            if isinstance(raw.get(key), list):
                entries_raw = list(raw[key])
                break
        else:
            for day, rows in raw.items():
                if isinstance(rows, list):
                    for row in rows:
                        if isinstance(row, dict) and parse_weekday(
                                _first(row, "weekday", "day", "day_of_week")) is None:
                            row = {**row, "weekday": day}
                        entries_raw.append(row)
    elif isinstance(raw, list):
        entries_raw = list(raw)
    else:
        return None
    if not entries_raw:
        return []
    entries = [e for e in (normalize_entry(r) for r in entries_raw) if e]
    return entries or None


def classes_for_weekday(entries, weekday):
    """Sorted classes scheduled on a weekday (Mon=0..Sun=6)."""
    if not entries:
        return []
    todays = [e for e in entries if e.get("weekday") == weekday]
    return sorted(todays, key=lambda e: (e["start"], e["end"]))


# --------------------------------------------------------------------- holidays

def _flatten_holidays(holidays):
    """Accept holiday lists, single calendars, or lists of calendars."""
    flat = []
    for h in holidays or []:
        if isinstance(h, dict) and isinstance(h.get("holidays"), list):
            flat.extend(h["holidays"])
        elif isinstance(h, dict):
            flat.append(h)
    if isinstance(holidays, dict):
        inner = holidays.get("holidays")
        if isinstance(inner, list):
            flat.extend(inner)
    return flat


def holiday_for_date(holidays, target_date):
    """Holiday name for a date from academic-calendar holiday records.

    Records look like ``{"date": "2026-08-15", "name": "..."}`` (the shape
    ``src.academic_calendar.normalize_holidays`` produces); lists of whole
    calendars (each with a ``holidays`` list) are flattened too. Dates are
    parsed with the existing calendar module's semantics so the dashboard
    agrees with the Academic Calendar tab. Returns None when `target_date`
    is not a listed holiday.
    """
    from src.academic_calendar import parse_event_date

    for h in _flatten_holidays(holidays):
        if parse_event_date(h.get("date")) == target_date:
            name = str(h.get("name") or "").strip()
            return name or "College Holiday"
    return None


# --------------------------------------------------------------------- status

def _with_datetimes(entry, today):
    start_dt = datetime.combine(today, entry["start"], tzinfo=IST)
    end_dt = datetime.combine(today, entry["end"], tzinfo=IST)
    return {**entry, "start_dt": start_dt, "end_dt": end_dt}


def _breaks(classes):
    out = []
    for prev, nxt in zip(classes, classes[1:]):
        if nxt["start_dt"] > prev["end_dt"]:
            out.append({
                "start_dt": prev["end_dt"],
                "end_dt": nxt["start_dt"],
                "minutes": int((nxt["start_dt"] - prev["end_dt"]).total_seconds() // 60),
            })
    return out


def resolve_status(entries, now=None, holiday_name=None):
    """Derive today's smart-class state. Pure: pass `now` for testing.

    `entries` is a normalized timetable (see normalize_timetable): None
    means unavailable; a list (possibly empty) means successfully fetched.
    Returns a dict whose ``kind`` is one of: unavailable, holiday, weekend,
    no_classes, current, between, before_first, after_last.
    """
    now = now or now_ist()
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    today = now.date()
    weekday = today.weekday()
    base = {
        "today": today,
        "weekday": weekday,
        "is_weekend_day": weekday >= 5,
        "holiday": holiday_name,
        "classes": [],
        "current": None,
        "next": None,
        "previous": None,
        "completed": 0,
        "remaining": 0,
        "total": 0,
        "current_break": None,
        "next_break": None,
        "seconds_to_next": None,
        "seconds_until_current_ends": None,
    }
    if entries is None:
        # Verified holiday still wins over an unavailable timetable (the
        # holiday fact comes from the public academic calendar, not the
        # class timetable); scheduled classes, if any were known, would
        # have made entries a list.
        base["kind"] = "holiday" if holiday_name else "unavailable"
        return base

    classes = [_with_datetimes(e, today) for e in classes_for_weekday(entries, weekday)]
    base["classes"] = classes
    base["total"] = len(classes)

    if not classes:
        if holiday_name:
            base["kind"] = "holiday"
        elif weekday >= 5:
            base["kind"] = "weekend"
        else:
            base["kind"] = "no_classes"
        return base

    # Classes are scheduled today: always show normal class information,
    # even on a Saturday/Sunday or a listed holiday.
    for c in classes:
        if c["end_dt"] <= now:
            base["completed"] += 1
            base["previous"] = c
        elif c["start_dt"] <= now < c["end_dt"] and base["current"] is None:
            base["current"] = c
    base["remaining"] = base["total"] - base["completed"]
    upcoming = [c for c in classes if c["start_dt"] > now]
    base["next"] = upcoming[0] if upcoming else None
    if base["next"] is not None:
        base["seconds_to_next"] = int((base["next"]["start_dt"] - now).total_seconds())
    if base["current"] is not None:
        base["seconds_until_current_ends"] = int(
            (base["current"]["end_dt"] - now).total_seconds())

    breaks = _breaks(classes)
    for b in breaks:
        if b["start_dt"] <= now < b["end_dt"]:
            base["current_break"] = b
            break
    base["next_break"] = next((b for b in breaks if b["end_dt"] > now), None)

    if base["current"] is not None:
        base["kind"] = "current"
    elif base["completed"] == 0:
        base["kind"] = "before_first"
    elif base["current_break"] is not None:
        base["kind"] = "between"
    else:
        base["kind"] = "after_last"
    return base


# ------------------------------------------------------------------ formatting

def format_countdown(seconds):
    """Human countdown: '2h 05m', '45m', '30s', 'now' for <=0/None."""
    if seconds is None:
        return "—"
    seconds = int(seconds)
    if seconds <= 0:
        return "now"
    if seconds < 60:
        return f"{seconds}s"
    total_minutes = seconds // 60
    hours, minutes = divmod(total_minutes, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m"


def format_time(value):
    """'09:00' / time object -> '9:00 AM' style display."""
    t = parse_time(value)
    if t is None:
        return "—"
    hour = t.hour % 12 or 12
    suffix = "AM" if t.hour < 12 else "PM"
    return f"{hour}:{t.minute:02d} {suffix}"


def format_time_range(entry):
    if not entry:
        return "—"
    return f"{format_time(entry.get('start'))} – {format_time(entry.get('end'))}"


# ------------------------------------------------------------------- meme engine

SATURDAY_MESSAGES = [
    "Saturday detected. Attendance anxiety temporarily disabled. 💀",
    "Weekend loading... Academic stress unloading.",
    "Bro survived another week. W W W!",
    "Saturday: the only day my timetable respects me back.",
]

SUNDAY_MESSAGES = [
    "It's Sunday. Even your assignments need a break. 😭",
    "No classes. No alarms. Just peace. 🧘",
    "Your attendance is resting. Your assignments aren't. 💀",
    "Sunday reset: recharge now, panic later.",
]

GENERAL_WEEKEND_MESSAGES = [
    "Academic weapon.exe has stopped responding.",
    "Touch grass. Your CGPA can wait five minutes. 🌱",
    "You survived another week. Achievement unlocked! 🏆",
    "Your weekend deserves a standing ovation.",
    "Sleep is also an extracurricular activity.",
    "Weekend arc unlocked. Progress saved.",
]


def weekend_messages_for_weekday(weekday):
    """Reusable message pool: day-specific lines plus general lines."""
    if weekday == 5:
        return list(SATURDAY_MESSAGES) + list(GENERAL_WEEKEND_MESSAGES)
    if weekday == 6:
        return list(SUNDAY_MESSAGES) + list(GENERAL_WEEKEND_MESSAGES)
    return list(GENERAL_WEEKEND_MESSAGES)


def pick_weekend_message(messages, last=None, seed=0):
    """Pick a message deterministically from `seed`, never repeating `last`.

    The widget stores the chosen text (and the seed) in session state, so
    ordinary Streamlit reruns keep showing the same message; only the
    shuffle button advances the seed and therefore the message.
    """
    pool = list(messages or [])
    if not pool:
        return None
    candidates = [m for m in pool if m != last] or pool
    return random.Random(seed).choice(candidates)
