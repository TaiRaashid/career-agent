"""SQLite snapshots. One row per provider posting, one visible result per identity."""

import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import UTC, datetime

from . import structure
from .models import Job, SearchResults
from .registry import FEEDS, SEEDS, Board

SCHEMA = """
CREATE TABLE IF NOT EXISTS marks(id TEXT PRIMARY KEY,state TEXT);
CREATE TABLE IF NOT EXISTS queue(
 key TEXT PRIMARY KEY COLLATE NOCASE, board TEXT, attempts INTEGER DEFAULT 0,
 due REAL DEFAULT 0, error TEXT);
CREATE TABLE IF NOT EXISTS sources(
 key TEXT PRIMARY KEY, provider TEXT, board TEXT, company TEXT, enabled INTEGER DEFAULT 1,
 checked TEXT, success TEXT, error TEXT, count INTEGER, next_request REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS discoveries(
 url TEXT, origin TEXT, query TEXT, source TEXT, state TEXT, found TEXT,
 PRIMARY KEY(url,origin,query));
CREATE TABLE IF NOT EXISTS runs(
 id INTEGER PRIMARY KEY, started TEXT, finished TEXT, seconds REAL, fetched INTEGER,
 duplicates INTEGER, indexed INTEGER);
CREATE TABLE IF NOT EXISTS errors(run INTEGER,source TEXT, message TEXT, at TEXT);
CREATE INDEX IF NOT EXISTS by_run ON errors(run,source);
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, source TEXT, identity TEXT, data TEXT, seen TEXT, expires REAL);
CREATE INDEX IF NOT EXISTS by_source ON jobs(source);
CREATE INDEX IF NOT EXISTS by_identity ON jobs(identity);
CREATE INDEX IF NOT EXISTS by_freshness ON jobs(seen DESC,id);
CREATE INDEX IF NOT EXISTS by_expiry ON jobs(expires);
CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(title,company,location,description);
CREATE TRIGGER IF NOT EXISTS clean AFTER DELETE ON jobs BEGIN
 DELETE FROM terms WHERE rowid=old.rowid; END;
CREATE VIEW IF NOT EXISTS active AS SELECT j.rowid AS rid,j.* FROM jobs j
 JOIN sources s ON s.key=j.source WHERE s.enabled=1
 AND (j.expires IS NULL OR j.expires>unixepoch());
DROP VIEW IF EXISTS visible;
CREATE VIEW visible AS SELECT * FROM active a WHERE NOT EXISTS
 (SELECT 1 FROM active b WHERE b.identity=a.identity AND b.id<a.id);
"""


def now():
    return datetime.now(UTC).isoformat()


@contextmanager
def connect():
    db = sqlite3.connect(os.getenv("CAREER_DB", "career.sqlite3"), timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA journal_mode=WAL")
        if db.execute("PRAGMA user_version").fetchone()[0] < 6:
            db.executescript(SCHEMA)
            for provider, boards in SEEDS.items():
                for slug, name in boards.items():
                    db.execute(
                        "INSERT OR IGNORE INTO sources(key,provider,board,company) "
                        "VALUES(?,?,?,?)",
                        (f"{provider}:{slug}", provider, slug, name),
                    )
            for feed in FEEDS:
                db.execute(
                    "INSERT OR IGNORE INTO sources(key,provider) VALUES(?,?)", (feed, feed)
                )
            db.execute("PRAGMA user_version=6")
            db.commit()
        if db.execute("PRAGMA user_version").fetchone()[0] < 7:
            db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS observations(
              id TEXT PRIMARY KEY, employer TEXT, first_seen TEXT, modified TEXT,
              digest TEXT, retired TEXT);
            INSERT OR IGNORE INTO observations(id,employer)
              SELECT id,lower(json_extract(data,'$.company')) FROM jobs;
            CREATE INDEX IF NOT EXISTS first_date ON observations(first_seen);
            CREATE TABLE IF NOT EXISTS changes(
              run INTEGER, source TEXT, at TEXT, added INTEGER, updated INTEGER,
              unchanged INTEGER, expired INTEGER, partial INTEGER);
            PRAGMA user_version=7;
            COMMIT;
            """)
        if db.execute("PRAGMA user_version").fetchone()[0] < 8:
            db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS job_structure(
              id TEXT PRIMARY KEY, digest TEXT, version INTEGER, data TEXT, processed TEXT);
            CREATE TRIGGER IF NOT EXISTS remove_structure AFTER DELETE ON jobs BEGIN
              DELETE FROM job_structure WHERE id=old.id;
            END;
            PRAGMA user_version=8;
            COMMIT;
            """)
        with db:
            yield db
    finally:
        db.close()


