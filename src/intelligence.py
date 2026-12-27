"""SEMORA intelligence layer — pure, testable derivations.

Everything here is computed from data already in session state (scraped by
the untouched backend modules). No portal calls, no invented data:
missing components stay missing and are flagged, never imputed.

Attendance formulas (spec S5) are algebraically identical to the existing
``calculateLeaves`` in ``src/attendance.py``:
  affordable bunks  B = floor((A - R*T) / R)        [A/(T+B) >= R]
  recovery classes X = ceil((R*T - A) / (1 - R))    [(A+X)/(T+X) >= R]
Tests assert equivalence against the original implementation.
"""
import math


# ---------------------------------------------------------------- attendance

def _ratio(required_pct):
    return float(required_pct) / 100.0


def safe_bunks(attended, total, required_pct):
    """Max additional classes that can be missed while staying >= required.

    Returns 0 when already below the requirement or no classes held yet.
    """
    a, t, r = int(attended), int(total), _ratio(required_pct)
    if t <= 0 or r <= 0:
        return 0
    if r >= 1:
        return 0
    if a / t < r:
        return 0
    return max(0, math.floor((a - r * t) / r))


def recovery_classes(attended, total, required_pct):
    """Min consecutive classes to attend to reach the required percentage."""
    a, t, r = int(attended), int(total), _ratio(required_pct)
    if t <= 0 or r <= 0 or r >= 1:
        return 0
    if a / t >= r:
        return 0
    return max(0, math.ceil((r * t - a) / (1 - r) - 1e-12))


def attendance_after(attended, total, missed=0, attended_extra=0):
    """Projected percentage after hypothetical future classes. Estimates only."""
    t = int(total) + int(missed) + int(attended_extra)
    if t <= 0:
        return 0.0
    return (int(attended) + int(attended_extra)) / t * 100.0


def risk_level(current_pct, required_pct, bunks):
    """SAFE / CAUTION / CRITICAL from margin over the requirement."""
    margin = float(current_pct) - float(required_pct)
    if margin < 0:
        return "CRITICAL"
    if margin >= 10 and bunks >= 3:
        return "SAFE"
    return "CAUTION"


def _present_count(record, mode):
    """Mirrors getAffordableLeaves' per-mode 'present' definition exactly."""
    total = int(record[1])
    if mode == 0:
        return int(record[4])
    if mode == 1:
        return int(record[4]) + int(record[2])
    return math.floor(total * int(record[7]) / 100)  # mode 2: medical %


def _parse_pct(value):
    try:
        return float(str(value).strip().rstrip("%"))
    except (TypeError, ValueError):
        return None


def smart_attendance_rows(attendance_data, required_pct, mode=0):
    """Per-subject smart-bunk rows derived from raw class counts."""
    rows = []
    for record in attendance_data or []:
        try:
            total = int(record[1])
            present = _present_count(record, mode)
        except (TypeError, ValueError, IndexError):
            continue
        bunks = safe_bunks(present, total, required_pct)
        recover = recovery_classes(present, total, required_pct)
        current = (present / total * 100.0) if total > 0 else 0.0
        rows.append({
            "course": record[0],
            "code": str(record[0]).split(" - ")[0].strip(),
            "present": present,
            "total": total,
            "current_pct": current,
            "safe_bunks": bunks,
            "recovery": recover,
            "after_bunks_pct": attendance_after(present, total, missed=bunks),
            "after_recovery_pct": attendance_after(present, total, attended_extra=recover),
            "risk": risk_level(current, required_pct, bunks) if total > 0 else "CAUTION",
            "no_classes": total <= 0,
        })
    return rows


def overall_attendance(attendance_data, mode=0):
    """Weighted overall % from raw counts (not a mean of percentages)."""
    present = total = 0
    for record in attendance_data or []:
        try:
            present += _present_count(record, mode)
            total += int(record[1])
        except (TypeError, ValueError, IndexError):
            continue
    return (present / total * 100.0) if total > 0 else 0.0


# ------------------------------------------------------------------ CGPA/GPA

def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def cgpa_analytics(cgpa_data):
    """Derivations from the existing getCGPA() result rows [sem, gpa, cgpa]."""
    result = (cgpa_data or {}).get("result") or []
    numeric = []
    for row in result:
        gpa = _to_float(row[1]) if len(row) > 1 else None
        cgpa = _to_float(row[2]) if len(row) > 2 else None
        numeric.append({"semester": row[0], "gpa": gpa, "cgpa": cgpa})

    valid = [r for r in numeric if r["gpa"] is not None]
    latest = valid[-1] if valid else None
    best = max(valid, key=lambda r: r["gpa"]) if valid else None
    improvement = None
    if len(valid) >= 2:
        improvement = valid[-1]["gpa"] - valid[0]["gpa"]

    improved_streak = 0
    for prev, cur in zip(valid, valid[1:]):
        improved_streak = improved_streak + 1 if cur["gpa"] > prev["gpa"] else 0

    return {
        "rows": numeric,
        "completed": valid,
        "latest_gpa": latest["gpa"] if latest else None,
        "latest_cgpa": latest["cgpa"] if latest else None,
        "latest_semester": latest["semester"] if latest else None,
        "best_semester": best["semester"] if best else None,
        "best_gpa": best["gpa"] if best else None,
        "improvement": improvement,
        "improved_streak": improved_streak,
        "overall_credits": (cgpa_data or {}).get("overall_credits"),
    }


