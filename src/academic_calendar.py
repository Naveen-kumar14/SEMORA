"""ACADEMIC CALENDAR INTELLIGENCE - core discovery, selection and diff logic.

The PSG College of Technology runs a JS-rendered "College Yearly Planner"
single-page app. Its data is exposed through a public JSON API on the same
origin (discovered by inspecting the React bundle for endpoint route
definitions):

    GET /api/calendar/            -> list of year records (year, holidays, planners)
    GET /api/calendar/{year}       -> {year, holidays, planner: [...]}
    GET /api/calendar/{year}/planner/{id} -> one planner (with activities + calendar)

The app never requires login for these endpoints, so no auth is bypassed.

Model notes (from the live API):
  planner: {id, name, startDate, lastDate, totalWorkingDays, calendarYear,
            isPublished, activities?}
  activity: {id, name, type: "RELATIVE"|"ABSOLUTE", relativeDays, relativeDate,
             date, order, plannerId, relativeToStart?}
  A RELATIVE activity is anchored to the planner start (relativeDays /
  relativeToStart); an ABSOLUTE activity carries a concrete date
  (relativeDate or date). Every activity also carries an already-computed
  "date" whenever the API could resolve it.

This module is transport-agnostic: tests inject a fake session, so no
network is needed. Streamlit glue lives in src/tabs/academicCalendarTab.py.
"""
import hashlib
import json
import re
import time
from datetime import date, datetime, timedelta, timezone

SITE_URL = "https://academicschedule.psgtech.ac.in"
API_BASE = SITE_URL + "/api"

# Reopening lines look like "Reopening for the EVEN Semester of the
# Academic Year 2026-27".
_REOPEN_RE = re.compile(r"Reopening for the (EVEN|ODD) Semester", re.IGNORECASE)
# Generic semester markers in planner names: "... - EVEN Semester".
_SEM_RE = re.compile(r"\b(EVEN|ODD)\b", re.IGNORECASE)
# Rule keys (substring of activity names) -> notification label.
NOTIFICATION_RULES = {
    "CAT": "CAT exam",
    "Attendance Review": "Attendance review",
    "Last Working Day": "Last working day",
    "Laboratory": "Lab exam",
    "Semester Exam": "Semester exam",
    "End Semester Exam": "Semester exam",
    "Feedback": "Feedback deadline",
    "Reopening": "Semester reopening",
}


# --------------------------------------------------------------------- utils

def _parse_dt(value):
    if not value:
        return None
    v = str(value).strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def parse_event_date(value):
    """Parse an ISO datetime/ date-ish value into a datetime.date."""
    dt = _parse_dt(value)
    return dt.date() if dt else None


def _iso(d):
    return d.isoformat() if d else None


def _tokens(name):
    return set(t.upper() for t in re.findall(r"[A-Za-z]+", str(name or "")))


def is_msce_planner(name):
    """True when the planner name mentions MSc (e.g. 'All BSc and All MSc')."""
    return "MSC" in _tokens(name)


def is_be_only_planner(name):
    t = _tokens(name)
    return bool(t & {"BE", "BT", "BTECH"})


def _reopening_semester(name):
    m = _REOPEN_RE.search(str(name or ""))
    if m:
        return m.group(1).lower()
    return None


def planner_semester(planner):
    """Resolve the odd/even semester a planner belongs to.

    Prefers the planner name ("... - EVEN Semester") and falls back to the
    "Reopening for the ... Semester" activity.
    """
    name = str(planner.get("name") or "")
    m = _SEM_RE.search(name)
    if m:
        return m.group(1).lower()
    for a in planner.get("activities") or []:
        sem = _reopening_semester(a.get("name") or "")
        if sem:
            return sem
    return None


def _advance_working_days(start, count, holidays):
    """Step forward from start, counting Mon-Fri non-holiday days."""
    d = start
    remaining = int(count)
    while remaining > 0:
        d = d + timedelta(days=1)
        if d.weekday() >= 5 or d in holidays:
            continue
        remaining -= 1
    return d


