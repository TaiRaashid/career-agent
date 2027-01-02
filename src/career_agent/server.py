"""CareerAgent MCP tools. Offline retrieval is independent of ingestion."""

import re
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from . import catalog, ingestion, storage
from .discovery import discover, matches
from .feeds import Region, Role
from .matching import Results, rank
from .models import CandidateProfile, Job, JobId, Mode, SearchResults, Text
from .profile import Level, Profile, parse, read_upload
from .registry import Board
from .samples import PROFILE

mcp = FastMCP("CareerAgent")


@mcp.tool
async def search_jobs(
    query: Text | None = None,
    location: Text | None = None,
    mode: Mode = "sample",
    title: Text | None = None,
    keywords: list[Text] | None = None,
    company: Text | None = None,
    limit: Annotated[int, Field(ge=1, le=100)] = 25,
    offset: Annotated[int, Field(ge=0, le=1000000)] = 0,
    alternatives: Annotated[list[Text], Field(min_length=1, max_length=12)] | None = None,
) -> SearchResults:
    """Search offline sample, local indexed jobs, or fresh live boards. Preserve attribution.

    Indexed query uses FTS tokens, keywords use phrases. Other modes match
    title, company or skill. All keywords must match title, skills or
    description. Location is exact for samples and a substring for live jobs.
    """
    if alternatives:
        if (
            mode != "indexed"
            or any([query, location, title, keywords, company])
            or offset > 500
        ):
            raise ToolError("Use alternatives alone in indexed mode with offset <= 500.")
        return storage.planned(alternatives, limit, offset)
    if mode == "indexed":
        return storage.search(query, location, title, keywords, company, limit, offset)
    batch = await discover(mode, company=company)
    rows = [
        job for job in batch.jobs if matches(job, query, location, title, keywords, company)
    ]
    return SearchResults(
        jobs=rows[offset : offset + limit],
        next_offset=offset + limit if len(rows) > offset + limit else None,
        errors=batch.errors,
    )


@mcp.tool
async def get_job_details(job_id: JobId, mode: Mode = "sample") -> Job:
    """Fetch a posting using the ID and mode from search_jobs. Live mode rechecks the board."""
    if mode == "indexed":
        job = storage.detail(job_id)
        if not job:
            raise ToolError("Unknown or inactive indexed job")
        return job
    if (":" in job_id) != (mode == "live"):
        raise ToolError("Job ID and mode differ. Use the same mode as search_jobs.")
    batch = await discover(mode, job_id=job_id)
    if batch.errors:
        raise ToolError("; ".join(batch.errors))
    if not batch.jobs:
        raise ToolError(f"Unknown job ID {job_id}. Use search_jobs to list available IDs.")
    return batch.jobs[0]


@mcp.tool
def get_candidate_profile() -> CandidateProfile:
    """Return the fictional student's education, skills and preferred location."""
    return PROFILE


@mcp.tool
async def discover_job_sources(
    action: Literal["upsert", "verify", "disable", "enable", "web", "page"],
    board: Board | None = None,
    key: Text | None = None,
    url: str | None = None,
    web_provider: Literal["brave", "langsearch"] = "brave",
    region: Region = "India",
    role: Role = "software engineer",
) -> dict:
    """Upsert a board, verify or toggle by key, search web, or inspect an approved page."""
    try:
        if action == "web":
            if web_provider == "langsearch":
                return await catalog.LangSearch().links(role, region)
            search: catalog.WebSearch = catalog.Brave()
            return {"links": await search.links(role)}
        if action == "page" and url:
            return await catalog.discover_pages(url)
        if action == "upsert" and board:
            return await catalog.verify(board, enable=True)
        if action in ("disable", "enable") and key:
            return catalog.toggle(key, action == "enable")
        if action == "verify" and key:
            for source in storage.boards():
                if source.key == key:
                    return await catalog.verify(source)
            return await ingestion.refresh([key], role)
    except (httpx.HTTPError, KeyError, TypeError, AttributeError) as exc:
        raise ToolError(f"Discovery failed: {type(exc).__name__}") from None
    except ValueError:
        raise ToolError("Check source key, provider configuration or response") from None
    raise ToolError("Missing board, key or URL for requested action")


@mcp.tool
async def refresh_job_index(
    keys: list[Text] | None = None, role: Role = "software engineer", region: Region = "India"
) -> dict:
    """Refresh enabled sources or selected keys. Only curated roles and regions go to feeds."""
    return await ingestion.refresh(keys, role, region)


@mcp.tool
def get_source_status() -> dict:
    """Read local health, configuration flags, index counts and recent runs and errors."""
    return ingestion.status()


@mcp.tool
def process_resume(
    text: str | None = None,
    filename: str | None = None,
    roles: list[Text] | None = None,
    locations: list[Text] | None = None,
    level: Level = "any",
    years: Annotated[float, Field(ge=0, le=80)] | None = None,
) -> Profile:
    """Extract a reviewable profile locally from text or a PDF/DOCX basename in uploads/.

    Results are shared with the calling MCP host. Use the local UI for private review.
    """
    try:
        if (text is None) == (filename is None):
            raise ValueError
        if filename:
            if not re.fullmatch(r"[a-zA-Z0-9_ -]+\.(?:pdf|docx)", filename, re.I):
                raise ValueError
            folder = Path("uploads")
            file = folder / filename
            if (
                folder.resolve() != Path.cwd() / "uploads"
                or file.resolve().parent != folder.resolve()
                or file.is_symlink()
                or not file.is_file()
                or file.stat().st_size > 5000000
            ):
                raise ValueError
            text = read_upload(filename, file.read_bytes())
        return parse(text or "", roles, locations, level, years)
    except (OSError, ValueError):
        raise ToolError(
            "Provide readable text or a local uploads/ PDF or DOCX up to 5 MB."
        ) from None


@mcp.tool
def match_jobs(
    profile: Profile,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
    use_semantic: bool = False,
    exhaustive: bool = False,
    structured: bool = False,
    job_ids: Annotated[list[JobId], Field(min_length=1, max_length=100)] | None = None,
) -> Results:
    """Rank indexed jobs or a selected search page. Check gaps and geography."""
    try:
        if job_ids and exhaustive:
            raise ValueError("Choose IDs or exhaustive retrieval.")
        if structured:
            from .shortlisting import reorder

            result = rank(profile, max(20, limit), False, exhaustive, job_ids)
            text = "\n".join(
                [
                    "Projects",
                    *profile.projects,
                    "Experience",
                    *profile.experience,
                    "Skills",
                    *profile.skills,
                ]
            )
            ordered, _, method = reorder(result.matches, profile, text, use_semantic)
            return Results(matches=ordered[:limit], evaluated=result.evaluated, ranking=method)
        return rank(profile, limit, use_semantic, exhaustive, job_ids)
    except ValueError as exc:
        raise ToolError(str(exc)) from None


def main() -> None:
    mcp.run(transport="stdio", show_banner=False)
