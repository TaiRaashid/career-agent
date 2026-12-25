"""Local index inspection over MCP. Only --refresh performs network ingestion."""

import argparse
import asyncio
import os
from time import perf_counter

from fastmcp import Client
from fastmcp.client.transports import StdioTransport


async def check(refresh):
    env = {
        key: value
        for key, value in os.environ.items()
        if key.startswith(("CAREER_", "JOOBLE_", "ADZUNA_", "FASTMCP_HOME", "TEMP", "TMP"))
    }
    transport = StdioTransport("career-agent", [], keep_alive=False, env=env)
    async with Client(transport) as client:
        if refresh:
            result = await client.call_tool("refresh_job_index", {}, timeout=300)
            print("Refresh", result.structured_content)
        health = (await client.call_tool("get_source_status")).structured_content
        print("Index", {key: health[key] for key in ("indexed", "records", "duplicates")})
        for item in health["sources"]:
            print(item["key"], item["count"], item["error"] or "")
        start = perf_counter()
        result = (
            await client.call_tool(
                "search_jobs", {"mode": "indexed", "query": "python", "limit": 5}
            )
        ).data
        print("Local search seconds", round(perf_counter() - start, 3))
        print("Next offset", result.next_offset)
        for job in result.jobs:
            print(job.job_id, ascii(job.title), job.attribution or job.source_url)
        if result.jobs:
            result = await client.call_tool(
                "get_job_details", {"mode": "indexed", "job_id": result.jobs[0].job_id}
            )
            print("Detail retrieved", result.data.job_id)
        if not health["indexed"]:
            raise SystemExit("Index empty. Run with --refresh to populate it.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    asyncio.run(check(parser.parse_args().refresh))