# ------------------------------------------------------------------ fetching

def _session(session):
    if session is not None:
        return session
    from src.pagerequests import make_session
    return make_session()


def _get(session, path):
    try:
        resp = session.get(API_BASE + path, timeout=12)
    except TypeError:
        # Small compatibility for fake/test sessions without timeout support.
        resp = session.get(API_BASE + path)
    if resp.status_code not in (200, 204, 302):
        raise Exception("HTTP %s for %s" % (resp.status_code, API_BASE + path))
    try:
        return resp.json()
    except Exception:
        raise Exception("Non-JSON response for %s" % (API_BASE + path))


def fetch_calendar_index(session=None):
    """List of year records: [{year, holidays, planner: [...]}]."""
    return _get(_session(session), "/calendar/")


def fetch_year(year, session=None):
    """{year, holidays, planner: [...]} for one year."""
    return _get(_session(session), "/calendar/%s" % year)


def fetch_planner(year, planner_id, session=None):
    """One planner with its activities (plus calendar + remainingDays)."""
    return _get(_session(session), "/calendar/%s/planner/%s" % (year, planner_id))


# --------------------------------------------------------------- event model

def build_event(activity, planner, semester=None):
    """Build one event record from a raw activity + planner context.

    The event preserves the source date when the API resolved one; a
    RELATIVE activity without a resolved date is computed from
    relativeToStart/relativeDays using working days (weekends excluded).
    Status is "confirmed" only when a source date exists; otherwise the
    event is marked "tentative".
    """
    name = str(activity.get("name") or "").strip()
    if semester is None:
        semester = planner_semester(planner) if planner else None
    start = parse_event_date(planner.get("startDate")) if planner else None
    source = activity.get("date") or activity.get("relativeDate")
    d = parse_event_date(source)
    if d is None:
        rts = activity.get("relativeToStart")
        if rts is not None and start is not None:
            d = _advance_working_days(start, int(rts), set())
    if d is None and start is not None:
        n = activity.get("relativeDays")
        if n is not None:
            d = _advance_working_days(start, int(n), set())
    days_from_start = None
    if d is not None and start is not None:
        days_from_start = (d - start).days
    return {
        "id": str(activity.get("id") if activity.get("id") is not None else ""),
        "name": name,
        "type": activity.get("type"),
        "date": _iso(d),
        "start": _iso(d),
        "end": _iso(d),
        "days_from_start": days_from_start,
        "calculated_date": _iso(d),
        "days_remaining": None,
        "status": "confirmed" if parse_event_date(source) is not None else "tentative",
        "semester": semester,
        "order": activity.get("order") if activity.get("order") is not None else 0,
    }


def build_planner(planner_raw, holidays=None):
    """Normalize a raw planner payload into the SEMORA model."""
    holidays = holidays or set()
    sem = planner_semester(planner_raw)
    events = []
    for a in planner_raw.get("activities") or []:
        ev = build_event(a, planner_raw, semester=sem)
        if ev["status"] == "tentative" and ev["date"] is None:
            # try re-derivation using working-day stepping with holidays
            start = parse_event_date(planner_raw.get("startDate"))
            if start is not None and a.get("relativeToStart") is not None:
                ev["date"] = _iso(_advance_working_days(start, int(a["relativeToStart"]), holidays))
                ev["start"] = ev["end"] = ev["calculated_date"] = ev["date"]
                ev["days_from_start"] = (parse_event_date(ev["date"]) - start).days
                # date derived locally - keep status "tentative"
        events.append(ev)
    events.sort(key=lambda e: ((e["order"] is None, e["order"] if e["order"] is not None else 0), e["name"]))
    return {
        "id": planner_raw.get("id"),
        "name": planner_raw.get("name"),
        "startDate": planner_raw.get("startDate"),
        "lastDate": planner_raw.get("lastDate"),
        "totalWorkingDays": planner_raw.get("totalWorkingDays"),
        "calendarYear": planner_raw.get("calendarYear"),
        "isPublished": bool(planner_raw.get("isPublished", True)),
        "semester": sem,
        "events": events,
    }


