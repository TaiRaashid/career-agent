"""Offline held-out recommendation benchmark. No disk, model or network required."""

import json
import math
import statistics
import time
import tracemalloc
from datetime import UTC, datetime, timedelta

from .matching import evaluate
from .models import Job
from .personal import Journal, Preferences
from .profile import Profile
from .recommend import Memory, rank

TODAY = datetime(2026, 12, 29, tzinfo=UTC)
# Fixed editorial relevance sets, not computed from the ranker's inputs.
CASES = [
    ("backend", ["Python", "Java", "SQL"], "Python", "Backend", {2, 4, 6, 9, 11, 13, 16, 18}),
    (
        "web",
        ["React", "TypeScript", "JavaScript"],
        "React",
        "Frontend",
        {1, 3, 5, 7, 10, 12, 15, 17},
    ),
    ("platform", ["Go", "Docker", "Python"], "Go", "Platform", {4, 6, 8, 11, 13, 14, 16, 18}),
]
# The repeated employer and missing publication dates are intentional.
POSTINGS = [
    ("Aster", "Frontend Engineer", "React TypeScript", 45),
    ("Aster", "Backend Engineer", "Java SQL", 30),
    ("Aster", "UI Engineer", "JavaScript React", 5),
    ("Tern", "Platform Engineer", "Python Docker", None),
    ("Fern", "Frontend Engineer", "React", 8),
    ("Alto", "API Engineer", "Python Go", 20),
    ("Wave", "Web Engineer", "TypeScript", 3),
    ("Rain", "Systems Engineer", "Go Docker", 2),
    ("Mesa", "Backend Engineer", "Java", None),
    ("Sky", "Frontend Engineer", "React", 1),
    ("Node", "Cloud Engineer", "Go Python", 6),
    ("Lime", "Web Engineer", "React JavaScript", 30),
    ("Rust", "Backend Engineer", "Go", 7),
    ("Pear", "Platform Engineer", "Docker", 8),
    ("Ink", "Mobile Engineer", "React", 5),
    ("Star", "Infrastructure Engineer", "Python Docker", 60),
    ("Fair", "UI Engineer", "TypeScript React", None),
    ("Glade", "Backend Engineer", "Python", 2),
    ("Jet", "Software Engineer", "React Python Go", 1),
    ("Next", "Software Engineer", "Go Python React", 1),
    ("Tree", "Product Engineer", "Python React Docker Java Go", 1),
    ("Tree", "Product Engineer", "JavaScript SQL Docker", None),
]
HISTORIES = {
    "cold": [],
    "sparse": ["Saved"],
    "conflict": ["Saved", "Wrong role"],
    "positive": ["Saved", "Interested", "Saved"],
    "drift": ["Wrong role"] * 5 + ["Saved"] * 5,
}


def fixture(case, history):
    _, stack, tech, role, _ = case
    journal = Journal()
    journal.save(
        Preferences(
            preferred=[tech], freshness_days=7, require_location=True, locations=["India"]
        )
    )
    profile = Profile(skills=stack, roles=["Engineer"], locations=["India"])
    for i, a in enumerate(HISTORIES[history]):
        journal.record(
            Job(job_id=f"job-{100 + i}", company="Training", title=role + " Engineer"), action=a
        )
    pool = []
    for i, (company, title, skills, age) in enumerate(POSTINGS, 1):
        job = Job(
            job_id=f"job-{i:03}",
            company=company,
            title=title,
            description=skills,
            location=None if i == 19 else "India",
            posted_at=TODAY - timedelta(days=age) if age is not None else None,
        )
        if i == 20:
            journal.record(job, stage="Applied", confirmed=True)
        pool.append(evaluate(profile, job))
    return journal, pool + [pool[1]]


def score(picks, gold):
    ids = [int(p.match.job.job_id[-3:]) for p in picks[:10]]
    hits = [i for i, n in enumerate(ids, 1) if n in gold]

    def dcg(positions):
        return sum(1 / math.log2(i + 1) for i in positions)

    return dict(
        precision=len(hits) / 10,
        recall=len(hits) / len(gold),
        ndcg=dcg(hits) / dcg(range(1, min(10, len(gold)) + 1)),
        mrr=1 / hits[0] if hits else 0,
        employers=len({p.match.job.company for p in picks[:10]}),
        eligible=len(picks),
        violations=len(set(ids) & {19, 20}) / 10,
        duplicate=(len(ids) - len(set(ids))) / 10,
    )


def benchmark():
    results = {}
    for mode in ("baseline", "explicit", "learned"):
        rows = []
        slices = {}
        for history in HISTORIES:
            scores = []
            for case in CASES:
                journal, pool = fixture(case, history)
                memory = Memory.read(journal, mode)
                memory.now = TODAY
                tracemalloc.start()
                before = time.perf_counter()
                picks = rank(pool, memory)
                ms = (time.perf_counter() - before) * 1000
                peak = tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
                rows.append(dict(**score(picks, case[-1]), ms=ms, kib=peak / 1024))
                scores.append(rows[-1]["ndcg"])
                journal.db.close()
            slices[history] = round(statistics.mean(scores), 4)
        results[mode] = {k: round(statistics.mean(r[k] for r in rows), 4) for k in rows[0]}
        results[mode]["ndcg_by_history"] = slices
    return results


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
