"""Reusable SEMORA presentation components.

Display-only helpers: they render HTML/markdown cards and never touch
scraping, calculations, or session-state contracts.
"""
import html
from urllib.parse import urlsplit

import streamlit as st


def _esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def brand_header():
    st.markdown(
        '<div class="semora-brand"><span class="semora-wordmark">SEMORA</span></div>'
        '<div class="semora-tagline">Your Academic Life, in Sync.</div>',
        unsafe_allow_html=True,
    )


def section_header(title, subtitle=None):
    sub = f'<div class="semora-section-sub">{_esc(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f'<div class="semora-page-heading"><div class="semora-section-title">{_esc(title)}</div>{sub}</div>',
        unsafe_allow_html=True,
    )


def kpi_card_html(label, value, sub=None):
    """Return a self-contained, escaped KPI card for responsive HTML grids."""
    sub_html = f'<div class="semora-kpi-sub">{_esc(sub)}</div>' if sub else ""
    return (
        f'<div class="semora-card semora-kpi-card"><div class="semora-card-title">{_esc(label)}</div>'
        f'<div class="semora-kpi-value">{_esc(value)}</div>{sub_html}</div>'
    )


def kpi_card(label, value, sub=None):
    st.markdown(kpi_card_html(label, value, sub), unsafe_allow_html=True)


def status_badge(text, kind="muted"):
    """kind: safe | caution | critical | new | muted"""
    allowed = {"safe", "caution", "critical", "new", "muted"}
    kind = kind if kind in allowed else "muted"
    return f'<span class="semora-badge semora-badge-{kind}">{_esc(text)}</span>'


def progress_bar(percent, danger=False):
    pct = max(0.0, min(100.0, float(percent or 0)))
    cls = "semora-progress-fill-danger" if danger else "semora-progress-fill"
    return f'<div class="semora-progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{pct:.1f}"><div class="{cls}" style="width:{pct:.1f}%"></div></div>'


def info_card(title, body_html):
    """Render a card with trusted, caller-constructed HTML body content."""
    st.markdown(
        f'<div class="semora-card"><div class="semora-card-title">{_esc(title)}</div>'
        f'<div>{body_html}</div></div>',
        unsafe_allow_html=True,
    )


def callout(title, body, kind="info"):
    """Render a safe semantic callout; kind is info, safe, caution or critical."""
    allowed = {"info", "safe", "caution", "critical"}
    kind = kind if kind in allowed else "info"
    icon = {"info": "ℹ", "safe": "✓", "caution": "!", "critical": "×"}[kind]
    modifier = "" if kind == "info" else f" semora-callout--{kind}"
    st.markdown(
        f'<div class="semora-callout{modifier}" role="status"><b>{icon} {_esc(title)}</b>'
        f'<div class="semora-muted" style="margin-top:0.25rem">{_esc(body)}</div></div>',
        unsafe_allow_html=True,
    )


def empty_state(title, body):
    st.markdown(
        f'<div class="semora-card semora-empty-state">'
        f'<div style="font-size:1.02rem;font-weight:700">{_esc(title)}</div>'
        f'<div class="semora-muted" style="margin-top:0.35rem">{_esc(body)}</div></div>',
        unsafe_allow_html=True,
    )


def friendly_note(text):
    st.markdown(f'<div class="semora-caption">{_esc(text)}</div>', unsafe_allow_html=True)


PLACEMENT_CHRONICLES_URL = "https://placement-chronicles.vercel.app/login"
PSG_CAMPUS_MAP_URL = "https://www.psgtech.edu/files/Campus-Map.jpg"


def placement_chronicles_card():
    """Display-only card linking to the external Placement Chronicles portal."""
    st.markdown(
        '<div class="semora-card semora-ext-card"><div class="semora-ext-body">'
        '<div class="semora-ext-title">Placement Chronicles</div>'
        '<div class="semora-ext-desc">Explore PSG Tech placement experiences, interview questions and company insights.</div>'
        f'<a class="semora-cta" href="{PLACEMENT_CHRONICLES_URL}" target="_blank" '
        'rel="noopener noreferrer">Explore placements ↗</a></div></div>',
        unsafe_allow_html=True,
    )


def campus_map_card(url=PSG_CAMPUS_MAP_URL):
    """Official PSG map thumbnail and external link; no local image copy."""
    parsed = urlsplit(str(url or ""))
    if parsed.scheme != "https" or parsed.hostname != "www.psgtech.edu":
        url = PSG_CAMPUS_MAP_URL
    safe_url = _esc(url)
    st.markdown(
        '<div class="semora-card semora-campus-map-card">'
        f'<a class="semora-campus-map-thumb" href="{safe_url}" target="_blank" '
        'rel="noopener noreferrer" aria-label="View the PSG Campus Map in a new tab">'
        f'<img src="{safe_url}" alt="PSG campus map thumbnail" loading="lazy" '
        'referrerpolicy="no-referrer" onerror="this.remove()"></a>'
        '<div class="semora-campus-map-body"><div class="semora-campus-map-title">Explore PSG Campus</div>'
        '<div class="semora-campus-map-desc">Find buildings, departments, laboratories and important locations across campus.</div>'
        f'<a class="semora-cta" href="{safe_url}" target="_blank" rel="noopener noreferrer">View campus map ↗</a>'
        '</div></div>',
        unsafe_allow_html=True,
    )
