import asyncio
import os
import shutil

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError

from career_agent.server import mcp


def test_installed_stdio_command():
    async def check_server():
        command = shutil.which("career-agent")
        assert command, "Run tests with uv run pytest to use the installed command"
        env = {k: os.environ[k] for k in ("FASTMCP_HOME", "TEMP", "TMP") if k in os.environ}
        transport = StdioTransport(command, [], env=env, keep_alive=False)
        async with Client(transport) as client:
            result = await client.call_tool("search_jobs", {"query": "Python"})
            assert len(result.data.jobs) == 2

    asyncio.run(check_server())


def test_discovery_and_candidate_workflow():
    async def workflow():
        async with Client(mcp) as client:
            tools = await client.list_tools()
            assert {tool.name for tool in tools} == {
                "search_jobs",
                "discover_job_sources",
                "refresh_job_index",
                "get_source_status",
                "get_job_details",
                "get_candidate_profile",
                "process_resume",
                "match_jobs",
            }
            profile = (await client.call_tool("get_candidate_profile")).data
            assert "Python" in profile.skills
            result = await client.call_tool(
                "search_jobs",
                {"query": " pyTHON ", "location": profile.preferred_location},
            )
            assert [job.job_id for job in result.data.jobs] == ["job-001"]
            details = await client.call_tool("get_job_details", {"job_id": "job-001"})
            assert details.data.title == result.data.jobs[0].title
            assert details.data.description

    asyncio.run(workflow())


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, ["job-001", "job-002", "job-003"]),
        ({"query": "intern"}, ["job-001", "job-003"]),
        ({"query": "acorn"}, ["job-002"]),
        ({"location": " pUNE "}, ["job-002"]),
        ({"query": "React", "location": "Pune"}, []),
    ],
)
def test_search(filters, expected):
    async def search():
        async with Client(mcp) as client:
            result = await client.call_tool("search_jobs", filters)
            assert [job.job_id for job in result.data.jobs] == expected

    asyncio.run(search())


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("search_jobs", {"query": "  "}, "query"),
        ("get_job_details", {}, "job_id"),
        ("get_job_details", {"job_id": "bad"}, "job_id"),
        ("get_job_details", {"job_id": "job-999"}, "Unknown job ID"),
    ],
)
def test_tool_errors(tool, arguments, message):
    async def call():
        async with Client(mcp) as client:
            with pytest.raises(ToolError, match=message):
                await client.call_tool(tool, arguments)

    asyncio.run(call())
