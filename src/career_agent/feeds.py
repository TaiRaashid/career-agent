"""Query feeds. Only fixed public occupations and regions leave this process."""

import hashlib
import logging
import os
from datetime import UTC, datetime
from typing import Literal, Protocol

import httpx

from .models import Job
from .sources import Batch, plain, request


# These APIs require secrets in the URL. Suppress request URLs in HTTPX logs.
def safe_log(record):
    message = record.getMessage()
    return not any(host in message for host in ("jooble.org", "api.adzuna.com"))


logging.getLogger("httpx").addFilter(safe_log)

Role = Literal[
    "software engineer",
    "backend developer",
    "software engineering intern",
    "data engineer",
    "product manager",
    "intern",
    "designer",
]
Region = Literal["India", "United States", "United Kingdom"]
COUNTRIES = {"India": "in", "United States": "us", "United Kingdom": "gb"}
KEYS = {
    "jooble": ("JOOBLE_API_KEY",),
    "adzuna": ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"),
    "langsearch": ("LANGSEARCH_API_KEY",),
    "brave": ("BRAVE_API_KEY",),
}


def configured(name):
    return all(os.getenv(key) for key in KEYS.get(name, ()))


def token(value):
    return hashlib.sha256(value.encode()).hexdigest()[:32]


class QuerySource(Protocol):
    async def search(self, role: Role, region: Region) -> Batch: ...


def normalize(name, row):
    if name == "himalayas":
        uid = row["guid"]
        fields = dict(
            company=row["companyName"],
            remote=True,
            timezone_offsets=row.get("timezoneRestrictions") or (),
            location=", ".join(row.get("locationRestrictions") or []) or None,
            source_url=uid,
            application_url=row["applicationLink"],
            description=plain(row.get("description")),
            expires_at=row["expiryDate"],
            updated_at=row.get("pubDate"),
            attribution=f"Himalayas - {uid}",
        )
    else:
        uid = row["id"]
        if not isinstance(uid, (int, str)) or isinstance(uid, bool):
            raise ValueError("Missing id")
        uid = str(uid)
        if name == "remotive":
            fields = dict(
                company=row["company_name"],
                remote=True,
                location=row.get("candidate_required_location") or None,
                description=plain(row.get("description")),
                source_url=row["url"],
                attribution=f"Remotive - {row['url']}",
                posted_at=row.get("publication_date"),
            )
        elif name == "jooble":
            fields = dict(
                company=row["company"],
                location=row.get("location") or None,
                description=plain(row.get("snippet")),
                source_url=row["link"],
                attribution=f"Jooble - {row['link']}",
            )
        else:
            fields = dict(
                company=row["company"]["display_name"],
                location=row.get("location", {}).get("display_name"),
                description=plain(row.get("description")),
                source_url=row["redirect_url"],
                attribution=f"Jobs by Adzuna - {row['redirect_url']}",
            )
    if not fields["source_url"] or (name == "himalayas" and not fields["expires_at"]):
        raise ValueError("Missing feed metadata")
    return Job(
        job_id=f"{name}:feed:{token(uid)}",
        external_id=uid,
        source=name,
        title=row["title"],
        **fields,
    )


class Feed:
    def __init__(self, name: str, client: httpx.AsyncClient):
        self.name = name
        self.client = client

    async def search(self, role, region):
        name = self.name
        if name == "himalayas":
            return await himalayas(self.client, role, region)
        elif name == "remotive":
            data = await request(
                self.client,
                "https://remotive.com/api/remote-jobs",
                params={"category": "software-dev", "limit": 100},
                retries=0,
            )
        elif name == "jooble":
            data = await request(
                self.client,
                "https://jooble.org/api/" + os.environ["JOOBLE_API_KEY"],
                method="POST",
                json={"keywords": role, "location": region, "page": "1"},
                retries=0,
            )
        elif name == "adzuna":
            country = COUNTRIES[region]
            data = await request(
                self.client,
                f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
                params={
                    "app_id": os.environ["ADZUNA_APP_ID"],
                    "app_key": os.environ["ADZUNA_APP_KEY"],
                    "what": role,
                    "results_per_page": 20,
                },
                retries=0,
            )
        else:
            raise ValueError("Unsupported feed")
        rows = data["results" if name == "adzuna" else "jobs"]
        if not isinstance(rows, list):
            raise ValueError("Invalid feed")
        jobs = []
        for row in rows:
            try:
                jobs.append(normalize(name, row))
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
                continue
        skipped = len(rows) - len(jobs)
        return Batch(jobs, [f"{name}: {skipped} invalid records"] if skipped else [])


OFFSETS = {"India": {5.5}, "United Kingdom": {0}, "United States": {-5, -6, -7, -8, -9, -10}}


def country_allowed(row, region):
    countries = row.get("locationRestrictions") or []
    zones = row.get("timezoneRestrictions") or []
    if not isinstance(countries, list) or not isinstance(zones, list):
        raise ValueError("Invalid restrictions")
    if countries and region not in countries and COUNTRIES[region].upper() not in countries:
        return False
    return not zones or any(float(z) in OFFSETS[region] for z in zones)


async def himalayas(client, role, region):
    """Bound a single refresh, retaining good pages after an upstream failure."""
    browse = os.getenv("HIMALAYAS_MODE", "search") == "browse"
    pages = min(10, max(1, int(os.getenv("HIMALAYAS_PAGES") or 3)))
    cap = min(200, max(1, int(os.getenv("HIMALAYAS_JOBS") or 60)))
    base = "https://himalayas.app/jobs/api"
    seen = set()
    cursor = None
    jobs = {}
    errors = []
    for page in range(1, pages + 1):
        if browse:
            params = {"limit": min(20, cap - len(jobs))}
            if cursor:
                params["cursor"] = cursor
        else:
            params = {
                "q": role,
                "country": COUNTRIES[region].upper(),
                "page": page,
                "sort": "recent",
            }
        try:
            data = await request(client, base if browse else base + "/search", params=params)
            rows = data["jobs"]
            if not isinstance(rows, list):
                raise ValueError
            if not rows:
                break
            for row in rows[:20]:
                try:
                    if browse and not country_allowed(row, region):
                        continue
                    job = normalize("himalayas", row)
                    if job.expires_at <= datetime.now(UTC):
                        continue
                    jobs[job.job_id] = job.model_copy(update={"eligible_country": region})
                except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
                    errors.append(f"himalayas: invalid record on page {page}")
                if len(jobs) >= cap:
                    break
            if len(jobs) >= cap:
                break
            if browse:
                cursor = data.get("nextCursor")
                if not cursor:
                    break
                if not isinstance(cursor, str) or cursor in seen or len(cursor) > 2048:
                    raise ValueError
                seen.add(cursor)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            reason = (
                f"HTTP {exc.response.status_code}"
                if isinstance(exc, httpx.HTTPStatusError)
                else type(exc).__name__
            )
            errors.append(f"himalayas: page {page} {reason}")
            break
    return Batch(list(jobs.values()), errors)
