"""Read-only MCP tools. Network access requires explicit live mode."""

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from .discovery import discover, matches
from .models import CandidateProfile, Job, JobId, Mode, SearchResults, Text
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
) -> SearchResults:
    """Search sample jobs or public boards (mode=live). Check errors for incomplete results.

    Query matches title, company or skill. All keywords must match title, skills or
    description. Location is exact for samples and a substring for live jobs.
    """
    batch = await discover(mode, company=company)
    return SearchResults(
        jobs=[
            job for job in batch.jobs if matches(job, query, location, title, keywords, company)
        ],
        errors=batch.errors,
    )


@mcp.tool
async def get_job_details(job_id: JobId, mode: Mode = "sample") -> Job:
    """Fetch a posting using the ID and mode from search_jobs. Live mode rechecks the board."""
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


def main() -> None:
    mcp.run(transport="stdio", show_banner=False)
