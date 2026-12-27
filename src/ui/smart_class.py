"""Smart Class Status widget — Streamlit glue + pure HTML builders.

The state machine lives in `src.class_status` (pure, tested); timetable
loading in `src.timetable`. This module only renders. The widget is a
``run_every=60`` fragment nested inside the Dashboard fragment, so the
countdown refreshes itself about once a minute while only this widget
reruns — the rest of the dashboard is not rerun on a timer.
"""
import html

import streamlit as st

import src.class_status as cs
import src.timetable as tt
from src.ui.components import kpi_card


def _esc(value):
    return html.escape(str(value if value is not None else ""))


def _subject_of(entry):
    if not entry:
        return ""
    return entry.get("subject") or entry.get("course_code") or "Class"


def _meta_parts(entry):
    parts = []
    if entry.get("course_code"):
        parts.append(_esc(entry["course_code"]))
    if entry.get("period") is not None:
        parts.append(f"Period {entry['period']}")
    parts.append(_esc(cs.format_time_range(entry)))
    if entry.get("faculty"):
        parts.append(f"Faculty: {_esc(entry['faculty'])}")
    if entry.get("classroom"):
        parts.append(f"Classroom: {_esc(entry['classroom'])}")
    return " · ".join(parts)


def _next_line(status):
    nxt = status.get("next")
    if not nxt:
        return ""
    when = cs.format_countdown(status.get("seconds_to_next"))
    bits = [f"Next: <b>{_esc(_subject_of(nxt))}</b> at {_esc(cs.format_time(nxt.get('start')))}"]
    if nxt.get("period") is not None:
        bits.append(f"Period {nxt['period']}")
    if nxt.get("classroom"):
        bits.append(f"Classroom: {_esc(nxt['classroom'])}")
    return f'<div class="semora-smart-countdown">⏳ in {when} — {" · ".join(bits)}</div>'


def class_status_html(status):
    """Main Liquid Glass card for a normal college day (pure function)."""
    kind = status["kind"]
    current, nxt = status.get("current"), status.get("next")
    if kind == "current" and current:
        badge = '<span class="semora-badge semora-badge-safe semora-smart-badge"><span class="semora-smart-dot"></span>LIVE NOW</span>'
        headline = _esc(_subject_of(current))
        meta = _meta_parts(current)
        start_dt, end_dt = current.get("start_dt"), current.get("end_dt")
        now = cs.now_ist()
        pct = 0.0
        if start_dt and end_dt and end_dt > start_dt:
            now = min(max(now, start_dt), end_dt)
            pct = (now - start_dt).total_seconds() / (end_dt - start_dt).total_seconds() * 100
        progress = (f'<div class="semora-progress semora-smart-progress">'
                    f'<div class="semora-progress-fill" style="width:{pct:.1f}%"></div></div>')
        countdown = (f'<div class="semora-smart-countdown">⏳ Ends in '
                     f'{cs.format_countdown(status.get("seconds_until_current_ends"))}</div>')
        detail = progress + countdown + _next_line(status)
    elif kind == "between":
        badge = '<span class="semora-badge semora-badge-caution semora-smart-badge">ON A BREAK</span>'
        brk = status.get("current_break") or {}
        headline = "On a break ☕"
        meta = (f"Break until {_esc(cs.format_time(brk.get('end_dt')))}" if brk.get("end_dt")
                else "Between classes")
        detail = _next_line(status)
    elif kind == "before_first" and nxt:
        badge = '<span class="semora-badge semora-badge-new semora-smart-badge">UP NEXT</span>'
        headline = _esc(_subject_of(nxt))
        meta = _meta_parts(nxt)
        detail = (f'<div class="semora-smart-countdown">⏳ Starts in '
                  f'{cs.format_countdown(status.get("seconds_to_next"))}</div>')
    elif kind == "after_last":
        badge = '<span class="semora-badge semora-badge-muted semora-smart-badge">DONE FOR TODAY</span>'
        headline = "That’s all the classes for today 🎉"
        prev = status.get("previous")
        meta = f"Last class: {_esc(_subject_of(prev))} · {_esc(cs.format_time_range(prev))}" if prev else "No classes remain today"
        detail = ""
    else:  # no_classes on a weekday
        badge = '<span class="semora-badge semora-badge-muted semora-smart-badge">NO CLASSES TODAY</span>'
        headline = "No classes scheduled today"
        meta = "Your fetched timetable has no classes for today."
        detail = ""
    return (
        '<div class="semora-card semora-smart-card">'
        f'<div>{badge}</div>'
        f'<div class="semora-smart-subject">{headline}</div>'
        f'<div class="semora-smart-meta">{meta}</div>'
        f"{detail}</div>"
    )


def weekend_html(status, message):
    """Weekend Mode card (pure function)."""
    day_name = "Saturday" if status.get("weekday") == 5 else "Sunday"
    return (
        '<div class="semora-card semora-weekend-card">'
        '<span class="semora-weekend-float f1" aria-hidden="true">🌴</span>'
        '<span class="semora-weekend-float f2" aria-hidden="true">☕</span>'
        '<span class="semora-weekend-float f3" aria-hidden="true">🎧</span>'
        '<div><span class="semora-badge semora-badge-new semora-smart-badge">WEEKEND MODE</span></div>'
        f'<div class="semora-smart-subject">{day_name} vibes only ✨</div>'
        f'<div class="semora-weekend-meme">{_esc(message or "")}</div>'
        '<div class="semora-smart-meta">No classes on your fetched timetable today — '
        'SEMORA becomes your meme companion.</div>'
        '</div>'
    )


