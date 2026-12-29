"""Run only explicit refreshes. Report counts, skipped sources, errors and timing."""

import argparse
import asyncio
import csv
import json
from pathlib import Path
from typing import get_args

from . import storage
from .catalog import verify
from .feeds import Region, Role
from .ingestion import refresh
from .registry import Board


def load_boards(path):
    if path.suffix.lower() not in (".csv", ".json") or path.stat().st_size > 500000:
        raise ValueError("Provide a local JSON or CSV file under 500 KB")
    with path.open(encoding="utf-8-sig") as f:
        rows = json.load(f) if path.suffix.lower() == ".json" else list(csv.DictReader(f))
    if not isinstance(rows, list) or len(rows) > 1000:
        raise ValueError("Expected up to 1000 boards")
    return [Board.model_validate(row) for row in rows]


async def import_boards(path):
    boards = load_boards(path)
    if len(boards) > 100:
        raise ValueError("Use career-discover for large imports")
    report = {"verified": [], "skipped": [], "errors": []}
    for board in boards:
        with storage.connect() as db:
            if db.execute(
                "SELECT 1 FROM sources WHERE key=? COLLATE NOCASE", (board.key,)
            ).fetchone():
                report["skipped"].append(board.key)
                continue
        result = await verify(board, automatic=True)
        if result["verified"]:
            report["verified"].append(board.key)
            hosts = {
                "lever": "jobs.lever.co",
                "ashby": "jobs.ashbyhq.com",
                "greenhouse": "job-boards.greenhouse.io",
                "smartrecruiters": "careers.smartrecruiters.com",
            }
            with storage.connect() as db:
                db.execute(
                    "INSERT OR REPLACE INTO discoveries VALUES(?,?,?,?,?,?)",
                    (
                        f"https://{hosts[board.provider]}/{board.board}",
                        "board import",
                        board.provider,
                        board.key,
                        "verified",
                        storage.now(),
                    ),
                )
        report["errors"].extend(result["errors"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=get_args(Role), default="software engineer")
    parser.add_argument("--region", choices=get_args(Region), default="India")
    parser.add_argument("--source", action="append", help="Repeat for each source key")
    parser.add_argument("--import-boards", type=Path)
    args = parser.parse_args()
    result = (
        asyncio.run(import_boards(args.import_boards))
        if args.import_boards
        else asyncio.run(refresh(args.source, args.role, args.region))
    )
    print(json.dumps(result, indent=2))
    if result["errors"] or (not args.import_boards and args.source and not result["counts"]):
        raise SystemExit(1)
