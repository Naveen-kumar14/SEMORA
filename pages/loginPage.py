import streamlit as st
from src.pagerequests import getStudzoneModern


def loginPage():
    st.markdown("""<div style="margin-top:4vh;">
            <h1 class="semora-login-title"><span class="semora-wordmark">SEMORA</span></h1>
            <p class="semora-login-sub">Your Academic Life, in Sync.<br>
            <span class="semora-caption">Sign in with your Studzone details to meet your academic companion.</span></p>
            </div>""", unsafe_allow_html=True)

    _, center, _ = st.columns([1, 1.15, 1])
    with center:
        _loginCard()


def _loginCard():
    _loginForm()


def _loginForm():
    form_widget = st.form(key="login_form")
    with form_widget:

        st.session_state.rollno   = st.text_input("RollNo:", placeholder="e.g. 23CS001", help="Your Studzone roll number")
        st.session_state.password = st.text_input("Password:", type="password", placeholder="Your Studzone password")

        submit_button = st.form_submit_button("Login to SEMORA 🚀", type="primary", use_container_width=True)

        if submit_button:
            #Check if all details are entered
            if not all( [st.session_state.rollno.strip(), st.session_state.password.strip()] ):
                st.warning("Please fill all the details!")
            
            else:
                form_widget.empty()
                st.session_state.rollno = st.session_state.rollno.strip().upper()

                try:
                    with st.spinner("Authenticating with Studzone…"):
                        st.session_state.studzone1_session = getStudzoneModern(st.session_state.rollno, st.session_state.password)
                    import uuid
                    st.session_state["sensory_pending"] = ("login", f"login-{uuid.uuid4().hex[:12]}")
                    st.session_state.page = "processing"
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
                    return

    #Display the disclaimer
    displayLoginNote()
    displayDemoButton()

   
def displayLoginNote():
    st.markdown(
        '<p class="semora-caption" style="text-align:center;">🔒 Your credentials and data are not stored. '
        'SEMORA fetches them live from Studzone, just for this session.</p>',
        unsafe_allow_html=True)
    
    
def displayDemoButton():
    query_params = st.query_params
    show_demo  = query_params.get("demo") == "true"
    
    if show_demo:
        demo_button = st.button("Demo")
        
        if demo_button:
            st.session_state.rollno = st.secrets["DEMO_ROLL"].upper()
            st.session_state.password = st.secrets["DEMO_PASSWORD"]
            with st.spinner("Authenticating with Studzone…"):
                st.session_state.studzone1_session = getStudzoneModern(st.session_state.rollno, st.session_state.password)
            import uuid
            st.session_state["sensory_pending"] = ("login", f"login-{uuid.uuid4().hex[:12]}")
            st.session_state.page = "processing"
            st.rerun()
        
        
def initializeSessionState():
    defaults = {
        "rollno": "",
        "password": "",
        "greeting": {
            "message": "",
            "birthday": False
        },
        "attendance_slider": 75,
        "attendance_table": "",
        "exemption_table": "",
        "medical_table": "",
        "studzone1_session": None,
        "studzone2_session": None,
        "attendance_data": "",
        "attendance_available": False,
        "cgpa_data":"",
        "current_courses": None,
        "completed_courses_list":None,
        "custom_internals": 29,
        "custom_target": 50,
        "internals_theory": None,
        "internals_secondary": None,
        "target_slider": "",
        "internals_table": None,
        "course_map": None,
        "is_cgpa_processed": False,
        "marksheet_value": False,
        "attendance_toggle": True,
        "attendance_percentage": "",
        "cgpa_error": None,
        "attendance_error": None,
        "feedback_duration": None,
        "available_feedback": None,
        "is_cat_schedule_processed": False,
        "is_sem_schedule_processed": False,
        "is_internals_processed": False,
        "is_feedback_processed": False,
        # SEMORA additions (additive only — existing keys unchanged)
        "dashboard_section": "Dashboard",
        "announcements": [],
        "announcement_read_ids": [],
        "announcements_probed": False,
        "achievement_unlock_dates": {},
        "achievement_celebrated": [],
        "favourite_badges": [],
        "updated_date": "N/A"
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value