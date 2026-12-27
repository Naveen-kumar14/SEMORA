"""SEMORA achievement engine — deterministic rules over verified session data.

No badge is awarded from invented data. Rules whose inputs the portal
scrapers don't expose (attendance history, CAT-level split) stay locked
with an honest explanation until that data exists. Awarded state lives in
session state (see persistence note in the SEMORA plan, s11); the awarded
set makes duplicate awards impossible within a session.
"""
from src.intelligence import cgpa_analytics

# Configurable thresholds — tweak freely, rules read from here.
THRESHOLDS = {
    "champion_overall_pct": 90.0,
    "consistency_min_pct": 75.0,
    "ca_ace": 45.0,        # /50
    "ca_master": 47.5,     # /50  (95%)
    "gpa_star": 9.5,
    "cgpa_milestones": [8.5, 9.0, 9.5],
    "semester_legend": 9.5,
    "weapon_cgpa": 9.5,
    "comeback_jump": 0.5,
    "consistent_gpa": 8.5,
    "consistent_min_sems": 2,
    "all_rounder_cgpa": 8.5,
    "excellence_gpa": 8.0,
    "excellence_min_sems": 4,
    "top_performer_score": 90.0,
    "top_performer_count": 3,
}

BADGE_DEFS = [
    # id, name, icon, category, rarity, description
    ("perfect_attendance", "Perfect Attendance", "🎯", "Attendance", "legendary", "100% attendance in every subject."),
    ("attendance_champion", "Attendance Champion", "🏆", "Attendance", "epic", "90%+ overall attendance."),
    ("consistency_king", "Consistency King", "👑", "Attendance", "rare", "Every subject at or above 75%."),
    ("attendance_comeback", "Attendance Comeback", "🚀", "Attendance", "epic", "Recovered eligibility from below 75%."),
    ("ca_ace", "CA Ace", "⚡", "Academic", "epic", "Scored 45/50+ in a subject's CA marks."),
    ("cat_crusher", "CAT Crusher", "💥", "Academic", "epic", "Top CAT performance (needs CAT-level data)."),
    ("top_performer", "Top Performer", "🌟", "Academic", "rare", "90+ performance score in 3+ subjects."),
    ("subject_master", "Subject Master", "🧠", "Academic", "epic", "A 10-point grade or 95%+ CA in a subject."),
    ("academic_comeback", "Academic Comeback", "📈", "Academic", "rare", "GPA jump of +0.5 or more in a semester."),
    ("consistent_performer", "Consistent Performer", "🎓", "Academic", "epic", "Every completed semester GPA ≥ 8.5."),
    ("gpa_star", "GPA Star", "⭐", "GPA & CGPA", "epic", "Latest semester GPA ≥ 9.5."),
    ("cgpa_milestone", "CGPA Milestone", "🏅", "GPA & CGPA", "rare", "Reach CGPA 8.5, then 9.0, then 9.5."),
    ("semester_legend", "Semester Legend", "🔥", "GPA & CGPA", "legendary", "A semester GPA ≥ 9.5."),
    ("academic_weapon", "Academic Weapon", "⚔️", "GPA & CGPA", "legendary", "CGPA ≥ 9.5. Certified academic weapon."),
    ("all_rounder", "All-Rounder", "🎨", "Special", "legendary", "Elite attendance + CGPA + CA together."),
    ("improvement_streak", "Improvement Streak", "🔗", "Special", "rare", "GPA improved two semesters in a row."),
    ("multi_sem_excellence", "Multi-Semester Excellence", "💎", "Special", "epic", "4+ semesters, every GPA ≥ 8.0."),
]

# Which badges each rarity renders with (handled in UI components).
RARITIES = ["common", "rare", "epic", "legendary"]


def _ca_values(internals_theory, internals_secondary):
    values = []
    for record in (internals_theory or []) + (internals_secondary or []):
        if record and len(record) >= 2:
            try:
                values.append(float(record[-2]))
            except (TypeError, ValueError):
                pass
    return values


