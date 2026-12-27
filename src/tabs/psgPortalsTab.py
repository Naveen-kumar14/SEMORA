"""🏫 PSG Portals tab — a centralized directory of PSG Tech's official websites.

SEMORA surface only: every card links to the original official website in a
new browser tab. Nothing is scraped, no APIs are integrated, no credentials
are stored, and no external website is modified.
"""

from __future__ import annotations

import html
import json
import streamlit as st
import streamlit.components.v1 as components

from src import persistence
from src.psg_portals import (
    CATEGORIES,
    INTRANET,
    Portal,
    all_portals,
)
from src.ui.components import section_header


def _launch_pending() -> str | None:
    """If an Open Portal click requested a new tab, launch it now.

    Tries window.open() on render (the user's button click triggered the
    rerun) and always returns the URL so a guaranteed anchor fallback can be
    shown in case a popup blocker suppresses the script.
    """
    url = st.session_state.pop("_psg_launch_url", None)
    if url:
        components.html(
            f"<script>window.open({json.dumps(url)}, '_blank', 'noopener noreferrer');</script>",
            height=0,
        )
    return url


def _open_portal(portal: Portal):
    """Record the open (frequently/recently) and request a new-tab launch."""
    persistence.record_portal_opened(portal.id)
    recents = [portal.id] + [
        r for r in (st.session_state.get("psg_recent_portals") or []) if r != portal.id
    ]
    st.session_state["psg_recent_portals"] = recents[:10]
    st.session_state["_psg_launch_url"] = portal.url
    st.rerun()


def _toggle_favourite(portal: Portal, pinned: bool):
    persistence.set_portal_favourite(portal.id, not pinned)
    favs = list(st.session_state.get("psg_portal_favourites") or [])
    if not pinned:
        favs.append(portal.id)
    else:
        favs = [f for f in favs if f != portal.id]
    st.session_state["psg_portal_favourites"] = favs
    st.rerun()


def _favourites() -> set[str]:
    return set(st.session_state.get("psg_portal_favourites") or [])


def _card(portal: Portal, fav_set: set[str]):
    pinned = portal.id in fav_set
    esc = lambda value: html.escape(str(value if value is not None else ""), quote=True)
    st.markdown(
        '<div class="semora-portal-card">'
        '<div class="semora-portal-head">'
        f'<span class="semora-portal-icon">{esc(portal.icon)}</span>'
        f'<h3 class="semora-portal-name">{esc(portal.name)} '
        '<span class="semora-ext">↗</span></h3>'
        "</div>"
        f'<p class="semora-portal-desc">{esc(portal.description)}</p>',
        unsafe_allow_html=True,
    )
    # Category + intranet badges.
    badges = f'<span class="semora-portal-cat">{esc(portal.category)}</span>'
    if portal.intranet:
        badges += (
            '<span class="semora-badge-intranet">'
            "INTRANET / CAMPUS NETWORK REQUIRED</span>"
        )
    st.markdown(f'<div style="display:flex; gap:0.5rem; margin-bottom:0.6rem;">{badges}</div>',
                unsafe_allow_html=True)
    c1, c2 = st.columns([1, 2])
    with c1:
        label = "★ Unpin" if pinned else "☆ Pin"
        if st.button(label, key=f"psg_fav_{portal.id}", use_container_width=True,
                     help="Pin to quick access"):
            _toggle_favourite(portal, pinned)
    with c2:
        if st.button("Open ↗", key=f"psg_open_{portal.id}", use_container_width=True,
                     type="primary"):
            _open_portal(portal)
    st.markdown("</div>", unsafe_allow_html=True)


def _controls():
    c_search, c_cat, c_pin = st.columns([2, 2, 1])
    with c_search:
        st.text_input(
            "Search portals",
            placeholder="Search by name, description or category…",
            key="psg_search",
            label_visibility="collapsed",
        )
    with c_cat:
        st.pills(
            "Category",
            ["All"] + CATEGORIES,
            selection_mode="single",
            default="All",
            key="psg_category",
            label_visibility="collapsed",
        )
    with c_pin:
        st.toggle("Pinned only", value=False, key="psg_pinned_only")


def _filtered_portals(fav_set: set[str]):
    query = (st.session_state.get("psg_search") or "").strip().lower()
    category = st.session_state.get("psg_category") or "All"
    pinned_only = bool(st.session_state.get("psg_pinned_only"))
    out = []
    for portal in all_portals():
        if category != "All" and portal.category != category:
            continue
        if pinned_only and portal.id not in fav_set:
            continue
        if query and query not in (
                portal.name + " " + portal.description + " " + portal.category).lower():
            continue
        out.append(portal)
    return out


def _recent_chips():
    recents = st.session_state.get("psg_recent_portals") or []
    if not recents:
        return
    st.markdown("#### 🕓 Recently opened")
    cols = st.columns(min(len(recents), 6))
    for i, pid in enumerate(recents[:6]):
        portal = _by_id(pid)
        if not portal:
            continue
        with cols[i]:
            if st.button(f"↻ {portal.name}", key=f"psg_recent_{portal.id}",
                         use_container_width=True):
                _open_portal(portal)


def _quick_access(fav_set: set[str]):
    pinned = [p for p in all_portals() if p.id in fav_set]
    if not pinned:
        return
    st.markdown("#### ⚡ Quick access — your pinned portals")
    cols = st.columns(min(len(pinned), 4))
    for i, portal in enumerate(pinned[:4]):
        with cols[i]:
            st.markdown(
                f'<div class="semora-portal-card" style="padding:0.65rem 0.8rem;">'
                f'<div class="semora-portal-head">'
                f'<span class="semora-portal-icon">{html.escape(str(portal.icon), quote=True)}</span>'
                f'<div class="semora-portal-name" style="font-size:0.88rem;">{html.escape(str(portal.name), quote=True)}</div>'
                f"</div></div>", unsafe_allow_html=True)
            if st.button("Open ↗", key=f"psg_quick_{portal.id}", use_container_width=True,
                         type="primary"):
                _open_portal(portal)


def _by_id(portal_id: str) -> Portal | None:
    for p in all_portals():
        if p.id == portal_id:
            return p
    return None


@st.fragment
def psgPortalsTab():
    launched = _launch_pending()
    section_header(
        "🏫 PSG Portals",
        "One gateway to PSG Tech's digital ecosystem. "
        "Every card opens the official website in a new tab.",
    )
    if launched:
        st.info("Opening in a new tab…")
        st.markdown(
            f'<a href="{launched}" target="_blank" rel="noopener noreferrer" '
            f'class="semora-btn-open">Open portal ↗</a>',
            unsafe_allow_html=True,
        )
        st.write("")

    fav_set = _favourites()
    _controls()
    st.write("")

    _recent_chips()
    if st.session_state.get("psg_recent_portals"):
        st.write("")
    _quick_access(fav_set)
    if fav_set:
        st.write("")

    results = _filtered_portals(fav_set)
    st.caption(f"{len(results)} portal(s)")
    if not results:
        st.markdown(
            '<div class="semora-portal-empty">No portals match your search and filters.</div>',
            unsafe_allow_html=True)
        return

    cols = st.columns(3)
    for i, portal in enumerate(results):
        with cols[i % 3]:
            _card(portal, fav_set)
