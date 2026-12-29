"""Read-only coverage and retrieval diagnostics for a local snapshot."""

import json
import re
from collections import Counter
from datetime import UTC, datetime, timedelta

from . import matching, storage
from .geography import CONFIRMED, WORLD, location_status, names
from .intent import SearchIntent
from .models import Job
from .profile import Profile
from .results import remote

SOFTWARE = re.compile(
    r"\b(software|sde|swe|back[ -]?end|front[ -]?end|full[ -]?stack|"
    r"web developer|application developer)\b",
    re.I,
)
COUNTRIES = [
    "United States",
    "United Kingdom",
    "Canada",
    "Germany",
    "France",
    "Brazil",
    "Australia",
    "Mexico",
    "Japan",
    "Ireland",
    "Singapore",
    "Poland",
    "Spain",
    "China",
    "Netherlands",
    "Sweden",
    "Italy",
    "Portugal",
    "Israel",
    "Argentina",
    "Philippines",
    "South Africa",
    "United Arab Emirates",
    "Vietnam",
    "Thailand",
    "Indonesia",
    "South Korea",
    "Malaysia",
    "Turkey",
    "Romania",
    "Switzerland",
    "Taiwan",
    "Pakistan",
    "Ukraine",
    "Colombia",
    "New Zealand",
    "Belgium",
    "Austria",
    "Finland",
    "Denmark",
    "Norway",
    "Egypt",
    "Greece",
    "Thailand",
    "Bangladesh",
    "Saudi Arabia",
    "Chile",
    "Hungary",
    "Nigeria",
]
COUNTRY = re.compile(r"\b(" + "|".join(COUNTRIES) + r"|USA|US|UK)\b", re.I)


def country(place):
    found = {
        {"us": "United States", "usa": "United States", "uk": "United Kingdom"}.get(
            x.lower(), x.title()
        )
        for x in COUNTRY.findall(place)
    }
    if names(place):
        found.add("India")
    if len(found) > 1:
        return "multiple"
    return next(iter(found), "unknown")


def report(stale_days=7):
    today = datetime.now(UTC)
    counts = Counter()
    countries = Counter()
    providers = Counter()
    employers = set()
    with storage.connect() as db:
        counts.update(storage.totals(db))
        counts["stored"] = db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        counts["expired"] = db.execute(
            "SELECT count(*) FROM jobs WHERE expires<=unixepoch()"
        ).fetchone()[0]
        counts["successful_boards"] = db.execute(
            "SELECT count(DISTINCT lower(key)) FROM sources "
            "WHERE board IS NOT NULL AND enabled AND success IS NOT NULL AND count>0"
        ).fetchone()[0]
        for row in db.execute("SELECT data,seen FROM visible"):
            j = Job.model_validate_json(row[0])
            providers[j.source] += 1
            employers.add(j.company.casefold())
            countries[country(j.location or "")] += 1
            status = location_status(j, ["India"])
            eligible = status in (CONFIRMED, WORLD)
            intern = bool(re.search(r"\bintern(ship)?\b", j.title, re.I))
            entry = bool(not intern and re.search(matching.EARLY, j.title, re.I))
            software = bool(SOFTWARE.search(j.title))
            grad = bool(re.search(r"\b(?:graduate|new grad)\b", j.title, re.I))
            counts["stale"] += datetime.fromisoformat(row[1]) < today - timedelta(
                days=stale_days
            )
            counts["unknown_date"] += not j.posted_at
            age = (
                today - j.posted_at.replace(tzinfo=j.posted_at.tzinfo or UTC)
                if j.posted_at
                else None
            )
            for days in (1, 7, 30):
                recent = age is not None and timedelta(0) <= age <= timedelta(days=days)
                counts[f"days_{days}"] += recent
                counts[f"india_software_early_{days}"] += (
                    recent and eligible and software and (entry or intern)
                )
            for label, flag in dict(
                intern=intern,
                entry=entry,
                software=software,
                graduate=grad,
                india_graduate=eligible and grad,
                india_software_graduate=eligible and software and grad,
                india_based=status == CONFIRMED and not remote(j, status),
                india_remote=eligible and remote(j, status),
                india_eligible=eligible,
                india_intern=eligible and intern,
                india_entry=eligible and entry,
                india_software=eligible and software,
                india_software_intern=eligible and software and intern,
                india_software_entry=eligible and software and entry,
                india_remote_software_intern=eligible
                and remote(j, status)
                and software
                and intern,
                india_remote_software_entry=eligible
                and remote(j, status)
                and software
                and entry,
                backend_intern=intern
                and bool(re.search(r"\b(back[ -]?end|server side)\b", j.title, re.I)),
            ).items():
                counts[label] += flag
    return dict(
        as_of=today.isoformat(),
        **counts,
        employers=len(employers),
        providers=providers,
        locations=countries,
    )


def compare():
    data = {}
    for goal, stack in [
        ("backend internships", ["Python", "FastAPI", "SQL"]),
        ("full-stack internships", ["React", "JavaScript", "Node.js"]),
        ("entry level software engineer", ["Java", "Spring Boot", "SQL"]),
    ]:
        intent = SearchIntent.parse(goal)
        profile = Profile(
            skills=stack,
            locations=["India"],
            roles=(intent.roles + intent.aliases)[:6],
            level=intent.level,
        )
        phrases = [intent.roles[0], *intent.aliases]
        phrases += (
            ["intern", "internship"] if profile.level == "intern" else ["graduate", "junior"]
        )
        pool = [j.job_id for j in storage.planned(phrases, 120, 0).jobs]
        groups = {
            "planned120": storage.selected(pool),
            "bounded": matching.retrieve(profile),
            "exhaustive": matching.retrieve(profile, True),
        }
        data[goal] = {}
        for method, records in groups.items():
            counts = Counter()
            for job in records:
                counts["examined"] += 1
                m = matching.evaluate(profile, job)
                if m:
                    counts["scored"] += 1
                    counts[intent.reject(m) or "accepted"] += 1
            data[goal][method] = counts
    return data


if __name__ == "__main__":
    print(json.dumps([report(), compare()], indent=2))
