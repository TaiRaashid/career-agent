"""Offline comparative benchmark. Import the pinned baseline from local Git only."""

import asyncio
import importlib
import json
import math
import os
import subprocess
import sys
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from . import agent, storage
from .agent_eval import local
from .scenarios import DEV, FAULTS, jobs
from .sources import Batch

BASE = "86febf087c6bfda4e5a4c88013660a9ca293c8bb"
MODES = ["phase7", "deterministic", "schema", "native", "hybrid"]
TEXT = (
    "Skills: Python, Java, JavaScript, TypeScript, Node.js, PostgreSQL, React, "
    "SQL, Rust, Linux, Docker, Kubernetes, AWS, Azure, Kotlin, C++, Kafka, FastAPI, Redis, "
    "Terraform, Pytest"
)


def baseline(folder):
    root = Path(__file__).resolve().parents[2]
    package = Path(folder) / "phase7_snapshot"
    package.mkdir()
    (package / "__init__.py").write_text(
        "__path__.append(" + repr(str(root / "src/career_agent")) + ")"
    )
    for name in ["agent", "local_model"]:
        data = subprocess.check_output(
            [
                "git",
                "-c",
                f"safe.directory={root.as_posix()}",
                "show",
                f"{BASE}:src/career_agent/{name}.py",
            ],
            cwd=root,
        )
        (package / f"{name}.py").write_bytes(data)
    sys.path.insert(0, folder)
    try:
        return importlib.import_module("phase7_snapshot.agent")
    finally:
        sys.path.remove(folder)


def score(ids, wanted, best):
    def gain(i):
        return 3 if i in best else int(i in wanted)

    def dcg(items):
        return sum(gain(i) / math.log2(n + 2) for n, i in enumerate(items[:10]))

    hits = len(set(ids[:10]) & set(wanted))
    return dict(
        precision=hits / 10,
        recall=hits / len(wanted) if wanted else None,
        ndcg=dcg(ids) / dcg(sorted(wanted, key=gain, reverse=True)) if wanted else None,
    )


async def trial(mod, mode, case, records, live, fault):
    goal, terms, wanted, best = case
    args = dict(
        history=":memory:", refinements=1, method=mode if mode in MODES[2:] else "schema"
    )
    if mod is agent:
        args["deterministic"] = mode == "deterministic"
    config = mod.Settings(**args)
    actions = []
    errors = []
    tokens = []

    class Probe(mod.Planner):
        async def healthy(self):
            if fault and terms == "offline":
                errors.append("model unavailable")
                return False
            return await super().healthy() if live and not fault else True

        async def choose(self, *args, **kwargs):
            actions.append(None)
            if fault and terms == "timeout":
                errors.append("model timeout")
                raise TimeoutError
            if fault and terms == "invalid":
                errors.append("invalid structured action")
                return {"tool": "refresh_job_index", "query": "bad"}, None
            if live and not fault:
                action, n = await super().choose(*args, **kwargs)
            elif len(actions) > 1 or "my profile" in goal:
                action, n = mod.Action(tool="match_jobs", query="software engineer"), None
            else:
                # Scripted response comes from the goal, independent of relevance labels.
                word = next((w.strip(",") for w in goal.split() if len(w) > 2), "job")
                action, n = mod.Action(tool="search_jobs", query=word), None
            actions[-1] = action
            tokens.append(n or 0)
            return action, n

    first = set()
    queries = []
    counts = []

    @asynccontextmanager
    async def connect():
        async with local() as gateway:
            original = gateway.call
            validate = gateway.validate

            def check(name, params, *args):
                if fault and terms == "bad_arguments" and name in ("search_jobs", "match_jobs"):
                    params = {**params, "limit": 999}
                validate(name, params, *args)

            async def call(name, params):
                data = await original(name, params)
                if name in ("search_jobs", "match_jobs"):
                    items = data.get("jobs", data.get("matches", []))
                    if not counts:
                        first.update(item.get("job", item)["job_id"] for item in items)
                    counts.append(len(items))
                    queries.append(params.get("query", params.get("alternatives", "profile")))
                return data

            gateway.validate = check
            gateway.call = call
            yield gateway

    start = monotonic()
    s = await mod.run(goal, text=TEXT, planner=Probe(config), config=config, connect=connect)
    seconds = monotonic() - start
    lookup = {j.job_id: i for i, j in enumerate(records)}
    ids = [lookup.get(m.job.job_id, -1) for m in s.final]
    claims = sum(
        i < 0
        or any(
            getattr(records[i], k) != getattr(m.job, k)
            for k in ("job_id", "title", "company", "source_url", "application_url")
        )
        for i, m in zip(ids, s.final, strict=True)
    )
    valid = bool(actions and actions[0])
    target = "match_jobs" if terms == "profile" else "search_jobs"
    tool = valid and actions[0].tool == target
    query = tool and (
        terms == "profile" or any(t in actions[0].query.lower() for t in terms.split("|"))
    )
    invalid = sum(e["node"] == "validate_arguments" and not e["success"] for e in s.history)
    ok = (
        bool(counts)
        and not invalid
        and not claims
        and s.history[-1]["node"] == "finish"
        and (bool(set(ids) & set(wanted)) and set(ids) <= set(wanted) if wanted else not ids)
    )
    reasons = list(getattr(s, "reasons", errors))
    if mode == "phase7" and s.fallback and not reasons:
        if len(actions) > 1 and actions[0] == actions[1]:
            reasons.append("repeated action")
        elif not any(counts[:-1]):
            reasons.append("empty retrieval")
            if any(len(q.split()) > 1 for q in queries[:-1]):
                reasons.append("excessively restrictive query")
        else:
            reasons.append("no eligible matches")
    return dict(
        mode=mode,
        goal=goal,
        first_valid=valid if actions else None,
        first_action=actions[0].model_dump() if valid else None,
        tool_correct=tool if actions and not fault else None,
        query_correct=query if actions and not fault else None,
        first_hit=bool({lookup[k] for k in first} & set(wanted)) if wanted else None,
        autonomous=ok and not s.fallback,
        complete=ok,
        invalid=invalid,
        claims=claims,
        latency=seconds,
        calls=s.calls,
        tokens=sum(tokens),
        fallback=s.fallback,
        reasons=reasons,
        queries=queries,
        counts=counts,
        ids=ids,
        **score(ids, wanted, best),
    )


