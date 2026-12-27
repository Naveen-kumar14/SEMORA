import html

import streamlit as st
from src.attendance import getAffordableLeaves
from src.intelligence import smart_attendance_rows, overall_attendance
from src.ui.components import section_header, kpi_card
import pandas as pd

from src.ui.charts import attendance_progression
from src.ui.tables import dataframe


@st.fragment
def attendanceTab():
    if not st.session_state.attendance_error:
        attendanceUI()
    else:
        st.error(st.session_state.attendance_error)


def attendanceUI():
    section_header("🎯 Attendance Intelligence", "Your eligibility, decoded — plus exactly how much rope each subject gives you.")

    # Current-semester subjects only (authoritative: current_courses / courseplan).
    from src.current_semester import session_context, filter_attendance, normalize_code
    ctx = session_context()
    attendance_data, dropped = filter_attendance(
        st.session_state.get("attendance_data") or None, ctx)
    if dropped:
        st.caption(f"Showing {len(attendance_data)} active-semester subject(s); "
                   f"{len(dropped)} non-current record(s) excluded from current analytics.")

    # KPI row (derived live from raw class counts already in session)
    required = int(st.session_state.get("attendance_slider") or 75)
    smart0 = smart_attendance_rows(attendance_data, required, mode=0) if attendance_data else []
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        overall = overall_attendance(attendance_data, mode=0) if attendance_data else None
        kpi_card("Overall Attendance", f"{overall:.1f}%" if overall is not None else "—", "Physical, weighted by classes")
    with c2:
        kpi_card("Subjects Tracked", len(smart0) or "—", "This semester")
    with c3:
        at_risk = sum(1 for r in smart0 if r["risk"] == "CRITICAL")
        kpi_card("At-Risk Subjects", at_risk if smart0 else "—",
                 "Below your requirement 👀" if at_risk else "All clear 😌")
    with c4:
        kpi_card("Total Safe Bunks", sum(r["safe_bunks"] for r in smart0) if smart0 else "—",
                 f"At {required}% requirement")

    # Controls (existing slider + toggle semantics preserved)
    st.session_state.attendance_slider = st.slider(
        label="Percentage you would like to maintain:",
        min_value=50,
        max_value=99,
        value=int(st.session_state.get("attendance_slider") or 75),
    )

    view = st.radio(
        "Show me",
        ["Leaves I can take", "Attendance breakdown"],
        index=0 if st.session_state.attendance_toggle else 1,
        horizontal=True,
        key="attendance_view",
    )
    if view is not None:
        st.session_state.attendance_toggle = view == "Leaves I can take"

    # Update the tables after slider event (existing backend calls, unchanged)
    st.session_state.attendance_table = getAffordableLeaves(attendance_data, st.session_state.attendance_slider, 0)
    st.session_state.exemption_table = getAffordableLeaves(attendance_data, st.session_state.attendance_slider, 1)
    st.session_state.medical_table = getAffordableLeaves(attendance_data, st.session_state.attendance_slider, 2)

    tabs = st.tabs(["Physical", "Exemption", "Medical"])

    if st.session_state.attendance_toggle:
        df_columns = ["COURSE_CODE", f"AFFORDABLE_LEAVES({st.session_state.attendance_slider}%)"]
        pretty = {"COURSE_CODE": "Course", df_columns[1]: f"Leaves you can take ({st.session_state.attendance_slider}%)"}
        for tab, table in zip(tabs, [st.session_state.attendance_table,
                                     st.session_state.exemption_table,
                                     st.session_state.medical_table]):
            with tab:
                df = pd.DataFrame(table, columns=df_columns).rename(columns=pretty)
                dataframe(df, mobile_hint=True,
                          column_config={pretty[df_columns[1]]: st.column_config.NumberColumn(format="%d")})
    else:
        breakdown = [
            (tabs[0], ["COURSE_CODE", "TOTAL", "PRESENT", "% PHYSICAL"],
             {"COURSE_CODE": "Course", "TOTAL": "Classes held", "PRESENT": "Attended", "% PHYSICAL": "Attendance %"}),
            (tabs[1], ["COURSE_CODE", "EXEMPT_HOURS", "'%' EXEMPTION"],
             {"COURSE_CODE": "Course", "EXEMPT_HOURS": "Exempt hours", "'%' EXEMPTION": "With exemption %"}),
            (tabs[2], ["COURSE_CODE", "% MEDICAL"],
             {"COURSE_CODE": "Course", "% MEDICAL": "Medical %"}),
        ]
        for tab, cols, rename in breakdown:
            with tab:
                df = pd.DataFrame(attendance_data, columns=cols).rename(columns=rename)
                pct_cols = [c for c in rename.values() if "%" in c]
                dataframe(df, mobile_hint=True,
                          column_config={c: st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%") for c in pct_cols})

    updated_date = html.escape(str(st.session_state.get("updated_date") or "N/A"), quote=True)
    st.markdown(f'<div class="semora-caption" style="text-align:center;">Last updated: '
                f'{updated_date}</div>', unsafe_allow_html=True)

    st.info("NOTE : '-' next to number of leaves denotes classes must be attended "
            "to meet the corresponding percentage without skipping classes")

    # ---- Smart Bunk Calculator (new; estimates from actual class counts) ----
    st.markdown("#### 🧮 Smart Bunk Calculator")
    mode_name = st.radio("Counting mode", ["Physical", "Exemption", "Medical"],
                         index=0, horizontal=True, key="smart_mode") or "Physical"
    mode_idx = {"Physical": 0, "Exemption": 1, "Medical": 2}[mode_name]
    rows = smart_attendance_rows(attendance_data, st.session_state.attendance_slider, mode=mode_idx)
    if rows:
        smart_df = pd.DataFrame([{
            "Course": r["course"],
            "Current %": round(r["current_pct"], 1),
            "Safe bunks": r["safe_bunks"] if r["risk"] != "CRITICAL" else 0,
            "Attend to recover": r["recovery"],
            "% after max bunks": round(r["after_bunks_pct"], 1),
            "% after recovery": round(r["after_recovery_pct"], 1),
            "Status": r["risk"] if not r["no_classes"] else "NO CLASSES YET",
        } for r in rows])
        dataframe(
            smart_df, mobile_hint=True,
            column_config={
                "Current %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
                "% after max bunks": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
                "% after recovery": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
            })
        st.caption("Estimates based on classes recorded so far — attending or bunking changes the math in real time. "
                   "SEMORA can't promise future periods, so bunk smart, not just hard.")
    else:
        st.caption("Smart Bunk needs attendance rows, which aren't available right now.")

    # ---- History recorded by SEMORA (P2 snapshots; never back-filled) ----
    from src.history import overall_progression, subject_trends
    hist = [r for r in (st.session_state.get("_attendance_history") or [])
            if normalize_code(r.get("subject_code")) in ctx["codes"]]
    dates = sorted({r["snapshot_date"] for r in hist})
    if len(dates) >= 2:
        st.markdown("#### 📈 Your attendance history")
        prog = overall_progression(hist)
        hist_df = pd.DataFrame(prog).set_index("date")["pct"].rename("Overall %")
        st.altair_chart(attendance_progression(hist_df, height=220), width="stretch")
        trends = subject_trends(hist)
        trend_df = pd.DataFrame([{
            "Subject": t["name"], "First recorded %": round(t["first"], 1) if t["first"] is not None else "—",
            "Latest %": round(t["latest"], 1) if t["latest"] is not None else "—",
            "Change (pp)": round(t["delta"], 1) if t["delta"] is not None else "—",
            "Direction": t["direction"].title(),
        } for t in trends])
        dataframe(trend_df, mobile_hint=True)
        st.caption(f"Recorded daily since {dates[0]} — every login snapshots your current numbers. "
                   "History starts with the P2 upgrade; earlier semesters aren't invented.")
    elif len(dates) == 1:
        st.caption("📈 History is recording — today's snapshot is saved. Trends appear after your next visit "
                   "(SEMORA snapshots once per day, honestly).")
    else:
        st.caption("📈 History unavailable yet — local storage isn't active this session, so no snapshots are being recorded.")
