"""Authenticated class-timetable fetch and loading.

Uses the existing Studzone1 ``requests.Session`` stored by login processing;
Edge/browser cookies are never required or read.
"""
from datetime import datetime, time
import re

import streamlit as st
from bs4 import BeautifulSoup

from src.class_status import IST, holiday_for_date, normalize_timetable, now_ist

WEEKLY_KEYS = ("weekly_timetable", "class_timetable")
TIMETABLE_URL = "https://ecampus.psgtech.ac.in/studzone/Attendance/TimeTable"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")


def _text(node):
    if node is None:
        return ""
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def _is_login_page(response, soup):
    url = (getattr(response, "url", "") or "").lower()
    title = _text(soup.title).lower()
    text = soup.get_text(" ", strip=True).lower()
    if "/studzone" in url and ("login" in url or "signin" in url):
        return True
    if "login" in title or "sign in" in title:
        return True
    if re.search(r"(enter.*password|user.*login|roll.*number)", text[:2500]):
        return True
    return False


def _parse_clock(value):
    if not value:
        return None
    s = str(value).strip()
    for fmt in ("%I:%M %p", "%I.%M %p", "%H:%M", "%H.%M"):
        try:
            return datetime.strptime(s, fmt).time()
        except ValueError:
            pass
    m = re.search(r"(\d{1,2})[:.]?(\d{2})?\s*(AM|PM)?", s, re.I)
    if not m:
        return None
    hour = int(m.group(1)); minute = int(m.group(2) or 0)
    ampm = (m.group(3) or "").upper()
    if ampm == "PM" and hour < 12:
        hour += 12
    if ampm == "AM" and hour == 12:
        hour = 0
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return time(hour, minute)
    return None


def _parse_time_range(text):
    if not text:
        return None, None
    parts = re.split(r"\s*(?:-|–|—|to)\s*", text, maxsplit=1, flags=re.I)
    if len(parts) == 2:
        return _parse_clock(parts[0]), _parse_clock(parts[1])
    clocks = re.findall(r"\b(?:[01]?\d|2[0-3])[:.]?[0-5]\d(?:\s*[AaPp][Mm])?\b", text)
    if len(clocks) >= 2:
        return _parse_clock(clocks[0]), _parse_clock(clocks[1])
    return None, None


