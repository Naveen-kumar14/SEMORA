import streamlit as st
import pandas as pd
from src.exams import getCATExamSchedule, getSemExamSchedule
from src.logger import logError, logEvent
from src.attendance import mapCodeWithName
from src.ui.components import section_header, empty_state
from src.ui.tables import dataframe


@st.fragment
def examsTab():
    section_header("📅 Examination Centre", "CAT season incoming? Lock in. Fetch a schedule to see it here.")

    tabs = st.tabs(["CAT", "Semester"])

    with tabs[0]:
        if not st.session_state.is_cat_schedule_processed:
            empty_state("CAT schedule not fetched yet",
                        "One tap and SEMORA pulls your Continuous Assessment Test timetable from Studzone.")
        fetch_button_cat = st.button(
            "Fetch CAT schedule",
            key="cat_schedule_button",
            type="primary",
            disabled=st.session_state.is_cat_schedule_processed,
        )
        if fetch_button_cat:
            try:
                catTab()
            finally:
                st.session_state.is_cat_schedule_processed = True

    with tabs[1]:
        if not st.session_state.is_sem_schedule_processed:
            empty_state("Semester schedule not fetched yet",
                        "SEMORA checks your seating arrangement first, then the semester timetable.")
        fetch_button_sem = st.button(
            "Fetch Sem schedule",
            key="sem_schedule_button",
            type="primary",
            disabled=st.session_state.is_sem_schedule_processed,
        )
        if fetch_button_sem:
            try:
                semTab()
            finally:
                st.session_state.is_sem_schedule_processed = True


def catTab():
    try:
        cat_schedule = getCATExamSchedule(st.session_state.studzone1_session)
        cat_schedule = mapCodeWithName(cat_schedule, st.session_state.course_map)

        df_columns = ["COURSE_CODE", "DATE", "TIME"]
        df = pd.DataFrame(cat_schedule, columns=df_columns).rename(
            columns={"COURSE_CODE": "Course", "DATE": "Date", "TIME": "Time"})
        dataframe(df)
        logEvent("/schedule/cat/success")
    except Exception as e:
        logError(str(e))
        st.error(str(e))


def semTab():
    try:
        sem_schedule = getSemExamSchedule(st.session_state.studzone2_session)
        dataframe(sem_schedule, mobile_hint=True)
        logEvent("/schedule/sem/success")
    except Exception as e:
        logError(str(e))
        st.error(str(e))
