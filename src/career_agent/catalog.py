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
                    found.setdefault(
                        known, (page, link, Board(provider=provider, board=slug, company=slug))
                    )
    except (ValueError, TimeoutError, aiohttp.ClientError, OSError, RecursionError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        errors.append(message)
        with storage.connect() as db:
            db.execute(
                "INSERT INTO errors VALUES(NULL,?,?,?)",
                ("career:" + token(url), message, storage.now()),
            )
    verified = []
    for page, link, board in list(found.values())[: budget("CAREER_BOARD_BUDGET", 3, 10)]:
        with storage.connect() as db:
            old = db.execute("SELECT * FROM sources WHERE key=?", (board.key,)).fetchone()
        state = "registered"
        if not old:
            response = await verify(board, automatic=True)
            verified.append(response)
            state = (
                "verified"
                if isinstance(response, dict) and response.get("verified")
                else "unverified"
            )
        with storage.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO discoveries VALUES(?,?,?,?,?,?)",
                (link.split("?")[0], page, "", board.key, state, storage.now()),
            )
    return dict(pages=results, boards=verified, errors=errors)


def toggle(key, enable):
    with storage.connect() as db:
        if not db.execute("UPDATE sources SET enabled=? WHERE key=?", (enable, key)).rowcount:
            raise ValueError("Unknown source")
    return {"key": key, "enabled": enable}


class LangSearch:
    """Return only public URL candidates. No resume or profile parameter is accepted."""

    async def links(self, role, region, *, collect=False):
        from pydantic import TypeAdapter

        from .feeds import Region

        if not configured("langsearch"):
            raise ValueError("LangSearch not configured")
        role = TypeAdapter(Role).validate_python(role)
        region = TypeAdapter(Region).validate_python(region)
        query = f"{role} {region} careers jobs"
        async with httpx.AsyncClient(timeout=15, event_hooks={"request": [pace]}) as client:
            data = await request(
                client,
                "https://api.langsearch.com/v1/web-search",
                method="POST",
                headers={"Authorization": "Bearer " + os.environ["LANGSEARCH_API_KEY"]},
                json={"query": query, "count": 10},
                retries=0,
            )
        if data.get("code") != 200:
            raise ValueError("LangSearch failed")
        links = []
        for hit in data["data"]["webPages"]["value"][:10]:
            if isinstance(hit, dict) and isinstance(hit.get("url"), str):
                links.append(hit["url"])
        if collect:
            return links, query
        return await record_links(links, "langsearch", query)


async def record_links(links, origin, query):
    """Only listed ATS hosts can trigger API checks. Other pages stay pending."""
    from urllib.parse import urlsplit

    results = []
    remaining = budget("CAREER_BOARD_BUDGET", 3, 10)
    seen = set()
    for link in links:
        try:
            parts = urlsplit(link)
            if parts.username is not None or parts.scheme != "https" or len(link) > 1500:
                continue
            url = parts._replace(query="", fragment="").geturl()
            known = board_link(url)
            if not known:
                validate(url)
        except (TypeError, ValueError):
            continue
        key = None
        state = "pending review"
        if known:
            provider, slug = known
            board = Board(provider=provider, board=slug, company=slug)
            key = board.key
            if key in seen:
                continue
            seen.add(key)
            with storage.connect() as db:
                old = db.execute(
                    "SELECT enabled,success FROM sources WHERE key=?", (key,)
                ).fetchone()
            if old:
                state = "disabled" if not old["enabled"] else "registered"
            elif remaining:
                remaining -= 1
                result = await verify(board, automatic=True)
                state = "verified" if result["verified"] else "unverified"
        with storage.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO discoveries VALUES(?,?,?,?,?,?)",
                (url, origin, query, key, state, storage.now()),
            )
        results.append(dict(url=url, source=key, state=state))
    return {"discoveries": results}