def boards():
    with connect() as db:
        return [
            Board.model_validate(dict(row))
            for row in db.execute(
                "SELECT company,provider,board FROM sources WHERE enabled AND board IS NOT NULL"
            )
        ]


def register(db, board: Board, enable=False):
    db.execute(
        """INSERT INTO sources(key,provider,board,company) VALUES(?,?,?,?)
    ON CONFLICT(key) DO UPDATE SET company=excluded.company,
    enabled=CASE WHEN ? THEN 1 ELSE enabled END""",
        (board.key, board.provider, board.board, board.company, enable),
    )


def identity(job):
    # Never merge on title/location alone. Preserve path case and query parameters.
    url = job.application_url or job.source_url
    return str(url) if url and url.path not in (None, "/") else job.job_id


def save(db, key, batch, run):
    stamp = now()
    errors = batch.errors

    added = updated = unchanged = 0
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for job in {j.job_id: j for j in batch.jobs}.values():
        data = job.model_dump_json()
        expires = job.expires_at.timestamp() if job.expires_at else None
        if expires is not None and expires <= time.time():
            db.execute(
                "UPDATE jobs SET expires=? WHERE id=? AND source=?", (expires, job.job_id, key)
            )
            continue
        cache_structure(db, job)
        digest = fingerprint(job)
        old = db.execute(
            "SELECT o.digest,j.data FROM observations o "
            "LEFT JOIN jobs j ON o.id=j.id WHERE o.id=?",
            (job.job_id,),
        ).fetchone()
        if old and old[1]:
            previous = old[0] or fingerprint(Job.model_validate_json(old[1]))
            if previous == digest:
                if not old[0]:
                    db.execute(
                        "UPDATE observations SET digest=? WHERE id=?", (digest, job.job_id)
                    )
                db.execute("UPDATE jobs SET seen=? WHERE id=?", (stamp, job.job_id))
                unchanged += 1
                continue
            updated += 1
        else:
            added += 1
        db.execute(
            """INSERT INTO observations VALUES(?,?,?,?,?,NULL)
            ON CONFLICT(id) DO UPDATE SET employer=excluded.employer,
            modified=excluded.modified,
            digest=excluded.digest,retired=NULL""",
            (job.job_id, job.company.lower(), stamp, stamp, digest),
        )
        cursor = db.execute(
            """INSERT INTO jobs(id,source,identity,data,seen,expires)
        VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data,
        seen=excluded.seen, expires=excluded.expires, identity=excluded.identity
        RETURNING rowid""",
            (job.job_id, key, identity(job), data, stamp, expires),
        )
        rid = cursor.fetchone()[0]
        db.execute(
            "INSERT OR REPLACE INTO terms(rowid,title,company,location,description) "
            "VALUES(?,?,?,?,?)",
            (rid, job.title, job.company, job.location, job.description),
        )
    complete = (
        not errors
        and batch.complete
        and key.partition(":")[0] in {"lever", "greenhouse", "ashby"}
    )
    # Windows clock ticks may be shared by successive snapshots.
    ids = json.dumps([job.job_id for job in batch.jobs]) if complete else "[]"
    removed = db.execute(
        """DELETE FROM jobs WHERE source=? AND
        ((? AND id NOT IN (SELECT value FROM json_each(?))) OR expires<=unixepoch())
        RETURNING id""",
        (key, complete, ids),
    ).fetchall()
    db.executemany(
        "UPDATE observations SET retired=? WHERE id=?", [(stamp, r[0]) for r in removed]
    )
    db.execute(
        "INSERT INTO changes VALUES(?,?,?,?,?,?,?,?)",
        (run, key, stamp, added, updated, unchanged, len(removed), not complete),
    )
    db.executemany(
        "INSERT INTO errors VALUES(?,?,?,?)", [(run, key, msg, stamp) for msg in errors]
    )
    db.execute(
        """UPDATE sources SET checked=?,success=coalesce(?,success),
        error=?,count=(SELECT count(*) FROM jobs WHERE source=?) WHERE key=?""",
        (stamp, None if errors else stamp, "; ".join(errors) or None, key, key),
    )


def fingerprint(job):
    body = job.model_dump_json(exclude={"retrieved_at"})
    return hashlib.sha256(body.encode()).hexdigest()


def totals(db):
    n, unique = db.execute("SELECT count(*),count(distinct identity) FROM active").fetchone()
    return {"indexed": unique, "duplicates": n - unique, "records": n}


def selected(job_ids):
    """Resolve an indexed page in one read, dropping expired or disabled jobs."""
    with connect() as db:
        placeholders = ",".join("?" for _ in job_ids)
        for row in db.execute(
            f"SELECT data FROM visible WHERE id IN ({placeholders})", job_ids
        ):
            yield Job.model_validate_json(row[0])