# ------------------------------------------------------- weak-subject engine

# Only components the existing scrapers actually expose. CA carries its real
# 40% final weightage; grade/attendance fill the rest. Missing components are
# dropped and flagged — never invented.
COMPONENT_WEIGHTS = {"ca": 0.5, "grade": 0.3, "attendance": 0.2}


def _clean_code(value):
    return str(value).split(" - ")[0].strip()


def subject_scores(attendance_data=None, completed_courses_list=None,
                   internals_theory=None, internals_secondary=None, course_map=None,
                   current_courses=None):
    """Current-semester subject scores (0-100) with completeness indicators.

    Only subjects from the authoritative ``current_courses`` table are scored.
    ``completed_courses_list`` is historical (previous semesters) and is NOT
    used here — its grades belong in GPA/CGPA history only. Missing CA or
    attendance is left as None (never fabricated) and flagged as incomplete.
    The weighted-mean-over-available-components formula is unchanged.
    """
    from src.current_semester import (
        resolve_context, filter_attendance, filter_internals, current_subject_records,
    )

    context = resolve_context(current_courses, course_map)
    if not context["codes"]:
        return []
    att, _ = filter_attendance(attendance_data, context)
    theory, secondary, _ = filter_internals(internals_theory, internals_secondary, context)
    subjects = current_subject_records(context, att, theory, secondary, course_map)

    scored = []
    for e in subjects:
        e["grade_pct"] = None  # historical grades never enter current rankings
        parts = [(e["ca_pct"], COMPONENT_WEIGHTS["ca"]),
                 (e["attendance_pct"], COMPONENT_WEIGHTS["attendance"])]
        available = [(v, w) for v, w in parts if v is not None]
        if not available:
            e["score"] = None
            e["completeness"] = 0
        else:
            total_w = sum(w for _, w in available)
            e["score"] = sum(v * w for v, w in available) / total_w
            e["completeness"] = len(available)
        scored.append(e)

    scored.sort(key=lambda s: (s["score"] is None, -(s["score"] or 0)))
    return scored


def attention_subjects(scores):
    out = []
    for s in scores:
        reasons = []
        if s["ca_pct"] is not None and s["ca_pct"] < 60:
            reasons.append("Low CA marks")
        if s["attendance_pct"] is not None and s["attendance_pct"] < 75:
            reasons.append("Attendance below 75%")
        if s["grade_pct"] is not None and s["grade_pct"] <= 60:
            reasons.append("Low previous grade")
        if reasons:
            out.append({**s, "reasons": reasons})
    return out


def recommendations(scores, analytics=None, smart_rows=None, trends=None):
    """Deterministic, data-backed suggestions. Labelled as recommendations."""
    recs = []
    for t in trends or []:
        if t.get("direction") == "declining" and t.get("delta") is not None:
            recs.append(f"📉 {t['name']} attendance is slipping ({t['delta']:.1f}pp since first recorded). "
                        "Worth a look before it becomes a problem.")
        elif t.get("direction") == "improving" and t.get("delta") is not None:
            recs.append(f"📈 {t['name']} is improving ({t['delta']:+.1f}pp attendance). "
                        "Your comeback arc is officially underway.")
    for s in attention_subjects(scores)[:3]:
        bits = []
        if s["ca_pct"] is not None and s["ca_pct"] < 60:
            bits.append("revise the weak CA topics this week")
        if s["attendance_pct"] is not None and s["attendance_pct"] < 75:
            bits.append("catch up on missed classes to protect eligibility")
        if s["grade_pct"] is not None and s["grade_pct"] <= 60:
            bits.append("rebuild fundamentals before the next assessment")
        if bits:
            recs.append(f"Prioritize {s['name']}: " + "; ".join(bits) + ".")
    if analytics and analytics.get("improvement") is not None and analytics["improvement"] > 0.3:
        recs.append("Your GPA trend is climbing — keep the streak alive.")
    at_risk = [r for r in (smart_rows or []) if r["risk"] == "CRITICAL"]
    if at_risk:
        names = ", ".join(r["code"] for r in at_risk[:3])
        recs.append(f"Attendance rescue mode for: {names}. Recovery classes needed before you can bunk safely again.")
    return recs
