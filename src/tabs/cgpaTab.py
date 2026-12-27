import pandas as pd
import streamlit as st
from pages.processingPage import processCGPA
from decimal import Decimal, ROUND_HALF_UP

from src.logger import logEvent
from src.intelligence import cgpa_analytics
from src.ui.components import section_header, kpi_card, callout
from src.ui.charts import semester_progression
from src.ui.tables import dataframe


@st.fragment
def cgpaTab():
    if not st.session_state.is_cgpa_processed:
        try:
            processCGPA()
        except Exception as e:
            st.session_state.cgpa_error = str(e)

    cgpaUI()


def cgpaUI():
    section_header("🎓 GPA & CGPA Analytics", "The story of your semesters, in numbers (and charts).")

    if st.session_state.cgpa_error:
        st.error(st.session_state.cgpa_error)
        return

    analytics = cgpa_analytics(st.session_state.cgpa_data or None)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Overall CGPA", f"{analytics['latest_cgpa']:.2f}" if analytics["latest_cgpa"] else "—",
                 f"After Sem {analytics['latest_semester']}" if analytics["latest_semester"] else "")
    with c2:
        kpi_card("Latest GPA", f"{analytics['latest_gpa']:.2f}" if analytics["latest_gpa"] else "—",
                 f"Sem {analytics['latest_semester']}" if analytics["latest_semester"] else "")
    with c3:
        kpi_card("Best Semester", f"{analytics['best_gpa']:.2f}" if analytics["best_gpa"] else "—",
                 f"Sem {analytics['best_semester']}" if analytics["best_semester"] else "")
    with c4:
        imp = analytics["improvement"]
        kpi_card("Improvement", f"{imp:+.2f}" if imp is not None else "—",
                 "First → latest semester" + (" · cooking 🔥" if imp and imp > 0 else ""))

    valid = analytics["completed"]
    if valid:
        chart_df = pd.DataFrame(
            {"Semester": [str(r["semester"]) for r in valid],
             "GPA": [r["gpa"] for r in valid],
             "CGPA": [r["cgpa"] for r in valid]})
        st.altair_chart(semester_progression(chart_df.set_index("Semester")), width="stretch")

    acad_hist = st.session_state.get("_academic_history") or []
    if acad_hist:
        from src.history import academic_trend
        trend = academic_trend(acad_hist)
        first_seen = min(r["snapshot_date"] for r in acad_hist)
        with st.expander("🗂️ History recorded by SEMORA"):
            if trend["available"]:
                st.write(
                    f"Best recorded semester GPA: **{trend['best']['gpa']:.2f}** (Sem {trend['best']['semester']}) · "
                    f"Lowest: **{trend['lowest']['gpa']:.2f}** (Sem {trend['lowest']['semester']})")
            st.caption(f"Snapshots recorded daily since {first_seen}. Semester history above comes live from "
                       "Studzone; this archive tracks how your numbers evolve across visits.")

    tab1, tab2, tab3 = st.tabs(["CGPA", "Course List", "Target"])

    df_columns = ["SEMESTER", "GPA", "CGPA"]
    df = pd.DataFrame(st.session_state.cgpa_data["result"], columns=df_columns)
    df_rounded = df.copy()
    try:
        df_rounded["CGPA"] = df_rounded["CGPA"].astype(float).apply(roundHalfUp).astype(str)
        df_rounded["GPA"] = df_rounded["GPA"].astype(float).apply(roundHalfUp).astype(str)
    except ValueError:
        pass

    with tab1:
        st.toggle(label="Marksheet Values", value=st.session_state.marksheet_value, on_change=toggleCGPAValues)
        shown = (df_rounded if st.session_state.marksheet_value else df).rename(
            columns={"SEMESTER": "Semester", "GPA": "GPA", "CGPA": "CGPA"})
        dataframe(shown)
        callout("Marksheet note", "A dash denotes existing backlogs in the corresponding semester.")
    with tab2:
        courses = st.session_state.completed_courses_list
        if courses is not None:
            pretty = courses.rename(columns={
                "S.No": "#", "COURSE CODE": "Course Code", "COURSE TITLE": "Course Title",
                "CREDITS": "Credits", "GRADE": "Grade"})
            st.caption("On mobile, swipe the table sideways to see credits and grades.")
            dataframe(pretty, mobile_hint=True)
        else:
            st.warning("No completed courses on record yet.")
    with tab3:
        if st.session_state.current_courses is not None:
            targetGPA()
        else:
            st.warning("No current courses data available to compute target CGPA!")


def targetGPA():
    current_courses = st.session_state.current_courses

    current_semester = max([int(course[4]) for course in current_courses])
    current_credits = sum([int(course[6]) for course in current_courses])

    contents = [
        {
            "COURSE": course[2],
            "CREDITS": int(course[6]),
            "GRADE": 10
        } for course in current_courses
    ]

    df = pd.DataFrame(contents)

    st.info("Edit the expected grades for your current courses and submit to compute expected CGPA.")

    edited_df = st.data_editor(
        df,
        column_config={
            "GRADE": st.column_config.NumberColumn(
                label="GRADE",
                min_value=5,
                max_value=10,
                step=0.5,
                disabled=None,
                help="Enter expected grade for the course"
            ),
        },
        disabled=["COURSE", "CREDITS"],
        hide_index=True,
    )

    st.markdown(f'<div class="semora-muted">Total credits for {current_semester}th semester: '
                f'<b>{current_credits}</b></div>', unsafe_allow_html=True)
    submit_button = st.button("Compute expected GPA/CGPA", type="primary")

    if submit_button:
        logEvent("/targetCGPA")
        grade_credit_product = 0
        for index in range(len(current_courses)):
            grade = float(edited_df.at[index, "GRADE"])
            credits = float(edited_df.at[index, "CREDITS"])
            grade_credit_product += grade * credits

        expected_gpa = grade_credit_product / current_credits
        if not st.session_state.cgpa_error:
            overall_product = st.session_state.cgpa_data["overall_product"] + grade_credit_product
            overall_credits = st.session_state.cgpa_data["overall_credits"] + current_credits
            expected_cgpa = overall_product / overall_credits
            c1, c2 = st.columns(2)
            with c1:
                kpi_card(f"Expected GPA (Sem {current_semester})", f"{expected_gpa:.4f}", "With your chosen grades")
            with c2:
                kpi_card("Expected CGPA", f"{expected_cgpa:.4f}", f"After Sem {current_semester} · manifesting ✨")
        else:
            st.write(f"#### Expected GPA for {current_semester}th semester: {expected_gpa:.4f}")


def roundHalfUp(x):
    return Decimal(x).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def toggleCGPAValues():
        st.session_state.marksheet_value = not st.session_state.marksheet_value
