"""Offline demo. The planner is scripted unless --ollama is explicitly supplied."""

import argparse
import asyncio
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from career_agent import storage, web
from career_agent.agent import Settings, run
from career_agent.agent_eval import Script, local
from career_agent.models import Job
from career_agent.sources import Batch

# One-based IDs. Positive labels require the target role and relevant project skills.
# All other pairs are negatives. The third profile is reserved for reporting.
CASES = (
    ("Backend", "Built a Python API with FastAPI and PostgreSQL.", {1, 2, 3, 4}),
    ("Frontend", "Developed React components with TypeScript and JavaScript.", {5, 6, 7}),
    ("Data", "Built SQL reports with Python and Pandas.", {8, 9, 10}),
)
POSTINGS = (
    ("Backend Intern", "Build Python APIs with FastAPI and PostgreSQL."),
    ("Backend Developer Intern", "Implement Python services for order processing."),
    ("Backend Engineering Internship", "Maintain PostgreSQL migrations and Python tests."),
    ("Backend API Intern", "Write FastAPI endpoints for a scheduling service."),
    ("Frontend Intern", "Develop React dashboards in TypeScript."),
    ("Frontend Developer Internship", "Test JavaScript forms and React components."),
    ("Frontend Engineering Intern", "Implement accessible layouts with TypeScript."),
    ("Data Analyst Intern", "Prepare weekly SQL reports with Python."),
    ("Data Science Internship", "Analyze retention using Python and Pandas."),
    ("Data Analytics Intern", "Build SQL dashboards and check data quality."),
    ("Backend Intern", "Maintain Java and Spring Boot services."),
    ("Data Intern", "Validate Excel workbooks and maintain inventory."),
    ("Frontend Intern", "Design layouts with HTML and CSS only."),
    ("Senior Backend Engineer", "Lead Python and FastAPI delivery."),
    ("Data Engineer", "Manage PostgreSQL jobs with SQL."),
    ("Frontend Intern", "Build React forms in TypeScript."),
    ("Backend Intern", "Implement Python and PostgreSQL services."),
    ("Data Science Intern", "Use Python and Pandas in analytics."),
    ("Backend Intern", "Document Java APIs. Python is not used."),
    ("Marketing Intern", "Review campaigns for a Python course."),
)


def seed():
    target = os.environ.get("CAREER_DB")
    if not target or Path(target).exists():
        raise ValueError("Set CAREER_DB to a new disposable file before seeding.")
    jobs = [
        Job(
            job_id=f"lever:zoox:{i}",
            source="lever",
            title=title,
            company=f"Fictional employer {i}",
            description=description,
            location="United States" if i in (16, 17, 18) else "India",
        )
        for i, (title, description) in enumerate(POSTINGS, 1)
    ]
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch(jobs, []), None)


def show(method, matches, expected, seconds):
    ids = [int(m.job.job_id.rsplit(":", 1)[1]) for m in matches[:3]]
    violations = set(ids) & {14, 15, 16, 17, 18}
    print(
        method,
        ids,
        "relevant",
        len(set(ids) & expected),
        "/ 3",
        "level/location violations",
        len(violations),
        "seconds",
        round(seconds, 3),
    )


async def compare(live):
    with (
        TemporaryDirectory() as folder,
        patch.dict(os.environ, {"CAREER_DB": folder + "/jobs.db"}),
    ):
        seed()
        # Deliberate first miss. The script requests profile matching on refinement.
        trace = await run(
            "Backend internships in India",
            text="Built a Python API with FastAPI and PostgreSQL.",
            planner=Script("Django"),
            connect=local,
            config=Settings(history=":memory:", refinements=1),
        )
        print("Scripted recovery from a narrow Django search")
        for event in trace.history:
            if event["node"] == "execute_mcp_tool":
                print("  ", event["tool"], event.get("count"))
            if event["node"] == "refine":
                print("   refine -> profile matching")
        print(
            "Final results",
            len(trace.final),
            "fallback",
            trace.fallback,
            "model calls 0",
            "seconds",
            round(trace.elapsed, 3),
        )
        for role, text, expected in CASES:
            print(role)
            profile = web.profile(web.Resume(experience=text))
            inputs = web.Reviewed(
                experience=text,
                skills=profile.skills,
                roles=[role],
                locations=["India"],
                level="intern",
            )
            start = perf_counter()
            baseline = web.shortlist(inputs, baseline=True)
            show("lexical", baseline["matches"], expected, perf_counter() - start)
            start = perf_counter()
            result = web.shortlist(inputs)
            show("structured", result["matches"], expected, perf_counter() - start)
            candidate = profile.model_copy(update=inputs.model_dump(exclude={"experience"}))
            state = await run(
                f"{role} internships in India",
                profile=candidate,
                planner=None if live else Script(role),
                connect=local,
                config=Settings(history=":memory:", refinements=1),
            )
            show("ollama" if live else "scripted", state.final, expected, state.elapsed)
            print(
                "MCP",
                [e["tool"] for e in state.history if e["node"] == "execute_mcp_tool"],
                "fallback",
                state.fallback,
                "model calls",
                state.calls if live else 0,
                "refinements",
                sum(e["node"] == "refine" for e in state.history),
                state.errors,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", action="store_true")
    asyncio.run(compare(parser.parse_args().ollama))