def parse_timetable_html(html):
    """Parse the Studzone timetable HTML.

    Returns ``(entries, info)``.  Entries use the canonical Smart Class shape.
    No credentials, cookies or CSRF values are inspected or retained.
    """
    soup = BeautifulSoup(html or "", "lxml")
    info = {
        "programme": None,
        "semester": None,
        "weekday_rows": 0,
        "parsed_periods": 0,
        "table_found": False,
        "title": _text(soup.title),
    }

    text = soup.get_text(" ", strip=True)
    programme_match = re.search(r"(?:Programme|Program)\s*[:\-]\s*([^\n|]+)", text, re.I)
    semester_match = re.search(r"(?:Semester|Sem)\s*[:\-]?\s*(\d{1,2})", text, re.I)
    if programme_match:
        info["programme"] = re.sub(r"\s+", " ", programme_match.group(1)).strip(" .")
    if semester_match:
        info["semester"] = int(semester_match.group(1))

    tables = soup.find_all("table")
    timetable_table = None
    for table in tables:
        labels = " ".join(_text(th).lower() for th in table.find_all("th"))
        row_text = " ".join(_text(tr).lower() for tr in table.find_all("tr"))
        if any(day.lower() in row_text for day in DAYS) or (
                any(day.lower() in labels for day in DAYS)):
            timetable_table = table
            break
    if timetable_table is None:
        for table in tables:
            if re.search(r"period|time|course", " ".join(_text(x).lower()
                                                       for x in table.find_all(["th", "td"])), re.I):
                timetable_table = table
                break

    if timetable_table is None:
        return None, info
    info["table_found"] = True

    rows = timetable_table.find_all("tr")
    header_times = {}
    for row in rows:
        cols = row.find_all(["th", "td"])
        for col in cols:
            value = _text(col)
            start, end = _parse_time_range(value)
            period_match = re.search(r"(?:period|p)\s*([1-9]\d*)", value, re.I)
            if start and end:
                header_times[col.get("data-period") or len(header_times) + 1] = (start, end)

    entries = []
    for row in rows:
        cols = row.find_all(["td", "th"])
        if not cols:
            continue
        day = None
        day_index = None
        day_col_index = None
        for i, col in enumerate(cols):
            value = _text(col)
            for j, name in enumerate(DAYS):
                if re.search(r"\b" + re.escape(name) + r"\b", value, re.I):
                    day = name
                    day_index = j
                    day_col_index = i
                    break
            if day:
                break
        if day is None:
            continue
        info["weekday_rows"] += 1
        period = 0
        for i, col in enumerate(cols):
            if i == day_col_index:
                continue
            if i >= len(cols):
                break
            period += 1
            raw = _text(col)
            colspan = int(col.get("colspan") or 1)
            if not raw or re.fullmatch(r"-+|free|break|lunch|nil", raw, re.I):
                period += max(0, colspan - 1)
                continue

            period_match = re.search(r"(?:period|p)\s*([1-9]\d*)", raw, re.I)
            code_match = re.search(r"\b([A-Z]{2,5}\d{3,5}[A-Z]?|[A-Z]+[- ]\d+[A-Z]?)\b", raw)
            code = code_match.group(1).replace(" ", "-") if code_match else None
            subject = raw
            if code:
                subject = re.sub(r"\b" + re.escape(code_match.group(1)) + r"\b\s*[-–—:]?\s*", "", subject).strip()
            if not subject:
                subject = code

            start, end = None, None
            header_text = ""
            if i - day_col_index - 1 >= 0:
                try:
                    header_row = timetable_table.find("tr")
                    header_cells = header_row.find_all(["th", "td"]) if header_row else []
                    header_cell = header_cells[i] if i < len(header_cells) else None
                    header_text = _text(header_cell)
                except Exception:
                    pass
            start, end = _parse_time_range(header_text)
            if start is None:
                start = time(8 + period - 1, 0)
                end = time(8 + period - 1 + (1 * colspan), 0)

            for offset in range(colspan):
                entries.append({
                    "subject": subject or None,
                    "course_code": code,
                    "period": (int(period_match.group(1)) if period_match else period + offset),
                    "start": datetime.combine(datetime.today().date(), start).strftime("%H:%M") if False else start,
                    "end": datetime.combine(datetime.today().date(), end).strftime("%H:%M") if False else end,
                    "weekday": day_index,
                    "faculty": None,
                    "classroom": None,
                })
            period += max(0, colspan - 1)

    entries = normalize_timetable({"classes": entries})
    info["parsed_periods"] = len(entries) if entries else 0
    return (entries if entries else []), info


