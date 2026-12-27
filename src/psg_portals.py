"""PSG College of Technology digital portals directory.

An organised external-link directory only. SEMORA never scrapes these
portals, never integrates with their APIs, never stores credentials, and
never modifies the external websites. Every entry below links straight to
the official PSG directory source
(https://www.psgtech.edu/websiteUrls.php) or a related official PSG URL.
"""

from __future__ import annotations

from dataclasses import dataclass

# Category keys used across the directory. Order defines sidebar/filter order.
ACADEMIC = "Academic"
LIBRARY = "Library"
CAREER = "Career"
COLLEGE = "College"
STUDENT_SERVICES = "Student Services"
RESEARCH_INSTITUTIONAL = "Research & Institutional"
CAMPUS_ACTIVITIES = "Campus & Activities"
OTHER_PORTALS = "Other Portals"
INTRANET = "Intranet Portals"

CATEGORIES = [
    ACADEMIC,
    LIBRARY,
    CAREER,
    COLLEGE,
    STUDENT_SERVICES,
    RESEARCH_INSTITUTIONAL,
    CAMPUS_ACTIVITIES,
    OTHER_PORTALS,
    INTRANET,
]


@dataclass(frozen=True)
class Portal:
    """A single directory entry."""

    id: str              # stable machine id (never the raw URL)
    name: str            # display name
    url: str             # official external URL
    category: str        # one of CATEGORIES
    description: str     # short, human-written summary (never scraped)
    icon: str            # emoji
    intranet: bool = False  # True = works on PSG campus network only


