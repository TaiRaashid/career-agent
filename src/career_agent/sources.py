"""Async adapters for sample data and public, read-only job board APIs."""

import asyncio
import os
import re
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
    complete: bool = True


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


_slots = {}


async def throttle(host, interval=1.0):
    loop = asyncio.get_running_loop()
    slot = max(loop.time(), _slots.get(host, 0))
    _slots[host] = slot + interval
    await asyncio.sleep(max(0, slot - loop.time()))


async def pace(req):
    await throttle(req.url.host)


async def request(client: httpx.AsyncClient, url: str, *, method="GET", retries=1, **kwargs):
    for attempt in range(retries + 1):
        try:
            response = await client.request(method, url, **kwargs)
            if response.status_code not in {408, 500, 502, 503, 504} or attempt == retries:
                response.raise_for_status()
                return response.json()
            if "retry-after" in response.headers:
                # Avoid retrying earlier than the board allows.
                response.raise_for_status()
        except httpx.TransportError:
            if attempt == retries:
                raise
        await asyncio.sleep(0.3 * 2**attempt)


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
            if self.config.provider == "lever" and not external_id and os.getenv("LEVER_PAGES"):
                data = []
                for _ in range(min(20, max(1, int(os.environ["LEVER_PAGES"])))):
                    page = await request(
                        self.client, self.url(None) + f"&skip={len(data)}&limit=100"
                    )
                    if not isinstance(page, list):
                        raise ValueError
                    data.extend(page)
                    if len(page) < 100:
                        break
                else:
                    return Batch([], [f"{name}: pagination budget exhausted"])
            else:
                data = await request(self.client, self.url(external_id))
        except httpx.HTTPStatusError as exc:
            return Batch([], [f"{name}: HTTP {exc.response.status_code}"])
        except httpx.RequestError as exc:
            return Batch([], [f"{name}: {type(exc).__name__}"])
        except ValueError:
            return Batch([], [f"{name}: invalid JSON"])

        if external_id and self.config.provider != "ashby":
            rows = [data]
        elif self.config.provider in ("greenhouse", "ashby"):
            rows = data.get("jobs") if isinstance(data, dict) else None
        else:
            rows = data
        if not isinstance(rows, list):
            return Batch([], [f"{name}: invalid response shape"])

        if self.config.provider == "ashby":
            rows = [
                row
                for row in rows
                if not isinstance(row, dict) or row.get("isListed") is not False
            ]
            if external_id:
                rows = [
                    row
                    for row in rows
                    if isinstance(row, dict) and row.get("id") == external_id
                ]
        jobs = []
        for row in rows:
            try:
                job = self.normalize(row)
                if external_id is None or job.external_id == external_id:
                    jobs.append(job)
            except (
                KeyError,
                TypeError,
                ValueError,
                AttributeError,
                AssertionError,
                OverflowError,
            ):
                continue
        skipped = len(rows) - len(jobs)
        errors = [f"{name}: skipped {skipped} invalid postings"] if skipped else []
        if self.config.provider == "greenhouse" and isinstance(data, dict):
            meta = data.get("meta")
            if isinstance(meta, dict) and meta.get("total", len(rows)) != len(rows):
                errors.append(f"{name}: incomplete board")
        return Batch(jobs, errors, complete=external_id is None)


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
            location=", ".join((row.get("categories") or {}).get("allLocations") or [])
            or (row.get("categories") or {}).get("location")
            or None,
            remote={"remote": True, "on-site": False}.get(row.get("workplaceType")),
            description="\n".join(filter(None, parts)).strip() or None,
            source_url=row.get("hostedUrl"),
            application_url=row.get("applyUrl"),
        )


class Ashby(PublicBoard):
    def url(self, external_id):
        return f"https://api.ashbyhq.com/posting-api/job-board/{self.config.board}"

    def normalize(self, row):
        if row["isListed"] is not True:
            raise ValueError("Not a listed job")
        return self.job(
            row["id"],
            title=row["title"],
            location=", ".join(
                filter(
                    None,
                    [
                        row.get("location"),
                        *[x.get("location") for x in row.get("secondaryLocations") or []],
                    ],
                )
            )
            or None,
            remote=row.get("isRemote"),
            description=row.get("descriptionPlain") or plain(row.get("descriptionHtml")),
            source_url=row.get("jobUrl"),
            application_url=row.get("applyUrl"),
            posted_at=row.get("publishedAt"),
        )


class SmartRecruiters(PublicBoard):
    """A bounded India window. Details provide the public posting and application URLs."""

    def url(self, external_id):
        base = f"https://api.smartrecruiters.com/v1/companies/{self.config.board}/postings"
        return f"{base}/{external_id}" if external_id else base

    def normalize(self, row):
        location = row.get("location") or {}
        sections = row.get("jobAd", {}).get("sections", {})
        if row.get("active") is False:
            raise ValueError
        return self.job(
            str(row["id"]),
            title=row["name"],
            posted_at=row.get("releasedDate"),
            location=location.get("fullLocation")
            or ", ".join(filter(None, [location.get("city"), location.get("country")]))
            or None,
            remote=location.get("remote"),
            source_url=row["postingUrl"],
            application_url=row.get("applyUrl"),
            description="\n".join(
                filter(
                    None,
                    (plain(v.get("text")) for v in sections.values() if isinstance(v, dict)),
                )
            )
            or None,
        )

    async def fetch(self, external_id=None):
        jobs, errors = [], []
        try:
            if external_id:
                ids = [external_id]
            else:
                size = max(1, min(20, int(os.getenv("SMART_WINDOW") or 5)))
                page = await request(
                    self.client, self.url(None), params={"country": "in", "limit": size}
                )
                if not isinstance(page["content"], list):
                    raise ValueError
                ids = [str(row["id"]) for row in page["content"][:size]]
            for uid in dict.fromkeys(ids):
                if not re.fullmatch("[a-zA-Z0-9_-]{1,100}", uid):
                    raise ValueError
                row = await request(self.client, self.url(uid))
                if str(row["id"]) != uid:
                    raise ValueError
                jobs.append(self.normalize(row))
        except httpx.HTTPStatusError as exc:
            errors.append(f"{self.config.key}: HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError) as exc:
            errors.append(f"{self.config.key}: {type(exc).__name__}")
        return Batch(jobs, errors)


ADAPTERS = {
    "greenhouse": Greenhouse,
    "lever": Lever,
    "ashby": Ashby,
    "smartrecruiters": SmartRecruiters,
}
