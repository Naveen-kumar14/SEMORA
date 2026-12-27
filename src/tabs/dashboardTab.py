import html

import streamlit as st

from src.current_semester import session_context, filter_attendance
from src.intelligence import cgpa_analytics, smart_attendance_rows, overall_attendance
from src.tabs.achievementsTab import collect_badges, record_unlocks
from src.ui.components import (
    kpi_card, kpi_card_html, progress_bar, status_badge, section_header,
)
from src.ui.smart_class import smart_class_widget


def _esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def _go(section):
    st.session_state.dashboard_section = section
    st.rerun()


@st.fragment
def dashboardTab():
    # Smart Class Status remains the concise live summary on Dashboard.
    smart_class_widget()
    if st.button("Full Weekly Schedule →", key="dashboard_class_schedule", type="tertiary"):
        _go("Class Schedule")

    required = int(st.session_state.get("attendance_slider") or 75)
    analytics = cgpa_analytics(st.session_state.get("cgpa_data") or None)
    ctx = session_context()
    attendance_data, _ = filter_attendance(st.session_state.get("attendance_data") or None, ctx)
    smart_rows = smart_attendance_rows(attendance_data, required, mode=0) if attendance_data else []
    at_risk = [row for row in smart_rows if row["risk"] == "CRITICAL"]
    safe_total = sum(row["safe_bunks"] for row in smart_rows)
    overall_att = overall_attendance(attendance_data, mode=0) if attendance_data else None

    values = [
        ("Overall CGPA", f"{analytics['latest_cgpa']:.2f}" if analytics["latest_cgpa"] is not None else "—",
         f"Latest: Sem {analytics['latest_semester']}" if analytics["latest_semester"] else "No completed semester"),
        ("Current GPA", f"{analytics['latest_gpa']:.2f}" if analytics["latest_gpa"] is not None else "—",
         f"Best: {analytics['best_gpa']:.2f} · Sem {analytics['best_semester']}" if analytics["best_gpa"] is not None else "No completed semester"),
        ("Overall Attendance", f"{overall_att:.1f}%" if overall_att is not None else "—", f"Requirement: {required}%"),
        ("Safe Bunks", safe_total if smart_rows else "—", f"{len(at_risk)} at-risk subject(s)" if at_risk else "No subjects at risk"),
    ]
    kpis = "".join(kpi_card_html(label, value, sub) for label, value, sub in values)
    st.markdown(f'<div class="semora-kpi-grid">{kpis}</div>', unsafe_allow_html=True)

    badges = collect_badges()
    record_unlocks(badges)
    unlocked = [badge for badge in badges if badge["unlocked"]]
    dates = st.session_state.get("achievement_unlock_dates") or {}
    recent = sorted(unlocked, key=lambda badge: dates.get(badge["id"], ""), reverse=True)[:3]
    in_progress = sorted([badge for badge in badges if not badge["unlocked"] and badge.get("progress")],
                         key=lambda badge: badge["progress"], reverse=True)

    left, right = st.columns([2, 1])
    with left:
        section_header("Attendance Watchlist", "Current-semester subjects that need attention.")
        if smart_rows:
            watchlist = [row for row in smart_rows if row["risk"] != "SAFE"][:3] or smart_rows[:3]
            for row in watchlist:
                kind = {"SAFE": "safe", "CAUTION": "caution", "CRITICAL": "critical"}[row["risk"]]
                detail = f"Attend {row['recovery']} to recover" if row["risk"] == "CRITICAL" else f"{row['safe_bunks']} safe bunk(s) remaining"
                st.markdown(
                    f'<div class="semora-card" style="margin-bottom:.55rem">{status_badge(row["risk"], kind)} '
                    f'<b>{_esc(row["course"])}</b> · {row["current_pct"]:.1f}% · {_esc(detail)}</div>',
                    unsafe_allow_html=True,
                )
            if st.button("Open Attendance Intelligence →", key="dashboard_attendance", use_container_width=True):
                _go("Attendance Intelligence")
        else:
            st.info("Attendance data is not available for this session.")

    with right:
        section_header("Academic Momentum", "Progress from your verified academic data.")
        kpi_card("Achievements Earned", f"{len(unlocked)} / {len(badges)}", "Badges unlocked")
        if recent:
            icons = " ".join(f'<span title="{_esc(badge["name"])}" aria-label="{_esc(badge["name"])}">{_esc(badge["icon"])}</span>' for badge in recent)
            st.markdown(f'<div class="semora-card" style="margin-top:.6rem">{icons}<div class="semora-caption" style="margin-top:.35rem">Recent achievements</div></div>', unsafe_allow_html=True)
        elif in_progress:
            nxt = in_progress[0]
            st.markdown(f'<div class="semora-card" style="margin-top:.6rem"><b>{_esc(nxt["name"])}</b><div class="semora-caption">Next badge · {nxt["progress"] * 100:.0f}% complete</div>{progress_bar(nxt["progress"] * 100)}</div>', unsafe_allow_html=True)
        if st.button("View achievements →", key="dashboard_achievements", use_container_width=True):
            _go("Achievements")
