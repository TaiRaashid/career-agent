"""Offline registry, ingestion, provider and FTS contracts."""

import asyncio
from datetime import UTC, datetime
from functools import partial

import httpx
import pytest
from fastmcp import Client

from career_agent import catalog, ingestion, storage
from career_agent.feeds import Feed, normalize
from career_agent.models import Job
from career_agent.server import mcp
from career_agent.sources import Batch


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "test.sqlite3"))
    for key in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "BRAVE_API_KEY", "JOOBLE_API_KEY"):
        monkeypatch.delenv(key, raising=False)

    async def immediate(request):
        pass

    monkeypatch.setattr(ingestion, "pace", immediate)
    monkeypatch.setattr(catalog, "pace", immediate)


@pytest.fixture
def jobs():
    return [
        Job(
            job_id=f"lever:zoox:{i}",
            title="Data Engineer",
            company="Test",
            source="lever",
            description=f"Build Python APIs version{i}",
            location="Bengaluru, India",
            application_url=f"https://example.com/apply/{i}",
        )
        for i in range(3)
    ]


def store(key, rows, errors=None):
    with storage.connect() as db:
        storage.save(db, key, Batch(rows, errors or []), None)


def test_persistence_fts_and_pagination(jobs):
    store("lever:zoox", jobs)
    page = storage.search("python", keywords=["build python"], location="INDIA", limit=2)
    assert page.next_offset == 2
    assert [j.job_id for j in page.jobs] == [j.job_id for j in jobs[:2]]
    assert storage.search(offset=2).jobs == jobs[2:]
    assert not storage.search(query='" OR *').jobs
    assert storage.detail(jobs[0].job_id) == jobs[0]
    store("lever:zoox", [jobs[0].model_copy(update={"description": "Kotlin"})])
    assert not storage.search(query="python").jobs
    assert len(storage.search(query="kotlin").jobs) == 1
    assert ingestion.status()["indexed"] == 1


def test_dedup_disable_reenable_and_expiry(jobs):
    store("lever:zoox", jobs)
    copy = jobs[0].model_copy(update={"source": "ashby", "job_id": "ashby:linear:xyz"})
    store("ashby:linear", [copy])
    assert ingestion.status()["duplicates"] == 1
    assert len(storage.search().jobs) == 3
    catalog.toggle("ashby:linear", False)
    assert storage.detail(copy.job_id) is None
    assert ingestion.status()["indexed"] == 3
    catalog.toggle("ashby:linear", True)
    assert ingestion.status()["duplicates"] == 1
    store(
        "ashby:linear",
        [copy.model_copy(update={"expires_at": datetime(2001, 1, 1, tzinfo=UTC)})],
    )
    assert ingestion.status()["duplicates"] == 0


def test_ingest_mocked_feeds_and_partial_failure(monkeypatch, jobs):
    store("lever:zoox", jobs)
    calls = []

    def respond(request):
        calls.append(request.url.host)
        if request.url.host == "api.lever.co":
            return httpx.Response(403)
        if request.url.host == "api.ashbyhq.com":
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": "xy",
                            "title": "Test",
                            "descriptionPlain": "Test text",
                            "isListed": True,
                            "publishedAt": "2026-01-01T00:00:00Z",
                        },
                        {"id": "private", "isListed": False},
                    ]
                },
            )
        if request.url.host == "remotive.com":
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 22,
                            "title": "Tech",
                            "company_name": "Co",
                            "url": "https://remotive.com/jobs/22",
                            "publication_date": "2025-12-12T12:30:00",
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"jobs": None})

    monkeypatch.setattr(
        httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond))
    )
    report = asyncio.run(
        ingestion.refresh(["ashby:linear", "lever:zoox", "remotive", "himalayas", "jooble"])
    )
    assert len(report["errors"]) == 2
    assert len(calls) == 4
    assert report["indexed"] == 5
    assert storage.detail("ashby:linear:xy").posted_at.year == 2026
    assert "Remotive - https://" in storage.search(title="Tech").jobs[0].attribution
    assert "jooble" in report["skipped"]
    assert ingestion.status()["runs"][0]["fetched"] == 2
    assert len(ingestion.status()["errors"]) == 2
    assert asyncio.run(ingestion.refresh(["remotive"]))["skipped"] == {"remotive": "cooldown"}
    assert len(calls) == 4


def test_himalayas_guid_and_attribution():
    row = dict(
        companyName="Example",
        title="Tech",
        description="<b>Python</b>",
        applicationLink="https://example.org/apply?id=123",
        expiryDate=2000000000,
        guid="https://himalayas.app/companies/test/jobs/example",
        pubDate=1800000000,
    )
    job = normalize("himalayas", row)
    assert job.posted_at is None and job.expires_at.tzinfo
    assert job.description == "Python" and row["guid"] in job.attribution
    assert str(job.application_url) == row["applicationLink"]


@pytest.mark.parametrize("provider", ["jooble", "adzuna"])
def test_optional_search_request(provider, monkeypatch):
    for var in ("JOOBLE_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.setenv(var, "fixture-only")

    def handler(req):
        if provider == "jooble":
            assert req.method == "POST" and b"India" in req.content
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        dict(
                            id=21,
                            title="SRE",
                            company="Acorn",
                            link="https://example.com/url",
                            snippet="Role",
                        )
                    ]
                },
            )
        assert req.url.path == "/v1/api/jobs/in/search/1"
        return httpx.Response(
            200,
            json={
                "results": [
                    dict(
                        id="12",
                        title="SRE",
                        company={"display_name": "Acorn"},
                        redirect_url="https://example.com/ad",
                    )
                ]
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            batch = await Feed(provider, client).search("software engineer", "India")
            assert batch.jobs[0].company == "Acorn"
            assert batch.jobs[0].source == provider

    asyncio.run(run())


def test_registry_through_mcp(monkeypatch):
    def handler(req):
        if "invalid" in req.url.path:
            return httpx.Response(404)
        return httpx.Response(200, json={"jobs": [{"id": 33, "title": "Python developer"}]})

    monkeypatch.setattr(
        httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(handler))
    )

    async def run():
        async with Client(mcp) as client:

            async def manage(**kw):
                return (await client.call_tool("discover_job_sources", kw)).data

            board = dict(company="Example", board="newco", provider="greenhouse")
            await manage(action="upsert", board=board)
            board["company"] = "Renamed"
            await manage(action="upsert", board=board)
            assert storage.detail("greenhouse:newco:33").company == "Renamed"
            board["board"] = "invalid"
            await manage(action="upsert", board=board)
            assert "greenhouse:invalid" not in [b.key for b in storage.boards()]
            result = await client.call_tool("search_jobs", dict(mode="indexed", query="Python"))
            assert len(result.data.jobs) == 1
            d = await client.call_tool(
                "get_job_details", dict(mode="indexed", job_id=result.data.jobs[0].job_id)
            )
            assert d.data.company == "Renamed"
            await manage(action="disable", key="greenhouse:newco")
            assert not storage.search().jobs
            await client.call_tool("get_source_status")
            await client.call_tool("refresh_job_index", dict(keys=[]))

    asyncio.run(run())
