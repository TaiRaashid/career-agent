"""Cross-process, pre-dispatch reservations. No prompts, responses or credentials."""

import sqlite3
import time
from email.utils import parsedate_to_datetime
from pathlib import Path

from .base import LIMITS, MODELS


def retry_seconds(value):
    try:
        return max(
            1,
            int(value)
            if value.isdecimal()
            else int(parsedate_to_datetime(value).timestamp() - time.time()) + 1,
        )
    except (ValueError, TypeError, AttributeError, OverflowError, OSError):
        return 60


class Ledger:
    def __init__(
        self,
        path=":memory:",
        *,
        requests=100,
        per_model=20,
        tokens=150000,
        limits=None,
        clock=time.time,
    ):
        if path != ":memory:":
            Path(path).parent.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(path, timeout=10)
        self.clock = clock
        self.requests = min(requests, 100)
        self.per_model = min(per_model, 20)
        self.tokens = tokens
        self.limits = limits or {}
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS usage(
        id INTEGER PRIMARY KEY, at REAL, provider TEXT, model TEXT, estimate INTEGER,
        prompt_tokens INTEGER, output_tokens INTEGER, error TEXT DEFAULT 'pending',
        elapsed REAL, fallback INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS window ON usage(at);
        CREATE TABLE IF NOT EXISTS pause(model TEXT PRIMARY KEY, until REAL);
        CREATE TABLE IF NOT EXISTS remaining(
            model TEXT PRIMARY KEY, tokens INTEGER, until REAL);
        CREATE TABLE IF NOT EXISTS fallback(at REAL,model TEXT,reason TEXT);
        """)

    def record_fallback(self, model, reason):
        with self.db:
            self.db.execute("INSERT INTO fallback VALUES(?,?,?)", (self.clock(), model, reason))

    def reserve(self, model, estimate):
        provider = MODELS[model]
        now = self.clock()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if model in LIMITS:
                row = self.db.execute(
                    "SELECT until FROM pause WHERE model=?", (model,)
                ).fetchone()
                if row and row[0] > now:
                    return None, "provider cooldown"
                available = self.db.execute(
                    "SELECT tokens FROM remaining WHERE model=? AND until>?", (model, now)
                ).fetchone()
                if available and estimate > available[0]:
                    return None, "minute budget"
                ceilings = LIMITS[model]
                rpm, rpd, tpm, tpd = [
                    min(a, b) if a else b
                    for a, b in zip(ceilings, self.limits.get(model, ceilings), strict=True)
                ]
                day, total, spent, minute, recent, daily = self.db.execute(
                    """
                    SELECT count(*),sum(model=?),
                    sum(coalesce(prompt_tokens+output_tokens,estimate)),
                    sum(model=? AND at>?),sum(CASE WHEN model=? AND at>? THEN
                    coalesce(prompt_tokens+output_tokens,estimate) END),
                    sum(CASE WHEN model=? THEN
                        coalesce(prompt_tokens+output_tokens,estimate) END)
                    FROM usage WHERE at>? AND provider IN ('groq','google')""",
                    (model, model, now - 60, model, now - 60, model, now - 86400),
                ).fetchone()
                if day >= self.requests or (total or 0) >= min(self.per_model, rpd):
                    return None, "request budget"
                if (spent or 0) + estimate > self.tokens or (
                    tpd and (daily or 0) + estimate > tpd
                ):
                    return None, "token budget"
                if (minute or 0) >= rpm or (recent or 0) + estimate > tpm:
                    return None, "minute budget"
                if available:
                    self.db.execute(
                        "UPDATE remaining SET tokens=tokens-? WHERE model=?", (estimate, model)
                    )
            key = self.db.execute(
                "INSERT INTO usage(at,provider,model,estimate) VALUES(?,?,?,?)",
                (now, provider, model, estimate),
            ).lastrowid
            return key, ""

    def finish(self, key, result, headers):
        with self.db:
            self.db.execute(
                """UPDATE usage SET prompt_tokens=?,output_tokens=?,error=?,
               elapsed=?,fallback=? WHERE id=?""",
                (
                    result.input_tokens,
                    result.output_tokens,
                    result.error,
                    result.seconds,
                    bool(result.fallback),
                    key,
                ),
            )
            delay = 0
            if result.error in ("unauthorized", "forbidden", "billing", "quota exhausted"):
                delay = 86400
            if result.error == "rate limited" or "retry-after" in headers:
                delay = max(delay, retry_seconds(headers.get("retry-after", "")))
            remaining = headers.get("x-ratelimit-remaining-tokens", "")
            if remaining.isdecimal() and len(remaining) < 12:
                self.db.execute(
                    "INSERT OR REPLACE INTO remaining VALUES(?,?,?)",
                    (result.requested, int(remaining), self.clock() + 60),
                )
            if headers.get("x-ratelimit-remaining-requests") == "0":
                delay = max(delay, 86400)
            if headers.get("x-ratelimit-remaining-tokens") == "0":
                delay = max(delay, 60)
            if delay:
                self.db.execute(
                    "INSERT INTO pause VALUES(?,?) ON CONFLICT(model) "
                    "DO UPDATE SET until=max(until,excluded.until)",
                    (result.requested, self.clock() + delay),
                )

    def stats(self):
        now = self.clock()
        cursor = self.db.execute(
            """SELECT provider,model,count(*) requests,
            sum(at>?) rpm,sum(error='') success,sum(error!='') failed,
            sum(error in ('rate limited','quota exhausted')) limited,
            (SELECT count(*) FROM fallback f WHERE f.model=usage.model AND f.at>?) fallbacks,
            sum(prompt_tokens) input,sum(output_tokens) output,
            sum(CASE WHEN prompt_tokens+output_tokens IS NULL THEN estimate ELSE 0 END)
            unconfirmed_estimate,sum(CASE WHEN at>? THEN
            coalesce(prompt_tokens+output_tokens,estimate) ELSE 0 END) tpm,
            round(avg(elapsed),3) mean_seconds FROM usage WHERE at>?
            GROUP BY provider,model""",
            (now - 60, now - 86400, now - 60, now - 86400),
        )
        return [dict(zip([c[0] for c in cursor.description], r, strict=True)) for r in cursor]