def holiday_html(status):
    """Verified-holiday card (pure function)."""
    return (
        '<div class="semora-card semora-holiday-card">'
        '<div><span class="semora-badge semora-badge-caution semora-smart-badge">🎉 HOLIDAY</span></div>'
        f'<div class="semora-smart-subject">{_esc(status.get("holiday") or "College Holiday")}</div>'
        '<div class="semora-smart-meta">Verified college holiday via the PSG Academic '
        'Calendar — no class countdowns today.</div>'
        '</div>'
    )


def unavailable_html(failure_kind):
    """Unavailable/auth-expired card (pure function). Never guesses classes."""
    if failure_kind == "auth_expired":
        title, body = "🔐 Sign-in needed for your class timetable", (
            "Your Studzone session is missing or has expired. Sign in again and "
            "SEMORA will load your fetched timetable — it will not guess your classes.")
    else:
        title, body = "📚 Class timetable unavailable", (
            "SEMORA couldn’t load a fetched class timetable for this session, so it "
            "won’t guess your schedule. Weekend and holiday modes appear only once a "
            "fetched timetable confirms there are no classes today.")
    return (
        '<div class="semora-card semora-smart-card">'
        f'<div class="semora-smart-subject">{title}</div>'
        f'<div class="semora-smart-meta">{body}</div>'
        '</div>'
    )


# --------------------------------------------------------------- meme session

def _current_meme_text(status):
    ss = st.session_state
    day_key = status["today"].isoformat()
    if ss.get("weekend_meme_day") != day_key:
        ss["weekend_meme_day"] = day_key
        ss["weekend_meme_seed"] = 0
        ss.pop("weekend_meme_text", None)
    text = ss.get("weekend_meme_text")
    if not text:
        pool = cs.weekend_messages_for_weekday(status["weekday"])
        text = cs.pick_weekend_message(
            pool, seed=int(ss.get("weekend_meme_seed") or 0))
        ss["weekend_meme_text"] = text
    return text


def _shuffle_meme(status):
    ss = st.session_state
    pool = cs.weekend_messages_for_weekday(status["weekday"])
    seed = int(ss.get("weekend_meme_seed") or 0) + 1
    ss["weekend_meme_seed"] = seed
    ss["weekend_meme_text"] = cs.pick_weekend_message(
        pool, last=ss.get("weekend_meme_text"), seed=seed)


# --------------------------------------------------------------------- widget

def _render_timetable_diagnostics():
    diagnostics = st.session_state.get("timetable_diagnostics") or {}
    with st.expander("Timetable diagnostics", expanded=False):
        st.caption("Sanitized endpoint diagnostics — no cookies or credentials.")
        st.write(f"**Last fetch:** {diagnostics.get('last_fetch_time') or 'Not fetched'}")
        st.write(f"**Authentication:** {diagnostics.get('authentication') or 'Unknown'}")
        st.write(f"**HTTP status:** {diagnostics.get('http_status') or '—'}")
        st.write(f"**Parsing:** {'Success' if diagnostics.get('table_found') else 'Not successful'}")
        st.write(f"**Classes retrieved:** {diagnostics.get('parsed_periods') or 0}")
        st.write(f"**Error category:** {diagnostics.get('error_category') or 'None'}")
        if st.button("Refresh timetable", key="smart_class_timetable_refresh",
                     use_container_width=True):
            st.session_state["_timetable_force_refresh"] = True
            st.rerun(scope="fragment")


@st.fragment(run_every=60)
def smart_class_widget():
    """Current/next class + today summary, or Weekend/Holiday/Unavailable.

    Fragment-scoped 60s refresh: only this widget reruns on the timer.
    Meme text is stored in session state, so timer reruns do not change
    it — only the shuffle button does.
    """
    now = cs.now_ist()
    force_refresh = bool(st.session_state.pop("_timetable_force_refresh", False))
    if force_refresh:
        st.caption("Fetching timetable…")
    entries, failure = tt.load_class_timetable(st.session_state, force_refresh=force_refresh)
    holiday_name = tt.today_holiday(
        st.session_state, today=now.date(), allow_fetch=(entries == []))
    status = cs.resolve_status(entries, now, holiday_name=holiday_name)
    kind = status["kind"]

    if kind == "unavailable":
        st.markdown(unavailable_html(failure), unsafe_allow_html=True)
        _render_timetable_diagnostics()
        return
    if kind == "weekend":
        st.markdown(weekend_html(status, _current_meme_text(status)),
                    unsafe_allow_html=True)
        _, shuffle_col, _ = st.columns([2, 1, 2])
        with shuffle_col:
            if st.button("🎲 Another one", key="smart_class_meme_shuffle",
                         use_container_width=True):
                _shuffle_meme(status)
                st.rerun(scope="fragment")
        return
    if kind == "holiday":
        st.markdown(holiday_html(status), unsafe_allow_html=True)
        return

    st.markdown(class_status_html(status), unsafe_allow_html=True)

    _render_timetable_diagnostics()

    # ---- Today's summary --------------------------------------------------
    brk = status.get("current_break")
    nxt_brk = status.get("next_break")
    if brk:
        break_value = "On break ☕"
        break_sub = (f"until {cs.format_time(brk['end_dt'])} · "
                     f"{cs.format_countdown((brk['end_dt'] - now).total_seconds())} left")
    elif nxt_brk:
        break_value = cs.format_time(nxt_brk["start_dt"])
        break_sub = f"for {nxt_brk['minutes']} min"
    else:
        break_value = "—"
        break_sub = "No break scheduled"
    cols = st.columns(4)
    with cols[0]:
        kpi_card("Total Classes", status["total"], now.strftime("%A"))
    with cols[1]:
        kpi_card("Completed", status["completed"], "done today")
    with cols[2]:
        kpi_card("Remaining", status["remaining"],
                 "incl. current class" if kind == "current" else "to go today")
    with cols[3]:
        kpi_card("Next Break", break_value, break_sub)
