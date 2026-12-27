"""Dedicated weekly class schedule view using SEMORA's existing timetable cache."""
from datetime import datetime

import html

import streamlit as st

from src import timetable as tt
from src.class_status import (
    classes_for_weekday, format_time_range, now_ist, parse_time, resolve_status,
)
from src.current_semester import active_semester, current_course_rows, normalize_code
from src.ui.components import empty_state, section_header, status_badge

WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def _entry_code(entry):
    return normalize_code(entry.get("course_code") or "")


def _course_metadata(entries, course_map, current_courses):
    """Build display-only course rows from fetched timetable and existing data."""
    current = current_course_rows(current_courses, course_map)
    courses = {item["code"]: dict(item) for item in current["courses"] if item.get("code")}
    grouped = {}
    for entry in entries or []:
        code = _entry_code(entry)
        key = code or str(entry.get("subject") or "Unlabelled course")
        row = grouped.setdefault(key, {
            "code": code or None,
            "title": entry.get("subject") or courses.get(code, {}).get("title") or code or "Course",
            "periods": 0,
            "days": set(),
            "faculty": set(),
            "classrooms": set(),
        })
        row["periods"] += 1
        if entry.get("weekday") is not None:
            row["days"].add(int(entry["weekday"]))
        if entry.get("faculty"):
            row["faculty"].add(str(entry["faculty"]))
        if entry.get("classroom"):
            row["classrooms"].add(str(entry["classroom"]))
        if code in courses:
            row["title"] = courses[code].get("title") or row["title"]
            row["credits"] = courses[code].get("credits")
    return sorted(grouped.values(), key=lambda row: (row["code"] or row["title"]).lower())


def _state_kind(status, entry):
    if status.get("current") and status["current"].get("start") == entry.get("start") and status["current"].get("weekday") == entry.get("weekday"):
        return "now", "IN PROGRESS", " semora-schedule-row--now"
    if status.get("previous") and status["previous"].get("start") == entry.get("start") and status["previous"].get("weekday") == entry.get("weekday"):
        return "done", "COMPLETED", " semora-schedule-slot--done"
    if status.get("next") and status["next"].get("start") == entry.get("start") and status["next"].get("weekday") == entry.get("weekday"):
        return "next", "UP NEXT", ""
    return "later", "SCHEDULED", ""


def _today_timeline(entries, now, status):
    today = classes_for_weekday(entries, now.weekday())
    if not today:
        return '<div class="semora-schedule-empty">No classes are scheduled for today.</div>'
    items = []
    for entry in today:
        _kind, label, row_cls = _state_kind(status, entry)
        badge_kind = "safe" if label == "IN PROGRESS" else "new" if label == "UP NEXT" else "muted"
        details = [f"Period {entry['period']}" if entry.get("period") is not None else None,
                   entry.get("course_code"), entry.get("faculty"), entry.get("classroom")]
        meta = " · ".join(_esc(value) for value in details if value)
        items.append(
            f'<div class="semora-schedule-row{row_cls}">'
            f'<div><div class="semora-eyebrow">{_esc(format_time_range(entry))}</div>'
            f'<div class="semora-caption">{status_badge(label, badge_kind)}</div></div>'
            f'<div><div class="semora-schedule-slot-title">{_esc(entry.get("subject") or entry.get("course_code") or "Class")}</div>'
            f'<div class="semora-schedule-slot-meta">{meta or "Course details not provided by the timetable."}</div></div></div>'
        )
    return '<div class="semora-schedule-timeline">' + "".join(items) + "</div>"


# --------------------------------------------------------------- weekly timetable rendering


def _safe_status(entries):
    """Resolve timetable status defensively; rendering never crashes on bad data."""
    try:
        return resolve_status(entries, now_ist())
    except Exception:
        return None


