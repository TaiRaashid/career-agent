"""Run both lexical rankers on one isolated synthetic snapshot."""

import argparse
import csv
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path
from types import ModuleType

from career_agent import matching, storage
from career_agent.models import Job
from career_agent.sources import Batch

BASE = "7523aab1068c9f5414a6d3fd3538a978b8b99945"


def baseline():
    # Execute only the exact trusted Phase 4 revision, independent of current branch.
    old = ModuleType("phase4")
    old.__package__ = "career_agent"
    for module in ["profile", "matching"]:
        source = subprocess.check_output(
            ["git", "show", f"{BASE}:src/career_agent/{module}.py"]
        )
        source = source.replace(b"from .profile import Profile, skills", b"")
        exec(compile(source, module, "exec"), old.__dict__)
    return old


def metrics(ids, grades):
    labels = [grades[i] for i in ids[:10]]

    def dcg(values):
        return sum((2**v - 1) / math.log2(i + 2) for i, v in enumerate(values))

    hits = sum(v > 0 for v in labels)
    return [
        hits / 10,
        hits / sum(v > 0 for v in grades),
        dcg(labels) / dcg(sorted(grades, reverse=True)[:10]),
    ]


def measure(engine, jobs, rows, exhaustive=False):
    scores = []
    for role, skills in [
        ("backend", ["Python", "SQL", "REST"]),
        ("frontend", ["JavaScript", "React", "CSS"]),
    ]:
        profile = engine.Profile(
            roles=[role + " engineer", role + " developer", "software engineer"],
            skills=skills,
            locations=["India"],
            level="entry",
            years=0,
        )
        results = engine.rank(profile, 10, **({"exhaustive": True} if exhaustive else {}))
        scores.append(
            metrics(
                [int(m.job.external_id) for m in results.matches],
                [int(row[role]) for row in rows],
            )
        )
    labels = {
        "India location": "confirmed",
        "worldwide listing": "world",
        "outside preference": "out",
        "confirmed location match": "confirmed",
        "worldwide remote": "world",
        "unknown eligibility": "unknown",
        "unconfirmed": "potential",
        "location match": "confirmed",
    }
    geo = mandatory = 0
    for job, row in zip(jobs, rows, strict=True):
        geo += labels.get(engine.location_status(job, ["India"])) == row["geo"]
        # Hold all other gates neutral and ask whether the zero-year probe lacks a prerequisite.
        probe = engine.evaluate(
            engine.Profile(years=0, roles=["engineer"]),
            job.model_copy(update={"title": "Engineer"}),
        )
        mandatory += bool(probe.missing_requirements) == bool(int(row["mandatory"]))
    return dict(
        precision10=sum(x[0] for x in scores) / 2,
        recall10=sum(x[1] for x in scores) / 2,
        ndcg10=sum(x[2] for x in scores) / 2,
        geography=geo / len(rows),
        mandatory=mandatory / len(rows),
    )


def compare_index():
    for level in ("entry", "intern"):
        profile = matching.Profile(
            skills=["Python", "REST", "SQL", "Git", "Docker"],
            roles=["backend developer", "software engineer"],
            locations=["India"],
            level=level,
            years=0,
        )
        bounded = matching.rank(profile)
        complete = matching.rank(profile, exhaustive=True)
        ids = {m.job.job_id for m in bounded.matches}
        missed = [m.job.job_id for m in complete.matches if m.job.job_id not in ids]
        print(
            json.dumps(
                dict(
                    level=level,
                    bounded=bounded.evaluated,
                    all=complete.evaluated,
                    top_ten_overlap=len(complete.matches) - len(missed),
                    missed=missed,
                )
            )
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", action="store_true")
    if parser.parse_args().index:
        return compare_index()
    with Path("tests/relevance.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    jobs = [
        Job(
            job_id=f"lever:zoox:{i:02}",
            company="Synthetic",
            external_id=str(i),
            title=row["title"],
            description=row["description"],
            location=row["location"] or None,
            source="lever",
        )
        for i, row in enumerate(rows)
    ]
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CAREER_DB"] = str(Path(tmp) / "test.sqlite3")
        with storage.connect() as db:
            storage.save(db, "lever:zoox", Batch(jobs, []), None)
        print(
            json.dumps(
                {
                    "phase4": measure(baseline(), jobs, rows),
                    "phase5": measure(matching, jobs, rows),
                    "exhaustive": measure(matching, jobs, rows, True),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
