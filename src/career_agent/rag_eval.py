"""Synthetic, isolated retrieval and drafting experiments."""

import math
import os
from statistics import mean
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import storage
from .evidence import Evidence, Library
from .models import Job
from .preparation import Request, prepare
from .retrieval import retrieve
from .sources import Batch

PROFILES = [
    (
        "Backend Developer",
        "Python and FastAPI",
        [
            "I built a FastAPI service in Python to track library loans.",
            "I indexed PostgreSQL tables to speed up slow queries.",
            "I automated unit testing with Pytest for the library API.",
            "I packaged an API in Docker and deployed it to Linux.",
            "I maintained Java billing services for a retail team.",
            "I earned a computer science degree in 2024.",
            "I mentored students at a weekend coding club.",
            "I designed HTML pages for the campus festival.",
        ],
        [
            ("FastAPI Python web service", [0]),
            ("database performance optimization", [1]),
            ("automated tests for endpoints", [2]),
            ("Linux deployment Docker", [3]),
        ],
    ),
    (
        "Data Analyst",
        "SQL and Pandas",
        [
            "I analysed retail orders using SQL and Pandas.",
            "I designed Tableau dashboards for weekly revenue reporting.",
            "I removed duplicates and corrected missing values in customer records.",
            "I forecast monthly inventory demand using Python.",
            "I built a static HTML portfolio.",
            "I received a statistics diploma in 2023.",
            "I scheduled meetings for a university society.",
            "I tested a Flask login page.",
        ],
        [
            ("SQL retail orders", [0]),
            ("sales visualization", [1]),
            ("data cleaning and deduplication", [2]),
            ("inventory demand forecasting", [3]),
        ],
    ),
    (
        "Frontend Engineer",
        "React and TypeScript",
        [
            "I built an accessible React checkout in TypeScript.",
            "I added keyboard navigation and screen reader labels to forms.",
            "I reduced initial loading time by compressing large images.",
            "I created reusable CSS components for responsive mobile layouts.",
            "I wrote Java scripts for a payroll service.",
            "I completed an online design course.",
            "I organized a community art exhibition.",
            "I migrated SQLite data into PostgreSQL.",
        ],
        [
            ("React TypeScript checkout", [0]),
            ("accessible forms keyboard", [1]),
            ("faster page rendering", [2]),
            ("mobile CSS layouts", [3]),
        ],
    ),
]


def corpus(lines):
    lib = Library()
    for i, line in enumerate(lines):
        lib.put(
            Evidence(
                id=f"item{i}",
                document="synthetic",
                original=line,
                status="verified",
                section="projects" if i < 4 else "education" if i == 5 else "experience",
            )
        )
    return lib


def metrics(ids, wanted):
    gains = [int(i in wanted) for i in ids[:5]]
    hits = sum(gains)
    dcg = sum(v / math.log2(i + 2) for i, v in enumerate(gains))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(5, len(wanted))))
    return dict(
        precision5=hits / 5,
        recall5=hits / len(wanted),
        mrr=1 / (1 + gains.index(1)) if hits else 0,
        ndcg5=dcg / ideal,
    )


def peak_mb():
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("peak", ctypes.c_size_t),
                ("rest", ctypes.c_size_t * 7),
            ]

        data = Counters()
        if ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(data), ctypes.sizeof(data)
        ):
            return round(data.peak / 1048576, 1)
    return None


async def evaluate(vectors=False, live=False):
    modes = ["bm25", "semantic", "hybrid"] if vectors else ["bm25"]
    scores = {key: [] for key in modes}
    drafts = {"without": [], "with": []}
    with (
        TemporaryDirectory() as folder,
        patch.dict(os.environ, {"CAREER_DB": folder + "/fixture.db"}),
    ):
        for title, stack, lines, questions in PROFILES:
            lib = corpus(lines)
            for mode in modes:
                for query, wanted in questions:
                    hits, used = retrieve(lib, query, mode)
                    if mode != used:
                        raise RuntimeError("Requested encoder unavailable")
                    scores[mode].append(metrics([int(h.eid[4:]) for h in hits], wanted))
            if live:
                job = Job(
                    job_id="lever:zoox:91",
                    source="lever",
                    title=title,
                    company="Example Labs",
                    location="India",
                    description=f"Required skills: {stack}.",
                )
                with storage.connect() as db:
                    storage.save(db, "lever:zoox", Batch([job], []), None)
                req = Request(job.job_id, lib, "Cover letter", mode=modes[-1])
                for name in drafts:
                    draft = await prepare(req, control=name == "without")
                    drafts[name].append(draft)
                    print(
                        title,
                        name,
                        round(draft.seconds, 2),
                        draft.text or draft.notice,
                        [c.evidence_ids for c in draft.claims],
                        flush=True,
                    )
            lib.db.close()
    for mode, rows in scores.items():
        print(mode, {key: round(mean(r[key] for r in rows), 4) for key in rows[0]})
    if live:
        for name, results in drafts.items():
            claims = [c for r in results for c in r.claims + r.rejected]
            print(
                name,
                dict(
                    success=sum(bool(r.text) for r in results),
                    runs=len(results),
                    seconds=round(mean(r.seconds for r in results), 3),
                    claims=len(claims),
                    unsupported=mean(bool(c.flags) for c in claims) if claims else None,
                    references=mean(bool(c.evidence_ids) for c in claims) if claims else None,
                    errors=sum("unavailable" in r.notice for r in results),
                ),
            )
    print("Python peak working set MiB", peak_mb())


if __name__ == "__main__":
    import argparse
    import asyncio

    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", action="store_true")
    parser.add_argument("--live", action="store_true")
    asyncio.run(evaluate(**vars(parser.parse_args())))
