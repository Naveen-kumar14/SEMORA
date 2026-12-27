import html
import time

import streamlit as st

from src import monitor, persistence, sensory
from src.announcements import unread_count
from src.exams import getCATExamSchedule, getSemExamSchedule
from src.attendance import mapCodeWithName
from src.logger import logError
from src.ui.components import section_header, status_badge, empty_state


def _fetch_cat():
    rows = getCATExamSchedule(st.session_state.get("studzone1_session"))
    return mapCodeWithName(rows, st.session_state.get("course_map") or {})


def _fetch_sem():
    df = getSemExamSchedule(st.session_state.get("studzone2_session"))
    return df.values.tolist() if hasattr(df, "values") else df


def probe_announcements(force=False):
    """Check the portal (at most once per monitor interval unless forced).

    New/changed timetables become persistent announcements; identical
    hashes stay silent forever — within this session and across visits.
    """
    now = time.time()
    if not force and not monitor.should_probe(st.session_state.get("last_probe_ts"), now):
        return []
    st.session_state["last_probe_ts"] = now
    existing = st.session_state.setdefault("announcements", [])

    def record(ann):
        if persistence.persist_announcement(ann):
            return True
        return False

    new_anns, errors = monitor.run_checks(
        {"CAT": _fetch_cat, "Semester": _fetch_sem}, existing, record_fn=record)
    for ann in new_anns:
        existing.insert(0, ann)
    st.session_state["announcements_probed"] = True
    st.session_state["announcement_probe_error"] = (
        "; ".join(f"{k}: {v}" for k, v in errors.items()) if errors else None)
    if errors:
        for msg in errors.values():
            logError(str(msg))
    important_new = [a for a in new_anns if a.get("important")]
    if important_new:
        sensory.play_event("announcement",
                           "ann-" + "-".join(a["id"] for a in important_new))
    return new_anns


@st.fragment(run_every=monitor.MONITOR_INTERVAL_SECONDS)
def monitoring_fragment():
    """Periodic in-session timetable check (see src/monitor.py boundaries)."""
    if monitor.should_probe(st.session_state.get("last_probe_ts")):
        probe_announcements(force=True)


@st.fragment
def announcementsTab():
    section_header("🔔 Announcements", "New timetables, the moment they drop — compared against everything you've seen before, across visits too.")

    announcements = st.session_state.get("announcements") or []
    read_ids = st.session_state.get("announcement_read_ids") or []
    unread = unread_count(announcements, read_ids)

    c1, c2 = st.columns([3, 1])
    c1.write(f"You have **{unread} unread** announcement(s).")
    if c2.button("↻ Check for updates", use_container_width=True):
        with st.spinner("Checking the portal for changes…"):
            probe_announcements(force=True)
        st.rerun(scope="fragment")

    if st.session_state.get("announcement_probe_error"):
        st.warning("Couldn't check everything just now (portal unreachable or session expired) — "
                   "SEMORA will retry on the next scheduled check. Stored announcements are unaffected.")
    if not announcements:
        empty_state("No announcements yet",
                    "SEMORA hashes live timetables and compares them with stored records. "
                    "Identical timetables stay quiet; genuinely new or changed ones land here once — "
                    "and stay in your archive across visits.")
        return

    if unread and st.button("Mark all as read"):
        st.session_state["announcement_read_ids"] = [a["id"] for a in announcements]
        persistence.persist_all_read()
        st.rerun(scope="fragment")

    latest_by_category = {}
    for ann in announcements:
        latest_by_category.setdefault(ann["category"], ann["id"])

    for ann in announcements:
        is_read = ann["id"] in read_ids
        badges = status_badge(ann["category"].upper(), "new" if not is_read else "muted")
        if ann["important"]:
            badges += " " + status_badge("IMPORTANT", "critical")
        if ann["id"] == latest_by_category.get(ann["category"]):
            badges += " " + status_badge("LATEST", "safe")
        if not is_read:
            badges += " " + status_badge("NEW", "new")
        st.markdown(
            f'<div class="semora-card{' semora-ann-unread' if not is_read else ''}" style="margin-bottom:0.8rem;">{badges}'
            f'<div style="font-weight:700; font-size:1.05rem; margin-top:0.4rem;">{html.escape(str(ann.get("title") or "Announcement"), quote=True)}</div>'
            f'<div class="semora-caption">Detected {html.escape(str(ann.get("detected_on") or "Unknown"), quote=True)} · {len(ann["rows"])} entr'
            f'{"y" if len(ann["rows"]) == 1 else "ies"}</div></div>',
            unsafe_allow_html=True,
        )
        with st.expander("View timetable"):
            if ann["rows"]:
                import pandas as pd
                width = max(len(r) for r in ann["rows"])
                df = pd.DataFrame([list(r) + [""] * (width - len(r)) for r in ann["rows"]])
                st.dataframe(df, hide_index=True, use_container_width=True)
        if not is_read:
            if st.button("Mark as read", key=f"read_{ann['id']}"):
                st.session_state.setdefault("announcement_read_ids", []).append(ann["id"])
                persistence.persist_read(ann["id"])
                st.rerun(scope="fragment")

    st.caption("Checks run on sign-in and every 15 minutes while SEMORA is open with a valid session — "
               "never in parallel, and never while the app is closed (that would need an external "
               "scheduler + secure re-authentication; your password is never stored for wishful magic).")