# ------------------------------------------------------------------ data
#
# NOTE: portals that the official directory lists under "Intranet Portals"
# (regulations, questionpaper, halls) already appear in their thematic
# categories above; they are flagged intranet=True here and are NOT repeated,
# so the directory contains no duplicate URLs.
PORTALS = (
    # ------------------------------------------------------------ Academic
    Portal(
        id="academic-cbcs",
        name="Academic CBCS",
        url="https://academiccbcs.psgtech.ac.in",
        category=ACADEMIC,
        description="Choice Based Credit System academic portal.",
        icon="📘",
    ),
    Portal(
        id="academic-schedule",
        name="Academic Schedule",
        url="https://academicschedule.psgtech.ac.in",
        category=ACADEMIC,
        description="Academic calendar and schedule of PSG Tech.",
        icon="📅",
    ),
    Portal(
        id="ecampus-studzone",
        name="eCampus Studzone",
        url="https://ecampus.psgtech.ac.in/studzone",
        category=ACADEMIC,
        description="Main student academic portal — attendance, internals and fees.",
        icon="🎓",
    ),
    Portal(
        id="ecampus-studzone2",
        name="eCampus Studzone 2",
        url="https://ecampus.psgtech.ac.in/studzone2/",
        category=ACADEMIC,
        description="Legacy eCampus Studzone portal session.",
        icon="🎓",
    ),
    Portal(
        id="moodle",
        name="Moodle",
        url="https://moodle.psgtech.ac.in",
        category=ACADEMIC,
        description="Learning management system for course materials.",
        icon="📚",
    ),
    Portal(
        id="regulations",
        name="Regulations",
        url="http://regulations.psgtech/",
        category=ACADEMIC,
        description="Academic regulations of PSG College of Technology.",
        icon="📜",
        intranet=True,
    ),
    Portal(
        id="question-papers",
        name="Question Papers",
        url="http://questionpaper.psgtech/",
        category=ACADEMIC,
        description="Previous years' question papers archive.",
        icon="📄",
        intranet=True,
    ),
    Portal(
        id="idp",
        name="IDP",
        url="https://idp.psgtech.ac.in",
        category=ACADEMIC,
        description="PSG identity and access provider (single sign-on).",
        icon="🔑",
    ),
    # ---------------------------------------------------------------- Library
    Portal(
        id="library",
        name="Central Library",
        url="https://library.psgtech.ac.in",
        category=LIBRARY,
        description="PSG Tech central library services and resources.",
        icon="📖",
    ),
    Portal(
        id="opac",
        name="OPAC",
        url="https://opac.psgtech.ac.in",
        category=LIBRARY,
        description="Online Public Access Catalogue of library holdings.",
        icon="🔍",
    ),
    Portal(
        id="grd-library",
        name="GRD Library",
        url="https://grdlibrary.psgtech.ac.in",
        category=LIBRARY,
        description="GRD Library digital resources portal.",
        icon="🏛️",
    ),
    # ---------------------------------------------------------------- Career
    Portal(
        id="placements",
        name="Placements",
        url="https://www.psgtech.edu/placements/",
        category=CAREER,
        description="Placement cell and career opportunities at PSG Tech.",
        icon="💼",
    ),
    Portal(
        id="placement-chronicles",
        name="Placement Chronicles",
        url="https://placement-chronicles.vercel.app/login",
        category=CAREER,
        description="Student-run placement chronicles portal (login).",
        icon="📰",
    ),
    # ---------------------------------------------------------------- College
    Portal(
        id="psg-tech",
        name="PSG Tech Website",
        url="https://psgtech.edu",
        category=COLLEGE,
        description="Official website of PSG College of Technology.",
        icon="🏫",
    ),
    Portal(
        id="alumni",
        name="PSG Alumni",
        url="https://alumni.psgtech.ac.in",
        category=COLLEGE,
        description="PSG Tech alumni network portal.",
        icon="🎓",
    ),
    Portal(
        id="foundation-day",
        name="Foundation Day",
        url="https://foundationday.psgtech.ac.in",
        category=COLLEGE,
        description="PSG Tech Foundation Day microsite.",
        icon="🎉",
    ),
    # ---------------------------------------------------------- Student Services
    Portal(
        id="grievances",
        name="Grievances",
        url="https://grievances.psgtech.ac.in",
        category=STUDENT_SERVICES,
        description="Student grievance redressal portal.",
        icon="⚠️",
    ),
    Portal(
        id="service-desk",
        name="Service Desk",
        url="https://servicedesk.psgtech.ac.in",
        category=STUDENT_SERVICES,
        description="IT service desk and technical support.",
        icon="🛠️",
    ),
    Portal(
        id="halls",
        name="Halls",
        url="http://halls.psgtech/",
        category=STUDENT_SERVICES,
        description="Halls and hostel management portal.",
        icon="🏠",
        intranet=True,
    ),
    Portal(
        id="help-desk",
        name="Help Desk",
        url="https://www.psgtech.edu/help-desk.php",
        category=STUDENT_SERVICES,
        description="PSG Tech help desk page.",
        icon="🎧",
    ),
    # ------------------------------------------------- Research & Institutional
    Portal(
        id="coe",
        name="Centre of Excellence",
        url="https://coe.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="PSG Centre of Excellence for advanced research.",
        icon="🏭",
    ),
    Portal(
        id="qreports",
        name="Quality Reports",
        url="https://qreports.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="Institutional quality reports portal.",
        icon="📊",
    ),
    Portal(
        id="bogs",
        name="BOGS",
        url="https://bogs.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="Board of Governors portal.",
        icon="🏛️",
    ),
    Portal(
        id="harbinger",
        name="Harbinger",
        url="https://harbinger.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="Harbinger institutional portal.",
        icon="📰",
    ),
    Portal(
        id="gc",
        name="GC Portal",
        url="https://gc.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="GC governance portal.",
        icon="🌐",
    ),
    Portal(
        id="manuscript",
        name="Manuscript",
        url="https://manuscript.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="Manuscript research journal portal.",
        icon="📜",
    ),
    Portal(
        id="csrc",
        name="CSRC",
        url="https://csrc.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="Centre for Systems Research and Control (CSRC).",
        icon="🔬",
    ),
    Portal(
        id="cnce",
        name="CNCE",
        url="https://cnce.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="Centre for Non-Conventional Energy (CNCE).",
        icon="⚡",
    ),
    Portal(
        id="ipr-cell",
        name="IPR Cell",
        url="http://iprcell.psgtech.ac.in/",
        category=RESEARCH_INSTITUTIONAL,
        description="Intellectual Property Rights cell.",
        icon="⚖️",
    ),
    Portal(
        id="institutional-repository",
        name="Institutional Repository",
        url="http://ir.psgtech.ac.in:8080/jspui/",
        category=RESEARCH_INSTITUTIONAL,
        description="DSpace-based institutional research repository.",
        icon="📚",
    ),
    Portal(
        id="journals",
        name="Journals",
        url="http://journals.psgtech.ac.in/",
        category=RESEARCH_INSTITUTIONAL,
        description="PSG Tech journals portal.",
        icon="📰",
    ),
    Portal(
        id="yama-award",
        name="Yama Award",
        url="https://yamaward.psgtech.ac.in",
        category=RESEARCH_INSTITUTIONAL,
        description="Yama Award portal.",
        icon="🏆",
    ),
    # -------------------------------------------------------- Campus & Activities
    Portal(
        id="campus-map",
        name="PSG Campus Map",
        url="https://www.psgtech.edu/files/Campus-Map.jpg",
        category=CAMPUS_ACTIVITIES,
        description="Official PSG campus map — buildings, departments and locations.",
        icon="🗺️",
    ),
    Portal(
        id="sports",
        name="Sports",
        url="https://sports.psgtech.ac.in",
        category=CAMPUS_ACTIVITIES,
        description="Sports and physical education department portal.",
        icon="⚽",
    ),
    Portal(
        id="psgstep",
        name="PSG STEP",
        url="http://psgstep.org",
        category=CAMPUS_ACTIVITIES,
        description="PSG Science & Technology Entrepreneurial Park.",
        icon="🚀",
    ),
    Portal(
        id="tek-music-awards",
        name="Tek Music Awards",
        url="https://tekmusicawards.psgtech.ac.in",
        category=CAMPUS_ACTIVITIES,
        description="Tek Music Awards microsite.",
        icon="🎵",
    ),
    # ----------------------------------------------------------- Other Portals
    Portal(
        id="iics",
        name="IICS",
        url="https://iics.psgimsr.ac.in",
        category=OTHER_PORTALS,
        description="IICS portal of PSG Institute of Medical Sciences & Research.",
        icon="🏥",
    ),
    Portal(
        id="iic",
        name="Institution's Innovation Council",
        url="https://www.psgtech.edu/IIC/",
        category=OTHER_PORTALS,
        description="PSG Tech Institution's Innovation Council (IIC).",
        icon="💡",
    ),
    Portal(
        id="naac",
        name="NAAC",
        url="https://www.psgtech.edu/NAAC/",
        category=OTHER_PORTALS,
        description="NAAC accreditation information portal.",
        icon="📋",
    ),
    Portal(
        id="r-d",
        name="Research & Development",
        url="https://www.psgtech.edu/R&D.php",
        category=OTHER_PORTALS,
        description="PSG Tech R&D department page.",
        icon="🔬",
    ),
    Portal(
        id="nirf",
        name="NIRF",
        url="https://www.psgtech.edu/nirf.php",
        category=OTHER_PORTALS,
        description="NIRF ranking portal of PSG Tech.",
        icon="🏅",
    ),
    Portal(
        id="mous",
        name="MoUs & Global Linkages",
        url="https://www.psgtech.edu/Mousgloblink.php",
        category=OTHER_PORTALS,
        description="Memoranda of understanding and global linkages.",
        icon="🤝",
    ),
    Portal(
        id="contact",
        name="Contact PSG Tech",
        url="https://www.psgtech.edu/cont.php",
        category=OTHER_PORTALS,
        description="Contact PSG College of Technology.",
        icon="📞",
    ),
    Portal(
        id="glances",
        name="PSG at a Glance",
        url="https://www.psgtech.edu/Glances/index.html",
        category=OTHER_PORTALS,
        description="PSG Tech overview at a glance.",
        icon="👁️",
    ),
    # ---------------------------------------------------------- Intranet Portals
    Portal(
        id="intranet",
        name="Campus Intranet",
        url="http://intranet.psgtech/",
        category=INTRANET,
        description="PSG campus intranet — campus network required.",
        icon="🌐",
        intranet=True,
    ),
    Portal(
        id="nptel",
        name="NPTEL",
        url="http://nptel.psgtech/",
        category=INTRANET,
        description="NPTEL local server — campus network required.",
        icon="📺",
        intranet=True,
    ),
    Portal(
        id="cms",
        name="Campus CMS",
        url="http://cms.psgtech/",
        category=INTRANET,
        description="Campus management system — campus network required.",
        icon="📋",
        intranet=True,
    ),
)


def portal_by_id(portal_id: str) -> Portal | None:
    """Look up a portal by its stable id."""
    return _BY_ID.get(portal_id)


def portals_in_category(category: str):
    """Yield portals belonging to a category, in directory order."""
    return [p for p in PORTALS if p.category == category]


def all_portals():
    """Return every portal in directory order (already de-duplicated)."""
    return list(PORTALS)


# ------------------------------------------------------------------ index
_BY_ID = {p.id: p for p in PORTALS}
_URLS = [p.url for p in PORTALS]
_IDS = [p.id for p in PORTALS]


def validate() -> list[str]:
    """Validate the directory: unique ids, unique URLs, known categories.

    Returns a list of human-readable problem messages (empty when valid).
    """
    problems: list[str] = []
    seen_ids = set()
    seen_urls = set()
    for p in PORTALS:
        if p.id in seen_ids:
            problems.append(f"duplicate portal id: {p.id}")
        seen_ids.add(p.id)
        if p.url in seen_urls:
            problems.append(f"duplicate portal URL: {p.url}")
        seen_urls.add(p.url)
        if p.category not in CATEGORIES:
            problems.append(f"unknown category for {p.id}: {p.category}")
    return problems
