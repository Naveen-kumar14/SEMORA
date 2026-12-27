import streamlit as st
from pages import dashBoardPage, loginPage, processingPage
from src import persistence
from src.ui.styles import load_css

st.set_page_config(
    page_title="SEMORA — Your Academic Life, in Sync",
    page_icon="🎓",
    layout="wide",
)

if "page" not in st.session_state:
    st.session_state.page = "login_page"
    loginPage.initializeSessionState()

# Local Playwright fixtures are inert unless explicitly enabled and token-gated.
from src.e2e_fixtures import activate_from_request
activate_from_request(st)

# Load persisted sensory preferences before styling the first dashboard render.
if st.session_state.page == "dashboard":
    persistence.load_persisted()
load_css()


# Call the corresponding function according to session_state
if st.session_state.page == "login_page":
    loginPage.loginPage()

if st.session_state.page == "processing":
    processingPage.processingPage()

if st.session_state.page == "dashboard":
    dashBoardPage.dashBoardPage()
