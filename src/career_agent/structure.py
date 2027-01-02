"""Local section extraction. Preserve the literal passage and original line number."""

import re
from typing import Literal

from pydantic import BaseModel

from .evidence import HEADINGS
from .requirements import DEGREE, MUST, OPTIONAL, YEARS

VERSION = 1
Section = Literal[
    "company",
    "role",
    "responsibilities",
    "requirements",
    "preferred",
    "experience",
    "education",
    "eligibility",
    "compensation",
    "benefits",
    "other",
]
HEADERS = {
    "company": r"about (?:us|the company|our company|[\w &.-]+)|company (?:overview|"
    r"description)|who we are|our mission",
    "role": r"about (?:the |this )?(?:role|position|opportunity|job)|role (?:overview|"
    r"summary)|job (?:description|summary)|the role",
    "responsibilities": r"(?:(?:key|main|your|job|roles and) )?responsibilities|duties|"
    r"what you(?: will|'ll) (?:do|build|work on)|what you'll be doing",
    "requirements": r"(?:minimum |required |basic |technical |key )?(?:qualifications|"
    r"skills|requirements)|must.haves?|what (?:we're looking for|you bring|you need)",
    "preferred": r"preferred(?: qualifications| skills| experience)?|nice.to.haves?|"
    r"bonus(?: points)?|good to have|optional",
    "experience": r"(?:(?:required|work|prior|professional) )?experience(?: required)?",
    "education": r"education(?:al qualifications)?|academic requirements",
    "eligibility": r"eligibility(?: criteria)?|work authorization|location|who can apply",
    "compensation": r"salary|compensation|stipend|pay range",
    "benefits": r"benefits|perks(?: and benefits)?|what we offer|why join us|equal opportunity",
}
# Resolve specific role headings before the generic "About <employer>" heading.
ORDER = ["role", *(k for k in HEADERS if k != "role")]


class Passage(BaseModel):
    section: Section
    source_line: int
    text: str
    priority: Literal["mandatory", "preferred", "unspecified"] = "unspecified"
    operator: Literal["all", "any", "review"] = "all"
    skills: list[str] = []
    years: tuple[int, int | None] | None = None


class JobStructure(BaseModel):
    version: int = VERSION
    passages: list[Passage]
    truncated: bool = False


class ResumePoint(BaseModel):
    source_line: int
    section: str
    text: str
    skills: list[str]
    activity: bool


def heading(raw):
    return raw.strip(" #*•-\t:").lower().replace("’", "'")


def job_sections(description):
    from .fit import BACKGROUND, INJECT, capabilities

    section = "other"
    items = []
    truncated = len(description) > 30000
    for number, original in enumerate(description[:30000].splitlines(), 1):
        raw = original.strip(" #*•-\t")
        prefix, sep, rest = raw.partition(":")
        name = heading(prefix)
        key = next(
            (k for k in ORDER if len(name) <= 64 and re.fullmatch(HEADERS[k], name)), None
        )
        if key:
            section = key
            if not sep:
                continue
            raw = rest.strip(" *")
        for piece in re.split(r"(?<=[.!?])\s+|;", raw):
            text = piece.strip(" •-*\t")
            if not text or INJECT.search(text) or not re.search(r"\w", text):
                continue
            if len(items) >= 120:
                return JobStructure(passages=items, truncated=True)
            truncated |= len(text) > 500
            text = text[:500]
            low = text.lower()
            kind = section
            must = MUST.search(low)
            optional = OPTIONAL.search(low) or re.search(
                r"\b(is useful|would be helpful|a bonus)\b", low
            )
            if BACKGROUND.search(text) and not must:
                kind = "company"
            elif kind == "other" or (
                kind in ("company", "role", "benefits")
                and must
                and re.search(r"\b(?:you|candidate|applicant|must have)\b", low)
            ):
                if re.match(
                    r"(build|maintain|design|develop|implement|you will|you.ll|"
                    r"responsibilities)\b",
                    low,
                ):
                    kind = "responsibilities"
                elif optional:
                    kind = "preferred"
                elif must:
                    kind = "requirements"
            years = YEARS.search(low)
            if kind in ("other", "requirements"):
                if years:
                    kind = "experience"
                elif DEGREE.search(text):
                    kind = "education"
                elif re.search(r"enrolled|citizenship|visa|right to work", low):
                    kind = "eligibility"
            priority = "unspecified"
            if optional or (kind == "preferred" and not must):
                priority = "preferred"
            elif must or kind == "requirements" or section == "requirements":
                priority = "mandatory"
            operator = "all"
            if re.search(r"\bor\b", low):
                operator = "review" if re.search(r"\band\b", low) else "any"
            items.append(
                Passage(
                    section=kind,
                    source_line=number,
                    text=text,
                    priority=priority,
                    operator=operator,
                    skills=sorted(capabilities(text)),
                    years=(int(years[1]), int(years[2]) if years[2] else None)
                    if years
                    else None,
                )
            )
    return JobStructure(passages=items, truncated=truncated)


def resume_sections(text):
    from .fit import ACTION, INJECT, SENSITIVE, capabilities

    current = "resume"
    points = []
    for n, line in enumerate(text.splitlines(), 1):
        prefix, sep, rest = line.partition(":")
        name = heading(prefix)
        if name in HEADINGS or name in (
            "employment history",
            "internships",
            "relevant experience",
            "selected projects",
            "work history",
        ):
            current = HEADINGS.get(name, "projects" if "project" in name else "experience")
            if not sep:
                continue
            line = rest
        elif name in (
            "interests",
            "objective",
            "desired skills",
            "learning goals",
            "references",
            "target roles",
            "preferred locations",
        ):
            current = "ignore"
        line = line.strip(" \t•-*")
        if not line or current == "ignore" or INJECT.search(line) or SENSITIVE.search(line):
            continue
        points.append(
            ResumePoint(
                source_line=n,
                section=current,
                text=line,
                skills=sorted(capabilities(line)),
                activity=current != "skills" and bool(ACTION.search(line)),
            )
        )
    return points
