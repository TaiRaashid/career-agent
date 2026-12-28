"""Translate explicit goal evidence into editable filters. Planning never edits them."""

import re
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .geography import CONFIRMED, FOREIGN, NAMES, OTHER_MARKETS, PATTERN, WORLD, names
from .matching import EARLY
from .models import Text
from .profile import Level
from .taxonomy import PATTERNS

ROLES = {
    "backend": ["backend", "back end", "server side"],
    "frontend": ["frontend", "front end", "client side"],
    "full stack": ["full stack", "fullstack"],
    "graduate engineer trainee": ["graduate engineer trainee", "graduate trainee"],
    "trainee": ["trainee"],
    "software engineer": ["software engineer", "software developer", "sde", "swe"],
    "data engineer": ["data engineer"],
    "developer": ["developer"],
}
NEG = r"\b(?:without|excluding|exclude|avoid|no|not)\s+"
SOFT = r"\b(?:prefer(?:red|ably)?|optional|nice to have|a plus|bonus)\b"


def normal(value):
    return re.sub(r"[-\s]+", " ", value.lower()).strip()


def contains(text, phrase):
    return bool(re.search(r"\b" + re.escape(normal(phrase)) + r"s?\b", normal(text)))


def skill_spans(goal):
    found = sorted(
        (m.start(), -m.end(), key) for key, p in PATTERNS.items() for m in p.finditer(goal)
    )
    end = 0
    for start, negative, key in found:
        if start >= end:
            end = -negative
            yield start, end, key


