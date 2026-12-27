import html

import streamlit as st

from src import persistence, sensory
from src.achievements import evaluate_all
from src.intelligence import subject_scores
from src.ui.components import section_header, progress_bar, status_badge, empty_state


def collect_badges():
    """Evaluate badges from verified session data (single source of truth)."""
    scores = subject_scores(
        attendance_data=st.session_state.get("attendance_data") or None,
        completed_courses_list=st.session_state.get("completed_courses_list"),
        internals_theory=st.session_state.get("internals_theory"),
        internals_secondary=st.session_state.get("internals_secondary"),
        course_map=st.session_state.get("course_map"),
        current_courses=st.session_state.get("current_courses"),
    )
    return evaluate_all(
        attendance_data=st.session_state.get("attendance_data") or None,
        cgpa_data=st.session_state.get("cgpa_data") or None,
        completed_courses_list=st.session_state.get("completed_courses_list"),
        internals_theory=st.session_state.get("internals_theory"),
        internals_secondary=st.session_state.get("internals_secondary"),
        scores=scores,
        attendance_history=st.session_state.get("_attendance_history") or [],
    )


def record_unlocks(badges):
    """Persist unlocks (DB + session); celebrate each badge exactly once.

    A badge stored in a previous session is loaded into the celebrated set
    at login, so balloons/sound only fire for genuinely new unlocks.
    """
    dates = st.session_state.setdefault("achievement_unlock_dates", {})
    celebrated = st.session_state.setdefault("achievement_celebrated", [])
    from datetime import date
    fresh = []
    for b in badges:
        if not b["unlocked"]:
            continue
        created, when, persistent = persistence.record_badge(b)
        if b["id"] not in dates:
            try:
                pretty = date.fromisoformat(when).strftime("%d %b %Y")
            except Exception:
                pretty = when
            dates[b["id"]] = pretty
        if b["id"] not in celebrated:
            celebrated.append(b["id"])
            if created or not persistent:
                fresh.append(b)
    if fresh:
        st.balloons()
        st.success(f"🏅 Achievement unlocked: {', '.join(b['name'] for b in fresh)}! Keep cooking.")
        sensory.play_event("achievement", "ach-" + "-".join(b["id"] for b in fresh))
    return fresh


def _badge_card(badge, dates):
    pinned = badge["id"] in (st.session_state.get("favourite_badges") or [])
    rarity = badge.get("rarity") if badge.get("rarity") in {"common", "rare", "epic", "legendary"} else "common"
    lock_cls = "" if badge["unlocked"] else " semora-ach-locked"
    stars = {"common": "● Common", "rare": "● Rare", "epic": "● Epic", "legendary": "● Legendary"}[rarity]
    esc = lambda value: html.escape(str(value if value is not None else ""), quote=True)
    extra = ""
    if badge["unlocked"]:
        extra = f'<div class="semora-caption">Unlocked {esc(dates.get(badge["id"], ""))}</div>'
    elif badge["progress"] is not None:
        extra = progress_bar(badge["progress"] * 100) + \
            f'<div class="semora-caption">{badge["progress"] * 100:.0f}% there — {esc(badge.get("detail"))}</div>'
    else:
        extra = f'<div class="semora-caption">{esc(badge.get("detail"))}</div>'
    level = f' · {esc(badge["level"])}' if badge.get("level") and badge["level"] != "—" else ""
    pin = "📌 Pinned" if pinned else ""
    st.markdown(
        f'<div class="semora-card semora-rarity-{rarity}{lock_cls}">'
        f'<div class="semora-ach-icon">{esc(badge.get("icon"))}</div>'
        f'<div style="font-weight:700; font-size:1.02rem; margin-top:0.3rem;">{esc(badge.get("name"))}</div>'
        f'<div class="semora-caption">{stars} · {esc(badge.get("category"))}{level} {pin}</div>'
        f'<div class="semora-muted" style="margin:0.35rem 0;">{esc(badge.get("description"))}</div>'
        f'{extra}</div>',
        unsafe_allow_html=True,
    )
    return pinned


@st.fragment
def achievementsTab():
    section_header("🏅 Achievements", "Proof you're locked in. Every badge here is earned from your real academic data.")
    badges = collect_badges()
    record_unlocks(badges)
    dates = st.session_state.get("achievement_unlock_dates") or {}
    unlocked = [b for b in badges if b["unlocked"]]
    favourites = st.session_state.get("favourite_badges") or []

    c1, c2, c3 = st.columns(3)
    c1.metric("Badges unlocked", f"{len(unlocked)} / {len(badges)}")
    c2.metric("Pinned favourites", len(favourites))
    c3.metric("Rarest owned", _rarest(unlocked))

    cats = ["All"] + sorted({b["category"] for b in badges})
    chosen = st.radio("Category", cats, index=0, horizontal=True, key="achievement_category")
    visible = [b for b in badges if chosen in (None, "All") or b["category"] == chosen]

    groups = [
        ("Unlocked", [b for b in visible if b["unlocked"]]),
        ("In Progress", [b for b in visible if not b["unlocked"] and b["progress"]]),
        ("Locked", [b for b in visible if not b["unlocked"] and not b["progress"]]),
    ]
    for label, items in groups:
        if not items:
            continue
        st.markdown(f"#### {label}")
        for i in range(0, len(items), 2):
            row = items[i:i + 2]
            cols = st.columns(2)
            for col, badge in zip(cols, row):
                with col:
                    pinned = _badge_card(badge, dates)
                    st.markdown('<div class="semora-card-action-gap"></div>', unsafe_allow_html=True)
                    if st.button("📌 Unpin" if pinned else "📌 Pin favourite",
                                 key=f"pin_{badge['id']}", use_container_width=True):
                        favs = st.session_state.setdefault("favourite_badges", [])
                        if badge["id"] in favs:
                            favs.remove(badge["id"])
                            persistence.set_favourite(badge["id"], False)
                        else:
                            favs.append(badge["id"])
                            persistence.set_favourite(badge["id"], True)
                        st.rerun(scope="fragment")

    if not visible:
        empty_state("Nothing here yet", "No badges match this category.")
    st.caption("Unlocks, dates and pinned favourites persist across visits on this device "
               "(local SQLite — see Profile & Settings for what's stored and how to delete it).")


def _rarest(unlocked):
    order = {"legendary": 3, "epic": 2, "rare": 1, "common": 0}
    if not unlocked:
        return "—"
    return max(unlocked, key=lambda b: order[b["rarity"]])["rarity"].title()
