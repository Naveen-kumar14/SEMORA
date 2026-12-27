"""Historical academic tracking (Stage B).

Snapshots are captured from data already fetched this session — history
starts at the first observation after the P2 upgrade; nothing is
back-filled or fabricated. All trend math works only on recorded rows.
"""


def _pct(value):
    try:
        return float(str(value).strip().rstrip("%"))
    except (TypeError, ValueError):
        return None


def attendance_snapshot_rows(attendance_data, course_map=None):
    """Convert scraped attendance rows into snapshot records."""
    rows = []
    for record in attendance_data or []:
        try:
            code = str(record[0]).split(" - ")[0].strip()
            rows.append({
                "code": code,
                "name": (course_map or {}).get(code, code),
                "total": int(record[1]),
                "exempt_hours": int(record[2]),
                "absent": int(record[3]),
                "present": int(record[4]),
                "pct_physical": _pct(record[5]) if len(record) > 5 else None,
                "pct_exemption": _pct(record[6]) if len(record) > 6 else None,
                "pct_medical": _pct(record[7]) if len(record) > 7 else None,
            })
        except (TypeError, ValueError, IndexError):
            continue
    return rows


def academic_snapshot_rows(cgpa_data):
    """Per-semester GPA/CGPA rows (numeric only; backlogs excluded)."""
    rows = []
    for row in (cgpa_data or {}).get("result") or []:
        try:
            sem = int(row[0])
            gpa = float(row[1])
            cgpa = float(row[2])
        except (TypeError, ValueError, IndexError):
            continue
        rows.append({"semester": sem, "gpa": gpa, "cgpa": cgpa, "credits": None})
    return rows


def capture_snapshots(storage, student_key, attendance_data=None, cgpa_data=None,
                      course_map=None, date=None):
    """Record today's snapshots. Returns (attendance_count, academic_count)."""
    att_count = acad_count = 0
    if attendance_data:
        rows = attendance_snapshot_rows(attendance_data, course_map)
        if rows:
            att_count = storage.record_attendance_snapshots(student_key, rows, date=date)
    if cgpa_data:
        rows = academic_snapshot_rows(cgpa_data)
        overall_credits = (cgpa_data or {}).get("overall_credits")
        for r in rows:
            r["credits"] = overall_credits
        if rows:
            acad_count = storage.record_academic_snapshots(student_key, rows, date=date)
    return att_count, acad_count


# ------------------------------------------------------------------- trends

def subject_trends(history_rows):
    """Per-subject first->latest attendance change from snapshot rows."""
    by_subject = {}
    for row in history_rows or []:
        by_subject.setdefault(row["subject_code"], []).append(row)
    trends = []
    for code, rows in by_subject.items():
        rows = sorted(rows, key=lambda r: r["snapshot_date"])
        pcts = [r.get("pct_physical") for r in rows if r.get("pct_physical") is not None]
        if len(pcts) < 2:
            trends.append({"code": code, "name": rows[-1].get("subject_name", code),
                           "points": len(rows), "first": pcts[0] if pcts else None,
                           "latest": pcts[-1] if pcts else None, "delta": None,
                           "direction": "insufficient"})
            continue
        delta = pcts[-1] - pcts[0]
        trends.append({
            "code": code, "name": rows[-1].get("subject_name", code),
            "points": len(rows), "first": pcts[0], "latest": pcts[-1],
            "delta": delta,
            "direction": "improving" if delta >= 5 else "declining" if delta <= -5 else "steady",
        })
    return trends


def overall_progression(history_rows):
    """Date-ordered weighted overall physical %: {date: pct}."""
    by_date = {}
    for r in history_rows or []:
        d = by_date.setdefault(r["snapshot_date"], [0, 0])
        d[0] += r.get("present") or 0
        d[1] += r.get("total") or 0
    return [{"date": date, "pct": (p / t * 100.0 if t else 0.0)}
            for date, (p, t) in sorted(by_date.items())]


def detect_attendance_comeback(history_rows, required_pct=75.0):
    """Genuine recovery: a subject recorded below requirement, then back.

    Requires >=3 dated snapshots for a subject, an observed dip below the
    requirement, and a latest value >= requirement with >=5pp recovery
    from the trough. Returns (awarded, detail) — evidence or nothing.
    """
    by_subject = {}
    for row in history_rows or []:
        by_subject.setdefault(row["subject_code"], []).append(row)
    for code, rows in by_subject.items():
        rows = sorted(rows, key=lambda r: r["snapshot_date"])
        pcts = [(r["snapshot_date"], r["pct_physical"]) for r in rows
                if r.get("pct_physical") is not None]
        if len(pcts) < 3:
            continue
        trough_date, trough = min(pcts, key=lambda x: x[1])
        latest_date, latest = pcts[-1]
        if trough < required_pct and latest >= required_pct and (latest - trough) >= 5.0 \
                and trough_date < latest_date:
            return True, (f"{code} dipped to {trough:.1f}% on {trough_date}, "
                          f"recovered to {latest:.1f}% by {latest_date}.")
    return False, "Needs a recorded dip below 75% followed by recovery — history is still being collected."


def academic_trend(history_rows):
    """Best/lowest/improvement from the latest snapshot per semester."""
    latest = {}
    for r in history_rows or []:
        if r.get("gpa") is not None:
            latest[r["semester"]] = r  # rows are date-ordered: last write wins
    sems = [latest[s] for s in sorted(latest)]
    if not sems:
        return {"available": False, "best": None, "lowest": None, "improvement": None}
    best = max(sems, key=lambda r: r["gpa"])
    lowest = min(sems, key=lambda r: r["gpa"])
    return {
        "available": True,
        "semesters": sems,
        "best": best, "lowest": lowest,
        "improvement": (sems[-1]["gpa"] - sems[0]["gpa"]) if len(sems) > 1 else None,
    }
