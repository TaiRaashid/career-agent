"""Local-only filtering and reranking over existing deterministic Match objects."""

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from .geography import CONFIRMED, WORLD, location_status, names
from .matching import EARLY, SENIOR, Match, terms
from .models import Job, JobSummary
from .personal import POSITIVE, Preferences
from .storage import identity


def lower(items):
    return {x.casefold() for x in items}


def features(m):
    return lower(m.matched_skills + m.other_skills_mentioned + list(m.job.skills or ()))


def role(title):
    return set(terms([title])) - {"engineer", "developer", "intern", "software", "junior"}


def fresh(job, days, now):
    posted = job.posted_at
    return bool(
        posted
        and days
        and timedelta(0)
        <= now - posted.replace(tzinfo=posted.tzinfo or UTC)
        <= timedelta(days=days)
    )


@dataclass
class Memory:
    prefs: Preferences = field(default_factory=Preferences)
    blocked: set[str] = field(default_factory=set)
    signals: list = field(default_factory=list)
    allowed: set[str] | None = None
    now: datetime = field(default_factory=lambda: datetime.now(UTC))
    mode: str = "learned"

    @classmethod
    def read(cls, journal, mode="learned", allowed=None, saved_only=False):
        result = cls(journal.preferences(), mode=mode, allowed=allowed)
        result.prefs = result.prefs.model_copy(
            update=dict(availability=None, graduation_year=None, compensation=None)
        )
        for e in journal.events():
            if e["stage"] == "Applied":
                result.blocked.update([e["id"], e["link"]])
        for e in journal.current("action").values():
            a = e["action"]
            if a not in POSITIVE:
                result.blocked.update([e["id"], e["link"]])
            if (mode != "learned" and not saved_only) or (saved_only and a != "Saved"):
                continue
            if a in (*POSITIVE, "Wrong role", "Irrelevant skills") and len(result.signals) < 20:
                j = JobSummary.model_validate_json(e["snapshot"])
                result.signals.append((a, role(j.title), lower(json.loads(e["features"]))))
        return result

    def reject(self, m):
        j = m.job
        if j.job_id in self.blocked or identity(j) in self.blocked:
            return "previous action"
        if self.allowed is not None and j.job_id not in self.allowed:
            return "outside requested discovery window"
        return self.preference_filter(j, features(m), m.location_status)

    def preference_filter(self, j, technology, status):
        p = self.prefs
        place = (j.location or "").casefold()
        if lower(p.required) - technology or lower(p.excluded) & technology:
            return "technology filter"
        if names(place).intersection(names(" ".join(p.excluded_locations))) or any(
            re.search(r"\b" + re.escape(x) + r"\b", place) for x in lower(p.excluded_locations)
        ):
            return "excluded location"
        if p.require_location and p.locations and status not in (CONFIRMED, WORLD):
            return "unconfirmed location"
        if (
            p.require_location
            and p.locations
            and location_status(Job.model_validate(j.model_dump()), p.locations)
            not in (CONFIRMED, WORLD)
        ):
            return "location filter"
        if (
            (p.remote == "require" and j.remote is not True)
            or (p.remote == "exclude" and j.remote is not False)
            or (p.hybrid == "exclude" and "hybrid" in place)
        ):
            return "work arrangement"
        intern = bool(re.search(r"\bintern(ship)?\b", j.title, re.I))
        if (p.internships == "require" and not intern) or (
            p.internships == "exclude" and intern
        ):
            return "internship filter"
        if p.require_fresh and p.freshness_days and not fresh(j, p.freshness_days, self.now):
            return "publication date"
        return None

    def changes(self, m):
        p, j = self.prefs, m.job
        tech = features(m)
        title = j.title.casefold()
        place = (j.location or "").casefold()
        reasons = {}
        if self.mode == "baseline":
            return reasons
        if hits := lower(p.preferred) & tech:
            reasons["Preferred technology " + ", ".join(sorted(hits))] = min(9, len(hits) * 4)
        if any(x in title for x in lower(p.roles + p.aliases)):
            reasons["Target title"] = 6
        if any(x in place for x in lower(p.locations)):
            reasons["Preferred location"] = 3
        if (p.remote == "prefer" and j.remote is True) or (
            p.hybrid == "prefer" and "hybrid" in place
        ):
            reasons["Preferred work arrangement"] = 3
        if (
            (p.internships == "prefer" and "intern" in title)
            or (p.level == "entry" and re.search(EARLY, title) and not re.search(SENIOR, title))
            or (p.level == "experienced" and re.search(SENIOR, title))
        ):
            reasons["Preferred career stage"] = 4
        if fresh(j, p.freshness_days, self.now):
            reasons["Inside publication window"] = 4
        if any(
            x in title + " " + j.company.casefold()
            for x in lower(p.company_traits + p.industries)
        ):
            reasons["Industry or company keyword"] = 2
        if self.mode == "learned":
            strength = 0
            for i, (action, words, stack) in enumerate(self.signals):
                similar = bool(words & role(title))
                shared = bool(stack & tech)
                weight = 1 if i < 5 else 0.5
                if action in POSITIVE and (shared or similar):
                    strength += weight
                elif (action == "Wrong role" and similar) or (
                    action == "Irrelevant skills" and shared
                ):
                    strength -= weight
            if strength:
                reasons["Net similarity to explicit feedback"] = max(-6, min(6, strength))
        return reasons


@dataclass
class Pick:
    match: Match
    reasons: dict
    note: str = ""

    @property
    def score(self):
        return self.match.score + sum(self.reasons.values())


def rank(matches, memory):
    picks = []
    seen = set()
    for m in matches:
        key = identity(m.job)
        if key not in seen and not memory.reject(m):
            seen.add(key)
            picks.append(Pick(m, memory.changes(m)))
    picks.sort(key=lambda r: -r.match.score)
    if memory.mode == "baseline":
        return picks
    explore = picks[:10]
    picks.sort(key=lambda r: -r.score)
    employers = set()
    first = []
    rest = []
    for r in picks:
        company = r.match.job.company.casefold()
        if company in employers:
            r.note = "Deferred repeat employer"
            rest.append(r)
        else:
            first.append(r)
            employers.add(company)
    if len(first) > 9:
        candidate = next((r for r in explore if r in first[9:]), None)
        if candidate:
            first.remove(candidate)
            candidate.note = "Baseline exploration slot"
            first.insert(9, candidate)
    return first + rest
