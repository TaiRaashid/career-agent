"""Run only built-in synthetic examples. No external files or production data."""

import asyncio
import json

from .base import MODELS
from .cases import DEV
from .corpus import SCREEN


def cases(split):
    if split == "holdout":
        from .holdout import HOLDOUT

        return HOLDOUT
    return SCREEN if split == "screen" else DEV


async def evaluate(
    router, models, split="screen", tasks=(), limit=100, output=512, progress=None
):
    from .metrics import assess, baseline

    rows = []
    for model in models:
        provider = MODELS[model]
        for i, case in enumerate(cases(split), 1):
            if tasks and case.task not in tasks:
                continue
            if len(rows) >= limit:
                return rows
            req = case.request(model, output)

            def offline(case=case, model=model):
                return json.dumps(case.expected if model == "mock" else baseline(case))

            result = await router.run(req, offline=offline)
            if result.error == "minute budget" and progress:
                await asyncio.sleep(61)
                result = await router.run(req, offline=offline)
            row = dict(id=f"{split}-{i}", **result.model_dump(), **assess(case, result))
            rows.append(row)
            if progress:
                progress(row)
            if result.error in (
                "request budget",
                "token budget",
                "provider cooldown",
                "unauthorized",
                "forbidden",
                "billing",
                "quota exhausted",
                "rate limited",
                "unavailable",
                "bad request",
                "local unavailable",
                "reserved model",
                "missing credentials",
                "privacy denied",
                "minute budget",
            ):
                break
            if provider in ("groq", "google") and result.error in (
                "timeout",
                "transport",
                "downtime",
            ):
                break
    return rows
