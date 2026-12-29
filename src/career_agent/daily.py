"""Explicit incremental refresh and local reports. No scheduler installed here."""

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime, timedelta

from . import storage
from .audit import report
from .ingestion import configured, refresh


def cutoff(hours):
    return (datetime.now(UTC) - timedelta(hours=hours)).isoformat()


def due(hours):
    with storage.connect() as db:
        return [
            r["key"]
            for r in db.execute(
                """
            SELECT * FROM sources WHERE enabled AND provider!='career'
            AND next_request<=? AND (success IS NULL OR success<=? OR error IS NOT NULL)
            ORDER BY checked,key""",
                (time.time(), cutoff(hours)),
            )
            if r["provider"] not in ("adzuna", "jooble") and configured(r["provider"])
        ]


def history(limit=30):
    with storage.connect() as db:
        return [
            dict(r)
            for r in db.execute(
                """SELECT r.*,count(c.source) committed,
            sum(added) added,sum(updated) updated,sum(unchanged) unchanged,
            sum(expired) expired,sum(partial) partial
            FROM runs r LEFT JOIN changes c ON r.id=c.run GROUP BY r.id
            ORDER BY r.id DESC LIMIT ?""",
                (limit,),
            )
        ]


def recent(since, employers=False):
    clause = (
        """ AND o.employer IN (SELECT employer FROM observations GROUP BY employer
        HAVING count(first_seen)=count(*) AND min(first_seen)>=?)"""
        if employers
        else ""
    )
    with storage.connect() as db:
        return {
            row[0]: row[1]
            for row in db.execute(
                "SELECT v.id,o.first_seen FROM visible v JOIN observations o ON v.id=o.id "
                "WHERE o.first_seen>=?" + clause + " ORDER BY first_seen DESC,v.id",
                (since, since) if employers else (since,),
            )
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["refresh", "new", "history", "coverage"])
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--source", action="append")
    parser.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.hours <= 87600 or not 1 <= args.limit <= 500:
        parser.error("Use 1-87600 hours and 1-500 results")
    match args.command:
        case "refresh":
            result = asyncio.run(refresh(args.source or due(args.hours)))
        case "history":
            result = history(args.limit)
        case "new":
            ids = recent(cutoff(args.hours))
            result = [
                dict(
                    id=j.job_id,
                    title=j.title,
                    company=j.company,
                    published=j.posted_at,
                    discovered=ids[j.job_id],
                )
                for j in storage.selected(list(ids)[: args.limit])
            ]
        case "coverage":
            result = report(args.hours / 24)
    print(json.dumps(result, indent=2, default=str))
    if args.command == "refresh" and result["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