def _entry_sort_key(entry):
    period = entry.get("period") if entry.get("period") is not None else 10 ** 6
    start = parse_time(entry.get("start")) or datetime.min.time()
    end = parse_time(entry.get("end")) or start
    return (period, start, end)


def _week_days(entries):
    """Weekdays to render: Mon-Sat, plus Sunday only when data has Sunday classes."""
    days_present = {e.get("weekday") for e in entries or []}
    days = list(range(6)) + ([6] if 6 in days_present else [])
    return days


def _class_card_html(entry, status=None, today_index=None):
    """Compact class card: code + period badge, title (clamped), time/faculty/room chips."""
    top_bits = []
    if entry.get("course_code"):
        top_bits.append(f'<span class="semora-week-chip">{_esc(entry["course_code"])}</span>')
    if entry.get("period") is not None:
        top_bits.append(f'<span class="semora-week-period-badge">Period {entry["period"]}</span>')

    state_cls = ""
    if status is not None and today_index is not None and entry.get("weekday") == today_index:
        kind, _label, _extra = _state_kind(status, entry)
        if kind == "now":
            state_cls = " semora-week-card--now"
        elif kind == "done":
            state_cls = " semora-week-card--done"
        elif kind == "next":
            state_cls = " semora-week-card--next"

    title = entry.get("subject") or entry.get("course_code") or "Class"
    meta_bits = []
    if entry.get("start") is not None and entry.get("end") is not None:
        meta_bits.append(_esc(format_time_range(entry)))
    if entry.get("faculty"):
        meta_bits.append(f"Faculty: {_esc(entry['faculty'])}")
    if entry.get("classroom"):
        meta_bits.append(f"Room: {_esc(entry['classroom'])}")
    meta_html = " · ".join(meta_bits)

    return (
        f'<div class="semora-week-card{state_cls}">'
        f'<div class="semora-week-card-top">{" ".join(top_bits)}</div>'
        f'<div class="semora-week-card-title">{_esc(title)}</div>'
        f'<div class="semora-week-card-meta">{meta_html}</div>'
        f'</div>'
    )


def _empty_week_placeholder():
    return ('<div class="semora-weekday-empty">'
            '<span class="semora-weekday-empty-count">0</span>'
            '<div class="semora-weekday-empty-title">No classes scheduled</div>'
            '</div>')


def _weekly_board(entries, status=None):
    """Premium weekly grid: equal-width weekday columns, sticky day headers, compact cards."""
    if status is None:
        status = _safe_status(entries)
    today_index = now_ist().weekday()
    days = _week_days(entries)
    columns = []
    for day in days:
        classes = classes_for_weekday(entries, day) if entries else []
        classes = sorted(classes, key=_entry_sort_key)
        is_today = day == today_index
        header = (
            f'<div class="semora-weekday-header">'
            f'<span class="semora-weekday-name">{_esc(WEEKDAY_NAMES[day])}</span>'
            f'<span class="semora-weekday-count">{len(classes)}</span>'
            f'</div>'
        )
        if is_today:
            header = header.replace(
                "</div>",
                '<span class="semora-weekday-today-tag">Today</span></div>')
        if not classes:
            body = _empty_week_placeholder()
        else:
            body = "".join(
                _class_card_html(entry, status=status, today_index=today_index)
                for entry in classes
            )
        modifier = " semora-weekday--today" if is_today else ""
        columns.append(
            f'<section class="semora-weekday{modifier}">{header}{body}</section>'
        )
    return f'<div class="semora-week-grid">{"".join(columns)}</div>'


def _day_timeline_html(entries, day, status=None, today_index=None):
    """Vertical timeline for one selected weekday (mobile / day selector)."""
    classes = classes_for_weekday(entries, day) if entries else []
    classes = sorted(classes, key=_entry_sort_key)
    if not classes:
        return f'<div class="semora-day-timeline">{_empty_week_placeholder()}</div>'
    items = "".join(
        _class_card_html(entry, status=status, today_index=today_index)
        for entry in classes
    )
    return f'<div class="semora-day-timeline">{items}</div>'