def evaluate_all(attendance_data=None, cgpa_data=None, completed_courses_list=None,
                 internals_theory=None, internals_secondary=None, scores=None,
                 attendance_history=None):
    """Returns badge dicts with unlocked/progress/detail. Pure function.

    attendance_history: persisted snapshot rows (src/history.py shape) —
    required evidence for Attendance Comeback; without it the badge stays
    locked with an honest explanation.
    """
    from src.intelligence import overall_attendance, _parse_pct
    from src.history import detect_attendance_comeback

    t = THRESHOLDS
    analytics = cgpa_analytics(cgpa_data)
    valid_gpas = [r["gpa"] for r in analytics["completed"]]

    phys_pcts = []
    for record in attendance_data or []:
        # Physical % only, from the scraped % column / raw present+total.
        try:
            total = int(record[1])
            present = int(record[4])
            if total > 0:
                phys_pcts.append(present / total * 100.0)
        except (TypeError, ValueError, IndexError):
            continue
    overall_phys = overall_attendance(attendance_data, mode=0) if attendance_data else None
    ca_values = _ca_values(internals_theory, internals_secondary)
    has_grade_10 = False
    if completed_courses_list is not None:
        try:
            has_grade_10 = bool((completed_courses_list["GRADE"].astype(float) >= 10).any())
        except Exception:
            pass
    top_count = sum(1 for s in (scores or [])
                    if s.get("score") is not None and s["score"] >= t["top_performer_score"])

    def progress_to(value, goal):
        if value is None:
            return None
        return max(0.0, min(1.0, value / goal)) if goal else None

    results = {}

    def set_badge(bid, unlocked, progress=None, detail=""):
        results[bid] = {"unlocked": bool(unlocked), "progress": progress, "detail": detail}

    set_badge("perfect_attendance",
              bool(phys_pcts) and all(p >= 99.99 for p in phys_pcts),
              progress_to(min(phys_pcts) if phys_pcts else None, 100.0),
              f"Lowest subject: {min(phys_pcts):.1f}%" if phys_pcts else "No attendance data yet.")
    set_badge("attendance_champion",
              overall_phys is not None and overall_phys >= t["champion_overall_pct"],
              progress_to(overall_phys, t["champion_overall_pct"]),
              f"Overall physical attendance: {overall_phys:.1f}%" if overall_phys is not None else "No attendance data yet.")
    set_badge("consistency_king",
              bool(phys_pcts) and all(p >= t["consistency_min_pct"] for p in phys_pcts),
              progress_to(min(phys_pcts) if phys_pcts else None, t["consistency_min_pct"]),
              f"Lowest subject: {min(phys_pcts):.1f}%" if phys_pcts else "No attendance data yet.")
    # Awarded only on recorded evidence: dip below requirement, then recovery.
    comeback_ok, comeback_detail = detect_attendance_comeback(
        attendance_history or [], required_pct=t["consistency_min_pct"])
    set_badge("attendance_comeback", comeback_ok, 1.0 if comeback_ok else None,
              comeback_detail)
    set_badge("ca_ace",
              bool(ca_values) and max(ca_values) >= t["ca_ace"],
              progress_to(max(ca_values) if ca_values else None, t["ca_ace"]),
              f"Best CA: {max(ca_values):.1f}/50" if ca_values else "No CA marks have been recorded yet.")
    set_badge("cat_crusher", False, None,
              "Needs CAT-level marks, which the current portal scrape doesn't separate yet.")
    set_badge("top_performer", top_count >= t["top_performer_count"],
              progress_to(top_count, t["top_performer_count"]),
              f"{top_count} subject(s) at 90+ (need {t['top_performer_count']}).")
    set_badge("subject_master",
              has_grade_10 or (bool(ca_values) and max(ca_values) >= t["ca_master"]),
              progress_to(max(ca_values) if ca_values else None, t["ca_master"]),
              "Grade 10 or 95%+ CA in a subject.")
    jumps = [b - a for a, b in zip(valid_gpas, valid_gpas[1:])]
    set_badge("academic_comeback",
              bool(jumps) and max(jumps) >= t["comeback_jump"],
              progress_to(max(jumps) if jumps else None, t["comeback_jump"]),
              f"Best semester-to-semester jump: {max(jumps):+.2f}" if jumps else "Needs 2+ completed semesters.")
    set_badge("consistent_performer",
              len(valid_gpas) >= t["consistent_min_sems"]
              and all(g >= t["consistent_gpa"] for g in valid_gpas),
              progress_to(min(valid_gpas) if valid_gpas else None, t["consistent_gpa"]),
              f"{len(valid_gpas)} completed semester(s) on record.")
    latest_gpa = analytics["latest_gpa"]
    set_badge("gpa_star", latest_gpa is not None and latest_gpa >= t["gpa_star"],
              progress_to(latest_gpa, t["gpa_star"]),
              f"Latest GPA: {latest_gpa:.2f}" if latest_gpa is not None else "No completed semester GPA yet.")
    latest_cgpa = analytics["latest_cgpa"]
    next_goal = next((g for g in t["cgpa_milestones"] if latest_cgpa is None or latest_cgpa < g), None)
    set_badge("cgpa_milestone",
              latest_cgpa is not None and latest_cgpa >= t["cgpa_milestones"][0],
              progress_to(latest_cgpa, next_goal) if next_goal else 1.0,
              (f"CGPA {latest_cgpa:.2f} — next milestone {next_goal}" if next_goal
               else "All CGPA milestones cleared. Certified legend.") if latest_cgpa is not None
              else "No CGPA computed yet.",
              )
    best_gpa = analytics["best_gpa"]
    set_badge("semester_legend", best_gpa is not None and best_gpa >= t["semester_legend"],
              progress_to(best_gpa, t["semester_legend"]),
              f"Best semester GPA: {best_gpa:.2f}" if best_gpa is not None else "No completed semester yet.")
    set_badge("academic_weapon",
              latest_cgpa is not None and latest_cgpa >= t["weapon_cgpa"],
              progress_to(latest_cgpa, t["weapon_cgpa"]),
              f"CGPA: {latest_cgpa:.2f}" if latest_cgpa is not None else "No CGPA computed yet.")
    set_badge("all_rounder",
              (overall_phys is not None and overall_phys >= t["champion_overall_pct"])
              and (latest_cgpa is not None and latest_cgpa >= t["all_rounder_cgpa"])
              and (bool(ca_values) and max(ca_values) >= t["ca_ace"]),
              None, "90%+ attendance, CGPA ≥ 8.5 and a 45/50+ CA, together.")
    set_badge("improvement_streak", analytics["improved_streak"] >= 2,
              progress_to(analytics["improved_streak"], 2),
              f"Current improvement streak: {analytics['improved_streak']} semester(s).")
    set_badge("multi_sem_excellence",
              len(valid_gpas) >= t["excellence_min_sems"]
              and all(g >= t["excellence_gpa"] for g in valid_gpas),
              progress_to(len(valid_gpas), t["excellence_min_sems"]),
              f"{len(valid_gpas)} completed semester(s) (need {t['excellence_min_sems']}, all ≥ 8.0).")

    badges = []
    for bid, name, icon, category, rarity, desc in BADGE_DEFS:
        state = results.get(bid, {"unlocked": False, "progress": None, "detail": ""})
        badges.append({
            "id": bid, "name": name, "icon": icon, "category": category,
            "rarity": rarity, "description": desc,
            "unlocked": state["unlocked"], "progress": state["progress"],
            "detail": state["detail"],
            "level": _level_for(bid, latest_cgpa) if bid == "cgpa_milestone" else None,
        })
    return badges


def _level_for(bid, latest_cgpa):
    if latest_cgpa is None:
        return "—"
    goals = THRESHOLDS["cgpa_milestones"]
    if latest_cgpa >= goals[2]:
        return "Gold"
    if latest_cgpa >= goals[1]:
        return "Silver"
    if latest_cgpa >= goals[0]:
        return "Bronze"
    return "—"
