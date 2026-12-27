# SEMORA

**Your Academic Life, in Sync.**

SEMORA (Midnight Aurora edition) is an intelligent academic companion for PSG College of Technology students: attendance intelligence with a smart bunk calculator, GPA/CGPA analytics, weak-subject detection, a persistent achievement system, examination tracking with timetable-change announcements, and one-click feedback autofill — wrapped in a premium Liquid Glass interface.

Live app: https://autotracc.streamlit.app

## What it does

- **Login** with Studzone credentials (never stored) and real-time fetch of your academic data.
- **Attendance Intelligence** — subject-wise eligibility, safe bunks, recovery classes, SAFE/CAUTION/CRITICAL status, historical trends and a what-if simulator, all computed from actual class counts.
- **GPA & CGPA Analytics** — semester progression charts and a target CGPA simulator using editable expected grades.

- **Achievements** — 17 badges across Attendance, Academic, GPA/CGPA and Special categories with rarity tiers, progress tracking, pinned favourites and persistent unlocks.
- **Examination Centre & Announcements** — CAT/semester timetables and seating; new or changed timetables (content-hash compared) become persistent announcements with unread tracking. Checks run on sign-in and every 15 minutes while the app is open.
- **Feedback Automation** — one-click Intermediate and End-Semester feedback autofill.

## Privacy & storage

SEMORA never stores your Studzone password. On your own machine it keeps a local SQLite database (`data/semora.db`, git-ignored) keyed by a **hashed** roll number, containing only: achievement unlocks/pins, announcement history + read states, daily attendance/GPA snapshots, and your preferences (sound, haptics, animations, theme, attendance threshold). You can delete all of it anytime in **Profile & Settings → Delete all my stored SEMORA history**.

> Deployment note: SQLite needs a persistent writable filesystem. On Streamlit Community Cloud the filesystem is ephemeral, so the local DB resets on redeploy/restart there. Cross-device/cloud persistence requires an external database — the storage layer (`src/storage.py`) is an abstraction built to swap one in without rewriting app logic. Background timetable monitoring while the app is closed likewise requires an external scheduler; SEMORA does not fake it.

## Local setup

Requires **Python 3.11–3.12** (the pinned `pandas==2.2.3` has no wheels for Python 3.13+).

```bash
git clone https://github.com/varun4sid/autoTracc.git
cd autoTracc
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open the local URL shown in the terminal (usually http://localhost:8501).

Optional environment variables:
- `SEMORA_DB_PATH` — custom SQLite location (default `data/semora.db`)
- `SEMORA_KEY_SALT` — extra salt for the student-key hash (or set it in `.streamlit/secrets.toml`)

## How it works

Credentials are validated against the official Studzone portals, academic pages are fetched and parsed with `requests` + BeautifulSoup, computations run in `src/` (untouched, verified business logic), and SEMORA's intelligence layer (`src/intelligence.py`, `src/history.py`, `src/achievements.py`, `src/monitor.py`) derives trends, badges and recommendations from verified data only. Persistence lives behind `src/storage.py` (SQLite via `src/database.py`); if the database is unavailable the app gracefully falls back to session-only mode.

## Project structure

- `app.py` — entry point, theming, routing
- `pages/` — login, processing, dashboard shell (sidebar navigation)
- `src/tabs/` — the nine SEMORA sections
- `src/attendance.py`, `src/cgpa.py`, `src/exams.py`, `src/internals.py`, `src/feedback.py`, `src/pagerequests.py` — Studzone scraping & calculations (preserved)
- `src/intelligence.py` — smart bunk, subject scores, recommendations
- `src/history.py` — snapshots, trends, comeback detection
- `src/achievements.py` — 17-badge rules engine
- `src/monitor.py` + `src/announcements.py` — timetable change detection
- `src/storage.py` + `src/database.py` — SQLite persistence abstraction
- `src/sensory.py` — sound/haptics effects
- `src/ui/` + `assets/app.css` — Liquid Glass design system
- `tests/` — unit + mocked-portal regression tests (`python -m unittest discover -s tests -v`)

## Limitations

- Depends on PSG portal availability and HTML structure; scraping may break when portal markup changes.
- CAT Crusher and similar badges requiring CAT-level marks stay locked until the portal exposes that granularity — combined CA marks are never misrepresented as CAT scores.
- Sound requires a prior browser gesture (autoplay policy); vibration works only on supported Android browsers. iOS/desktop support is limited — effects no-op silently there.

## Acknowledgements & contributing

Thanks to Streamlit's Community Cloud for free hosting. Issues and ideas are welcome via GitHub discussions and pull requests.
