"""Shared validation for MCP arguments and structured results."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, HttpUrl, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
JobId = Annotated[
    str,
    StringConstraints(
        pattern=r"^(job-[0-9]{3}|(greenhouse|lever|ashby|smartrecruiters|jobicy|wwr|arbeitnow|remotive|himalayas|jooble|adzuna|career):[A-Za-z0-9_-]+:[A-Za-z0-9_-]+)$"
    ),
]
Skills = Annotated[tuple[Text, ...], Field(min_length=1)]
Mode = Literal["sample", "live", "indexed"]


class JobSummary(BaseModel, frozen=True):
    job_id: JobId
    title: Label
    company: Text
    location: Label | None = None
    skills: Skills | None = None
    source: Literal[
        "sample",
        "lever",
        "greenhouse",
        "ashby",
        "smartrecruiters",
        "jobicy",
        "wwr",
        "arbeitnow",
        "remotive",
        "himalayas",
        "jooble",
        "adzuna",
        "career",
    ] = "sample"
    external_id: Label | None = None
    application_url: HttpUrl | None = None
    source_url: HttpUrl | None = None
    retrieved_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    attribution: str | None = None
    updated_at: AwareDatetime | None = None
    timezone_offsets: tuple[float, ...] = ()
    remote: bool | None = None
    eligible_country: str | None = None
    expires_at: AwareDatetime | None = None
    posted_at: datetime | None = None


class Job(JobSummary):
    description: Label | None = None


class SearchResults(BaseModel):
    jobs: list[JobSummary]
    next_offset: int | None = None
    errors: list[str] = Field(default_factory=list)


class CandidateProfile(BaseModel, frozen=True):
    name: Text
    education: Text
    skills: Skills
    preferred_location: Text