class SearchIntent(BaseModel, extra="forbid"):
    roles: list[Text] = []
    aliases: list[Text] = []
    required: list[Text] = []
    alternatives: list[list[Text]] = []
    preferred: list[Text] = []
    excluded: list[Text] = []
    locations: list[Text] = []
    excluded_locations: list[Text] = []
    level: Level = "any"
    remote: Literal["any", "required", "preferred", "excluded"] = "any"
    recent: bool = False
    days: int | None = Field(None, ge=1, le=365)
    student: Literal["any", "preferred", "required"] = "any"
    exclusions: list[Text] = []
    worldwide_only: bool = False

    @model_validator(mode="after")
    def coherent(self):
        if any(
            x not in PATTERNS
            for x in self.required
            + self.preferred
            + self.excluded
            + [s for group in self.alternatives for s in group]
        ):
            raise ValueError("Choose a known technology")
        if set(self.required) & set(self.excluded) or any(
            not set(g) - set(self.excluded) for g in self.alternatives
        ):
            raise ValueError("Conflicting skill requirements")
        if any(
            x.lower() not in NAMES - {"india"} for x in self.locations + self.excluded_locations
        ):
            raise ValueError("Choose Indian locations")
        if names(" ".join(self.locations)) & names(" ".join(self.excluded_locations)):
            raise ValueError("Conflicting location filters")
        return self

    @classmethod
    def parse(cls, goal):
        g = normal(goal)
        if FOREIGN.search(g) or OTHER_MARKETS.search(g) or re.search(NEG + "india", g):
            raise ValueError("Only India and eligible worldwide searches are supported")
        exclusions = re.findall(
            NEG + r"(senior|lead|intern(?:ship)?|manager|contract|staff)s?\b", g
        )
        clean = re.sub(NEG + r"(intern(?:ship)?s?)\b", "", g)
        blocked = {
            city
            for hit in PATTERN.finditer(g)
            if re.search(NEG + r"$", g[: hit.start()])
            for city in names(hit[0])
        }
        level = (
            "intern"
            if re.search(r"\bintern(ship)?s?\b", clean)
            else (
                "entry"
                if re.search(r"\b(entry level|freshers?|graduate|junior|new grad)\b", g)
                else "any"
            )
        )
        roles = []
        for role, aliases in ROLES.items():
            if role in ("developer", "trainee") and roles:
                continue
            if any(contains(g, a) for a in aliases):
                if any(re.search(NEG + re.escape(a), g) for a in aliases):
                    exclusions.extend(aliases)
                else:
                    roles.append(role)
        if len(roles) > 1 and "software engineer" in roles:
            roles.remove("software engineer")
        aliases = [a for r in roles for a in ROLES[r] if a != r]
        remote = "any"
        if contains(g, "remote"):
            remote = (
                "excluded"
                if re.search(NEG + "remote", g)
                else (
                    "preferred"
                    if re.search(SOFT + r"\s+remote|remote\s+(?:is )?" + SOFT, g)
                    else "required"
                )
            )
        days = re.search(r"(?:last|past|within)\s+(\d+)\s+days?", g)
        student = "any"
        if re.search(r"\b(?:for|accepting|open to|eligible for|welcome)\s+students?\b", g):
            student = "preferred" if re.search("prioriti|prefer", g) else "required"
        fields = {"required": [], "excluded": [], "preferred": []}
        groups = []
        previous_group_end = -1
        spans = list(skill_spans(goal))
        previous = 0
        mode = "required"
        for i, (start, end, key) in enumerate(spans):
            before = goal[previous:start].lower()
            after = goal[end : spans[i + 1][0] if i + 1 < len(spans) else None].lower()
            previous = end
            if re.search(r"[,;]|\b(but|with)\b", before):
                mode = "required"
            if re.search(NEG + r"$", before):
                mode = "excluded"
            elif re.match(r"\s+(?:is )?(?:required|mandatory|essential)\b", after):
                mode = "required"
            elif re.search(SOFT + r"[:\s]*$", before) or re.match(r"\s+(?:is )?" + SOFT, after):
                mode = "preferred"
            elif re.search(r"\b(must|required|mandatory)\b", before):
                mode = "required"
            if mode == "required" and re.fullmatch(r"\s*(or|/)\s*", before):
                if groups and previous_group_end == i - 1:
                    groups[-1].append(key)
                elif fields["required"]:
                    groups.append([fields["required"].pop(), key])
                else:
                    fields[mode].append(key)
                previous_group_end = i
            else:
                fields[mode].append(key)
        return cls(
            roles=roles,
            aliases=aliases,
            locations=sorted(names(g) - {"india"} - blocked),
            excluded_locations=sorted(blocked),
            level=level,
            remote=remote,
            student=student,
            exclusions=exclusions,
            recent=bool(re.search("recent|latest|newest", g)),
            days=int(days[1]) if days else None,
            worldwide_only="worldwide" in g and "india" not in g,
            alternatives=groups,
            **fields,
        )

    def terms(self):
        return list(
            dict.fromkeys(
                self.roles
                + self.required
                + [x for group in self.alternatives for x in group]
                + self.aliases
                + self.preferred
            )
        )

    def reject(self, m):
        j = m.job
        if j.source == "sample" or m.location_status not in (CONFIRMED, WORLD):
            return "location unknown"
        if self.worldwide_only and m.location_status != WORLD:
            return "not worldwide"
        if self.locations and not names(" ".join(self.locations)) & names(j.location or ""):
            return "city"
        if names(" ".join(self.excluded_locations)) & names(j.location or ""):
            return "excluded city"
        if self.remote == "required" and j.remote is not True:
            return "remote unconfirmed"
        if self.remote == "excluded" and j.remote is not False:
            return "onsite unconfirmed"
        title = j.title.lower()
        if self.roles and not any(contains(title, a) for a in self.roles + self.aliases):
            return "role"
        if any(contains(title, x) for x in self.exclusions):
            return "excluded title"
        intern = bool(re.search(r"\bintern(ship)?\b", title))
        if (
            self.level == "intern"
            and not intern
            or self.level == "entry"
            and (intern or not re.search(EARLY, title) and "trainee" not in title)
        ):
            return "level"
        if self.student == "required" and not m.student_evidence:
            return "student eligibility unconfirmed"
        if self.days and (
            not j.posted_at or j.posted_at < datetime.now(UTC) - timedelta(days=self.days)
        ):
            return "freshness"
        have = evidence(m)
        if set(self.excluded) & have:
            return "excluded skill"
        if not set(self.required) <= have or any(not set(g) & have for g in self.alternatives):
            return "missing skill evidence"
        return None


def evidence(m):
    return set(m.matched_skills + m.other_skills_mentioned) | set(m.job.skills or ())


def ranked(s):
    intent = s.intent or SearchIntent()

    def key(m):
        date = m.job.posted_at
        bonus = (
            len(set(intent.preferred) & evidence(m))
            + int(intent.remote == "preferred" and m.job.remote is True)
            + int(intent.student == "preferred" and m.student_evidence)
        )
        return (
            -bonus,
            -date.toordinal() if date and intent.recent else 0,
            -m.score,
            m.job.job_id,
        )

    seen = set()
    first = []
    rest = []
    for m in sorted(s.shortlist.values(), key=key):
        employer = m.job.company.casefold()
        (rest if employer in seen else first).append(m)
        seen.add(employer)
    return (first + rest)[:10]
