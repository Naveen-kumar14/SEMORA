import html

import streamlit as st
from src.feedback import *
from src.logger import logError, logEvent
from src.ui.components import section_header, info_card

import time


@st.fragment
def feedbackTab():
    section_header("✍️ Feedback Automation", "Your feedback forms, autofilled with one click. Zero typing era.")

    available = st.session_state.get("available_feedback")
    done = st.session_state.get("is_feedback_processed")

    if available:
        duration = st.session_state.get("feedback_duration") or {}
        deadline = duration.get("end", "the deadline")
        info_card(
            "Form available now",
            f'The <b>{html.escape(str(available), quote=True)}</b> feedback form is open. Submit before <b>{html.escape(str(deadline), quote=True)}</b> — '
            "SEMORA fills every answer for you.")

    c1, c2 = st.columns(2)
    with c1:
        intermediate_form = st.button(
            "✍️ Fill Intermediate feedback",
            type="primary" if available == "Intermediate" else "secondary",
            disabled=(available != "Intermediate" or done),
            use_container_width=True,
        )
    with c2:
        endsem_form = st.button(
            "✍️ Fill End-Semester feedback",
            type="primary" if available == "End Semester" else "secondary",
            disabled=(available != "End Semester" or done),
            use_container_width=True,
        )

    if done:
        st.caption("Feedback already submitted this session. Log in again next window — SEMORA's got you.")
    elif not available:
        st.caption("No feedback window is open right now. When one opens, it'll show up here (and on your Dashboard).")

    if endsem_form:
        autofill_form("endsem")

    if intermediate_form:
        autofill_form("intermediate")


def autofill_form(mode):
    try:
        logEvent(f"/feedback/{mode}")
        start = time.time()
        with st.spinner("Filling your feedback forms… hang tight, this is the satisfying part."):
            if mode == "endsem":
                fillform_endsem(st.session_state.studzone1_session)
            elif mode == "intermediate":
                fillform_intermediate(st.session_state.studzone1_session)
        duration = time.time() - start
        logEvent(f"/feedback/{mode}/success duration {duration:.2f} seconds")
        st.success("Done! ✅ Your responses are saved.")
        st.link_button("Open Studzone to verify", "https://ecampus.psgtech.ac.in/studzone")
    except Exception as e:
        st.error(str(e))
        logEvent(f"/feedback/{mode}/failure")
        logError(str(e))
    finally:
        st.session_state.is_feedback_processed = True
