"""Choose sources, collect partial results and apply shared search filters."""

import asyncio

from httpx import AsyncClient

from .models import Job, Mode
from .sources import ADAPTERS, Batch, JobSource, SampleSource, pace
from .storage import boards as registered_boards

CONCURRENCY = 3


async def discover(mode: Mode, job_id: str | None = None, company: str | None = None) -> Batch:
    if mode == "sample":
        return await SampleSource().fetch(job_id)

    prefix, _, external_id = (job_id or "").rpartition(":")
    boards = [
        board
        for board in registered_boards()
        if (not job_id or prefix == f"{board.provider}:{board.board}")
        and (not company or company.casefold() in board.company.casefold())
    ]
    if not boards:
        return Batch([], [])

    limit = asyncio.Semaphore(CONCURRENCY)

    async def fetch(source: JobSource) -> Batch:
        async with limit:
            return await source.fetch(external_id or None)

    async with AsyncClient(timeout=20.0, event_hooks={"request": [pace]}) as client:
        batches = await asyncio.gather(
            *(fetch(ADAPTERS[board.provider](board, client)) for board in boards)
        )
    unique = {}
    errors = []
    for batch in batches:
        errors.extend(batch.errors)
        for job in batch.jobs:
            unique.setdefault(job.job_id, job)
    return Batch(list(unique.values()), errors)


def matches(
    job: Job,
    query: str | None,
    location: str | None,
    title: str | None,
    keywords: list[str] | None,
    company: str | None,
) -> bool:
    fields = (job.title, job.company, *(job.skills or ()))
    if query and not any(query.casefold() in field.casefold() for field in fields):
        return False
    if title and title.casefold() not in job.title.casefold():
        return False
    if company and company.casefold() not in job.company.casefold():
        return False
    if location:
        place = (job.location or "").casefold()
        if job.source == "sample":
            if location.casefold() != place:
                return False
        elif location.casefold() not in place:
            return False
    if keywords:
        text = "\n".join((job.title, *(job.skills or ()), job.description or "")).casefold()
        return all(word.casefold() in text for word in keywords)
    return True
