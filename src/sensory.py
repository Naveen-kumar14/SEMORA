"""SEMORA sensory effects — sound + haptics, honest about browser limits.

Implementation: a 0-height Streamlit HTML component containing a small
WebAudio oscillator chime and/or navigator.vibrate() call. No audio
assets, no external APIs. Events are deduplicated by event_id in session
state so reruns never replay them. Browsers may block AudioContext
without a user gesture and most desktops have no vibration motor — the
JS feature-detects and no-ops silently; we never claim otherwise.
"""
import streamlit as st
import streamlit.components.v1 as components

# Event -> (tone frequencies Hz, duration s each, vibration pattern)
EVENTS = {
    "login": ([523.25, 659.25, 783.99], 0.09, [35]),
    "achievement": ([659.25, 783.99, 1046.5], 0.10, [40, 60, 40]),
    "announcement": ([880.0], 0.18, [25]),
}

PREF_DEFAULTS = {
    "sensory_sound": True,
    "sensory_volume": 70,          # 0-100
    "sensory_haptics": True,
    "sensory_animations": "Full",  # Full | Reduced | Off
    "sensory_theme": "Midnight Aurora",
}


def get_prefs():
    prefs = dict(PREF_DEFAULTS)
    for key, default in PREF_DEFAULTS.items():
        try:
            prefs[key] = st.session_state.get(key, default)
        except Exception:
            prefs[key] = default
    prefs["sensory_volume"] = max(0, min(100, int(prefs["sensory_volume"] or 0)))
    return prefs


def should_play(event_id, played_ids, prefs):
    """Play at most once per event, and only if sound or haptics enabled."""
    if not event_id or event_id in (played_ids or set()):
        return False
    return bool(prefs.get("sensory_sound") or prefs.get("sensory_haptics"))


def build_html(event, sound=True, volume=70, haptic=True):
    tones, tone_len, pattern = EVENTS.get(event, EVENTS["announcement"])
    gain = max(0.0, min(1.0, int(volume) / 100.0)) * 0.15
    tones_js = ", ".join(str(t) for t in tones)
    vibrate_js = f"navigator.vibrate({pattern});" if haptic else ""
    sound_js = ""
    if sound:
        sound_js = f"""
        var Ctx = window.AudioContext || window.webkitAudioContext;
        if (Ctx) {{
            var ctx = new Ctx();
            var master = ctx.createGain(); master.gain.value = {gain:.3f};
            master.connect(ctx.destination);
            var freqs = [{tones_js}];
            freqs.forEach(function(f, i) {{
                var o = ctx.createOscillator(), g = ctx.createGain();
                o.type = 'sine'; o.frequency.value = f;
                var t0 = ctx.currentTime + i * {tone_len};
                g.gain.setValueAtTime(0, t0);
                g.gain.linearRampToValueAtTime(1, t0 + 0.02);
                g.gain.exponentialRampToValueAtTime(0.001, t0 + {tone_len} + 0.12);
                o.connect(g); g.connect(master);
                o.start(t0); o.stop(t0 + {tone_len} + 0.15);
            }});
            if (ctx.state === 'suspended' && ctx.resume) ctx.resume();
        }}"""
    return f"""<script>
    try {{
        if ({str(haptic).lower()} && ('vibrate' in navigator)) {{ {vibrate_js} }}
        {sound_js}
    }} catch (e) {{}}
    </script>"""


def play_event(event, event_id, prefs=None):
    """Render the one-shot effect component if this event hasn't played."""
    prefs = prefs or get_prefs()
    played = st.session_state.setdefault("sensory_played", [])
    if not should_play(event_id, set(played), prefs):
        return False
    played.append(event_id)
    html = build_html(event, sound=bool(prefs["sensory_sound"]),
                      volume=prefs["sensory_volume"], haptic=bool(prefs["sensory_haptics"]))
    components.html(html, height=0, width=0)
    return True


def render_pending():
    """Play a queued one-shot event (e.g. login success set by login page)."""
    pending = st.session_state.pop("sensory_pending", None)
    if pending:
        event, event_id = pending
        play_event(event, event_id)
