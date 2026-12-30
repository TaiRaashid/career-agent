"""CLI for the isolated synthetic evaluation sandbox."""

import argparse
import asyncio
import json
from pathlib import Path
from typing import get_args

import httpx

from ..evidence import ROOT
from .base import LIMITS, MODELS, Task
from .batch import evaluate
from .metrics import summary
from .quotas import Ledger
from .router import KEYS, Router, configured


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["list", "verify", "usage", "run"])
    p.add_argument(
        "--live", action="store_true", help="Allow real inference on synthetic cases"
    )
    p.add_argument("--cloud-public", action="store_true", help="Allow selected cloud hosts")
    p.add_argument("--provider", choices=sorted(set(MODELS.values())), action="append")
    p.add_argument("--model", choices=MODELS, action="append")
    p.add_argument("--task", choices=get_args(Task), action="append")
    p.add_argument("--split", choices=["dev", "holdout", "screen"], default="screen")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--requests", type=int, default=100)
    p.add_argument("--per-model", type=int, default=20)
    p.add_argument("--tokens", type=int, default=150000)
    p.add_argument(
        "--output", type=int, choices=range(32, 1025), metavar="32..1024", default=512
    )
    p.add_argument("--export", type=Path)
    args = p.parse_args()
    models = [
        m
        for m, v in MODELS.items()
        if (not args.model or m in args.model) and (not args.provider or v in args.provider)
    ]
    if not args.model and args.command == "run":
        models = [
            m
            for m in models
            if MODELS[m] not in KEYS and (args.provider or m in ("mock", "rules"))
        ]
    if not models:
        p.error("Select matching models explicitly")
    if args.export and (args.export.suffix != ".json" or args.export.exists()):
        p.error("Use a new JSON file")
    if args.command == "run":
        if not args.live and any(m not in ("mock", "rules") for m in models):
            p.error("Real models require --live")
        if any(MODELS[m] in KEYS for m in models) and not args.cloud_public:
            p.error("Select --cloud-public for synthetic cloud inference")
    ledger = Ledger(
        ROOT / "llm.sqlite3",
        requests=args.requests,
        per_model=args.per_model,
        tokens=args.tokens,
    )
    async with httpx.AsyncClient(trust_env=False) as client:
        router = Router(client, ledger, "CLOUD_PUBLIC" if args.cloud_public else "LOCAL_ONLY")
        if args.command == "list":
            report = dict(
                mode=router.mode,
                requests=ledger.requests,
                per_model=ledger.per_model,
                tokens=ledger.tokens,
                models={
                    m: dict(
                        provider=MODELS[m],
                        configured=configured(MODELS[m]),
                        limits=LIMITS.get(m),
                    )
                    for m in models
                },
            )
        elif args.command == "verify":
            report = {}
            for provider in sorted({MODELS[m] for m in models}):
                names, error = await router.available(provider)
                report.update(
                    {
                        m: error or ("listed" if m in names else "not listed")
                        for m in models
                        if MODELS[m] == provider
                    }
                )
        elif args.command == "usage":
            report = ledger.stats()
        else:
            rows = await evaluate(
                router,
                models,
                args.split,
                args.task,
                args.limit,
                args.output,
                progress=lambda row: print(
                    row["requested"], row["id"], row["error"] or "validated", flush=True
                ),
            )
            report = dict(
                summary=summary(rows), split=args.split, output=args.output, rows=rows
            )
    ledger.db.close()
    if args.export:
        with args.export.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    print(
        json.dumps(
            report.get("summary", report) if isinstance(report, dict) else report, indent=2
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
