"""Central stylesheet loader and user-selectable theme tokens."""
from pathlib import Path

import streamlit as st

_CSS_PATH = Path(__file__).resolve().parents[2] / "assets" / "app.css"

_LIGHT_OVERRIDES = """
<style>
:root, [data-testid="stAppViewContainer"] {
    --sm-bg: #EEF2FA;
    --sm-bg-elevated: #FFFFFF;
    --sm-surface: rgba(255,255,255,0.94);
    --sm-surface-hover: #F8FAFF;
    --sm-border: rgba(15,23,42,0.13);
    --sm-border-strong: rgba(109,74,255,0.46);
    --sm-text: #0F172A;
    --sm-text-muted: #475569;
    --sm-text-subtle: #64748B;
    --sm-accent: #6D4AFF;
    --sm-accent-strong: #5B35DF;
    --sm-accent-soft: rgba(109,74,255,0.12);
    --sm-cyan: #0891B2;
    --sm-safe: #0F766E;
    --sm-caution: #92400E;
    --sm-critical: #B91C1C;
    --sm-safe-bg: rgba(13,148,136,0.13);
    --sm-caution-bg: rgba(217,119,6,0.13);
    --sm-critical-bg: rgba(220,38,38,0.11);
    --sm-grid: rgba(15,23,42,0.12);
    color: var(--sm-text);
    background: radial-gradient(840px 440px at 8% -12%, rgba(139,92,246,0.09), transparent 62%), #EEF2FA;
}
[data-testid="stSidebar"] {
    --sm-bg: #F8FAFF;
    --sm-bg-elevated: #FFFFFF;
    --sm-surface: rgba(255,255,255,0.96);
    --sm-surface-hover: #EEF2FA;
    --sm-border: rgba(15,23,42,0.13);
    --sm-border-strong: rgba(109,74,255,0.46);
    --sm-text: #0F172A;
    --sm-text-muted: #475569;
    --sm-text-subtle: #64748B;
    --sm-accent: #6D4AFF;
    --sm-accent-strong: #5B35DF;
    --sm-accent-soft: rgba(109,74,255,0.12);
    --sm-cyan: #0891B2;
    --sm-safe: #0F766E;
    --sm-caution: #92400E;
    --sm-critical: #B91C1C;
    --sm-safe-bg: rgba(13,148,136,0.13);
    --sm-caution-bg: rgba(217,119,6,0.13);
    --sm-critical-bg: rgba(220,38,38,0.11);
    background: #F8FAFF;
    color: #0F172A;
}
[data-testid="stAppViewContainer"] { color: #0F172A; }
[data-testid="stAppViewContainer"] h1,
[data-testid="stAppViewContainer"] h2,
[data-testid="stAppViewContainer"] h3,
[data-testid="stAppViewContainer"] h4,
[data-testid="stAppViewContainer"] h5,
[data-testid="stAppViewContainer"] h6,
[data-testid="stAppViewContainer"] [data-heading-text] {
    color: #0F172A !important;
}
[data-testid="stAppViewContainer"] p,
[data-testid="stAppViewContainer"] li,
[data-testid="stAppViewContainer"] label,
[data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"] {
    color: #0F172A;
}
[data-testid="stAppViewContainer"] .semora-brand,
[data-testid="stAppViewContainer"] .semora-ext-title,
[data-testid="stAppViewContainer"] .semora-campus-map-title,
.semora-portal-name, .semora-smart-subject, .semora-weekend-meme,
.semora-kpi-value, .semora-section-title, .semora-schedule-slot-title {
    color: #0F172A !important;
}
.semora-tagline, .semora-muted, .semora-caption, .semora-section-sub,
.semora-kpi-sub, .semora-card-title, .semora-smart-meta,
.semora-smart-countdown, .semora-schedule-slot-meta, .semora-eyebrow,
.semora-portal-desc, .semora-campus-map-desc, .semora-ext-desc,
.semora-sidebar-footer { color: #475569 !important; }
.semora-card b, .semora-card strong, .semora-callout b { color: #0F172A !important; }
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input,
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stMultiSelect"] [data-baseweb="select"] > div {
    background: rgba(255,255,255,0.96) !important;
    color: #0F172A !important;
    border-color: rgba(15,23,42,0.18) !important;
}
[data-testid="stSelectbox"] input, [data-testid="stMultiSelect"] input,
[data-testid="stSelectbox"] [role="combobox"], [data-testid="stMultiSelect"] [role="combobox"] {
    color: #0F172A !important;
}
[data-testid="stSelectbox"] [role="combobox"],
[data-testid="stMultiSelect"] [role="combobox"] {
    background: #FFFFFF !important;
}
[data-testid="stBaseButton-secondary"] { color: #0F172A; }
[data-testid="stBaseButton-primary"] { color: #FFFFFF !important; }
[data-testid="stDataFrame"] { color-scheme: light; }
[data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p,
[data-testid="stTextInput"] label, [data-testid="stTextInput"] label p {
    color: #0F172A !important;
}
.semora-badge-new { color: #5B21B6; }
.semora-rarity-epic { color: #6D28D9; }
</style>
"""


def _pref(key, default):
    try:
        return st.session_state.get(key, default)
    except Exception:
        return default


def load_css():
    try:
        css = _CSS_PATH.read_text(encoding="utf-8")
    except OSError:
        return
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

    animations = _pref("sensory_animations", "Full")
    if animations == "Off":
        st.markdown(
            "<style>*,*::before,*::after{animation:none!important;transition:none!important}</style>",
            unsafe_allow_html=True)
    elif animations == "Reduced":
        st.markdown(
            "<style>*,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important}</style>",
            unsafe_allow_html=True)

    if _pref("sensory_theme", "Midnight Aurora") == "Light Aurora":
        st.markdown(_LIGHT_OVERRIDES, unsafe_allow_html=True)
