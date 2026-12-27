"""Current-semester subject selection (P2 bug fix — data filtering only).

Authoritative source for active-semester subjects: ``current_courses``,
parsed from the Studzone2 ``Prettydatagrid3`` "currently studying courses"
table (see src/cgpa.py:getCurrentCourses). Each row is a list of cell strings:
  [sno, course_code?, course_title, ..., semester, ..., credits, ...]
  - index 2 = course title (used by cgpaTab.targetGPA)
  - index 4 = semester (used by cgpaTab.targetGPA)
  - index 6 = credits (used by cgpaTab.targetGPA)
  - index 1 = course code when present (mirrors the PDGCourse layout)
Rows whose semester is lower than the active (maximum) semester are backlog
courses carried from earlier semesters; they are excluded from current analytics.

Stable subject codes are the join key across attendance, internals and
course_map. When a ``current_courses`` row has no explicit code cell, its
title is mapped to a code via ``course_map`` (built from the current-semester
``/studzone/Attendance/courseplan`` page) using the same acronym rule as
src/attendance.py:getCourseNames. ``course_map`` is also the explicit
fallback source ONLY when ``current_courses`` is unavailable; historical
tables (completed_courses_list, cgpa_data) are never used to decide which
subjects belong to the current semester.

No scraping or calculation formulas are changed here.
"""
import re

_CODE_PATTERN = re.compile(r"^(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9_-]{3,20}$")


def session_context():
    """Resolve current-semester context from live Streamlit session state."""
    import streamlit as st
    return resolve_context(
        st.session_state.get("current_courses"),
        st.session_state.get("course_map"),
    )


def normalize_code(value):
    """Strip the 'CODE   -    ACRONYM' suffix added by mapCodeWithName."""
    raw = str(value or "").strip()
    for sep in ("   -", " - ", " -", "-"):
        if sep in raw:
            raw = raw.split(sep)[0]
            break
    return raw.strip().upper()


def looks_like_code(value):
    return bool(_CODE_PATTERN.match(str(value or "").strip()))


def title_acronym(title):
    """Same uppercase-initial rule as src/attendance.py:getCourseNames."""
    return "".join(
        word[0] for word in str(title or "").split()
        if word and "A" <= word[0] <= "Z"
    )


