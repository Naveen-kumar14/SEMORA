"""SEMORA announcement centre — pure detection/dedupe logic.

Detection runs against snapshots taken during the student's own session
(probe via the existing exam scrapers). Cross-session/background monitoring
is NOT claimed: that needs persistent storage + an external scheduler
(see SEMORA plan s10/s11). Dedupe key = exam type + content hash, so the
same timetable never notifies twice.
"""
import hashlib
import uuid
from datetime import datetime


def content_hash(rows):
    canonical = "|".join(",".join(str(c).strip() for c in row) for row in (rows or []))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def make_announcement(category, title, rows, important=False):
    now = datetime.now()
    return {
        "id": uuid.uuid4().hex[:12],
        "category": category,
        "title": title,
        "hash": content_hash(rows),
        "rows": [list(r) for r in (rows or [])],
        "important": bool(important),
        "detected_on": now.strftime("%d %b %Y"),
        "detected_at": now.isoformat(timespec="seconds"),
    }


def detect(existing, category, title, rows, important=False):
    """Compare a fresh snapshot against known announcements.

    Returns (new_announcement_or_None, kind) where kind is
    'new' | 'updated' | 'unchanged' | 'empty'.
    """
    if not rows:
        return None, "empty"
    fresh_hash = content_hash(rows)
    known = [a for a in (existing or []) if a["category"] == category]
    for ann in known:
        if ann["hash"] == fresh_hash:
            return None, "unchanged"
    kind = "updated" if known else "new"
    return make_announcement(category, title, rows, important), kind


def unread_count(announcements, read_ids):
    read = set(read_ids or [])
    return sum(1 for a in announcements or [] if a["id"] not in read)
