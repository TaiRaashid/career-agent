"""Explicit catalog operations. Web results never grant permission to crawl."""

import os
from typing import Protocol

import aiohttp
import httpx

from . import storage
from .feeds import Role, configured, token
from .ingestion import budget
from .pages import board_link, crawl, validate
from .registry import Board
from .sources import ADAPTERS, Batch, pace, request


class WebSearch(Protocol):
    async def links(self, role: Role) -> list[str]: ...


class Brave:
    async def links(self, role):
        if not configured("brave"):
            raise ValueError("Brave is not configured")
        async with httpx.AsyncClient(timeout=10, event_hooks={"request": [pace]}) as client:
            data = await request(
                client,
                "https://api.search.brave.com/res/v1/web/search",
                headers={"X-Subscription-Token": os.environ["BRAVE_API_KEY"]},
                params={"q": f"{role} careers jobs", "count": 10},
                retries=0,
            )
        links = []
        for hit in data["web"]["results"][:10]:
            try:
                url = hit["url"]
                if not board_link(url):
                    validate(url)
                links.append(url)
            except (ValueError, TypeError, KeyError):
                continue
        return links


async def verify(board, enable=False, automatic=False):
    async with httpx.AsyncClient(timeout=20, event_hooks={"request": [pace]}) as client:
        batch = await ADAPTERS[board.provider](board, client).fetch()
    if not batch.jobs and not batch.errors:
        batch.errors.append(f"{board.key}: empty board, unable to verify")
    with storage.connect() as db:
        old = db.execute("SELECT * FROM sources WHERE key=?", (board.key,)).fetchone()
        if not batch.errors and (not automatic or not old):
            storage.register(db, board, enable)
        if old or not batch.errors:
            storage.save(db, board.key, batch, None)
        else:
            db.executemany(
                "INSERT INTO errors VALUES(NULL,?,?,?)",
                [(board.key, e, storage.now()) for e in batch.errors],
            )
    return {
        "key": board.key,
        "verified": not batch.errors,
        "jobs": len(batch.jobs),
        "errors": batch.errors,
    }


async def discover_pages(url):
    with storage.connect() as db:
        disabled = db.execute(
            "SELECT company FROM sources WHERE provider='career' AND enabled=0"
        )
        blocked = {row[0] for row in disabled}
    if url in blocked:
        return {"errors": ["Page disabled"]}
    found = {}
    results = []
    errors = []
    try:
        async for page, links, jobs, issues in crawl(url, blocked):
            key = "career:" + token(page)
            with storage.connect() as db:
                db.execute(
                    "INSERT OR IGNORE INTO sources(key,provider,company) VALUES(?, 'career',?)",
                    (key, page),
                )
                storage.save(db, key, Batch(jobs, issues), None)
            results.append({"page": page, "links": links, "jobs": len(jobs)})
            errors.extend(issues)
            for link in links:
                known = board_link(link)
                if known:
                    provider, slug = known
                    found[known] = Board(provider=provider, board=slug, company=slug)
    except (ValueError, TimeoutError, aiohttp.ClientError, OSError, RecursionError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        errors.append(message)
        with storage.connect() as db:
            db.execute(
                "INSERT INTO errors VALUES(NULL,?,?,?)",
                ("career:" + token(url), message, storage.now()),
            )
    verified = []
    for board in list(found.values())[: budget("CAREER_BOARD_BUDGET", 3, 10)]:
        with storage.connect() as db:
            old = db.execute("SELECT * FROM sources WHERE key=?", (board.key,)).fetchone()
        if old:
            continue
        verified.append(await verify(board, automatic=True))
    return dict(pages=results, boards=verified, errors=errors)


def toggle(key, enable):
    with storage.connect() as db:
        if not db.execute("UPDATE sources SET enabled=? WHERE key=?", (enable, key)).rowcount:
            raise ValueError("Unknown source")
    return {"key": key, "enabled": enable}
