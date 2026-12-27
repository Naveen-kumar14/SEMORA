"""SQLite schema + migrations for SEMORA persistence (Stage A).

Schema lives here; storage.py owns the storage abstraction (SQLite is the
default implementation — a durable external DB can replace it later
without touching business logic, per the P2 plan s2).

Privacy: passwords are NEVER stored. Students are keyed by a SHA-256 hash
of their roll number (see storage.student_key_for), never the raw value.
"""
import sqlite3
from pathlib import Path

CURRENT_VERSION = 2

_SCHEMA_V1 = [
    """
    CREATE TABLE IF NOT EXISTS students (
        student_key   TEXT PRIMARY KEY,
        created_at    TEXT NOT NULL,
        last_seen_at  TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS student_achievements (
        student_key  TEXT NOT NULL REFERENCES students(student_key),
        badge_id     TEXT NOT NULL,
        name         TEXT NOT NULL,
        category     TEXT NOT NULL,
        rarity       TEXT NOT NULL,
        unlock_date  TEXT NOT NULL,
        unlock_ts    TEXT NOT NULL,
        PRIMARY KEY (student_key, badge_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS student_favourites (
        student_key TEXT NOT NULL REFERENCES students(student_key),
        badge_id    TEXT NOT NULL,
        created_at  TEXT NOT NULL,
        PRIMARY KEY (student_key, badge_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS announcements (
        id            TEXT PRIMARY KEY,
        student_key   TEXT NOT NULL REFERENCES students(student_key),
        category      TEXT NOT NULL,
        title         TEXT NOT NULL,
        content_hash  TEXT NOT NULL,
        important     INTEGER NOT NULL DEFAULT 0,
        payload_json  TEXT NOT NULL,
        detected_at   TEXT NOT NULL,
        detected_on   TEXT NOT NULL,
        UNIQUE (student_key, category, content_hash)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS notification_states (
        student_key    TEXT NOT NULL REFERENCES students(student_key),
        announcement_id TEXT NOT NULL REFERENCES announcements(id),
        read_at        TEXT NOT NULL,
        PRIMARY KEY (student_key, announcement_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS attendance_snapshots (
        student_key    TEXT NOT NULL REFERENCES students(student_key),
        snapshot_date  TEXT NOT NULL,
        subject_code   TEXT NOT NULL,
        subject_name   TEXT NOT NULL,
        total          INTEGER NOT NULL,
        present        INTEGER NOT NULL,
        exempt_hours   INTEGER NOT NULL DEFAULT 0,
        absent         INTEGER NOT NULL DEFAULT 0,
        pct_physical   REAL,
        pct_exemption  REAL,
        pct_medical    REAL,
        PRIMARY KEY (student_key, snapshot_date, subject_code)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS academic_snapshots (
        student_key   TEXT NOT NULL REFERENCES students(student_key),
        snapshot_date TEXT NOT NULL,
        semester      INTEGER NOT NULL,
        gpa           REAL,
        cgpa          REAL,
        credits       REAL,
        PRIMARY KEY (student_key, snapshot_date, semester)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_preferences (
        student_key TEXT NOT NULL REFERENCES students(student_key),
        pref_key    TEXT NOT NULL,
        pref_value  TEXT NOT NULL,
        updated_at  TEXT NOT NULL,
        PRIMARY KEY (student_key, pref_key)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_ann_student ON announcements(student_key, detected_at)",
    "CREATE INDEX IF NOT EXISTS idx_att_student_subject ON attendance_snapshots(student_key, subject_code, snapshot_date)",
    "CREATE INDEX IF NOT EXISTS idx_acad_student_sem ON academic_snapshots(student_key, semester)",
    "CREATE INDEX IF NOT EXISTS idx_notify_student ON notification_states(student_key)",
]

_SCHEMA_V2 = [
    """
    CREATE TABLE IF NOT EXISTS student_portal_favourites (
        student_key TEXT NOT NULL REFERENCES students(student_key),
        portal_id   TEXT NOT NULL,
        created_at  TEXT NOT NULL,
        PRIMARY KEY (student_key, portal_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS student_recent_portals (
        student_key TEXT NOT NULL REFERENCES students(student_key),
        portal_id   TEXT NOT NULL,
        opened_at   TEXT NOT NULL,
        PRIMARY KEY (student_key, portal_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_portal_fav_student ON student_portal_favourites(student_key)",
    "CREATE INDEX IF NOT EXISTS idx_portal_recent_student ON student_recent_portals(student_key, opened_at)",
]

MIGRATIONS = {1: _SCHEMA_V1, 2: _SCHEMA_V2}


def default_db_path():
    import os
    env = os.environ.get("SEMORA_DB_PATH")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[1] / "data" / "semora.db"


def connect(path):
    path = Path(path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn):
    """Run migrations up to CURRENT_VERSION. Idempotent; safe to re-run."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    with conn:
        for target in range(version + 1, CURRENT_VERSION + 1):
            for statement in MIGRATIONS[target]:
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {target}")
    return CURRENT_VERSION
