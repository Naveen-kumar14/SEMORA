import html
import streamlit as st
from datetime import datetime
import pytz

from pages.processingPage import processCGPA
from src.logger import logEvent
from src.tabs import (
    attendanceTab, cgpaTab, examsTab, feedbackTab,
    dashboardTab, achievementsTab, announcementsTab, profileTab,
    academicCalendarTab, psgPortalsTab, classScheduleTab, internalsTab,
)
from src.tabs.announcementsTab import unread_count
from src import persistence, sensory
from src.ui.components import brand_header, placement_chronicles_card

NAV_GROUPS = [
    ("OVERVIEW", [("Dashboard", "🏠"), ("Class Schedule", "🕒")]),
    ("ACADEMICS", [
        ("Attendance Intelligence", "🎯"),
        ("GPA & CGPA Analytics", "🎓"),
        ("Academic Performance", "📊"),
        ("Achievements", "🏅"),
        ("Examination Centre", "📅"),
        ("Feedback Automation", "✍️"),
    ]),
    ("CAMPUS & UPDATES", [
        ("Announcements", "🔔"),
        ("Academic Calendar", "🗓️"),
        ("Profile & Settings", "👤"),
        ("PSG Portals", "🏫"),
    ]),
]
SECTIONS = [item for _group, items in NAV_GROUPS for item in items]

# Sections that need the legacy (studzone2) session CGPA processing produces.
_NEEDS_CGPA = {
    "Dashboard", "Attendance Intelligence",
    "GPA & CGPA Analytics", "Achievements", "Examination Centre",
    "Announcements",
}


def _ensure_cgpa_processed():
    """Trigger existing lazy CGPA processing exactly once."""
    if st.session_state.get("is_cgpa_processed"):
        return
    try:
        with st.spinner("Loading academic records…"):
            processCGPA()
    except Exception as e:
        st.session_state.cgpa_error = str(e)
        st.session_state.is_cgpa_processed = True


def _sidebar():
    with st.sidebar:
        st.markdown('<div class="semora-sidebar-brand">', unsafe_allow_html=True)
        brand_header()
        st.markdown('</div>', unsafe_allow_html=True)
        student_label = html.escape(str(st.session_state.get("rollno") or ""), quote=True)
        st.markdown(
            f'<div class="semora-sidebar-student">{student_label}</div>',
            unsafe_allow_html=True,
        )
        current = st.session_state.get("dashboard_section", "Dashboard")
        announcements = st.session_state.get("announcements") or []
        read_ids = st.session_state.get("announcement_read_ids") or []
        unread = unread_count(announcements, read_ids)
        for group_name, items in NAV_GROUPS:
            st.markdown(f'<div class="semora-nav-group">{group_name}</div>', unsafe_allow_html=True)
            for name, icon in items:
                active = name == current
                label = f"{icon}  {name}"
                if name == "Announcements" and unread:
                    label += f"  · {unread}"
                if st.button(label, key=f"nav_{name}",
                             type="primary" if active else "secondary",
                             use_container_width=True):
                    st.session_state.dashboard_section = name
                    st.rerun()
        st.divider()
        placement_chronicles_card()
        if st.button("Logout", key="nav_logout", use_container_width=True, type="tertiary"):
            st.session_state.page = "login_page"
            st.session_state.cgpa_available = False
            st.session_state.dashboard_section = "Dashboard"
            st.rerun()
        st.markdown('<div class="semora-sidebar-footer">SEMORA · Your Academic Life, in Sync.</div>', unsafe_allow_html=True)


def dashBoardPage():
    _sidebar()
    section = st.session_state.get("dashboard_section", "Dashboard")
    if section not in {name for name, _icon in SECTIONS}:
        section = "Dashboard"
        st.session_state.dashboard_section = "Dashboard"

    # The personalized greeting and feedback reminder belong to Dashboard, not
    # every destination in the application shell.
    if section == "Dashboard":
        greeting = st.session_state.get("greeting") or {}
        st.title(greeting.get("message", "Welcome to SEMORA! 👋"), text_alignment="left")
        if greeting.get("balloons"):
            logEvent("/birthday")
            st.balloons()
            greeting["balloons"] = False
            st.session_state.greeting = greeting

        if st.session_state.get("feedback_duration") is not None:
            duration = st.session_state.feedback_duration
            try:
                start_date = datetime.strptime(duration["start"], "%d/%b/%y").date()
                if datetime.now(pytz.timezone("Asia/Kolkata")).date() >= start_date:
                    st.warning(
                        f"📣 The **{st.session_state.get('available_feedback')}** feedback form is open! "
                        f"Fill it before **{duration['end']}** — one click in Feedback Automation.")
            except Exception:
                pass

    if section in _NEEDS_CGPA:
        _ensure_cgpa_processed()

    persistence.load_persisted()
    persistence.capture_today()
    sensory.render_pending()
    announcementsTab.monitoring_fragment()

    if section == "Dashboard":
        dashboardTab.dashboardTab()
    elif section == "Class Schedule":
        classScheduleTab.classScheduleTab()
    elif section == "Attendance Intelligence":
        attendanceTab.attendanceTab()
    elif section == "GPA & CGPA Analytics":
        cgpaTab.cgpaTab()
    elif section == "Academic Performance":
        internalsTab.internalsTab()
    elif section == "Achievements":
        achievementsTab.achievementsTab()
    elif section == "Examination Centre":
        examsTab.examsTab()
    elif section == "Announcements":
        announcementsTab.announcementsTab()
    elif section == "Feedback Automation":
        feedbackTab.feedbackTab()
    elif section == "Academic Calendar":
        academicCalendarTab.academicCalendarTab()
    elif section == "PSG Portals":
        psgPortalsTab.psgPortalsTab()
    elif section == "Profile & Settings":
        profileTab.profileTab()