def normalize_holidays(payload_holidays):
    rows = []
    for h in payload_holidays or []:
        d = parse_event_date(h.get("date"))
        if d is None:
            continue
        rows.append({"date": d.isoformat(), "name": str(h.get("name") or "").strip()})
    rows.sort(key=lambda r: r["date"])
    return rows


# ------------------------------------------------------------------- calendars

def build_calendar(year, session=None):
    """Fetch one year and return the full calendar model.

    Returns {"year": int, "holidays": [ {date,name} ], "planners": {id: planner}}.

    One session is reused for the year payload and every planner detail so
    the TCP/TLS connection is kept alive across the whole fan-out.
    """
    session = _session(session)
    payload = fetch_year(year, session)
    holidays = normalize_holidays(payload.get("holidays"))
    cal = {"year": payload.get("year") or year, "holidays": holidays, "planners": {}}
    for p in payload.get("planner") or []:
        try:
            raw = fetch_planner(year, p["id"], session)
        except Exception:
            raw = p
        cal["planners"][str(p["id"])] = build_planner(raw, holidays=set())
    return cal


def fetch_all_calendars(session=None, stats=None):
    """Fetch every available year. Returns list of calendar models.

    A single HTTP session serves the whole fan-out (index + one year payload
    + one request per planner). Previously every request opened its own
    connection, which dominated the page load.

    Pass a dict as ``stats`` to receive {"requests", "seconds", "years"} for
    the fetch that actually happened (used by the UI's "last refreshed"
    read-out and by the performance harness).
    """
    started = time.perf_counter()
    session = _session(session)
    index = fetch_calendar_index(session)
    cals = []
    requests = 1  # GET /api/calendar/
    for entry in index or []:
        year = entry.get("year")
        requests += 1  # GET /api/calendar/{year}
        try:
            cal = build_calendar(year, session)
        except Exception:
            continue
        requests += len(cal.get("planners") or {})
        cals.append(cal)
    if stats is not None:
        stats.update({
            "requests": requests,
            "seconds": round(time.perf_counter() - started, 4),
            "years": len(cals),
        })
    return cals


# ------------------------------------------------------------------- selection

def find_programme_planners(calendars, programme=None, semester=None):
    """All MSc-planner candidates (optionally filtered by semester).

    The ALL MSc calendar is the one whose name mentions MSc; BE-only
    planners are never selected.
    """
    cands = []
    for cal in calendars or []:
        for pid, p in (cal.get("planners") or {}).items():
            if not is_msce_planner(p.get("name")):
                continue
            if semester is not None and p.get("semester") != semester:
                continue
            cands.append({"calendar": cal, "planner": p})
    return cands


def select_calendar(calendars, programme=None, semester=None, year=None):
    """Pick the single planner for programme (+ optional year/semester).

    Returns (selection, ambiguous) where selection is a dict
    {"calendar":..., "planner":...} or None, and ambiguous is True when
    several planners match (caller must show a selection prompt).
    """
    cands = find_programme_planners(calendars, programme=programme, semester=semester)
    if year is not None:
        cands = [c for c in cands if c["calendar"].get("year") == year]
    unique = {}
    for c in cands:
        unique[c["planner"]["id"]] = c
    if not unique:
        return None, False
    if len(unique) == 1:
        return next(iter(unique.values())), False
    return None, True


# ---------------------------------------------------------------------- diff

def _planner_content(p):
    return {
        "name": p.get("name"),
        "startDate": p.get("startDate"),
        "lastDate": p.get("lastDate"),
        "totalWorkingDays": p.get("totalWorkingDays"),
        "semester": p.get("semester"),
        "events": [
            {"id": e.get("id"), "name": e.get("name"),
             "date": e.get("date"), "status": e.get("status")}
            for e in (p.get("events") or [])
        ],
    }


