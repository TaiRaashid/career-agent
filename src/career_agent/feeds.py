"""Query feeds. Only fixed public occupations and regions leave this process."""

import hashlib
import logging
import os
from typing import Literal, Protocol

import httpx

from .models import Job
from .sources import Batch, plain, request


# These APIs require secrets in the URL. Suppress request URLs in HTTPX logs.
def safe_log(record):
    message = record.getMessage()
    return not any(host in message for host in ("jooble.org", "api.adzuna.com"))


logging.getLogger("httpx").addFilter(safe_log)

Role = Literal["software engineer", "data engineer", "product manager", "intern", "designer"]
Region = Literal["India", "United States", "United Kingdom"]
COUNTRIES = {"India": "in", "United States": "us", "United Kingdom": "gb"}
KEYS = {
    "jooble": ("JOOBLE_API_KEY",),
    "adzuna": ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"),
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
            location=", ".join(row.get("locationRestrictions") or []) or None,
            source_url=uid,
            application_url=row["applicationLink"],
            description=plain(row.get("description")),
            expires_at=row["expiryDate"],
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
            data = await request(
                self.client, "https://himalayas.app/jobs/api/search", params={"q": role}
            )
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
