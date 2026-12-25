"""Shared validation for MCP arguments and structured results."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
JobId = Annotated[str, StringConstraints(pattern=r"^job-[0-9]{3}$")]
Skills = Annotated[tuple[Text, ...], Field(min_length=1)]


class JobSummary(BaseModel, frozen=True):
    job_id: JobId
    title: Text
    company: Text
    location: Text
    skills: Skills


class Job(JobSummary):
    description: Text


class SearchResults(BaseModel):
    jobs: list[JobSummary]


class CandidateProfile(BaseModel, frozen=True):
    name: Text
    education: Text
    skills: Skills
    preferred_location: Text
