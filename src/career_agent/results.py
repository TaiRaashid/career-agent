"""Session-local match summaries and stable post-ranking filters for the UI."""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from . import matching, storage
from .geography import WORLD
from .models import Job, JobSummary


@dataclass
class Snapshot:
    evaluated: int
    eligible: int
    matches: list[matching.Match]
    mode: str


def cached(session, profile, revision, exhaustive, pass_size, pool):
    key = (profile.model_dump_json(), revision, exhaustive, pass_size, pool)
    if session.get("rank_key") == key:
        return session["rank_result"]
    matches = []
    evaluated = eligible = 0
    for job in matching.retrieve(profile, exhaustive, pass_size):
        evaluated += 1
        status = matching.eligibility(profile, job)
        if not status:
            continue
        eligible += 1
        match = matching.evaluate(profile, job, status)
        if match:
            # Keep full descriptions out of the session cache.
            match.job = JobSummary.model_validate(job.model_dump(exclude={"description"}))
            matches.append(match)

    def order(m):
        return -m.score, m.job.job_id

    matches.sort(key=order)
    mode = "lexical"
    if pool:
        top = matches[: min(pool, 2000)]
        with storage.connect() as db:
            for item in top:
                row = db.execute(
                    "SELECT data FROM active WHERE id=?", (item.job.job_id,)
                ).fetchone()
                if not row:
                    raise ValueError("Index changed during ranking")
                item.job = Job.model_validate_json(row[0])
        mode = matching.rerank(top, profile, True)
        for item in top:
            item.job = JobSummary.model_validate(item.job.model_dump(exclude={"description"}))
        matches.sort(key=order)
    session["rank_result"] = Snapshot(evaluated, eligible, matches, mode)
    session["rank_key"] = key
    return session["rank_result"]


def remote(job, status):
    return bool(
        status == WORLD or job.remote or re.search(r"\bremote\b", job.location or "", re.I)
    )


def select(
    matches,
    marks,
    *,
    view="All",
    score=0,
    days=0,
    level="All",
    remote_only=False,
    geography=(),
    employers=(),
    providers=(),
    exclude_senior=False,
):
    now = datetime.now(UTC)
    for item in matches:
        j = item.job
        state = marks.get(j.job_id)
        if (view == "All" and state == "dismissed") or (
            view != "All" and state != view.lower()
        ):
            continue
        if item.score < score or (providers and j.source not in providers):
            continue
        if employers and j.company not in employers:
            continue
        if geography and item.location_status not in geography:
            continue
        if remote_only and not remote(j, item.location_status):
            continue
        if exclude_senior and re.search(matching.SENIOR, j.title, re.I):
            continue
        intern = re.search(r"\bintern(ship)?\b", j.title, re.I)
        if level == "Internship" and not intern:
            continue
        if level == "Entry-level" and (intern or not re.search(matching.EARLY, j.title, re.I)):
            continue
        if days:
            date = j.posted_at
            if not date or not timedelta(0) <= now - date.replace(
                tzinfo=date.tzinfo or UTC
            ) <= timedelta(days=days):
                continue
        yield item


def diversify(items, cap):
    groups = defaultdict(list)
    main = []
    for item in items:
        group = groups[item.job.company.casefold()]
        if not cap or len(group) < cap:
            main.append(item)
        group.append(item)
    return main, groups


def page(items, size, number):
    start = (number - 1) * size
    return items[start : start + size]
