"""Offline demonstration using synthetic text and the real local index over stdio."""

import argparse
import asyncio
import os
from time import perf_counter

from fastmcp import Client
from fastmcp.client.transports import StdioTransport


async def demo(semantic):
    transport = StdioTransport(
        "career-agent",
        [],
        keep_alive=False,
        env={
            key: os.environ[key]
            for key in ("CAREER_DB", "TMP", "TEMP", "FASTMCP_HOME")
            if key in os.environ
        },
    )
    async with Client(transport) as client:
        health = (await client.call_tool("get_source_status")).structured_content
        print("Indexed", health["indexed"])
        if not health["indexed"]:
            raise SystemExit("No indexed jobs. Run career-ingest first.")
        for level in ("entry", "intern"):
            args = {
                "text": "Skills: Python, SQL, FastAPI, REST, Docker, Git, Pytest, SQLite",
                "roles": ["backend developer", "software engineer"],
                "locations": ["India"],
                "level": level,
                "years": 0,
            }
            profile = (await client.call_tool("process_resume", args)).structured_content
            start = perf_counter()
            result = (
                await client.call_tool(
                    "match_jobs",
                    {"profile": profile, "limit": 5, "use_semantic": semantic},
                    timeout=90,
                )
            ).structured_content
            print(
                level,
                result["ranking"],
                "evaluated",
                result["evaluated"],
                "seconds",
                round(perf_counter() - start, 3),
            )
            for item in result["matches"]:
                job = item["job"]
                print(
                    item["score"],
                    ascii(job["company"]),
                    ascii(job["title"]),
                    item["location_status"],
                    item["missing_requirements"],
                    job["attribution"] or job["application_url"] or job["source_url"],
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--semantic", action="store_true")
    asyncio.run(demo(parser.parse_args().semantic))
