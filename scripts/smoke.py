"""Manual MCP check. Pass --live to allow public board GET requests."""

import argparse
import asyncio
from collections import Counter

from fastmcp import Client
from fastmcp.client.transports import StdioTransport


async def check(mode: str):
    transport = StdioTransport("career-agent", [], keep_alive=False)
    async with Client(transport) as client:
        args = {"mode": mode, "title": "engineer"}
        result = (await client.call_tool("search_jobs", args)).data
        counts = Counter(job.company for job in result.jobs)
        print(mode, dict(counts), "errors", result.errors)
        failed = bool(result.errors)
        for company in counts:
            job = next(j for j in result.jobs if j.company == company)
            details = await client.call_tool(
                "get_job_details", {"mode": mode, "job_id": job.job_id}, raise_on_error=False
            )
            if details.is_error:
                print(details.content)
                failed = True
            else:
                print(job.job_id, job.title, job.location, details.data.application_url)
        if failed or not counts:
            raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    asyncio.run(check("live" if parser.parse_args().live else "sample"))
