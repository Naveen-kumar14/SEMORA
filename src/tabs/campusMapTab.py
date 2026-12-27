import streamlit as st

from src.ui.components import campus_map_card, section_header


@st.fragment
def campusMapTab():
    section_header("🗺️ PSG Campus Map",
                   "Official PSG campus layout — opens on psgtech.edu in a new tab.")
    campus_map_card()
