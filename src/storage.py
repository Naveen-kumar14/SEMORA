"""SEMORA storage abstraction (Stage A).

Application logic talks to the Storage interface only. SQLiteStorage is
the default local implementation; NullStorage is the graceful fallback
(session-only behaviour) used automatically if the database cannot be
opened — the app must never crash because persistence failed.

Deployment note: SQLite needs a writable, persistent filesystem.
Streamlit Community Cloud's filesystem is ephemeral, so on Cloud this DB
survives only until redeploy/restart. Cross-device persistence requires
swapping in a durable external implementation of this same interface —
no business-logic changes needed.
"""
import hashlib
import json
import os
from datetime import datetime, timezone

from src import database


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today_str():
    return datetime.now().date().isoformat()


def student_key_for(rollno):
    """Privacy-conscious student identifier: salted SHA-256 of the roll no.

    The raw roll number is never stored. Set the SEMORA_KEY_SALT secret /
    env var to strengthen the hash for shared deployments.
    """
    salt = os.environ.get("SEMORA_KEY_SALT", "")
    if not salt:
        try:
            import streamlit as st
            salt = str(st.secrets.get("SEMORA_KEY_SALT", "")) if hasattr(st, "secrets") else ""
        except Exception:
            salt = ""
    raw = f"{salt}:{str(rollno or '').strip().upper()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class Storage:
    """Interface every storage backend implements."""
    is_persistent = False

    def init(self): ...
    def touch_student(self, key): ...
    def record_achievement(self, key, badge): ...          # -> (created, unlock_date)
    def list_achievements(self, key): ...                  # -> {badge_id: row}
    def set_favourite(self, key, badge_id, pinned): ...
    def list_favourites(self, key): ...                    # -> [badge_id]
    def record_announcement(self, key, ann): ...           # -> stored bool
    def list_announcements(self, key): ...                 # -> ([ann dict], [read ids])
    def mark_read(self, key, announcement_id): ...
    def mark_all_read(self, key): ...
    def record_attendance_snapshots(self, key, rows, date=None): ...  # -> count
    def attendance_history(self, key, subject_code=None): ...
    def record_academic_snapshots(self, key, rows, date=None): ...    # -> count
    def academic_history(self, key): ...
    def set_preference(self, key, pref_key, value): ...
    def get_preferences(self, key): ...                    # -> {key: value}
    def delete_student_data(self, key): ...

    # ---------------------------------------------------------- PSG portals
    def set_portal_favourite(self, key, portal_id, pinned): ...
    def list_portal_favourites(self, key): ...             # -> [portal_id]
    def record_portal_opened(self, key, portal_id): ...    # -> None
    def list_recent_portals(self, key): ...                # -> [portal_id], recent first


class NullStorage(Storage):
    """Session-only fallback: stores nothing, breaks nothing."""
    is_persistent = False

    def record_achievement(self, key, badge):
        return False, today_str()

    def list_achievements(self, key):
        return {}

    def list_favourites(self, key):
        return []

    def record_announcement(self, key, ann):
        return False

    def list_announcements(self, key):
        return [], []

    def record_attendance_snapshots(self, key, rows, date=None):
        return 0

    def attendance_history(self, key, subject_code=None):
        return []

    def record_academic_snapshots(self, key, rows, date=None):
        return 0

    def academic_history(self, key):
        return []

    def get_preferences(self, key):
        return {}

    def delete_student_data(self, key):
        return True

    def set_portal_favourite(self, key, portal_id, pinned): ...
    def list_portal_favourites(self, key): return []
    def record_portal_opened(self, key, portal_id): ...
    def list_recent_portals(self, key): return []


