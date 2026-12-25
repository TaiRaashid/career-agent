"""Bounded FTS retrieval and inspectable offline scoring."""

import re

from pydantic import BaseModel

from . import semantic, storage
from .models import Job, JobSummary
from .profile import Profile, skills

INDIA = (
    r"india|bengaluru|bangalore|pune|chennai|gurgaon|gurugram|delhi|"
    r"hyderabad|mumbai|noida|kolkata|kochi|ahmedabad|karnataka"
)
EARLY = (
    r"\b(intern(?:ship)?|graduate|new grad|junior|associate|sde i|"
    r"engineer (?:i|1)|entry.level|early career)\b"
)
SENIOR = r"\b(staff|sr|senior|principal|lead|head|manager|director|architect|iii|iv)\b"


class Match(BaseModel):
    job: JobSummary
    score: int
    location_status: str
    matched_skills: list[str]
    other_skills_mentioned: list[str]
    missing_requirements: list[str]
    points: dict[str, int]


class Results(BaseModel):
    matches: list[Match]
    evaluated: int
    ranking: str


def terms(values):
    return list(
        dict.fromkeys(
            t
            for v in values
            for t in re.findall("[a-z0-9]+", v.lower())
            if len(t) > 1 and t not in {"and", "the", "for", "or"}
        )
    )


def retrieve(profile):
    """Only local SQLite sees skills, experience level or text preferences."""
    groups = [terms(profile.roles), terms(profile.skills), terms(profile.locations)]
    if profile.level in ("entry", "intern"):
        groups.append(["intern", "internship", "graduate", "junior", "associate", "sde"])
    if not any(groups[:2]):
        raise ValueError("Provide at least one target role or recognized skill.")
    tokens = list(dict.fromkeys(t for group in groups for t in group))[:90]
    query = " OR ".join(f'"{t}"' for t in tokens)
    with storage.connect() as db:
        rows = db.execute(
            """SELECT v.data FROM terms JOIN visible v ON v.rid=terms.rowid
            WHERE terms MATCH ? ORDER BY bm25(terms,8,0,3,1),v.id LIMIT 500""",
            (query,),
        )
        return [Job.model_validate_json(r[0]) for r in rows]


def location_status(job, preferences):
    place = (job.location or "").casefold()
    if not preferences:
        return "unspecified"
    requested = {p.casefold() for p in preferences}
    if "india" in requested and re.search(r"\b(?:us|usa|uk|europe|canada|emea) only\b", place):
        return "outside preference"
    if "india" in requested and re.search(
        r"\b(?:excluding india|except india|must (?:reside|be (?:located|based)) in "
        r"(?:the )?(?:united states|u\.s\.|usa|uk|canada|europe))\b",
        job.description or "",
        re.I,
    ):
        return "outside preference"
    if job.eligible_country and job.eligible_country.casefold() in requested:
        return "provider country match"
    if "india" in requested and re.search(r"\b(" + INDIA + r")\b", place):
        return "India location"
    if any(
        re.search(r"\b" + re.escape(p) + r"\b", place)
        for p in requested - {"remote", "worldwide", "india"}
    ):
        return "location match"
    if re.search(r"\b(worldwide|global|anywhere)\b", place):
        return "worldwide listing"
    if requested == {"remote"} and "remote" in place:
        return "unconfirmed"
    if not place or place in ("remote", "remote, apac", "apac", "asia", "remote - apac"):
        return "unconfirmed"
    return "outside preference"


