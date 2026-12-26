"""Queue and verify public employer boards without ingesting postings."""

import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import get_args
from urllib.parse import urlsplit

import aiohttp
import httpx

from . import pages, storage
from .catalog import LangSearch
from .feeds import Region, Role, token
from .ingest import load_boards
from .registry import Board
from .sources import ADAPTERS, pace


def record(db, origin, url, query="", board=None):
    key = board.key if board else None
    state = "pending review"
    if board:
        existing = db.execute(
            "SELECT enabled FROM sources WHERE key=? COLLATE NOCASE", (key,)
        ).fetchone()
        if existing:
            state = "registered" if existing[0] else "disabled"
        else:
            db.execute(
                "INSERT OR IGNORE INTO queue(key,board) VALUES(?,?)",
                (key, board.model_dump_json()),
            )
            task = db.execute("SELECT due,error FROM queue WHERE key=?", (key,)).fetchone()
            state = "queued"
            if task["error"]:
                state = "retry" if task["due"] else "rejected"
    db.execute(
        "INSERT OR REPLACE INTO discoveries VALUES(?,?,?,?,?,?)",
        (url, origin, query, key, state, storage.now()),
    )


def links(origin, urls, query=""):
    with storage.connect() as db:
        for raw in urls:
            try:
                url = urlsplit(raw)._replace(query="", fragment="").geturl()
                pair = pages.board_link(url)
                if pair:
                    provider, slug = pair
                    board = Board(provider=provider, board=slug, company=slug)
                else:
                    pages.validate(url)
                    board = None
                record(db, origin, url, query, board)
            except (TypeError, ValueError):
                continue


async def drain(limit):
    results = []
    async with httpx.AsyncClient(timeout=20, event_hooks={"request": [pace]}) as client:
        for _ in range(max(0, min(limit, 100))):
            with storage.connect() as db:
                row = db.execute(
                    """UPDATE queue SET due=?,attempts=attempts+1
                    WHERE key=(SELECT key FROM queue WHERE due<=? AND NOT EXISTS
                    (SELECT 1 FROM sources s WHERE s.key=queue.key COLLATE NOCASE)
                    ORDER BY due,rowid LIMIT 1) RETURNING *""",
                    (time.time() + 180, time.time()),
                ).fetchone()
            if not row:
                break
            board = Board.model_validate_json(row["board"])
            try:
                async with asyncio.timeout(90):
                    batch = await ADAPTERS[board.provider](board, client).fetch()
                error = "; ".join(batch.errors) or (None if batch.jobs else "Empty board")
            except (TimeoutError, httpx.HTTPError, ValueError) as exc:
                error = type(exc).__name__
            with storage.connect() as db:
                due = None
                state = "verified"
                if error:
                    state = "retry"
                    delay = min(86400, 900 * 2 ** min(7, row["attempts"] - 1))
                    if any(
                        x in error for x in ("HTTP 400", "HTTP 401", "HTTP 403", "HTTP 404")
                    ):
                        state = "rejected"
                    else:
                        due = time.time() + max(delay, 86400 if "HTTP 429" in error else 0)
                else:
                    db.execute(
                        """INSERT OR IGNORE INTO sources(key,provider,company,board)
                        VALUES (?,?,?,?)""",
                        (board.key, board.provider, board.company, board.board),
                    )
                db.execute(
                    "UPDATE queue SET error=?,due=? WHERE key=?", (error, due, board.key)
                )
                db.execute(
                    "UPDATE discoveries SET state=? WHERE source=? COLLATE NOCASE",
                    (state, board.key),
                )
            results.append(dict(key=board.key, state=state, error=error, next_attempt=due))
    return results


async def run(args):
    errors = []
    if args.import_boards:
        boards = load_boards(args.import_boards)
        origin = (
            "import:"
            + args.import_boards.suffix
            + ":"
            + token(args.import_boards.read_text(encoding="utf-8-sig"))
        )
        with storage.connect() as db:
            for b in boards:
                record(db, origin, b.key, board=b)
    if args.page:
        with storage.connect() as db:
            blocked = {
                r[0]
                for r in db.execute(
                    "SELECT company FROM sources WHERE provider='career' AND NOT enabled"
                )
            }
        try:
            async for page, urls, _, issues in pages.crawl(args.page, blocked):
                links(page, urls)
                errors.extend(issues)
        except (aiohttp.ClientError, OSError, ValueError, RecursionError) as exc:
            errors.append("Page review failed: " + type(exc).__name__)
    if args.langsearch:
        try:
            urls, query = await LangSearch().links(args.role, args.region, collect=True)
            links("langsearch", urls, query)
        except (httpx.HTTPError, ValueError, AttributeError, KeyError, TypeError) as exc:
            errors.append("LangSearch failed: " + type(exc).__name__)
    results = await drain(args.budget)
    with storage.connect() as db:
        pending = db.execute("""SELECT count(*) FROM queue WHERE due IS NOT NULL AND NOT EXISTS
             (SELECT 1 FROM sources s WHERE s.key=queue.key COLLATE NOCASE)""").fetchone()[0]
        recent = [
            dict(row)
            for row in db.execute("SELECT * FROM discoveries ORDER BY found DESC LIMIT 20")
        ]
    return dict(attempts=results, pending=pending, recent=recent, errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-boards", type=Path)
    parser.add_argument("--page")
    parser.add_argument("--langsearch", action="store_true")
    parser.add_argument("--role", choices=get_args(Role), default="software engineer")
    parser.add_argument("--region", choices=get_args(Region), default="India")
    parser.add_argument("--budget", type=int, default=10)
    try:
        result = asyncio.run(run(parser.parse_args()))
    except (ValueError, OSError):
        parser.error("Check the board file and options")
    print(json.dumps(result, indent=2))
    if result["errors"] or any(x["error"] for x in result["attempts"]):
        raise SystemExit(1)