def fetch_timetable(session):
    """Fetch and parse `/Attendance/TimeTable` through an authenticated session."""
    diagnostics = {
        "last_fetch_time": None,
        "authentication": "unknown",
        "http_status": None,
        "final_url": None,
        "content_type": None,
        "page_title": None,
        "login_page_returned": False,
        "table_found": False,
        "weekday_rows": 0,
        "parsed_periods": 0,
        "error_category": None,
    }
    if session is None:
        diagnostics["authentication"] = "expired"
        diagnostics["error_category"] = "auth_expired"
        return None, diagnostics

    try:
        response = session.get(TIMETABLE_URL, timeout=12)
    except Exception:
        diagnostics["error_category"] = "network"
        diagnostics["authentication"] = "authenticated" if session is not None else "expired"
        return None, diagnostics

    diagnostics["last_fetch_time"] = datetime.now(IST).isoformat(timespec="seconds")
    diagnostics["http_status"] = getattr(response, "status_code", None)
    diagnostics["final_url"] = getattr(response, "url", None)
    diagnostics["content_type"] = (getattr(response, "headers", {}) or {}).get("Content-Type", "")

    try:
        soup = BeautifulSoup(getattr(response, "text", "") or "", "lxml")
        diagnostics["page_title"] = _text(soup.title)
        diagnostics["login_page_returned"] = _is_login_page(response, soup)
    except Exception:
        diagnostics["page_title"] = None
        diagnostics["login_page_returned"] = False

    if diagnostics["login_page_returned"]:
        diagnostics["authentication"] = "expired"
        diagnostics["error_category"] = "auth_expired"
        return None, diagnostics
    if diagnostics["http_status"] not in (200, 302):
        diagnostics["authentication"] = "unknown"
        diagnostics["error_category"] = "http"
        return None, diagnostics

    diagnostics["authentication"] = "authenticated"
    entries, parsed = parse_timetable_html(getattr(response, "text", "") or "")
    diagnostics.update({
        "page_title": parsed["title"] or diagnostics["page_title"],
        "table_found": parsed["table_found"],
        "weekday_rows": parsed["weekday_rows"],
        "parsed_periods": parsed["parsed_periods"],
    })
    if entries is None:
        diagnostics["error_category"] = "parser"
        return None, diagnostics
    if parsed["table_found"] is False:
        # A 200 HTML page can be an empty/unsupported timetable rather than a
        # login page. If there is no table, classify it as parser failure.
        diagnostics["error_category"] = "parser"
        return None, diagnostics
    diagnostics["error_category"] = None
    return entries, diagnostics


def _cached_calendars(session_state):
    try:
        return session_state.get("academic_calendar_data") or []
    except Exception:
        return []


def load_class_timetable(session_state=None, force_refresh=False):
    """Load timetable from cache or live Studzone1 session."""
    ss = session_state if session_state is not None else st.session_state
    try:
        if ss.get("timetable_auth_expired"):
            return None, "auth_expired"

        for key in WEEKLY_KEYS:
            if not force_refresh and ss.get(key) is not None:
                raw = ss.get(key)
                entries = normalize_timetable(raw)
                return entries, (None if entries is not None else "unavailable")
        today_raw = ss.get("today_classes")
        if not force_refresh and today_raw is not None:
            weekday = now_ist().weekday()
            entries = normalize_timetable([{"weekday": weekday, **r} for r in today_raw]
                                          if isinstance(today_raw, list) else today_raw)
            return entries, (None if entries is not None else "unavailable")

        session = ss.get("studzone1_session")
        entries, diagnostics = fetch_timetable(session)
        ss["timetable_diagnostics"] = diagnostics
        if entries is None:
            ss["weekly_timetable_error"] = diagnostics.get("error_category") or "unavailable"
            ss["timetable_auth_expired"] = diagnostics.get("error_category") == "auth_expired"
            if diagnostics.get("error_category") == "auth_expired":
                return None, "auth_expired"
            return None, "unavailable"

        ss["weekly_timetable"] = entries
        ss["weekly_timetable_error"] = None
        ss["timetable_auth_expired"] = False
        ss["weekly_timetable_source"] = "studzone"
        ss["timetable_diagnostics"] = {**diagnostics, "parsed_periods": len(entries)}
        return entries, None
    except Exception:
        ss["weekly_timetable_error"] = "unexpected"
        return None, "unavailable"


def today_holiday(session_state=None, today=None, allow_fetch=False):
    ss = session_state if session_state is not None else st.session_state
    today = today or now_ist().date()
    name = holiday_for_date(_cached_calendars(ss), today)
    if name or not allow_fetch:
        return name
    probe_key = f"_smart_holiday_probe_{today.isoformat()}"
    try:
        if ss.get(probe_key):
            return None
        ss[probe_key] = True
        import src.academic_calendar as ac
        cal = ac.build_calendar(today.year)
        cached = list(_cached_calendars(ss))
        cached = [c for c in cached if c.get("year") != cal.get("year")] + [cal]
        ss["academic_calendar_data"] = cached
        return holiday_for_date([cal], today)
    except Exception:
        return None