def calendar_hash(cal):
    """Stable content hash of a calendar model."""
    content = {
        "year": cal.get("year"),
        "holidays": cal.get("holidays") or [],
        "planners": {
            str(pid): _planner_content(p)
            for pid, p in sorted((cal.get("planners") or {}).items())
        },
    }
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _event_key(e):
    return (e.get("id"), e.get("name"), e.get("date"), e.get("status"))


def compare_calendars(previous, current):
    """Compare two calendar models.

    Returns a dict:
      {"calendar_hash_changed": bool,
       "planner_status": {planner_id: "new"|"updated"|"unchanged"|"cancelled"},
       "event_changes": [ {planner_id, action: added|removed|changed, event} ]}
    """
    prev = previous or {}
    cur = current or {}
    prev_planners = prev.get("planners") or {}
    cur_planners = cur.get("planners") or {}
    status = {}
    event_changes = []
    for pid in cur_planners:
        if pid not in prev_planners:
            status[pid] = "new"
        else:
            ph = calendar_hash({**prev, "planners": {pid: prev_planners[pid]}})
            ch = calendar_hash({**cur, "planners": {pid: cur_planners[pid]}})
            status[pid] = "updated" if ph != ch else "unchanged"
    for pid in prev_planners:
        if pid not in cur_planners:
            status[pid] = "cancelled"
    # event-level changes for planners present in both
    for pid, p in cur_planners.items():
        if pid not in prev_planners:
            for e in p.get("events") or []:
                event_changes.append({"planner_id": str(pid), "action": "added", "event": e})
            continue
        prev_events = {e.get("id"): e for e in (prev_planners[pid].get("events") or [])}
        cur_events = {e.get("id"): e for e in (p.get("events") or [])}
        for eid in set(prev_events) - set(cur_events):
            event_changes.append({"planner_id": str(pid), "action": "removed", "event": prev_events[eid]})
        for eid in set(cur_events) - set(prev_events):
            event_changes.append({"planner_id": str(pid), "action": "added", "event": cur_events[eid]})
        for eid in set(prev_events) & set(cur_events):
            if _event_key(prev_events[eid]) != _event_key(cur_events[eid]):
                event_changes.append({"planner_id": str(pid), "action": "changed",
                                      "event": cur_events[eid]})
    return {
        "calendar_hash_changed": calendar_hash(prev) != calendar_hash(cur),
        "planner_status": status,
        "event_changes": event_changes,
    }


def find_duplicate_events(events):
    """Detect events appearing in more than one planner (same name+date)."""
    seen = {}
    dup_keys = []
    for e in events or []:
        k = (e.get("name"), e.get("date"))
        if k in seen:
            if k not in dup_keys:
                dup_keys.append(k)
        else:
            seen[k] = e
    return dup_keys


# --------------------------------------------------------------- notifications

def upcoming_notifications(events, today=None, rules=None):
    """Notifications for upcoming events matching the rule keys.

    rules: dict of rule key -> bool (default: all enabled).
    Returns a de-duplicated list of dicts:
      {name, date, label, days_until, source}
    """
    today = today or date.today()
    enabled = rules if rules is not None else {k: True for k in NOTIFICATION_RULES}
    out = []
    seen = set()
    for e in sorted(events or [], key=lambda x: (x.get("date") or "")):
        d = parse_event_date(e.get("date"))
        if d is None or d < today:
            continue
        name_l = (e.get("name") or "").lower()
        matched = None
        for key, label in NOTIFICATION_RULES.items():
            if key.lower() in name_l and enabled.get(key, True):
                matched = (key, label)
                break
        if not matched:
            continue
        k = (e.get("name"), e.get("date"))
        if k in seen:
            continue
        seen.add(k)
        out.append({
            "name": e.get("name"),
            "date": e.get("date"),
            "label": matched[1],
            "days_until": (d - today).days,
            "source": "academic-calendar",
        })
    return out