def _weekly_header_html(entries, diagnostics, current_courses):
    """Polished 'Weekly Timetable' header: availability, semester, totals, last refresh."""
    total = len(entries or [])
    active_days = len({e["weekday"] for e in entries or [] if e.get("weekday") is not None})
    semester = None
    try:
        semester = active_semester(current_courses)
    except Exception:
        semester = None
    parts = ["Available"]
    if semester is not None:
        parts.append(f"Semester {semester}")
    parts.append(f"Total weekly classes: {total}")
    parts.append(f"Active weekdays: {active_days}")
    refreshed = (diagnostics or {}).get("last_fetch_time")
    parts.append(f"Last refreshed: {refreshed or 'Not fetched'}")
    sub = " · ".join(parts)
    return (
        '<div class="semora-weekly-header">'
        '<div class="semora-page-heading">'
        '<div class="semora-section-title">Weekly Timetable</div>'
        f'<div class="semora-section-sub">{_esc(sub)}</div>'
        '</div>'
        '</div>'
    )


def _course_cards(entries, course_map, current_courses):
    rows = _course_metadata(entries, course_map, current_courses)
    if not rows:
        return '<div class="semora-schedule-empty">Course details are unavailable in the fetched timetable.</div>'
    cards = []
    for row in rows:
        days = ", ".join(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[d] for d in sorted(row["days"])) or "—"
        detail = [f'{row["periods"]} period(s)/week', f'{len(row["days"])} day(s): {days}']
        if row.get("credits") is not None:
            detail.append(f'{row["credits"]} credits')
        faculty = ", ".join(sorted(row["faculty"])) or "Not provided"
        rooms = ", ".join(sorted(row["classrooms"])) or "Not provided"
        cards.append(
            '<div class="semora-card">'
            f'<div class="semora-card-title">{_esc(row.get("code") or "Course")}</div>'
            f'<div class="semora-schedule-slot-title">{_esc(row["title"])}</div>'
            f'<div class="semora-schedule-slot-meta">{_esc(" · ".join(detail))}</div>'
            f'<div class="semora-caption" style="margin-top:.35rem">Faculty: {_esc(faculty)} · Room: {_esc(rooms)}</div>'
            '</div>'
        )
    return f'<div class="semora-class-details">{"".join(cards)}</div>'


# ------------------------------------------------------------------- tab entry


