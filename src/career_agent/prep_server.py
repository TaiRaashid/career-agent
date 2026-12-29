"""Separate, stateless stdio server. No access to the saved evidence library."""

import argparse
from contextlib import closing
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from .evidence import Evidence, Library
from .models import JobId
from .preparation import Draft, Kind, Request, prepare

Inputs = Annotated[
    list[Annotated[str, Field(min_length=1, max_length=600)]],
    Field(min_length=1, max_length=20),
]


async def process(job_id, excerpts, kind, question, generate):
    lib = Library()
    with closing(lib.db):
        for n, text in enumerate(excerpts, 1):
            lib.put(
                Evidence(
                    id=f"input-{n}",
                    original=text,
                    status="verified",
                    section="projects" if kind == "Technical project" else "support",
                )
            )
        return await prepare(Request(job_id, lib, kind, question), generate=generate)


def build(allow_draft=False):
    server = FastMCP("CareerAgent application review")

    @server.tool
    async def analyze_application(job_id: JobId, confirmed_excerpts: Inputs) -> Draft:
        """Analyze an indexed role using only the caller's explicitly confirmed excerpts."""
        return await process(job_id, confirmed_excerpts, "Professional summary", "", False)

    if allow_draft:

        @server.tool
        async def prepare_application(
            job_id: JobId, confirmed_excerpts: Inputs, kind: Kind, question: str = ""
        ) -> Draft:
            """Draft from caller-confirmed excerpts on loopback. No saving or submission."""
            return await process(job_id, confirmed_excerpts, kind, question, True)

    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-draft", action="store_true")
    build(parser.parse_args().allow_draft).run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