def evaluate(profile, job):
    title = job.title.lower()
    body = (job.description or "")[:30000]
    low = body.lower()
    status = location_status(job, profile.locations)
    if status == "outside preference":
        return None
    early = re.search(EARLY, title)
    internship = re.search(r"\bintern(ship)?\b", title)
    if profile.level == "intern" and not internship:
        return None
    if profile.level in ("intern", "entry") and re.search(SENIOR, title):
        return None
    wanted = set(terms(profile.roles))
    overlap = wanted.intersection(terms([title]))
    if "backend" in wanted and re.search(
        r"\b(back.end|backend|sde)\b", title + " " + low[:1200]
    ):
        overlap.add("backend")
    if "software" in wanted and re.search(r"\bsde\b", title):
        overlap.update(wanted.intersection({"software", "engineer"}))
    if wanted and not overlap:
        return None
    role_score = max(
        (
            len(overlap.intersection(words)) / len(words)
            for role in profile.roles
            if (words := set(terms([role])))
        ),
        default=0,
    )
    if (
        "backend" in wanted
        and "frontend" not in wanted
        and re.search(r"\bfront[ -]?end\b", title)
        and not re.search(r"back[ -]?end|full[ -]?stack", title)
    ):
        return None
    mentioned = set(skills(job.title + "\n" + body))
    have = {s.lower() for s in profile.skills}
    matched = sorted(s for s in mentioned if s.lower() in have)
    if not wanted and not matched:
        return None
    gaps = []
    years = re.search(
        r"\b(\d{1,2})(?:\s*[-\u2013]\s*\d+)?\+?\s+years? "
        r"(?:(?:of )?(?:\w+ ){0,3}experience|in (?:software|backend|development))",
        low,
    )
    if years and int(years[1]) > (profile.years or 0):
        gaps.append(f"{years[1]}+ years mentioned; experience not established")
    if re.search(r"\b(?:must be |currently )enrolled\b", low):
        gaps.append("Verify current enrollment")
    education = "\n".join(
        s
        for s in profile.qualifications
        if not re.search(r"\b(no|not|without|pursuing|expected|planning)\b", s, re.I)
    ).lower()
    for degree, pattern in (
        ("Doctorate", r"ph\.?d\.?|doctorate"),
        ("Master's", r"master'?s|m\.?tech|m\.?sc"),
        ("Bachelor's", r"bachelor'?s|b[. ]?tech|b\.?sc"),
    ):
        if re.search(r"\b(?:" + pattern + r")\b", education):
            continue
        if re.search(
            r"(?:required|must have|requires?)\W+(?:an? )?(?:"
            + pattern
            + r")\b|(?:"
            + pattern
            + r")(?: degree)? (?:is )?required",
            low,
        ):
            gaps.append(degree + " requirement not established")
    grad = re.search(
        r"(?:graduating in|graduation[: ]+|class of |graduates? of )\s*"
        r"(20\d\d)(?: (?:or|and) (20\d\d))?",
        low,
    ) or re.search(r"(20\d\d) (?:and|or) (20\d\d) graduate", low)
    if grad:
        cohorts = [year for year in grad.groups() if year]
        if str(profile.graduation_year) not in cohorts:
            gaps.append(f"Graduation in {' or '.join(cohorts)} not established")
    missing = sorted(mentioned - set(matched))
    for skill in missing:
        if re.search(
            r"\b(?:must know|requires?|required skills?)[: ]+"
            + re.escape(skill.lower())
            + r"(?!\w)|(?<!\w)"
            + re.escape(skill.lower())
            + r" (?:is )?(?:required|mandatory|a must)\b",
            low,
        ):
            gaps.append(skill + " required but not evidenced")
    points = {
        "role": round(30 * role_score),
        "skills": round(35 * len(matched) / max(3, len(mentioned))),
        "location": 20 if status not in ("unconfirmed", "unspecified") else 0,
        "level": 15
        if (early and profile.level in ("entry", "intern"))
        or (profile.level == "experienced" and not early)
        else 0,
    }
    points["unverified"] = -min(sum(points.values()), 50, 20 * len(gaps))
    return Match(
        job=job,
        score=max(0, sum(points.values())),
        location_status=status,
        matched_skills=matched,
        other_skills_mentioned=missing,
        missing_requirements=gaps,
        points=points,
    )


def rank(profile: Profile, limit=10, use_semantic=False):
    jobs = retrieve(profile)
    matches = [m for j in jobs if (m := evaluate(profile, j))]
    mode = "lexical"
    if use_semantic:
        try:
            query = " ".join(
                profile.skills + profile.roles + profile.projects + profile.experience
            )
            scores = semantic.similarities(
                query, [m.job.title + " " + (m.job.description or "") for m in matches]
            )
            adjustments = [
                round(0.1 * (100 * s - m.score)) for s, m in zip(scores, matches, strict=True)
            ]
        except Exception:
            mode = "lexical (local embedding unavailable or insufficient evidence)"
        else:
            mode = "lexical + local LSA"
            for adjustment, m in zip(adjustments, matches, strict=True):
                m.points["semantic_adjustment"] = adjustment
                m.score += adjustment
    matches.sort(key=lambda m: (-m.score, m.job.job_id))
    return Results(matches=matches[:limit], evaluated=len(jobs), ranking=mode)
