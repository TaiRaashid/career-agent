"""Targeted synthetic challenge. Compare identical lexical and section-aware candidates."""

import os
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from career_agent import storage, web
from career_agent.models import Job
from career_agent.sources import Batch

# Each group contains one misleading company mention and a relevant role.
PAIRS = [
    (
        "About us\nWe build Python services.\nRequirements\nJava",
        "About the role\nBuild backend APIs.\nRequirements\nPython\nPreferred\nAWS",
    ),
    (
        "Company overview\nPython powers finance.\nResponsibilities\nMaintain PHP services.",
        "Responsibilities\nMaintain Python APIs.\nPreferred qualifications\nKubernetes",
    ),
    (
        "Benefits\nFree Python training.\nRequired skills\nRust",
        "Required skills\nPython or Java\nPreferred skills\nDocker",
    ),
]


def main():
    with (
        TemporaryDirectory() as folder,
        patch.dict(os.environ, {"CAREER_DB": folder + "/temp.db"}),
    ):
        jobs = [
            Job(
                job_id=f"lever:zoox:{i}",
                source="lever",
                title="Backend Intern",
                company=f"Example {i}",
                location="India",
                description=body,
            )
            for i, body in enumerate(x for pair in PAIRS for x in pair)
        ]
        for iteration in range(2):
            start = perf_counter()
            with storage.connect() as db:
                storage.save(db, "lever:zoox", Batch(jobs, []), None)
            print(
                "Ingest" if not iteration else "Repeat",
                round((perf_counter() - start) * 1000, 2),
                "ms",
            )
        request = web.Reviewed(
            experience="Projects\nBuilt Python APIs.",
            skills=["Python"],
            roles=["Backend"],
            locations=["India"],
            level="intern",
        )
        for baseline in (True, False):
            start = perf_counter()
            output = web.shortlist(request, baseline=baseline)
            ids = [int(m.job.job_id.split(":")[-1]) for m in output["matches"]]
            print(
                "lexical" if baseline else "structured",
                ids,
                len(set(ids) & {1, 3, 5}),
                "/ 3 relevant",
                round((perf_counter() - start) * 1000, 2),
                "ms",
            )


if __name__ == "__main__":
    main()
