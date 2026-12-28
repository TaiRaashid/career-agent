"""Capability boundary between the graph and the full CareerAgent server."""

import os
import sys
from contextlib import asynccontextmanager

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from jsonschema import Draft202012Validator

ALLOWED = {
    "get_source_status",
    "process_resume",
    "search_jobs",
    "match_jobs",
    "get_job_details",
}


@asynccontextmanager
async def session():
    env = {
        k: os.environ[k]
        for k in ("TMP", "TEMP", "CAREER_DB", "FASTMCP_HOME", "CAREER_PASS_SIZE")
        if k in os.environ
    }
    transport = StdioTransport(
        sys.executable,
        ["-c", "from career_agent.server import main;main()"],
        env=env,
        keep_alive=False,
    )
    async with Client(transport) as client:
        yield Gateway(
            client,
            {t.name: t.input_schema for t in await client.list_tools() if t.name in ALLOWED},
        )


class Gateway:
    def __init__(self, client, schemas):
        self.client = client
        self.schemas = schemas

    def validate(self, name, args, ids, text):
        if name not in ALLOWED or name not in self.schemas:
            raise ValueError("Tool unavailable")
        schema = self.schemas[name]
        if args.keys() - schema["properties"].keys():
            raise ValueError("Unknown argument")
        if name in ("search_jobs", "get_job_details") and args.get("mode") != "indexed":
            raise ValueError("Indexed only")
        if name == "process_resume" and (not text or args != {"text": text}):
            raise ValueError("Unauthorized input")
        if name == "get_job_details" and args.get("job_id") not in ids:
            raise ValueError("Unknown ID")
        if name == "match_jobs" and not set(args.get("job_ids", [])) <= ids:
            raise ValueError("Unknown IDs")
        Draft202012Validator(schema).validate(args)

    async def call(self, name, args):
        return (await self.client.call_tool(name, args)).structured_content
