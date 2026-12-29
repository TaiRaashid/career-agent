"""Refresh snapshots independently. No database transactions span network waits."""

import asyncio
import os
import time
from email.utils import parsedate_to_datetime

import httpx

from . import storage
from .feeds import Feed, QuerySource, configured
from .registry import FEEDS, Board
from .sources import ADAPTERS, Batch, pace

COOLDOWN = {
    "wwr": 3600,
    "jobicy": 3600,
    "arbeitnow": 3600,
    "remotive": 21600,
    "himalayas": 3600,
    "jooble": 900,
    "adzuna": 900,
}


def budget(name, default, cap):
    return max(1, min(int(os.getenv(name) or default), cap))


def status():
    with storage.connect() as db:
        sources = [dict(r) for r in db.execute("SELECT * FROM sources ORDER BY key")]
        for s in sources:
            s["configured"] = configured(s["provider"])
        return dict(
            **storage.totals(db),
            sources=sources,
            brave_configured=configured("brave"),
            langsearch_configured=configured("langsearch"),
            discoveries=[
                dict(r)
                for r in db.execute("SELECT * FROM discoveries ORDER BY found DESC LIMIT 20")
            ],
            runs=[dict(r) for r in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 10")],
            errors=[
                dict(r) for r in db.execute("SELECT * FROM errors ORDER BY rowid DESC LIMIT 20")
            ],
        )


def reserve(key, seconds):
    with storage.connect() as db:
        return (
            db.execute(
                """UPDATE sources SET next_request=? WHERE key=? AND enabled
            AND next_request<=?""",
                (time.time() + seconds, key, time.time()),
            ).rowcount
            == 1
        )


async def refresh(keys=None, role="software engineer", region="India"):
    start = time.monotonic()
    skipped = {}
    counts = {}
    errors = []
    with storage.connect() as db:
        sources = {r["key"]: dict(r) for r in db.execute("SELECT * FROM sources")}
        run = db.execute("INSERT INTO runs(started) VALUES(?)", (storage.now(),)).lastrowid
    limit = asyncio.Semaphore(budget("CAREER_CONCURRENCY", 3, 6))
    backoff = {}

    async def remember(response):
        # Some adapters convert HTTPStatusError to Batch. Capture headers before that.
        retry = response.headers.get("retry-after")
        if response.status_code == 429 or retry:
            try:
                until = (
                    time.time() + int(retry)
                    if retry and retry.isdecimal()
                    else parsedate_to_datetime(retry).timestamp()
                    if retry
                    else 0
                )
            except (ValueError, TypeError, OverflowError, OSError):
                until = 0
            backoff[asyncio.current_task()] = max(time.time() + 3600, until)

    async def one(key):
        source = sources.get(key)
        if not source or not source["enabled"] or not configured(source["provider"]):
            skipped[key] = "unknown, disabled or missing credentials"
            return
        if source["provider"] == "career":
            skipped[key] = "revisit via authorized page discovery"
            return
        async with limit:
            if not reserve(key, COOLDOWN.get(key, 120)):
                skipped[key] = "cooldown"
                return
            try:
                async with asyncio.timeout(90):
                    if key in FEEDS:
                        feed: QuerySource = Feed(key, client)
                        batch = await feed.search(role, region)
                    else:
                        board = Board.model_validate(source)
                        batch = await ADAPTERS[board.provider](board, client).fetch()
            except httpx.HTTPStatusError as exc:
                batch = Batch([], [f"{key}: HTTP {exc.response.status_code}"])
            except (
                httpx.HTTPError,
                ValueError,
                KeyError,
                TypeError,
                TimeoutError,
                AttributeError,
                OverflowError,
            ) as exc:
                # Do not expose exception strings containing credential-bearing URLs.
                batch = Batch([], [f"{key}: {type(exc).__name__}"])
            with storage.connect() as db:
                storage.save(db, key, batch, run)
                if until := backoff.pop(asyncio.current_task(), None):
                    db.execute(
                        "UPDATE sources SET next_request=max(next_request,?) WHERE key=?",
                        (until, key),
                    )
            counts[key] = len(batch.jobs)
            errors.extend(batch.errors)

    async with httpx.AsyncClient(
        timeout=20, event_hooks={"request": [pace], "response": [remember]}
    ) as client:
        await asyncio.gather(
            *(one(key) for key in dict.fromkeys(sources if keys is None else keys))
        )
    with storage.connect() as db:
        summary = storage.totals(db)
        seconds = round(time.monotonic() - start, 2)
        fetched = sum(counts.values())
        db.execute(
            "UPDATE runs SET finished=?,seconds=?,fetched=?,duplicates=?,indexed=? WHERE id=?",
            (storage.now(), seconds, fetched, summary["duplicates"], summary["indexed"], run),
        )
    return dict(
        run=run,
        seconds=seconds,
        fetched=fetched,
        counts=counts,
        errors=errors,
        skipped=skipped,
        **summary,
    )