def detail(job_id):
    with connect() as db:
        row = db.execute("SELECT data FROM active WHERE id=?", (job_id,)).fetchone()
        return Job.model_validate_json(row[0]) if row else None


def planned(terms, limit, offset):
    """Interleave independently ranked FTS pages. Never evaluate user FTS syntax."""
    from itertools import zip_longest

    pools = []
    with connect() as db:
        for term in dict.fromkeys(terms):
            phrase = '"' + term.replace('"', '""') + '"'
            pools.append(
                db.execute(
                    """SELECT v.id FROM terms JOIN visible v ON v.rid=terms.rowid
                WHERE terms MATCH ? ORDER BY bm25(terms,6,1,1,1),v.id LIMIT ?""",
                    (phrase, offset + limit + 1),
                ).fetchall()
            )
    ids = list(dict.fromkeys(row[0] for group in zip_longest(*pools) for row in group if row))
    page = ids[offset : offset + limit]
    by_id = {j.job_id: j for j in selected(page)} if page else {}
    return SearchResults(
        jobs=[by_id[i] for i in page if i in by_id],
        next_offset=offset + limit
        if len(ids) > offset + limit and offset + limit <= 500
        else None,
    )


def search(
    query=None, location=None, title=None, keywords=None, company=None, limit=25, offset=0
):
    clauses = []
    args = []
    words = [*(query.split() if query else []), *(keywords or [])]
    if words:
        clauses.append("rid IN (SELECT rowid FROM terms WHERE terms MATCH ?)")
        args.append(" AND ".join('"' + word.replace('"', '""') + '"' for word in words))
    for field, value in (("company", company), ("title", title), ("location", location)):
        if value:
            clauses.append(f"instr(fold(json_extract(data,'$.{field}')),?)>0")
            args.append(value.casefold())
    sql = "SELECT data FROM visible"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    with connect() as db:
        db.create_function("fold", 1, lambda value: (value or "").casefold())
        rows = db.execute(
            sql + " ORDER BY seen DESC,id LIMIT ? OFFSET ?", [*args, limit + 1, offset]
        ).fetchall()
        return SearchResults(
            jobs=[Job.model_validate_json(r[0]) for r in rows[:limit]],
            next_offset=offset + limit if len(rows) > limit else None,
        )


def markers():
    with connect() as db:
        return dict(db.execute("SELECT id,state FROM marks"))


def mark(job_id, state):
    if state not in ("saved", "dismissed", None):
        raise ValueError("Unsupported action")
    with connect() as db:
        if state:
            db.execute("INSERT OR REPLACE INTO marks VALUES(?,?)", (job_id, state))
        else:
            db.execute("DELETE FROM marks WHERE id=?", (job_id,))


def overview():
    with connect() as db:
        db.execute("BEGIN")
        sources = [
            dict(row)
            for row in db.execute(
                "SELECT key,enabled,checked,success,count,error FROM sources ORDER BY key"
            )
        ]
        count = db.execute("SELECT count(*) FROM visible").fetchone()[0]
        expiry = db.execute("SELECT min(expires) FROM active").fetchone()[0]
        snapshot = (
            os.getenv("CAREER_DB"),
            count,
            expiry,
            tuple((s["key"], s["enabled"], s["checked"]) for s in sources),
        )
        return count, sources, snapshot


def cache_structure(db, job, *, read=False):
    body = job.description or ""
    digest = hashlib.sha256(body.encode()).hexdigest()
    row = db.execute(
        "SELECT data FROM job_structure WHERE id=? AND version=? AND digest=?",
        (job.job_id, structure.VERSION, digest),
    ).fetchone()
    if row:
        return structure.JobStructure.model_validate_json(row[0]) if read else None
    parsed = structure.job_sections(body)
    db.execute(
        "INSERT OR REPLACE INTO job_structure VALUES(?,?,?,?,?)",
        (job.job_id, digest, structure.VERSION, parsed.model_dump_json(), now()),
    )
    return parsed


def backfill():
    """Process existing rows in short transactions, without requesting jobs."""
    count = 0
    last = ""
    with connect() as db:
        while True:
            with db:
                db.execute("BEGIN IMMEDIATE")
                rows = db.execute(
                    """SELECT j.id,j.data FROM jobs j LEFT JOIN job_structure s
                ON s.id=j.id WHERE j.id>? AND (s.id IS NULL OR s.version!=?)
                ORDER BY j.id LIMIT 50""",
                    (last, structure.VERSION),
                ).fetchall()
                if not rows:
                    break
                last = rows[-1][0]
                for _, data in rows:
                    cache_structure(db, Job.model_validate_json(data))
                    count += 1
    return count
