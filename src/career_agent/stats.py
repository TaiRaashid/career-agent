"""Offline coverage of the visible snapshot."""

import json
import re
from collections import Counter
from datetime import UTC, datetime, timedelta

from . import storage
from .geography import CONFIRMED, POSSIBLE, UNKNOWN, WORLD, location_status
from .matching import EARLY
from .models import Job
from .requirements import experience


def report():
    employers = Counter()
    places = Counter()
    sources = Counter()
    counts = dict.fromkeys(
        "india_based india_remote potential_remote unknown_geo internships "
        "entry_level years_0_2 last_7_days last_30_days unknown_date".split(),
        0,
    )
    today = datetime.now(UTC)
    with storage.connect() as db:
        counts["indexed"] = db.execute("select count(*) from jobs").fetchone()[0]
        counts["active_records"] = storage.totals(db)["records"]
        for row in db.execute("select data from visible"):
            job = Job.model_validate_json(row[0])
            employers[job.company] += 1
            sources[job.source] += 1
            place = job.location or ""
            if place:
                places[place] += 1
            status = location_status(job, ["India"])
            remote = job.remote or re.search(r"\bremote\b", place, re.I)
            if status == WORLD or (status == CONFIRMED and remote):
                counts["india_remote"] += 1
            elif status == CONFIRMED:
                counts["india_based"] += 1
            elif status == UNKNOWN:
                counts["unknown_geo"] += 1
            elif status == POSSIBLE:
                counts["potential_remote"] += 1
            intern = bool(re.search(r"\bintern(ship)?\b", job.title, re.I))
            counts["internships"] += intern
            counts["entry_level"] += bool(not intern and re.search(EARLY, job.title, re.I))
            low, high = experience(job.description or "")
            counts["years_0_2"] += low is not None and low <= 2 and (high is None or high <= 2)
            if job.posted_at is None:
                counts["unknown_date"] += 1
            else:
                delta = today - job.posted_at.replace(tzinfo=job.posted_at.tzinfo or UTC)
                for days in (7, 30):
                    counts[f"last_{days}_days"] += timedelta(0) <= delta <= timedelta(days=days)
    return dict(
        **counts,
        active=sum(sources.values()),
        employers=len(employers),
        providers=sources,
        top_employers=employers.most_common(10),
        top_locations=places.most_common(10),
    )


def main():
    print(json.dumps(report(), indent=2))
