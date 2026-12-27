"""Session <-> storage glue for SEMORA P2.

Loads the signed-in student's persisted state into session state once,
captures today's academic snapshots, and writes user actions (pins,
reads, preferences, unlocks) back through the storage abstraction.
Every function is safe with NullStorage (session-only fallback).
"""
import streamlit as st

from src import history as history_mod
from src.storage import get_storage, student_key_for, today_str


def student_key():
    # Synthetic E2E identities must never create or read local student records.
    if st.session_state.get("_e2e_fixture_active"):
        return ""
    rollno = st.session_state.get("rollno") or ""
    return student_key_for(rollno) if rollno else ""


def load_persisted():
    if st.session_state.get("_persistence_loaded") or not student_key():
        return
    storage = get_storage()
    key = student_key()
    try:
        storage.touch_student(key)
        if storage.is_persistent:
            favs = storage.list_favourites(key)
            if favs:
                st.session_state["favourite_badges"] = favs
            stored = storage.list_achievements(key)
            if stored:
                dates = st.session_state.setdefault("achievement_unlock_dates", {})
                for bid, row in stored.items():
                    dates[bid] = _pretty_date(row["unlock_date"])
                celebrated = st.session_state.setdefault("achievement_celebrated", [])
                for bid in stored:
                    if bid not in celebrated:
                        celebrated.append(bid)
            anns, reads = storage.list_announcements(key)
            if anns:
                st.session_state["announcements"] = anns
                st.session_state["announcement_read_ids"] = reads
            for pref_key, value in storage.get_preferences(key).items():
                st.session_state[pref_key] = value
            st.session_state["_attendance_history"] = storage.attendance_history(key)
            st.session_state["_academic_history"] = storage.academic_history(key)
            st.session_state["psg_portal_favourites"] = storage.list_portal_favourites(key)
            st.session_state["psg_recent_portals"] = storage.list_recent_portals(key)
    except Exception:
        pass  # persistence must never break the app (DB failure fallback)
    st.session_state["_persistence_loaded"] = True


def capture_today():
    storage = get_storage()
    key = student_key()
    today = today_str()
    if not storage.is_persistent or not key:
        return
    if st.session_state.get("_snapshots_captured_on") == today:
        return
    try:
        history_mod.capture_snapshots(
            storage, key,
            attendance_data=st.session_state.get("attendance_data") or None,
            cgpa_data=st.session_state.get("cgpa_data") or None,
            course_map=st.session_state.get("course_map") or {},
            date=today)
        st.session_state["_attendance_history"] = storage.attendance_history(key)
        st.session_state["_academic_history"] = storage.academic_history(key)
        st.session_state["_snapshots_captured_on"] = today
    except Exception:
        pass


def record_badge(badge):
    """Returns (created, unlock_date_str, persistent)."""
    storage = get_storage()
    key = student_key()
    if not storage.is_persistent or not key:
        return False, today_str(), False
    try:
        created, when = storage.record_achievement(key, badge)
        return created, when, True
    except Exception:
        return False, today_str(), False


def set_favourite(badge_id, pinned):
    storage = get_storage()
    key = student_key()
    if storage.is_persistent and key:
        try:
            storage.set_favourite(key, badge_id, pinned)
        except Exception:
            pass


def persist_announcement(ann):
    """True if the announcement should surface in session.

    Persistent storage dedupes across sessions (same hash -> False);
    session-only mode always surfaces (session list already deduped).
    """
    storage = get_storage()
    key = student_key()
    if not storage.is_persistent or not key:
        return True
    try:
        return storage.record_announcement(key, ann)
    except Exception:
        return True


def persist_read(announcement_id):
    storage = get_storage()
    key = student_key()
    if storage.is_persistent and key:
        try:
            storage.mark_read(key, announcement_id)
        except Exception:
            pass


def persist_all_read():
    storage = get_storage()
    key = student_key()
    if storage.is_persistent and key:
        try:
            storage.mark_all_read(key)
        except Exception:
            pass


def save_preferences(prefs):
    storage = get_storage()
    key = student_key()
    if storage.is_persistent and key:
        try:
            for pref_key, value in prefs.items():
                storage.set_preference(key, pref_key, value)
        except Exception:
            pass


# ---------------------------------------------------------- PSG portals
def set_portal_favourite(portal_id, pinned):
    storage = get_storage()
    key = student_key()
    if not storage.is_persistent or not key:
        return
    try:
        storage.set_portal_favourite(key, portal_id, pinned)
    except Exception:
        pass


def list_portal_favourites():
    storage = get_storage()
    key = student_key()
    if not storage.is_persistent or not key:
        return []
    try:
        return storage.list_portal_favourites(key)
    except Exception:
        return []


def record_portal_opened(portal_id):
    storage = get_storage()
    key = student_key()
    if not storage.is_persistent or not key:
        return
    try:
        storage.record_portal_opened(key, portal_id)
    except Exception:
        pass


def list_recent_portals():
    storage = get_storage()
    key = student_key()
    if not storage.is_persistent or not key:
        return []
    try:
        return storage.list_recent_portals(key)
    except Exception:
        return []


def delete_all_student_data():
    storage = get_storage()
    key = student_key()
    deleted = False
    if key:
        try:
            deleted = storage.delete_student_data(key)
        except Exception:
            deleted = False
    st.session_state["announcements"] = []
    st.session_state["announcement_read_ids"] = []
    st.session_state["favourite_badges"] = []
    st.session_state["achievement_unlock_dates"] = {}
    st.session_state["achievement_celebrated"] = []
    st.session_state["_attendance_history"] = []
    st.session_state["_academic_history"] = []
    st.session_state["_snapshots_captured_on"] = None
    return deleted


def _pretty_date(iso_date):
    try:
        from datetime import datetime
        return datetime.strptime(iso_date, "%Y-%m-%d").strftime("%d %b %Y")
    except Exception:
        return iso_date