def _int_or_none(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _code_in_row(row):
    # Prefer the PDGCourse-equivalent course-code column (index 1).
    if len(row) > 1 and looks_like_code(row[1]):
        return normalize_code(row[1])
    for cell in row:
        if looks_like_code(cell):
            return normalize_code(cell)
    return None


def active_semester(current_courses):
    """Current semester from the authoritative course table (never history)."""
    sems = []
    for row in current_courses or []:
        if isinstance(row, (list, tuple)) and len(row) > 4:
            s = _int_or_none(row[4])
            if s is not None:
                sems.append(s)
    return max(sems) if sems else None


def current_course_rows(current_courses, course_map=None):
    """Return {semester, courses, backlogs, duplicates} from current_courses."""
    semester = active_semester(current_courses)
    acronym_to_code = {}
    for code, acronym in (course_map or {}).items():
        acronym_to_code[str(acronym).strip().upper()] = normalize_code(code)

    courses, backlogs, duplicates = [], [], []
    seen = set()
    for row in current_courses or []:
        if not isinstance(row, (list, tuple)) or len(row) <= 4:
            continue
        sem = _int_or_none(row[4])
        if sem is None:
            continue
        title = str(row[2]).strip() if len(row) > 2 and str(row[2]).strip() else None
        code = _code_in_row(row)
        if code is None and title:
            code = acronym_to_code.get(title_acronym(title))
        credits = _int_or_none(row[6]) if len(row) > 6 else None

        if semester is not None and sem < semester:
            backlogs.append({"code": code or title, "title": title, "semester": sem})
            continue  # previous-semester backlog course — not current analytics
        if semester is not None and sem > semester:
            continue
        if code in seen:
            duplicates.append({"code": code, "title": title, "semester": sem})
            continue  # duplicate record — never double-count
        seen.add(code)
        courses.append({
            "code": code,
            "title": title or code,
            "semester": sem,
            "credits": credits,
        })
    return {"semester": semester, "courses": courses,
            "backlogs": backlogs, "duplicates": duplicates}


def resolve_context(current_courses=None, course_map=None):
    """Build the authoritative current-semester code set and diagnostics.

    source: 'current_courses' (authoritative), 'course_map' (current-semester
    courseplan fallback when current_courses is unavailable), or 'none'.
    """
    info = current_course_rows(current_courses, course_map)
    if info["courses"]:
        codes = {c["code"] for c in info["courses"] if c["code"]}
        source = "current_courses"
    elif course_map:
        codes = {normalize_code(k) for k in course_map}
        source = "course_map"
    else:
        codes = set()
        source = "none"
    return {
        "semester": info["semester"],
        "courses": info["courses"],
        "codes": codes,
        "source": source,
        "backlogs": info["backlogs"],
        "duplicates": info["duplicates"],
        "unmatched_attendance": [],
        "unmatched_internals": [],
    }


def filter_attendance(attendance_data, context):
    """(current_rows, dropped_rows) using stable subject codes."""
    codes = context["codes"] if isinstance(context, dict) else context
    kept, dropped = [], []
    for row in attendance_data or []:
        if not row:
            continue
        code = normalize_code(row[0])
        (kept if code in codes else dropped).append(row)
    if isinstance(context, dict):
        context["unmatched_attendance"] = [normalize_code(r[0]) for r in dropped]
    return kept, dropped


def filter_internals(internals_theory=None, internals_secondary=None, context=None):
    """(theory, secondary, dropped) using stable subject codes."""
    codes = context["codes"] if isinstance(context, dict) else context
    theory, secondary, dropped = [], [], []
    for rows, target in ((internals_theory or [], theory),
                         (internals_secondary or [], secondary)):
        for row in rows:
            if not row:
                continue
            code = normalize_code(row[0])
            if code in codes:
                target.append(row)
            else:
                dropped.append({"code": code, "marks": row[-2] if len(row) >= 2 else None})
    if isinstance(context, dict):
        context["unmatched_internals"] = dropped
    return theory, secondary, dropped


def current_subject_records(context, attendance_rows=None, theory_rows=None,
                            secondary_rows=None, course_map=None):
    """Merge current-semester records keyed by stable code; never fabricate."""
    records = {}
    if isinstance(context, dict) and context.get("courses"):
        for c in context["courses"]:
            if c["code"]:
                records[c["code"]] = {
                    "code": c["code"], "name": c["title"],
                    "attendance_pct": None, "ca_pct": None,
                    "kind": "Lab/Project" if "lab" in c["title"].lower() else "Theory",
                }
    else:
        for code in sorted(context["codes"] if isinstance(context, dict) else context):
            records[code] = {
                "code": code, "name": (course_map or {}).get(code, code),
                "attendance_pct": None, "ca_pct": None, "kind": "Theory",
            }

    def _pct(value):
        try:
            return float(str(value).strip().rstrip("%"))
        except (TypeError, ValueError):
            return None

    def _ca(row):
        try:
            return float(row[-2]) / 50.0 * 100.0
        except (TypeError, ValueError, IndexError):
            return None

    for row in attendance_rows or []:
        code = normalize_code(row[0])
        if code not in records:
            records[code] = {"code": code, "name": (course_map or {}).get(code, code),
                             "attendance_pct": None, "ca_pct": None, "kind": "Theory"}
        if len(row) > 5:
            records[code]["attendance_pct"] = _pct(row[5])

    for rows, kind in ((theory_rows or [], "Theory"),
                       (secondary_rows or [], "Lab/Project")):
        for row in rows:
            code = normalize_code(row[0])
            if code not in records:
                records[code] = {"code": code, "name": (course_map or {}).get(code, code),
                                 "attendance_pct": None, "ca_pct": None, "kind": kind}
            ca = _ca(row)
            if ca is not None:
                records[code]["ca_pct"] = ca
                records[code]["kind"] = kind
    return list(records.values())