def summary(rows):
    result = {}
    for key in (
        "first_valid",
        "tool_correct",
        "query_correct",
        "first_hit",
        "autonomous",
        "complete",
        "precision",
        "recall",
        "ndcg",
        "latency",
        "calls",
        "tokens",
        "fallback",
    ):
        values = [r[key] for r in rows if r[key] is not None]
        result[key] = round(mean(values), 4) if values else None
    result["p95"] = round(
        sorted(r["latency"] for r in rows)[math.ceil(0.95 * len(rows)) - 1], 3
    )
    result["invalid"] = sum(r["invalid"] for r in rows)
    result["claims"] = sum(r["claims"] for r in rows)
    result["fallback_reasons"] = dict(
        Counter(reason for r in rows if r["fallback"] for reason in r["reasons"])
    )
    return result


async def compare(live=False, subset=False, output=None, holdout=False):
    with (
        TemporaryDirectory() as folder,
        patch.dict(os.environ, {"CAREER_DB": folder + "/jobs.db"}),
    ):
        old = baseline(folder)
        records = jobs()
        with storage.connect() as db:
            storage.save(db, "lever:zoox", Batch(records, []), None)
        cases = [DEV[i] for i in [0, 1, 6, 8]] if subset else DEV
        groups = {"regular": cases, "fault": FAULTS}
        if holdout:
            from .holdout import HOLDOUT

            groups = {"holdout": HOLDOUT}
        results = {}
        for group, cases in groups.items():
            for mode in MODES:
                rows = [
                    await trial(
                        old if mode == "phase7" else agent,
                        mode,
                        case,
                        records,
                        live,
                        group == "fault",
                    )
                    for case in cases
                ]
                key = group + "/" + mode
                results[key] = dict(summary=summary(rows), rows=rows)
                print(key, results[key]["summary"], flush=True)
                if output:
                    Path(output).write_text(json.dumps(results, indent=2), encoding="utf8")
        return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    for flag in ("live", "subset", "holdout"):
        parser.add_argument("--" + flag, action="store_true")
    parser.add_argument("--output")
    asyncio.run(compare(**vars(parser.parse_args())))
