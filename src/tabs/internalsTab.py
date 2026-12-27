import streamlit as st
from src.attendance import mapCodeWithName
from src.logger import logError, logEvent
from src.internals import *
import pandas as pd

from src.ui.tables import dataframe
from src.ui.components import callout, section_header


@st.fragment
def internalsTab(theory_override=None, secondary_override=None):
    section_header("Academic Performance", "Continuous Assessment marks and target-score planning.")
    # Optional presentation filtering by the caller (current-semester view);
    # scraping, target-score formulas and widget keys are unchanged.
    table_tab, custom_tab = st.tabs(["CA Marks", "Custom"])

    with table_tab:
        if not st.session_state.is_internals_processed:
            st.caption("Pull your Continuous Assessment marks from Studzone — theory first, lab/project if you have them.")
        fetch_internals = st.button(
            "Fetch internal marks",
            key="fetch_internals_button",
            type="primary",
            disabled=st.session_state.is_internals_processed,
        )
        if fetch_internals:
            try:
                (
                    st.session_state.internals_theory,
                    st.session_state.internals_secondary,
                ) = getInternals(st.session_state.studzone1_session)
                logEvent("/internals/success")
            except Exception as e:
                logError(str(e))
                st.error(str(e))
                logEvent("/internals/failure")
            finally:
                st.session_state.is_internals_processed = True

        if "internals_theory" in st.session_state and st.session_state.is_internals_processed:
            theory_rows = theory_override if theory_override is not None else st.session_state.internals_theory
            secondary_rows = secondary_override if secondary_override is not None else st.session_state.internals_secondary
            if theory_rows:
                internalsUI(theory_rows)
            if secondary_rows:
                try:
                    labInternalsUI(secondary_rows)
                except Exception as e:
                    logError(str(e))
                    st.error(str(e))

    with custom_tab:
        if st.session_state.get("internals_is_lab", False):
            st.info("The custom score calculator is available for theory courses only.")
        else:
            customScore()


def customScore():
    st.session_state.custom_internals = st.slider(
        label="Internal marks(for 50): ",
        min_value=0,
        max_value=50,
        value=29
    )

    st.session_state.custom_target = st.slider(
        label="Enter your target final marks (for 100): ",
        min_value=50,
        max_value=100,
        value=50,
        key="custom"
    )

    target_score = calculateTarget(st.session_state.custom_internals, st.session_state.custom_target)
    if target_score != '-':
        st.success(
            f"You need to score at least **{target_score}** in the end-semester exam "
            f"to reach a final score of **{st.session_state.custom_target}**. Well within reach — plan it out. 📚"
        )
    else:
        st.error(
            f"You can't reach a final score of **{st.session_state.custom_target}** "
            f"with an internals score of **{st.session_state.custom_internals}**. "
            "Adjust the target and see what's realistic."
        )


def internalsUI(theory_rows=None):
    st.session_state.target_slider = st.slider(
        label="Enter your target final marks (for 100): ",
        min_value=50,
        max_value=100,
        value=50
    )

    st.info("You need a final score of at least 50 and a semester exam score of at least 45 to pass!")

    internals_table = getTargetScore(
        theory_rows if theory_rows is not None else st.session_state.internals_theory,
        st.session_state.target_slider)
    st.session_state.internals_table = mapCodeWithName(internals_table, st.session_state.course_map)

    target = st.session_state.target_slider
    rows = [{
        "Course": row[0],
        "CA (/50)": row[1],
        "Endsems to pass (50)": row[2],
        f"Endsems to target ({target})": row[3],
    } for row in st.session_state.internals_table]
    df = pd.DataFrame(rows, columns=["Course", "CA (/50)", "Endsems to pass (50)", f"Endsems to target ({target})"])
    dataframe(
        df, mobile_hint=True,
        column_config={
            "CA (/50)": st.column_config.ProgressColumn(min_value=0, max_value=50, format="%d/50"),
        })
    callout("Target note", "A dash means the target is not achievable with the current internal marks.", "caution")


def labInternalsUI(secondary_rows=None):
    table_header_columns = ["Lab Course", "Total (/50)"]

    lab_table = []
    for row in (secondary_rows if secondary_rows is not None else st.session_state.internals_secondary):
        lab_table.append([st.session_state.course_map.get(row[0], row[0]), row[-2]])

    lab_df = pd.DataFrame(lab_table, columns=table_header_columns)
    st.markdown("#### 🧪 Lab courses / Project work")
    dataframe(
        lab_df, column_order=table_header_columns, mobile_hint=True,
        column_config={
            "Total (/50)": st.column_config.ProgressColumn(min_value=0, max_value=50, format="%d/50"),
        })