@st.fragment
def classScheduleTab():
    section_header("Class Schedule", "Your fetched weekly timetable and today's class plan.")
    force_refresh = bool(st.session_state.pop("_timetable_force_refresh", False))
    if force_refresh:
        st.caption("Refreshing timetable from Studzone…")
    has_cached_schedule = any(st.session_state.get(key) is not None for key in tt.WEEKLY_KEYS)
    has_today_cache = st.session_state.get("today_classes") is not None
    if force_refresh or not (has_cached_schedule or has_today_cache):
        with st.spinner("Refreshing timetable…" if force_refresh else "Loading timetable…"):
            entries, failure = tt.load_class_timetable(st.session_state, force_refresh=force_refresh)
    else:
        entries, failure = tt.load_class_timetable(st.session_state, force_refresh=False)
    now = now_ist()
    calendar = st.session_state.get("academic_calendar_data") or []
    holiday = tt.today_holiday(st.session_state, today=now.date(), allow_fetch=(entries == []))
    status = resolve_status(entries, now, holiday_name=holiday)
    diagnostics = st.session_state.get("timetable_diagnostics") or {}

    if entries is None:
        title = "Sign in again to load your timetable" if failure == "auth_expired" else "Weekly timetable unavailable"
        body = ("Your Studzone session has expired." if failure == "auth_expired"
                else "SEMORA could not load a verified timetable. It will not guess your classes.")
        st.markdown(f'<div class="semora-card"><div class="semora-section-title">{_esc(title)}</div><div class="semora-muted">{_esc(body)}</div></div>', unsafe_allow_html=True)
        today_only = False
    else:
        weekly_cached = any(st.session_state.get(key) is not None for key in tt.WEEKLY_KEYS)
        today_only = not weekly_cached and st.session_state.get("today_classes") is not None
        if today_only:
            st.markdown('<div class="semora-callout semora-callout--caution"><b>Today-only timetable data</b><div class="semora-muted">A complete weekly timetable has not been fetched. The schedule below only represents today.</div></div>', unsafe_allow_html=True)
        elif not entries:
            empty_state("No timetable entries", "The timetable was fetched successfully but contains no class entries.")

        st.markdown('<div class="semora-row"><div><div class="semora-eyebrow">TODAY · IST</div>'
                     f'<div class="semora-section-title">{now.strftime("%A, %d %B %Y")}</div></div>'
                     f'{status_badge(status.get("kind", "unavailable").replace("_", " ").upper(), "safe" if status.get("kind") == "current" else "muted")}</div>',
                     unsafe_allow_html=True)
        st.markdown(_today_timeline(entries, now, status), unsafe_allow_html=True)

        if not today_only:
            # Weekly Timetable header with the refresh control.
            left, right = st.columns([3, 1])
            with left:
                st.markdown(_weekly_header_html(entries, diagnostics, st.session_state.get("current_courses")), unsafe_allow_html=True)
            with right:
                if st.button("Refresh timetable", key="class_schedule_refresh", type="secondary", use_container_width=True):
                    st.session_state["_timetable_force_refresh"] = True
                    st.rerun(scope="fragment")

            # Day selector (horizontal radio) and the selected day's vertical timeline.
            days = _week_days(entries)
            day_options = [WEEKDAY_NAMES[day] for day in days]
            selected_day = st.session_state.get("_class_schedule_day", now.weekday())
            if selected_day not in days:
                selected_day = days[0] if days else None
            index = day_options.index(WEEKDAY_NAMES[selected_day]) if selected_day is not None and WEEKDAY_NAMES[selected_day] in day_options else 0
            day_choice = st.radio("Day", day_options, index=index, horizontal=True, key="class_schedule_day_select", label_visibility="collapsed")
            if day_choice in day_options:
                selected_day = day_options.index(day_choice)
            else:
                selected_day = days[0] if days else None
            st.markdown(_day_timeline_html(entries, selected_day, status=status, today_index=now.weekday()), unsafe_allow_html=True)

            # Full weekly grid (desktop); hidden on mobile via CSS.
            st.markdown(_weekly_board(entries, status=status), unsafe_allow_html=True)
        else:
            st.markdown("#### Today's fetched timetable")

        st.markdown("#### Course details")
        st.markdown(_course_cards(entries, st.session_state.get("course_map"), st.session_state.get("current_courses")), unsafe_allow_html=True)

    st.markdown("#### Schedule information")
    info_cols = st.columns(3)
    info_cols[0].metric("Source", st.session_state.get("weekly_timetable_source") or ("Cached session" if entries is not None else "Unavailable"))
    info_cols[1].metric("Last fetched", diagnostics.get("last_fetch_time") or "Not fetched")
    info_cols[2].metric("Parsed periods", diagnostics.get("parsed_periods", len(entries or [])))
    with st.expander("Timetable diagnostics", expanded=False):
        st.caption("Sanitised diagnostics only. Cookies and credentials are never displayed.")
        st.write(f"**Authentication:** {diagnostics.get('authentication') or 'Unknown'}")
        st.write(f"**HTTP status:** {diagnostics.get('http_status') or '—'}")
        st.write(f"**Parsing:** {'Success' if diagnostics.get('table_found') else 'Not successful'}")
        st.write(f"**Error category:** {diagnostics.get('error_category') or failure or 'None'}")
