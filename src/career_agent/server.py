"""Read-only MCP server for the local sample catalog."""

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from .models import CandidateProfile, Job, JobId, SearchResults, Text
from .samples import JOBS, PROFILE

mcp = FastMCP("CareerAgent")


@mcp.tool
def search_jobs(query: Text | None = None, location: Text | None = None) -> SearchResults:
    """Match title, company or skill by substring and location exactly, ignoring case.

    Omit both filters to list all fictional jobs.
    """
    matches = []
    for job in JOBS:
        if location and location.casefold() != job.location.casefold():
            continue
        fields = (job.title, job.company, *job.skills)
        if query and not any(query.casefold() in field.casefold() for field in fields):
            continue
        matches.append(job)
    return SearchResults(jobs=matches)


@mcp.tool
def get_job_details(job_id: JobId) -> Job:
    """Return a fictional job including its description using an ID from search_jobs."""
    for job in JOBS:
        if job.job_id == job_id:
            return job
    raise ToolError(f"Unknown job ID {job_id}. Use search_jobs to list available IDs.")


@mcp.tool
def get_candidate_profile() -> CandidateProfile:
    """Return the fictional student's education, skills and preferred location."""
    return PROFILE


def main() -> None:
    mcp.run(transport="stdio", show_banner=False)