class SQLiteStorage(Storage):
    is_persistent = True

    def __init__(self, path=None):
        self.path = path or database.default_db_path()

    def _conn(self):
        return database.connect(self.path)

    def init(self):
        conn = self._conn()
        try:
            database.init_db(conn)
        finally:
            conn.close()
        return self

    def _ensure_student(self, conn, key):
        ts = now_iso()
        conn.execute(
            "INSERT INTO students (student_key, created_at, last_seen_at) VALUES (?, ?, ?) "
            "ON CONFLICT(student_key) DO UPDATE SET last_seen_at = excluded.last_seen_at",
            (key, ts, ts))

    def touch_student(self, key):
        if not key:
            return
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
        finally:
            conn.close()

    # ---------------------------------------------------------- achievements
    def record_achievement(self, key, badge):
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO student_achievements "
                    "(student_key, badge_id, name, category, rarity, unlock_date, unlock_ts) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (key, badge["id"], badge["name"], badge["category"], badge["rarity"],
                     today_str(), now_iso()))
                created = cur.rowcount > 0
                row = conn.execute(
                    "SELECT unlock_date FROM student_achievements "
                    "WHERE student_key = ? AND badge_id = ?", (key, badge["id"])).fetchone()
                return created, (row["unlock_date"] if row else today_str())
        finally:
            conn.close()

    def list_achievements(self, key):
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT badge_id, name, category, rarity, unlock_date FROM student_achievements "
                "WHERE student_key = ?", (key,)).fetchall()
            return {r["badge_id"]: dict(r) for r in rows}
        finally:
            conn.close()

    def set_favourite(self, key, badge_id, pinned):
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
                if pinned:
                    conn.execute(
                        "INSERT OR IGNORE INTO student_favourites VALUES (?, ?, ?)",
                        (key, badge_id, now_iso()))
                else:
                    conn.execute(
                        "DELETE FROM student_favourites WHERE student_key = ? AND badge_id = ?",
                        (key, badge_id))
        finally:
            conn.close()

    def list_favourites(self, key):
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT badge_id FROM student_favourites WHERE student_key = ? ORDER BY created_at",
                (key,)).fetchall()
            return [r["badge_id"] for r in rows]
        finally:
            conn.close()

    # ---------------------------------------------------------- announcements
    def record_announcement(self, key, ann):
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO announcements "
                    "(id, student_key, category, title, content_hash, important, payload_json, detected_at, detected_on) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (ann["id"], key, ann["category"], ann["title"], ann["hash"],
                     1 if ann.get("important") else 0,
                     json.dumps({"rows": ann.get("rows", [])}),
                     ann.get("detected_at", now_iso()), ann.get("detected_on", today_str())))
                return cur.rowcount > 0
        finally:
            conn.close()

    def list_announcements(self, key):
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM announcements WHERE student_key = ? ORDER BY detected_at DESC",
                (key,)).fetchall()
            read = conn.execute(
                "SELECT announcement_id FROM notification_states WHERE student_key = ?",
                (key,)).fetchall()
            anns = []
            for r in rows:
                anns.append({
                    "id": r["id"], "category": r["category"], "title": r["title"],
                    "hash": r["content_hash"], "important": bool(r["important"]),
                    "rows": json.loads(r["payload_json"]).get("rows", []),
                    "detected_at": r["detected_at"], "detected_on": r["detected_on"],
                })
            return anns, [r["announcement_id"] for r in read]
        finally:
            conn.close()

    def mark_read(self, key, announcement_id):
        conn = self._conn()
        try:
            with conn:
                conn.execute(
                    "INSERT OR IGNORE INTO notification_states VALUES (?, ?, ?)",
                    (key, announcement_id, now_iso()))
        finally:
            conn.close()

    def mark_all_read(self, key):
        conn = self._conn()
        try:
            with conn:
                conn.execute(
                    "INSERT OR IGNORE INTO notification_states "
                    "SELECT ?, id, ? FROM announcements WHERE student_key = ?",
                    (key, now_iso(), key))
        finally:
            conn.close()

    # ---------------------------------------------------------- snapshots
    def record_attendance_snapshots(self, key, rows, date=None):
        date = date or today_str()
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
                conn.executemany(
                    "INSERT INTO attendance_snapshots "
                    "(student_key, snapshot_date, subject_code, subject_name, total, present, "
                    " exempt_hours, absent, pct_physical, pct_exemption, pct_medical) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(student_key, snapshot_date, subject_code) DO UPDATE SET "
                    "subject_name=excluded.subject_name, total=excluded.total, present=excluded.present, "
                    "exempt_hours=excluded.exempt_hours, absent=excluded.absent, "
                    "pct_physical=excluded.pct_physical, pct_exemption=excluded.pct_exemption, "
                    "pct_medical=excluded.pct_medical",
                    [(key, date, r["code"], r["name"], r["total"], r["present"],
                      r.get("exempt_hours", 0), r.get("absent", 0),
                      r.get("pct_physical"), r.get("pct_exemption"), r.get("pct_medical"))
                     for r in rows])
            return len(rows)
        finally:
            conn.close()

    def attendance_history(self, key, subject_code=None):
        conn = self._conn()
        try:
            if subject_code:
                rows = conn.execute(
                    "SELECT * FROM attendance_snapshots WHERE student_key = ? AND subject_code = ? "
                    "ORDER BY snapshot_date", (key, subject_code)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM attendance_snapshots WHERE student_key = ? ORDER BY snapshot_date",
                    (key,)).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def record_academic_snapshots(self, key, rows, date=None):
        date = date or today_str()
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
                conn.executemany(
                    "INSERT INTO academic_snapshots "
                    "(student_key, snapshot_date, semester, gpa, cgpa, credits) VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(student_key, snapshot_date, semester) DO UPDATE SET "
                    "gpa=excluded.gpa, cgpa=excluded.cgpa, credits=excluded.credits",
                    [(key, date, r["semester"], r.get("gpa"), r.get("cgpa"), r.get("credits"))
                     for r in rows])
            return len(rows)
        finally:
            conn.close()

    def academic_history(self, key):
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM academic_snapshots WHERE student_key = ? ORDER BY snapshot_date, semester",
                (key,)).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    # ---------------------------------------------------------- preferences
    def set_preference(self, key, pref_key, value):
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
                conn.execute(
                    "INSERT INTO user_preferences VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(student_key, pref_key) DO UPDATE SET "
                    "pref_value=excluded.pref_value, updated_at=excluded.updated_at",
                    (key, pref_key, json.dumps(value), now_iso()))
        finally:
            conn.close()

    def get_preferences(self, key):
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT pref_key, pref_value FROM user_preferences WHERE student_key = ?",
                (key,)).fetchall()
            return {r["pref_key"]: json.loads(r["pref_value"]) for r in rows}
        finally:
            conn.close()

    def delete_student_data(self, key):
        conn = self._conn()
        try:
            with conn:
                for tbl in ("notification_states", "announcements", "student_achievements",
                            "student_favourites", "student_portal_favourites",
                            "student_recent_portals", "attendance_snapshots",
                            "academic_snapshots", "user_preferences"):
                    conn.execute(f"DELETE FROM {tbl} WHERE student_key = ?", (key,))
                conn.execute("DELETE FROM students WHERE student_key = ?", (key,))
            return True
        finally:
            conn.close()

    # ---------------------------------------------------------- PSG portals
    MAX_RECENT_PORTALS = 10

    def set_portal_favourite(self, key, portal_id, pinned):
        if not key:
            return
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
                if pinned:
                    conn.execute(
                        "INSERT OR IGNORE INTO student_portal_favourites "
                        "(student_key, portal_id, created_at) VALUES (?, ?, ?)",
                        (key, portal_id, now_iso()))
                else:
                    conn.execute(
                        "DELETE FROM student_portal_favourites "
                        "WHERE student_key = ? AND portal_id = ?",
                        (key, portal_id))
        finally:
            conn.close()

    def list_portal_favourites(self, key):
        if not key:
            return []
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT portal_id FROM student_portal_favourites "
                "WHERE student_key = ? ORDER BY created_at", (key,)).fetchall()
            return [r["portal_id"] for r in rows]
        finally:
            conn.close()

    def record_portal_opened(self, key, portal_id):
        if not key or not portal_id:
            return
        conn = self._conn()
        try:
            with conn:
                self._ensure_student(conn, key)
                # Re-opening a portal moves it to the front: delete + re-insert
                # gives it a fresh opened_at and rowid.
                conn.execute(
                    "DELETE FROM student_recent_portals "
                    "WHERE student_key = ? AND portal_id = ?",
                    (key, portal_id))
                conn.execute(
                    "INSERT INTO student_recent_portals "
                    "(student_key, portal_id, opened_at) VALUES (?, ?, ?)",
                    (key, portal_id, now_iso()))
                # Keep only the most recent N portals per student.
                conn.execute(
                    "DELETE FROM student_recent_portals WHERE student_key = ? "
                    "AND rowid NOT IN ("
                    "  SELECT rowid FROM student_recent_portals "
                    "  WHERE student_key = ? ORDER BY opened_at DESC, rowid DESC LIMIT ?"
                    ")",
                    (key, key, self.MAX_RECENT_PORTALS))
        finally:
            conn.close()

    def list_recent_portals(self, key):
        if not key:
            return []
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT portal_id FROM student_recent_portals "
                "WHERE student_key = ? ORDER BY opened_at DESC, rowid DESC",
                (key,)).fetchall()
            return [r["portal_id"] for r in rows]
        finally:
            conn.close()


_cached = None


def get_storage():
    """Process-wide storage singleton with graceful fallback to NullStorage."""
    global _cached
    if _cached is not None:
        return _cached
    try:
        _cached = SQLiteStorage().init()
    except Exception:
        _cached = NullStorage()
    return _cached


def reset_storage_cache():
    global _cached
    _cached = None
