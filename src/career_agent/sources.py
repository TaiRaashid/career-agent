"""Async adapters for sample data and two public, read-only job board APIs."""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
from typing import Protocol

import httpx

from .models import Job
from .registry import Board
from .samples import JOBS


@dataclass
class Batch:
    jobs: list[Job]
    errors: list[str]


class JobSource(Protocol):
    async def fetch(self, external_id: str | None = None) -> Batch: ...


class SampleSource:
    async def fetch(self, external_id: str | None = None) -> Batch:
        now = datetime.now(UTC)
        return Batch(
            [
                job.model_copy(update={"retrieved_at": now})
                for job in JOBS
                if external_id is None or job.job_id == external_id
            ],
            [],
        )


class PlainText(HTMLParser):
    """Extract text from provider-supplied HTML without rendering it."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.extend(data.split())


def plain(value: str | None, *, escaped=False) -> str | None:
    if not value:
        return None
    parser = PlainText()
    parser.feed(unescape(value) if escaped else value)
    parser.close()
    return " ".join(parser.parts) or None


async def request(client: httpx.AsyncClient, url: str):
    for attempt in range(2):
        try:
            response = await client.get(url)
            if response.status_code not in {408, 429, 500, 502, 503, 504} or attempt:
                response.raise_for_status()
                return response.json()
            if "retry-after" in response.headers:
                # Avoid retrying earlier than the board allows.
                response.raise_for_status()
        except httpx.TransportError:
            if attempt:
                raise
        await asyncio.sleep(0.3)


@dataclass
class PublicBoard:
    config: Board
    client: httpx.AsyncClient

    def url(self, external_id: str | None) -> str:
        raise NotImplementedError

    def normalize(self, row: dict) -> Job:
        raise NotImplementedError

    def job(self, external_id: str, **fields) -> Job:
        return Job(
            job_id=f"{self.config.provider}:{self.config.board}:{external_id}",
            external_id=external_id,
            source=self.config.provider,
            company=self.config.company,
            **fields,
        )

    async def fetch(self, external_id: str | None = None) -> Batch:
        name = f"{self.config.provider}:{self.config.board}"
        try:
            data = await request(self.client, self.url(external_id))
        except httpx.HTTPStatusError as exc:
            return Batch([], [f"{name}: HTTP {exc.response.status_code}"])
        except httpx.RequestError as exc:
            return Batch([], [f"{name}: {type(exc).__name__}"])
        except ValueError:
            return Batch([], [f"{name}: invalid JSON"])

        if external_id:
            rows = [data]
        elif self.config.provider == "greenhouse":
            rows = data.get("jobs") if isinstance(data, dict) else None
        else:
            rows = data
        if not isinstance(rows, list):
            return Batch([], [f"{name}: invalid response shape"])

        jobs = []
        for row in rows:
            try:
                job = self.normalize(row)
                if external_id is None or job.external_id == external_id:
                    jobs.append(job)
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        skipped = len(rows) - len(jobs)
        errors = [f"{name}: skipped {skipped} invalid postings"] if skipped else []
        return Batch(jobs, errors)


class Greenhouse(PublicBoard):
    def url(self, external_id):
        base = f"https://boards-api.greenhouse.io/v1/boards/{self.config.board}/jobs"
        return f"{base}/{external_id}" if external_id else f"{base}?content=true"

    def normalize(self, row):
        if type(row["id"]) is not int or row["id"] <= 0:
            raise ValueError("Expected a numeric Greenhouse posting ID")
        return self.job(
            str(row["id"]),
            title=row["title"],
            location=(row.get("location") or {}).get("name") or None,
            description=plain(row.get("content"), escaped=True),
            source_url=row.get("absolute_url"),
            application_url=row.get("absolute_url"),
            posted_at=row.get("first_published"),
        )


class Lever(PublicBoard):
    def url(self, external_id):
        base = f"https://api.lever.co/v0/postings/{self.config.board}"
        return f"{base}/{external_id}" if external_id else f"{base}?mode=json"

    def normalize(self, row):
        parts = [row.get("descriptionPlain") or plain(row.get("description"))]
        for section in row.get("lists") or []:
            parts.extend([section.get("text"), plain(section.get("content"))])
        parts.append(row.get("additionalPlain") or plain(row.get("additional")))
        return self.job(
            row["id"],
            title=row["text"],
            location=(row.get("categories") or {}).get("location") or None,
            description="\n".join(filter(None, parts)).strip() or None,
            source_url=row.get("hostedUrl"),
            application_url=row.get("applyUrl"),
        )
