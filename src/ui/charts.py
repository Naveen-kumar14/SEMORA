"""Shared SEMORA chart builders using the Altair version bundled with Streamlit."""
import altair as alt
import pandas as pd


_PALETTE = ["#8B5CF6", "#22D3EE", "#2DD4BF", "#FBBF24"]


def _base(chart, height=250):
    return (chart.properties(height=height, width="container", background="transparent")
            .configure_view(stroke=None)
            .configure_axis(
                labelColor="#A9B6CB", titleColor="#A9B6CB",
                gridColor="rgba(148,163,184,0.16)", domain=False,
                tickColor="rgba(148,163,184,0.2)", labelFontSize=11,
                titleFontSize=12,
            )
            .configure_legend(labelColor="#B8C4D6", titleColor="#B8C4D6", orient="top")
            .configure_title(color="#F8FAFC"))


def semester_progression(frame, height=260):
    """Line chart for a frame indexed by Semester with GPA/CGPA columns."""
    data = frame.copy().reset_index()
    data.columns = [str(column) for column in data.columns]
    if not data.empty and data.columns[0] not in ("Semester", "semester"):
        data = data.rename(columns={data.columns[0]: "Semester"})
    long = data.melt(id_vars=["Semester"], var_name="Metric", value_name="Score")
    chart = alt.Chart(long).mark_line(point=alt.OverlayMarkDef(filled=True, size=52), strokeWidth=2.5).encode(
        x=alt.X("Semester:N", sort=None, title=None),
        y=alt.Y("Score:Q", scale=alt.Scale(zero=False), title="Grade point"),
        color=alt.Color("Metric:N", scale=alt.Scale(domain=["GPA", "CGPA"], range=_PALETTE[:2]), title=None),
        tooltip=[alt.Tooltip("Semester:N"), alt.Tooltip("Metric:N"), alt.Tooltip("Score:Q", format=".2f")],
    )
    return _base(chart, height)


def attendance_progression(series, height=220):
    """Line chart for a date-indexed attendance percentage series."""
    frame = series.rename("Overall %").reset_index()
    frame.columns = ["Date", "Attendance"]
    chart = alt.Chart(frame).mark_line(point=True, color=_PALETTE[0], strokeWidth=2.5).encode(
        x=alt.X("Date:N", sort=None, title=None),
        y=alt.Y("Attendance:Q", scale=alt.Scale(domain=[0, 100]), title="Attendance %"),
        tooltip=[alt.Tooltip("Date:N"), alt.Tooltip("Attendance:Q", format=".1f")],
    )
    return _base(chart, height)
