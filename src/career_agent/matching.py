"""Bounded FTS retrieval and inspectable offline scoring."""

import heapq
import os
import re

from pydantic import BaseModel

from . import semantic, storage
from .geography import CONFIRMED, NAMES, POSSIBLE, WORLD, location_status
from .models import Job, JobSummary
from .profile import Profile, skills
from .requirements import checks
from .taxonomy import PATTERNS

EARLY = (
    r"\b(intern(?:ship)?|freshers?|graduate|new grad|junior|associate|sde i|"
    r"engineer (?:i|1)|entry.level|early career)\b"
)
SENIOR = r"\b(staff|sr|senior|principal|lead|head|manager|director|architect|iii|iv)\b"


class Match(BaseModel):
    student_evidence: bool = False
    job: JobSummary
    score: int
    location_status: str
    matched_skills: list[str]
    other_skills_mentioned: list[str]
    preferred_qualifications: list[str] = []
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


def retrieve(profile, exhaustive=False, pass_size=None):
    roles = terms(profile.roles)
    skill_terms = terms(profile.skills)
    if not roles and not skill_terms:
        raise ValueError("Provide a target role or recognized skill.")
    if set(roles) & {"engineer", "developer", "software", "backend"}:
        roles.extend(["sde", "developer", "engineer", "swe"])
    places = terms(profile.locations)
    if "india" in places:
        places.extend(sorted(NAMES))
    passes = [
        ("title", roles),
        ("description", skill_terms),
        ("description", roles),
        ("location", places),
    ]
    if profile.level in ("entry", "intern"):
        passes.append(
            ("title", ["intern", "internship", "junior", "graduate", "fresher", "associate"])
        )
    budget = min(2000, max(1, int(pass_size or os.getenv("CAREER_PASS_SIZE") or 200)))
    seen = set()
    with storage.connect() as db:
        if exhaustive:
            for row in db.execute("SELECT data FROM visible ORDER BY id"):
                yield Job.model_validate_json(row[0])
            return
        for column, words in passes:
            if not words:
                continue
            query = (
                column
                + ": ("
                + " OR ".join('"' + x + '"' for x in sorted(set(words))[:180])
                + ")"
            )
            rows = db.execute(
                """SELECT v.id,v.data FROM terms JOIN visible v ON v.rid=terms.rowid
                WHERE terms MATCH ? ORDER BY bm25(terms),v.id LIMIT ?""",
                (query, budget),
            )
            for key, data in rows:
                if key not in seen:
                    seen.add(key)
                    yield Job.model_validate_json(data)


def eligibility(profile, job):
    status = location_status(job, profile.locations)
    if status == "outside preference":
        return None
    if profile.level == "intern" and not re.search(r"\bintern(ship)?\b", job.title, re.I):
        return None
    if profile.level in ("intern", "entry") and re.search(SENIOR, job.title, re.I):
        return None
    return status


def mentioned_skills(text):
    """Exclude explicitly unused tools, preserving positive mentions elsewhere."""
    found = skills(text)
    if not re.search(r"\b(?:not|never|without)\b", text, re.I):
        return found
    result = []
    for tag in found:
        for match in PATTERNS[tag].finditer(text):
            before = text[max(0, match.start() - 28) : match.start()]
            after = text[match.end() : match.end() + 32]
            if re.search(r"(?:do not use|never use|without|not using)\s+$", before, re.I):
                continue
            if re.match(r"\s+(?:(?:is|are)\s+)?(?:not|never)\s+used\b", after, re.I):
                continue
            result.append(tag)
            break
    return result


def evaluate(profile, job, status=None):
    status = status or eligibility(profile, job)
    if not status:
        return None
    title = job.title.lower()
    body = (job.description or "")[:30000]
    low = body.lower()
    early = re.search(EARLY, title)
    wanted = set(terms(profile.roles))
    if re.search(r"\b(swe|sde)\b", title):
        title += " software engineer developer"
    overlap = wanted.intersection(terms([title]))
    if "backend" in wanted and re.search(
        r"\b(back.end|backend|sde)\b", title + " " + low[:1200]
    ):
        overlap.add("backend")
    if "software" in wanted and re.search(r"\bsde\b", title):
        overlap.update(wanted.intersection({"software", "engineer"}))
    if "developer" in wanted and "engineer" in title:
        overlap.add("developer")
    if "engineer" in wanted and "developer" in title:
        overlap.add("engineer")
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
    mentioned = set(mentioned_skills(job.title + "\n" + body))
    have = {s.lower() for s in profile.skills}
    matched = sorted(s for s in mentioned if s.lower() in have)
    if not wanted and not matched:
        return None
    missing = sorted(mentioned - set(matched))
    gaps, preferred = checks(profile, body, missing)
    points = {
        "role": round(30 * role_score),
        "skills": round(35 * len(matched) / max(3, len(mentioned))),
        "location": 20 if status in (CONFIRMED, WORLD) else 5 if status == POSSIBLE else 0,
        "level": 15
        if (early and profile.level in ("entry", "intern"))
        or (profile.level == "experienced" and not early)
        else 0,
    }
    penalty = sum(10 if "experience unknown" in gap else 20 for gap in gaps)
    points["unverified"] = -min(sum(points.values()), 50, penalty)
    return Match(
        student_evidence=bool(
            re.search(
                r"\b(?:open to students|students (?:are )?welcome|currently enrolled|"
                r"accepting students|students eligible)\b",
                low,
            )
            and not re.search(r"no students|not (?:open to|accepting) students", low)
        ),
        job=job,
        score=max(0, sum(points.values())),
        location_status=status,
        matched_skills=matched,
        other_skills_mentioned=missing,
        missing_requirements=gaps,
        preferred_qualifications=preferred,
        points=points,
    )


def rank(profile: Profile, limit=10, use_semantic=False, exhaustive=False, job_ids=None):
    evaluated = 0

    def candidates():
        nonlocal evaluated
        pool = storage.selected(job_ids) if job_ids else retrieve(profile, exhaustive)
        for job in pool:
            evaluated += 1
            if match := evaluate(profile, job):
                yield match

    matches = heapq.nsmallest(
        max(limit, 150 if use_semantic else limit),
        candidates(),
        key=lambda m: (-m.score, m.job.job_id),
    )
    mode = rerank(matches, profile, use_semantic)
    matches.sort(key=lambda m: (-m.score, m.job.job_id))
    return Results(matches=matches[:limit], evaluated=evaluated, ranking=mode)


def rerank(matches, profile, use_semantic):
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
    return mode
