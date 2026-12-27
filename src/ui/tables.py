"""Consistent Streamlit dataframe rendering helpers."""
import streamlit as st


def dataframe(frame, *, column_config=None, mobile_hint=False, hide_index=True, **kwargs):
    """Render a stretch-width dataframe with a consistent optional mobile hint."""
    if mobile_hint and len(getattr(frame, "columns", ())) >= 5:
        st.caption("Swipe horizontally to see all columns.")
    return st.dataframe(
        frame,
        width="stretch",
        hide_index=hide_index,
        column_config=column_config,
        **kwargs,
    )
