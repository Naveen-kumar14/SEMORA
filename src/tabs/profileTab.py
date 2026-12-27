import html

import streamlit as st

from src import persistence
from src.sensory import PREF_DEFAULTS
from src.storage import get_storage
from src.ui.components import section_header, info_card


@st.fragment
def profileTab():
    section_header("👤 Profile & Settings", "Your corner of SEMORA — identity, preferences, privacy.")

    greeting = html.escape(str((st.session_state.get("greeting") or {}).get("message") or ""), quote=True)
    rollno = html.escape(str(st.session_state.get("rollno") or "—"), quote=True)
    current_courses = st.session_state.get("current_courses") or []
    sem = None
    try:
        sem = max(int(c[4]) for c in current_courses)
    except Exception:
        sem = None

    c1, c2 = st.columns(2)
    with c1:
        info_card("Student", f"<b>{greeting or 'Student'}</b><br>"
                             f'<span class="semora-muted">Roll No: {rollno}'
                             + (f"<br>Current semester: {sem}" if sem else "") + "</span>")
    with c2:
        threshold = st.slider(
            "Default attendance requirement (%) — used by Smart Bunk",
            min_value=50, max_value=99,
            value=int(st.session_state.get("attendance_slider") or 75),
            key="profile_threshold",
        )
        st.session_state.attendance_slider = threshold

    st.markdown("#### 🎛️ Sensory Preferences")
    st.caption("Sound needs a browser gesture first (autoplay rules) and vibration only works on "
               "supported Android devices — SEMORA asks politely and never fakes either.")
    prefs = {}
    prefs["sensory_sound"] = st.toggle(
        "🔊 Sound effects", value=bool(st.session_state.get("sensory_sound", PREF_DEFAULTS["sensory_sound"])))
    prefs["sensory_volume"] = st.slider(
        "Volume", 0, 100, int(st.session_state.get("sensory_volume", PREF_DEFAULTS["sensory_volume"])))
    prefs["sensory_haptics"] = st.toggle(
        "📳 Haptics (Android browsers only)", value=bool(st.session_state.get("sensory_haptics", PREF_DEFAULTS["sensory_haptics"])))
    prefs["sensory_animations"] = st.selectbox(
        "Animation intensity", ["Full", "Reduced", "Off"],
        index=["Full", "Reduced", "Off"].index(st.session_state.get("sensory_animations", "Full")))
    prefs["sensory_theme"] = st.selectbox(
        "Theme", ["Midnight Aurora", "Light Aurora"],
        index=["Midnight Aurora", "Light Aurora"].index(st.session_state.get("sensory_theme", "Midnight Aurora")))
    if st.button("💾 Save preferences", type="primary"):
        for k, v in prefs.items():
            st.session_state[k] = v
        persistence.save_preferences(prefs)
        st.success("Preferences saved for your next visits on this device.")
        # Re-run the app shell so global theme/animation CSS reflects settings immediately.
        st.rerun()

    favourites = st.session_state.get("favourite_badges") or []
    st.markdown("#### 📌 Pinned badges")
    if favourites:
        st.write(", ".join(favourites).replace("_", " ").title())
        if st.button("Clear pinned badges"):
            for bid in list(favourites):
                persistence.set_favourite(bid, False)
            st.session_state["favourite_badges"] = []
            st.rerun(scope="fragment")
    else:
        st.caption("Pin badges from the Achievements section to show them off here.")

    st.markdown("#### 🔒 Privacy & stored data")
    storage = get_storage()
    if storage.is_persistent:
        st.write(
            "SEMORA stores **only on this device** (local SQLite): your achievement unlocks and pinned "
            "badges, pinned and recently opened PSG portals, announcement history with read states, daily "
            "attendance/GPA snapshots (counts and percentages per subject/semester), and the preferences "
            "above. Students are keyed by a hashed "
            "roll number — your **password is never stored**, and no academic record leaves this machine.")
        st.caption("On Streamlit Cloud the filesystem is ephemeral: this database resets on redeploy/restart. "
                   "True cloud/cross-device persistence needs an external database (the storage layer is "
                   "built to swap one in without rewriting app logic).")
    else:
        st.write("⚠️ Local database unavailable right now — SEMORA is running session-only and nothing "
                 "is being stored. Everything still works; it just resets when the session ends.")
    if st.button("🗑️ Delete all my stored SEMORA history"):
        deleted = persistence.delete_all_student_data()
        st.success("Stored history deleted." + ("" if deleted else " (session-only mode: nothing was stored.)")
                   + " Note: badges may reappear if re-earned from your current live data.")
        st.rerun(scope="fragment")

    st.markdown("#### 🔗 Community")
    c1, c2 = st.columns(2)
    c1.link_button("⭐ Star SEMORA on GitHub", "https://github.com/varun4sid/autoTracc")
    c2.link_button("💬 Discussions & ideas", "https://github.com/varun4sid/autoTracc/discussions/new/choose")

    if st.button("Logout", type="primary"):
        st.session_state.page = "login_page"
        st.session_state.cgpa_available = False
        st.session_state.dashboard_section = "Dashboard"
        st.session_state["_persistence_loaded"] = False
        st.rerun()
